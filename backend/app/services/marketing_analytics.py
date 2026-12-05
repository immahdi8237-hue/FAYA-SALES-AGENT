"""Marketing analytics — honest funnels and performance built only from real records.

Every number here is derived from persisted rows (content pieces, distributions, enrollments,
recorded metrics). Impression/click counts come solely from MarketingMetric rows entered by a human
or an import (`source` manual/import); the agent never fabricates audience numbers.
"""
from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Campaign,
    ContentPiece,
    Distribution,
    MarketingMetric,
    NurtureEnrollment,
)


def campaign_funnel(db: Session, campaign_id: int | None = None) -> dict:
    def _count(model, **conds):
        stmt = select(func.count()).select_from(model)
        if campaign_id is not None and hasattr(model, "campaign_id"):
            stmt = stmt.where(model.campaign_id == campaign_id)
        for col, val in conds.items():
            stmt = stmt.where(getattr(model, col) == val)
        return db.scalar(stmt) or 0

    funnel = {
        "pieces_total": _count(ContentPiece),
        "awaiting_approval": _count(ContentPiece, status="awaiting_approval"),
        "approved": _count(ContentPiece, status="approved"),
        "scheduled": _count(ContentPiece, status="scheduled"),
        "published": _count(ContentPiece, status="published"),
        "rejected": _count(ContentPiece, status="rejected"),
    }
    if campaign_id is not None:
        pub_ids = select(ContentPiece.id).where(ContentPiece.campaign_id == campaign_id)
        base = select(func.count()).select_from(Distribution).where(Distribution.content_piece_id.in_(pub_ids))
    else:
        base = select(func.count()).select_from(Distribution)
    funnel["dist_confirmed"] = db.scalar(base.where(Distribution.status == "confirmed")) or 0
    funnel["dist_skipped"] = db.scalar(base.where(Distribution.status == "skipped")) or 0
    funnel["dist_failed"] = db.scalar(base.where(Distribution.status == "failed")) or 0
    return funnel


def engagement(db: Session, campaign_id: int | None = None) -> dict:
    """Sum recorded (manual/import/derived) engagement metrics. Zeros when nothing was imported."""
    stmt = select(
        func.coalesce(func.sum(MarketingMetric.impressions), 0),
        func.coalesce(func.sum(MarketingMetric.clicks), 0),
        func.coalesce(func.sum(MarketingMetric.engagements), 0),
        func.coalesce(func.sum(MarketingMetric.leads), 0),
        func.coalesce(func.sum(MarketingMetric.mqls), 0),
    )
    if campaign_id is not None:
        stmt = stmt.where(MarketingMetric.campaign_id == campaign_id)
    imp, clk, eng, leads, mqls = db.execute(stmt).one()
    imp, clk = int(imp or 0), int(clk or 0)
    return {
        "impressions": imp,
        "clicks": clk,
        "engagements": int(eng or 0),
        "leads": int(leads or 0),
        "mqls": int(mqls or 0),
        "ctr_pct": round(clk / imp * 100, 2) if imp else 0.0,
    }


def channel_breakdown(db: Session) -> list[dict]:
    rows = db.execute(
        select(ContentPiece.channel_key,
               func.count(ContentPiece.id),
               func.sum(case((ContentPiece.status == "published", 1), else_=0)))
        .group_by(ContentPiece.channel_key)
    ).all()
    out = []
    for key, total, published in rows:
        out.append({"channel": key, "pieces": int(total or 0), "published": int(published or 0)})
    out.sort(key=lambda r: r["pieces"], reverse=True)
    return out


def campaign_leaderboard(db: Session) -> list[dict]:
    campaigns = db.scalars(select(Campaign).order_by(Campaign.id.desc()).limit(20)).all()
    board = []
    for c in campaigns:
        funnel = campaign_funnel(db, c.id)
        eng = engagement(db, c.id)
        board.append({
            "id": c.id, "name": c.name, "objective": c.objective, "status": c.status,
            "published": funnel["published"], "awaiting_approval": funnel["awaiting_approval"],
            "leads": eng["leads"], "mqls": eng["mqls"], "impressions": eng["impressions"],
        })
    return board


def nurture_status(db: Session) -> dict:
    def n(status):
        return db.scalar(select(func.count()).select_from(NurtureEnrollment)
                         .where(NurtureEnrollment.status == status)) or 0
    return {"active": n("active"), "completed": n("completed"), "stopped": n("stopped"),
            "escalated": n("escalated")}


def marketing_overview(db: Session) -> dict:
    return {
        "campaigns_total": db.scalar(select(func.count()).select_from(Campaign)) or 0,
        "campaigns_active": db.scalar(select(func.count()).select_from(Campaign)
                                      .where(Campaign.status == "active")) or 0,
        "funnel": campaign_funnel(db),
        "engagement": engagement(db),
        "channels": channel_breakdown(db),
        "nurture": nurture_status(db),
    }
