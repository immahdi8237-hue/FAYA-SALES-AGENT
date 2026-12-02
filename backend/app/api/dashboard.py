from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession
from app.db.models import ExecutionReport
from app.services import analytics

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/stats")
def stats(db: DbSession, user: CurrentUser):
    return analytics.dashboard_stats(db)


@router.get("/dashboard/funnel")
def funnel(db: DbSession, user: CurrentUser, days: int = 90):
    return analytics.funnel_report(db, days)


@router.get("/dashboard/source-conversion")
def source_conversion(db: DbSession, user: CurrentUser, days: int = 90):
    return analytics.source_conversion_report(db, days)


@router.get("/dashboard/lost-reasons")
def lost_reasons(db: DbSession, user: CurrentUser):
    return analytics.lost_reasons_report(db)


@router.get("/dashboard/team-performance")
def team_performance(db: DbSession, user: CurrentUser, days: int = 90):
    return analytics.team_performance_report(db, days)


@router.get("/reports")
def list_reports(db: DbSession, user: CurrentUser, limit: int = 30):
    rows = db.scalars(select(ExecutionReport).order_by(ExecutionReport.id.desc()).limit(limit)).all()
    return [{
        "id": r.id, "run_kind": r.run_kind, "status": r.status,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "stats": {k: r.stats.get(k) for k in ("opportunities_collected", "analyzed",
                                              "proposals_generated", "submissions_confirmed",
                                              "new_customer_responses", "high_value_escalated")}
        if isinstance(r.stats, dict) else {},
        "error_count": len(r.errors or []),
    } for r in rows]


@router.get("/reports/{report_id}")
def report_detail(report_id: int, db: DbSession, user: CurrentUser):
    r = db.get(ExecutionReport, report_id)
    if not r:
        raise HTTPException(404, "گزارش یافت نشد")
    return {
        "id": r.id, "run_kind": r.run_kind, "status": r.status,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "stats": r.stats, "per_source": r.per_source,
        "search_profiles_used": r.search_profiles_used,
        "opportunities": r.opportunities, "proposals": r.proposals,
        "submissions": r.submissions, "new_responses": r.new_responses,
        "escalations": r.escalations, "errors": r.errors,
        "recommendations_fa": r.recommendations_fa,
    }
