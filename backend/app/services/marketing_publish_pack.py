"""Channel-specific "publish pack": everything a human needs to actually post one approved piece.

The content studio produces the copy, but posting well is platform mechanics: Instagram captions are
not clickable, LinkedIn suppresses external links in the body, a blog post needs a meta description,
an email needs a subject under ~60 chars. This module turns one `ContentPiece` into a per-channel
checklist + copy-ready text blocks, derived only from data we already have (the piece, its campaign's
tracked link, and *real* publish/metric history for the best-time suggestion).

Honesty rules: the numbers here are structural limits published by the platforms, not performance
claims. A time slot is only suggested when real engagement history backs it; otherwise the pack says
there is not enough data. Manual items (attach the image, paste into the scheduler) are flagged
`kind="manual"` so the UI never shows a green tick for something the agent cannot verify.
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------- platform specs
# Limits are the platform's own published constraints. hard = posting fails above it,
# target = editorial budget, hook = characters visible before the fold/"…بیشتر".
CHANNEL_PACKS: dict[str, dict] = {
    "instagram": dict(
        display="اینستاگرام", surface="social",
        caption_hard=2200, caption_target=1800, min_chars=100, hook_limit=125,
        hashtag_min=5, hashtag_max=15, hashtag_recommend=8,
        clickable_links=False, link_action="bio",
        link_note="لینک در کپشن اینستاگرام کلیک‌پذیر نیست؛ لینک ردیابی‌شده را در بیو یا استوری بگذارید.",
        media=[
            dict(label="پست عمودی", ratio="4:5", px="1080×1350", note="بیشترین فضای صفحهٔ گوشی"),
            dict(label="پست مربعی", ratio="1:1", px="1080×1080", note="در پروفایل بهتر چیده می‌شود"),
            dict(label="Reels", ratio="9:16", px="1080×1920", note="۱۵ تا ۳۰ ثانیه، قلاب در ۳ ثانیهٔ اول"),
            dict(label="اسلایدی (کاروسل)", ratio="4:5", px="1080×1350", note="۲ تا ۱۰ اسلاید؛ اسلاید آخر = دعوت به اقدام"),
        ],
        needs_alt=True, emoji="۲ تا ۵ ایموجی، نه پشت‌سرهم",
        cta_note="خط آخر کپشن: دعوت به ذخیره/اشتراک + راه ارتباطی.",
    ),
    "telegram_channel": dict(
        display="کانال تلگرام", surface="social",
        caption_hard=1024, caption_target=900, min_chars=60, hook_limit=140,
        hashtag_min=0, hashtag_max=6, hashtag_recommend=3,
        clickable_links=True, link_action="inline",
        link_note="لینک را به‌صورت متن لینک‌دار (Markup) بگذارید؛ URL خام ظاهر را شلوغ می‌کند.",
        media=[
            dict(label="تصویر", ratio="1:1 یا 16:9", px="1280×720", note="فشرده، زیر ۵ مگابایت"),
            dict(label="آلبوم", ratio="مختلط", px="—", note="تا ۱۰ فایل با یک کپشن"),
            dict(label="ویدیو", ratio="16:9", px="1280×720", note="تا ۲ دقیقه برای پست معمولی"),
        ],
        needs_alt=False, emoji="۱ تا ۳ ایموجی",
        cta_note="دکمهٔ شیشه‌ای (InlineKeyboard) برای «مشاوره بگیرید» بهترین نتیجه را می‌دهد.",
    ),
    "linkedin_page": dict(
        display="لینکدین (صفحهٔ شرکت)", surface="social",
        caption_hard=3000, caption_target=1300, min_chars=200, hook_limit=210,
        hashtag_min=3, hashtag_max=5, hashtag_recommend=4,
        clickable_links=False, link_action="comment",
        link_note="لینک خارجی در بدنهٔ پست، توزیع را کم می‌کند؛ لینک را در اولین کامنت بگذارید.",
        media=[
            dict(label="تصویر", ratio="1.91:1", px="1200×627", note="حالت افقی در فید"),
            dict(label="سند/کاروسل", ratio="1:1", px="1080×1080", note="PDF تا ۱۰ صفحه، بالاترین تعامل"),
            dict(label="ویدیو", ratio="1:1 یا 9:16", px="1080×1080", note="زیر ۲ دقیقه، زیرنویس لازم است"),
        ],
        needs_alt=True, emoji="حداقل — لحن رسمی",
        cta_note="سؤال پایانی برای کامنت‌گرفتن؛ لینک در کامنت اول.",
    ),
    "website_blog": dict(
        display="وب‌سایت فایاتک", surface="web",
        caption_hard=20000, caption_target=4000, min_chars=800, hook_limit=160,
        hashtag_min=0, hashtag_max=0, hashtag_recommend=0,
        clickable_links=True, link_action="inline",
        link_note="لینک ردیابی‌شده را برای CTA استفاده کنید و به ۲ صفحهٔ مرتبط داخلی لینک بدهید.",
        media=[
            dict(label="تصویر شاخص", ratio="1.91:1", px="1200×630", note="برای پیش‌نمایش شبکه‌های اجتماعی"),
            dict(label="تصویر داخلی", ratio="16:9", px="1280×720", note="با alt text واقعی"),
        ],
        needs_alt=True, emoji="در متن نباشد",
        cta_note="یک فرم/دکمهٔ تماس در انتها و یکی در میانهٔ مطلب.",
    ),
    "email_list": dict(
        display="نیوزلتر ایمیلی", surface="email",
        caption_hard=3000, caption_target=1200, min_chars=200, hook_limit=90,
        hashtag_min=0, hashtag_max=0, hashtag_recommend=0,
        clickable_links=True, link_action="button",
        link_note="یک دکمهٔ اصلی با لینک ردیابی‌شده؛ لینک‌های متعدد، نرخ کلیک را می‌شکند.",
        media=[
            dict(label="هدر ایمیل", ratio="2:1", px="1200×600", note="عرض قالب ۶۰۰ پیکسل"),
            dict(label="تصویر محتوایی", ratio="16:9", px="1200×675", note="alt برای زمانی که تصاویر بارگذاری نمی‌شوند"),
        ],
        needs_alt=True, emoji="حداکثر ۱ ایموجی در موضوع",
        cta_note="موضوع زیر ۶۰ نویسه + پیش‌نمایش (preheader) مستقل.",
    ),
    "test": dict(
        display="کانال تست", surface="social",
        caption_hard=1024, caption_target=900, min_chars=40, hook_limit=140,
        hashtag_min=0, hashtag_max=6, hashtag_recommend=3,
        clickable_links=True, link_action="inline",
        link_note="محیط تست: خروجی را بررسی کنید و روی کانال واقعی منتشر نکنید.",
        media=[dict(label="تصویر", ratio="1:1", px="1080×1080", note="اختیاری در تست")],
        needs_alt=False, emoji="آزاد",
        cta_note="در تست، صحت قالب JSON مهم‌تر از CTA است.",
    ),
}

_FALLBACK_PACK = dict(
    display="کانال", surface="other",
    caption_hard=2000, caption_target=1200, min_chars=60, hook_limit=160,
    hashtag_min=0, hashtag_max=8, hashtag_recommend=4,
    clickable_links=True, link_action="inline",
    link_note="قالب عمومی؛ محدودیت دقیق این کانال را از پنل پلتفرم تأیید کنید.",
    media=[dict(label="تصویر", ratio="1:1", px="1080×1080", note="قالب پیش‌فرض")],
    needs_alt=False, emoji="متعارف", cta_note="یک دعوت به مشخص در انتها.",
)

BANNED = ["بهترین در ایران", "بزرگ‌ترین", "قدیمی‌ترین", "تضمین ۱۰۰", "تضمین صددرصد",
          "ارزان‌ترین", "یک‌شبه", "بدون هیچ ریسکی", "همیشه اول"]

_URL_RE = re.compile(r"https?://\S+")
_SENT_RE = re.compile(r"[.!؟?\n]+")
# If the copy already closes with one of these, the pack does not paste a second call to action.
_CTA_MARKERS = ("در ارتباط باشید", "پیام دهید", "بیزینس", "تماس", "مشاوره", "خوشحال می‌شویم",
                "راه‌های ارتباطی", "دایرکت")


def spec_for(channel_key: str) -> dict:
    return CHANNEL_PACKS.get(channel_key or "", _FALLBACK_PACK)


def _first_sentence(text: str, limit: int) -> str:
    for part in _SENT_RE.split(text or ""):
        p = part.strip()
        if len(p) >= 20:
            return p[:limit].rstrip()
    return (text or "").strip()[:limit].rstrip()


def ascii_slug(text: str, *, fallback: str, max_len: int = 48) -> str:
    """SEO/URL slug. Persian has no URL-safe latin form here, so fall back to the numeric id
    instead of inventing a transliteration."""
    asciiish = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return asciiish[:max_len].rstrip("-") or fallback


def _norm(text: str) -> str:
    return re.sub(r"[^\w\u0600-\u06FF]+", "", text or "")


_META_LINE = re.compile(r"^(موضوع|—|-|🔗|نکته:)")


def alt_text_for(piece) -> str:
    """Descriptive image alt text: the piece's subject plus a body sentence that is not the title."""
    base = (piece.title or "").strip().rstrip("؟.!") or _first_sentence(piece.body or "", 70)
    base_key = _norm(base)[:40]
    scene = ""
    for part in _SENT_RE.split(piece.body or ""):
        candidate = part.strip()
        candidate_key = _norm(candidate)
        if len(candidate) < 25 or not candidate_key or _META_LINE.match(candidate):
            continue
        if candidate_key[:40] == base_key or (base_key and base_key in candidate_key):
            continue  # instagram bodies repeat the title as their first line
        scene = candidate[:110].rstrip()
        break
    alt = f"{base}: {scene}" if scene else base
    return alt[:125].rstrip()


def hook_variants(title: str, body: str) -> list[str]:
    """3 deterministic opening lines for the first frame/slide — reorders real copy, adds no claims."""
    t = (title or "").strip().rstrip("؟.!")
    lead = _first_sentence(body or "", 110)
    out = []
    if t:
        out.append(f"{t}؟")
        out.append(f"دربارهٔ {t}")
    if lead:
        out.append(lead if lead.endswith(("؟", ".")) else f"{lead}…")
    dedup: list[str] = []
    for h in out:
        if h and h not in dedup:
            dedup.append(h)
    return dedup[:3]


def _hashtags_line(tags: list[str]) -> str:
    return " ".join(t if t.startswith("#") else f"#{t}" for t in (tags or []) if t)


def _checklist(piece, spec: dict, caption: str, tags: list[str], link: dict) -> tuple[list[dict], bool]:
    items: list[dict] = []

    def auto(label: str, ok: bool, hint: str = "") -> None:
        items.append({"label": label, "ok": bool(ok), "kind": "auto", "hint": hint})

    def manual(label: str, hint: str) -> None:
        items.append({"label": label, "ok": False, "kind": "manual", "hint": hint})

    body = (piece.body or "").strip()
    auto("طول متن مجاز", len(caption) <= spec["caption_hard"] and len(body) >= spec["min_chars"],
         f"بدنه {len(body)} و کپشن {len(caption)} نویسه؛ سقف این کانال {spec['caption_hard']} "
         f"(بودجهٔ پیشنهادی {spec['caption_target']}) و حداقل {spec['min_chars']}.")
    first_line = (body.split("\n", 1)[0] if body else "")
    break_idx = body.find("\n\n")
    fold_ok = len(first_line) <= spec["hook_limit"] or (0 <= break_idx <= spec["hook_limit"])
    auto("قلاب در نمای اول", bool(first_line) and fold_ok,
         f"قبل از «…بیشتر» حداکثر {spec['hook_limit']} نویسه دیده می‌شود؛ جملهٔ اول را کوتاه‌تر کنید.")
    tag_count = len(tags or [])
    if spec["hashtag_max"] == 0:
        auto("هشتگ", tag_count == 0, "در این کانال هشتگ گذاشته نمی‌شود.")
    else:
        auto("تعداد هشتگ", spec["hashtag_min"] <= tag_count <= spec["hashtag_max"],
             f"{tag_count} هشتگ؛ پیشنهاد {spec['hashtag_recommend']} (بازه {spec['hashtag_min']}–{spec['hashtag_max']}).")
    cta_in_text = bool((piece.cta or "").strip()) or any(
        k in body for k in ("تماس", "مشاوره", "گفتگو", "پیام دهید", "در ارتباط باشید"))
    auto("دعوت به اقدام", cta_in_text, spec["cta_note"])
    if spec["clickable_links"]:
        auto("لینک ردیابی‌شده", bool(link.get("url")), "لینک UTM‌دار از همین پک کپی شود.")
    else:
        auto("لینک خام در متن نیست", not bool(_URL_RE.search(caption)), spec["link_note"])
    if spec["needs_alt"]:
        alt = alt_text_for(piece)
        auto("متن جایگزین تصویر", len(alt) >= 25, "فیلد alt را توصیفی پر کنید (این پک از عنوان و جملهٔ اول می‌سازدش).")
    flagged = [b for b in BANNED if b in f"{piece.title}\n{body}"]
    auto("بدون ادعای غیرمجاز", not flagged,
         ("عبارت‌های: " + "، ".join(flagged)) if flagged else "هیچ عبارت ممنوعه‌ای یافت نشد.")
    stats = (piece.validation or {}) if isinstance(piece.validation, dict) else {}
    gate_passed = stats.get("passed") is not False
    auto("گذر از دروازهٔ کیفیت", gate_passed,
         "؛ ".join(stats.get("issues") or []) if not gate_passed else "دروازهٔ کیفیت محتوا سبز است.")
    human_ok = piece.status in ("approved", "scheduled", "published")
    auto("تأیید انسانی", human_ok,
         f"وضعیت: {piece.status} — از درگاه تأیید انسانی گذشته است."
         if human_ok else f"وضعیت: {piece.status} — پیش از انتشار باید تأیید شود.")
    manual("تصویر/ویدیو پیوست", "؛ ".join(f"{m['label']} {m['px']} ({m['ratio']})" for m in spec["media"][:3]))
    manual("انتشار دستی یا زمان‌بندی", "از دکمهٔ «زمان‌بندی/انتشار» استفاده کنید؛ تأیید فقط با acknowledgement کانال ثبت می‌شود.")
    return items, all(i["ok"] for i in items if i["kind"] == "auto")


def build_pack(db, piece, *, target: str = "") -> dict:
    """Assemble the publish pack for one content piece. Pure derivation — nothing is stored or sent."""
    from app.core.config import settings
    from app.services import marketing_timing
    from app.services.marketing_links import build_url

    spec = spec_for(piece.channel_key)
    body = (piece.body or "").strip()
    tags = [t for t in (piece.hashtags or []) if t]
    from app.db.models import Campaign

    campaign = db.get(Campaign, piece.campaign_id) if piece.campaign_id else None

    link = {"url": "", "utm": {}}
    if campaign is not None:
        base = (settings.public_base_url or "").rstrip("/")
        link = build_url(base=base, campaign=campaign, piece=piece,
                         channel_key=piece.channel_key, target=target)

    cta = (piece.cta or "").strip()
    tail = "\n".join([ln for ln in body.splitlines() if ln.strip()][-3:])
    tail_parts = []
    if cta and cta not in body and not any(w in tail for w in _CTA_MARKERS):
        tail_parts.append(cta)
    if spec["clickable_links"] and link.get("url"):
        tail_parts.append(link["url"])
    elif link.get("url") and spec["link_action"] == "bio" and "لینک در بیو" not in body:
        tail_parts.append("🔗 لینک در بیو")
    elif link.get("url") and spec["link_action"] == "comment" and "لینک در کامنت" not in body:
        tail_parts.append("🔗 لینک در کامنت اول")
    caption = "\n\n".join([p for p in [body, *tail_parts] if p]).strip()
    hashtags_line = _hashtags_line(tags)
    copy_text = f"{caption}\n\n{hashtags_line}".strip() if hashtags_line else caption

    checks, auto_ready = _checklist(piece, spec, caption, tags, link)
    best = marketing_timing.best_window(db, campaign_id=piece.campaign_id, channel_key=piece.channel_key)
    first_comment = link.get("url", "") if spec["link_action"] == "comment" else ""

    pack = {
        "piece_id": piece.id,
        "channel_key": piece.channel_key,
        "channel": spec["display"],
        "surface": spec["surface"],
        "status": piece.status,
        "angle": piece.angle or "",
        "limits": {
            "caption_hard": spec["caption_hard"], "caption_target": spec["caption_target"],
            "min_chars": spec["min_chars"], "hook_limit": spec["hook_limit"],
            "hashtag_min": spec["hashtag_min"], "hashtag_max": spec["hashtag_max"],
            "hashtag_recommend": spec["hashtag_recommend"], "emoji": spec["emoji"],
        },
        "counts": {
            "body_chars": len(body), "caption_chars": len(caption), "hashtags": len(tags),
            "hook_chars": len((body.split("\n")[0] if body else "")),
            "over_target": len(caption) > spec["caption_target"],
            "over_hard": len(caption) > spec["caption_hard"],
        },
        "caption": caption,
        "hashtags_line": hashtags_line,
        "copy_text": copy_text,
        "first_comment": first_comment,
        "link": link,
        "media": spec["media"],
        "alt_text": alt_text_for(piece) if spec["needs_alt"] else "",
        "hook_variants": hook_variants(piece.title or "", body),
        "checklist": checks,
        "auto_ready": auto_ready,
        "open_auto_issues": [c["label"] for c in checks if c["kind"] == "auto" and not c["ok"]],
        "manual_steps": [c["label"] for c in checks if c["kind"] == "manual"],
        "best_time": best or None,
        "best_time_note": (
            f"{best['weekday_fa']} {best['hour_label']} — بر پایهٔ متریک واقعی انتشارهای گذشته"
            if best else "دادهٔ کافی برای پیشنهاد زمان انتشار وجود ندارد (انتشارهای اندازه‌گیری‌شده لازم است)."
        ),
        "seo": {} if spec["surface"] != "web" else {
            "title": (piece.title or "")[:60],
            "meta_description": _first_sentence(body, 160),
            "slug": ascii_slug(piece.title or "", fallback=f"post-{piece.id}"),
            "focus_hint": "عنوان، توضیح متا و alt تصویر باید همان عبارت هدف را داشته باشند.",
        },
        "email": {} if spec["surface"] != "email" else {
            "subject": (piece.title or "")[:60],
            "subject_chars": len((piece.title or "")[:60]),
            "preheader": _first_sentence(body, 90),
            "note": "یک دکمهٔ CTA اصلی؛ لینک ردیابی‌شده در همین پک.",
        },
        "link_note": spec["link_note"],
    }
    return pack
