"""Weekly marketing digest — an honest, rule-based recap sent to the people who own the line.

Every figure is a real count over the trailing window (pieces produced/published in the period,
metrics recorded in the period, what is waiting on a human, upcoming calendar slots, fresh ideas,
and — only when real publish history exists — the best posting window). The digest never invents a
number or a trend: when a section has no data it says so plainly. Delivery reuses the notification
service, so in-app records always land and email/Telegram go out only when configured.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    CalendarSlot,
    ContentIdea,
    ContentPiece,
    MarketingMetric,
)

DIGEST_TYPE = "weekly_digest"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fa(n: int) -> str:
    return f"{int(n):,}"


def compose_weekly_digest(db: Session, *, days: int = 7) -> dict:
    """Build the digest title + Persian body + a structured stats dict from real rows only."""
    from app.services.marketing_learning import angle_ranking
    from app.services.marketing_timing import best_window

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    until = now + timedelta(days=days)

    produced = db.scalar(select(func.count()).select_from(ContentPiece)
                         .where(ContentPiece.created_at >= since)) or 0
    published = db.scalar(select(func.count()).select_from(ContentPiece)
                          .where(ContentPiece.published_at.is_not(None),
                                 ContentPiece.published_at >= since)) or 0
    awaiting = db.scalar(select(func.count()).select_from(ContentPiece)
                         .where(ContentPiece.status == "awaiting_approval")) or 0

    imp, clk, eng, leads, mqls = db.execute(
        select(
            func.coalesce(func.sum(MarketingMetric.impressions), 0),
            func.coalesce(func.sum(MarketingMetric.clicks), 0),
            func.coalesce(func.sum(MarketingMetric.engagements), 0),
            func.coalesce(func.sum(MarketingMetric.leads), 0),
            func.coalesce(func.sum(MarketingMetric.mqls), 0),
        ).where(MarketingMetric.recorded_at >= since)
    ).one()
    imp, clk, eng, leads, mqls = (int(x or 0) for x in (imp, clk, eng, leads, mqls))

    upcoming = db.scalar(select(func.count()).select_from(CalendarSlot)
                         .where(CalendarSlot.status.in_(("filled", "scheduled")),
                                CalendarSlot.slot_date >= now,
                                CalendarSlot.slot_date <= until)) or 0
    new_ideas = db.scalar(select(func.count()).select_from(ContentIdea)
                          .where(ContentIdea.status == "new")) or 0

    angles = angle_ranking(db)
    top_angle = angles[0] if angles and angles[0].get("score", 0) > 0 else None
    window = best_window(db, min_pieces=1)

    stats = {
        "window_days": days,
        "produced": int(produced),
        "published": int(published),
        "awaiting_approval": int(awaiting),
        "impressions": imp,
        "clicks": clk,
        "engagements": eng,
        "leads": leads,
        "mqls": mqls,
        "upcoming_slots": int(upcoming),
        "new_ideas": int(new_ideas),
        "top_angle": (top_angle or {}).get("angle"),
        "best_window": window,
        "generated_at": now.isoformat(),
    }

    lines = [f"در {days} روز گذشته:"]
    lines.append(f"• محتوای تولیدشده: {_fa(produced)} | منتشرشده: {_fa(published)}")
    if awaiting:
        lines.append(f"• در انتظار تأیید شما: {_fa(awaiting)} قطعه")
    if imp or eng or leads:
        lines.append(f"• متریک ثبت‌شده: بازدید {_fa(imp)}، کلیک {_fa(clk)}، تعامل {_fa(eng)}، سرنخ {_fa(leads)}، MQL {_fa(mqls)}")
    else:
        lines.append("• متریک تازه‌ای در این بازه ثبت نشده (برای پخته‌تر شدن توصیه‌ها، خروجی کانال‌ها را وارد کنید).")
    if top_angle:
        from app.ai.marketing_engine import ANGLE_LABEL_FA
        lines.append(f"• بر پایهٔ دادهٔ واقعی، زاویهٔ «{ANGLE_LABEL_FA.get(top_angle['angle'], top_angle['angle'])}» بالاترین عملکرد را دارد.")
    if window:
        lines.append(f"• بهترین پنجرهٔ انتشار (از انتشارهای واقعی): {window['weekday_fa']} ساعت {window['hour_label']}")
    lines.append(f"• اسلات‌های پیش‌رو در تقویم: {_fa(upcoming)} | ایده‌های جدید: {_fa(new_ideas)}")

    title = f"خلاصهٔ هفتگی بازاریابی — تولید {_fa(produced)}، انتشار {_fa(published)}، سرنخ {_fa(leads)}"
    return {"title": title, "body": "\n".join(lines), "stats": stats}


def send_weekly_digest(db: Session, *, roles: tuple[str, ...] = ("sales_manager", "admin"),
                       days: int = 7, urgency: str = "normal") -> dict:
    """Compose and deliver the digest to each role via the notification service."""
    from app.services.notifications import notify_role

    digest = compose_weekly_digest(db, days=days)
    sent = 0
    for role in roles:
        sent += len(notify_role(db, role, DIGEST_TYPE, digest["title"], digest["body"],
                                link="/marketing", urgency=urgency))
    return {"sent": sent, "roles": list(roles), "title": digest["title"],
            "preview": digest["body"], "stats": digest["stats"]}
