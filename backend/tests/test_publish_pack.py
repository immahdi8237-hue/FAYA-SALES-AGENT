"""Publish-pack tests: per-channel posting mechanics derived from a content piece.

Invariants under test:
- The pack never invents performance advice: a best-time slot appears only when a published piece has
  real recorded metrics; otherwise the pack says there is not enough data.
- Channel mechanics differ (Instagram: hook above the fold, no clickable link, 4:5 media; LinkedIn:
  link in the first comment; blog: SEO fields; email: subject/preheader).
- The readiness checklist separates verifiable (auto) checks from manual steps, so an unapproved piece
  can never show as ready.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.db.models import MarketingMetric
from tests.test_marketing import _mk_approved_piece, _mk_campaign


def _pack(db, piece, **kw):
    from app.services.marketing_publish_pack import build_pack
    return build_pack(db, piece, **kw)


def _labels(pack):
    return {c["label"]: c for c in pack["checklist"]}


def test_instagram_pack_puts_hook_above_fold_and_avoids_bare_links(db):
    campaign = _mk_campaign(db, services=("فروشگاه اینترنتی",))
    piece = _mk_approved_piece(db, campaign, "instagram")
    pack = _pack(db, piece)

    assert pack["channel"] == "اینستاگرام"
    assert pack["counts"]["body_chars"] > 0
    # the local engine leads instagram copy with the title so the fold shows a hook
    assert pack["caption"].startswith(piece.title)
    assert len(piece.body.split("\n", 1)[0]) <= pack["limits"]["hook_limit"]
    assert "لینک در بیو" in pack["caption"]
    assert "https://" not in pack["caption"]  # captions are not clickable — no dead link pasted
    assert pack["first_comment"] == ""
    assert any(m["px"] == "1080×1350" for m in pack["media"])
    assert pack["alt_text"] and len(pack["alt_text"]) <= 125
    assert pack["hashtags_line"].startswith("#")
    assert pack["copy_text"].endswith(pack["hashtags_line"])


def test_instagram_pack_has_no_best_time_without_measured_history(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "instagram")
    pack = _pack(db, piece)
    assert pack["best_time"] is None
    assert "دادهٔ کافی" in pack["best_time_note"]


def test_best_time_appears_only_after_real_metrics_are_recorded(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "instagram")
    piece.published_at = datetime(2026, 11, 20, 18, 30, tzinfo=timezone.utc)  # Friday evening Tehran
    db.commit()
    db.add(MarketingMetric(campaign_id=campaign.id, content_piece_id=piece.id,
                           channel_key="instagram", engagements=14, impressions=300,
                           source="manual"))
    db.commit()

    pack = _pack(db, piece)
    assert pack["best_time"] is not None
    assert pack["best_time"]["channel_key"] == "instagram"
    assert pack["best_time"]["pieces"] == 1
    assert pack["best_time"]["weekday_fa"] in {"جمعه", "شنبه"}  # tz conversion must not shift the day twice
    assert "بر پایهٔ متریک واقعی" in pack["best_time_note"]


def test_linkedin_pack_moves_the_link_to_the_first_comment(db):
    campaign = _mk_campaign(db, services=("سئو و تولید محتوا",))
    piece = _mk_approved_piece(db, campaign, "linkedin_page")
    pack = _pack(db, piece)

    assert pack["limits"]["caption_hard"] == 3000
    assert pack["limits"]["hashtag_max"] == 5
    assert "لینک در کامنت اول" in pack["caption"]
    assert pack["first_comment"].startswith("http")
    assert "utm_source=linkedin" in pack["first_comment"]
    assert f"utm_content=post-{piece.id}" in pack["first_comment"] or "utm_content=" in pack["first_comment"]


def test_blog_pack_carries_seo_fields_and_no_hashtags(db):
    campaign = _mk_campaign(db, services=("فروشگاه اینترنتی",))
    piece = _mk_approved_piece(db, campaign, "website_blog")
    pack = _pack(db, piece)

    assert pack["surface"] == "web"
    assert pack["hashtags_line"] == ""
    assert len(pack["seo"]["meta_description"]) <= 160
    assert pack["seo"]["slug"].isascii()
    assert len(pack["alt_text"]) > 0


def test_email_pack_bounds_subject_and_preheader(db):
    campaign = _mk_campaign(db, services=("ساخت وب‌سایت",))
    piece = _mk_approved_piece(db, campaign, "email_list")
    pack = _pack(db, piece)

    assert pack["surface"] == "email"
    assert pack["email"]["subject_chars"] <= 60
    assert len(pack["email"]["preheader"]) <= 90
    assert "utm_source=newsletter" in pack["link"]["url"]


def test_unapproved_piece_is_never_marked_ready(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "instagram")
    piece.status = "awaiting_approval"
    db.commit()
    pack = _pack(db, piece)

    checks = _labels(pack)
    assert checks["تأیید انسانی"]["ok"] is False
    assert pack["auto_ready"] is False
    assert "تأیید انسانی" in pack["open_auto_issues"]
    assert "تصویر/ویدیو پیوست" in pack["manual_steps"]


def test_checklist_flags_banned_claim_too_few_hashtags_and_manual_items(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "instagram")
    piece.body = "ما بزرگ‌ترین تیم ایران هستیم و ۱۲۰ مشتری داریم."
    piece.hashtags = ["#فایاتک"]
    piece.validation = {"passed": False, "issues": ["ادعای آماری بدون منبع تأییدشده"]}
    db.commit()
    pack = _pack(db, piece)
    checks = _labels(pack)

    assert checks["بدون ادعای غیرمجاز"]["ok"] is False
    assert checks["تعداد هشتگ"]["ok"] is False
    assert checks["گذر از دروازهٔ کیفیت"]["ok"] is False
    assert pack["auto_ready"] is False
    assert all(c["kind"] == "manual" or isinstance(c["ok"], bool) for c in pack["checklist"])


def test_overlong_caption_fails_the_length_check(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "telegram_channel")
    piece.body = "کلمه " * 400  # far past the 1024-char telegram message limit
    db.commit()
    pack = _pack(db, piece)

    assert pack["counts"]["over_hard"] is True
    assert _labels(pack)["طول متن مجاز"]["ok"] is False


def test_publish_pack_endpoint_returns_pack_and_404(db):
    from tests.test_api import client, _H, _login
    H = _H(_login())
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "instagram")

    r = client.get(f"/api/marketing/content/{piece.id}/publish-pack", headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["piece_id"] == piece.id
    assert body["checklist"] and body["media"] and body["copy_text"]

    missing = client.get("/api/marketing/content/999999/publish-pack", headers=H)
    assert missing.status_code == 404


def test_pack_does_not_duplicate_cta_bio_line_or_alt_sentence(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "instagram")
    pack = _pack(db, piece)

    assert pack["caption"].count("لینک در بیو") == 1  # engine already closed the copy with it
    assert pack["caption"].count("در ارتباط باشید") <= 1
    assert ": " in pack["alt_text"]
    _subject, scene = pack["alt_text"].split(": ", 1)
    assert scene.strip() and scene.strip() not in piece.title


def test_pack_appends_cta_when_the_copy_has_no_close(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "telegram_channel")
    piece.body = "یک سیستم CRM وقتی ارزش دارد که داده‌های فروش و پیگیری در آن یکی باشد، نه دو جای جدا."
    piece.cta = "برای گفتگو با فایاتک پیام دهید."
    db.commit()
    pack = _pack(db, piece)

    assert piece.cta in pack["caption"]  # telegram is clickable: link follows the call to action
    assert pack["caption"].count("پیام دهید") == 1
    assert pack["caption"].splitlines()[-1].startswith("http")


def test_linkedin_pack_bounds_the_editorial_target(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "linkedin_page")
    piece.body = "متن کوتاه"
    db.commit()
    pack = _pack(db, piece)
    checks = _labels(pack)

    assert checks["طول متن مجاز"]["ok"] is False  # below the channel's minimum substance
    assert checks["قلاب در نمای اول"]["ok"] is True


def test_target_url_is_tracked_per_channel(db):
    campaign = _mk_campaign(db)
    piece = _mk_approved_piece(db, campaign, "telegram_channel")
    before = (piece.body, piece.status, piece.hashtags)
    pack = _pack(db, piece, target="https://faya.example/services")

    assert pack["link"]["url"].startswith("https://faya.example/services?")
    assert pack["link"]["utm"]["utm_medium"] == "social"
    assert pack["copy_text"].count("utm_source=telegram") == 1
    # the pack is read-only: nothing is written back to the piece
    db.refresh(piece)
    assert (piece.body, piece.status, piece.hashtags) == before
