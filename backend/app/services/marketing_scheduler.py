"""Timing-aware publishing scheduler — turns measured best-time windows into concrete schedules.

The marketing line already produces and gates content; the analytics/timing module tells a human
*when* past publishes performed best, but nothing acted on it. This service closes that loop without
touching either safety gate:

- It only ever *schedules* content that a human has already APPROVED, by delegating to
  ``marketing.schedule_content`` (which refuses anything not in the approved/scheduled state). It
  never approves, and it never publishes — publishing stays gated by the channel-verification check
  inside the distribution service.
- The chosen instant comes from ``marketing_timing.best_window``: a real, weight-ranked
  (weekday, hour) bucket backed by genuine engagement on previously published pieces. When a channel
  has no measured history yet, it falls back to a neutral, deterministic weekday/daytime slot and
  labels that basis ``fallback`` — so the plan is never presented as if it came from data it lacks.
- Pieces on the same channel are spread across distinct slots so an autopilot run does not stack
  everything on one instant.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Campaign, ContentPiece
from app.services import marketing_timing
from app.services.marketing_timing import _aware, _zone

log = logging.getLogger("faya.marketing_scheduler")

# Neutral baseline used only when a channel has no measured publish history. Not a performance claim:
# it is a documented default scheduling heuristic (mid-morning on the next working day) so approved
# content still gets placed rather than left unscheduled.
FALLBACK_WEEKDAY = 1   # Python weekday(): 0=Mon..6=Sun -> Tuesday
FALLBACK_HOUR = 11     # local (operating time zone)
FALLBACK_LABEL = "پیش‌فرض خنثی (دادهٔ زمانی کافی هنوز ثبت نشده)"


def _to_utc(dt: datetime) -> datetime:
    """Normalise an aware datetime to UTC for storage in DateTime(timezone=True)."""
    return dt.astimezone(timezone.utc)


def _next_occurrence(zone, weekday: int, hour: int, after_local: datetime) -> datetime:
    """First *local* weekday/hour slot strictly at-or-after ``after_local`` (tz-aware, in ``zone``)."""
    candidate = after_local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate < after_local:
        candidate += timedelta(days=1)
    while candidate.weekday() != (weekday % 7):
        candidate += timedelta(days=1)
    return candidate


def recommend_slot(db: Session, *, channel_key: str, campaign_id: int | None = None,
                   after: datetime | None = None, tz_name: str | None = None,
                   min_pieces: int = 1) -> dict:
    """Suggest the next optimal publish instant for one channel from measured timing windows.

    Returns ``{when, basis, window}`` where ``when`` is a UTC-aware datetime, ``basis`` is
    ``timing`` when backed by real publish history or ``fallback`` when there is not enough yet.
    """
    zone = _zone(tz_name)
    after_local = _aware(after or datetime.now(timezone.utc)).astimezone(zone)
    window = marketing_timing.best_window(db, campaign_id=campaign_id, channel_key=channel_key,
                                          tz_name=tz_name, min_pieces=min_pieces)
    if window:
        when_local = _next_occurrence(zone, window["weekday"], window["hour"], after_local)
        return {"when": _to_utc(when_local), "basis": "timing", "window": window}
    when_local = _next_occurrence(zone, FALLBACK_WEEKDAY, FALLBACK_HOUR, after_local)
    return {"when": _to_utc(when_local), "basis": "fallback",
            "window": {"weekday": FALLBACK_WEEKDAY, "weekday_fa": marketing_timing.WEEKDAY_FA[FALLBACK_WEEKDAY],
                       "hour": FALLBACK_HOUR, "hour_label": marketing_timing._hour_label(FALLBACK_HOUR),
                       "channel_key": channel_key},
            "note": FALLBACK_LABEL}


def _approved_unscheduled(db: Session, *, campaign_id: int | None = None,
                          channel_key: str | None = None, limit: int = 20) -> list[ContentPiece]:
    stmt = select(ContentPiece).where(ContentPiece.status == "approved",
                                      ContentPiece.scheduled_at.is_(None))
    if campaign_id is not None:
        stmt = stmt.where(ContentPiece.campaign_id == campaign_id)
    if channel_key:
        stmt = stmt.where(ContentPiece.channel_key == channel_key)
    return db.scalars(stmt.order_by(ContentPiece.approved_at.asc(), ContentPiece.id.asc())
                      .limit(max(1, min(limit, 100)))).all()


def preview_schedule(db: Session, *, campaign_id: int | None = None, channel_key: str | None = None,
                     from_dt: datetime | None = None, horizon_days: int = 21, tz_name: str | None = None,
                     min_pieces: int = 1, limit: int = 20) -> dict:
    """Dry run: the slots approved-but-unscheduled pieces *would* receive. Writes nothing."""
    pieces = _approved_unscheduled(db, campaign_id=campaign_id, channel_key=channel_key, limit=limit)
    origin = _aware(from_dt or datetime.now(timezone.utc))
    horizon_end = origin + timedelta(days=max(1, min(horizon_days, 120)))
    next_free: dict[str, datetime] = {}
    rows = []
    for p in pieces:
        key = p.channel_key or ""
        cursor = max(origin, next_free.get(key, origin))
        rec = recommend_slot(db, channel_key=key, campaign_id=p.campaign_id, after=cursor,
                             tz_name=tz_name, min_pieces=min_pieces)
        when = rec["when"]
        if when > horizon_end:
            rows.append({"piece_id": p.id, "title": p.title, "campaign_id": p.campaign_id,
                         "channel_key": key, "status": "beyond_horizon", "when": None,
                         "basis": rec["basis"]})
            continue
        next_free[key] = when + timedelta(hours=1)  # spread same-channel pieces apart
        rows.append({"piece_id": p.id, "title": p.title, "campaign_id": p.campaign_id,
                     "channel_key": key, "status": "proposed", "when": when.isoformat(),
                     "basis": rec["basis"], "window": rec["window"]})
    counts = {"proposed": sum(1 for r in rows if r["status"] == "proposed"),
              "beyond_horizon": sum(1 for r in rows if r["status"] == "beyond_horizon")}
    return {"from": origin.isoformat(), "to": horizon_end.isoformat(),
            "timezone": getattr(_zone(tz_name), "key", "UTC"),
            "counts": counts, "items": rows}


def schedule_approved_queue(db: Session, *, campaign_id: int | None = None, channel_key: str | None = None,
                            from_dt: datetime | None = None, horizon_days: int = 21,
                            tz_name: str | None = None, min_pieces: int = 1, limit: int = 20,
                            actor_id: int | None = None) -> dict:
    """Assign optimal slots to approved-but-unscheduled pieces via the gated schedule_content.

    Only content already approved by a human is touched; publishing remains gated downstream. Returns
    a summary with per-piece outcomes. Non-approved pieces are simply not in the queue.
    """
    from app.services.marketing import schedule_content

    preview = preview_schedule(db, campaign_id=campaign_id, channel_key=channel_key, from_dt=from_dt,
                               horizon_days=horizon_days, tz_name=tz_name, min_pieces=min_pieces, limit=limit)
    summary = {"scheduled": 0, "skipped_beyond_horizon": preview["counts"]["beyond_horizon"],
               "errors": 0, "scheduled_ids": [], "basis_counts": {"timing": 0, "fallback": 0}}
    for r in preview["items"]:
        if r["status"] != "proposed":
            continue
        piece = db.get(ContentPiece, r["piece_id"])
        if not piece:
            summary["errors"] += 1
            continue
        try:
            schedule_content(db, piece, datetime.fromisoformat(r["when"]), r["channel_key"] or None)
            summary["scheduled"] += 1
            summary["scheduled_ids"].append(piece.id)
            summary["basis_counts"][r["basis"]] = summary["basis_counts"].get(r["basis"], 0) + 1
        except ValueError:
            summary["errors"] += 1  # not approved after all — the gate correctly refuses
    # schedule_content already records a per-piece activity log + commits; nothing else to persist.
    return summary


def _campaign_out(db: Session, campaign_id: int | None) -> str:
    if not campaign_id:
        return ""
    c = db.get(Campaign, campaign_id)
    return c.name if c else ""


def scheduler_status(db: Session, *, tz_name: str | None = None) -> dict:
    """Rolling view for the panel: pending approved pieces + the current best window per channel."""
    pending = _approved_unscheduled(db, limit=100)
    per_channel = {w["channel_key"]: w for w in marketing_timing.posting_windows(
        db, tz_name=tz_name, min_pieces=1, limit=25)}
    seen_channels: dict[str, dict] = {}
    for key, w in per_channel.items():
        seen_channels[key] = {"channel_key": key, "best": w}
    items = [{"piece_id": p.id, "title": p.title, "campaign_id": p.campaign_id,
              "campaign_name": _campaign_out(db, p.campaign_id), "channel_key": p.channel_key,
              "has_window": bool(p.channel_key and p.channel_key in per_channel)}
             for p in pending]
    return {"pending_count": len(pending), "pending": items, "channels": list(seen_channels.values()),
            "has_timing_data": bool(per_channel), "timezone": getattr(_zone(tz_name), "key", "UTC")}
