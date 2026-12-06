"""Persistent scheduler (spec §7, addendum §2).

- APScheduler with SQLAlchemyJobStore: scheduled jobs survive server restarts.
- Jobs are re-registered on startup from DB source configs; existing jobs are replaced
  (never duplicated) using deterministic job ids.
- The daily run uses the same execute_daily_run() path as the manual button, with the
  single-flight lock preventing overlap.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.core.config import settings
from app.db.base import SessionLocal, engine
from app.db.models import AppSetting, Source

log = logging.getLogger("faya.scheduler")

_scheduler: AsyncIOScheduler | None = None


def _daily_settings() -> tuple[int, int, bool]:
    db = SessionLocal()
    try:
        row = db.scalar(select(AppSetting).where(AppSetting.key == "daily_run"))
        value = (row.value or {}) if row else {}
        return int(value.get("hour", settings.daily_run_hour)), \
            int(value.get("minute", settings.daily_run_minute)), \
            bool(value.get("enabled", True))
    finally:
        db.close()


async def _daily_job() -> None:
    from app.services.daily_run import execute_daily_run

    try:
        await execute_daily_run(run_kind="scheduled", triggered_by="scheduler")
    except Exception:
        log.exception("scheduled daily run failed")


async def _source_sync_job(source_key: str) -> None:
    from app.db.models import Source as SourceModel
    from app.services.discovery import run_source_sync

    db = SessionLocal()
    try:
        source = db.scalar(select(SourceModel).where(SourceModel.key == source_key,
                                                     SourceModel.is_enabled.is_(True)))
        if not source:
            return
        await run_source_sync(db, source)
    except Exception:
        log.exception("scheduled sync failed for %s", source_key)
    finally:
        db.close()


async def _followup_job() -> None:
    from app.services.followup import run_due_followups, schedule_followups

    db = SessionLocal()
    try:
        schedule_followups(db)
        await run_due_followups(db)
    except Exception:
        log.exception("followup scan failed")
    finally:
        db.close()


def _marketing_health_job() -> None:
    """Nudge roles about high/critical blockers + tiered review-queue escalation (no auto-fix)."""
    from app.services.marketing_health import escalate_review_sla, nudge_blockers

    db = SessionLocal()
    try:
        nudge_blockers(db, min_severity="high", max_items=4)
        escalate_review_sla(db)
    except Exception:
        log.exception("marketing health nudge failed")
    finally:
        db.close()


def _marketing_schedule_job() -> None:
    """Place already-approved content into its measured best-time slots. Never approves or
    publishes — distribution's channel-verification gate stays authoritative."""
    from app.services.marketing_scheduler import schedule_approved_queue

    db = SessionLocal()
    try:
        schedule_approved_queue(db, horizon_days=14, limit=30)
    except Exception:
        log.exception("marketing auto-scheduler failed")
    finally:
        db.close()


def _weekly_digest_job() -> None:
    """Send the honest weekly marketing recap to the sales-manager and admin roles."""
    from app.services.marketing_digest import send_weekly_digest

    db = SessionLocal()
    try:
        send_weekly_digest(db)
    except Exception:
        log.exception("weekly marketing digest failed")
    finally:
        db.close()


async def _health_check_job() -> None:
    """Detect expired sessions / unhealthy connectors and notify admins."""
    from app.services.notifications import notify_role

    db = SessionLocal()
    try:
        now = datetime.now()
        expired = db.scalars(select(Source).where(Source.status == "awaiting_credentials",
                                                  Source.is_enabled.is_(True))).all()
        for s in expired:
            notify_role(db, "admin", "reauth_required",
                        f"منبع «{s.name_fa or s.name}» نیازمند احراز هویت مجدد است",
                        s.last_error[:300], link="/sources", urgency="high")
        from app.db.models import ConnectedAccount
        expiring = db.scalars(select(ConnectedAccount).where(
            ConnectedAccount.status == "active",
            ConnectedAccount.expires_at.is_not(None),
            ConnectedAccount.expires_at <= now)).all()
        for a in expiring:
            a.status = "expired"
            notify_role(db, "admin", "reauth_required",
                        f"نشست حساب «{a.label or a.account_ref}» منقضی شده است",
                        "از پنل اتصال حساب‌ها مجدداً احراز هویت کنید.", link="/sources", urgency="high")
        db.commit()
    except Exception:
        log.exception("health check failed")
    finally:
        db.close()


def start_scheduler() -> AsyncIOScheduler | None:
    global _scheduler
    if not settings.scheduler_enabled:
        log.info("scheduler disabled by configuration")
        return None
    if _scheduler and _scheduler.running:
        return _scheduler
    jobstores = {"default": SQLAlchemyJobStore(engine=engine)}
    _scheduler = AsyncIOScheduler(jobstores=jobstores, timezone=settings.timezone,
                                  job_defaults={"coalesce": True, "max_instances": 1,
                                                "misfire_grace_time": 900})

    # daily run — deterministic id, replaced on every startup (no duplicates)
    hour, minute, enabled = _daily_settings()
    if enabled:
        _scheduler.add_job(_daily_job, CronTrigger(hour=hour, minute=minute),
                           id="daily_run", replace_existing=True, name="اجرای عملیات روزانه")

    # per-source polling schedules
    db = SessionLocal()
    try:
        sources = db.scalars(select(Source).where(Source.is_enabled.is_(True),
                                                  Source.schedule_minutes.is_not(None))).all()
        for s in sources:
            _scheduler.add_job(_source_sync_job, IntervalTrigger(minutes=s.schedule_minutes),
                               args=[s.key], id=f"source_sync_{s.key}", replace_existing=True,
                               name=f"پایش {s.name_fa or s.name}")
    finally:
        db.close()

    # follow-up scan hourly, health check every 30 min
    _scheduler.add_job(_followup_job, IntervalTrigger(minutes=60), id="followup_scan",
                       replace_existing=True, name="بررسی پیگیری‌ها")
    _scheduler.add_job(_health_check_job, IntervalTrigger(minutes=30), id="health_check",
                       replace_existing=True, name="بررسی سلامت کانکتورها")
    # weekly marketing digest — Saturday 09:00 (operating time zone Asia/Tehran)
    _scheduler.add_job(_weekly_digest_job, CronTrigger(day_of_week="sat", hour=9, minute=0),
                       id="weekly_marketing_digest", replace_existing=True, name="خلاصهٔ هفتگی بازاریابی")
    # daily timing-aware auto-scheduler for approved content (no auto-publish)
    _scheduler.add_job(_marketing_schedule_job, CronTrigger(hour=10, minute=15),
                       id="marketing_auto_scheduler", replace_existing=True,
                       name="زمان‌بندی هوشمند محتوای تأییدشده")
    # daily health nudge for high/critical marketing-line blockers (asks humans, never auto-fixes)
    _scheduler.add_job(_marketing_health_job, CronTrigger(hour=8, minute=30),
                       id="marketing_health_nudge", replace_existing=True,
                       name="یادآوری گره‌های بازاریابی")

    _scheduler.start()
    log.info("scheduler started with %d jobs", len(_scheduler.get_jobs()))
    return _scheduler


def reschedule_sources() -> None:
    """Called after source config changes so schedules take effect without restart."""
    if not _scheduler:
        return
    db = SessionLocal()
    try:
        for job in list(_scheduler.get_jobs()):
            if job.id.startswith("source_sync_") or job.id == "daily_run":
                job.remove()
        sources = db.scalars(select(Source).where(Source.is_enabled.is_(True),
                                                  Source.schedule_minutes.is_not(None))).all()
        for s in sources:
            _scheduler.add_job(_source_sync_job, IntervalTrigger(minutes=s.schedule_minutes),
                               args=[s.key], id=f"source_sync_{s.key}", replace_existing=True)
        hour, minute, enabled = _daily_settings()
        if enabled:
            _scheduler.add_job(_daily_job, CronTrigger(hour=hour, minute=minute),
                               id="daily_run", replace_existing=True)
    finally:
        db.close()


def list_jobs() -> list[dict]:
    if not _scheduler:
        return []
    return [{"id": j.id, "name": j.name, "next_run": str(j.next_run_time),
             "trigger": str(j.trigger)} for j in _scheduler.get_jobs()]


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
