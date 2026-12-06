"""Marketing-line health — find what is actually *blocking* the self-running line, honestly.

The marketing engine produces content, a human approves it, distribution publishes only to verified
channels. That leaves several places where real work can silently stall, and none of the existing
reports surface them as actionable blockers. This service reads ONLY persisted rows and turns them
into a ranked list of human-attention items — it never auto-fixes a gated action:

- review backlog: content sitting in the approval queue past its SLA (a human must still approve).
- stuck scheduled: content whose slot passed but whose channel is not auto-publishable/verified or
  whose campaign has auto_publish off — it will never publish on its own (distribution is correct).
- unverified channel with a queue: an enabled real channel holding approved/scheduled content but
  whose `publish` capability was never verified.
- unmeasured published: published content with no recorded metrics — this starves best-time-to-post
  and angle learning, so the fix (CSV import) is surfaced.
- idle active campaign: an active campaign that has produced nothing.

Scores and blockers only appear when the underlying count is a real, non-zero number derived from
rows; with a clean pipeline the result is a healthy summary, never a fabricated problem.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Campaign,
    ContentIdea,
    ContentPiece,
    MarketingChannel,
    MarketingMetric,
)
from app.services.distribution import AUTO_PUBLISHABLE

log = logging.getLogger("faya.marketing_health")

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SEVERITY_WEIGHT = {"critical": 25, "high": 15, "medium": 8, "low": 3}
SEVERITY_FA = {"critical": "بحرانی", "high": "بالا", "medium": "متوسط", "low": "کم"}
# Channel keys that publish through our own verified/test path (never nudged for verification).
NATIVE_VERIFIED = set(AUTO_PUBLISHABLE) | {"test"}


def _aware(dt: datetime | None) -> datetime:
    if not dt:
        return datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _age_days(dt: datetime | None, now: datetime) -> int:
    if not dt:
        return 0
    return max(0, (now - _aware(dt)).days)


def _channel_publishable(channel: MarketingChannel | None) -> bool:
    """Mirror the distribution gate: a channel can auto-publish only if enabled and verified/native."""
    if not channel or not channel.is_enabled:
        return False
    verified = bool((channel.verified_capabilities or {}).get("publish"))
    return channel.key in NATIVE_VERIFIED or verified


def detect_blockers(db: Session, *, now: datetime | None = None, review_sla_days: int = 2,
                    measure_window_days: int = 30) -> list[dict]:
    """Return ranked, real blockers that need human attention. Empty list means a clean pipeline."""
    now = _aware(now)
    blockers: list[dict] = []

    # 1) Approval backlog (the human gate is the most common stall).
    review = db.scalars(select(ContentPiece).where(ContentPiece.status == "awaiting_approval")).all()
    if review:
        oldest = max(_age_days(p.created_at, now) for p in review)
        sev = "high" if oldest >= review_sla_days else "medium"
        blockers.append({
            "code": "review_backlog", "severity": sev, "count": len(review),
            "title": "صف تأیید محتوا معوق است",
            "detail": f"{len(review)} قطعه در انتظار تأیید انسانی؛ قدیمی‌ترین {oldest} روز. "
                      "درگاه تأیید برای حفظ کنترل انسانی است و خودکار رد نمی‌شود.",
            "action": "بررسی و تأیید/رد در «استودیو محتوا»", "link": "/marketing",
        })

    # 2) Scheduled pieces past due that cannot auto-publish (correctly staged by distribution).
    channel_cache: dict[str, MarketingChannel | None] = {}

    def _chan(key: str) -> MarketingChannel | None:
        if key not in channel_cache:
            channel_cache[key] = db.scalar(select(MarketingChannel).where(MarketingChannel.key == key))
        return channel_cache[key]

    past_due = db.scalars(select(ContentPiece).where(
        ContentPiece.status == "scheduled",
        ContentPiece.scheduled_at.is_not(None),
        ContentPiece.scheduled_at <= now)).all()
    stuck = []
    for p in past_due:
        campaign = db.get(Campaign, p.campaign_id) if p.campaign_id else None
        channel = _chan(p.channel_key)
        auto_ok = bool(campaign and campaign.auto_publish and _channel_publishable(channel))
        if not auto_ok:
            stuck.append(p)
    if stuck:
        blockers.append({
            "code": "stuck_scheduled", "severity": "medium", "count": len(stuck),
            "title": "محتوای زمان‌بندی‌شده در انتظار انتشار دستی",
            "detail": f"{len(stuck)} قطعهٔ زمان‌بندی‌شده به دلیل نبودِ انتشار خودکار (کانال راستی‌آزمایی‌نشده "
                      "یا auto_publish خاموش) منتشر نخواهد شد.",
            "action": "انتشار دستی، فعال‌سازی auto_publish کمپین، یا راستی‌آزمایی کانال", "link": "/marketing",
        })

    # 3) Enabled real channel holding approved content but never verified for publishing.
    unverified_rows = db.execute(
        select(ContentPiece.channel_key, func.count(ContentPiece.id))
        .where(ContentPiece.status.in_(["approved", "scheduled"]))
        .group_by(ContentPiece.channel_key)
    ).all()
    for key, cnt in unverified_rows:
        ch = _chan(key)
        if not cnt or not ch or not ch.is_enabled or key in NATIVE_VERIFIED:
            continue
        if _channel_publishable(ch):
            continue
        blockers.append({
            "code": "unverified_channel", "severity": "high", "count": int(cnt),
            "title": f"کانال «{ch.name_fa or ch.name or key}» راستی‌آزمایی نشده",
            "detail": f"{int(cnt)} قطعه روی کانالی است که قابلیت انتشار خودکارش تأیید نشده؛ "
                      "انتشار فقط دستی مجاز است.",
            "action": "راستی‌آزمایی قابلیت انتشار کانال از پنل کانال‌ها", "link": "/marketing",
        })

    # 4) Published content with no metrics — starves best-time-to-post and angle learning.
    since = now - timedelta(days=max(1, measure_window_days))
    measured_ids = select(MarketingMetric.content_piece_id).where(
        MarketingMetric.content_piece_id.is_not(None)).distinct()
    unmeasured = db.scalar(select(func.count()).select_from(ContentPiece).where(
        ContentPiece.status == "published",
        ContentPiece.published_at.is_not(None),
        ContentPiece.published_at >= since,
        ContentPiece.id.notin_(measured_ids))) or 0
    unmeasured = int(unmeasured)
    if unmeasured > 0:
        blockers.append({
            "code": "unmeasured_published", "severity": "low" if unmeasured <= 3 else "medium",
            "count": unmeasured, "title": "محتوای منتشرشده بدون متریک",
            "detail": f"{unmeasured} قطعهٔ منتشرشده در {measure_window_days} روز اخیر هیچ متریک ثبت‌شده‌ای ندارد؛ "
                      "بدون داده، پیشنهاد زمان انتشار و یادگیری زاویه فعال نمی‌شود.",
            "action": "واردات CSV متریک‌ها برای فعال‌شدن زمان‌بندی/یادگیری", "link": "/marketing",
        })

    # 5) Active campaign that produced nothing.
    active = db.scalars(select(Campaign).where(Campaign.status == "active")).all()
    for c in active:
        produced = db.scalar(select(func.count()).select_from(ContentPiece).where(
            ContentPiece.campaign_id == c.id)) or 0
        if produced == 0:
            blockers.append({
                "code": "idle_campaign", "severity": "low", "count": 1,
                "title": f"کمپین فعال «{c.name}» خروجی نداشته",
                "detail": "کمپین فعال است اما هنوز هیچ محتوایی برایش تولید نشده.",
                "action": "تولید محتوا یا اجرای چرخهٔ بازاریابی برای این کمپین", "link": "/marketing",
            })

    blockers.sort(key=lambda b: (SEVERITY_RANK.get(b["severity"], 9), -b["count"]))
    return blockers


def _snapshot(db: Session, *, now: datetime) -> dict:
    return {
        "awaiting_approval": db.scalar(select(func.count()).select_from(ContentPiece).where(
            ContentPiece.status == "awaiting_approval")) or 0,
        "scheduled": db.scalar(select(func.count()).select_from(ContentPiece).where(
            ContentPiece.status == "scheduled")) or 0,
        "published": db.scalar(select(func.count()).select_from(ContentPiece).where(
            ContentPiece.status == "published")) or 0,
        "active_campaigns": db.scalar(select(func.count()).select_from(Campaign).where(
            Campaign.status == "active")) or 0,
        "new_ideas": db.scalar(select(func.count()).select_from(ContentIdea).where(
            ContentIdea.status == "new")) or 0,
    }


def health_summary(db: Session, *, now: datetime | None = None, review_sla_days: int = 2,
                   measure_window_days: int = 30) -> dict:
    """Scored health view: 0-100 score + level + ranked blockers + a real counts snapshot."""
    now = _aware(now)
    blockers = detect_blockers(db, now=now, review_sla_days=review_sla_days,
                               measure_window_days=measure_window_days)
    score = 100 - sum(SEVERITY_WEIGHT.get(b["severity"], 0) for b in blockers)
    score = max(0, min(100, score))
    if not blockers:
        level = "سالم"
    elif score >= 80:
        level = "قابل‌قبول"
    elif score >= 55:
        level = "نیازمند توجه"
    elif score >= 30:
        level = "پرخطر"
    else:
        level = "بحرانی"
    for b in blockers:
        b["severity_fa"] = SEVERITY_FA.get(b["severity"], b["severity"])
    return {
        "healthy": not blockers, "score": score, "level": level,
        "blocker_count": len(blockers), "blockers": blockers,
        "counts": {k: int(v) for k, v in _snapshot(db, now=now).items()},
        "generated_at": now.isoformat(),
    }


def nudge_blockers(db: Session, *, roles: tuple[str, ...] = ("sales_manager", "admin"),
                   min_severity: str = "medium", max_items: int = 6,
                   now: datetime | None = None) -> dict:
    """Notify the given roles about blockers that are at least ``min_severity``. Nudges only — the
    approval/verification gates themselves are untouched and must be acted on by a human."""
    from app.services.notifications import notify_role

    now = _aware(now)
    rank = SEVERITY_RANK.get(min_severity, 2)
    blockers = [b for b in detect_blockers(db, now=now) if SEVERITY_RANK.get(b["severity"], 9) <= rank]
    sent = 0
    for b in blockers[: max(0, max_items)]:
        for role in roles:
            made = notify_role(
                db, role, "marketing_health",
                f"[سلامت بازاریابی] {b['title']}",
                f"{b['detail']}\nاقدام پیشنهادی: {b['action']}", link=b["link"],
                urgency="high" if b["severity"] in ("critical", "high") else "normal")
            sent += len(made)
    return {"notified": sent, "blockers": [b["code"] for b in blockers[: max(0, max_items)]],
            "roles": list(roles)}


# ------------------------------------------------------------------ review SLA escalation
def _last_notified_at(db: Session, ntype: str) -> datetime | None:
    from app.db.models import Notification
    last = db.scalar(select(func.max(Notification.created_at)).where(Notification.type == ntype))
    return _aware(last) if last else None


def escalate_review_sla(db: Session, *, now: datetime | None = None, first_days: int = 1,
                        admin_days: int = 3, quiet_hours: int = 12) -> dict:
    """Tiered reminder for content stuck in the approval queue: approvers first, then admins.

    Deduplicates so repeated scheduler runs do not spam — a tier only fires if the previous one of the
    same kind is older than ``quiet_hours``. This NEVER approves or publishes; it only asks a human to
    clear the gate, so the human-approval invariant is fully preserved.
    """
    from app.services.notifications import notify_role

    now = _aware(now)
    review = db.scalars(select(ContentPiece).where(ContentPiece.status == "awaiting_approval")).all()
    out = {"pending": len(review), "oldest_days": 0, "reminded": 0, "escalated": 0}
    if not review:
        return out
    oldest = max(_age_days(p.created_at, now) for p in review)
    out["oldest_days"] = oldest
    quiet = timedelta(hours=max(0, quiet_hours))

    if oldest >= max(0, first_days):
        last = _last_notified_at(db, "review_reminder")
        if last is None or (now - last) >= quiet:
            made = notify_role(
                db, "sales_manager", "review_reminder",
                f"یادآوری: {len(review)} محتوا در انتظار تأیید است",
                f"قدیمی‌ترین قطعه {oldest} روز معوق مانده. لطفاً در «استودیو محتوا» بررسی کنید.",
                link="/marketing", urgency="normal")
            out["reminded"] = len(made)

    if oldest >= max(first_days, admin_days):
        last = _last_notified_at(db, "review_escalation")
        if last is None or (now - last) >= quiet:
            made = notify_role(
                db, "admin", "review_escalation",
                f"تشدید: صف تأیید بازاریابی بیش از {admin_days} روز معوق",
                f"{len(review)} قطعه منتظر تأیید؛ قدیمی‌ترین {oldest} روز. درگاه انسانی عمدأ دست‌نخورده است.",
                link="/marketing", urgency="high")
            out["escalated"] = len(made)
    return out
