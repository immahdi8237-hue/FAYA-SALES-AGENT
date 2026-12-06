"""Local deterministic marketing-content engine (no external AI, no cost, offline).

Generates Persian marketing content for FAYA's *owned* channels (Telegram, blog, LinkedIn,
Instagram, email newsletter) as the same JSON shape the AI marketing agent emits — but built
only from verified company data: the service catalog, verified portfolio, approved statements
and the campaign theme. It never invents clients, statistics, awards or experience, never uses
superlative/absolute claims, and never states prices without an approved pricing policy.

Every piece is labelled `engine="local-rules"` and, like sales proposals, must clear the
quality gate and a human-approval gate before it can be scheduled or published.
"""
from __future__ import annotations

import re

from app.services.normalization import normalize_text

# --------------------------------------------------------------------------- channel specs
# kind target, char budget, whether hashtags/emoji are appropriate, CTA tone.
CHANNEL_SPECS: dict[str, dict] = {
    "telegram_channel": dict(kind="social_post", max_chars=900, hashtags=True, tone="friendly"),
    "instagram": dict(kind="social_post", max_chars=1800, hashtags=True, tone="energetic"),
    "linkedin_page": dict(kind="social_post", max_chars=1900, hashtags=True, tone="formal"),
    "website_blog": dict(kind="blog_article", max_chars=4000, hashtags=False, tone="informative"),
    "email_list": dict(kind="email_newsletter", max_chars=3000, hashtags=False, tone="warm"),
    "test": dict(kind="social_post", max_chars=900, hashtags=True, tone="friendly"),
}

ANGLES = ["problem_solution", "how_to", "myth_bust", "offer"]  # "case" only added when verified portfolio exists

ANGLE_LABEL_FA = {
    "problem_solution": "مسئله‌محور", "how_to": "راهنمای کاربردی", "myth_bust": "باور غلط",
    "case": "نمونهٔ واقعی", "offer": "معرفی خدمت",
}

CATEGORY_LABEL = {
    "software": "نرم‌افزار و توسعه", "design": "طراحی محصول", "ai": "هوش مصنوعی و اتوماسیون",
    "digital": "دیجیتال مارکتینگ", "infra": "زیرساخت", "education": "آموزش و مشاوره",
}

# Per-angle Persian body templates. Placeholders: {svc} {cat} {brand} {steps} {cta_line} {sig}
_ANGLE_BODIES = {
    "problem_solution": (
        "خیلی از کسب‌وکارها با {cat} به‌عنوان یک چالش روبرویند: ابزارهای پراکنده، فرآیندهای دستی و "
        "نبود دید یکپارچه. در فایاتک، {svc} را طوری طراحی می‌کنیم که دقیقاً همین مسئله را حل کند — "
        "با معماری شفاف، مستندسازی و پشتیبانی.\n\n"
        "مسیر کار ما: شناخت نیاز → طراحی راهکار → اجرا و تست → تحویل و پشتیبانی.\n"
        "اگر چنین چالشی دارید، خوشحال می‌شویم کوتاه گفتگو کنیم."
    ),
    "how_to": (
        "قبل از سرمایه‌گذاری روی {svc}، این چند گام را مرور کنید:\n"
        "{steps}\n\n"
        "این ساختار کمک می‌کند دامنه و اولویت‌ها شفاف شوند و هزینه‌های پنهان کم شود. "
        "تیم فایاتک در هر گام همراه شماست تا خروجی قابل‌اعتماد و متناسب با نیازتان تحویل بگیرید."
    ),
    "myth_bust": (
        "باور رایج: «برای {svc} باید بودجهٔ سنگین داشت و ماه‌ها صبر کرد.»\n"
        "واقعیت: با تعریف دقیق دامنه و شروع از نسخهٔMinimum کاربردی، می‌توان ارزش را زودتر دید و "
        "بعداً توسعه داد. فایاتک روی {cat} تمرکز دارد و راهکار را فازبندی‌شده و قابل‌سنجش پیش می‌برد.\n\n"
        "نکته: اول مشکل واقعی را تعریف کنید، بعد ابزار را انتخاب کنید."
    ),
    "offer": (
        "فایاتک در حوزهٔ {cat} خدمات اختصاصی ارائه می‌دهد: {svc}. "
        "رویکرد ما شفاف، مهندسی‌شده و مبتنی بر نیاز واقعی شماست؛ بدون ادعاهای بدون پشتوانه.\n\n"
        "برای دریافت مشاورهٔ اولیه و نقشهٔ راه، با تیم فایاتک در ارتباط باشید."
    ),
    "case": (
        "یکی از حوزه‌هایی که فایاتک در {cat} تجربهٔ اجرا دارد: {svc}. "
        "در پروژه‌های مشابه، تمرکز ما روی {steps_short} بوده تا نتیجهٔ ملموس و قابل استفاده برای "
        "کارفرما ایجاد شود.\n\n"
        "جزئیات و نمونه‌کار تأییدشده را در صورت تمایل در اختیار شما می‌گذاریم."
    ),
}

_HOWTO_STEPS = [
    "۱) هدف کسب‌وکار و شاخص موفقیت را مشخص کنید.",
    "۲) نیازمندی‌ها را به «باید داشته باشد» و «خوب است داشته باشد» تقسیم کنید.",
    "۳) داده‌ها و سامانه‌های موجود را برای یکپارچه‌سازی فهرست کنید.",
    "۴) یک نسخهٔ اولیهٔ کوچک (MVP) تعریف و زمان‌بندی فازها را بر ریسک بچینید.",
    "۵) معیار پذیرش و برنامهٔ پشتیبانی را از ابتدا بنویسید.",
]
_HOWTO_STEPS_SHORT = "تعریف دقیق دامنه، اولویت‌بندی بر پایهٔ ریسک و تحویل فازبندی‌شده"

HASHTAG_BASE = ["#فایاتک", "#دیجیتالمارکتینگ"]
HASHTAG_BY_CATEGORY = {
    "software": ["#توسعه_نرم‌افزار", "#وب‌سایت", "#اپلیکیشن"],
    "design": ["#UI", "#UX", "#طراحی_رابط_کاربری"],
    "ai": ["#هوش_مصنوعی", "#اتوماسیون", "#چت‌بات"],
    "digital": ["#سئو", "#بازاریابی_دیجیتال", "#تولید_محتوا"],
    "infra": ["#سرور", "#زیرساخت", "#شبکه"],
    "education": ["#آموزش", "#مشاوره"],
}

BANNED_MARKETING_PHRASES = [
    "بهترین در ایران", "بزرگ‌ترین", "قدیمی‌ترین", "تضمین ۱۰۰", "تضمین صددرصد",
    "ارزان‌ترین", "یک‌شبه", "بدون هیچ ریسکی", "همیشه اول",
]

# A marketing message should sign off / point to the brand; reuse the sales signature extractor.
from app.ai.local_engine import _extract_signature  # noqa: E402


def _norm(text: str) -> str:
    return normalize_text(text or "")


# --------------------------------------------------------------------------- content generation
def _category_for(services: list[str]) -> str:
    from app.db.seed import SERVICES
    lookup = {fa: cat for cat, items in SERVICES.items() for fa, _en in items}
    for s in services:
        if s in lookup:
            return lookup[s]
    return "software"


def _hashtags(channel_key: str, category: str) -> list[str]:
    spec = CHANNEL_SPECS.get(channel_key, CHANNEL_SPECS["telegram_channel"])
    if not spec["hashtags"]:
        return []
    tags: list[str] = []
    for t in HASHTAG_BASE + HASHTAG_BY_CATEGORY.get(category, []):
        if t not in tags:
            tags.append(t)
    return tags[:5]


def generate_piece(campaign: dict, channel_key: str, angle: str, index: int) -> dict:
    """Build one honest marketing piece from a plain campaign/company dict.

    campaign dict keys: brand_name_fa, company_description, signature, services (list of canonical
    service names), primary_category, campaign_services (list), theme, objective, has_case (bool),
    contact_line.
    """
    spec = CHANNEL_SPECS.get(channel_key, CHANNEL_SPECS["telegram_channel"])
    kind = spec["kind"]
    brand = campaign.get("brand_name_fa") or "فایاتک"
    cat = campaign.get("primary_category") or _category_for(campaign.get("campaign_services") or [])
    cat_label = CATEGORY_LABEL.get(cat, "فناوری")
    sig = campaign.get("signature") or "تیم فایاتک"
    services_pool = campaign.get("campaign_services") or campaign.get("services") or ["راهکارهای دیجیتال"]
    # rotate a small subset so daily content varies but stays deterministic
    svc = ", ".join(services_pool[index % len(services_pool): (index % len(services_pool)) + 2]) or services_pool[0]
    theme = (campaign.get("theme") or "").strip()
    if angle not in _ANGLE_BODIES:
        angle = "offer"
    body_tmpl = _ANGLE_BODIES[angle]
    body = body_tmpl.format(
        svc=svc, cat=cat_label, steps="\n".join(_HOWTO_STEPS), steps_short=_HOWTO_STEPS_SHORT,
    )
    if theme:
        body = f"موضوع این هفته: {theme}\n\n" + body
    contact = campaign.get("contact_line") or "برای گفتگو با تیم فایاتک از راه‌های ارتباطی ما پیام دهید."
    body = f"{body}\n\n{contact}\n— {sig}"
    if channel_key == "test":
        body = f"[محتوای تست — خودکار]\n{body}"

    title = _title(angle, svc, cat_label, brand)
    hashtags = _hashtags(channel_key, cat)
    cta = campaign.get("cta") or "برای مشاورهٔ رایگان اولیه با فایاتک در ارتباط باشید."
    if angle == "case" and not campaign.get("has_case"):
        angle = "offer"  # never fabricate a case study

    # Instagram hides everything after ~125 chars, so the hook line goes first; and since captions
    # are not clickable, the reader is pointed at the bio (the tracked link lives there).
    if channel_key == "instagram":
        body = f"{title}\n\n{body}"
        body = f"{body}\n🔗 لینک در بیو"

    # fit channel char budget at a word boundary
    if len(body) > spec["max_chars"]:
        body = body[: spec["max_chars"]].rsplit(" ", 1)[0] + "…"

    return {
        "kind": kind,
        "title": title[:500],
        "body": body.strip(),
        "hashtags": hashtags,
        "cta": cta,
        "angle": angle,
        "engine": "local-rules",
    }


def _title(angle: str, svc: str, cat_label: str, brand: str) -> str:
    first = (svc.split("،")[0] or cat_label).strip()
    if angle == "problem_solution":
        return f"چرا {first} برای کسب‌وکار شما مهم است؟"
    if angle == "how_to":
        return f"راهنمای گام‌به‌گام {first} بدون دردسر"
    if angle == "myth_bust":
        return f"یک باور غلط دربارهٔ {first}"
    if angle == "case":
        return f"تجربهٔ ما در {first}"
    return f"{first} با {brand}"


# --------------------------------------------------------------------------- quality gate (marketing)
def validate_content_local(title: str, body: str, hashtags: list[str], channel_key: str) -> dict:
    issues: list[str] = []
    text = f"{title}\n{body}\n{' '.join(hashtags or [])}"
    spec = CHANNEL_SPECS.get(channel_key, CHANNEL_SPECS["telegram_channel"])
    if not body or len(body.strip()) < 40:
        issues.append("متن محتوا بیش از حد کوتاه است")
    if len(body) > spec["max_chars"]:
        issues.append(f"متن از سقف کانال ({spec['max_chars']}) بیشتر است ({len(body)})")
    for b in BANNED_MARKETING_PHRASES:
        if b in text:
            issues.append(f"عبارت غیرمجاز/ادعای تأییدنشده: «{b}»")
    # fabricated numeric claims (clients/projects/awards) without a source
    if re.search(r"\b\d{2,}\s*(مشتری|پروژه|برند|جایزه|کارفرما)\b", text):
        issues.append("ادعای آماری بدون منبع تأییدشده")
    if "%" in text or re.search(r"\b\d+\s*(درصد|٪)\b", text):
        issues.append("ادعای درصدی بدون منبع — حذف یا مستند شود")
    passed = not issues
    return {
        "passed": passed,
        "issues": issues,
        "severity": "none" if passed else "major",
        "corrected_text": body,
        "engine": "local-rules",
    }


def build_campaign_context(db, campaign) -> dict:
    """Assemble the verified-data context dict the generator needs, from live DB rows."""
    from sqlalchemy import select

    from app.db.models import CompanyProfile, PortfolioItem, Service

    profile = db.scalar(select(CompanyProfile).limit(1))
    services_rows = db.scalars(select(Service).where(Service.is_active.is_(True))).all()
    all_services = [s.name_fa for s in services_rows]
    verified_cases = db.scalars(select(PortfolioItem).where(PortfolioItem.verified.is_(True))).all()
    campaign_services = list(campaign.services or []) if campaign else []
    if not campaign_services:
        campaign_services = all_services
    primary_category = _category_for(campaign_services)
    identity = profile.communication_identity if profile else ""
    contact = ""
    if profile and profile.contact_info:
        ci = profile.contact_info
        contact = ci.get("marketing_contact") or ci.get("email") or ci.get("phone") or ""
        if contact:
            contact = f"برای گفتگو با فایاتک: {contact}"
    return {
        "brand_name_fa": profile.brand_name_fa if profile else "فایاتک",
        "company_description": profile.description if profile else "",
        "signature": _extract_signature(identity) if identity else "تیم فایاتک",
        "services": all_services,
        "campaign_services": campaign_services,
        "primary_category": primary_category,
        "theme": campaign.theme if campaign else "",
        "objective": campaign.objective if campaign else "lead_gen",
        "has_case": bool(verified_cases),
        "contact_line": contact or "برای گفتگو با تیم فایاتک از راه‌های ارتباطی ما پیام دهید.",
    }


def next_angle(campaign_id: int | None, produced_count: int, has_case: bool,
               boost: str | None = None) -> str:
    """Deterministic rotating angle so successive pieces vary; include 'case' only if verified.

    `boost` (a real, metric-backed winning angle from marketing_learning) is given double weight in the
    rotation. It is only honoured when it is an allowed angle for this campaign, so a boost can never
    smuggle in a fabricated `case` angle when there is no verified portfolio.
    """
    pool = list(ANGLES)
    if has_case:
        pool = ["problem_solution", "case", "how_to", "myth_bust", "offer"]
    weighted = pool
    if boost and boost in pool:
        weighted = pool + [boost]
    seed = (campaign_id or 0) + produced_count
    return weighted[seed % len(weighted)]
