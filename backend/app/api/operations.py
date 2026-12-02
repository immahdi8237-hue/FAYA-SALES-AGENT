"""Operations control (addendum §2 & §3): manual "Start Daily Operation" trigger, background job
monitoring, scheduler status, and on-demand follow-up scans.

The manual daily run uses the exact same execute_daily_run() workflow as the scheduled job; the
single-flight lock guarantees no two daily runs overlap. The run is launched as a detached asyncio
task so the HTTP request returns immediately with a tracking reference.
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession, audit
from app.db.models import BackgroundJob

router = APIRouter(prefix="/operations", tags=["operations"])
log = logging.getLogger("faya.operations")

RUNNERS = ("admin", "sales_manager", "employee")


def _can_run(user) -> None:
    if user.role not in RUNNERS:
        raise HTTPException(403, "دسترسی محدود")


def _active_daily_run(db) -> BackgroundJob | None:
    return db.scalar(select(BackgroundJob).where(
        BackgroundJob.lock_key == "daily_run_active",
        BackgroundJob.status == "running"))


@router.post("/daily-run")
async def trigger_daily_run(db: DbSession, user: CurrentUser):
    """Manually start the daily operation. Returns immediately; progress is tracked via /operations/jobs."""
    _can_run(user)
    if _active_daily_run(db):
        raise HTTPException(409, "یک اجرای روزانه دیگر در جریان است")

    from app.services.daily_run import execute_daily_run

    async def _runner() -> None:
        try:
            await execute_daily_run(run_kind="manual", triggered_by=user.username)
        except Exception:
            log.exception("manual daily run failed")

    asyncio.create_task(_runner())
    audit(db, user, "daily_run_triggered", "background_job", None, {"run_kind": "manual"})
    return {"started": True, "message": "اجرای عملیات روزانه آغاز شد؛ پیشرفت را از بخش «گزارش‌ها» دنبال کنید."}


@router.post("/followup-scan")
async def trigger_followup_scan(db: DbSession, user: CurrentUser):
    _can_run(user)

    from app.scheduler.scheduler import _followup_job

    asyncio.create_task(_followup_job())
    audit(db, user, "followup_scan_triggered", "background_job", None)
    return {"started": True, "message": "پویش پیگیری‌ها آغاز شد."}


@router.get("/status")
def operations_status(db: DbSession, user: CurrentUser):
    from app.scheduler.scheduler import list_jobs
    from app.db.models import AppSetting

    daily_setting = db.scalar(select(AppSetting).where(AppSetting.key == "daily_run"))
    daily = (daily_setting.value if daily_setting and daily_setting.value else {}) or {}
    running = _active_daily_run(db)
    return {
        "scheduler_jobs": list_jobs(),
        "scheduler_enabled": bool(list_jobs()),
        "daily_run_schedule": {"hour": daily.get("hour"), "minute": daily.get("minute"),
                               "enabled": daily.get("enabled", True)},
        "daily_run_in_progress": bool(running),
        "daily_run_job_id": running.id if running else None,
    }


@router.get("/jobs")
def list_background_jobs(db: DbSession, user: CurrentUser, limit: int = 50, kind: str | None = None):
    q = select(BackgroundJob).order_by(BackgroundJob.id.desc()).limit(min(limit, 500))
    if kind:
        q = q.where(BackgroundJob.kind == kind)
    rows = db.scalars(q).all()
    return [{
        "id": j.id, "kind": j.kind, "status": j.status, "attempts": j.attempts,
        "lock_key": j.lock_key,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "finished_at": j.finished_at.isoformat() if j.finished_at else None,
        "last_error": j.last_error[:300] if j.last_error else "",
        "payload": j.payload, "result": j.result,
    } for j in rows]
