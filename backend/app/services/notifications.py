"""Notification service (spec §16): in-app records always created; email (SMTP) and Telegram
bot delivery happen when configured. Links are deep links into the Persian dashboard."""
from __future__ import annotations

import logging
import smtplib
from datetime import datetime, timezone
from email.mime.text import MIMEText

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AppSetting, Notification, User
from app.services.http_client import post as http_post

log = logging.getLogger("faya.notifications")

URGENCY_ORDER = {"low": 0, "normal": 1, "high": 2, "critical": 3}


def _get_setting(db: Session, key: str, default=None):
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    return (row.value if row and row.value is not None else default)


def notify_user(db: Session, user: User | None, ntype: str, title: str, body: str,
                link: str = "", urgency: str = "normal", chat_id: str = "") -> Notification:
    n = Notification(user_id=user.id if user else None, channel="inapp", type=ntype,
                     title=title, body=body, link=link, urgency=urgency, status="sent",
                     sent_at=datetime.now(timezone.utc))
    db.add(n)
    db.commit()
    db.refresh(n)
    _dispatch_external(db, ntype, title, body, link, urgency, user, chat_id)
    return n


def notify_role(db: Session, role: str, ntype: str, title: str, body: str,
                link: str = "", urgency: str = "normal") -> list[Notification]:
    users = db.scalars(select(User).where(User.role == role, User.is_active.is_(True))).all()
    return [notify_user(db, u, ntype, title, body, link, urgency) for u in users]


def notify_assignment(db: Session, user_id: int, ntype: str, title: str, body: str,
                      link: str = "", urgency: str = "normal") -> Notification | None:
    user = db.get(User, user_id)
    return notify_user(db, user, ntype, title, body, link, urgency) if user else None


def _user_wants(user: User | None, channel: str, urgency: str) -> bool:
    if user is None:
        return True
    prefs = user.notification_prefs or {}
    min_urgency = prefs.get(channel, "normal")
    return URGENCY_ORDER.get(urgency, 1) >= URGENCY_ORDER.get(min_urgency, 1)


def _dispatch_external(db: Session, ntype: str, title: str, body: str, link: str,
                       urgency: str, user: User | None, chat_id: str) -> None:
    full_link = f"{settings.public_base_url}{link}" if link else settings.public_base_url
    # Telegram bot — token is stored encrypted at rest; decrypt only at dispatch time
    tg = _get_setting(db, "telegram_bot", {}) or {}
    bot_token = ""
    if tg.get("bot_token_enc"):
        try:
            from app.core.security import decrypt_secret
            bot_token = decrypt_secret(tg["bot_token_enc"])
        except Exception:
            bot_token = ""
    default_chat = tg.get("chat_id", "")
    target_chat = chat_id or default_chat
    if bot_token and target_chat and _user_wants(user, "telegram", urgency):
        try:
            text = f"🔔 {title}\n\n{body}\n\n{full_link}"
            r = http_post(f"https://api.telegram.org/bot{bot_token}/sendMessage",
                          json={"chat_id": target_chat, "text": text}, timeout=15)
            if r.status_code == 200:
                db.add(Notification(user_id=user.id if user else None, channel="telegram",
                                    type=ntype, title=title, body=body, link=link,
                                    urgency=urgency, status="sent", external_chat_id=str(target_chat),
                                    sent_at=datetime.now(timezone.utc)))
            else:
                db.add(Notification(user_id=user.id if user else None, channel="telegram",
                                    type=ntype, title=title, body=r.text[:300], link=link,
                                    urgency=urgency, status="failed", error=r.text[:500]))
        except httpx.HTTPError as exc:
            log.warning("telegram notification failed: %s", exc)
    # Email
    if settings.smtp_host and user and user.email and _user_wants(user, "email", urgency):
        try:
            msg = MIMEText(f"{body}\n\n{full_link}", "plain", "utf-8")
            msg["Subject"] = f"[فایاتک] {title}"
            msg["From"] = settings.smtp_from
            msg["To"] = user.email
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
                if settings.smtp_tls:
                    s.starttls()
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
            db.add(Notification(user_id=user.id, channel="email", type=ntype, title=title,
                                body=body, link=link, urgency=urgency, status="sent",
                                sent_at=datetime.now(timezone.utc)))
        except Exception as exc:
            log.warning("email notification failed: %s", exc)
    db.commit()
