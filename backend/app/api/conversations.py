from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession, audit
from app.db.models import Conversation, Customer, Escalation, Message, Opportunity, Source, User
from app.services import conversations as conv_svc

router = APIRouter(tags=["conversations"])


def _conv_out(db, c: Conversation) -> dict:
    source = db.get(Source, c.source_id)
    opp = db.get(Opportunity, c.opportunity_id) if c.opportunity_id else None
    assignee = db.get(User, c.assigned_to) if c.assigned_to else None
    last = db.scalar(select(Message).where(Message.conversation_id == c.id)
                     .order_by(Message.id.desc()).limit(1))
    return {
        "id": c.id,
        "source": {"key": source.key if source else "", "name_fa": source.name_fa if source else ""},
        "opportunity": {"id": opp.id, "title": opp.title, "score": opp.score} if opp else None,
        "negotiation_stage": c.negotiation_stage,
        "human_takeover": c.human_takeover,
        "ai_enabled": c.ai_enabled,
        "assigned_to": {"id": assignee.id, "name": assignee.full_name or assignee.username} if assignee else None,
        "last_message": {"direction": last.direction, "content": last.content[:200],
                         "sent_at": last.sent_at.isoformat() if last and last.sent_at else None,
                         "intent": last.intent} if last else None,
        "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
        "pending_questions": c.pending_questions or [],
        "status": c.status,
    }


@router.get("/conversations")
def list_conversations(db: DbSession, user: CurrentUser, takeover: bool | None = None,
                       assigned_to_me: bool = False, page: int = 1, page_size: int = 20):
    stmt = select(Conversation)
    if takeover is not None:
        stmt = stmt.where(Conversation.human_takeover.is_(takeover))
    if assigned_to_me:
        stmt = stmt.where(Conversation.assigned_to == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Conversation.last_message_at.desc().nullslast(),
                                    Conversation.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "items": [_conv_out(db, c) for c in rows]}


@router.get("/conversations/{conv_id}")
def conversation_detail(conv_id: int, db: DbSession, user: CurrentUser):
    c = db.get(Conversation, conv_id)
    if not c:
        raise HTTPException(404, "مکالمه یافت نشد")
    messages = db.scalars(select(Message).where(Message.conversation_id == conv_id)
                          .order_by(Message.id.asc())).all()
    opp = db.get(Opportunity, c.opportunity_id) if c.opportunity_id else None
    escalations = db.scalars(select(Escalation).where(Escalation.conversation_id == conv_id)
                             .order_by(Escalation.id.desc())).all()
    return {
        **_conv_out(db, c),
        "external_ref": c.external_ref,
        "messages": [{
            "id": m.id, "direction": m.direction, "author_label": m.author_label,
            "content": m.content, "intent": m.intent, "intent_confidence": m.intent_confidence,
            "suggested_action": m.suggested_action, "status": m.status,
            "sent_at": m.sent_at.isoformat() if m.sent_at else None,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        } for m in messages],
        "opportunity_context": {
            "id": opp.id, "title": opp.title, "description": opp.description_raw[:1500],
            "url": opp.url, "score": opp.score, "stage": opp.stage,
        } if opp else None,
        "escalations": [{"id": e.id, "reason": e.reason, "urgency": e.urgency, "status": e.status,
                         "suggested_response": e.suggested_response[:500],
                         "created_at": e.created_at.isoformat() if e.created_at else None}
                        for e in escalations],
    }


@router.post("/conversations/{conv_id}/takeover")
def takeover(conv_id: int, db: DbSession, user: CurrentUser):
    c = db.get(Conversation, conv_id)
    if not c:
        raise HTTPException(404, "مکالمه یافت نشد")
    conv_svc.takeover(db, c, user)
    audit(db, user, "takeover", "conversation", conv_id)
    return {"ok": True, "human_takeover": True}


@router.post("/conversations/{conv_id}/release")
def release(conv_id: int, db: DbSession, user: CurrentUser):
    c = db.get(Conversation, conv_id)
    if not c:
        raise HTTPException(404, "مکالمه یافت نشد")
    if c.takeover_by and c.takeover_by != user.id and user.role != "admin":
        raise HTTPException(403, "فقط کاربر کنترل‌کننده یا مدیر می‌تواند کنترل را آزاد کند")
    conv_svc.release_takeover(db, c, user)
    audit(db, user, "takeover_released", "conversation", conv_id)
    return {"ok": True, "human_takeover": False}


class SendIn(BaseModel):
    content: str
    message_id: int | None = None  # optionally send an AI draft as-is


@router.post("/conversations/{conv_id}/messages")
async def send_message(conv_id: int, body: SendIn, db: DbSession, user: CurrentUser):
    """Human message. If an AI draft id is provided and content empty, send the draft text
    as a human-approved message (outbound_human, never impersonating AI review)."""
    c = db.get(Conversation, conv_id)
    if not c:
        raise HTTPException(404, "مکالمه یافت نشد")
    content = body.content.strip()
    if not content and body.message_id:
        draft = db.get(Message, body.message_id)
        if draft and draft.conversation_id == conv_id and draft.direction == "draft_ai":
            content = draft.content
            draft.status = "processed"
    if not content:
        raise HTTPException(400, "متن پیام خالی است")
    m = conv_svc.send_human_message(db, c, user, content)
    audit(db, user, "human_message_sent", "conversation", conv_id, {"message_id": m.id})
    return {"id": m.id, "status": m.status}


@router.post("/conversations/{conv_id}/messages/{message_id}/send-draft")
async def send_draft(conv_id: int, message_id: int, db: DbSession, user: CurrentUser):
    """Send an AI draft through the connector with a human explicitly approving it."""
    c = db.get(Conversation, conv_id)
    if not c:
        raise HTTPException(404, "مکالمه یافت نشد")
    draft = db.get(Message, message_id)
    if not draft or draft.conversation_id != conv_id:
        raise HTTPException(404, "پیام یافت نشد")
    if draft.direction != "draft_ai":
        raise HTTPException(400, "فقط پیش‌نویس AI قابل ارسال است")
    if c.human_takeover:
        # while a human has control, send as their message instead
        m = conv_svc.send_human_message(db, c, user, draft.content)
        draft.status = "processed"
        db.commit()
        return {"sent_as": "human", "id": m.id}
    ok = await conv_svc.send_ai_reply(db, c, draft.content)
    if ok:
        draft.status = "processed"
        db.commit()
    return {"sent_as": "ai" if ok else "failed", "ok": ok}


class AssignIn(BaseModel):
    user_id: int


@router.post("/conversations/{conv_id}/assign")
def assign_conversation(conv_id: int, body: AssignIn, db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "دسترسی محدود")
    c = db.get(Conversation, conv_id)
    if not c:
        raise HTTPException(404, "مکالمه یافت نشد")
    target = db.get(User, body.user_id)
    if not target or not target.is_active:
        raise HTTPException(404, "کاربر یافت نشد")
    c.assigned_to = target.id
    db.commit()
    from app.services.assignment import assign
    assign(db, "conversation", conv_id, target, rule="manual")
    audit(db, user, "conversation_assigned", "conversation", conv_id, {"to": target.username})
    return {"ok": True}


@router.get("/escalations")
def list_escalations(db: DbSession, user: CurrentUser, status: str = "open", limit: int = 50):
    stmt = select(Escalation)
    if status:
        stmt = stmt.where(Escalation.status == status)
    rows = db.scalars(stmt.order_by(Escalation.id.desc()).limit(limit)).all()
    out = []
    for e in rows:
        opp = db.get(Opportunity, e.opportunity_id) if e.opportunity_id else None
        out.append({
            "id": e.id, "reason": e.reason, "reason_fa": e.reason_fa, "urgency": e.urgency,
            "status": e.status, "payload": e.payload,
            "suggested_response": e.suggested_response,
            "recommended_action_fa": e.recommended_action_fa,
            "opportunity": {"id": opp.id, "title": opp.title, "score": opp.score, "url": opp.url} if opp else None,
            "conversation_id": e.conversation_id,
            "assigned_to": e.assigned_to,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        })
    return out


class EscalationResolve(BaseModel):
    status: str = "resolved"  # acknowledged | resolved
    note: str = ""


@router.post("/escalations/{esc_id}")
def resolve_escalation(esc_id: int, body: EscalationResolve, db: DbSession, user: CurrentUser):
    from datetime import datetime, timezone
    e = db.get(Escalation, esc_id)
    if not e:
        raise HTTPException(404, "ارجاع یافت نشد")
    if body.status not in ("acknowledged", "resolved"):
        raise HTTPException(400, "وضعیت نامعتبر")
    e.status = body.status
    e.resolution_note = body.note
    if body.status == "resolved":
        e.resolved_at = datetime.now(timezone.utc)
    if not e.assigned_to:
        e.assigned_to = user.id
    db.commit()
    audit(db, user, f"escalation_{body.status}", "escalation", esc_id)
    return {"ok": True, "status": e.status}
