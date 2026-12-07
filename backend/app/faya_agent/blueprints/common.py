"""Documents every builder emits alongside the code: brief, parameter sheet, delivery checklist.

These files are what make an agent-produced deliverable reviewable by a human: the reviewer can see
which values were read from the approved brief, which are technical defaults, and which still need the
client — instead of trusting a finished-looking artifact.
"""
from __future__ import annotations

from app.faya_agent.catalog import BRANCHES
from app.faya_agent.requirements import BuildContext, params_for_docs

AGENT_VERSION = "faya-local-builder/1.0"


def _param_table(ctx: BuildContext) -> str:
    rows = params_for_docs(ctx)
    lines = ["| پارامتر | مقدار | منبع | وضعیت |", "|---|---|---|---|"]
    for r in rows:
        val = r["value"] or "—"
        src = r["source"] or "—"
        status = "منتظر تأیید کارفرما" if r["pending"] else ("پیش‌فرض فنی" if src.startswith("پیش‌فرض") else "از بریف")
        lines.append(f"| {r['label_fa']} | {val} | {src} | {status} |")
    return "\n".join(lines)


def brief_md(ctx: BuildContext) -> str:
    branch = BRANCHES[ctx.branch]
    lines = [
        f"# بریف ساخت — {ctx.project_title}",
        "",
        f"- کد تسک: `{ctx.task_code}`",
        f"- شاخه ساخت: {branch.label_fa}",
        f"- سازنده: فایا ایجنت (موتور محلی، بدون مدل پولی)",
        "",
        "## دامنه توافقی",
        ctx.summary.strip() or "— (در بریف ذکر نشده)",
        "",
        "## اقلام قابل‌تحویل ثبت‌شده",
    ]
    if ctx.deliverables:
        lines += [f"{i}. {d.get('title', '')}" for i, d in enumerate(ctx.deliverables, 1)]
    else:
        lines.append("— (قلمی ثبت نشده)")
    lines += ["", "## مایلستون‌ها"]
    if ctx.milestones:
        lines += [f"{i}. {m.get('title', '')} — سررسید: {m.get('due', '—')}" for i, m in enumerate(ctx.milestones, 1)]
    else:
        lines.append("— (مایلستونی ثبت نشده)")
    return "\n".join(lines) + "\n"


def params_md(ctx: BuildContext) -> str:
    pending = [r for r in params_for_docs(ctx) if r["pending"]]
    lines = [
        "# پارامترهای پروژه",
        "",
        "مقادیر زیر از بریف تأییدشده استخراج شده‌اند. هر خانه‌ای که در بریف نبود، «منتظر تأیید کارفرما»",
        "علامت‌گذاری شده و سازنده آن را ساخته نیست؛ پیش از تحویل باید پر شود.",
        "",
        _param_table(ctx),
    ]
    if pending:
        lines += ["", "## پرسش‌هایی که باید از کارفرما پرسیده شود", ""]
        lines += [f"{i}. {r['question_fa']}" for i, r in enumerate(pending, 1)]
    else:
        lines += ["", "همه پارامترهای لازم از بریف خوانده شد.", ""]
    return "\n".join(lines) + "\n"


def delivery_md(ctx: BuildContext) -> str:
    branch = BRANCHES[ctx.branch]
    lines = [
        f"# چک‌لیست تحویل — {ctx.project_title}",
        "",
        "این خروجی توسط «فایا ایجنت» ساخته شده و تا زمانی که موارد زیر توسط انسانی تأیید نشود,",
        "تحویل‌شده نهایی محسوب نمی‌شود.",
        "",
        "## گیت‌های کیفی شاخه",
    ]
    lines += [f"- [ ] {g}" for g in branch.gates]
    lines += ["", "## گیت‌های عمومی"]
    pending = [r for r in params_for_docs(ctx) if r["pending"]]
    if pending:
        lines.append(f"- [ ] {len(pending)} پارامتر منتظر تأیید کارفرما پر شود (فایل PARAMS.md).")
    else:
        lines.append("- [ ] همه پارامترها پر است؛ باز هم مقادیر را با بریف مقایسه کنید.")
    lines += [
        "- [ ] خروجی روی محیط واقعی (سرور/دستگاه/وردپرس) اجرا و بازدید شود.",
        "- [ ] متن‌های نمایش‌داده‌شده با هویت تأییدشده فایاتک و برند کارفرما مطابقت داشته باشد.",
        "- [ ] هیچ ادعای آماری، مشتری یا گواهی تأییدنشده در خروجی نباشد.",
        "- [ ] کلیدها و توکن‌ها فقط از متغیر محیطی وارد شوند و در مخزن نباشند.",
        "",
        "## نحوه بررسی فایل‌ها",
        "فایل `manifest.json` لیست خروجی‌ها و نتیجه اعتبارسنجی هر فایل را نشان می‌دهد.",
        "فایل‌هایی که وضعیتشان «needs_input» است، جای خالی پارامتر دارند و باید تکمیل شوند.",
    ]
    return "\n".join(lines) + "\n"


def gitignore(ctx: BuildContext) -> str:
    if ctx.branch == "wordpress":
        body = "wp-config.php\nuploads/\nnode_modules/\n*.log\n"
    elif ctx.branch == "mobile_app":
        body = "build/\n.dart_tool/\n.flutter-plugins\n*.keystore\n.env\n"
    else:
        body = "__pycache__/\n*.pyc\n.env\nvenv/\nnode_modules/\n*.sqlite3\n*.db\n"
    return body


def readme(ctx: BuildContext, run_steps: list[str], file_notes: list[tuple[str, str]]) -> str:
    branch = BRANCHES[ctx.branch]
    lines = [
        f"# {ctx.project_title}",
        "",
        f"خروجی سازنده محلی فایاتک برای شاخه «{branch.label_fa}».",
        f"برند: {ctx.value('brand_name')} — راه ارتباطی: {ctx.value('contact_channel')}",
        "",
        "## اجرای پروژه",
    ]
    lines += [f"{i}. {s}" for i, s in enumerate(run_steps, 1)]
    lines += ["", "## ساختار فایل‌ها", ""]
    lines += [f"- `{p}` — {n}" for p, n in file_notes]
    lines += [
        "",
        "## نکات",
        "- مقادیر برچسب‌خورده با «⟪مقدار لازم: …⟫» از بریف خوانده نشده‌اند؛ باید از کارفرما گرفته شوند.",
        "- پیش از انتشار، چک‌لیست `DELIVERY.md` کامل شود.",
    ]
    return "\n".join(lines) + "\n"
