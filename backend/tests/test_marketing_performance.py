"""P1 tranche tests: performance scoreboard, tracked links, idea demand-scoring, review escalation.

Shared invariants: everything derives from real rows, manual intent is respected (manual idea
priorities are not overwritten), and no operation here approves or publishes content.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db.models import (
    Campaign,
    ContentIdea,
    ContentPiece,
    Keyword,
    MarketingMetric,
    Notification,
    SearchProfile,
    Source,
    User,
)


def _campaign(db, name="کمپین P1") -> Campaign:
    c = Campaign(name=name, objective="lead_gen", status="active", theme="طراحی سایت",
                 services=["فروشگاه اینترنتی"], channels=["test"])
    db.add(c); db.commit(); db.refresh(c)
    return c


def _published(db, c, *, title="محتوا", channel="test", angle="offer", published_days_ago=1) -> ContentPiece:
    p = ContentPiece(campaign_id=c.id, channel_key=channel, kind="social_post", title=title,
                     body="متن", hashtags=[], status="published", angle=angle,
                     published_at=datetime.now(timezone.utc) - timedelta(days=published_days_ago))
    db.add(p); db.commit(); db.refresh(p)
    return p


def _metric(db, p, c, *, imp=0, clk=0, eng=0, leads=0, channel="test"):
    db.add(MarketingMetric(campaign_id=c.id, content_piece_id=p.id, channel_key=channel,
                           impressions=imp, clicks=clk, engagements=eng, leads=leads,
                           recorded_at=datetime.now(timezone.utc), source="import"))
    db.commit()


# ---------------------------------------------------------------- performance scoreboard
def test_scoreboard_only_measured_pieces(db):
    from app.services.marketing_performance import content_scoreboard, unmeasured_published
    c = _campaign(db)
    measured = _published(db, c, title="اندازه‌گیری‌شده")
    _metric(db, measured, c, imp=1000, clk=50, eng=80, leads=4)
    _published(db, c, title="بدون متریک")
    board = content_scoreboard(db, campaign_id=c.id)
    assert [r["piece_id"] for r in board] == [measured.id]
    assert unmeasured_published(db, campaign_id=c.id) == 1


def test_scoreboard_ranking_and_rates(db):
    from app.services.marketing_performance import content_scoreboard
    c = _campaign(db)
    a = _published(db, c, title="الف")
    _metric(db, a, c, imp=100, clk=10, eng=5, leads=0)
    b = _published(db, c, title="ب")
    _metric(db, b, c, imp=200, clk=4, eng=6, leads=3)  # dominates on leads -> higher score
    board = content_scoreboard(db, campaign_id=c.id)
    assert board[0]["piece_id"] == b.id
    assert board[0]["leads"] == 3 and board[0]["score"] > board[1]["score"]
    assert board[1]["ctr_pct"] == 10.0  # 10/100


def test_channel_roi_groups_measured(db):
    from app.services.marketing_performance import channel_roi
    c = _campaign(db)
    p = _published(db, c, channel="test")
    _metric(db, p, c, imp=100, clk=5, eng=8, leads=2, channel="test")
    rows = channel_roi(db, campaign_id=c.id)
    assert rows and rows[0]["channel_key"] == "test" and rows[0]["leads"] == 2


def test_insights_honest_when_no_data(db):
    from app.services.marketing_performance import performance_insights
    _campaign(db)
    ins = performance_insights(db)
    assert ins["has_data"] is False
    assert any("متریک" in r["text"] for r in ins["recommendations"])


def test_insights_winner_and_unmeasured(db):
    from app.services.marketing_performance import performance_insights
    c = _campaign(db)
    w = _published(db, c, title="برنده")
    _metric(db, w, c, imp=500, clk=30, eng=40, leads=6)
    _published(db, c, title="بدون متریک")
    ins = performance_insights(db, campaign_id=c.id)
    assert ins["winners"] and ins["winners"][0]["piece_id"] == w.id
    assert ins["unmeasured_published"] == 1


# ---------------------------------------------------------------- tracked (UTM) links
def test_build_url_utm_and_persian_slug_fallback(db):
    from app.services.marketing_links import build_url
    c = _campaign(db, name="کمپین فارسی")
    p = _published(db, c, angle="offer")
    out = build_url(base="https://faya.example", campaign=c, piece=p, channel_key="telegram_channel",
                    target="https://faya.example/shop")
    assert out["url"].startswith("https://faya.example/shop?")
    assert "utm_source=telegram" in out["url"]
    assert f"utm_campaign=campaign-{c.id}" in out["url"]  # non-ascii name -> slug fallback + id
    assert out["utm"]["utm_content"].endswith(f"-{p.id}")


def test_piece_links_campaign(db):
    from app.services.marketing_links import piece_links
    c = _campaign(db)
    p = _published(db, c, title="لینک‌دار")
    r = piece_links(db, campaign_id=c.id, base_url="https://faya.example")
    assert r["campaign_name"] == c.name and len(r["links"]) == 1
    assert r["links"][0]["piece_id"] == p.id and "utm_medium" in r["links"][0]["url"]


def test_piece_links_missing_campaign(db):
    from app.services.marketing_links import piece_links
    assert piece_links(db, campaign_id=999999).get("error") == "campaign_not_found"


# ---------------------------------------------------------------- idea demand-scoring
def _kwidea(db, c, text, *, status="new"):
    i = ContentIdea(title=text, source="keyword", source_ref=text, campaign_id=c.id, status=status)
    db.add(i); db.commit(); db.refresh(i)
    return i


def test_keyword_demand_scoring(db):
    from app.services.marketing_ideas import score_backlog
    c = _campaign(db)
    hot = _kwidea(db, c, "طراحی سایت")
    cold = _kwidea(db, c, "خدمات کم")
    # two active profiles seek the hot term, one seeks the cold term
    for name, terms in (("p1", ["طراحی سایت", "خدمات کم"]), ("p2", ["طراحی سایت"])):
        prof = SearchProfile(name=name, is_active=True, priority=5, service_category="web")
        db.add(prof); db.commit(); db.refresh(prof)
        for t in terms:
            db.add(Keyword(search_profile_id=prof.id, kind="include", text=t))
    db.commit()
    score_backlog(db, campaign_id=c.id)
    db.refresh(hot); db.refresh(cold)
    assert hot.priority > cold.priority and hot.priority >= 30


def test_manual_ideas_not_rescored(db):
    from app.services.marketing_ideas import add_manual, score_backlog
    c = _campaign(db)
    m = add_manual(db, "ایدهٔ دستی", campaign_id=c.id, priority=42)
    score_backlog(db, campaign_id=c.id)
    db.refresh(m)
    assert m.priority == 42 and m.source == "manual"


def test_auto_queue_top_promotes_by_priority(db):
    from app.services.marketing_ideas import auto_queue_top
    c = _campaign(db)
    for text, pr in (("a", 10), ("b", 90), ("c", 50), ("d", 30)):
        _kwidea(db, c, text)
        db.execute(ContentIdea.__table__.update().where(ContentIdea.title == text).values(priority=pr))
    db.commit()
    out = auto_queue_top(db, n=2, campaign_id=c.id)
    assert out["count"] == 2
    queued = db.scalars(select(ContentIdea).where(ContentIdea.status == "queued")).all()
    assert {q.title for q in queued} == {"b", "c"}


# ---------------------------------------------------------------- review SLA escalation
def test_escalation_reminds_and_escalates_with_dedup(db):
    from app.core.security import hash_password
    from app.services.marketing_health import escalate_review_sla
    # escalation targets two roles; ensure both have an active recipient in this fresh schema.
    db.add(User(username="p1_mgr", email="p1_mgr@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="sales_manager", is_active=True))
    db.commit()
    c = _campaign(db)
    old = ContentPiece(campaign_id=c.id, channel_key="test", kind="social_post", title="معوق",
                       body="متن", hashtags=[], status="awaiting_approval",
                       created_at=datetime.now(timezone.utc) - timedelta(days=5))
    db.add(old); db.commit()
    first = escalate_review_sla(db)
    assert first["reminded"] >= 1 and first["escalated"] >= 1
    types = {n.type for n in db.query(Notification).filter(
        Notification.type.in_(["review_reminder", "review_escalation"])).all()}
    assert types == {"review_reminder", "review_escalation"}
    second = escalate_review_sla(db)  # quiet window -> deduped, no new notifications
    assert second["reminded"] == 0 and second["escalated"] == 0
    db.refresh(old)
    assert old.status == "awaiting_approval"  # the gate is untouched


# ---------------------------------------------------------------- HTTP API
def test_api_performance_and_links():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    rc = client.post("/api/marketing/campaigns", headers=H,
                     json={"name": "کمپین API", "theme": "اپ", "services": ["CRM"],
                           "channels": ["test"], "status": "active"})
    cid = rc.json()["id"]
    assert client.get("/api/marketing/performance/insights", headers=H).status_code == 200
    assert client.get("/api/marketing/performance/content", headers=H).status_code == 200
    assert client.get("/api/marketing/performance/channels", headers=H).status_code == 200
    rl = client.get(f"/api/marketing/links?campaign_id={cid}", headers=H)
    assert rl.status_code == 200 and "links" in rl.json()
    assert client.get("/api/marketing/links?campaign_id=999999", headers=H).status_code == 404


def test_api_readonly_blocked_writes(db):
    from app.core.security import hash_password
    from tests.test_api import client, _H, _login
    db.add(User(username="p1_ro", email="p1_ro@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="readonly"))
    db.commit()
    H = _H(_login({"username": "p1_ro", "password": "Passw0rd!"}))
    assert client.get("/api/marketing/performance/insights", headers=H).status_code == 200
    assert client.post("/api/marketing/ideas/score", headers=H).status_code == 403
    assert client.post("/api/marketing/ideas/auto-queue", headers=H, json={}).status_code == 403
    assert client.post("/api/marketing/health/escalate", headers=H).status_code == 403
