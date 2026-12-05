"""Campaign performance reports — an honest, rule-based digest of what the marketing line did.

Every figure is derived from persisted rows (content pieces, distributions, recorded metrics, calendar
slots). The agent never invents audience numbers, conversion rates or "insights". The recommendations
are deterministic observations about the *state of the pipeline* (what is waiting on a human, what has
no real data yet, which angle leads on imported metrics) — actionable nudges, not fabricated advice.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import CalendarSlot, Campaign, ContentPiece


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def channel_breakdown_campaign(db: Session, campaign_id: int) -> list[dict]:
    rows = db.execute(
        select(ContentPiece.channel_key, func.count(ContentPiece.id),
               func.sum(case((ContentPiece.status == "published", 1), else_=0)))
        .where(ContentPiece.campaign_id == campaign_id)
        .group_by(ContentPiece.channel_key)
    ).all()
    out = [{"channel": key, "pieces": int(total or 0), "published": int(pub or 0)} for key, total, pub in rows]
    out.sort(key=lambda r: r["pieces"], reverse=True)
    return out


def calendar_load(db: Session, campaign_id: int, *, days: int = 21) -> dict:
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(days=days)
    rows = db.scalars(select(CalendarSlot).where(
        CalendarSlot.campaign_id == campaign_id,
        CalendarSlot.status != "cancelled",
        CalendarSlot.slot_date <= horizon)).all()
    counts = {"empty": 0, "filled": 0, "scheduled": 0, "published": 0}
    next_slot = None
    for s in rows:
        counts[s.status] = counts.get(s.status, 0) + 1
        d = _aware(s.slot_date)
        if s.status in ("scheduled", "filled") and d >= now and (next_slot is None or d < next_slot):
            next_slot = d
    return {"window_days": days, "counts": counts,
            "next_slot_at": next_slot.isoformat() if next_slot else None}


def _recommendations(campaign, funnel, eng, angles, cal) -> list[dict]:
    recs: list[dict] = []
    produced = funnel["pieces_total"]
    goal = campaign.goal_pieces or 0
    remaining = max(0, goal - produced)

    if funnel["awaiting_approval"] > 0:
        recs.append({"level": "action", "text":
                     f"{funnel['awaiting_approval']} قطعه در انتظار تأیید انسانی است؛ پس از بازبینی آن‌ها را تأیید کنید."})
    if goal and remaining == 0:
        recs.append({"level": "info", "text": "هدف تعداد محتوا محقق شده؛ می‌توانید هدف را بازنگری یا کمپین را ببندید."})
    elif goal:
        recs.append({"level": "info", "text": f"تا رسیدن به هدف محتوا، {remaining} قطعه باقی مانده است."})
    if produced > 0 and funnel["published"] == 0:
        recs.append({"level": "action", "text": "هنوز هیچ محتوایی منتشر نشده؛ پس از تأیید، انتشار را زمان‌بندی کنید."})
    if eng["impressions"] == 0:
        recs.append({"level": "info", "text": "دادهٔ بازدید/کلیک وارد نشده؛ با واردات CSV متریک‌ها، اولویت‌بندی زاویه‌ها فعال می‌شود."})
    if angles:
        top = angles[0]
        if top.get("score", 0) > 0:
            from app.ai.marketing_engine import ANGLE_LABEL_FA
            label = ANGLE_LABEL_FA.get(top["angle"], top["angle"])
            recs.append({"level": "win", "text": f"زاویهٔ «{label}» بیشترین عملکرد را بر پایهٔ دادهٔ واقعی داشته؛ در برنامه‌ریزی اولویت دهید."})
    if campaign.goal_leads and eng["leads"] >= campaign.goal_leads:
        recs.append({"level": "win", "text": "هدف سرنخ محقق شده است."})
    if not recs:
        recs.append({"level": "info", "text": "سیگنال قابل‌تکیه‌ای ثبت نشده؛ چرخهٔ بازاریابی را اجرا یا داده وارد کنید."})
    return recs


def campaign_report(db: Session, campaign_id: int) -> dict | None:
    from app.services.marketing_analytics import campaign_funnel, engagement
    from app.services.marketing_learning import angle_ranking
    from app.services.marketing_timing import timing_insights

    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        return None
    funnel = campaign_funnel(db, campaign_id)
    eng = engagement(db, campaign_id)
    angles = angle_ranking(db, campaign_id)
    cal = calendar_load(db, campaign_id)
    timing = timing_insights(db, campaign_id=campaign_id)
    recs = _recommendations(campaign, funnel, eng, angles, cal)
    if timing.get("windows"):
        w = timing["windows"][0]
        recs.append({"level": "info", "text":
                     f"بر پایهٔ انتشارهای واقعی، {w['weekday_fa']} حدود ساعت {w['hour_label']} تعامل بیشتری داشته است."})
    return {
        "campaign": {
            "id": campaign.id, "name": campaign.name, "objective": campaign.objective,
            "status": campaign.status, "goal_pieces": campaign.goal_pieces,
            "goal_leads": campaign.goal_leads, "cadence_days": campaign.cadence_days,
            "auto_publish": campaign.auto_publish,
        },
        "funnel": funnel,
        "engagement": eng,
        "angles": angles,
        "channels": channel_breakdown_campaign(db, campaign_id),
        "calendar": cal,
        "timing": {"has_data": timing["has_data"], "windows": timing["windows"][:5],
                   "note": timing["note"]},
        "progress": {
            "pieces_produced": funnel["pieces_total"],
            "goal_pieces": campaign.goal_pieces or 0,
            "remaining_pieces": max(0, (campaign.goal_pieces or 0) - funnel["pieces_total"]),
            "leads": eng["leads"],
            "goal_leads": campaign.goal_leads or 0,
        },
        "recommendations": recs,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def reports_summary(db: Session) -> dict:
    from app.services.marketing_analytics import engagement as global_engagement
    from app.services.marketing_learning import angle_ranking

    campaigns = db.scalars(select(Campaign).order_by(Campaign.status.desc(), Campaign.id.desc())).all()
    rows = []
    for c in campaigns:
        funnel = _funnel_light(db, c.id)
        rows.append({
            "id": c.id, "name": c.name, "objective": c.objective, "status": c.status,
            "pieces_total": funnel["pieces_total"], "awaiting_approval": funnel["awaiting_approval"],
            "published": funnel["published"], "goal_pieces": c.goal_pieces or 0,
        })
    return {
        "campaigns": rows,
        "angles": angle_ranking(db),
        "engagement": global_engagement(db),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _funnel_light(db: Session, campaign_id: int) -> dict:
    def _count(status):
        return db.scalar(select(func.count()).select_from(ContentPiece).where(
            ContentPiece.campaign_id == campaign_id, ContentPiece.status == status)) or 0
    total = db.scalar(select(func.count()).select_from(ContentPiece).where(
        ContentPiece.campaign_id == campaign_id)) or 0
    return {"pieces_total": int(total), "awaiting_approval": _count("awaiting_approval"),
            "published": _count("published")}
