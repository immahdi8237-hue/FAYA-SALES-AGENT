"""Distribution service — publish approved marketing content to owned channels, honestly.

Publish discipline (mirrors sales submission gates):
- Only content at status approved/scheduled may be published.
- A channel may be auto-published only when its `publish` capability is verified by a real or
  synthetic (test) send. Real platforms without a verified publisher are staged for a human.
- Telegram uses the official Bot API (we own the channel). Test channel auto-verifies for the
  acceptance harness. Others produce a clear "manual/needs verification" outcome — never a fake
  success. Confirmed status is recorded only on a real acknowledgement (message id).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    ActivityLog,
    Campaign,
    ContentPiece,
    Distribution,
    MarketingChannel,
)

log = logging.getLogger("faya.distribution")

# Channel kinds with a real automated publisher implemented today.
AUTO_PUBLISHABLE = {"telegram_channel", "test"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_channel(db: Session, key: str) -> MarketingChannel | None:
    return db.scalar(select(MarketingChannel).where(MarketingChannel.key == key))


def _published_today(db: Session, channel_id: int) -> int:
    day_start = _utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(
        select(func.count()).select_from(Distribution)
        .where(Distribution.channel_id == channel_id, Distribution.status == "confirmed",
               Distribution.published_at >= day_start)
    ) or 0


def _verified_publish(channel: MarketingChannel) -> bool:
    return bool((channel.verified_capabilities or {}).get("publish"))


def _full_text(piece: ContentPiece) -> str:
    tags = " ".join(piece.hashtags or [])
    return (f"{piece.title}\n\n{piece.body}" + (f"\n\n{tags}" if tags else "")).strip()


async def publish_piece(db: Session, piece: ContentPiece, user=None, *,
                        mode: str = "manual") -> Distribution:
    """Attempt to publish one approved piece to its channel. Always records a Distribution row."""
    from app.services.notifications import notify_role

    channel = get_channel(db, piece.channel_key)
    dist = Distribution(content_piece_id=piece.id,
                        channel_id=channel.id if channel else 0,
                        status="pending", attempted_at=_utcnow(), mode=mode)
    db.add(dist)

    if piece.status not in ("approved", "scheduled"):
        dist.status = "skipped"
        dist.error_detail = "محتوا هنوز در درگاه تأیید انسانی است؛ انتشار مجاز نیست"
        db.commit()
        return dist
    if not channel:
        dist.status = "skipped"
        dist.error_detail = f"کانال «{piece.channel_key}» تعریف نشده است"
        db.commit()
        return dist
    if not channel.is_enabled:
        dist.status = "skipped"
        dist.error_detail = "کانال غیرفعال است"
        db.commit()
        return dist

    if channel.key in AUTO_PUBLISHABLE and (_verified_publish(channel) or channel.key == "test"):
        # daily rate cap
        if _published_today(db, channel.id) >= (channel.max_items_per_day or 5):
            dist.status = "skipped"
            dist.error_detail = "سقف انتشار روزانه کانال پر شده است"
            db.commit()
            return dist
        try:
            ok, ref, url, err = await _dispatch(db, channel, _full_text(piece))
        except Exception as exc:
            log.exception("dispatch failed for channel %s", channel.key)
            ok, ref, url, err = False, "", "", f"{type(exc).__name__}: {exc}"
        if ok:
            dist.status = "confirmed"
            dist.published_at = _utcnow()
            dist.external_ref = ref
            dist.external_url = url
            piece.status = "published"
            piece.published_at = dist.published_at
            channel.last_publish_at = dist.published_at
            channel.last_error = ""
            db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_published",
                               detail={"channel": channel.key, "ref": ref, "mode": mode}))
        else:
            dist.status = "failed"
            dist.error_detail = err[:500]
            channel.last_error = err[:500]
        db.commit()
        db.refresh(dist)
        return dist

    # Not auto-publishable (manual platform / unverified) -> stage for a human, never fake success
    dist.status = "skipped"
    dist.error_detail = ("قابلیت انتشار خودکار این کانال تأیید نشده است؛ "
                         "انتشار باید دستی انجام و سپس ثبت شود")
    db.commit()
    notify_role(db, "sales_manager", "urgent_task",
                f"محتوای آماده انتشار (دستی) — {piece.title[:50]}",
                _full_text(piece)[:400], link="/marketing", urgency="normal")
    return dist


async def _dispatch(db: Session, channel: MarketingChannel, text: str) -> tuple[bool, str, str, str]:
    if channel.key == "test":
        return True, f"test:{_utcnow().timestamp():.0f}", "", ""
    if channel.key == "telegram_channel":
        return await _send_telegram(channel, text)
    return False, "", "", "ناشر خودکار برای این کانال پیاده‌سازی نشده است"


async def _send_telegram(channel: MarketingChannel, text: str) -> tuple[bool, str, str, str]:
    from app.core.config import BASE_DIR
    from app.core.security import decrypt_json
    from app.services.http_client import async_client

    if not channel.encrypted_credentials:
        return False, "", "", "توکن ربات تلگرام کانال تنظیم نشده است (پنل کانال‌ها)"
    creds = decrypt_json(channel.encrypted_credentials)
    token = creds.get("bot_token") or ""
    chat_id = (channel.config or {}).get("chat_id") or creds.get("chat_id") or ""
    if not token or not chat_id:
        return False, "", "", "bot_token یا chat_id کانال پیکربندی نشده است"
    async with async_client(timeout=30) as client:
        r = await client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": chat_id, "text": text, "disable_web_page_preview": False})
    if r.status_code != 200:
        return False, "", "", f"Telegram HTTP {r.status_code}: {r.text[:200]}"
    data = r.json()
    if not data.get("ok"):
        return False, "", "", f"Telegram not ok: {str(data)[:200]}"
    msg = data.get("result", {})
    mid = msg.get("message_id", "")
    username = msg.get("chat", {}).get("username")
    link = f"https://t.me/{username}/{mid}" if username else ""
    return True, str(mid), link, ""


async def run_due_distributions(db: Session) -> dict:
    """Publish scheduled pieces whose time has arrived. Honours campaign.auto_publish + channel gate."""
    summary = {"due": 0, "published": 0, "staged": 0, "failed": 0, "errors": []}
    now = _utcnow()
    dues = db.scalars(select(ContentPiece).where(
        ContentPiece.status == "scheduled",
        ContentPiece.scheduled_at.is_not(None),
        ContentPiece.scheduled_at <= now)).all()
    summary["due"] = len(dues)
    for piece in dues:
        campaign = db.get(Campaign, piece.campaign_id) if piece.campaign_id else None
        channel = get_channel(db, piece.channel_key)
        auto_ok = bool(campaign and campaign.auto_publish and channel
                       and channel.key in AUTO_PUBLISHABLE
                       and (_verified_publish(channel) or channel.key == "test"))
        if not auto_ok:
            summary["staged"] += 1
            continue  # leave scheduled; publish via approval/manual flow
        try:
            dist = await publish_piece(db, piece, None, mode="autonomous")
            if dist.status == "confirmed":
                summary["published"] += 1
            elif dist.status == "failed":
                summary["failed"] += 1
                summary["errors"].append(dist.error_detail[:200])
        except Exception as exc:
            log.exception("due distribution failed")
            summary["errors"].append(f"{type(exc).__name__}: {exc}")
    return summary
