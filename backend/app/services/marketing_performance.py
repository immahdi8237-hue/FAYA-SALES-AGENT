"""Content & channel performance scoreboard — ranked from REAL metrics only.

This extends the angle-level learning (marketing_learning) down to the individual piece and the whole
channel. It is intentionally read-only and strictly evidence-based: a piece is scored only if it has
at least one recorded MarketingMetric row (an inner join), so nothing is ranked — let alone called a
"winner" — on fabricated or assumed numbers. Content that was published but never measured is reported
separately as a *gap* (which is what starves timing and angle learning), not as a zero-score loser.

The weighting is the same honest ordering used across the line: leads dominate, then real engagement,
then clicks, then impressions. `performance_insights` turns the top of this scoreboard into concrete,
non-fabricated next actions (repurpose a measured winner, import metrics for unmeasured publishes,
concentrate on the best-performing channel).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Campaign, ContentPiece, MarketingMetric
from app.services.marketing_learning import W_CLICK, W_ENGAGE, W_IMPRESSION, W_LEAD


def _aware(dt: datetime | None) -> datetime | None:
    if not dt:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _rates(imp: int, clk: int, eng: int, leads: int) -> dict:
    return {
        "ctr_pct": round(clk / imp * 100, 2) if imp else 0.0,
        "engagement_rate_pct": round(eng / imp * 100, 2) if imp else 0.0,
        "leads_per_1k": round(leads / imp * 1000, 2) if imp else 0.0,
    }


def content_scoreboard(db: Session, *, campaign_id: int | None = None, channel_key: str | None = None,
                       status: str | None = None, limit: int = 50) -> list[dict]:
    """Per-piece scoreboard. Only pieces with recorded metrics appear (inner join), never fabricated."""
    stmt = (
        select(
            ContentPiece.id, ContentPiece.title, ContentPiece.campaign_id, ContentPiece.channel_key,
            ContentPiece.angle, ContentPiece.engine, ContentPiece.status, ContentPiece.published_at,
            func.coalesce(func.sum(MarketingMetric.impressions), 0),
            func.coalesce(func.sum(MarketingMetric.clicks), 0),
            func.coalesce(func.sum(MarketingMetric.engagements), 0),
            func.coalesce(func.sum(MarketingMetric.leads), 0),
            func.coalesce(func.sum(MarketingMetric.mqls), 0),
            func.count(MarketingMetric.id),
        )
        .join(MarketingMetric, MarketingMetric.content_piece_id == ContentPiece.id)
        .group_by(ContentPiece.id)
    )
    if campaign_id is not None:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)
    if channel_key:
        stmt = stmt.where(ContentPiece.channel_key == channel_key)
    if status:
        stmt = stmt.where(ContentPiece.status == status)

    out: list[dict] = []
    for (pid, title, cid, ckey, angle, engine, pstatus, published_at,
         imp, clk, eng, leads, mqls, samples) in db.execute(stmt).all():
        imp, clk, eng, leads, mqls, samples = (int(x or 0) for x in (imp, clk, eng, leads, mqls, samples))
        score = leads * W_LEAD + eng * W_ENGAGE + clk * W_CLICK + imp * W_IMPRESSION
        pub = _aware(published_at)
        out.append({
            "piece_id": pid, "title": title, "campaign_id": cid, "channel_key": ckey or "",
            "angle": angle or "", "engine": engine or "", "status": pstatus,
            "published_at": pub.isoformat() if pub else None,
            "impressions": imp, "clicks": clk, "engagements": eng, "leads": leads, "mqls": mqls,
            "samples": samples, "score": score, **_rates(imp, clk, eng, leads),
        })
    out.sort(key=lambda r: (r["score"], r["leads"], r["engagements"]), reverse=True)
    return out[: max(1, min(limit, 200))]


def unmeasured_published(db: Session, *, campaign_id: int | None = None, within_days: int = 90) -> int:
    """Count published pieces with NO recorded metrics in the window — an honest measurement gap."""
    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(days=max(1, within_days))
    measured = select(MarketingMetric.content_piece_id).where(
        MarketingMetric.content_piece_id.is_not(None)).distinct()
    stmt = select(func.count()).select_from(ContentPiece).where(
        ContentPiece.status == "published",
        ContentPiece.published_at.is_not(None),
        ContentPiece.published_at >= since,
        ContentPiece.id.notin_(measured))
    if campaign_id is not None:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)
    return int(db.scalar(stmt) or 0)


def channel_roi(db: Session, *, campaign_id: int | None = None) -> list[dict]:
    """Per-channel totals + performance rates from measured pieces only (no fabrication)."""
    stmt = (
        select(
            ContentPiece.channel_key,
            func.coalesce(func.sum(MarketingMetric.impressions), 0),
            func.coalesce(func.sum(MarketingMetric.clicks), 0),
            func.coalesce(func.sum(MarketingMetric.engagements), 0),
            func.coalesce(func.sum(MarketingMetric.leads), 0),
            func.coalesce(func.sum(MarketingMetric.mqls), 0),
            func.count(func.distinct(ContentPiece.id)),
        )
        .join(MarketingMetric, MarketingMetric.content_piece_id == ContentPiece.id)
        .group_by(ContentPiece.channel_key)
    )
    if campaign_id is not None:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)
    out: list[dict] = []
    for ckey, imp, clk, eng, leads, mqls, pieces in db.execute(stmt).all():
        imp, clk, eng, leads, mqls, pieces = (int(x or 0) for x in (imp, clk, eng, leads, mqls, pieces))
        score = leads * W_LEAD + eng * W_ENGAGE + clk * W_CLICK + imp * W_IMPRESSION
        out.append({"channel_key": ckey or "", "pieces_measured": pieces, "impressions": imp,
                    "clicks": clk, "engagements": eng, "leads": leads, "mqls": mqls,
                    "score": score, **_rates(imp, clk, eng, leads)})
    out.sort(key=lambda r: (r["score"], r["leads"]), reverse=True)
    return out


def performance_insights(db: Session, *, campaign_id: int | None = None, top_n: int = 3) -> dict:
    """Scored winners/losers + channel ROI + honest, non-fabricated next actions."""
    from app.ai.marketing_engine import ANGLE_LABEL_FA

    board = content_scoreboard(db, campaign_id=campaign_id, limit=100)
    winners = [r for r in board if r["score"] > 0][:top_n]
    losers = [r for r in board if r["score"] == 0][-top_n:] if len(board) > top_n else []
    channels = channel_roi(db, campaign_id=campaign_id)
    unmeasured = unmeasured_published(db, campaign_id=campaign_id)
    has_data = bool(board)

    recs: list[dict] = []
    if winners:
        w = winners[0]
        label = ANGLE_LABEL_FA.get(w["angle"], w["angle"] or "—")
        recs.append({"level": "win", "text":
                     f"برندهٔ اندازه‌گیری‌شده «{w['title'][:50]}» (زاویهٔ {label}) با {w['leads']} سرنخ؛ "
                     "می‌توان با بازاستفاده آن را به کانال‌های دیگر گسترش داد."})
    if channels:
        best = channels[0]
        if best["score"] > 0:
            recs.append({"level": "info", "text":
                         f"کانال «{best['channel_key']}» بیشترین بازده واقعی را داشته؛ اولویت توزیع را بالا ببرید."})
    if unmeasured > 0:
        recs.append({"level": "action", "text":
                     f"{unmeasured} محتوای منتشرشده هنوز متریک ندارد؛ با واردات CSV، زمان‌بندی و یادگیری زاویه دقیق‌تر می‌شود."})
    if losers:
        recs.append({"level": "info", "text":
                     f"{len(losers)} قطعهٔ اندازه‌گیری‌شدهٔ بدون سرنخ/تعامل؛ نامزد بازنشانی یا بازنویسی زاویه."})
    if not has_data:
        recs.append({"level": "info", "text":
                     "هنوز متریک واقعی‌ای به محتوا وصل نشده؛ پس از انتشار + واردات داده، امتیار فعال می‌شود."})

    return {
        "has_data": has_data, "scored_pieces": len(board), "unmeasured_published": unmeasured,
        "winners": winners, "losers": losers, "channels": channels[: top_n],
        "recommendations": recs,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _campaign_name(db: Session, campaign_id: int | None) -> str:
    if not campaign_id:
        return ""
    c = db.get(Campaign, campaign_id)
    return c.name if c else ""
