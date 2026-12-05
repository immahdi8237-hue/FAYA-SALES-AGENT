"""Marketing learning — turn *real* recorded metrics into content-angle priorities.

The agent does not invent performance signals. It only ranks angles that already have imported/manual
per-piece metrics (MarketingMetric rows joined to a ContentPiece). When there is no real signal yet,
callers fall back to plain deterministic rotation. This is what lets the marketing line get measurably
better over time without ever fabricating a number: import CSV metrics (marketing_import) and the
best-performing angle starts to appear more often in new drafts — which still pass the same
quality + human-approval gates.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ContentPiece, MarketingMetric

# Honest, ordered weighting for a single "who performed best" score. Leads dominate, then real
# engagement, then clicks. No fabricated inputs are ever introduced here — only summed rows.
W_LEAD = 1000
W_ENGAGE = 100
W_CLICK = 10
W_IMPRESSION = 1


def angle_ranking(db: Session, campaign_id: int | None = None) -> list[dict]:
    """Aggregate per-angle performance from per-piece metrics only (real signal, no invention).

    Metrics are attributed to an angle through their linked ContentPiece, so campaign-level rows
    without a `content_piece_id` are intentionally excluded from angle scoring.
    """
    stmt = (
        select(
            ContentPiece.angle,
            func.coalesce(func.sum(MarketingMetric.impressions), 0),
            func.coalesce(func.sum(MarketingMetric.clicks), 0),
            func.coalesce(func.sum(MarketingMetric.engagements), 0),
            func.coalesce(func.sum(MarketingMetric.leads), 0),
            func.coalesce(func.sum(MarketingMetric.mqls), 0),
            func.count(MarketingMetric.id),
        )
        .join(MarketingMetric, MarketingMetric.content_piece_id == ContentPiece.id)
        .where(ContentPiece.angle.is_not(None), ContentPiece.angle != "")
        .group_by(ContentPiece.angle)
    )
    if campaign_id is not None:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)

    rows = db.execute(stmt).all()
    out: list[dict] = []
    for angle, imp, clk, eng, leads, mqls, samples in rows:
        imp, clk, eng, leads, mqls, samples = (int(x or 0) for x in (imp, clk, eng, leads, mqls, samples))
        score = leads * W_LEAD + eng * W_ENGAGE + clk * W_CLICK + imp * W_IMPRESSION
        out.append({
            "angle": angle,
            "impressions": imp,
            "clicks": clk,
            "engagements": eng,
            "leads": leads,
            "mqls": mqls,
            "samples": samples,
            "ctr_pct": round(clk / imp * 100, 2) if imp else 0.0,
            "score": score,
        })
    out.sort(key=lambda r: (r["score"], r["leads"], r["engagements"]), reverse=True)
    return out


def best_angle(db: Session, campaign_id: int | None = None, *, min_samples: int = 1) -> str | None:
    """Return the top-performing angle when there is enough *real* per-piece signal; else None.

    Requires at least `min_samples` metric rows and a non-zero impression/engagement signal so we
    never over-fit a priority onto a single zero-signal row. None -> caller keeps deterministic rotation.
    """
    ranked = angle_ranking(db, campaign_id)
    for r in ranked:
        if r["samples"] >= min_samples and (r["impressions"] > 0 or r["engagements"] > 0 or r["leads"] > 0):
            return r["angle"] or None
    return None
