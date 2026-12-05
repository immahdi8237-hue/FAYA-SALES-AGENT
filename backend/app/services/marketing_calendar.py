"""Marketing editorial calendar — plan, fill and track publishing slots ahead of time.

The calendar turns "generate when due" into a structured plan: for each campaign it lays out
(campaign, channel, date) slots on the campaign cadence, then fills empty slots with gate-compliant
drafts produced by the *local* engine. It deliberately never approves or publishes on its own:

- Filling a slot produces a ContentPiece that lands at the human-approval gate (awaiting_approval /
  draft), exactly like manual generation — nothing is auto-approved.
- Once a human approves a piece, sync_slot_statuses can schedule it to its planned slot_date and,
  later, reflect the published outcome. Actual publishing still obeys the channel-verification gate.
- Angles rotate deterministically (same seed as the content engine) so the plan is reproducible and
  offline; no fabricated claims enter the pipeline because the pieces come from marketing_engine.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    ActivityLog,
    CalendarSlot,
    Campaign,
    ContentPiece,
    MarketingChannel,
)

log = logging.getLogger("faya.marketing_calendar")

DEFAULT_LOOKAHEAD_DAYS = 21


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def channel_keys_for(db: Session, campaign: Campaign, channels: list[str] | None = None) -> list[str]:
    """Resolve the campaign's channels; empty campaign.channels -> all enabled channels."""
    keys = channels or (campaign.channels or [])
    if keys:
        return list(dict.fromkeys(keys))  # de-dupe, keep order
    active = db.scalars(select(MarketingChannel).where(MarketingChannel.is_enabled.is_(True))).all()
    return [c.key for c in active]


def existing_slot_dates(db: Session, campaign_id: int, channel_key: str) -> set[str]:
    rows = db.scalars(select(CalendarSlot.slot_date).where(
        CalendarSlot.campaign_id == campaign_id, CalendarSlot.channel_key == channel_key,
        CalendarSlot.status != "cancelled")).all()
    return {_aware(r).date().isoformat() for r in rows}


def plan_campaign(db: Session, campaign: Campaign, *, start: datetime | None = None,
                  days: int = DEFAULT_LOOKAHEAD_DAYS, channels: list[str] | None = None) -> list[CalendarSlot]:
    """Lay out upcoming (channel, date) slots on the campaign cadence within [start, start+days].

    Idempotent: a (campaign, channel, date) that already has a live slot is not duplicated.
    Slots are created as `empty` only — this plans work, it does not produce or publish content.
    """
    from app.ai import marketing_engine as me
    from app.services import marketing_learning

    start = _aware(start or _utcnow())
    window_end = start + timedelta(days=max(1, days))
    cadence = timedelta(days=max(1, campaign.cadence_days or 7))
    context = me.build_campaign_context(db, campaign)
    has_case = bool(context.get("has_case"))
    boost = marketing_learning.best_angle(db, campaign.id)
    produced = db.scalar(select(func.count()).select_from(ContentPiece).where(
        ContentPiece.campaign_id == campaign.id)) or 0

    created: list[CalendarSlot] = []
    for key in channel_keys_for(db, campaign, channels):
        taken = existing_slot_dates(db, campaign.id, key)
        cursor = start
        while cursor <= window_end:
            date_key = cursor.date().isoformat()
            if date_key not in taken:
                angle = me.next_angle(campaign.id, produced, has_case, boost=boost)
                slot = CalendarSlot(campaign_id=campaign.id, channel_key=key,
                                    slot_date=cursor.replace(hour=9, minute=0, second=0, microsecond=0),
                                    angle=angle, status="empty")
                db.add(slot)
                db.flush()
                created.append(slot)
                taken.add(date_key)
                produced += 1
            cursor += cadence
    db.add(ActivityLog(entity_type="campaign", entity_id=campaign.id, action="calendar_planned",
                       detail={"slots": len(created), "window_days": days}))
    db.commit()
    return created


def fill_slot(db: Session, slot: CalendarSlot, *, record_activity: bool = True) -> ContentPiece | None:
    """Produce a gate-compliant ContentPiece for one empty slot and attach it.

    Never approves/publishes — the piece follows the same quality + human-approval gate as manual
    generation. Returns the existing piece if the slot is already filled with a live one.
    """
    from app.ai import marketing_engine as me
    from app.services import marketing_learning
    from app.services.marketing import _make_piece

    if slot.content_piece_id:
        existing = db.get(ContentPiece, slot.content_piece_id)
        if existing:
            return existing
    campaign = db.get(Campaign, slot.campaign_id)
    channel = db.scalar(select(MarketingChannel).where(MarketingChannel.key == slot.channel_key))
    if not campaign or not channel:
        slot.status = "cancelled"
        slot.note = "کمپین یا کانال اسلات حذف شده است"
        db.commit()
        return None

    context = me.build_campaign_context(db, campaign)
    context["audience"] = campaign.audience or {}
    produced = db.scalar(select(func.count()).select_from(ContentPiece).where(
        ContentPiece.campaign_id == campaign.id)) or 0
    angle = slot.angle or me.next_angle(campaign.id, produced, bool(context.get("has_case")),
                                        boost=marketing_learning.best_angle(db, campaign.id))
    piece = _make_piece(db, campaign, channel, context, angle, produced, record_activity)
    slot.content_piece_id = piece.id
    slot.status = "filled"
    db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_from_calendar",
                       detail={"slot_id": slot.id, "channel": slot.channel_key, "angle": angle}))
    db.commit()
    db.refresh(piece)
    return piece


def fill_empty_slots(db: Session, *, through: datetime | None = None, limit: int = 10,
                     campaign_id: int | None = None) -> dict:
    """Fill upcoming empty slots (bounded), respecting each campaign's remaining goal_pieces."""
    from app.services.marketing import produced_count

    through = _aware(through) if through else _utcnow() + timedelta(days=7)
    stmt = select(CalendarSlot).where(CalendarSlot.status == "empty",
                                      CalendarSlot.slot_date <= through)
    if campaign_id:
        stmt = stmt.where(CalendarSlot.campaign_id == campaign_id)
    slots = db.scalars(stmt.order_by(CalendarSlot.slot_date.asc(), CalendarSlot.id.asc())).all()

    summary = {"filled": 0, "skipped_goal_met": 0, "piece_ids": []}
    for slot in slots[: max(0, limit)]:
        campaign = db.get(Campaign, slot.campaign_id)
        if not campaign:
            continue
        remaining = max(0, (campaign.goal_pieces or 0) - produced_count(db, campaign.id))
        if remaining <= 0:
            summary["skipped_goal_met"] += 1
            continue
        piece = fill_slot(db, slot)
        if piece:
            summary["filled"] += 1
            summary["piece_ids"].append(piece.id)
    return summary


def sync_slot_statuses(db: Session) -> dict:
    """Reflect content lifecycle onto slots; schedule approved pieces to their planned slot_date.

    Only touches slots bound to a real piece. Scheduling here does NOT publish — publishing remains
    gated by the channel verification check in the distribution service.
    """
    from app.services.marketing import schedule_content

    out = {"scheduled": 0, "published": 0, "cancelled": 0}
    slots = db.scalars(select(CalendarSlot).where(
        CalendarSlot.content_piece_id.is_not(None),
        CalendarSlot.status.in_(["filled", "scheduled"]))).all()
    for slot in slots:
        piece = db.get(ContentPiece, slot.content_piece_id)
        if not piece:
            slot.status = "cancelled"
            out["cancelled"] += 1
            continue
        if piece.status == "published":
            if slot.status != "published":
                slot.status = "published"
            out["published"] += 1
        elif piece.status == "scheduled":
            slot.status = "scheduled"
        elif piece.status == "approved":
            try:
                schedule_content(db, piece, _aware(slot.slot_date), slot.channel_key)
                slot.status = "scheduled"
                out["scheduled"] += 1
            except ValueError:
                pass
        elif piece.status == "rejected":
            slot.status = "cancelled"
            out["cancelled"] += 1
    db.commit()
    return out


def plan_and_fill_active(db: Session, *, lookahead_days: int = DEFAULT_LOOKAHEAD_DAYS,
                         max_fill: int = 5) -> dict:
    """Autopilot leg: ensure active campaigns have a rolling plan, then fill a bounded number of slots."""
    summary = {"campaigns": 0, "planned": 0, "filled": 0, "skipped_goal_met": 0, "sync": {}}
    campaigns = db.scalars(select(Campaign).where(Campaign.status == "active")).all()
    summary["campaigns"] = len(campaigns)
    for campaign in campaigns:
        has_slots = db.scalar(select(func.count()).select_from(CalendarSlot).where(
            CalendarSlot.campaign_id == campaign.id, CalendarSlot.status != "cancelled")) or 0
        if not has_slots:
            summary["planned"] += len(plan_campaign(db, campaign, days=lookahead_days))
    fill = fill_empty_slots(db, through=_utcnow() + timedelta(days=lookahead_days), limit=max_fill)
    summary["filled"] = fill["filled"]
    summary["skipped_goal_met"] = fill["skipped_goal_met"]
    summary["sync"] = sync_slot_statuses(db)
    return summary


def calendar_view(db: Session, *, start: datetime | None = None, end: datetime | None = None,
                  campaign_id: int | None = None) -> dict:
    start = _aware(start) if start else _utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    end = _aware(end) if end else start + timedelta(days=DEFAULT_LOOKAHEAD_DAYS)
    stmt = select(CalendarSlot).where(CalendarSlot.slot_date >= start, CalendarSlot.slot_date <= end)
    if campaign_id:
        stmt = stmt.where(CalendarSlot.campaign_id == campaign_id)
    slots = db.scalars(stmt.order_by(CalendarSlot.slot_date.asc(), CalendarSlot.id.asc())).all()

    camp_names: dict[int, str] = {}
    rows = []
    counts = {"empty": 0, "filled": 0, "scheduled": 0, "published": 0, "cancelled": 0}
    for s in slots:
        if s.campaign_id not in camp_names:
            c = db.get(Campaign, s.campaign_id)
            camp_names[s.campaign_id] = c.name if c else ""
        piece = db.get(ContentPiece, s.content_piece_id) if s.content_piece_id else None
        counts[s.status] = counts.get(s.status, 0) + 1
        rows.append({
            "id": s.id, "campaign_id": s.campaign_id, "campaign_name": camp_names[s.campaign_id],
            "channel_key": s.channel_key, "slot_date": _aware(s.slot_date).isoformat(),
            "angle": s.angle, "status": s.status, "note": s.note,
            "content_piece_id": s.content_piece_id,
            "piece_title": piece.title if piece else "",
            "piece_status": piece.status if piece else "",
        })
    return {"from": start.isoformat(), "to": end.isoformat(), "counts": counts, "slots": rows}
