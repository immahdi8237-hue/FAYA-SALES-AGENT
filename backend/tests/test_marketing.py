"""Marketing-line tests: offline content honesty, the publish approval/verification gate,
nurture stepping, analytics from real records only, and the marketing HTTP API.

Core invariants under test:
- The local engine is the default generator and never fabricates numeric/absolute claims.
- Nothing publishes without human approval; a channel only auto-publishes when its `publish`
  capability is verified (test channel) — real/unverified channels are staged, never faked.
- Analytics report only what was recorded (zero audience numbers when nothing was imported).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db.models import Campaign, ContentPiece, MarketingChannel, NurtureSequence, Source, User
from tests.conftest import arun


def _channel(db, key):
    return db.scalar(select(MarketingChannel).where(MarketingChannel.key == key))


def _one_user(db):
    return db.scalar(select(User).limit(1))


def _mk_campaign(db, *, name="کمپین تست", objective="lead_gen", status="active",
                 theme="طراحی سایت فروشگاهی", services=("فروشگاه اینترنتی",), channels=("test",)) -> Campaign:
    c = Campaign(name=name, objective=objective, status=status, theme=theme,
                 services=list(services), channels=list(channels))
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _mk_approved_piece(db, campaign, channel_key="test"):
    from app.ai import marketing_engine as me
    from app.services.marketing import _make_piece, approve_content
    channel = _channel(db, channel_key)
    context = me.build_campaign_context(db, campaign)
    context["audience"] = campaign.audience or {}
    piece = _make_piece(db, campaign, channel, context, "problem_solution", 0, False)
    return approve_content(db, piece, _one_user(db))


# --------------------------------------------------------------------- content generation
def test_local_generation_is_default_and_honest(db):
    from app.ai import marketing_engine as me
    from app.services.marketing import generate_for_campaign
    c = _mk_campaign(db)
    pieces = generate_for_campaign(db, c, channel_keys=["test"], count=2)
    assert len(pieces) == 2
    for p in pieces:
        assert p.engine == "local-rules"
        assert isinstance(p.validation, dict) and "passed" in p.validation
        assert p.status in ("awaiting_approval", "draft")
        assert p.published_at is None
        for banned in me.BANNED_MARKETING_PHRASES:
            assert banned not in p.body


def test_gate_routes_to_approval_not_published(db):
    from app.services.marketing import generate_for_campaign
    c = _mk_campaign(db)
    pieces = generate_for_campaign(db, c, channel_keys=["test"], count=1)
    assert pieces and all(p.status in ("awaiting_approval", "draft") for p in pieces)


def test_approve_revalidate_blocks_failing_content(db):
    from app.ai.marketing_engine import CHANNEL_SPECS
    from app.services.marketing import approve_content
    c = _mk_campaign(db)
    limit = CHANNEL_SPECS.get("test", {}).get("max_chars", 4000)
    p = ContentPiece(campaign_id=c.id, channel_key="test", kind="social_post",
                     title="تیتر", body="ک" * (limit + 500), hashtags=[], status="awaiting_approval")
    db.add(p)
    db.commit()
    db.refresh(p)
    out = approve_content(db, p, _one_user(db))
    assert out.status == "draft"  # cannot approve content that fails the gate


# --------------------------------------------------------------------- distribution gate
def test_unapproved_cannot_publish(db):
    from app.services.distribution import publish_piece
    c = _mk_campaign(db)
    p = ContentPiece(campaign_id=c.id, channel_key="test", kind="social_post",
                     title="خام", body="متن تستی که هنوز تأیید نشده است برای درگاه", hashtags=[],
                     status="draft")
    db.add(p)
    db.commit()
    db.refresh(p)
    dist = arun(publish_piece(db, p, None, mode="manual"))
    assert dist.status == "skipped"
    assert "تأیید" in dist.error_detail
    db.refresh(p)
    assert p.status == "draft"


def test_approved_publishes_on_verified_test_channel(db):
    from app.services.distribution import publish_piece
    c = _mk_campaign(db)
    p = _mk_approved_piece(db, c, "test")
    assert p.status == "approved"
    dist = arun(publish_piece(db, p, None, mode="manual"))
    assert dist.status == "confirmed"
    db.refresh(p)
    assert p.status == "published" and p.published_at is not None
    assert dist.external_ref.startswith("test:")


def test_approved_real_channel_without_verification_is_staged(db):
    from app.services.distribution import publish_piece
    email = _channel(db, "email_list")
    email.is_enabled = True
    email.verified_capabilities = {}
    db.commit()
    c = _mk_campaign(db)
    p = _mk_approved_piece(db, c, "email_list")
    dist = arun(publish_piece(db, p, None, mode="manual"))
    assert dist.status == "skipped"
    assert "تأیید نشده" in dist.error_detail
    db.refresh(p)
    assert p.status == "approved"  # stays approved, awaiting a human to publish manually


def test_run_due_publishes_only_auto_verified(db):
    from app.services.distribution import run_due_distributions
    from app.services.marketing import schedule_content
    c = _mk_campaign(db)
    c.auto_publish = True
    db.commit()
    p = _mk_approved_piece(db, c, "test")
    schedule_content(db, p, datetime.now(timezone.utc) - timedelta(minutes=1))
    summary = arun(run_due_distributions(db))
    assert summary["due"] >= 1 and summary["published"] >= 1


# --------------------------------------------------------------------- nurture
def test_nurture_enroll_and_step(db):
    from app.services.nurture import default_steps, enroll, run_due_nurtures
    seq = NurtureSequence(name="سکوئنس تست", goal="engagement", channel_key="test",
                          steps=default_steps("engagement"), is_active=True, stop_on_reply=True)
    db.add(seq)
    db.commit()
    db.refresh(seq)
    en = enroll(db, seq)
    assert en.status == "active" and en.current_step == 0
    s1 = run_due_nurtures(db)
    assert s1["advanced"] == 1
    db.refresh(en)
    assert en.current_step == 1 and en.sent_count == 1
    assert en.last_message and "فایاتک" in en.last_message
    assert run_due_nurtures(db)["advanced"] == 0  # second step not due yet


def test_nurture_stops_on_terminal_stage(db):
    from app.db.models import Opportunity
    from app.services.nurture import default_steps, enroll, run_due_nurtures
    from app.services.normalization import normalize_text
    src = db.scalar(select(Source).limit(1))
    opp = Opportunity(source_id=src.id, external_ref="o1", title="پروژه",
                      title_normalized=normalize_text("پروژه"), description_raw="x",
                      description_normalized="x", url="u", stage="won")
    db.add(opp)
    db.commit()
    db.refresh(opp)
    seq = NurtureSequence(name="s", goal="engagement", channel_key="test",
                          steps=default_steps("engagement"))
    db.add(seq)
    db.commit()
    db.refresh(seq)
    en = enroll(db, seq, opportunity_id=opp.id)
    assert run_due_nurtures(db)["stopped"] == 1
    db.refresh(en)
    assert en.status == "stopped"


# --------------------------------------------------------------------- analytics honesty
def test_engagement_is_zero_without_records(db):
    from app.services.marketing_analytics import engagement, marketing_overview
    eng = engagement(db)
    assert eng["impressions"] == 0 and eng["leads"] == 0 and eng["ctr_pct"] == 0.0
    ov = marketing_overview(db)
    assert "funnel" in ov and "channels" in ov


def test_channel_breakdown_counts_pieces(db):
    from app.services.marketing_analytics import channel_breakdown
    c = _mk_campaign(db)
    _mk_approved_piece(db, c, "test")
    rows = channel_breakdown(db)
    test_row = next((r for r in rows if r["channel"] == "test"), None)
    assert test_row and test_row["pieces"] >= 1


# --------------------------------------------------------------------- autopilot
def test_marketing_cycle_respects_gates(db):
    from app.services.marketing_autopilot import run_marketing_cycle
    c = _mk_campaign(db)
    c.goal_pieces = 3
    db.commit()
    summary = arun(run_marketing_cycle(db))
    assert summary["campaigns"] >= 1
    for p in db.scalars(select(ContentPiece).where(ContentPiece.campaign_id == c.id)).all():
        assert p.status != "published"


# --------------------------------------------------------------------- HTTP API
def test_api_channels_seeded_and_creds_hidden():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    r = client.get("/api/marketing/channels", headers=H)
    assert r.status_code == 200
    keys = {c["key"] for c in r.json()}
    assert {"telegram_channel", "email_list", "website_blog", "test"} <= keys
    assert all("has_credentials" in c and "encrypted_credentials" not in c for c in r.json())


def test_api_full_content_flow():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    rc = client.post("/api/marketing/campaigns", headers=H,
                     json={"name": "کمپین API", "theme": "اپلیکیشن سازمانی",
                           "services": ["سیستم CRM"], "channels": ["test"], "status": "active"})
    assert rc.status_code == 201, rc.text
    cid = rc.json()["id"]
    rg = client.post(f"/api/marketing/campaigns/{cid}/generate", headers=H,
                     json={"channel_keys": ["test"], "count": 1})
    assert rg.status_code == 200, rg.text
    pieces = rg.json()
    assert pieces and pieces[0]["engine"] in ("local-rules", "ai")
    pid = pieces[0]["id"]
    rp_bad = client.post(f"/api/marketing/content/{pid}/publish", headers=H)
    assert rp_bad.json()["status"] == "skipped"
    ra = client.post(f"/api/marketing/content/{pid}/approve", headers=H, json={})
    assert ra.json()["status"] in ("approved", "draft")
    if ra.json()["status"] == "approved":
        rp = client.post(f"/api/marketing/content/{pid}/publish", headers=H)
        assert rp.json()["status"] == "confirmed"
        assert rp.json()["content_status"] == "published"


def test_api_analytics_ok():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    r = client.get("/api/marketing/analytics", headers=H)
    assert r.status_code == 200
    assert r.json()["engagement"]["impressions"] == 0


def test_api_employee_cannot_approve(db):
    from app.core.security import hash_password
    from tests.test_api import client, _H, _login
    db.add(User(username="mk_emp", email="mk_emp@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="employee"))
    db.commit()
    H = _H(_login({"username": "mk_emp", "password": "Passw0rd!"}))
    rc = client.post("/api/marketing/content", headers=H,
                     json={"title": "تیتر کوتاه", "body": "متن محتوای تستی برای ارزیابی درگاه.",
                           "channel_key": "test"})
    assert rc.status_code == 201, rc.text
    pid = rc.json()["id"]
    ra = client.post(f"/api/marketing/content/{pid}/approve", headers=H, json={})
    assert ra.status_code == 403
