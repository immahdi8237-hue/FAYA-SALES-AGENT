"""Customer conversation service (spec §14-15): reply monitoring, intent processing,
policy-gated auto responses, escalation, assignment, and human takeover.

Invariant: when conversation.human_takeover is True, the AI never sends anything.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import ConnectorError
from app.connectors.registry import get_connector
from app.db.models import (
    ActivityLog,
    ConnectedAccount,
    Conversation,
    Escalation,
    Message,
    Opportunity,
    Proposal,
    Source,
    User,
)

log = logging.getLogger("faya.conversations")


def get_or_create_conversation(db: Session, source: Source, external_ref: str,
                               opp: Opportunity | None = None, customer_name: str = "") -> Conversation:
    conv = db.scalar(select(Conversation)
                     .where(Conversation.source_id == source.id,
                            Conversation.external_ref == external_ref).limit(1))
    if conv:
        return conv
    account = db.scalar(select(ConnectedAccount)
                        .where(ConnectedAccount.source_id == source.id,
                               ConnectedAccount.status == "active").limit(1))
    conv = Conversation(source_id=source.id, external_ref=external_ref,
                        opportunity_id=opp.id if opp else None,
                        account_id=account.id if account else None)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


async def check_conversations(db: Session, source: Source) -> dict:
    """Pull replies from a source that supports read_replies and process new inbound messages."""
    summary = {"source": source.key, "new_messages": 0, "auto_replies": 0,
               "escalations": 0, "errors": []}
    verified = (source.verified_capabilities or {}).get("read_replies")
    if not source.is_enabled:
        summary["errors"].append("منبع غیرفعال است")
        return summary
    account = db.scalar(select(ConnectedAccount)
                        .where(ConnectedAccount.source_id == source.id,
                               ConnectedAccount.status == "active").limit(1))
    try:
        connector = get_connector(source, account)
        snapshots = await connector.read_conversations()
    except ConnectorError as exc:
        summary["errors"].append(str(exc))
        return summary
    except Exception as exc:
        log.exception("conversation check failed for %s", source.key)
        summary["errors"].append(f"{type(exc).__name__}: {exc}")
        return summary

    for snap in snapshots:
        conv = get_or_create_conversation(db, source, snap.external_ref)
        for m in snap.messages:
            if not m.get("inbound"):
                continue
            exists = db.scalar(select(Message).where(
                Message.conversation_id == conv.id,
                Message.external_ref == str(m.get("external_ref", "")),
                Message.external_ref != "").limit(1)) if m.get("external_ref") else None
            if exists:
                continue
            msg = Message(conversation_id=conv.id, direction="inbound",
                          author_label=snap.customer_name or m.get("author", "customer"),
                          content=str(m.get("content", "")),
                          external_ref=str(m.get("external_ref", "")),
                          sent_at=_parse(m.get("sent_at")), status="new")
            db.add(msg)
            conv.last_message_at = msg.sent_at or datetime.now(timezone.utc)
            db.commit()
            db.refresh(msg)
            summary["new_messages"] += 1
            outcome = await process_inbound(db, conv, msg)
            if outcome == "auto_reply":
                summary["auto_replies"] += 1
            elif outcome == "escalated":
                summary["escalations"] += 1
    return summary


def _parse(v):
    from app.services.normalization import parse_any_date
    return parse_any_date(v)


async def process_inbound(db: Session, conv: Conversation, msg: Message) -> str:
    """Classify + decide action. Returns auto_reply|escalated|drafted|skipped."""
    from app.ai.agents.conversation import HUMAN_REQUIRED_INTENTS, classify_and_draft
    from app.ai.providers import AIError, AINotConfiguredError
    from app.services.automation import resolve_policy
    from app.services.notifications import notify_role, notify_user

    if conv.human_takeover:
        # human in control — only record the message and notify the owner
        msg.status = "processed"
        db.commit()
        if conv.takeover_by:
            notify_user(db, db.get(User, conv.takeover_by), "customer_reply",
                        "پیام جدید مشتری (تحت کنترل شما)", msg.content[:300],
                        link=f"/conversations/{conv.id}")
        return "skipped"

    opp = db.get(Opportunity, conv.opportunity_id) if conv.opportunity_id else None
    source = db.get(Source, conv.source_id)
    policy = resolve_policy(db, source)
    try:
        verdict = await classify_and_draft(db, conv, msg)
    except (AINotConfiguredError, AIError, ValueError) as exc:
        msg.status = "processed"
        msg.suggested_action = "escalate"
        db.commit()
        escalate(db, conv, msg, reason=f"تحلیل AI ناموفق: {exc}", urgency="normal",
                 suggested_response="")
        return "escalated"

    msg.intent = verdict["intent"]
    msg.intent_confidence = verdict["intent_confidence"]
    msg.suggested_action = verdict["action"]
    msg.status = "processed"
    if verdict.get("pending_questions"):
        conv.pending_questions = verdict["pending_questions"]
    db.commit()

    if opp and verdict["intent"] == "interested" and opp.stage in ("proposal_submitted",):
        opp.stage = "customer_responded"
        db.commit()

    if verdict["action"] == "auto_reply" and policy.conversation_auto_enabled \
            and verdict["intent"] not in HUMAN_REQUIRED_INTENTS \
            and verdict["intent"] in (policy.auto_reply_intents or []) \
            and verdict["draft_reply_fa"]:
        sent = await send_ai_reply(db, conv, verdict["draft_reply_fa"])
        if sent:
            if opp and opp.stage in ("proposal_submitted", "customer_responded"):
                opp.stage = "customer_responded"
                db.commit()
            return "auto_reply"
        # send failed -> escalate instead of dropping
    if verdict["action"] in ("escalate", "human_only"):
        escalate(db, conv, msg, reason=verdict.get("escalation_reason_fa") or
                 f"نیاز به انسان: {verdict['intent_fa']}", urgency=verdict["urgency"],
                 suggested_response=verdict["draft_reply_fa"])
        return "escalated"
    if verdict["draft_reply_fa"]:
        db.add(Message(conversation_id=conv.id, direction="draft_ai",
                       content=verdict["draft_reply_fa"], intent=verdict["intent"], status="new"))
        db.commit()
        return "drafted"
    return "skipped"


async def send_ai_reply(db: Session, conv: Conversation, text: str) -> bool:
    """Send through the connector only when verified; never while a human has taken over."""
    if conv.human_takeover:
        return False
    source = db.get(Source, conv.source_id)
    verified = (source.verified_capabilities or {}).get("send_reply")
    draft = Message(conversation_id=conv.id, direction="outbound_ai", content=text, status="new")
    db.add(draft)
    db.commit()
    if not verified or not source.is_enabled:
        draft.status = "failed"
        draft.suggested_action = "human_only"
        db.commit()
        return False
    account = db.get(ConnectedAccount, conv.account_id) if conv.account_id else None
    try:
        connector = get_connector(source, account)
        result = await connector.send_reply(conv.external_ref, text)
        if result.success:
            draft.status = "sent"
            draft.sent_at = datetime.now(timezone.utc)
            draft.external_ref = result.external_ref
            conv.last_message_at = draft.sent_at
            db.add(ActivityLog(entity_type="conversation", entity_id=conv.id,
                               action="ai_reply_sent", detail={"message_id": draft.id}))
            db.commit()
            return True
        draft.status = "failed"
        db.commit()
        return False
    except Exception as exc:
        log.exception("send_ai_reply failed")
        draft.status = "failed"
        db.commit()
        return False


def escalate(db: Session, conv: Conversation | None, msg: Message | None, reason: str,
             urgency: str, suggested_response: str, opp: Opportunity | None = None) -> Escalation:
    from app.services.assignment import auto_assign
    from app.services.notifications import notify_role, notify_user

    opportunity = opp or (db.get(Opportunity, conv.opportunity_id) if conv and conv.opportunity_id else None)
    payload = {}
    if opportunity:
        payload = {"opportunity_id": opportunity.id, "title": opportunity.title,
                   "score": opportunity.score, "url": opportunity.url, "stage": opportunity.stage}
    if msg:
        payload["latest_message"] = msg.content[:1000]
        payload["intent"] = msg.intent
    esc = Escalation(conversation_id=conv.id if conv else None,
                     opportunity_id=opportunity.id if opportunity else None,
                     reason=reason[:250], reason_fa=reason, urgency=urgency,
                     payload=payload, suggested_response=suggested_response,
                     recommended_action_fa="بررسی پیام مشتری و پاسخ انسانی",
                     status="open")
    db.add(esc)
    db.commit()
    db.refresh(esc)
    assignee = auto_assign(db, opportunity)
    if assignee:
        esc.assigned_to = assignee.id
        db.commit()
        notify_user(db, db.get(User, assignee.id), "negotiation_approval",
                    "ارجاع به شما: " + reason[:80], _escalation_body(esc),
                    link=(f"/conversations/{conv.id}" if conv else f"/opportunities/{opportunity.id if opportunity else ''}"),
                    urgency=urgency)
    else:
        notify_role(db, "sales_manager", "serious_interest",
                    "ارجاع جدید: " + reason[:80], _escalation_body(esc),
                    link=f"/conversations/{conv.id}" if conv else "/opportunities", urgency=urgency)
    return esc


def _escalation_body(esc: Escalation) -> str:
    parts = [esc.reason]
    if esc.payload.get("title"):
        parts.append(f"پروژه: {esc.payload['title']}")
    if esc.payload.get("score") is not None:
        parts.append(f"امتیاز: {esc.payload['score']}")
    if esc.payload.get("latest_message"):
        parts.append(f"آخرین پیام: {esc.payload['latest_message'][:200]}")
    return "\n".join(parts)


def takeover(db: Session, conv: Conversation, user: User) -> None:
    conv.human_takeover = True
    conv.takeover_by = user.id
    conv.takeover_at = datetime.now(timezone.utc)
    conv.ai_enabled = False
    db.add(ActivityLog(entity_type="conversation", entity_id=conv.id, action="human_takeover",
                       detail={"user": user.username}))
    db.commit()


def release_takeover(db: Session, conv: Conversation, user: User) -> None:
    conv.human_takeover = False
    conv.takeover_by = None
    conv.ai_enabled = True
    db.add(ActivityLog(entity_type="conversation", entity_id=conv.id, action="takeover_released",
                       detail={"user": user.username}))
    db.commit()


def send_human_message(db: Session, conv: Conversation, user: User, text: str) -> Message:
    m = Message(conversation_id=conv.id, direction="outbound_human", content=text,
                author_label=user.full_name or user.username, user_id=user.id,
                sent_at=datetime.now(timezone.utc), status="new")
    db.add(m)
    conv.last_message_at = m.sent_at
    db.add(ActivityLog(entity_type="conversation", entity_id=conv.id, action="human_message",
                       detail={"user": user.username}))
    db.commit()
    db.refresh(m)
    return m
