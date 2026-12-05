"""Best-time-to-post suggestions derived only from *real* publish history + imported metrics.

The agent never guesses an "optimal hour". It looks at pieces that were actually published
(ContentPiece.published_at) and the engagement that was genuinely recorded against them
(MarketingMetric rows from manual/CSV import), converts the publish instant to the operating
time zone (default: settings.timezone, Asia/Tehran) and ranks the (weekday, hour) buckets by a
real, deterministic weight. With no published-with-metrics history the result is empty and the
caller shows "not enough data" — never a fabricated recommendation.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ContentPiece, MarketingMetric

# Same honest weighting as angle learning: leads dominate, then engagement, then impressions.
W_LEAD = 1000
W_ENGAGE = 100
W_IMPRESSION = 1

# Python weekday(): 0=Monday .. 6=Sunday
WEEKDAY_FA = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه", "شنبه", "یکشنبه"]


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _zone(tz_name: str | None):
    name = tz_name or getattr(settings, "timezone", "Asia/Tehran") or "Asia/Tehran"
    try:
        return ZoneInfo(name)
    except Exception:  # unknown tz -> stay honest with UTC rather than a wrong local time
        return timezone.utc


def _hour_label(hour: int) -> str:
    return f"{hour:02d}:00–{(hour + 1) % 24:02d}:00"


def posting_windows(db: Session, *, campaign_id: int | None = None, channel_key: str | None = None,
                    tz_name: str | None = None, min_pieces: int = 1, limit: int = 10) -> list[dict]:
    """Rank (channel, weekday, hour) buckets that have real engagement behind a *published* piece.

    Buckets with zero recorded signal (no metrics, or all-zero metrics) are dropped, so an empty
    list honestly means "no measured publish history yet" rather than a misleading suggestion.
    """
    zone = _zone(tz_name)
    stmt = (
        select(
            ContentPiece.id,
            ContentPiece.channel_key,
            ContentPiece.published_at,
            func.coalesce(func.sum(MarketingMetric.engagements), 0),
            func.coalesce(func.sum(MarketingMetric.leads), 0),
            func.coalesce(func.sum(MarketingMetric.impressions), 0),
        )
        .join(MarketingMetric, MarketingMetric.content_piece_id == ContentPiece.id, isouter=True)
        .where(ContentPiece.published_at.is_not(None))
        .group_by(ContentPiece.id, ContentPiece.channel_key, ContentPiece.published_at)
    )
    if campaign_id is not None:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)
    if channel_key:
        stmt = stmt.where(ContentPiece.channel_key == channel_key)

    buckets: dict[tuple[str, int, int], dict] = defaultdict(
        lambda: {"pieces": 0, "engagements": 0, "leads": 0, "impressions": 0, "weight": 0}
    )
    for _pid, key, published_at, eng, leads, imp in db.execute(stmt).all():
        eng, leads, imp = int(eng or 0), int(leads or 0), int(imp or 0)
        weight = leads * W_LEAD + eng * W_ENGAGE + imp * W_IMPRESSION
        if weight <= 0:
            continue  # no real signal on this piece — do not let it dilute or fake a window
        local = _aware(published_at).astimezone(zone)
        b = buckets[(key or "", local.weekday(), local.hour)]
        b["pieces"] += 1
        b["engagements"] += eng
        b["leads"] += leads
        b["impressions"] += imp
        b["weight"] += weight

    ranked = []
    for (key, weekday, hour), agg in buckets.items():
        if agg["pieces"] < min_pieces:
            continue
        ranked.append({
            "channel_key": key,
            "weekday": weekday,
            "weekday_fa": WEEKDAY_FA[weekday % 7],
            "hour": hour,
            "hour_label": _hour_label(hour),
            "pieces": agg["pieces"],
            "engagements": agg["engagements"],
            "leads": agg["leads"],
            "impressions": agg["impressions"],
            "weight": agg["weight"],
        })
    ranked.sort(key=lambda r: (r["weight"], r["leads"], r["engagements"]), reverse=True)
    return ranked[:limit]


def best_window(db: Session, *, campaign_id: int | None = None, channel_key: str | None = None,
                tz_name: str | None = None, min_pieces: int = 1) -> dict | None:
    """The single top (weekday, hour) bucket backed by real data, or None when there isn't enough."""
    windows = posting_windows(db, campaign_id=campaign_id, channel_key=channel_key,
                              tz_name=tz_name, min_pieces=min_pieces, limit=1)
    return windows[0] if windows else None


def timing_insights(db: Session, *, campaign_id: int | None = None, tz_name: str | None = None,
                    min_pieces: int = 1) -> dict:
    """Report-ready bundle: ranked windows + a per-channel best slot + an honest status note."""
    zone = _zone(tz_name)
    windows = posting_windows(db, campaign_id=campaign_id, tz_name=tz_name,
                              min_pieces=min_pieces, limit=12)
    per_channel: dict[str, dict] = {}
    for w in windows:
        per_channel.setdefault(w["channel_key"], w)  # windows are weight-sorted, so first is best
    channels = [{"channel_key": k, "best": v} for k, v in per_channel.items()]
    has_data = bool(windows)
    note = ("پنجره‌های زمانی بر پایهٔ تعامل واقعیِ انتشارهای گذشته رتبه‌بندی شده‌اند."
            if has_data else
            "هنوز محتوای منتشرشده‌ای با متریک واقعی ثبت نشده؛ پیشنهاد زمان انتشار در داده‌های بعدی فعال می‌شود.")
    return {
        "has_data": has_data,
        "timezone": getattr(zone, "key", "UTC"),
        "min_pieces": min_pieces,
        "windows": windows,
        "channels": channels,
        "note": note,
    }
