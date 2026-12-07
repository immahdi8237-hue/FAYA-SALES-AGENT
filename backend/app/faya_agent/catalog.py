"""Service-branch knowledge catalog for the local FAYA builder agent.

The catalog is what lets the agent work without a hosted model: for every branch of FAYA's service
offer it declares the parameters a build needs, the files the builder emits, and the review gates a
human must confirm before delivery. Parameters that cannot be read from the approved brief are
reported as *pending* — the agent never invents a brand name, a colour, a price or a feature the
client did not ask for.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Param:
    key: str
    label_fa: str
    question_fa: str = ""
    required: bool = True
    #: values the builder may supply without the client (technical defaults, not business facts)
    defaulted: str = ""

    def question(self) -> str:
        return self.question_fa or f"برای ساخت پروژه، «{self.label_fa}» لازم است. مقدار آن چیست؟"


@dataclass(frozen=True)
class Branch:
    key: str
    label_fa: str
    builder: str                       # builder function name inside app.faya_agent.blueprints
    triggers: tuple[str, ...]          # normalized Persian/English phrases seen in briefs
    services: tuple[str, ...] = ()     # canonical service names from the sales catalog
    params: tuple[Param, ...] = ()
    artifacts: tuple[str, ...] = ()    # planned file paths (informational, shown in the plan)
    gates: tuple[str, ...] = field(default=())


def _p(key: str, label: str, question: str = "", required: bool = True, defaulted: str = "") -> Param:
    return Param(key=key, label_fa=label, question_fa=question, required=required, defaulted=defaulted)


# Parameters every branch needs; extracted from the project/customer rows when present.
BASE_PARAMS: tuple[Param, ...] = (
    _p("brand_name", "نام برند", "نام برندی که روی خروجی‌ها درج شود چیست؟"),
    _p("project_name", "نام پروژه", "عنوان رسمی پروژه برای درج در مستندات چیست؟"),
    _p("contact_channel", "راه ارتباطی", "راه تماس (ایمیل/تلفن/پیام‌رسان) که در خروجی درج شود چیست؟"),
)


def _bp(*extra: Param) -> tuple[Param, ...]:
    return BASE_PARAMS + extra


BRANCHES: dict[str, Branch] = {
    b.key: b
    for b in (
        Branch(
            key="teaser",
            label_fa="تیزر و محتوای تبلیغاتی",
            builder="teaser",
            triggers=("تیزر", "تبلیغات", "تبلیغاتی", "ویدئو", "ویدیو", "موشن", "بنر", "کمپین", "کارت ویزیت", "لوگو موشن"),
            services=("تیزر و موشن گرافیک", "طراحی بنر و محتوای تبلیغاتی", "دیجیتال مارکتینگ"),
            params=_bp(
                _p("duration_seconds", "مدت تیزر", "مدت تیزر چند ثانیه است؟", defaulted="20"),
                _p("audience", "مخاطب هدف", "مخاطب اصلی این تیزر چه کسی است؟"),
                _p("key_message", "پیام اصلی", "پیامی که تیزر باید برسانید چیست؟"),
                _p("cta_text", "متن دعوت به اقدام", "در پایان تیزر چه اقدامی از مخاطب خواسته شود؟"),
                _p("channel", "کانال انتشار", "تیزر در کدام کانال منتشر می‌شود؟ (اینستاگرام/تلگرام/سایت)"),
                _p("tone", "لحن", "لحن تیزر چطور باشد؟ (رسمی/صمیمی/فناورانه)", required=False, defaulted="فناورانه و مطمئن"),
            ),
            artifacts=(
                "teaser/index.html", "teaser/teaser.css", "teaser/teaser.js",
                "copy/script.md", "copy/headlines.md", "storyboard/storyboard.md",
                "captions/teaser.srt", "docs/render-guide.md",
            ),
            gates=(
                "صحت نام برند، پیام اصلی و دعوت به اقدام با کارفرما تأیید شود.",
                "صدای گوینده و موسیقی پیش از انتشار توسط انسانی شنیده و تأیید شود.",
                "هیچ آمار یا ادعای مشتری بدون منبع در متن نباشد.",
            ),
        ),
        Branch(
            key="wordpress",
            label_fa="سایت وردپرسی",
            builder="wordpress",
            triggers=("وردپرس", "WordPress", "ووکامرس", "WooCommerce", "پولک", "Elementor", "قالب آماده"),
            services=("طراحی سایت وردپرسی",),
            params=_bp(
                _p("theme_slug", "نامک قالب", "نامک قالب سفارشی چه باشد؟", required=False, defaulted=""),
                _p("pages", "صفحات سایت", "سایت چه صفحاتی داشته باشد؟"),
                _p("menu", "چیدمان منو", "آیتم‌های منوی اصلی کدام‌اند؟", required=False),
                _p("seo_focus", "کلمات کلیدی سئو", "برای سئو روی کدام کلمات تمرکز شود؟", required=False),
                _p("plugins", "افزونه‌های موردنیاز", "از چه افزونه‌هایی استفاده شود؟", required=False),
            ),
            artifacts=(
                "wp-content/themes/{theme}/style.css", "wp-content/themes/{theme}/functions.php",
                "wp-content/themes/{theme}/header.php", "wp-content/themes/{theme}/footer.php",
                "wp-content/themes/{theme}/index.php", "wp-content/themes/{theme}/front-page.php",
                "wp-content/themes/{theme}/template-parts/hero.php",
                "wp-content/themes/{theme}/inc/custom-fields.php",
                "wp-content/mu-plugins/faya-foundation.php",
                "wp-content/themes/{theme}/assets/theme.js", "content/pages/{slug}.md", "docs/install.md",
            ),
            gates=(
                "قالب روی یک نصب وردپرس واقعی فعال و صفحه اصلی بازبینی شود.",
                "افزونه‌های پیشنهادی از مخزن رسمی نصب و اجازه‌شان بررسی شود.",
                "پیش از تحویل، پشتیبان‌گیری و به‌روزرسانی هسته وردپرس انجام شود.",
            ),
        ),
        Branch(
            key="custom_site",
            label_fa="وب‌سایت اختصاصی",
            builder="webapp",
            triggers=("اختصاصی", "طراحی سایت", "وب‌سایت", "وبسایت", "لندینگ", "درگاه", "پنل مدیریت", "سایت"),
            services=("توسعه وب‌سایت اختصاصی", "توسعه وب اپلیکیشن"),
            params=_bp(
                _p("pages", "صفحات سایت", "سایت چند صفحه دارد و نام هر صفحه چیست؟"),
                _p("modules", "امکانات سامانه", "امکاناتی که کارفرما خواسته (مثل فرم تماس، وبلاگ، عضویت) کدام‌اند؟"),
                _p("has_admin", "پنل مدیریت", "آیا پنل مدیریت لازم است؟ (بله/خیر)", required=False, defaulted="بله"),
                _p("primary_color", "رنگ سازمانی", "رنگ اصلی برند کدام است؟", required=False, defaulted=""),
            ),
            artifacts=(
                "app/main.py", "app/db.py", "app/api.py", "static/index.html", "static/app.js",
                "static/styles.css", "sql/schema.sql", "requirements.txt", "seed.py",
                "tests/test_smoke.py", "docs/runbook.md",
            ),
            gates=(
                "سامانه با دستورهای README روی سرور محلی بالا بیاید و صفحات نمایش داده شوند.",
                "فرم‌ها و اعتبارسنجی ورودی با داده واقعی آزمایش شود.",
                "نقش‌ها و دسترسی پنل مدیریت با کارفرما تأیید شود.",
            ),
        ),
        Branch(
            key="ecommerce",
            label_fa="فروشگاه اینترنتی",
            builder="webapp",
            triggers=("فروشگاه", "فروشگاهی", "سبد خرید", "درگاه پرداخت", "WooCommerce", "محصول"),
            services=("فروشگاه اینترنتی",),
            params=_bp(
                _p("catalog", "دسته‌های محصولات", "محصولات/دسته‌ها در کدام گروه‌ها نمایش داده شوند؟"),
                _p("currency", "واحد پول", "قیمت‌ها با چه واحدی نمایش داده شود؟", required=False, defaulted="تومان"),
                _p("payment_gateway", "درگاه پرداخت", "از کدام درگاه پرداخت استفاده شود؟"),
                _p("shipping", "روش ارسال", "ارسال به چه شکل انجام می‌شود؟"),
                _p("vat_percent", "مالیات بر ارزش افزوده", "درصد مالیات اعمال‌شده چند است؟", required=False, defaulted=""),
            ),
            artifacts=(
                "app/main.py", "app/db.py", "app/api.py", "app/cart.py", "static/index.html",
                "static/app.js", "static/styles.css", "sql/schema.sql", "requirements.txt",
                "docs/payments.md", "docs/runbook.md",
            ),
            gates=(
                "چرخه سبد خرید و پرداخت در حالت آزمایشی درگاه تست شود؛ مبلغ واقعی کسر نشود.",
                "قیمت، مالیات و هزینه ارسال با کارفرما تطبیق داده شود.",
                "موجودی و تصاویر محصولات پیش از تحویل بازبینی شود.",
            ),
        ),
        Branch(
            key="crm",
            label_fa="سامانه مدیریت ارتباط با مشتری",
            builder="webapp",
            triggers=("crm", "مدیریت مشتریان", "مدیریت ارتباط با مشتری", "قیف فروش", "پیگیری مشتری"),
            services=("سیستم CRM",),
            params=_bp(
                _p("pipeline_stages", "مراحل قیف فروش", "مراحل قیف فروش چه نام‌هایی دارند؟"),
                _p("modules", "ماژول‌ها", "ماژول‌های لازم (مشتریان، پیگیری، تسک‌ها، گزارش‌ها) کدام‌اند؟"),
                _p("users_roles", "نقش‌های کاربری", "چه نقش‌هایی در سامانه تعریف شود؟"),
                _p("reporting", "گزارش‌ها", "چه گزارش‌هایی لازم است؟", required=False),
            ),
            artifacts=(
                "app/main.py", "app/db.py", "app/api.py", "app/pipeline.py", "static/index.html",
                "static/app.js", "static/styles.css", "sql/schema.sql", "requirements.txt",
                "docs/runbook.md", "docs/reports.md",
            ),
            gates=(
                "مراحل قیف و مالکیت سرنخ‌ها با تیم فروش بازبینی شود.",
                "دسترسی نقش‌ها (مشاهده/ویرایش/حذف) روی داده واقعی آزمایش شود.",
                "پیش از ورود داده مشتری واقعی، نسخه پشتیبان گرفته شود.",
            ),
        ),
        Branch(
            key="erp",
            label_fa="سامانه برنامه‌ریزی منابع سازمانی",
            builder="webapp",
            triggers=("erp", "برنامه ریزی منابع", "انبار", "حسابداری", "تولید", "خرید و فروش", "امور مالی", "منابع انسانی"),
            services=("سیستم ERP", "سیستم حسابداری و مالی", "پلتفرم‌های سازمانی"),
            params=_bp(
                _p("modules", "ماژول‌های ERP", "کدام ماژول‌ها لازم‌اند؟ (مالی، انبار، خرید، فروش، تولید، منابع انسانی)"),
                _p("org_units", "واحد‌های سازمانی", "ساختار واحدها/مراکز هزینه چگونه است؟"),
                _p("approval_chain", "زنجیره تأیید", "اسناد توسط چه نقش‌هایی تأیید می‌شوند؟"),
                _p("accounting_code", "کدینگ حسابداری", "آیا کدینگ حساب‌ها موجود است؟ (در صورت نبود، درخواست شود)"),
                _p("integrations", "سامانه‌های متصل", "چه سامانه‌هایی باید متصل شوند؟", required=False),
            ),
            artifacts=(
                "app/main.py", "app/db.py", "app/api.py", "app/modules.py", "app/approvals.py",
                "static/index.html", "static/app.js", "static/styles.css", "sql/schema.sql",
                "requirements.txt", "docs/runbook.md", "docs/data-migration.md",
            ),
            gates=(
                "کدینگ حسابداری و زنجیره تأیید حتماً با مدیر مالی تأیید شود؛ این داده‌ها ساختنی نیستند.",
                "مانده‌های اول دوره با اسناد مشتری مطابقت داده شود.",
                "سطح دسترسی هر نقش روی حساب‌های واقعی پیش از بهره‌برداری آزمایش شود.",
            ),
        ),
        Branch(
            key="mobile_app",
            label_fa="اپلیکیشن موبایل",
            builder="mobile",
            triggers=("اپلیکیشن", "اپ موبایل", "اندروید", "Android", "ios", "IOS", "فلاتر", "Flutter", "react native"),
            services=("توسعه اپلیکیشن اندروید و iOS",),
            params=_bp(
                _p("platforms", "سکوها", "اپ برای کدام سکوها ساخته شود؟ (اندروید/iOS)"),
                _p("screens", "صفحات اپ", "اپ چه صفحه‌هایی دارد؟"),
                _p("app_bundle", "شناسه بسته", "شناسه بسته (com.example.app) چیست؟", required=False, defaulted=""),
                _p("backend_api", "سرور اپ", "آیا اپ به سامانه/API متصل می‌شود؟ (آدرس)", required=False),
            ),
            artifacts=(
                "pubspec.yaml", "lib/main.dart", "lib/theme.dart", "lib/screens/{slug}.dart",
                "pwa/index.html", "pwa/app.js", "pwa/styles.css",
                "docs/build-android.md", "docs/build-ios.md", "docs/api-contract.md",
            ),
            gates=(
                "خروجی روی دستگاه واقعی (نه فقط شبیه‌ساز) بازبینی شود.",
                "آیکون و نام برنامه با تأیید کارفرما نهایی شود.",
                "پیش از انتشار در کافه‌بازار/اپ‌استور، policies و حریم خصوصی بررسی شود.",
            ),
        ),
        Branch(
            key="automation",
            label_fa="ربات و اتوماسیون",
            builder="automation",
            triggers=("ربات", "bot", "Bot", "اتوماسیون", "چت‌بات", "چت بات", "تلگرام", "webhook", "وب‌هوک"),
            services=("ربات تلگرام", "دستیار هوشمند", "اتوماسیون فرآیندهای کسب‌وکار"),
            params=_bp(
                _p("platform", "بستر ربات", "ربات روی کدام بستر کار کند؟ (تلگرام/وب‌سایت/ایمیل)"),
                _p("flows", "سناریوها", "سناریوهای ربات کدام‌اند؟ (پاسخ/ثبت سفارش/گزارش)"),
                _p("token_source", "توکن/کلید", "کلید یا توکن دسترسی از کجا تأمین شود؟ (در مخزن ثبت نمی‌شود)"),
                _p("escalation", "ارجاع انسانی", "در چه شرایطی گفتگو به انسان واگذار شود؟"),
            ),
            artifacts=(
                "bot/main.py", "bot/flows.py", "bot/store.py", "bot/settings.py",
                "requirements.txt", "Dockerfile", "deploy/docker-compose.yml",
                "docs/deploy.md", "docs/privacy.md",
            ),
            gates=(
                "توکن واقعی فقط از طریق متغیر محیطی وارد شود؛ هرگز در مخزن کامیت نشود.",
                "پیام‌های خودکار ربات با کارفرما تأیید شود تا ادعای ساختگی تولید نکند.",
                "قوانین ارجاع به انسان روی گفتگوی واقعی آزمایش شود.",
            ),
        ),
        Branch(
            key="custom_app",
            label_fa="نرم‌افزار اختصاصی",
            builder="webapp",
            triggers=("نرم‌افزار", "نرم افزار", "سامانه", "داشبورد", "پلتفرم", "وب اپ"),
            services=("توسعه نرم‌افزار اختصاصی", "پلتفرم‌های سازمانی"),
            params=_bp(
                _p("modules", "ماژول‌های سامانه", "سامانه چه ماژول‌هایی داشته باشد؟"),
                _p("users_roles", "نقش‌های کاربری", "چه نقش‌هایی در سامانه تعریف شود؟", required=False),
                _p("data_entities", "موجودیت‌های داده", "اطلاعات اصلی که ذخیره می‌شوند کدام‌اند؟"),
            ),
            artifacts=(
                "app/main.py", "app/db.py", "app/api.py", "static/index.html", "static/app.js",
                "static/styles.css", "sql/schema.sql", "requirements.txt", "docs/runbook.md",
            ),
            gates=(
                "ماژول‌ها و موجودیت‌های داده با کارفرما بازبینی شود.",
                "اعتبارسنجی ورودی و گزارش‌خطا روی داده واقعی آزمایش شود.",
            ),
        ),
    )
}

# Ordered so a specific branch wins over the generic fallback when trigger counts tie.
PRIORITY: tuple[str, ...] = (
    "teaser", "wordpress", "ecommerce", "crm", "erp", "mobile_app", "automation", "custom_site", "custom_app",
)


def branch_label(key: str) -> str:
    b = BRANCHES.get(key)
    return b.label_fa if b else key
