"""Timing-aware scheduler tests.

Core invariants under test:
- recommend_slot uses a *measured* window when real publish history exists, otherwise a neutral,
  clearly-labelled fallback (never a fabricated performance claim).
- schedule_approved_queue only touches content a human already APPROVED, delegates through the gated
  schedule_content, sets scheduled_at, and NEVER publishes (published_at stays None).
- preview_schedule writes nothing; same-channel pieces are spread across distinct in-horizon slots.
- The HTTP API exposes status/preview/plan with the same marketing:write gate as other writes.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.db.models import Campaign, ContentPiece, MarketingMetric, User


def _campaign(db, name="کمپین زمان‌بند") -> Campaign:
    c = Campaign(name=name, objective="lead_gen", status="active", theme="طراحی سایت",
                 services=["فروشگاه اینترنتی"], channels=["test"])
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _approved(db, c, *, title="تأییدشده", channel="test", scheduled_at=None, status="approved"):
    p = ContentPiece(campaign_id=c.id, channel_key=channel, kind="social_post", title=title,
                     body="متن آمادهٔ انتشار برای زمان‌بندی", hashtags=[], status=status,
                     approved_at=datetime(2026, 1, 1, tzinfo=timezone.utc), scheduled_at=scheduled_at)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _publish_with_metrics(db, c, *, at, channel="test", leads=0, eng=0, imp=0) -> ContentPiece:
    p = ContentPiece(campaign_id=c.id, channel_key=channel, kind="social_post", title="منتشرشده",
                     body="متن", hashtags=[], status="published", published_at=at)
    db.add(p)
    db.commit()
    db.refresh(p)
    db.add(MarketingMetric(campaign_id=c.id, content_piece_id=p.id, channel_key=channel,
                           impressions=imp, engagements=eng, leads=leads,
                           recorded_at=at, source="import"))
    db.commit()
    return p


# --------------------------------------------------------------------------- recommend_slot
def test_recommend_slot_fallback_when_no_history(db):
    from app.services import marketing_timing
    from app.services.marketing_scheduler import FALLBACK_HOUR, FALLBACK_WEEKDAY, recommend_slot
    c = _campaign(db)
    rec = recommend_slot(db, channel_key="test", campaign_id=c.id,
                         after=datetime(2026, 1, 7, 12, tzinfo=timezone.utc), tz_name="UTC")
    assert rec["basis"] == "fallback"
    assert rec["window"]["weekday"] == FALLBACK_WEEKDAY
    local = rec["when"].astimezone(marketing_timing._zone("UTC"))
    assert local.weekday() == FALLBACK_WEEKDAY and local.hour == FALLBACK_HOUR
    assert rec["when"] >= datetime(2026, 1, 7, 12, tzinfo=timezone.utc)


def test_recommend_slot_uses_measured_window(db):
    from app.services import marketing_timing
    from app.services.marketing_scheduler import recommend_slot
    c = _campaign(db)
    _publish_with_metrics(db, c, at=datetime(2025, 12, 1, 8, tzinfo=timezone.utc),
                          leads=1, eng=5, imp=100)
    window = marketing_timing.best_window(db, campaign_id=c.id, channel_key="test", tz_name="UTC")
    assert window  # real signal exists
    rec = recommend_slot(db, channel_key="test", campaign_id=c.id,
                         after=datetime(2026, 1, 7, 12, tzinfo=timezone.utc), tz_name="UTC")
    assert rec["basis"] == "timing"
    assert rec["window"]["weekday"] == window["weekday"]
    assert rec["window"]["hour"] == window["hour"]
    local = rec["when"].astimezone(marketing_timing._zone("UTC"))
    assert local.weekday() == window["weekday"] and local.hour == window["hour"]


# --------------------------------------------------------------------------- schedule_approved_queue
def test_schedule_only_touches_approved_and_never_publishes(db):
    from app.services.marketing_scheduler import schedule_approved_queue
    c = _campaign(db)
    approved = _approved(db, c, title="آماده")
    awaiting = _approved(db, c, title="در انتظار", status="awaiting_approval")
    summary = schedule_approved_queue(db, campaign_id=c.id, horizon_days=14, limit=10, tz_name="UTC")
    assert summary["scheduled"] == 1
    assert approved.id in summary["scheduled_ids"]
    db.refresh(approved)
    assert approved.status == "scheduled" and approved.scheduled_at is not None
    assert approved.published_at is None  # scheduling is not publishing
    db.refresh(awaiting)
    assert awaiting.status == "awaiting_approval" and awaiting.scheduled_at is None


def test_schedule_is_idempotent(db):
    from app.services.marketing_scheduler import schedule_approved_queue
    c = _campaign(db)
    _approved(db, c, title="یکبار")
    assert schedule_approved_queue(db, campaign_id=c.id, horizon_days=14, limit=10, tz_name="UTC")["scheduled"] == 1
    second = schedule_approved_queue(db, campaign_id=c.id, horizon_days=14, limit=10, tz_name="UTC")
    assert second["scheduled"] == 0  # already scheduled -> excluded from the queue


def test_preview_writes_nothing(db):
    from app.services.marketing_scheduler import preview_schedule
    c = _campaign(db)
    p = _approved(db, c, title="پیش‌نمایش")
    out = preview_schedule(db, campaign_id=c.id, horizon_days=14, limit=10, tz_name="UTC")
    assert out["counts"]["proposed"] == 1
    assert out["items"][0]["status"] == "proposed" and out["items"][0]["when"] is not None
    db.refresh(p)
    assert p.status == "approved" and p.scheduled_at is None  # preview must be side-effect free


def test_preview_spreads_same_channel_distinct_slots(db):
    from app.services.marketing_scheduler import preview_schedule
    c = _campaign(db)
    _approved(db, c, title="الف")
    _approved(db, c, title="ب")
    out = preview_schedule(db, campaign_id=c.id, horizon_days=30, limit=10, tz_name="UTC")
    times = [r["when"] for r in out["items"] if r["status"] == "proposed"]
    assert len(times) == 2 and len(set(times)) == 2  # distinct instants, not stacked


def test_beyond_horizon_is_not_scheduled(db):
    from app.services.marketing_scheduler import schedule_approved_queue
    c = _campaign(db)
    p = _approved(db, c, title="خارج از افق")
    # Fixed Wednesday 12:00 UTC + 1-day horizon; neutral fallback targets the *next* Tuesday 11:00
    # (≈6 days out) so it falls outside the horizon and must not be scheduled.
    summary = schedule_approved_queue(db, campaign_id=c.id, from_dt=datetime(2026, 1, 7, 12, tzinfo=timezone.utc),
                                      horizon_days=1, limit=10, tz_name="UTC")
    assert summary["scheduled"] == 0 and summary["skipped_beyond_horizon"] == 1
    db.refresh(p)
    assert p.status == "approved" and p.scheduled_at is None


# --------------------------------------------------------------------------- scheduler_status
def test_scheduler_status_shape(db):
    from app.services.marketing_scheduler import scheduler_status
    c = _campaign(db)
    _approved(db, c, title="در صف")
    st = scheduler_status(db, tz_name="UTC")
    assert st["pending_count"] >= 1
    assert st["pending"][0]["channel_key"] == "test"
    assert "has_timing_data" in st and "timezone" in st


# --------------------------------------------------------------------------- HTTP API
def test_api_scheduler_endpoints():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    assert client.get("/api/marketing/scheduler/status", headers=H).status_code == 200
    rp = client.get("/api/marketing/scheduler/preview", headers=H)
    assert rp.status_code == 200
    assert "items" in rp.json() and "counts" in rp.json()
    rplan = client.post("/api/marketing/scheduler/plan", headers=H, json={"horizon_days": 14, "limit": 10})
    assert rplan.status_code == 200, rplan.text
    assert "scheduled" in rplan.json() and "basis_counts" in rplan.json()


def test_api_readonly_cannot_plan(db):
    from app.core.security import hash_password
    from tests.test_api import client, _H, _login
    db.add(User(username="sch_ro", email="sch_ro@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="readonly"))
    db.commit()
    H = _H(_login({"username": "sch_ro", "password": "Passw0rd!"}))
    assert client.get("/api/marketing/scheduler/status", headers=H).status_code == 200
    r = client.post("/api/marketing/scheduler/plan", headers=H, json={})
    assert r.status_code == 403
