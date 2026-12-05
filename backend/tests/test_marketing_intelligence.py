"""Tests for the marketing-intelligence expansion: angle learning, repurposing, reports and the
offline CSV metrics import. The invariants under test:

- Learning and reporting are driven ONLY by real per-piece metrics; with no imported data they produce
  no priority and report zero — the agent never fabricates performance.
- Repurposed pieces are re-fits of the same verified text and still land at the human-approval gate.
- Import stores exactly what the CSV says and rejects malformed rows instead of guessing.
- A `case` boost can never smuggle in an unverified case-study angle.
"""
from __future__ import annotations

from sqlalchemy import select

from app.db.models import ContentPiece, MarketingMetric
from tests.test_marketing import _mk_approved_piece, _mk_campaign


def _piece(db, c, *, angle="offer", status="approved", channel_key="test", body=None):
    p = ContentPiece(campaign_id=c.id, channel_key=channel_key, kind="social_post",
                     title="تیتر تست", body=body or ("متن محتوای تستی " * 6), hashtags=[],
                     angle=angle, engine="local-rules", status=status)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


# --------------------------------------------------------------------- angle learning
def test_angle_ranking_and_best_from_real_metrics(db):
    from app.services.marketing_learning import angle_ranking, best_angle
    c = _mk_campaign(db)
    p = _piece(db, c, angle="offer")
    db.add(MarketingMetric(campaign_id=c.id, content_piece_id=p.id, channel_key="test",
                           impressions=100, clicks=20, engagements=5, leads=3, source="import"))
    db.commit()
    ranked = angle_ranking(db, c.id)
    assert ranked and ranked[0]["angle"] == "offer"
    assert ranked[0]["ctr_pct"] == 20.0
    assert ranked[0]["leads"] == 3
    assert best_angle(db, c.id) == "offer"


def test_best_angle_none_without_signal(db):
    from app.services.marketing_learning import best_angle
    c = _mk_campaign(db)
    _piece(db, c)  # piece but no metrics
    assert best_angle(db, c.id) is None
    assert best_angle(db) is None


def test_next_angle_boost_weights_winner_without_fabricating_case(db):
    from app.ai.marketing_engine import ANGLES, next_angle
    # boost "offer" doubles its frequency across the deterministic rotation
    seen = [next_angle(1, i, has_case=False, boost="offer") for i in range(20)]
    assert seen.count("offer") == 2 * seen.count("myth_bust")
    # a case boost is ignored when there is no verified portfolio (never invents a case study)
    with_case = [next_angle(1, i, has_case=False, boost="case") for i in range(20)]
    assert "case" not in with_case
    assert set(with_case) <= set(ANGLES)


def test_generation_prefers_boosted_angle(db):
    from app.services.marketing import generate_for_campaign
    from app.services.marketing_learning import best_angle
    c = _mk_campaign(db)
    c.goal_pieces = 20
    db.commit()
    winner = _piece(db, c, angle="how_to")
    db.add(MarketingMetric(campaign_id=c.id, content_piece_id=winner.id, channel_key="test",
                           impressions=500, clicks=10, leads=0, source="import"))
    db.commit()
    assert best_angle(db, c.id) == "how_to"
    pieces = generate_for_campaign(db, c, channel_keys=["test"], count=5)
    assert any(p.angle == "how_to" for p in pieces)


# --------------------------------------------------------------------- repurposing
def test_repurpose_creates_gate_compliant_variants(db):
    from app.services.marketing_repurpose import repurpose_piece
    c = _mk_campaign(db)
    src = _mk_approved_piece(db, c, "test")
    assert src.status == "approved"
    created = repurpose_piece(db, src, ["website_blog", "telegram_channel", "test"])  # same-channel skipped
    keys = {p.channel_key for p in created}
    assert keys == {"website_blog", "telegram_channel"}
    for p in created:
        assert p.status in ("awaiting_approval", "draft")
        assert p.published_at is None
        assert p.engine == "local-rules"
        assert p.source_insight["repurposed_from"] == src.id
        assert p.body  # same message reused
    assert all(p.status != "published" for p in created)


def test_repurpose_unknown_channel_is_skipped(db):
    from app.services.marketing_repurpose import repurpose_piece
    c = _mk_campaign(db)
    src = _mk_approved_piece(db, c, "test")
    created = repurpose_piece(db, src, ["nope_channel"])
    assert created == []


def test_repurpose_respects_blog_char_budget(db):
    from app.ai.marketing_engine import CHANNEL_SPECS
    from app.services.marketing_repurpose import repurpose_piece
    c = _mk_campaign(db)
    long_body = "کلمه " * 2000  # way over telegram budget
    src = _piece(db, c, angle="offer", status="approved", body=long_body)
    created = repurpose_piece(db, src, ["telegram_channel"])
    assert created
    limit = CHANNEL_SPECS["telegram_channel"]["max_chars"]
    assert len(created[0].body) <= limit + 1


# --------------------------------------------------------------------- reports
def test_campaign_report_shape_and_honest_rec(db):
    from app.services.marketing_reports import campaign_report
    c = _mk_campaign(db)
    _piece(db, c, status="awaiting_approval", angle="offer")
    report = campaign_report(db, c.id)
    assert report["campaign"]["id"] == c.id
    assert report["funnel"]["awaiting_approval"] >= 1
    assert report["engagement"]["impressions"] == 0
    assert report["angles"] == []  # no per-piece metrics yet -> no angle priority
    texts = " ".join(r["text"] for r in report["recommendations"])
    assert "تأیید" in texts          # action: pending approvals
    assert "وارد" in texts           # nudge: import metrics (honest about missing data)


def test_campaign_report_missing_campaign(db):
    from app.services.marketing_reports import campaign_report
    assert campaign_report(db, 999999) is None


def test_reports_summary_counts_campaigns(db):
    from app.services.marketing_reports import reports_summary
    c = _mk_campaign(db, name="کمپین گزارش")
    _piece(db, c, status="published", angle="offer")
    s = reports_summary(db)
    assert any(row["id"] == c.id and row["published"] >= 1 for row in s["campaigns"])
    assert "angles" in s and "engagement" in s


# --------------------------------------------------------------------- csv import
def test_import_metrics_persists_real_rows(db):
    from app.services.marketing_import import import_metrics_csv
    c = _mk_campaign(db)
    p = _piece(db, c, angle="offer")
    csv_text = f"content_piece_id,impressions,clicks,leads\n{p.id},1000,40,2\n"
    out = import_metrics_csv(db, csv_text)
    assert out["accepted"] == 1 and out["rejected"] == 0
    m = db.scalar(select(MarketingMetric).where(MarketingMetric.content_piece_id == p.id))
    assert m and m.impressions == 1000 and m.leads == 2
    assert m.campaign_id == c.id and m.channel_key == "test"  # inherited from the piece
    assert m.source == "import"


def test_import_rejects_bad_rows_never_guesses(db):
    from app.services.marketing_import import import_metrics_csv
    c = _mk_campaign(db)
    p = _piece(db, c, angle="offer")
    csv_text = (
        "content_piece_id,impressions,clicks,leads\n"
        f"{p.id},500,10,1\n"          # ok
        f"{p.id},-5,10,0\n"           # negative -> reject
        f"{p.id},0,0,0\n"             # all zero -> reject
        "999999,10,10,1\n"            # unknown piece id -> reject
    )
    out = import_metrics_csv(db, csv_text)
    assert out["accepted"] == 1
    assert out["rejected"] == 3
    assert len(out["errors"]) == 3
    assert db.scalar(select(MarketingMetric).where(MarketingMetric.impressions == -5)) is None


def test_import_dry_run_writes_nothing(db):
    from app.services.marketing_import import import_metrics_csv
    c = _mk_campaign(db)
    p = _piece(db, c, angle="offer")
    out = import_metrics_csv(db, f"content_piece_id,impressions\n{p.id},777\n", dry_run=True)
    assert out["accepted"] == 1 and out["dry_run"] is True
    assert db.scalars(select(MarketingMetric).where(MarketingMetric.impressions == 777)).all() == []


def test_import_missing_reference_column_rejected(db):
    from app.services.marketing_import import import_metrics_csv
    out = import_metrics_csv(db, "impressions,clicks\n100,10\n")
    assert out["accepted"] == 0 and out["errors"]


# --------------------------------------------------------------------- HTTP API
def test_api_import_then_angles_then_report():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    rc = client.post("/api/marketing/campaigns", headers=H,
                     json={"name": "کمپین هوشمند", "theme": "اپ", "services": ["سیستم CRM"],
                           "channels": ["test"], "status": "active", "goal_pieces": 5})
    cid = rc.json()["id"]
    rp = client.post(f"/api/marketing/campaigns/{cid}/generate", headers=H,
                     json={"channel_keys": ["test"], "count": 1})
    pid = rp.json()[0]["id"]
    csv_text = f"content_piece_id,impressions,clicks,leads\n{pid},2000,60,4\n"
    rimp = client.post("/api/marketing/metrics/import", headers=H, json={"csv": csv_text, "dry_run": False})
    assert rimp.status_code == 200, rimp.text
    assert rimp.json()["accepted"] == 1
    rang = client.get(f"/api/marketing/analytics/angles?campaign_id={cid}", headers=H)
    assert rang.status_code == 200
    assert rang.json() and rang.json()[0]["impressions"] == 2000
    rrep = client.get(f"/api/marketing/reports/campaign/{cid}", headers=H)
    assert rrep.status_code == 200
    assert rrep.json()["angles"][0]["angle"] == rang.json()[0]["angle"]


def test_api_repurpose_enters_gate():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    rc = client.post("/api/marketing/campaigns", headers=H,
                     json={"name": "بازاستفاده", "channels": ["test"], "status": "active"})
    cid = rc.json()["id"]
    rp = client.post(f"/api/marketing/campaigns/{cid}/generate", headers=H,
                     json={"channel_keys": ["test"], "count": 1})
    pid = rp.json()[0]["id"]
    client.post(f"/api/marketing/content/{pid}/approve", headers=H, json={})
    rr = client.post(f"/api/marketing/content/{pid}/repurpose", headers=H,
                     json={"channels": ["telegram_channel", "website_blog"]})
    assert rr.status_code == 200, rr.text
    for c in rr.json():
        assert c["status"] in ("awaiting_approval", "draft")


def test_api_admin_can_import_dry_run():
    from tests.test_api import client, _H, _login
    H = _H(_login())
    r = client.post("/api/marketing/metrics/import", headers=H,
                    json={"csv": "campaign_id,impressions\n1,10\n", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["accepted"] == 1


def test_api_readonly_cannot_import_or_repurpose(db):
    from app.core.security import hash_password
    from app.db.models import User
    from tests.test_api import client, _H, _login
    db.add(User(username="intel_ro", email="intel_ro@fayatech.local",
                password_hash=hash_password("Passw0rd!"), role="readonly"))
    db.commit()
    H = _H(_login({"username": "intel_ro", "password": "Passw0rd!"}))
    r_imp = client.post("/api/marketing/metrics/import", headers=H,
                        json={"csv": "campaign_id,impressions\n1,10\n", "dry_run": True})
    assert r_imp.status_code == 403
    r_rep = client.post("/api/marketing/content/1/repurpose", headers=H, json={"channels": ["test"]})
    assert r_rep.status_code == 403
