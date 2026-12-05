"""Marketing autopilot — the autonomous daily leg of the marketing line.

Runs the marketing loop inside the same single-flight report as the sales daily run:
- produce content for active campaigns that are due by cadence (up to their goal),
- process due scheduled distributions (honouring the approval + channel-verification gates),
- advance nurture sequences whose next step is due,
- record only honest, derived metrics from real app events (never fabricated engagement).

Nothing here bypasses a human-approval gate; content and nurturing default to staged-for-review.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import SessionLocal
from app.db.models import (
    BackgroundJob,
    Campaign,
    ContentPiece,
    MarketingMetric,
    NurtureEnrollment,
)

log = logging.getLogger("faya.marketing_autopilot")

# Cap pieces produced per campaign per cycle so a fresh campaign doesn't dump its whole goal at once.
MAX_NEW_PER_CYCLE = 3
MARKETING_LOCK_KEY = "marketing_run_active"


async def execute_marketing_run(*, triggered_by: str = "system") -> dict:
    """Single-flight standalone marketing run (used by the manual "Run marketing" button)."""
    db = SessionLocal()
    try:
        job = BackgroundJob(kind="marketing_run", payload={"triggered_by": triggered_by},
                            status="running", lock_key=MARKETING_LOCK_KEY,
                            started_at=datetime.now(timezone.utc), attempts=1)
        db.add(job)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return {"started": False, "reason": "یک اجرای بازاریابی دیگر در جریان است"}
        try:
            summary = await run_marketing_cycle(db)
            status = "success" if not summary.get("errors") else "partial"
            job.status = status
            job.result = summary
        except Exception as exc:
            log.exception("marketing run failed")
            job.status = "failed"
            job.last_error = f"{type(exc).__name__}: {exc}"[:2000]
            summary = {"error": str(exc)}
        finally:
            job.finished_at = datetime.now(timezone.utc)
            job.lock_key = None
            db.commit()
        return {"started": True, "job_id": job.id, "status": job.status, "summary": summary}
    finally:
        db.close()



async def run_marketing_cycle(db: Session, *, per_campaign: int = MAX_NEW_PER_CYCLE) -> dict:
    """One autonomous marketing iteration. Failures are contained per campaign."""
    from app.services.distribution import run_due_distributions
    from app.services.marketing import generate_for_campaign, produced_count
    from app.services.nurture import run_due_nurtures
    from app.services.notifications import notify_role

    summary = {"campaigns": 0, "content_generated": 0, "staged_for_approval": 0,
               "due_distributions": {}, "nurtures": {}, "derived_metrics": 0, "calendar": {}, "errors": []}

    campaigns = db.scalars(select(Campaign).where(Campaign.status == "active")).all()
    summary["campaigns"] = len(campaigns)
    now = datetime.now(timezone.utc)

    for campaign in campaigns:
        try:
            produced = produced_count(db, campaign.id)
            goal = max(1, campaign.goal_pieces or 1)
            remaining = goal - produced
            if remaining <= 0:
                continue
            last = db.scalar(select(func.max(ContentPiece.created_at)).where(
                ContentPiece.campaign_id == campaign.id))
            cadence = timedelta(days=max(1, campaign.cadence_days or 7))
            due = last is None or (now - _aware(last)) >= cadence
            if not due:
                continue
            count = min(per_campaign, remaining)
            pieces = generate_for_campaign(db, campaign, count=count)
            summary["content_generated"] += len(pieces)
            summary["staged_for_approval"] += sum(1 for p in pieces if p.status == "awaiting_approval")
        except Exception as exc:
            log.exception("marketing cycle failed for campaign %s", campaign.id)
            summary["errors"].append(f"[campaign {campaign.id}] {type(exc).__name__}: {exc}")

    try:
        summary["due_distributions"] = await run_due_distributions(db)
    except Exception as exc:
        log.exception("due distributions failed")
        summary["errors"].append(f"[distribution] {exc}")

    try:
        summary["nurtures"] = run_due_nurtures(db)
    except Exception as exc:
        log.exception("nurture run failed")
        summary["errors"].append(f"[nurture] {exc}")

    try:
        summary["derived_metrics"] = _record_derived_metrics(db)
    except Exception as exc:
        log.exception("derived metrics failed")
        summary["errors"].append(f"[metrics] {exc}")

    try:
        from app.services.marketing_calendar import DEFAULT_LOOKAHEAD_DAYS, plan_and_fill_active
        summary["calendar"] = plan_and_fill_active(db, lookahead_days=DEFAULT_LOOKAHEAD_DAYS, max_fill=MAX_NEW_PER_CYCLE)
    except Exception as exc:
        log.exception("calendar plan/fill failed")
        summary["errors"].append(f"[calendar] {exc}")

    if summary["content_generated"]:
        notify_role(db, "sales_manager", "urgent_task",
                    "محتوای بازاریابی جدید در انتظار تأیید است",
                    f"{summary['staged_for_approval']} قطعه محتوا آماده بازبینی انسانی تولید شد.",
                    link="/marketing", urgency="normal")
    return summary


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _record_derived_metrics(db: Session) -> int:
    """Persist honest derived counts from real events. Does NOT invent impressions/clicks.

    Derivable today: published pieces per campaign and completed nurture enrollments. A MarketingMetric
    row is written only when there is a non-zero real signal, and impressions/clicks are left 0
    until a real analytics import supplies them.
    """
    published_by_campaign = db.execute(
        select(ContentPiece.campaign_id, func.count(ContentPiece.id))
        .where(ContentPiece.status == "published", ContentPiece.campaign_id.is_not(None))
        .group_by(ContentPiece.campaign_id)
    ).all()

    written = 0
    # dedup: one derived row per campaign per day
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    for campaign_id, published in published_by_campaign:
        already = db.scalar(select(func.count()).select_from(MarketingMetric).where(
            MarketingMetric.campaign_id == campaign_id, MarketingMetric.source == "derived",
            MarketingMetric.recorded_at >= day_start))
        if already:
            continue
        db.add(MarketingMetric(campaign_id=campaign_id, leads=0, mqls=0,
                              engagements=int(published), source="derived"))
        written += 1
    db.commit()
    return written
