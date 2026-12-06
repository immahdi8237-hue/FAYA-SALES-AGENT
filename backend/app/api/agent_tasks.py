"""Coding-agent dispatch API.

A project's scope is compiled into a build brief and packaged as an AgentTask (draft). A human with
`agent:dispatch` approves it (draft -> ready) — the gate. Dispatch then hands the payload to a
registered coding-agent adapter; since no adapter is configured yet, dispatch is refused with a clear
message rather than pretending the work was sent. RBAC: read needs `projects:read`; create needs
`projects:write`; approve/dispatch/cancel need `agent:dispatch`.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession, audit, has_permission
from app.db.models import AgentTask, Project, User
from app.services.agent_dispatch import adapter_available, build_brief, get_adapter
from app.services.notifications import notify_role, notify_user

router = APIRouter(prefix="/agent-tasks", tags=["agent-tasks"])

# statuses a task may be approved from / dispatched from / cancelled from
APPROVABLE = {"draft"}
DISPATCHABLE = {"ready"}
CANCELLABLE = {"draft", "ready"}


def _require_read(user: User) -> None:
    if not has_permission(user, "projects:read"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _require_write(user: User) -> None:
    if not has_permission(user, "projects:write"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _require_dispatch(user: User) -> None:
    if not has_permission(user, "agent:dispatch"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _next_code(db) -> str:
    n = db.scalar(select(func.count(AgentTask.id))) or 0
    return f"TSK-{n + 1:04d}"


def _out(db, t: AgentTask) -> dict:
    creator = db.get(User, t.created_by_id) if t.created_by_id else None
    approver = db.get(User, t.approved_by_id) if t.approved_by_id else None
    return {
        "id": t.id, "code": t.code, "project_id": t.project_id, "title": t.title,
        "status": t.status, "agent_kind": t.agent_kind,
        "brief": t.brief, "payload": t.payload or {},
        "adapter_available": adapter_available(t.agent_kind),
        "created_by": {"id": creator.id, "name": creator.full_name or creator.username} if creator else None,
        "approved_by": {"id": approver.id, "name": approver.full_name or approver.username} if approver else None,
        "approved_at": t.approved_at.isoformat() if t.approved_at else None,
        "dispatched_at": t.dispatched_at.isoformat() if t.dispatched_at else None,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "result_summary": t.result_summary, "result_ref": t.result_ref, "error": t.error,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


@router.get("")
def list_tasks(db: DbSession, user: CurrentUser, project_id: int | None = None, status: str | None = None):
    _require_read(user)
    q = select(AgentTask).order_by(AgentTask.id.desc())
    if project_id is not None:
        q = q.where(AgentTask.project_id == project_id)
    if status:
        q = q.where(AgentTask.status == status)
    return [_out(db, t) for t in db.scalars(q).all()]


@router.get("/{task_id}")
def get_task(task_id: int, db: DbSession, user: CurrentUser):
    _require_read(user)
    t = db.get(AgentTask, task_id)
    if not t:
        raise HTTPException(404, "تسک یافت نشد")
    return _out(db, t)


@router.post("/from-project/{project_id}", status_code=201)
def create_from_project(project_id: int, db: DbSession, user: CurrentUser):
    """Compile the project's scope into a build brief and open a draft task awaiting approval."""
    _require_write(user)
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "پروژه یافت نشد")
    brief, payload = build_brief(db, p)
    t = AgentTask(
        code=_next_code(db), project_id=p.id,
        title=f"بریف ساخت — {p.title}",
        brief=brief, payload=payload, status="draft", agent_kind="mcp_coding_agent",
        created_by_id=user.id,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    audit(db, user, "agent_task_created", "agent_task", t.id, {"code": t.code, "project_id": p.id})
    notify_role(db, "sales_manager", "urgent_task",
                "تسک جدید آماده تأیید ایجنت",
                f"بریف «{t.title}» ساخته شد و در انتظار تأیید برای ارجاع به ایجنت کدنویسی است.",
                link="/projects", urgency="normal")
    return _out(db, t)


@router.post("/{task_id}/approve")
def approve(task_id: int, db: DbSession, user: CurrentUser):
    """Human gate: mark a draft task ready for dispatch. Does not contact any agent."""
    _require_dispatch(user)
    t = db.get(AgentTask, task_id)
    if not t:
        raise HTTPException(404, "تسک یافت نشد")
    if t.status not in APPROVABLE:
        raise HTTPException(409, "فقط تسک پیش‌نویس قابل تأیید است")
    t.status = "ready"
    t.approved_by_id = user.id
    t.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(t)
    audit(db, user, "agent_task_approved", "agent_task", t.id, {"code": t.code})
    creator = db.get(User, t.created_by_id) if t.created_by_id else None
    notify_user(db, creator, "urgent_task", "تأیید بریف ایجنت",
                f"بریف «{t.title}» تأیید شد و آماده ارجاع است.", link="/projects", urgency="normal")
    return _out(db, t)


@router.post("/{task_id}/dispatch")
def dispatch(task_id: int, db: DbSession, user: CurrentUser):
    """Hand an approved task to the coding-agent adapter. Refused until an adapter is configured, so
    a task is never marked dispatched without a real agent receiving it."""
    _require_dispatch(user)
    t = db.get(AgentTask, task_id)
    if not t:
        raise HTTPException(404, "تسک یافت نشد")
    if t.status not in DISPATCHABLE:
        raise HTTPException(409, "فقط تسک تأییدشده (آماده) قابل ارجاع است")
    adapter = get_adapter(t.agent_kind)
    if adapter is None:
        raise HTTPException(501, "هیچ ایجنت کدنویسی متصل نیست؛ ابتدا یک سازگار (adapter) ثبت شود")
    try:
        result = adapter(t.payload or {})
    except Exception as exc:  # adapter failure is recorded, never silently swallowed
        t.status = "failed"
        t.error = str(exc)[:2000]
        db.commit()
        audit(db, user, "agent_task_dispatch_failed", "agent_task", t.id, {"error": str(exc)[:500]})
        raise HTTPException(502, "ارجاع به ایجنت ناموفق بود")
    t.status = "dispatched"
    t.dispatched_at = datetime.now(timezone.utc)
    if isinstance(result, dict):
        t.result_ref = str(result.get("ref", ""))[:512]
    db.commit()
    db.refresh(t)
    audit(db, user, "agent_task_dispatched", "agent_task", t.id, {"code": t.code})
    return _out(db, t)


@router.post("/{task_id}/cancel")
def cancel(task_id: int, db: DbSession, user: CurrentUser):
    _require_dispatch(user)
    t = db.get(AgentTask, task_id)
    if not t:
        raise HTTPException(404, "تسک یافت نشد")
    if t.status not in CANCELLABLE:
        raise HTTPException(409, "این تسک در وضعیت قابل لغو نیست")
    prev = t.status
    t.status = "cancelled"
    db.commit()
    audit(db, user, "agent_task_cancelled", "agent_task", t.id, {"from": prev})
    return _out(db, t)
