"""Nurture (drip) service — timed, honest sequences to captured contacts.

Steps are produced by the local engine and, like follow-ups, are only *sent* when the target
channel's publisher is verified; otherwise they are staged for a human. Sequences stop on reply or
when the opportunity reaches a terminal stage.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    ActivityLog,
    Conversation,
    Message,
    NurtureEnrollment,
    NurtureSequence,
    Opportunity,
)

log = logging.getLogger("faya.nurture")

# Generic, honest step messages by goal, personalized with the contact/opportunity title.
_STEP_TEXT = {
    "engagement": "سلام؛ خوشحالیم که با فایاتک در ارتباطید. این هفته یک نکته کاربردی در حوزه «{theme}» برایتان آماده کرده‌ایم.",
    "education": "سلام؛ برای تصمیم بهتر دربارهٔ «{theme}»، چند نکتهٔ کوتاه و کاربردی آماده کرده‌ایم که می‌تواند مسیر پروژه را شفاف‌تر کند.",
    "reactivation": "سلام؛ مدتی از آخرین گفتگو گذشته است. اگر هنوز «{theme}» برایتان مطرح است، فایاتک آماده ادامه گفتگو و کمک است.",
    "offer": "سلام؛ فایاتک در حوزه «{theme}» راهکارهای اختصاصی ارائه می‌دهد. در صورت تمایل برای یک گفتگوی کوتاه در خدمتیم.",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def default_steps(goal: str) -> list[dict]:
    """A sensible default 3-step drip when the admin hasn't customized the sequence."""
    order = {"engagement": ["engagement", "education", "offer"],
             "education": ["education", "engagement", "offer"],
             "reactivation": ["reactivation", "offer", "engagement"],
             "offer": ["offer", "education", "engagement"]}.get(goal, ["engagement", "education", "offer"])
    return [{"order": i + 1, "delay_days": [0, 4, 10][i], "kind": k} for i, k in enumerate(order)]


def enroll(db: Session, sequence: NurtureSequence, *, customer_id: int | None = None,
           opportunity_id: int | None = None) -> NurtureEnrollment:
    steps = sequence.steps or default_steps(sequence.goal)
    enrolling = NurtureEnrollment(
        sequence_id=sequence.id, customer_id=customer_id, opportunity_id=opportunity_id,
        current_step=0, status="active", started_at=_utcnow(), next_due_at=_utcnow(),
    )
    db.add(enrolling)
    db.flush()
    db.add(ActivityLog(entity_type="nurture", entity_id=enrolling.id, action="nurture_enrolled",
                       detail={"sequence": sequence.name, "customer_id": customer_id,
                               "opportunity_id": opportunity_id}))
    db.commit()
    db.refresh(enrolling)
    return enrolling


def _theme_for(db: Session, enrollment: NurtureEnrollment) -> str:
    if enrollment.opportunity_id:
        opp = db.get(Opportunity, enrollment.opportunity_id)
        if opp:
            return opp.title[:80]
    return "خدمات فناوری فایاتک"


def _render(step: dict, theme: str) -> str:
    tmpl = _STEP_TEXT.get(step.get("kind", "engagement"), _STEP_TEXT["engagement"])
    return tmpl.format(theme=theme)


def _has_inbound_reply(db: Session, enrollment: NurtureEnrollment) -> bool:
    if not enrollment.opportunity_id:
        return False
    conv = db.scalar(select(Conversation).where(Conversation.opportunity_id == enrollment.opportunity_id)
                    .order_by(Conversation.id.desc()).limit(1))
    if not conv:
        return False
    return bool(db.scalar(select(Message).where(
        Message.conversation_id == conv.id, Message.direction == "inbound",
        Message.created_at >= enrollment.started_at).limit(1)))


def run_due_nurtures(db: Session) -> dict:
    """Advance enrollments whose next step is due. Produces step content; send is human-gated."""
    from app.services.notifications import notify_role

    summary = {"due": 0, "advanced": 0, "completed": 0, "stopped": 0, "escalated": 0, "errors": []}
    now = _utcnow()
    dues = db.scalars(select(NurtureEnrollment).where(
        NurtureEnrollment.status == "active",
        NurtureEnrollment.next_due_at.is_not(None),
        NurtureEnrollment.next_due_at <= now)).all()
    summary["due"] = len(dues)
    for en in dues:
        seq = db.get(NurtureSequence, en.sequence_id)
        if not seq or not seq.is_active:
            en.status = "stopped"
            summary["stopped"] += 1
            continue
        opp = db.get(Opportunity, en.opportunity_id) if en.opportunity_id else None
        if opp and opp.stage in ("won", "lost", "archived"):
            en.status = "stopped"
            en.finished_at = now
            summary["stopped"] += 1
            continue
        if seq.stop_on_reply and _has_inbound_reply(db, en):
            en.status = "stopped"
            en.finished_at = now
            summary["stopped"] += 1
            continue

        steps = seq.steps or default_steps(seq.goal)
        idx = en.current_step
        if idx >= len(steps):
            en.status = "completed"
            en.finished_at = now
            summary["completed"] += 1
            continue
        step = steps[idx]
        theme = _theme_for(db, en)
        text = _render(step, theme)

        # Sending to a live audience stays human-gated (no verified auto-nurture publisher today).
        en.last_message = text
        en.sent_count += 1
        en.current_step += 1
        notify_role(db, "sales_manager", "urgent_task",
                    f"پیام پرورش سرنخ آماده ارسال — {theme[:40]}", text[:400],
                    link=f"/opportunities/{opp.id}" if opp else "/marketing", urgency="normal")
        nxt = steps[en.current_step] if en.current_step < len(steps) else None
        if nxt is None:
            en.status = "completed"
            en.finished_at = now
            summary["completed"] += 1
            en.next_due_at = None
        else:
            en.status = "active"
            en.next_due_at = now + timedelta(days=max(0, int(nxt.get("delay_days", 0))))
            summary["advanced"] += 1
        db.add(ActivityLog(entity_type="nurture", entity_id=en.id, action="nurture_step",
                           detail={"step": idx + 1, "kind": step.get("kind"), "status": en.status}))
    db.commit()
    return summary
