"""Idempotent seed: FAYA TECH company profile, services, default sources, search profiles,
Persian keyword groups, pipeline stages, automation policies, and bootstrap admin user."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.config import settings
from app.db.models import (
    AIProvider,
    AppSetting,
    AutomationPolicy,
    CompanyProfile,
    DEFAULT_SCORING_WEIGHTS,
    Keyword,
    MarketingChannel,
    PipelineStage,
    SearchProfile,
    Service,
    Source,
    User,
)

SERVICES = {
    "software": [
        ("توسعه وب‌سایت اختصاصی", "Custom website development"),
        ("طراحی سایت وردپرسی", "WordPress website development"),
        ("فروشگاه اینترنتی", "E-commerce and online stores"),
        ("توسعه وب اپلیکیشن", "Web application development"),
        ("توسعه اپلیکیشن اندروید و iOS", "Android and iOS application development"),
        ("توسعه نرم‌افزار اختصاصی", "Custom software development"),
        ("سیستم CRM", "CRM systems"),
        ("سیستم ERP", "ERP systems"),
        ("سیستم حسابداری و مالی", "Accounting and financial systems"),
        ("پلتفرم‌های سازمانی", "Enterprise and organizational platforms"),
        ("نرم‌افزار صنعتی و تولید", "Industrial and manufacturing software"),
    ],
    "design": [
        ("طراحی UI/UX", "UI/UX design"),
        ("پژوهش کاربر", "User research"),
        ("وایرفریم و پروتوتایپ", "Wireframing and prototyping"),
        ("طراحی رابط وب‌سایت و اپلیکیشن", "Website and application interface design"),
        ("دیزاین سیستم", "Design systems"),
    ],
    "ai": [
        ("توسعه ایجنت هوش مصنوعی", "AI agent development"),
        ("سیستم‌های چند ایجنتی", "Multi-agent systems"),
        ("اتوماسیون هوش مصنوعی", "AI automation"),
        ("اتوماسیون فرآیندهای کسب‌وکار", "Business process automation"),
        ("دستیار هوشمند", "Intelligent assistants"),
        ("اپلیکیشن‌های تجاری مبتنی بر هوش مصنوعی", "AI-powered business applications"),
        ("یکپارچه‌سازی و راهکارهای سفارشی هوش مصنوعی", "AI integration and custom AI solutions"),
    ],
    "digital": [
        ("سئو", "SEO"),
        ("دیجیتال مارکتینگ", "Digital marketing"),
        ("توسعه کسب‌وکار آنلاین", "Online business development"),
        ("مشاوره تحول دیجیتال", "Digital transformation consulting"),
        ("اتوماسیون فروش و کسب‌وکار", "Sales and business automation"),
    ],
    "infra": [
        ("پیکربندی سرور", "Server configuration"),
        ("شبکه", "Networking"),
        ("راهکارهای زیرساختی", "Infrastructure solutions"),
        ("مشاوره فنی", "Technical consulting"),
    ],
    "education": [
        ("آموزش فنی", "Technical training"),
        ("مشاوره نرم‌افزار و فناوری", "Software and technology consulting"),
        ("مشاوره فناوری کسب‌وکار", "Business technology consulting"),
    ],
}

DEFAULT_KEYWORDS = [
    "طراحی سایت", "طراحی وب‌سایت", "طراحی فروشگاه اینترنتی", "طراحی اپلیکیشن",
    "توسعه اپلیکیشن", "طراحی UI/UX", "طراحی رابط کاربری", "توسعه نرم‌افزار اختصاصی",
    "طراحی CRM", "طراحی ERP", "سیستم حسابداری", "هوش مصنوعی", "ساخت ایجنت هوش مصنوعی",
    "اتوماسیون هوشمند", "توسعه پنل مدیریتی", "توسعه سامانه سازمانی", "سئو",
    "دیجیتال مارکتینگ", "طراحی پلتفرم آنلاین",
    "لوگو", "برندینگ", "هویت بصری", "بنر", "گرافیک",
    "ربات تلگرام", "چت‌بات", "بات", "اتوماسیون",
    "وردپرس", "ووکامرس", "جنگو", "React", "Vue",
    "اپ", "اپلیکیشن", "اندروید", "iOS", "موبایل",
    "API", "بک‌اند", "فرانت‌اند", "Full-stack",
    "پنل", "داشبورد", "سامانه",
    "سایت", "وب", "اینترنتی",
    "AI", "یادگیری ماشین", "بینایی ماشین",
    "موشن", "انیمیشن",
]

DEFAULT_EXCLUDE_KEYWORDS = [
    "استخدام", "کارمند", "منشی", "راننده", "نگهبان", "کارگر", "پیک",
    "سالیدورک", "معماری", "دکوراسیون", "نقاشی ساختمان",
    "تایپ", "تبدیل", "ترجمه", "تلفظ",
    "عکاسی", "فیلمبرداری",
    "آموزش", "تدریس", "معلم", "کلاس",
    "بازاریابی حضوری",
]

DEFAULT_SOURCES = [
    dict(key="ponisha", name="Ponisha", name_fa="پونیشا", base_url="https://ponisha.ir",
         integration_kind="authorized_browser", schedule_minutes=30,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=True,
                           authenticate_account=True, submit_proposal=True, read_proposal_status=True,
                           read_replies=True, send_reply=True, monitor_updates=True, scheduled_execution=True),
         compliance_notes="اتوماسیون فقط با حساب مجاز و در حد نرخ مجاز پلتفرم؛ عبور از کپچا/2FA ممنوع."),
    dict(key="karlancer", name="Karlancer", name_fa="کارلنسر", base_url="https://karlancer.com",
         integration_kind="authorized_browser", schedule_minutes=30,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=True,
                           authenticate_account=True, submit_proposal=True, read_proposal_status=True,
                           read_replies=True, send_reply=True, monitor_updates=True, scheduled_execution=True),
         compliance_notes="اتوماسیون فقط با حساب مجاز؛ ارسال پیشنهاد خودکار نیازمند فعال‌سازی صریح مدیر."),
    dict(key="parscoders", name="ParsCoders", name_fa="پارس‌کدرز", base_url="https://parscoders.com",
         integration_kind="authorized_browser", schedule_minutes=60,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=True,
                           authenticate_account=True, submit_proposal=True, read_proposal_status=True,
                           read_replies=True, send_reply=False, monitor_updates=True, scheduled_execution=True),
         compliance_notes="پیام‌رسانی محدود است؛ ارسال پاسخ خودکار تا تأیید تست غیرفعال بماند."),
    dict(key="linkedin", name="LinkedIn", name_fa="لینکدین", base_url="https://www.linkedin.com",
         integration_kind="partial", schedule_minutes=None,
         capabilities=dict(search_opportunities=False, read_details=False, read_public_customer=False,
                           authenticate_account=False, submit_proposal=False, read_proposal_status=False,
                           read_replies=False, send_reply=False, monitor_updates=False, scheduled_execution=False),
         compliance_notes="لینکدین اتوماسیون را محدود می‌کند؛ فعلاً فقط گردش کار دستی/نیمه‌دستی. اتصال نیازمند بررسی انطباق دارد."),
    dict(key="telegram", name="Telegram", name_fa="تلگرام", base_url="https://t.me",
         integration_kind="official_api", schedule_minutes=None,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=False,
                           authenticate_account=True, submit_proposal=False, read_proposal_status=False,
                           read_replies=False, send_reply=False, monitor_updates=True, scheduled_execution=True),
         compliance_notes="فقط کانال‌ها/گروه‌های عمومی و از طریق MTProto/Bot API مجاز. پیام انبوه ناخواسته ممنوع."),
    dict(key="rss_generic", name="Generic RSS/Atom feeds", name_fa="فیدهای RSS عمومی", base_url="",
         integration_kind="public_readonly", schedule_minutes=120,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=False,
                           authenticate_account=False, submit_proposal=False, read_proposal_status=False,
                           read_replies=False, send_reply=False, monitor_updates=True, scheduled_execution=True),
         compliance_notes="خواندن فقط از فیدهای عمومی."),
    dict(key="website_generic", name="Generic website crawler", name_fa="خزنده وب‌سایت (مناقصات/آگهی‌ها)", base_url="",
         integration_kind="public_readonly", schedule_minutes=180,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=False,
                           authenticate_account=False, submit_proposal=False, read_proposal_status=False,
                           read_replies=False, send_reply=False, monitor_updates=True, scheduled_execution=True),
         config=dict(
             crawl=dict(max_depth=1, max_pages=30, timeout=30, respect_robots=True),
             pages=[
                 dict(url=f"https://parscoders.com/project/skills/{slug}",
                      item_selector=".project-list-item", title_selector="h6 a",
                      link_selector="h6 a", desc_selector=".project-info",
                      max_depth=0, max_links=0)
                 for slug in ("website-design", "wordpress", "programming", "python",
                              "javascript", "php", "android", "ios", "artificial-intelligence",
                              "machine-learning", "crm", "seo", "telegram-bot")
             ],
         ),
         compliance_notes="فقط صفحات عمومی؛ خزنده محدود به همان دامنه با احترام به robots.txt (Disallow و Crawl-delay)، نرخ درخواست هر میزبان، تلاش مجدد با Retry-After و GET شرطی. عبور از کپچا/ضدربات ممنوع."),
    dict(key="test_adapter", name="Test adapter (TEST ONLY)", name_fa="آداپتر تست (فقط تست)", base_url="",
         integration_kind="unavailable", schedule_minutes=None,
         capabilities=dict(search_opportunities=True, read_details=True, read_public_customer=True,
                           authenticate_account=True, submit_proposal=True, read_proposal_status=True,
                           read_replies=True, send_reply=True, monitor_updates=True, scheduled_execution=True),
         compliance_notes="TEST-ONLY: برای اعتبارسنجی چارچوب کانکتور و تست‌های پذیرش داخلی. داده واقعی تولید نمی‌کند."),
]

DEFAULT_MARKETING_CHANNELS = [
    dict(key="telegram_channel", name="Telegram Channel", name_fa="کانال تلگرام فایاتک",
         integration_kind="official_api", is_enabled=False, status="implemented",
         config=dict(channel="@fayatech"), max_items_per_day=3,
         verified_capabilities={}),
    dict(key="email_list", name="Email Newsletter", name_fa="خبرنامه ایمیلی",
         integration_kind="smtp", is_enabled=False, status="implemented",
         config=dict(audience="لیست خبرنامه فایاتک"), max_items_per_day=2, verified_capabilities={}),
    dict(key="website_blog", name="Website Blog", name_fa="وبلاگ سایت فایاتک",
         integration_kind="cms", is_enabled=False, status="implemented",
         config=dict(base_url="https://fayatech.com"), max_items_per_day=2, verified_capabilities={}),
    dict(key="linkedin_page", name="LinkedIn Company Page", name_fa="صفحه لینکدین فایاتک",
         integration_kind="manual", is_enabled=False, status="implemented",
         config=dict(), max_items_per_day=2, verified_capabilities={}),
    dict(key="instagram", name="Instagram", name_fa="اینستاگرام فایاتک",
         integration_kind="manual", is_enabled=False, status="implemented",
         config=dict(), max_items_per_day=2, verified_capabilities={}),
    dict(key="test", name="Test channel (TEST ONLY)", name_fa="کانال تست (فقط تست)",
         integration_kind="test_only", is_enabled=True, status="operational",
         config=dict(), max_items_per_day=100,
         verified_capabilities={"publish": {"tested_at": "seed", "evidence": "synthetic test channel always confirms"}}),
]

PIPELINE_STAGES = [
    ("newly_discovered", "تازه کشف‌شده", 1),
    ("under_analysis", "در حال بررسی", 2),
    ("qualified", "واجد شرایط", 3),
    ("proposal_preparing", "در حال آماده‌سازی پیشنهاد", 4),
    ("awaiting_approval", "در انتظار تأیید", 5),
    ("proposal_submitted", "پیشنهاد ارسال شد", 6),
    ("customer_responded", "پاسخ مشتری", 7),
    ("under_negotiation", "در حال مذاکره", 8),
    ("meeting_scheduled", "جلسه تنظیم شد", 9),
    ("won", "موفق", 10),
    ("lost", "ناموفق", 11),
    ("archived", "بایگانی", 12),
]


def _bootstrap_admin_password() -> str:
    """Configured password, or a strong one-time password written next to the local database.

    A repository-shipped default password is a real break-in risk on a public VPS, so an unset
    value generates a random secret instead and leaves it in a gitignored file for the operator.
    The file is the source of truth once written — regenerating on every boot would lock the
    operator out whenever the app reseeds (or a second worker starts) while the admin row exists.
    """
    configured = (settings.bootstrap_admin_password or "").strip()
    if configured:
        return configured

    import logging
    import secrets
    import string

    from app.core.config import BASE_DIR

    path = BASE_DIR / "data" / "bootstrap_admin_credentials.txt"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("رمز عبور:") and (stored := line.split(":", 1)[1].strip()):
                return stored

    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-"
    generated = "".join(secrets.choice(alphabet) for _ in range(20))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "FAYA Sales Agent — رمز عبور یک‌بار‌مصرف مدیر (به‌محض اولین ورود عوضش کنید)\n"
        f"نام کاربری: {settings.bootstrap_admin_username}\n"
        f"رمز عبور: {generated}\n",
        encoding="utf-8",
    )
    logging.getLogger(__name__).warning(
        "bootstrap admin password was not configured; a one-time password was written to %s", path
    )
    return generated


def seed(db: Session) -> None:
    # admin user
    if not db.scalar(select(User).limit(1)):
        db.add(User(
            username=settings.bootstrap_admin_username,
            email=settings.bootstrap_admin_email,
            password_hash=hash_password(_bootstrap_admin_password()),
            full_name="مدیر سیستم فایاتک",
            role="admin",
        ))

    # company profile + services
    profile = db.scalar(select(CompanyProfile).limit(1))
    if not profile:
        profile = CompanyProfile(
            description=(
                "فایاتک ارائه‌دهنده خدمات فناوری، توسعه نرم‌افزار، تحول دیجیتال و فناوری کسب‌وکار است: "
                "طراحی و توسعه وب‌سایت، فروشگاه اینترنتی، وب‌اپلیکیشن، اپلیکیشن موبایل، نرم‌افزار اختصاصی، "
                "CRM، ERP، سیستم‌های مالی، طراحی UI/UX، توسعه ایجنت و اتوماسیون هوش مصنوعی، سئو و دیجیتال مارکتینگ، "
                "زیرساخت و مشاوره فنی."
            ),
            communication_identity=(
                "لحن حرفه‌ای، صادقانه و مشاوره‌ای به زبان فارسی. امضا: «تیم فروش فایاتک». "
                "هرگز به نام شخص خاصی پیام ندهید و ادعای بازبینی انسانی دروغین نکنید."
            ),
            approved_statements=[],
        )
        db.add(profile)
        db.flush()

    if not db.scalar(select(Service).limit(1)):
        for category, items in SERVICES.items():
            for name_fa, name_en in items:
                db.add(Service(company_profile_id=profile.id, category=category, name_fa=name_fa, name_en=name_en))

    # sources
    existing_keys = set(db.scalars(select(Source.key)).all())
    for spec in DEFAULT_SOURCES:
        if spec["key"] not in existing_keys:
            db.add(Source(**spec, is_enabled=False, status="implemented"))

    # pipeline stages
    if not db.scalar(select(PipelineStage).limit(1)):
        for i, (key, name_fa, order) in enumerate(PIPELINE_STAGES):
            db.add(PipelineStage(
                key=key, name_fa=name_fa, order=order,
                is_won=(key == "won"), is_lost=(key == "lost"),
                is_system=key in {"newly_discovered", "won", "lost", "archived"},
            ))

    # default search profile with Persian keywords
    if not db.scalar(select(SearchProfile).limit(1)):
        sp = SearchProfile(name="پروفایل پیش‌فرض — همه خدمات", service_category="", priority=5)
        db.add(sp)
        db.flush()
        for kw in DEFAULT_KEYWORDS:
            db.add(Keyword(search_profile_id=sp.id, text=kw, kind="include"))
        for kw in DEFAULT_EXCLUDE_KEYWORDS:
            db.add(Keyword(search_profile_id=sp.id, text=kw, kind="exclude"))

    # default automation policy (Mode A — manual approval, safest default)
    if not db.scalar(select(AutomationPolicy).limit(1)):
        db.add(AutomationPolicy(
            scope="global", approval_mode="A_manual", auto_submit_enabled=False,
            conversation_auto_enabled=False, followup_enabled=False,
            auto_reply_intents=["details", "technical", "clarification"],
        ))

    # default AI engine mode: local rules engine (no paid model dependency).
    if not db.scalar(select(AppSetting).where(AppSetting.key == "ai_engine")):
        db.add(AppSetting(key="ai_engine", value="local"))

    # default builder mode: the in-house FAYA agent; external coding agents stay an admin opt-in.
    if not db.scalar(select(AppSetting).where(AppSetting.key == "builder_engine")):
        db.add(AppSetting(key="builder_engine", value="local"))

    # default AI provider placeholders (disabled until keys configured)
    if not db.scalar(select(AIProvider).limit(1)):
        db.add(AIProvider(name="openai", kind="openai_compatible", base_url="https://api.openai.com/v1"))
        db.add(AIProvider(name="deepseek", kind="openai_compatible", base_url="https://api.deepseek.com/v1"))
        db.add(AIProvider(name="anthropic", kind="anthropic", base_url="https://api.anthropic.com"))
        db.add(AIProvider(name="gemini", kind="gemini", base_url="https://generativelanguage.googleapis.com"))
        db.add(AIProvider(name="qwen", kind="openai_compatible", base_url="https://dashscope-intl.aliyuncs.com/compatible-mode/v1"))
        db.add(AIProvider(name="minimax", kind="openai_compatible", base_url="https://api.minimax.chat/v1"))

    # owned marketing channels (disabled by default; test channel pre-verified for the publish gate)
    existing_channel_keys = set(db.scalars(select(MarketingChannel.key)).all())
    for spec in DEFAULT_MARKETING_CHANNELS:
        if spec["key"] not in existing_channel_keys:
            db.add(MarketingChannel(**spec))

    db.commit()
