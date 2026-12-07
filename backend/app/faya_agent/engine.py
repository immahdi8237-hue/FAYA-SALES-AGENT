"""The local FAYA builder agent: plan → generate → validate, with no external model involved.

`plan()` reads an approved brief, picks the service branch and extracts its parameters, writing a build
plan and the outstanding client questions. `build()` renders the blueprint, validates every emitted
file, writes the deliverable to `data/deliverables/<task-code>/` and records on the task what was
produced and what is still pending. It stops at `review`: an agent never marks work as delivered —
the human accept/rework gates in the task API still decide that.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.db.models import AgentTask, AppSetting
from app.faya_agent.blueprints import build_files
from app.faya_agent.catalog import BRANCHES, branch_label
from app.faya_agent.requirements import BuildContext, classify, extract, params_for_docs
from app.faya_agent.validator import validate

AGENT_KIND = "faya_local_agent"
AGENT_NAME = "فایا ایجنت (سازنده محلی)"
ENGINE_VERSION = "faya-local-builder/1.0"
VALID_BUILDER_MODES = {"local", "external", "auto"}


def builder_mode(db) -> str:
    """Which builder new tasks are assigned to. Local is the default; external stays an opt-in."""
    row = db.scalar(select(AppSetting).where(AppSetting.key == "builder_engine"))
    value = row.value if row is not None and isinstance(row.value, str) else ""
    mode = (value or "").strip().lower()
    return mode if mode in VALID_BUILDER_MODES else "local"


def root_dir() -> Path:
    root = Path(settings.deliverables_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def task_root(task_code: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "", task_code or "TASK") or "TASK"
    return root_dir() / safe[:48]


def safe_join(base: Path, rel: str) -> Path:
    """Resolve a relative artifact path and refuse anything escaping the task folder."""
    candidate = (base / rel.strip().lstrip("/")).resolve()
    if candidate != base.resolve() and base.resolve() not in candidate.parents:
        raise ValueError("مسیر فایل خارج از پوشه پروژه است")
    return candidate


def context_for(task: AgentTask) -> BuildContext:
    payload = task.payload or {}
    services = list(payload.get("technologies") or []) + ([payload.get("category")] if payload.get("category") else [])
    text = "\n".join(filter(None, [
        task.title or "", payload.get("summary") or "", task.brief or "",
        "، ".join(str(d.get("title", "")) for d in (payload.get("deliverables") or []) if isinstance(d, dict)),
    ]))
    branch, _scores = classify(text, services=services)
    return extract(branch, task_code=task.code or f"TASK-{task.id}", project_title=task.title or "",
                   brief=task.brief or "", payload=payload)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log(task: AgentTask, note: str, by: str = AGENT_NAME) -> None:
    task.progress_log = [*(task.progress_log or []), {"at": _now(), "by": by, "note": note}]


def plan(task: AgentTask) -> dict:
    """Decide the branch and the parameter sheet; persist the plan next to the future deliverable."""
    ctx = context_for(task)
    base = task_root(ctx.task_code)
    base.mkdir(parents=True, exist_ok=True)
    branch = BRANCHES[ctx.branch]

    plan_md = [
        f"# برنامه ساخت — {ctx.project_title}",
        "",
        f"- سازنده: {ENGINE_VERSION} (محلی، بدون مدل پولی)",
        f"- شاخه انتخابی: {branch.label_fa} (`{ctx.branch}`)",
        f"- تعداد پارامتر خوانده‌شده: {len(ctx.params)}",
        f"- پارامتر منتظر تأیید کارفرما: {len(ctx.pending)}",
        "",
        "## فایل‌های برنامه‌ریزی‌شده",
    ]
    plan_md += [f"- `{p}`" for p in branch.artifacts]
    plan_md += ["", "## پرسش‌های باز", ""]
    pending = [r for r in params_for_docs(ctx) if r["pending"]]
    plan_md += [f"{i}. {r['question_fa']}" for i, r in enumerate(pending, 1)] or ["— (پرسشی باقی نمانده)"]
    (base / "PLAN.md").write_text("\n".join(plan_md) + "\n", encoding="utf-8")

    manifest = {
        "engine": ENGINE_VERSION,
        "task_code": ctx.task_code,
        "branch": ctx.branch,
        "branch_label": branch.label_fa,
        "planned_files": list(branch.artifacts),
        "params": ctx.params,
        "pending": ctx.pending,
        "planned_at": _now(),
        "built_at": None,
        "validation": None,
    }
    (base / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ref": f"FAYA-PLAN-{ctx.task_code}", "branch": ctx.branch,
            "branch_label": branch.label_fa, "pending": ctx.pending, "dir": str(base)}


def build(task: AgentTask) -> dict:
    """Generate the deliverable, validate it, and record the outcome on the task."""
    ctx = context_for(task)
    base = task_root(ctx.task_code)
    files = build_files(ctx)

    branch = BRANCHES[ctx.branch]
    report = validate(files, promised=tuple(branch.artifacts))
    for rel, content in files.items():
        target = safe_join(base, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    manifest = {
        "engine": ENGINE_VERSION,
        "task_code": ctx.task_code,
        "branch": ctx.branch,
        "branch_label": branch.label_fa,
        "planned_files": list(branch.artifacts),
        "params": ctx.params,
        "pending": ctx.pending,
        "planned_at": None,
        "built_at": _now(),
        "validation": {"counts": report["counts"], "clean": report["clean"],
                       "planned_missing": report["planned_missing"],
                       "issues": [{"path": r["path"], "issues": r["issues"]}
                                  for r in report["files"] if r["issues"]]},
    }
    existing = {}
    mf = base / "manifest.json"
    if mf.exists():
        try:
            existing = json.loads(mf.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
    manifest["planned_at"] = existing.get("planned_at")
    mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    outputs = [{"title": rel, "url": f"/api/agent-tasks/{task.id}/artifacts/download?path={rel}",
                "note": report_status(report, rel)} for rel in sorted(files)]
    summary = (
        f"سازنده محلی خروجی را در شاخه «{branch.label_fa}» تولید کرد: {report['counts']['total']} فایل "
        f"({report['counts']['ok']} سالم، {report['counts']['needs_input']} منتظر مقدار، "
        f"{report['counts']['issue']} دارای اشکال). "
        f"{len(ctx.pending)} پارامتر باید از کارفرما گرفته شود. بازبینی انسانی لازم است."
    )
    return {"ref": f"FAYA-BUILD-{ctx.task_code}", "dir": str(base), "branch": ctx.branch,
            "branch_label": branch.label_fa, "outputs": outputs, "summary": summary,
            "report": report, "pending": ctx.pending, "clean": report["clean"]}


def report_status(report: dict, rel: str) -> str:
    for r in report["files"]:
        if r["path"] == rel:
            if r["status"] == "issue":
                return "دارای اشکال فنی: " + " | ".join(r["issues"][:3])
            if r["status"] == "needs_input":
                return f"{r['markers']} جای خالی پارامتر دارد"
            return "سالم"
    return "بدون وضعیت"


def run_build(db, task: AgentTask) -> dict:
    """Build and write the result back onto the task, leaving it in `review` for a human."""
    out = build(task)
    task.outputs = out["outputs"]
    task.result_summary = out["summary"]
    task.result_ref = out["ref"]
    task.error = "" if out["clean"] else "خروجی سازنده دارای اشکال فنی است؛ پیش از تحویل برطرف شود."
    _log(task, out["summary"])
    task.status = "review"
    db.commit()
    db.refresh(task)
    return out


def accept_dispatch(payload: dict) -> dict:
    """Adapter entry: the local agent acknowledges an approved brief and writes its build plan."""
    from app.db.base import SessionLocal

    task_id = payload.get("task_id")
    db = SessionLocal()
    try:
        task = db.get(AgentTask, int(task_id)) if task_id else None
        if task is None:
            raise RuntimeError("تسک برای سازنده محلی یافت نشد")
        info = plan(task)
        _log(task, f"بریف پذیرفته شد؛ برنامه ساخت در شاخه «{info['branch_label']}» نوشته شد. "
                   f"پارامتر منتظر: {len(info['pending'])}")
        db.commit()
        return {"ref": info["ref"]}
    finally:
        db.close()


def register() -> None:
    """Expose the local builder as a dispatch target so tasks can be handed to it honestly."""
    from app.services.agent_dispatch import register_adapter

    register_adapter(AGENT_KIND, accept_dispatch)


def artifacts(task: AgentTask) -> list[dict]:
    base = task_root(task.code or f"TASK-{task.id}")
    if not base.exists():
        return []
    out: list[dict] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(base).as_posix()
        markers = 0
        try:
            markers = len(re.findall(r"⟪[^⟫]{2,80}⟫", path.read_text(encoding="utf-8")))
        except (UnicodeDecodeError, OSError):
            markers = 0
        out.append({"path": rel, "bytes": path.stat().st_size, "markers": markers,
                    "status": "needs_input" if markers else "ok"})
    return out


def manifest(task: AgentTask) -> dict:
    base = task_root(task.code or f"TASK-{task.id}")
    mf = base / "manifest.json"
    if not mf.exists():
        return {}
    try:
        return json.loads(mf.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def read_artifact(task: AgentTask, rel: str) -> tuple[Path, str] | None:
    base = task_root(task.code or f"TASK-{task.id}")
    if not base.exists():
        return None
    try:
        target = safe_join(base, rel)
    except ValueError:
        return None
    if not target.is_file():
        return None
    return target, target.name


def pending_questions(task: AgentTask) -> list[dict]:
    return [p for p in (manifest(task).get("pending") or []) if isinstance(p, dict)]


def branch_of(task: AgentTask) -> str:
    label = manifest(task).get("branch_label")
    return str(label or branch_label(context_for(task).branch))


def known_kinds() -> list[str]:
    return sorted(BRANCHES)
