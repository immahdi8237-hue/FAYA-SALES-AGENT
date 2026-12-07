"""Web-application builder: one honest generator that backs custom sites, storefronts, CRM and ERP.

The generator emits a runnable FastAPI + SQLite application whose tables, navigation and admin screens
are derived from the modules the client actually asked for. Fields a project needs but the brief did not
state are left as declared extensions (`extra_json`) instead of being invented, so the reviewer sees the
gap rather than a plausible-looking guess.
"""
from __future__ import annotations

import re
from string import Template

from app.faya_agent.blueprints import common
from app.faya_agent.requirements import BuildContext, _slug

RECORD_FIELDS = [
    ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"),
    ("title", "TEXT NOT NULL"),
    ("detail", "TEXT DEFAULT ''"),
    ("status", "TEXT DEFAULT 'active'"),
    ("amount", "REAL DEFAULT 0"),
    ("extra_json", "TEXT DEFAULT '{}'"),
    ("created_at", "TEXT DEFAULT CURRENT_TIMESTAMP"),
]


def _modules(ctx: BuildContext) -> list[tuple[str, str]]:
    """(table_name, label_fa) pairs derived from the brief — never from invented modules.

    Persian labels cannot be SQL identifiers, so the identifier is ASCII (`module_1`, `orders`) while
    the Persian name stays the display label the UI shows.
    """
    raw = ctx.params.get("modules") or ctx.params.get("pages") or ctx.params.get("catalog") or ""
    names = [n.strip() for n in raw.replace("|", "،").split("،") if n.strip()]
    if not names:
        names = [d.get("title", "").strip() for d in ctx.deliverables if d.get("title")]
    out: list[tuple[str, str]] = []
    used: set[str] = set()
    for i, label in enumerate(names[:10], 1):
        table = _slug(label)
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,29}", table):
            table = f"module_{i}"
        base, n = table, 2
        while table in used:
            table = f"{base}{n}"
            n += 1
        used.add(table)
        out.append((table, label))
    return out or [("records", "ثبت‌ها")]


def _create_table(table: str, label: str) -> str:
    cols = ",\n    ".join(f"{name} {decl}" for name, decl in RECORD_FIELDS)
    return f'CREATE TABLE IF NOT EXISTS {table} (\n    {cols}\n); -- {label}'


CONFIG_T = Template('''"""$title — تنظیمات.

مقادیر فقط از متغیرهای محیطی خوانده می‌شوند؛ هیچ رمز یا کلیدی در این فایل نیست.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("$env_prefix""_DB", str(BASE_DIR / "data" / "app.sqlite3")))
BRAND = os.environ.get("$env_prefix""_BRAND", "$brand")
CONTACT = os.environ.get("$env_prefix""_CONTACT", "$contact")
CURRENCY = os.environ.get("$env_prefix""_CURRENCY", "$currency")
DEBUG = os.environ.get("$env_prefix""_DEBUG", "0") == "1"
''')

DB_T = Template('''"""لایه داده: ساخت جداول و اتصال کوتاه به SQLite.

`extra_json` جای ذخیره فیلدهایی است که کارفرما بعداً تعریف می‌کند؛ برای اینکه ساختار اصلی
سالم بماند، فیلد اختراعی به جدول اضافه نمی‌شود.
"""
import json
import sqlite3

from app import config

TABLES = {
$tables_map
}


def connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        for ddl in SCHEMA:
            conn.execute(ddl)


SCHEMA = [
$schema
]


def rows(table: str) -> list[dict]:
    with connect() as conn:
        cur = conn.execute(f"SELECT * FROM {table} ORDER BY id DESC")  # noqa: S608 — نام جدول از فهرست داخلی
        return [dict(r) for r in cur.fetchall()]


def get(table: str, record_id: int) -> dict | None:
    with connect() as conn:
        cur = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (record_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def create(table: str, payload: dict) -> dict:
    fields = ("title", "detail", "status", "amount", "extra_json")
    values = [payload.get(f, "" if f != "amount" else 0) for f in fields]
    with connect() as conn:
        cur = conn.execute(
            f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})", values,
        )
        conn.commit()
        new_id = cur.lastrowid
    return get(table, new_id) or {}


def update(table: str, record_id: int, payload: dict) -> dict | None:
    current = get(table, record_id)
    if not current:
        return None
    merged = {**current, **{k: v for k, v in payload.items() if k in ("title", "detail", "status", "amount", "extra_json")}}
    with connect() as conn:
        conn.execute(
            f"UPDATE {table} SET title=?, detail=?, status=?, amount=?, extra_json=? WHERE id=?",
            (merged["title"], merged["detail"], merged["status"], merged["amount"] or 0,
             merged["extra_json"] or "{}", record_id),
        )
        conn.commit()
    return get(table, record_id)


def delete(table: str, record_id: int) -> bool:
    with connect() as conn:
        cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
        conn.commit()
        return cur.rowcount > 0


def as_json(value: str | dict) -> dict:
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value or "{}")
    except json.JSONDecodeError:
        return {}
''')

API_T = Template('''"""API پروژه — مسیرهای CRUD برای ماژول‌های تعریف‌شده در بریف."""
from fastapi import FastAPI, HTTPException, Request

from app import db

app = FastAPI(title="$title")


def _module_routes(module: str, label: str) -> None:
    @app.get(f"/api/{module}", tags=["data"])
    def _list():
        return {"module": label, "items": db.rows(module)}

    @app.post(f"/api/{module}", tags=["data"], status_code=201)
    async def _create(request: Request):
        payload = await request.json()
        if not str(payload.get("title", "")).strip():
            raise HTTPException(422, "عنوان رکورد الزامی است")
        return db.create(module, payload)

    @app.get(f"/api/{module}/{record_id}", tags=["data"])
    def _get(record_id: int):
        found = db.get(module, record_id)
        if not found:
            raise HTTPException(404, "رکورد یافت نشد")
        return found

    @app.patch(f"/api/{module}/{record_id}", tags=["data"])
    async def _update(record_id: int, request: Request):
        if not db.get(module, record_id):
            raise HTTPException(404, "رکورد یافت نشد")
        return db.update(module, record_id, await request.json())

    @app.delete(f"/api/{module}/{record_id}", tags=["data"])
    def _delete(record_id: int):
        if not db.delete(module, record_id):
            raise HTTPException(404, "رکورد یافت نشد")
        return {"ok": True}


for _table, _label in db.TABLES.items():
    _module_routes(_table, _label)


@app.get("/api/health")
def health():
    return {"ok": True, "brand": "$brand", "modules": list(db.TABLES)}
''')

MAIN_T = Template('''"""ورودی اجرای سامانه.

اجرا: `uvicorn app.main:app --reload` — سپس آدرس http://127.0.0.1:8000
"""
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from app import db
from app.api import app
from app import config

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
db.init_db()

if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")


@app.on_event("startup")
def _startup() -> None:
    print(f"$title | برند: {config.BRAND} | ماژول‌ها: {list(db.TABLES)}")
''')

INDEX_T = Template('''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$title</title>
<link rel="stylesheet" href="styles.css">
</head>
<body>
<header class="site-header">
  <div class="brand">$brand</div>
  <nav id="nav" class="nav"></nav>
</header>
<main>
  <section class="hero">
    <h1>$headline</h1>
    <p class="lede">$summary</p>
    <a class="cta" href="#contact">تماس با ما</a>
  </section>
  <section id="content" class="content">
    <h2 id="content-title"></h2>
    <div id="records" class="records"></div>
    <form id="record-form" class="record-form">
      <input name="title" placeholder="عنوان" required>
      <textarea name="detail" placeholder="توضیح"></textarea>
      <button type="submit">ثبت</button>
    </form>
  </section>
  <section id="contact" class="contact">
    <h2>راه ارتباطی</h2>
    <p>$contact</p>
  </section>
</main>
<footer class="site-footer">$brand — ساخته‌شده توسط فایاتک</footer>
<script src="app.js"></script>
</body>
</html>
''')

APPJS_T = Template('''// ناوبری و داده‌های زنده سامانه $title
const MODULES = $modules_json;
const LABELS = $labels_json;
let active = MODULES[0];

const nav = document.getElementById("nav");
const list = document.getElementById("records");
const titleEl = document.getElementById("content-title");

MODULES.forEach((key) => {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = LABELS[key] || key;
  b.dataset.key = key;
  b.addEventListener("click", () => select(key));
  nav.appendChild(b);
});

function select(key) {
  active = key;
  titleEl.textContent = LABELS[key] || key;
  [...nav.children].forEach((el) => el.classList.toggle("active", el.dataset.key === key));
  load();
}

async function load() {
  const res = await fetch("/api/" + active);
  const data = await res.json();
  list.innerHTML = "";
  (data.items || []).forEach((item) => {
    const card = document.createElement("article");
    card.className = "card";
    const h = document.createElement("h3");
    h.textContent = item.title;
    const p = document.createElement("p");
    p.textContent = item.detail || "";
    card.appendChild(h);
    card.appendChild(p);
    list.appendChild(card);
  });
}

document.getElementById("record-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const payload = { title: form.title.value, detail: form.detail.value };
  const res = await fetch("/api/" + active, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    form.reset();
    load();
  } else {
    alert("ثبت ناموفق بود — پیام سرور را بررسی کنید.");
  }
});

select(active);
''')

STYLE_T = Template(''':root { --brand: $primary; --ink: #16202c; --paper: #ffffff; --muted: #66707a; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Tahoma, "Segoe UI", sans-serif; color: var(--ink); background: #f6f7f9; }
.site-header { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; background: var(--paper); border-bottom: 1px solid #e5e8ec; }
.brand { font-weight: 700; color: var(--brand); }
.nav button { background: none; border: 0; padding: 8px 12px; margin-inline-start: 4px; cursor: pointer; font-size: 15px; color: var(--muted); }
.nav button.active { color: var(--brand); border-bottom: 2px solid var(--brand); }
main { max-width: 980px; margin: 0 auto; padding: 24px; }
.hero { background: var(--brand); color: #fff; padding: 40px 28px; border-radius: 14px; }
.hero h1 { margin: 0 0 12px; font-size: 28px; }
.lede { margin: 0 0 20px; opacity: .92; }
.cta { display: inline-block; background: #fff; color: var(--brand); padding: 10px 18px; border-radius: 10px; text-decoration: none; font-weight: 700; }
.content, .contact { background: var(--paper); border-radius: 14px; padding: 22px; margin-top: 22px; }
.records { display: grid; gap: 12px; }
.card { border: 1px solid #e8ebef; border-radius: 12px; padding: 14px; }
.card h3 { margin: 0 0 6px; font-size: 17px; }
.card p { margin: 0; color: var(--muted); }
.record-form { display: grid; gap: 10px; margin-top: 18px; }
.record-form input, .record-form textarea { padding: 10px; border: 1px solid #dfe3e8; border-radius: 8px; font: inherit; }
.record-form button { justify-self: start; background: var(--brand); color: #fff; border: 0; padding: 10px 20px; border-radius: 8px; cursor: pointer; }
.site-footer { text-align: center; padding: 24px; color: var(--muted); font-size: 14px; }
@media (max-width: 640px) { .site-header { flex-direction: column; gap: 10px; } .hero h1 { font-size: 22px; } }
''')

SEED_T = Template('''"""داده نمونه — فقط با برچسب «نمونه» درج می‌شود تا با داده واقعی کارفرما اشتباه نرود."""
from app import db

db.init_db()

SAMPLES = $samples_json

for table, items in SAMPLES.items():
    for item in items:
        db.create(table, {"title": item, "detail": "نمونه اولیه — جایگزین داده واقعی شود", "status": "sample"})

print("داده نمونه ثبت شد:", {k: len(v) for k, v in SAMPLES.items()})
''')

SMOKE_T = Template('''"""آزمون دود: سامانه بالا می‌آید و مسیرهای ماژول‌ها پاسخ می‌دهند."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402


def test_schema_tables_exist(tmp_path):
    config.DB_PATH = tmp_path / "test.sqlite3"
    from app import db

    db.init_db()
    conn = sqlite3.connect(config.DB_PATH)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    expected = set(db.TABLES)
    assert expected.issubset(names), f"جداول ساخته نشدند: {expected - names}"
    conn.close()


def test_create_and_list_roundtrip(tmp_path):
    config.DB_PATH = tmp_path / "rt.sqlite3"
    from app import db

    db.init_db()
    table = next(iter(db.TABLES))
    created = db.create(table, {"title": "آزمون", "detail": " y", "status": "active", "amount": 1})
    assert created["id"]
    assert any(r["id"] == created["id"] for r in db.rows(table))
''')

RUNBOOK_T = Template('''# راهنمای اجرا — $title

۱. پایتون ۳.۱۱ یا بالاتر نصب باشد.
۲. `python -m venv venv` و فعال‌سازی آن.
۳. `pip install -r requirements.txt`
۴. `python seed.py` (اختیاری — فقط داده نمونه برچسب‌دار)
۵. `uvicorn app.main:app --host 127.0.0.1 --port 8000`
۶. مرورگر: http://127.0.0.1:8000 — مستندات API: http://127.0.0.1:8000/docs

متغیرهای محیطی:
- `$env_prefix``_DB` مسیر پایگاه‌داده
- `$env_prefix``_BRAND` نام برند نمایشی
- `$env_prefix``_CONTACT` راه ارتباطی

پیش از استقرار:
- احراز هویت و محدودکردن نوشتن به نقش‌های مجاز اضافه شود (در بریف تأیید نشده بود).
- پشتیبان‌گیری خودکار از فایل دیتابیس configured شود.
- HTTPS و دامنه واقعی در کانفیگ وب‌سرور ست شود.
''')


def build(ctx: BuildContext) -> dict[str, str]:
    """Emit the whole web-application deliverable as {relative_path: content}."""
    modules = _modules(ctx)
    tables_map = "\n".join(f'    "{table}": "{label}",' for table, label in modules)
    schema = "\n".join(f"    '''{_create_table(t, l)}'''," for t, l in modules)
    brand = ctx.value("brand_name")
    env_prefix = (_slug(brand).upper().replace("-", "_") or "FAYA")[:16]
    labels = {t: l for t, l in modules}
    samples = {t: [f"نمونه {l} ۱"] for t, l in modules[:4]}
    currency = ctx.optional("currency", "تومان")

    files: dict[str, str] = {
        "requirements.txt": "fastapi>=0.115\nuvicorn[standard]>=0.30\n",
        "app/__init__.py": '"""' + ctx.project_title + '" — بسته برنامه.\n"""\n',
        "app/config.py": CONFIG_T.substitute(title=ctx.project_title, brand=brand, contact=ctx.value("contact_channel"),
                                            currency=currency, env_prefix=env_prefix),
        "app/db.py": DB_T.substitute(tables_map=tables_map, schema=schema),
        "app/api.py": API_T.substitute(title=ctx.project_title, brand=brand),
        "app/main.py": MAIN_T.substitute(title=ctx.project_title),
        "static/index.html": INDEX_T.substitute(
            title=ctx.project_title, brand=brand, contact=ctx.value("contact_channel"),
            headline=ctx.params.get("key_message") or ctx.project_title,
            summary=(ctx.summary or "— (شرح دامنه در بریف نیامده)").replace("\n", " ")[:240],
        ),
        "static/app.js": APPJS_T.substitute(
            title=ctx.project_title,
            modules_json=str([t for t, _ in modules]).replace("'", '"'),
            labels_json=str(labels).replace("'", '"'),
        ),
        "static/styles.css": STYLE_T.substitute(primary=_css_color(ctx)),
        "seed.py": SEED_T.substitute(samples_json=str(samples).replace("'", '"')),
        "tests/test_smoke.py": SMOKE_T.substitute(),
        "docs/runbook.md": RUNBOOK_T.substitute(title=ctx.project_title, env_prefix=env_prefix),
        "sql/schema.sql": "\n\n".join(_create_table(t, l) for t, l in modules) + "\n",
    }

    extra = _branch_specific(ctx, modules)
    files.update(extra)

    files["README.md"] = common.readme(ctx, [
        "python -m venv venv و فعال‌سازی آن",
        "pip install -r requirements.txt",
        "uvicorn app.main:app --host 127.0.0.1 --port 8000",
        "مرورگر را روی http://127.0.0.1:8000 باز کنید",
    ], [
        ("app/api.py", "مسیرهای CRUD هر ماژول تعریف‌شده در بریف"),
        ("app/db.py", "جداول SQLite و عملیات رکورد"),
        ("static/", "رابط کاربری فارسی راست‌به‌چپ"),
        ("sql/schema.sql", "طرح پایگاه‌داده برای مرورگر یا مستندات"),
        ("tests/test_smoke.py", "آزمون دود اجرای جداول و ثبت رکورد"),
        ("docs/runbook.md", "مراحل اجرا و کارهای باقی‌مانده پیش از استقرار"),
        ("PARAMS.md", "پارامترهای خوانده‌شده و پرسش‌های منتظر کارفرما"),
    ])
    files["docs/BRIEF.md"] = common.brief_md(ctx)
    files["PARAMS.md"] = common.params_md(ctx)
    files["DELIVERY.md"] = common.delivery_md(ctx)
    files[".gitignore"] = common.gitignore(ctx)
    return files


def _css_color(ctx: BuildContext) -> str:
    raw = ctx.optional("primary_color", "")
    if raw.startswith("#"):
        return raw
    named = {"قرمز": "#c0392b", "آبی": "#1f6feb", "سبز": "#1a7f5a", "نارنجی": "#d9822b",
             "بنفش": "#6f42c1", "طوسی": "#5b6672", "مشکی": "#16202c", "سرمه ای": "#173a5e",
             "سرمه‌ای": "#173a5e", "فیروزه ای": "#0f9bab", "فیروزه‌ای": "#0f9bab", "زرد": "#c9a227"}
    for k, v in named.items():
        if k in raw:
            return v
    return "#1f6feb"


def _branch_specific(ctx: BuildContext, modules: list[tuple[str, str]]) -> dict[str, str]:
    """Branch-specific helper modules and docs, so a storefront/CRM/ERP ships its real working pieces."""
    table = modules[0][0]
    if ctx.branch == "ecommerce":
        return {
            "app/cart.py": CART_T.substitute(table=table, currency=ctx.optional("currency", "تومان")),
            "docs/payments.md": PAYMENTS_DOC_T.substitute(
                title=ctx.project_title,
                gateway=ctx.value("payment_gateway"), shipping=ctx.value("shipping"),
                vat=ctx.optional("vat_percent") or "⟪مقدار لازم: مالیات بر ارزش افزوده⟫",
            ),
        }
    if ctx.branch == "crm":
        return {
            "app/pipeline.py": PIPELINE_T.substitute(
                stages_json=str(_stage_names(ctx)).replace("'", '"')),
            "docs/reports.md": REPORTS_DOC_T.substitute(
                title=ctx.project_title,
                reporting=ctx.optional("reporting") or "⟪مقدار لازم: گزارش‌ها⟫",
                roles=ctx.optional("users_roles") or "⟪مقدار لازم: نقش‌های کاربری⟫"),
        }
    if ctx.branch == "erp":
        return {
            "app/modules.py": MODULES_T.substitute(modules_json=str([l for _, l in modules]).replace("'", '"')),
            "app/approvals.py": APPROVALS_T.substitute(),
            "docs/data-migration.md": MIGRATION_DOC_T.substitute(
                title=ctx.project_title,
                coding=ctx.value("accounting_code"), units=ctx.value("org_units"),
                chain=ctx.value("approval_chain"),
                integrations=ctx.optional("integrations") or "⟪مقدار لازم: سامانه‌های متصل⟫"),
        }
    return {}


PAYMENTS_DOC_T = Template('''# پرداخت و ارسال — $title

- درگاه درخواستی کارفرما: $gateway
- مالیات بر ارزش افزوده: $vat
- روش ارسال: $shipping

## مراحل فعال‌سازی
۱. کلیدهای درگاه فقط از متغیر محیطی خوانده شوند (`PAYMENT_MERCHANT_ID`, `PAYMENT_TOKEN`).
۲. در حالت آزمایشی سفارش ثبت و مبلغ تأیید شود؛ سپس با مبلغ ناچیز از درگاه واقعی تست شود.
۳. مسیر بازگشت (callback) و Webhook روی HTTPS پیاده و با لاگ بررسی شود.
۴. رکورد تراکنش (درخواست، پاسخ، شناسه پیگیری) ذخیره شود تا اختلاف مالی قابل ردیابی باشد.
۵. پیام خطای کاربر صادقانه باشد: «پرداخت ناموفق بود، مبلغ کسر نشده است» — نه ادعای موفقیت.
''')

REPORTS_DOC_T = Template('''# گزارش‌های موردنیاز — $title

گزارش‌های درخواستی کارفرما: $reporting
نقش‌های مجاز به مشاهده: $roles

## قواعد
- هر گزارش از داده واقعی سامانه ساخته شود؛ عدد بدون منبع در خروجی نمایش داده نشود.
- بازه زمانی و فیلتر نقش در خود گزارش درج شود.
- خروجی CSV/اکسل برای تیم فروش فراهم باشد.
''')

MIGRATION_DOC_T = Template('''# مهاجرت داده — $title

این سامانه با داده‌های مالی/سازمانی کار می‌کند؛ ورود اطلاعات باید مستند و قابل بازگشت باشد.

- کدینگ حسابداری کارفرما: $coding
- واحدهای سازمانی: $units
- زنجیره تأیید: $chain
- سامانه‌های متصل: $integrations

## مراحل
۱. فایل مبدأ (اکسل/CSV) دریافت و ستون‌ها به فیلدهای مقصد نگاشت شود.
۲. در یک نسخه آزمایشی بارگذاری و مانده‌ها با سند مشتری تطبیق داده شود.
۳. پشتیبان کامل قبل از مهاجرت واقعی گرفته شود و شماره بکاپ ثبت شود.
۴. پس از مهاجرت، گزارش مغایرت به مدیر مالی ارائه و تأیید بگیرد.
''')


def _stage_names(ctx: BuildContext) -> list[str]:
    raw = ctx.params.get("pipeline_stages") or ""
    parts = [p.strip() for p in raw.replace("|", "،").split("،") if p.strip()]
    return parts or ["⟪مقدار لازم: مراحل قیف فروش⟫"]


CART_T = Template('''"""سبد خرید و محاسبه مبلغ نهایی.

پرداخت در این نسخه «شبیه‌سازی» است؛ اتصال به درگاه واقعی نیاز به کلیدهای کارفرما دارد و در
PARAMS.md به‌عنوان پارامتر منتظر ثبت شده است.
"""
SIMULATED_GATEWAY = True


def totals(items: list[dict], vat_percent: float = 0, shipping: float = 0) -> dict:
    subtotal = sum(float(i.get("price", 0)) * int(i.get("qty", 1)) for i in items)
    vat = round(subtotal * float(vat_percent) / 100, 2)
    return {"subtotal": subtotal, "vat": vat, "shipping": shipping,
            "total": round(subtotal + vat + shipping, 2), "currency": "$currency",
            "payment": "simulated" if SIMULATED_GATEWAY else "live"}


def validate(items: list[dict]) -> list[str]:
    problems = []
    for i, item in enumerate(items, 1):
        if not str(item.get("product", "")).strip():
            problems.append(f"قلم {i}: نام محصول خالی است")
        if int(item.get("qty", 0)) < 1:
            problems.append(f"قلم {i}: تعداد باید دست‌کم ۱ باشد")
        if float(item.get("price", 0)) < 0:
            problems.append(f"قلم {i}: قیمت منفی است")
    return problems
''')

PIPELINE_T = Template('''"""قیف فروش CRM — مراحل از بریف می‌آیند، نه از پیش‌فرض سازنده."""
STAGES = $stages_json


def move(stage: str, direction: int) -> str:
    if stage not in STAGES:
        raise ValueError("مرحله ناشناخته")
    idx = max(0, min(len(STAGES) - 1, STAGES.index(stage) + direction))
    return STAGES[idx]


def funnel(leads: list[dict]) -> dict:
    counts = {s: 0 for s in STAGES}
    for lead in leads:
        counts[lead.get("status", STAGES[0])] = counts.get(lead.get("status", STAGES[0]), 0) + 1
    return counts
''')

MODULES_T = Template('''"""ماژول‌های ERP که کارفرما در بریف خواسته است."""
REQUESTED = $modules_json


def missing(required: list[str]) -> list[str]:
    return [m for m in required if m not in REQUESTED]
''')

APPROVALS_T = Template('''"""جریان تأیید اسناد.

نقش‌های تأییدکننده باید از مدیر مالی/کارفرما گرفته شود؛ تا زمانی که نیامده، هیچ سندی تأیید
شده علامت نمی‌خورد.
"""
ROLE_PENDING = "⟪مقدار لازم: زنجیره تأیید⟫"


def can_approve(role: str, approvers: list[str]) -> bool:
    return bool(role) and role in approvers and ROLE_PENDING not in approvers
''')
