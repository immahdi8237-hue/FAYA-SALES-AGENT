"""In-app notification inbox (spec §16): personal notifications, unread count, mark read, and
per-user channel urgency preferences. Only the authenticated user's own notifications are exposed.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession
from app.db.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])

VALID_CHANNELS = ("inapp", "email", "telegram")
VALID_URGENCY = ("low", "normal", "high", "critical")


def _out(n: Notification) -> dict:
    return {
        "id": n.id, "channel": n.channel, "type": n.type, "title": n.title, "body": n.body,
        "link": n.link, "urgency": n.urgency, "status": n.status,
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "sent_at": n.sent_at.isoformat() if n.sent_at else None,
    }


@router.get("")
def my_notifications(db: DbSession, user: CurrentUser, unread_only: bool = False,
                     limit: int = 50, offset: int = 0):
    q = select(Notification).where(Notification.user_id == user.id, Notification.channel == "inapp")
    if unread_only:
        q = q.where(Notification.status != "read")
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Notification.id.desc()).limit(min(limit, 200)).offset(offset)).all()
    return {"total": total, "items": [_out(n) for n in rows]}


@router.get("/unread-count")
def unread_count(db: DbSession, user: CurrentUser):
    count = db.scalar(select(func.count(Notification.id)).where(
        Notification.user_id == user.id, Notification.channel == "inapp",
        Notification.status != "read")) or 0
    return {"unread": count}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, db: DbSession, user: CurrentUser):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "اعلان یافت نشد")
    n.status = "read"
    db.commit()
    return {"ok": True}


@router.post("/read-all")
def mark_all_read(db: DbSession, user: CurrentUser):
    rows = db.scalars(select(Notification).where(
        Notification.user_id == user.id, Notification.channel == "inapp",
        Notification.status != "read")).all()
    for n in rows:
        n.status = "read"
    db.commit()
    return {"ok": True, "updated": len(rows)}


class PrefsIn(BaseModel):
    inapp: str | None = None
    email: str | None = None
    telegram: str | None = None


@router.get("/preferences")
def get_preferences(db: DbSession, user: CurrentUser):
    prefs = user.notification_prefs or {}
    return {ch: prefs.get(ch, "normal") for ch in VALID_CHANNELS}


@router.put("/preferences")
def set_preferences(body: PrefsIn, db: DbSession, user: CurrentUser):
    prefs = dict(user.notification_prefs or {})
    for ch, urgency in body.model_dump(exclude_unset=True).items():
        if ch not in VALID_CHANNELS:
            raise HTTPException(400, f"کانال نامعتبر: {ch}")
        if urgency not in VALID_URGENCY:
            raise HTTPException(400, f"سطح اهمیت نامعتبر: {urgency}")
        prefs[ch] = urgency
    user.notification_prefs = prefs
    db.commit()
    return {"ok": True, "preferences": prefs}
