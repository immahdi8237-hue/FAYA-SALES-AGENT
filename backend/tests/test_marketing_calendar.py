"""Editorial-calendar tests: cadence-based planning (idempotent), gate-compliant slot filling,
lifecycle sync reflecting the human-approval/publish gates, the calendar_view shape, and the
autopilot plan+fill leg. The invariant under test throughout is that the calendar *plans and
drafts* only — it never approves or publishes on its own.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.db.models import CalendarSlot, ContentPiece, MarketingChannel
from tests.conftest import arun
from tests.test_marketing import _mk_approved_piece, _mk_campaign, _one_user


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _count(db, model, **where) -> int:
    stmt = select(func.count()).select_from(model)
    for col, val in where.items():
        stmt = stmt.where(getattr(model, col) == val)
    return db.scalar(stmt)


def _plan(db, c, *, days=21, cadence=7):
    from app.services.marketing_calendar import plan_campaign
    c.cadence_days = cadence
    db.commit()
    return plan_campaign(db, c, days=days)


# --------------------------------------------------------------------- planning
def test_plan_lays_slots_on_cadence(db):
    c = _mk_campaign(db, channels=("test",))
    slots = _plan(db, c, days=21, cadence=7)
    assert len(slots) >= 3
    for s in slots:
        assert s.status == "empty"
        assert s.content_piece_id is None
        assert s.channel_key == "test"
    dates = sorted({_aware(s.slot_date).date() for s in slots})
    for a, b in zip(dates, dates[1:]):
        assert (b - a).days == 7


def test_plan_is_idempotent(db):
    c = _mk_campaign(db, channels=("test",))
    first = _plan(db, c, days=21, cadence=7)
    before = _count(db, CalendarSlot)
    second = _plan(db, c, days=21, cadence=7)
    after = _count(db, CalendarSlot)
    assert second == []
    assert before == after
    assert len(first) >= 3


def test_plan_resolves_all_enabled_channels_when_unspecified(db):
    c = _mk_campaign(db, channels=())  # empty -> fall back to enabled channels
    slots = _plan(db, c, days=14, cadence=7)
    keys = {s.channel_key for s in slots}
    active_keys = {ch.key for ch in db.scalars(
        select(MarketingChannel).where(MarketingChannel.is_enabled.is_(True))).all()}
    assert keys and keys <= active_keys


# --------------------------------------------------------------------- filling
def test_fill_slot_respects_approval_gate(db):
    from app.services.marketing_calendar import fill_slot
    c = _mk_campaign(db, channels=("test",))
    c.goal_pieces = 10
    db.commit()
    slots = _plan(db, c)
    piece = fill_slot(db, slots[0])
    assert piece is not None
    assert piece.status in ("awaiting_approval", "draft")
    assert piece.published_at is None
    db.refresh(slots[0])
    assert slots[0].status == "filled" and slots[0].content_piece_id == piece.id
    # filling again returns the same live piece, no duplicate
    again = fill_slot(db, slots[0])
    assert again.id == piece.id
    assert _count(db, ContentPiece, campaign_id=c.id) == 1


def test_fill_empty_slots_honors_goal_pieces(db):
    from app.services.marketing_calendar import fill_empty_slots
    c = _mk_campaign(db, channels=("test",))
    c.goal_pieces = 2
    db.commit()
    _plan(db, c, days=28, cadence=7)
    out = fill_empty_slots(db, through=datetime.now(timezone.utc) + timedelta(days=40), limit=10)
    assert out["filled"] == 2
    assert out["skipped_goal_met"] >= 1
    produced = db.scalars(select(ContentPiece).where(ContentPiece.campaign_id == c.id)).all()
    assert len(produced) == 2
    assert all(p.status != "published" for p in produced)


# --------------------------------------------------------------------- sync
def test_sync_schedules_then_reflects_publish(db):
    from app.services.marketing import approve_content
    from app.services.marketing_calendar import fill_slot, sync_slot_statuses
    c = _mk_campaign(db, channels=("test",))
    c.goal_pieces = 5
    db.commit()
    slots = _plan(db, c)
    piece = fill_slot(db, slots[0])
    _mk_approved_piece(db, c)  # exercise the approve machinery on an independent piece
    approved = approve_content(db, piece, _one_user(db))
    assert approved.status in ("approved", "draft")
    if approved.status == "approved":
        out = sync_slot_statuses(db)
        assert out["scheduled"] >= 1
        db.refresh(slots[0])
        assert slots[0].status == "scheduled"
        # a human publish reflected back onto the slot
        approved.status = "published"
        approved.published_at = datetime.now(timezone.utc)
        db.commit()
        sync_slot_statuses(db)
        db.refresh(slots[0])
        assert slots[0].status == "published"


def test_sync_cancels_slot_for_rejected_piece(db):
    from app.services.marketing_calendar import fill_slot, sync_slot_statuses
    c = _mk_campaign(db, channels=("test",))
    c.goal_pieces = 5
    db.commit()
    slots = _plan(db, c)
    piece = fill_slot(db, slots[0])
    piece.status = "rejected"
    db.commit()
    out = sync_slot_statuses(db)
    assert out["cancelled"] >= 1
    db.refresh(slots[0])
    assert slots[0].status == "cancelled"


# --------------------------------------------------------------------- view + autopilot
def test_calendar_view_shape(db):
    from app.services.marketing_calendar import calendar_view
    c = _mk_campaign(db, channels=("test",))
    _plan(db, c, days=14, cadence=7)
    view = calendar_view(db)
    assert set(view) >= {"from", "to", "counts", "slots"}
    assert {"empty", "filled", "scheduled", "published", "cancelled"} <= set(view["counts"])
    assert view["counts"]["empty"] >= 1
    row = view["slots"][0]
    assert set(row) >= {"id", "campaign_id", "campaign_name", "channel_key", "slot_date",
                        "angle", "status", "piece_title", "piece_status"}


def test_plan_and_fill_active_never_publishes(db):
    from app.services.marketing_autopilot import run_marketing_cycle
    c = _mk_campaign(db, channels=("test",))
    c.goal_pieces = 3
    db.commit()
    summary = arun(run_marketing_cycle(db))
    assert "calendar" in summary
    cal = summary["calendar"]
    assert cal["campaigns"] >= 1
    assert cal["planned"] >= 1 or cal["filled"] >= 1
    for p in db.scalars(select(ContentPiece).where(ContentPiece.campaign_id == c.id)).all():
        assert p.status != "published"
