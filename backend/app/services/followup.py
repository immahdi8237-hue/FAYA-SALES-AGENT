"""Follow-up engine (spec §18): scheduled, contextual, policy-limited follow-ups.

Follow-ups only run when explicitly enabled in the automation policy. They stop after a
customer reply or after max_followups attempts, and escalate when the customer showed
interest but stalled.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Conversation,
    FollowUp,
    Message,
    Opportunity,
    Proposal,
    Source,
    Submission,
)

log = logging.getLogger("faya.followup")


def _ensure_aware(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime(2000, 1, 1, tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def schedule_followups(db: Session) -> int:
    """Create pending follow-up tasks for submitted proposals without a customer reply."""
    from app.services.automation import resolve_policy

    created = 0
    submissions = db.scalars(select(Submission).where(Submission.status == "confirmed")).all()
    for sub in submissions:
        opp = db.get(Opportunity, sub.opportunity_id)
        if not opp or opp.stage in ("won", "lost", "archived", "under_negotiation", "meeting_scheduled"):
            continue
        source = db.get(Source, opp.source_id)
        policy = resolve_policy(db, source)
        if not policy.followup_enabled:
            continue
        conv = db.scalar(select(Conversation)
                         .where(Conversation.opportunity_id == opp.id)
                         .order_by(Conversation.id.desc()).limit(1))
        if conv:
            replied = db.scalar(select(Message).where(
                Message.conversation_id == conv.id, Message.direction == "inbound",
                Message.sent_at > (sub.submitted_at or sub.created_at)).limit(1))
            if replied:
                continue  # customer answered — no follow-up
            if conv.human_takeover:
                continue
        existing = db.scalars(select(FollowUp).where(
            FollowUp.opportunity_id == opp.id,
            FollowUp.status.in_(["pending", "sent"]))).all()
        sent_count = sum(1 for f in existing if f.status == "sent")
        if sent_count >= policy.max_followups:
            continue
        if any(f.status == "pending" for f in existing):
            continue
        attempt = sent_count + 1
        intervals = policy.followup_intervals_hours or [48, 96]
        hours = intervals[min(attempt - 1, len(intervals) - 1)]
        base = max(_ensure_aware(sub.submitted_at or sub.created_at),
                   max((_ensure_aware(f.sent_at or f.due_at) for f in existing if f.sent_at), default=_ensure_aware(None)))
        due = base + timedelta(hours=hours)
        if due <= datetime.now(timezone.utc):
            due = datetime.now(timezone.utc) + timedelta(minutes=5)
        db.add(FollowUp(opportunity_id=opp.id, conversation_id=conv.id if conv else None,
                        attempt_no=attempt, due_at=due,
                        policy_snapshot={"intervals": intervals, "max": policy.max_followups}))
        created += 1
    db.commit()
    return created


async def run_due_followups(db: Session) -> dict:
    """Process due follow-ups: generate contextual message, send only if platform verified."""
    from app.ai.agents.conversation import draft_followup
    from app.connectors.registry import get_connector
    from app.services.notifications import notify_role

    summary = {"due": 0, "sent": 0, "escalated": 0, "skipped": 0, "errors": []}
    now = datetime.now(timezone.utc)
    dues = db.scalars(select(FollowUp).where(FollowUp.status == "pending",
                                             FollowUp.due_at <= now)).all()
    summary["due"] = len(dues)
    for fu in dues:
        opp = db.get(Opportunity, fu.opportunity_id) if fu.opportunity_id else None
        if not opp or opp.stage in ("won", "lost", "archived"):
            fu.status = "cancelled"
            continue
        proposal = db.scalar(select(Proposal).where(Proposal.opportunity_id == opp.id,
                                                     Proposal.status == "submitted")
                             .order_by(Proposal.id.desc()).limit(1))
        history = ""
        if fu.conversation_id:
            msgs = db.scalars(select(Message).where(Message.conversation_id == fu.conversation_id)
                              .order_by(Message.id.desc()).limit(10)).all()
            history = "\n".join(f"{m.direction}: {m.content[:200]}" for m in reversed(msgs))
        text = await draft_followup(db, opp, proposal, fu.attempt_no,
                                    (fu.policy_snapshot or {}).get("max", 2), history)
        if not text:
            fu.status = "escalated"
            fu.result = "تولید پیام پیگیری ممکن نشد — ارجاع به انسان"
            notify_role(db, "sales_manager", "urgent_task",
                        f"پیگیری دستی لازم است — {opp.title[:60]}",
                        "تولید خودکار پیام پیگیری ممکن نشد یا AI پیکربندی نشده است.",
                        link=f"/opportunities/{opp.id}")
            summary["escalated"] += 1
            continue
        source = db.get(Source, opp.source_id)
        verified = (source.verified_capabilities or {}).get("send_reply") if source else None
        if not verified:
            fu.status = "pending"
            fu.message = text
            fu.result = "آماده ارسال — قابلیت ارسال پیام این منبع تأیید نشده؛ نیازمند اقدام انسانی"
            summary["skipped"] += 1
            notify_role(db, "sales_manager", "urgent_task",
                        f"پیگیری آماده ارسال (دستی) — {opp.title[:50]}", text[:300],
                        link=f"/opportunities/{opp.id}")
            continue
        try:
            from app.db.models import ConnectedAccount
            account = db.scalar(select(ConnectedAccount)
                                .where(ConnectedAccount.source_id == source.id,
                                       ConnectedAccount.status == "active").limit(1))
            connector = get_connector(source, account)
            conv = db.get(Conversation, fu.conversation_id) if fu.conversation_id else None
            result = await connector.send_reply(conv.external_ref if conv else opp.external_ref, text)
            if result.success:
                fu.status = "sent"
                fu.sent_at = datetime.now(timezone.utc)
                fu.message = text
                summary["sent"] += 1
                if conv:
                    db.add(Message(conversation_id=conv.id, direction="outbound_ai",
                                   content=text, status="sent", sent_at=fu.sent_at))
            else:
                fu.result = result.error or "ارسال ناموفق"
                summary["errors"].append(fu.result)
        except Exception as exc:
            log.exception("followup send failed")
            fu.result = f"{type(exc).__name__}: {exc}"[:500]
            summary["errors"].append(fu.result)
    db.commit()
    return summary
