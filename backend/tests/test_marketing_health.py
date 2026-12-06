"""Marketing-line health tests.

Invariants under test:
- Blockers are derived ONLY from real rows; a clean/seeded pipeline with no stuck work reports healthy.
- Each blocker fires exactly for its real condition and not otherwise.
- The nudge step notifies roles but NEVER approves, publishes, or changes content state (gates intact).
- HTTP API exposes the summary read-only and gates the nudge behind marketing:write.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app.db.models import Campaign, ContentPiece, MarketingChannel, Notification, User


def _campaign(db, name="کمپین سلامت", status="active") -> Campaign:
    c = Campaign(name=name, objective="lead_gen", status=status, theme="طراحی سایت",
                 services=["فروشگاه اینترنتی"], channels=["test"])
    db.add(c); db.commit(); db.refresh(c)
    return c


def _piece(db, c, *, status="draft", channel="test", created_at=None, scheduled_at=None, published_at=None):
    p = ContentPiece(campaign_id=c.id, channel_key=channel, kind="social_post", title=f"{status} نمونه",
                     body="متن تستی برای ارزیابی سلامت خط", hashtags=[], status=status,
                     scheduled_at=scheduled_at, published_at=published_at)
    if created_at is not None:
        p.created_at = created_at
    db.add(p); db.commit(); db.refresh(p)
    return p


def _codes(blockers):
    return {b["code"] for b in blockers}


# --------------------------------------------------------------------- detection
def test_idle_campaign_detected(db):
    from app.services.marketing_health import detect_blockers
    c = _campaign(db, name="کمپین بی‌کار")
    codes = _codes(detect_blockers(db))
    assert "idle_campaign" in codes


def test_review_backlog_severity_ages(db):
    from app.services.marketing_health import detect_blockers
    c = _campaign(db)
    _piece(db, c, status="awaiting_approval", created_at=datetime.now(timezone.utc) - timedelta(days=5))
    b = next((x for x in detect_blockers(db) if x["code"] == "review_backlog"), None)
    assert b and b["severity"] == "high" and b["count"] == 1


def test_stuck_scheduled_when_no_autopublish(db):
    from app.services.marketing_health import detect_blockers
    c = _campaign(db)  # auto_publish default False
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    _piece(db, c, status="scheduled", scheduled_at=past)
    assert "stuck_scheduled" in _codes(detect_blockers(db))


def test_not_stuck_when_auto_and_verified(db):
    from app.services.marketing_health import detect_blockers
    c = _campaign(db)
    c.auto_publish = True
    db.commit()
    test_ch = db.scalar(select(MarketingChannel).where(MarketingChannel.key == "test"))
    test_ch.is_enabled = True
    test_ch.verified_capabilities = {"publish": {"tested_at": "now", "evidence": "test"}}
    db.commit()
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    _piece(db, c, status="scheduled", channel="test", scheduled_at=past)
    assert "stuck_scheduled" not in _codes(detect_blockers(db))


def test_unverified_channel_with_queue(db):
    from app.services.marketing_health import detect_blockers
    real = db.scalar(select(MarketingChannel).where(MarketingChannel.key == "email_list"))
    real.is_enabled = True
    real.verified_capabilities = {}
    db.commit()
    c = _campaign(db)
    _piece(db, c, status="approved", channel="email_list")
    assert "unverified_channel" in _codes(detect_blockers(db))


def test_unmeasured_published(db):
    from app.services.marketing_health import detect_blockers
    c = _campaign(db)
    _piece(db, c, status="published", published_at=datetime.now(timezone.utc) - timedelta(days=1))
    b = next((x for x in detect_blockers(db) if x["code"] == "unmeasured_published"), None)
    assert b and b["count"] == 1


# --------------------------------------------------------------------- summary + nudge
def test_healthy_when_clean(db):
    from app.services.marketing_health import health_summary
    db.execute(delete(ContentPiece))
    db.execute(delete(Campaign))
    db.commit()
    s = health_summary(db)
    assert s["healthy"] is True and s["score"] == 100 and s["blockers"] == []


def test_score_drops_with_blockers(db):
    from app.services.marketing_health import health_summary
    c = _campaign(db)
    _piece(db, c, status="awaiting_approval", created_at=datetime.now(timezone.utc) - timedelta(days=9))
    s = health_summary(db)
    assert s["score"] < 100 and s["healthy"] is False and s["level"] != "سالم"


def test_nudge_notifies_but_changes_nothing(db):
    from app.services.marketing_health import nudge_blockers
    c = _campaign(db)
    p = _piece(db, c, status="awaiting_approval", created_at=datetime.now(timezone.utc) - timedelta(days=9))
    out = nudge_blockers(db, roles=("admin",), min_severity="high")
    assert out["notified"] >= 1 and "review_backlog" in out["blockers"]
    notes = db.query(Notification).filter(Notification.type == "marketing_health").all()
    assert notes
    db.refresh(p)
    assert p.status == "awaiting_approval"  # the human gate is untouched by a nudge


# --------------------------------------------------------------------- HTTP API
def test_api_health_and_nudge():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    r = client.get("/api/marketing/health", headers=H)
    assert r.status_code == 200
    body = r.json()
    assert "score" in body and "blockers" in body and "counts" in body
    rn = client.post("/api/marketing/health/nudge", headers=H, json={"min_severity": "high"})
    assert rn.status_code == 200, rn.text
    assert "notified" in rn.json()


def test_api_readonly_cannot_nudge(db):
    from app.core.security import hash_password
    from tests.test_api import client, _H, _login
    db.add(User(username="health_ro", email="health_ro@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="readonly"))
    db.commit()
    H = _H(_login({"username": "health_ro", "password": "Passw0rd!"}))
    assert client.get("/api/marketing/health", headers=H).status_code == 200
    assert client.post("/api/marketing/health/nudge", headers=H, json={}).status_code == 403
