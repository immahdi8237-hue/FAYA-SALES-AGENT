"""Offline metrics ingestion — turn a real CSV export into MarketingMetric rows.

Channel dashboards (Telegram, LinkedIn, GA, email tools) can't be called live from here, and the agent
must never invent audience numbers. Instead an operator exports the real figures to CSV and imports them.
We only store what the file actually says: each row is validated (non-negative integers, a real reference
to a campaign/piece/channel) and rejected — never guessed — when malformed. `source="import"` marks these
rows as external truth, which is what later unlocks honest angle ranking and reports.
"""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ContentPiece, MarketingMetric

log = logging.getLogger("faya.marketing_import")

_INT_FIELDS = ("impressions", "clicks", "engagements", "leads", "mqls")
# map accepted header spellings -> canonical column
_ALIASES = {
    "content_piece_id": "content_piece_id", "piece_id": "content_piece_id", "content_id": "content_piece_id",
    "campaign_id": "campaign_id", "channel_key": "channel_key", "channel": "channel_key",
    "impressions": "impressions", "impr": "impressions", "reach": "impressions",
    "clicks": "clicks", "engagements": "engagements", "engagement": "engagements", "interactions": "engagements",
    "leads": "leads", "mqls": "mqls", "mql": "mqls",
    "recorded_at": "recorded_at", "date": "recorded_at", "day": "recorded_at",
}


def _norm_header(h: str) -> str:
    return (h or "").strip().lower().replace(" ", "_")


def _to_int(value: str, *, field: str) -> int:
    raw = (value or "").strip().replace(",", "").replace("٪", "").replace("%", "")
    if raw == "":
        return 0
    n = float(raw)
    if n < 0 or n != int(n):
        raise ValueError(f"{field} باید عدد صحیح نامنفی باشد: {value!r}")
    return int(n)


def import_metrics_csv(db: Session, csv_text: str, *, source: str = "import",
                       user=None, dry_run: bool = False) -> dict:
    """Parse and persist metrics from CSV text. Returns an accepted/rejected summary.

    With `dry_run`, rows are validated and counted but nothing is written. A row needs at least one of
    campaign_id / content_piece_id / channel_key, and its numeric fields must be non-negative integers.
    Bad rows are reported with their line number and reason — never silently corrected or fabricated.
    """
    from app.services.normalization import parse_any_date

    text = (csv_text or "").strip()
    summary = {"accepted": 0, "rejected": 0, "errors": [], "dry_run": dry_run, "sample": []}
    if not text:
        summary["errors"].append({"row": 0, "reason": "فایل خالی است"})
        return summary

    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        summary["errors"].append({"row": 0, "reason": "سطر سرستون وجود ندارد"})
        return summary

    cols = [_ALIASES.get(_norm_header(h), _norm_header(h)) for h in header]
    required_any = {"campaign_id", "content_piece_id", "channel_key"}
    if not (set(cols) & required_any):
        summary["errors"].append({"row": 1, "reason": "ستون ارجاع (campaign_id / content_piece_id / channel_key) لازم است"})
        return summary

    piece_cache: dict[int, ContentPiece | None] = {}

    def get_piece(pid: int):
        if pid not in piece_cache:
            piece_cache[pid] = db.get(ContentPiece, pid)
        return piece_cache[pid]

    for lineno, raw in enumerate(reader, start=2):
        if not any((cell or "").strip() for cell in raw):
            continue
        row = {cols[i]: (raw[i] if i < len(raw) else "") for i in range(len(cols))}
        try:
            values = {f: _to_int(row.get(f, ""), field=f) for f in _INT_FIELDS}
            piece_id = _to_int(row.get("content_piece_id", ""), field="content_piece_id") or None
            campaign_id = _to_int(row.get("campaign_id", ""), field="campaign_id") or None
            channel_key = (row.get("channel_key") or "").strip()

            if not (piece_id or campaign_id or channel_key):
                raise ValueError("هیچ ارجاعی (campaign_id/content_piece_id/channel_key) وجود ندارد")
            if not any(values[f] for f in _INT_FIELDS):
                raise ValueError("همهٔ اعداد صفر/خالی‌اند")

            piece = get_piece(piece_id) if piece_id else None
            if piece_id and piece is None:
                raise ValueError(f"content_piece_id={piece_id} یافت نشد")
            if piece:
                campaign_id = campaign_id or piece.campaign_id
                channel_key = channel_key or piece.channel_key

            recorded_at = parse_any_date(row.get("recorded_at", "")) or datetime.now(timezone.utc)
            metric = MarketingMetric(
                campaign_id=campaign_id, content_piece_id=piece_id, channel_key=channel_key,
                impressions=values["impressions"], clicks=values["clicks"],
                engagements=values["engagements"], leads=values["leads"], mqls=values["mqls"],
                recorded_at=recorded_at, source=source,
            )
            summary["accepted"] += 1
            if len(summary["sample"]) < 5:
                summary["sample"].append({"campaign_id": campaign_id, "content_piece_id": piece_id,
                                          "channel_key": channel_key, **values})
            if not dry_run:
                db.add(metric)
        except Exception as exc:  # noqa: BLE001 - report the bad row, never abort the whole import
            summary["rejected"] += 1
            summary["errors"].append({"row": lineno, "reason": f"{type(exc).__name__}: {exc}"})

    if not dry_run and summary["accepted"]:
        db.commit()
    return summary
