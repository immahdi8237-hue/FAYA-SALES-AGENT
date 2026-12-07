"""Bot/automation builder: a working Telegram-ready bot skeleton with human-handoff rules.

Generated code reads its token from the environment, persists conversations in SQLite, and routes every
sensitive intent to a human — the same guardrails the sales line uses. It never hard-codes a token and
never claims a flow works until the operator has verified it against a real account.
"""
from __future__ import annotations

from string import Template

from app.faya_agent.blueprints import common
from app.faya_agent.requirements import BuildContext

MAIN_T = Template('''"""ربات $title — حلقه اصلی.

توکن فقط از متغیر محیطی FAYA_BOT_TOKEN خوانده می‌شود و در مخزن ثبت نمی‌گردد.
"""
import os

from bot import flows, store
from bot.settings import BRAND, ESCALATION_CHAT, POLL_SECONDS

store.init_db()


def handle_update(update: dict) -> str:
    """Process one incoming update and return the action taken (reply|escalated|ignored)."""
    text = (update.get("message") or {}).get("text", "")
    chat_id = (update.get("message") or {}).get("chat", {}).get("id")
    if not text or chat_id is None:
        return "ignored"
    decision = flows.decide(text, flows.last_stage(store.stage_for(chat_id)))
    if decision["escalate"]:
        store.log_escalation(chat_id, text, decision["reason"])
        store.set_stage(chat_id, "human")
        return "escalated"
    store.add_message(chat_id, "user", text)
    store.add_message(chat_id, "bot", decision["reply"])
    store.set_stage(chat_id, decision["stage"])
    return "reply"


def poll_once() -> int:
    """Placeholder for the long-polling loop; wiring the HTTP call happens once credentials exist."""
    return 0


if __name__ == "__main__":
    if not os.environ.get("FAYA_BOT_TOKEN"):
        raise SystemExit("FAYA_BOT_TOKEN تنظیم نشده است — ربات بدون توکن اجرا نمی‌شود.")
    print(f"ربات {BRAND} آماده است؛ ارجاع انسانی به {ESCALATION_CHAT or '⟪مقدار لازم: مقصد ارجاع⟫'}")
''')

FLOWS_T = Template('''"""سناریوهای گفتگو و قوانین ارجاع به انسان."""
from bot.settings import HUMAN_KEYWORDS

STAGES = ["greeting", "need", "details", "quote", "handoff", "human"]

$flows_block


def last_stage(stage: str | None) -> str:
    return stage if stage in STAGES else "greeting"


def decide(text: str, stage: str) -> dict:
    low = (text or "").strip()
    if any(k in low for k in HUMAN_KEYWORDS) or stage == "human":
        return {"escalate": True, "reason": "درخواست گفتگوی انسانی یا موضوع حساس", "reply": "", "stage": "human"}
    reply = REPLIES.get(stage) or REPLIES["greeting"]
    return {"escalate": False, "reason": "", "reply": reply, "stage": _next(stage)}


def _next(stage: str) -> str:
    idx = STAGES.index(stage) if stage in STAGES else 0
    return STAGES[min(idx + 1, len(STAGES) - 2)]
''')

STORE_T = Template('''"""ذخیره گفتگوها در SQLite (بدون وابستگی خارجی)."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from bot.settings import DB_PATH


def _conn() -> sqlite3.Connection:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                     " chat_id INTEGER NOT NULL, role TEXT NOT NULL, body TEXT NOT NULL, at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS stages (chat_id INTEGER PRIMARY KEY, stage TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS escalations (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                     " chat_id INTEGER NOT NULL, body TEXT NOT NULL, reason TEXT, at TEXT NOT NULL)")


def add_message(chat_id: int, role: str, body: str) -> None:
    with _conn() as conn:
        conn.execute("INSERT INTO messages (chat_id, role, body, at) VALUES (?, ?, ?, ?)",
                     (chat_id, role, body, datetime.now(timezone.utc).isoformat()))


def set_stage(chat_id: int, stage: str) -> None:
    with _conn() as conn:
        conn.execute("INSERT INTO stages (chat_id, stage) VALUES (?, ?) "
                     "ON CONFLICT(chat_id) DO UPDATE SET stage = excluded.stage", (chat_id, stage))


def stage_for(chat_id: int) -> str | None:
    with _conn() as conn:
        cur = conn.execute("SELECT stage FROM stages WHERE chat_id = ?", (chat_id,))
        row = cur.fetchone()
        return row["stage"] if row else None


def log_escalation(chat_id: int, body: str, reason: str) -> None:
    with _conn() as conn:
        conn.execute("INSERT INTO escalations (chat_id, body, reason, at) VALUES (?, ?, ?, ?)",
                     (chat_id, body, reason, datetime.now(timezone.utc).isoformat()))


def export_jsonl(path: str) -> int:
    """خروجی گفتگوها برای بازبینی انسانی و بهبود سناریوها."""
    with _conn() as conn, open(path, "w", encoding="utf-8") as fh:
        count = 0
        for row in conn.execute("SELECT chat_id, role, body, at FROM messages ORDER BY id"):
            fh.write(json.dumps(dict(row), ensure_ascii=False) + "\\n")
            count += 1
        return count
''')

SETTINGS_T = Template('''"""تنظیمات ربات — همه از محیط، هیچ رمزی در کد نیست."""
import os

BRAND = os.environ.get("FAYA_BRAND", "$brand")
DB_PATH = os.environ.get("FAYA_BOT_DB", "data/bot.sqlite3")
ESCALATION_CHAT = os.environ.get("FAYA_ESCALATION_CHAT", "")
POLL_SECONDS = int(os.environ.get("FAYA_POLL_SECONDS", "25"))
HUMAN_KEYWORDS = [k for k in "$escalation".split("|") if k]
''')

REQ_T = Template('''# وابستگی‌های ربات
# هسته ربات با پایگان استاندارد کار می‌کند؛ برای اتصال به تلگرام:
python-telegram-bot>=21
''')

DOCKER_T = Template('''FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot ./bot
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "bot.main"]
''')

COMPOSE_T = Template('''services:
  bot:
    build: .
    restart: unless-stopped
    environment:
      FAYA_BOT_TOKEN: "$${FAYA_BOT_TOKEN}"
      FAYA_BRAND: "$brand"
      FAYA_ESCALATION_CHAT: "$escalation_chat"
    volumes:
      - ./data:/app/data
''')

DEPLOY_T = Template('''# استقرار ربات $title

۱. توکن ربات را از Father تلگرام با حساب کارفرما بگیرید (نه حساب شخصی تیم).
۲. `FAYA_BOT_TOKEN` را فقط در محیط اجرا تنظیم کنید؛ در فایل یا مخزن نوشته نشود.
۳. `docker compose up -d` و سپس لاگ را ببینید: `docker compose logs -f bot`.
۴. با یک حساب آزمایشی هر سناریو را طی کنید و گفتگوها را با `bot.store.export_jsonl` بازبینی کنید.

## پیش از تحویل
- [ ] پیام‌های خودکار توسط کارفرما تأیید شده باشد.
- [ ] ارجاع به انسان روی موضوعات قیمت/قرارداد/شکایت کار کند.
- [ ] نرخ ارسال پیام محدود باشد تا اکانت مسدود نشود.
''')

PRIVACY_T = Template('''# حریم خصوصی ربات $title

- ربات فقط پیام‌های ارسالی کاربر را در `data/bot.sqlite3` نگاه می‌دارد.
- شماره، ایمیل یا داده مالی کاربر درخواست نمی‌شود مگر در فرمی که کارفرما تأیید کرده باشد.
- امکان حذف گفتگوی یک کاربر: `DELETE FROM messages WHERE chat_id = ?`.
- داده‌ها برای آموزش هیچ مدل خارجی ارسال نمی‌شوند.
''')


def build(ctx: BuildContext) -> dict[str, str]:
    brand = ctx.value("brand_name")
    flows_names = _flow_names(ctx)
    block = "REPLIES = {\n"
    for i, (stage, text) in enumerate(flows_names):
        block += f'    "{stage}": {text!r},\n'
    block += '    "greeting": ' + repr(f"سلام! {brand} در خدمت شماست. چطور می‌توانم کمک کنم؟") + ",\n}\n"

    escalation = ctx.value("escalation").replace("،", "|").replace(",", "|")
    files = {
        "bot/__init__.py": f'"""ربات {ctx.project_title}."""\n',
        "bot/main.py": MAIN_T.substitute(title=ctx.project_title, brand=brand,
                                         escalation_chat=ctx.optional("contact_channel")),
        "bot/flows.py": FLOWS_T.substitute(flows_block=block),
        "bot/store.py": STORE_T.substitute(),
        "bot/settings.py": SETTINGS_T.substitute(brand=brand, escalation=escalation),
        "requirements.txt": REQ_T.substitute(),
        "Dockerfile": DOCKER_T.substitute(),
        "deploy/docker-compose.yml": COMPOSE_T.substitute(brand=brand, escalation_chat=""),
        "docs/deploy.md": DEPLOY_T.substitute(title=ctx.project_title),
        "docs/privacy.md": PRIVACY_T.substitute(title=ctx.project_title),
        ".env.example": "FAYA_BOT_TOKEN=\nFAYA_BRAND=" + brand + "\nFAYA_ESCALATION_CHAT=\n",
    }
    files["README.md"] = common.readme(ctx, [
        "python -m venv venv و فعال‌سازی",
        "pip install -r requirements.txt",
        "FAYA_BOT_TOKEN را در محیط اجرا تنظیم کنید (نه در فایل)",
        "docker compose up -d  یا  python -m bot.main",
    ], [
        ("bot/flows.py", "سناریوها و قوانین ارجاع به انسان"),
        ("bot/store.py", "نگهداری گفتگو و خروجی برای بازبینی"),
        ("docs/deploy.md", "مراحل استقرار و کنترل‌های پیش از تحویل"),
        ("docs/privacy.md", "حریم خصوصی و حذف داده کاربر"),
        ("PARAMS.md", "پارامترهای منتظر تأیید کارفرما"),
    ])
    files["docs/BRIEF.md"] = common.brief_md(ctx)
    files["PARAMS.md"] = common.params_md(ctx)
    files["DELIVERY.md"] = common.delivery_md(ctx)
    files[".gitignore"] = common.gitignore(ctx)
    return files


_STAGE_BY_HINT = [
    ("need", "لطفاً بفرمایید چه خدمتی نیاز دارید تا شما را به کارشناس مربوطه برسانم."),
    ("details", "برای بررسی دقیق‌تر، چند پرسش کوتاه داریم؛ پس از پاسخ، پیشنهاد فنی ارسال می‌شود."),
    ("quote", "بررسی قیمت و زمان نیازمند تأیید تیم است؛ همکار انسانی به‌زودی پاسخ می‌دهد."),
]


def _flow_names(ctx: BuildContext) -> list[tuple[str, str]]:
    raw = ctx.params.get("flows") or ""
    names = [n.strip() for n in raw.replace("|", "،").split("،") if n.strip()]
    out: list[tuple[str, str]] = []
    for i, (stage, default) in enumerate(_STAGE_BY_HINT):
        label = names[i] if i < len(names) else ""
        out.append((stage, default if not label else f"سناریو «{label}»: " + default))
    return out
