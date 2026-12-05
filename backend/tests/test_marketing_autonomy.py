"""Tests for the autonomous marketing expansion: best-time-to-post suggestions, the content-idea
backlog and the weekly digest. Invariants under test:

- Posting windows are derived ONLY from pieces that were really published AND had real metrics
  recorded; with no measured publish history the result is empty (never a fabricated "best hour").
- Ideas are harvested from real rows (opportunities + active keywords), deduplicated so rescans are
  idempotent, and turning an idea into content goes through the same quality + approval gate as any
  other draft (lands at awaiting_approval/draft, never published).
- The weekly digest only reports counts backed by real rows and is delivered through the notification
  service; a write-gated action is refused for roles without marketing:write.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db.models import (
    ContentIdea,
    ContentPiece,
    MarketingMetric,
    Notification,
)
from tests.test_marketing import _channel, _mk_campaign


def _pub(db, c, *, at, channel="test", angle="offer"):
    p = ContentPiece(campaign_id=c.id, channel_key=channel, kind="social_post",
                     title="تیتر زمان‌بندی", body="متن محتوای منتشرشده برای سنجش زمان " * 4,
                     hashtags=[], angle=angle, engine="local-rules", status="published",
                     published_at=at)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


# --------------------------------------------------------------------- A. best time to post
def test_posting_windows_empty_without_data(db):
    from app.services.marketing_timing import posting_windows, timing_insights
    assert posting_windows(db) == []
    ins = timing_insights(db)
    assert ins["has_data"] is False
    assert "ثبت نشده" in ins["note"]


def test_posting_windows_ignore_publish_without_metrics(db):
    from app.services.marketing_timing import posting_windows
    c = _mk_campaign(db)
    _pub(db, c, at=datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc))  # no metric row -> weight 0
    assert posting_windows(db) == []


def test_best_window_reflects_real_signal_and_local_tz(db):
    from app.services.marketing_timing import _zone, best_window, posting_windows
    c = _mk_campaign(db)
    from app.db.models import Campaign  # noqa: F401  (import guard only)
    lo = _pub(db, c, at=datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc))
    hi = _pub(db, c, at=datetime(2026, 12, 7, 2, 0, tzinfo=timezone.utc))
    db.add(MarketingMetric(content_piece_id=lo.id, channel_key="test", impressions=50,
                           engagements=1, source="import"))
    db.add(MarketingMetric(content_piece_id=hi.id, channel_key="test", impressions=200,
                           engagements=40, leads=2, source="import"))
    db.commit()

    best = best_window(db)
    assert best is not None
    # the high-engagement publish should win
    zone = _zone(None)
    exp = _aware(hi.published_at).astimezone(zone)
    assert best["hour"] == exp.hour and best["weekday"] == exp.weekday()
    assert best["leads"] == 2 and best["weight"] > 0
    windows = posting_windows(db)
    assert windows[0]["channel_key"] == "test"


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def test_posting_windows_are_per_channel(db):
    from app.services.marketing_timing import posting_windows
    c = _mk_campaign(db, channels=("test", "telegram_channel"))
    at = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)
    a = _pub(db, c, at=at, channel="test")
    b = _pub(db, c, at=at, channel="telegram_channel")
    db.add(MarketingMetric(content_piece_id=a.id, channel_key="test", engagements=5, source="import"))
    db.add(MarketingMetric(content_piece_id=b.id, channel_key="telegram_channel", engagements=9, source="import"))
    db.commit()
    keys = {w["channel_key"] for w in posting_windows(db)}
    assert keys == {"test", "telegram_channel"}
    assert posting_windows(db, channel_key="test")[0]["channel_key"] == "test"


# --------------------------------------------------------------------- B. content ideas
def _mk_opp(db, *, title="اپلیکیشن مدیریت موجودی", score=70, stage="newly_discovered", is_duplicate=False):
    from app.db.models import Source
    from tests.conftest import make_opportunity
    src = db.scalar(select(Source).limit(1))
    if not src:
        src = Source(key="idea_src", name="Idea", name_fa="ایده")
        db.add(src)
        db.commit()
        db.refresh(src)
    return make_opportunity(db, src, title=title, score=score, stage=stage)


def test_generate_ideas_from_opportunities_and_keywords(db):
    from app.services.marketing_ideas import generate_from_sources, list_ideas
    _mk_opp(db, title="سیستم حضور و غیاب")
    out = generate_from_sources(db)
    assert out["created"]["opportunity"] >= 1
    assert out["created"]["keyword"] >= 1  # seeded active profile has include keywords
    ideas = list_ideas(db)
    srcs = {i.source for i in ideas}
    assert {"opportunity", "keyword"} <= srcs


def test_generate_ideas_is_idempotent(db):
    from app.services.marketing_ideas import generate_from_sources
    _mk_opp(db, title="پورتال سازمانی")
    # large caps so a single scan drains the whole backlog; the dedup guarantee is what we assert
    first = generate_from_sources(db, max_opportunities=500, max_keywords=500)
    assert first["created"]["opportunity"] >= 1
    assert first["created"]["keyword"] >= 1
    second = generate_from_sources(db, max_opportunities=500, max_keywords=500)
    assert second["created"]["opportunity"] == 0
    assert second["created"]["keyword"] == 0


def test_closed_opportunities_are_not_turned_into_ideas(db):
    from app.services.marketing_ideas import generate_from_sources, list_ideas
    _mk_opp(db, title="پروژهٔ بسته‌شده", stage="closed_lost")
    generate_from_sources(db)
    assert [i for i in list_ideas(db, source="opportunity") if i.title == "پروژهٔ بسته‌شده"] == []


def test_add_manual_ideas_are_unique(db):
    from app.services.marketing_ideas import add_manual
    a = add_manual(db, "ایدهٔ دستی یک")
    b = add_manual(db, "ایدهٔ دستی دو")
    assert a.id != b.id and a.source_ref != b.source_ref
    assert a.source == "manual" and b.source == "manual"


def test_set_status_and_validation(db):
    from app.services.marketing_ideas import add_manual, set_status
    idea = add_manual(db, "ایده برای رد کردن")
    set_status(db, idea, "dismissed")
    assert idea.status == "dismissed"
    import pytest
    with pytest.raises(ValueError):
        set_status(db, idea, "not_a_status")


def test_produce_from_idea_makes_gated_piece_and_marks_used(db):
    from app.services.marketing_ideas import add_manual, produce_from_idea
    c = _mk_campaign(db)
    idea = add_manual(db, "چگونه فروش را با اتوماسیون بالا ببریم")
    piece = produce_from_idea(db, idea, c, "test")
    assert piece.status in ("awaiting_approval", "draft")
    assert piece.published_at is None
    assert piece.engine == "local-rules"
    assert piece.source_insight["idea_id"] == idea.id
    assert piece.campaign_id == c.id
    db.refresh(idea)
    assert idea.status == "used"


def test_produce_from_idea_unknown_channel_raises(db):
    from app.services.marketing_ideas import add_manual, produce_from_idea
    import pytest
    c = _mk_campaign(db)
    idea = add_manual(db, "ایدهٔ بدون کانال")
    with pytest.raises(ValueError):
        produce_from_idea(db, idea, c, "no_such_channel")


# --------------------------------------------------------------------- C. weekly digest
def test_compose_digest_counts_real_rows(db):
    from app.services.marketing_digest import compose_weekly_digest
    c = _mk_campaign(db)
    _mk_opp(db)
    from app.services.marketing_ideas import add_manual
    add_manual(db, "ایدهٔ تازه")
    now = datetime.now(timezone.utc)
    p = _pub(db, c, at=now - timedelta(days=1))
    db.add(MarketingMetric(content_piece_id=p.id, channel_key="test", impressions=300,
                           engagements=12, leads=3, source="import"))
    db.commit()
    digest = compose_weekly_digest(db, days=7)
    stats = digest["stats"]
    assert stats["published"] >= 1
    assert stats["leads"] == 3
    assert stats["impressions"] == 300
    assert stats["new_ideas"] >= 1
    assert "7" in digest["title"] or "هفتگی" in digest["title"]
    assert digest["body"]


def test_compose_digest_honest_when_no_data(db):
    from app.services.marketing_digest import compose_weekly_digest
    digest = compose_weekly_digest(db, days=7)
    stats = digest["stats"]
    assert stats["leads"] == 0 and stats["impressions"] == 0
    assert "ثبت نشده" in digest["body"]  # explicitly says nothing recorded
    assert digest["stats"]["best_window"] is None


def test_send_digest_notifies_active_roles(db):
    from app.core.security import hash_password
    from app.db.models import User
    from app.services.marketing_digest import DIGEST_TYPE, send_weekly_digest
    db.add(User(username="dm_mgr", email="dm_mgr@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="sales_manager"))
    db.commit()
    result = send_weekly_digest(db)
    assert result["sent"] >= 1  # at least the seeded admin + new sales manager
    notes = db.scalars(select(Notification).where(Notification.type == DIGEST_TYPE)).all()
    assert notes
    assert all(n.link == "/marketing" for n in notes)


# --------------------------------------------------------------------- HTTP API
def test_api_ideas_scan_list_and_produce():
    from tests.test_api import client, _H, _login
    from tests import conftest  # noqa: F401  (ensures schema import order)
    H = _H(_login())
    # need seeded keywords -> run against a freshly seeded schema via the db fixture path
    rc = client.post("/api/marketing/campaigns", headers=H,
                     json={"name": "کمپین ایده", "theme": "اتوماسیون", "channels": ["test"],
                           "status": "active", "goal_pieces": 5})
    cid = rc.json()["id"]
    rscan = client.post("/api/marketing/ideas/scan", headers=H, json={})
    assert rscan.status_code == 200, rscan.text
    rlist = client.get("/api/marketing/ideas", headers=H)
    assert rlist.status_code == 200
    ideas = rlist.json()["ideas"]
    if ideas:
        rid = ideas[0]["id"]
        rpro = client.post(f"/api/marketing/ideas/{rid}/produce", headers=H,
                           json={"campaign_id": cid, "channel_key": "test"})
        assert rpro.status_code == 200, rpro.text
        assert rpro.json()["status"] in ("awaiting_approval", "draft")


def test_api_digest_preview_and_send():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    rprev = client.get("/api/marketing/digest/preview", headers=H)
    assert rprev.status_code == 200
    assert "title" in rprev.json() and "stats" in rprev.json()
    rs = client.post("/api/marketing/digest/send", headers=H)
    assert rs.status_code == 200, rs.text
    assert rs.json()["sent"] >= 1


def test_api_timing_endpoint():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    r = client.get("/api/marketing/analytics/timing", headers=H)
    assert r.status_code == 200
    body = r.json()
    assert "windows" in body and "has_data" in body


def test_api_readonly_cannot_produce_or_send(db):
    from app.core.security import hash_password
    from app.db.models import User
    from tests.test_api import client, _H, _login
    db.add(User(username="auto_ro", email="auto_ro@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="readonly"))
    db.commit()
    H = _H(_login({"username": "auto_ro", "password": "Passw0rd!"}))
    r_pro = client.post("/api/marketing/ideas/1/produce", headers=H,
                        json={"campaign_id": 1, "channel_key": "test"})
    assert r_pro.status_code == 403
    r_send = client.post("/api/marketing/digest/send", headers=H)
    assert r_send.status_code == 403
    r_scan = client.post("/api/marketing/ideas/scan", headers=H, json={})
    assert r_scan.status_code == 403
