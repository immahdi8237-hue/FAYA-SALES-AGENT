"""Local deterministic sales-intelligence engine (no external AI, no cost, offline).

This module produces the SAME JSON shapes the AI agents emit, but using transparent Persian
rule/template logic over *verified* company data and the *real* opportunity text. It never
invents experience, clients, certifications, statistics, or pricing. Output is always labelled
`model="local-rules"` and proposals still pass through the human-approval gate.

Design goals:
- Zero dependence on paid/hosted models; runs on any server (CPU-only is fine).
- Honest-by-design: only cites capabilities present in the company service catalog.
- Pluggable: agents call these as a fallback (or primary) — see app/ai/agents/*.
"""
from __future__ import annotations

import re

from app.services.normalization import normalize_text

# --------------------------------------------------------------------------- knowledge maps
# Trigger phrase (normalized) -> canonical FAYA service name (must exist in the catalog).
# Kept intentionally broad; matching is substring-based on normalized Persian text.
SERVICE_TRIGGERS: list[tuple[str, str]] = [
    ("فروشگاه اینترنتی", "فروشگاه اینترنتی"),
    ("فروشگاه آنلاین", "فروشگاه اینترنتی"),
    ("فروشگاه مجازی", "فروشگاه اینترنتی"),
    ("سایت فروشگاهی", "فروشگاه اینترنتی"),
    ("طراحی سایت", "توسعه وب‌سایت اختصاصی"),
    ("طراحی وب", "توسعه وب‌سایت اختصاصی"),
    ("وب‌سایت", "توسعه وب‌سایت اختصاصی"),
    ("وبسایت", "توسعه وب‌سایت اختصاصی"),
    ("سایت", "توسعه وب‌سایت اختصاصی"),
    ("لندینگ", "توسعه وب‌سایت اختصاصی"),
    ("وردپرس", "طراحی سایت وردپرسی"),
    ("ووکامرس", "فروشگاه اینترنتی"),
    ("اپلیکیشن", "توسعه اپلیکیشن اندروید و iOS"),
    ("اپ موبایل", "توسعه اپلیکیشن اندروید و iOS"),
    ("اندروید", "توسعه اپلیکیشن اندروید و iOS"),
    ("ios", "توسعه اپلیکیشن اندروید و iOS"),
    ("موبایل", "توسعه اپلیکیشن اندروید و iOS"),
    ("crm", "سیستم CRM"),
    ("مدیریت مشتریان", "سیستم CRM"),
    ("مدیریت ارتباط با مشتری", "سیستم CRM"),
    ("erp", "سیستم ERP"),
    ("برنامه ریزی منابع", "سیستم ERP"),
    ("حسابداری", "سیستم حسابداری و مالی"),
    ("سیستم مالی", "سیستم حسابداری و مالی"),
    ("امور مالی", "سیستم حسابداری و مالی"),
    ("مدیریت مالی", "سیستم حسابداری و مالی"),
    ("پنل مدیریتی", "پلتفرم‌های سازمانی"),
    ("پنل مدیریت", "پلتفرم‌های سازمانی"),
    ("داشبورد", "پلتفرم‌های سازمانی"),
    ("سامانه", "پلتفرم‌های سازمانی"),
    ("پلتفرم", "پلتفرم‌های سازمانی"),
    ("نرم افزار", "توسعه نرم‌افزار اختصاصی"),
    ("نرم‌افزار", "توسعه نرم‌افزار اختصاصی"),
    ("توسعه نرم", "توسعه نرم‌افزار اختصاصی"),
    ("وب اپ", "توسعه وب اپلیکیشن"),
    ("web app", "توسعه وب اپلیکیشن"),
    ("نرم افزار صنعتی", "نرم‌افزار صنعتی و تولید"),
    ("نرم‌افزار صنعتی", "نرم‌افزار صنعتی و تولید"),
    ("خط تولید", "نرم‌افزار صنعتی و تولید"),
    ("کارخانه", "نرم‌افزار صنعتی و تولید"),
    ("تولیدی", "نرم‌افزار صنعتی و تولید"),
    ("ui ux", "طراحی UI/UX"),
    ("ui/ux", "طراحی UI/UX"),
    ("رابط کاربری", "طراحی UI/UX"),
    ("تجربه کاربری", "طراحی UI/UX"),
    ("طراحی رابط", "طراحی UI/UX"),
    ("پروتوتایپ", "وایرفریم و پروتوتایپ"),
    ("وایرفریم", "وایرفریم و پروتوتایپ"),
    ("دیزاین سیستم", "دیزاین سیستم"),
    ("هوش مصنوعی", "توسعه ایجنت هوش مصنوعی"),
    ("ایجنت", "توسعه ایجنت هوش مصنوعی"),
    ("یادگیری ماشین", "سیستم‌های چند ایجنتی"),
    ("machine learning", "سیستم‌های چند ایجنتی"),
    ("بینایی ماشین", "سیستم‌های چند ایجنتی"),
    ("چت بات", "دستیار هوشمند"),
    ("چت‌بات", "دستیار هوشمند"),
    ("ربات تلگرام", "اتوماسیون هوش مصنوعی"),
    ("ربات", "اتوماسیون هوش مصنوعی"),
    ("اتوماسیون", "اتوماسیون فرآیندهای کسب‌وکار"),
    ("سئو", "سئو"),
    ("seo", "سئو"),
    ("بهینه سازی سایت", "سئو"),
    ("دیجیتال مارکتینگ", "دیجیتال مارکتینگ"),
    ("دیجیتال مارکتینگ", "دیجیتال مارکتینگ"),
    ("مشاوره", "مشاوره فناوری کسب‌وکار"),
    ("سرور", "پیکربندی سرور"),
    ("شبکه", "شبکه"),
    ("زیرساخت", "راهکارهای زیرساختی"),
]

TECH_PATTERNS: list[tuple[str, str]] = [
    ("react", "React"), ("vue", "Vue"), ("angular", "Angular"), ("next.js", "Next.js"),
    ("node", "Node.js"), ("django", "Django"), ("flask", "Flask"), ("laravel", "Laravel"),
    ("php", "PHP"), ("python", "Python"), ("java", "Java"), ("kotlin", "Kotlin"),
    ("swift", "Swift"), ("flutter", "Flutter"), ("dart", "Dart"), ("sql", "SQL"),
    ("mysql", "MySQL"), ("postgres", "PostgreSQL"), ("mongodb", "MongoDB"), ("redis", "Redis"),
    ("wordpress", "WordPress"), ("woocommerce", "WooCommerce"), ("api", "REST API"),
    ("docker", "Docker"), ("tensorflow", "TensorFlow"), ("pytorch", "PyTorch"),
    ("openai", "OpenAI API"), ("telegram", "Telegram Bot API"),
]

# Upsell suggestions keyed by matched service category.
UPSELL_BY_CATEGORY = {
    "software": ["سئو و بهینه‌سازی", "پشتیبانی و نگهداری دوره‌ای", "اتوماسیون فرآیندهای کسب‌وکار"],
    "design": ["طراحی UI/UX کامل محصول", "دیزاین سیستم", "پژوهش کاربر"],
    "ai": ["اتوماسیون هوش مصنوعی", "یکپارچه‌سازی AI با سامانه‌های موجود", "دستیار هوشمند"],
    "digital": ["کمپین دیجیتال مارکتینگ", "تحلیل داده و داشبورد", "سئو"],
    "infra": ["پشتیبانی و مانیتورینگ سرور", "مشاوره امنیت"],
    "education": ["آموزش تیم مشتری", "مشاوره مستمر"],
}

CATEGORY_LABEL = {
    "software": "نرم‌افزار و توسعه", "design": "طراحی محصول", "ai": "هوش مصنوعی و اتوماسیون",
    "digital": "دیجیتال مارکتینگ", "infra": "زیرساخت", "education": "آموزش و مشاوره",
}

# --------------------------------------------------------------------------- helpers
def _norm(text: str) -> str:
    return normalize_text(text or "")


def _tokens(text_norm: str) -> list[str]:
    """Split normalized text into word tokens (drop punctuation-only fragments)."""
    return [t for t in re.split(r"[\s،,.؛:()\[\]{}\"'«»/\\]+", text_norm) if t]


def _phrase_in_tokens(phrase_norm: str, tokens: list[str]) -> bool:
    """Whole-word (token-sequence) match — avoids false positives from short substrings."""
    needle = [t for t in phrase_norm.split() if t]
    if not needle:
        return False
    n = len(needle)
    for i in range(len(tokens) - n + 1):
        if tokens[i:i + n] == needle:
            return True
    return False


def detect_services(text_norm: str) -> list[str]:
    """Return unique canonical FAYA service names whose triggers appear as whole words."""
    tokens = _tokens(text_norm)
    found: list[str] = []
    for trigger, service in SERVICE_TRIGGERS:
        tn = normalize_text(trigger)
        if _phrase_in_tokens(tn, tokens) and service not in found:
            found.append(service)
    return found


def detect_technologies(text_norm: str) -> list[str]:
    tokens = _tokens(text_norm)
    found: list[str] = []
    for token, label in TECH_PATTERNS:
        # match whole token (case-insensitive already via normalize) ignoring trailing punctuation
        if any(t == token or t.startswith(token) and len(token) >= 4 for t in tokens) and label not in found:
            found.append(label)
    return found


def _capability_match(n_services: int) -> str:
    if n_services >= 3:
        return "high"
    if n_services == 2:
        return "medium"
    if n_services == 1:
        return "low"
    return "none"


# --------------------------------------------------------------------------- ANALYST
def analyze(title: str, description: str, skills: list[str] | None,
            budget_min: float | None, budget_max: float | None, currency: str,
            deadline_present: bool) -> dict:
    text_norm = _norm(f"{title} \n {description}")
    services = detect_services(text_norm)
    techs = detect_technologies(text_norm)
    if skills:
        for s in skills:
            lbl = s.strip()
            if lbl and lbl not in techs:
                techs.append(lbl)
    capability = _capability_match(len(services))

    summary = (description or title).strip().split(".")[0][:200] or title
    if services:
        real_need = "نیاز به " + "، ".join(services[:3])
        solution = "فایاتک می‌تواند " + "، ".join(services[:3]) + " را به‌صورت اختصاصی طراحی و پیاده‌سازی کند."
        business_problem = "کمبود یک راهکار " + (CATEGORY_LABEL.get(_primary_category(services), "فناوری") or "فناوری") + " یکپارچه و قابل‌اعتماد."
    else:
        real_need = "نیاز به راهکار فناوری/توسعه (بر اساس کلمات کلیدی موجود در آگهی)"
        solution = "نیاز به بررسی دقیق‌تر؛ تطبیق مستقیم با کاتالوگ خدمات فایاتک یافت نشد."
        business_problem = "عدم شفافیت در نوع راهکار موردنظر کارفرما."

    ambiguities: list[str] = []
    if budget_min is None and budget_max is None:
        ambiguities.append("بودجه اعلام نشده است")
    if len(text_norm) < 120:
        ambiguities.append("توضیحات پروژه کوتاه و ناقص است")
    if not deadline_present:
        ambiguities.append("مهلت/زمان تحویل مشخص نیست")
    if not techs:
        ambiguities.append("فناوری‌های موردنظر صریح ذکر نشده‌اند")

    risks: list[str] = []
    if budget_min is None and budget_max is None:
        risks.append("ریسک عدم‌تطابق هزینه پروژه با بودجه کارفرما")
    if capability in ("low", "none"):
        risks.append("تطابق محدود با خدمات تأییدشده فایاتک")
    if len(text_norm) < 120:
        risks.append("ابهام در دامنه پروژه می‌تواند باعث تغییرات پرهزینه شود")

    upsell = _upsell(services)
    entry_strategy = (
        "ورود با یک جلسه کوتاه کشف نیاز و ارائه پروپوزال فنی/زمان‌بندی بر پایه نیازهای مشخص‌شده؛ "
        "پرهیز از ذکر قیمت تا شفاف‌شدن دامنه."
    )
    worth = capability in ("high", "medium") or bool(services)
    confidence = round(min(0.9, 0.35 + 0.15 * len(services) + 0.05 * len(techs)), 2)

    return {
        "summary_fa": summary,
        "real_need_fa": real_need,
        "business_problem_fa": business_problem,
        "proposed_solution_fa": solution,
        "matched_services": services,
        "technologies": techs,
        "capability_match": capability,
        "ambiguities": ambiguities,
        "risks": risks,
        "upsell_opportunities": upsell,
        "entry_strategy_fa": entry_strategy,
        "worth_pursuing": worth,
        "confidence": confidence,
        "assumptions": [
            "این تحلیل توسط موتور قواعد محلی (بدون هوش مصنوعی) تولید شده و فقط بر پایه متن آگهی و کاتالوگ خدمات فایاتک است.",
            "نبود بودجه/مهلت به‌معنای نبود آن‌ها نیست، صرفاً در آگهی ذکر نشده است.",
        ],
    }


def _primary_category(services: list[str]) -> str:
    # Map service name -> category using the seed catalog.
    from app.db.seed import SERVICES  # single source of truth
    lookup = {fa: cat for cat, items in SERVICES.items() for fa, _en in items}
    for s in services:
        if s in lookup:
            return lookup[s]
    return "software"


def _upsell(services: list[str]) -> list[str]:
    if not services:
        return []
    cat = _primary_category(services)
    return UPSELL_BY_CATEGORY.get(cat, [])[:3]


# --------------------------------------------------------------------------- PROPOSAL
def _extract_signature(identity: str) -> str:
    """communication_identity is a full instruction sentence; pull just the sign-off name."""
    if identity:
        m = re.search(r"امضا[:：]\s*[«\"']?([^»\"'\n.]+)[»\"']?", identity)
        if m:
            return m.group(1).strip()
    return "تیم فروش فایاتک"


def draft_proposal(title: str, description: str, analysis: dict, style: str,
                   char_limit: int, identity: str, services_text: str) -> dict:
    services = analysis.get("matched_services") or []
    techs = analysis.get("technologies") or []
    svc_line = "، ".join(services[:4]) if services else "راهکارهای نرم‌افزاری و دیجیتال"
    tech_line = "، ".join(techs[:6]) if techs else ""
    sig = _extract_signature(identity)

    if style == "technical":
        body = (
            f"با سلام؛\n"
            f"پروژه «{title}» را بررسی کردیم. فایاتک می‌تواند {svc_line} را با معماری لایه‌ای، "
            f"پایگاه‌داده‌ایمن و API مشخص پیاده‌سازی کند"
            + (f" با فناوری‌هایی مانند {tech_line}" if tech_line else "")
            + ".\n"
            "مسیر پیشنهادی: کشف نیاز → طراحی → نمونه‌سازی اولیه → توسعه → تست و استقرار.\n"
            "برای بررسی فنی دقیق‌تر، آماده یک جلسه کوتاه هستیم.\n"
            f"— {sig}"
        )
    elif style == "business":
        body = (
            "با سلام؛\n"
            f"برای «{title}»، فایاتک با ارائه {svc_line} می‌تواند فرآیند شما را یکپارچه و هزینه‌ها را "
            "کاهش دهد و مقیاس‌پذیری آینده را فراهم کند.\n"
            "پیشنهاد می‌کنیم ابتدا هدف تجاری و شاخص موفقیت را تعریف کنیم تا راهکار دقیق روی آن تنظیم شود.\n"
            f"— {sig}"
        )
    elif style == "consultation":
        body = (
            "با سلام؛\n"
            f"پروژه «{title}» را دیدیم. برای ارائه راهکار درست، چند پرسش کوتاه داریم:\n"
            "۱) مهم‌ترین نتیجه‌ای که انتظار دارید چیست؟\n"
            "۲) سامانه/ابزار فعلی‌ای که باید یکپارچه شود وجود دارد؟\n"
            "۳) بازه زمانی موردنظرتان چقدر است؟\n"
            f"با پاسخ این‌ها، فایاتک نقشه راه مشخصی برای {svc_line} ارائه می‌دهد.\n"
            f"— {sig}"
        )
    else:  # concise
        body = (
            "با سلام؛\n"
            f"فایاتک برای «{title}» می‌تواند {svc_line} را به‌صورت اختصاصی و قابل‌اعتماد انجام دهد.\n"
            "خوشحال می‌شویم در یک گفتگوی کوتاه نیاز شما را دقیق‌تر بشنویم و راهکار مناسب را پیشنهاد دهیم.\n"
            f"— {sig}"
        )

    # hard trim to char_limit at a word boundary
    if len(body) > char_limit:
        body = body[:char_limit].rsplit(" ", 1)[0] + "…"

    reason = {
        "technical": "پروژه دارای جزئیات/فناوری فنی — رویکرد فنی اعتمادساز است.",
        "business": "تمرکز بر نتیجه تجاری.",
        "consultation": "نیاز مبهم — پرسش‌های هدفمند مناسب‌تر است.",
        "concise": "کوتاه و کوبنده برای پلتفرم فریلنسری.",
    }.get(style, "سبک کوتاه")
    return {"proposal_text": body.strip(), "recommended_style_reason_fa": reason}


# --------------------------------------------------------------------------- QUALITY (local)
BANNED_PHRASES = [
    "تضمین ۱۰۰", "تضمین صددرصد", "ارزان‌ترین در ایران", "بهترین در ایران",
    "بزرگ‌ترین شرکت", "قدیمی‌ترین", "هزاران مشتری", "بیش از ۱۰۰ پروژه",
    "کپی‌رایت رایگان", "بدون هیچ هزینه‌ای",
]


def quality_check_local(content: str, char_limit: int | None) -> dict:
    issues: list[str] = []
    if not content or len(content.strip()) < 80:
        issues.append("متن پیشنهاد بسیار کوتاه است")
    if char_limit and len(content) > char_limit:
        issues.append(f"متن از محدودیت {char_limit} نویسه بیشتر است ({len(content)})")
    for b in BANNED_PHRASES:
        if b in content:
            issues.append(f"عبارت غیرمجاز/ادعای تأییدنشده: «{b}»")
    # no fabricated numeric client/stat claims
    if re.search(r"\b\d{3,}\s*(مشتری|پروژه|برند)\b", content):
        issues.append("ادعای آماری مشتری/پروژه بدون منبع تأییدشده")
    passed = not issues
    return {
        "passed": passed,
        "issues": issues,
        "severity": "none" if passed else "major",
        "corrected_text": content,
        "engine": "local-rules",
    }


# --------------------------------------------------------------------------- INTENT
INTENT_RULES: list[tuple[str, list[str]]] = [
    ("price", ["قیمت", "هزینه", "چقدر", "چند تومن", "چقدر میشه", "مبلغ", "پیشنهاد مالی", "توافقی"]),
    ("delivery", ["زمان تحویل", "تحویل", "کی تمام", "کی آماده", "چقدر طول", "چنده", "چند روزه", "مهلت", "ددلاین", "زمان‌بندی", "تا کی", "چقدر زمان"]),
    ("meeting", ["جلسه", "تماس", "دیدار", "حضوری", "آنلاین صحبت", "گفتگوی تلفنی", "وقت ست", "وقت بذار"]),
    ("portfolio", ["نمونه کار", "نمونه‌کار", "کارنامه", "پورتفولیو", "قبلا چی", "پروژه مشابه", "نمونه بفرست"]),
    ("technical", ["فنی", "تکنولوژی", "استک", "معماری", "زبان برنامه", "فریمورک", "دیتابیس", "api", "چطور پیاده"]),
    ("terms_negotiation", ["قرارداد", "شرایط", "ضمانت", "فسخ", "مالکیت", "حق نشر", "nda"]),
    ("scope_negotiation", ["دامنه", "محدوده", "اضافه", "کم", "فاز", "اسکوپ"]),
    ("rejected", ["نه ممنون", "نمی‌خوایم", "نمیخواهیم", "رد شد", "لازم نیست", "نیاز نداریم", "نیازی نیست", "فعلا نه", "خودمون انجام", "انجام میدیم خودمون"]),
    ("revision", ["ویرایش", "اصلاح", "تغییر بدید", "یه تغییر", "بازنگری"]),
    ("interested", ["علاقه‌مند", "میتونیم شروع", "شروع کنیم", "خوبه", "قبوله", "همکاری", "با شما"]),
    ("clarification", ["منظورتون", "کدوم", "میشه بیشتر", "توضیح بدید", "چطور"]),
]

AUTO_REPLY_INTENTS = {"details", "technical", "clarification", "general"}


def classify_intent(message: str, pending_questions: list[str] | None = None) -> dict:
    t = _norm(message)
    intent = "general"
    confidence = 0.4
    for name, needles in INTENT_RULES:
        for n in needles:
            if normalize_text(n) in t:
                intent = name
                confidence = 0.75
                break
        if intent != "general":
            break

    # action policy (mirrors prompts.py guardrails)
    if intent in ("price", "terms_negotiation", "scope_negotiation", "rejected", "meeting", "portfolio"):
        action = "escalate"
    elif intent in AUTO_REPLY_INTENTS:
        action = "auto_reply"
    else:
        action = "escalate" if confidence < 0.5 else "auto_reply"

    reply_map = {
        "technical": "در پاسخ به سوال فنی: فایاتک راهکارهای اختصاصی با معماری استاندارد و API مشخص پیاده‌سازی می‌کند. "
                    "جزئیات دقیق فنی پس از شناخت کامل نیاز در جلسه فنی ارائه می‌شود.",
        "clarification": "برای شفاف‌سازی بیشتر ممنون می‌شیم بفرمایید کدام بخش برایتان مهم‌تر است تا دقیق‌تر راهنمایی کنیم.",
        "general": "ممنون از پیام شما. تیم فایاتک در اسرع وقت پاسخ دقیق را بررسی و ارسال می‌کند.",
        "details": "برای ارائه جزئیات بیشتر، خوشحال می‌شویم نیاز و اهداف پروژه را کامل‌تر بدانیم تا راهکار متناسب را مطرح کنیم.",
    }
    draft = reply_map.get(intent, "پیام شما دریافت شد؛ همکاران فایاتک به‌زودی پاسخ می‌دهند.")

    reason = ""
    if action == "escalate":
        reason = {
            "price": "تعیین قیمت نیازمند بررسی انسانی و شفاف‌شدن دامنه است.",
            "delivery": "تعهد زمان تحویل نیازمند تأیید انسانی است.",
            "meeting": "هماهنگی جلسه نیازمند اقدام انسانی است.",
            "portfolio": "ارائه نمونه‌کار باید توسط تیم تأیید شود.",
            "terms_negotiation": "مذاکره شرایط قرارداد الزاماً انسانی است.",
            "scope_negotiation": "تغییر دامنه با اثر تجاری نیازمند تأیید انسانی است.",
            "rejected": "پاسخ به رد پیشنهاد نیازمند بررسی انسانی است.",
        }.get(intent, "نیازمند بررسی انسانی")

    return {
        "intent": intent,
        "intent_confidence": confidence,
        "action": action,
        "escalation_reason_fa": reason,
        "urgency": "high" if intent in ("price", "meeting") else "normal",
        "draft_reply_fa": draft,
        "pending_questions": list(pending_questions or []),
        "engine": "local-rules",
    }


# --------------------------------------------------------------------------- FOLLOWUP
def followup_text(title: str, attempt_no: int, max_attempts: int, identity: str) -> str:
    sig = _extract_signature(identity)
    if attempt_no >= max_attempts:
        return (
            f"سلام؛ پیرو پیشنهاد قبلی برای «{title}»، می‌خواستم مطمئن شوم پیام‌های ما به دستتان رسیده است. "
            f"اگر زمان مناسب‌تری برای بررسی دارید بفرمایید. ممنون از توجه شما.\n— {sig}"
        )
    return (
        f"سلام؛ درباره پروژه «{title}» — اگر پرسشی درباره نحوه کار یا مراحل اجرا دارید، در خدمتیم. "
        f"خوشحال می‌شویم یک نکته ارزشمند هم متناسب با نیازتان اضافه کنیم.\n— {sig}"
    )
