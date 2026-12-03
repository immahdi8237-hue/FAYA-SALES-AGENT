"""Customer Conversation Agent (spec §14): intent classification + policy-gated responses.

Autonomy rules are enforced deterministically in the service layer — this agent only produces
the classification and draft. Sensitive intents (price, terms, scope negotiation, contracts)
always escalate to a human regardless of AI output.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import local_engine
from app.ai.engine_mode import should_use_local
from app.ai.prompts import CONVERSATION_SYSTEM, CONVERSATION_USER, FOLLOWUP_SYSTEM, FOLLOWUP_USER
from app.ai.providers import AIError, AIHub
from app.db.models import CompanyProfile, Conversation, Message, Opportunity, Proposal

# Intents that ALWAYS require a human, regardless of policy (spec §14.1).
HUMAN_REQUIRED_INTENTS = {
    "price", "terms_negotiation", "scope_negotiation", "rejected", "meeting", "portfolio",
}

INTENT_LABELS_FA = {
    "interested": "ابراز علاقه",
    "details": "درخواست جزئیات بیشتر",
    "technical": "سوال فنی",
    "price": "سوال درباره قیمت",
    "delivery": "سوال درباره زمان تحویل",
    "meeting": "درخواست جلسه",
    "portfolio": "درخواست نمونه‌کار",
    "scope_negotiation": "مذاکره بر سر دامنه پروژه",
    "terms_negotiation": "مذاکره بر سر شرایط",
    "clarification": "درخواست شفاف‌سازی",
    "rejected": "رد پیشنهاد",
    "revision": "درخواست اصلاح",
    "general": "گفتگوی عمومی",
    "suspicious": "پیام مشکوک/نامرتبط",
}


def build_history(conv: Conversation, messages: list[Message], limit: int = 20) -> str:
    lines = []
    for m in messages[-limit:]:
        who = {"inbound": "مشتری", "outbound_ai": "فایاتک (AI)", "outbound_human": "فایاتک (کارمند)",
               "draft_ai": "پیش‌نویس AI"}.get(m.direction, m.author_label or "?")
        lines.append(f"{who}: {m.content[:500]}")
    return "\n".join(lines) or "(بدون تاریخچه)"


async def classify_and_draft(db: Session, conv: Conversation, message: Message) -> dict:
    profile = db.scalar(select_profile(db))
    opp = db.get(Opportunity, conv.opportunity_id) if conv.opportunity_id else None
    proposal = None
    if opp:
        proposal = db.query(Proposal).filter(Proposal.opportunity_id == opp.id).order_by(Proposal.id.desc()).first()
    history = build_history(conv, list(db.query(Message)
                                       .filter(Message.conversation_id == conv.id, Message.id != message.id)
                                       .order_by(Message.id.asc()).all()))

    if should_use_local(db):
        data = local_engine.classify_intent(message.content)
        provider_name, model_name = "local-rules", "rules-v1"
    else:
        hub = AIHub(db)
        system = CONVERSATION_SYSTEM.format(
            identity=(profile.communication_identity if profile else "") or "تیم فروش فایاتک")
        user = CONVERSATION_USER.format(
            company_profile=(profile.description if profile else "")[:2000],
            title=opp.title if opp else "(نامشخص)",
            proposal=(proposal.content[:1500] if proposal else "(پیشنهادی ثبت نشده)"),
            analysis_summary=(opp.description_normalized[:500] if opp else ""),
            history=history,
            message=message.content[:2000],
        )
        resp = await hub.complete("converse", system, user, agent="conversation_agent", expect_json=True)
        data = resp.json()
        provider_name, model_name = resp.provider, resp.model

    intent = str(data.get("intent", "general"))
    if intent not in INTENT_LABELS_FA:
        intent = "general"
    action = str(data.get("action", "escalate"))
    # deterministic override: sensitive intents always escalate
    if intent in HUMAN_REQUIRED_INTENTS:
        action = "escalate"
    if float(data.get("intent_confidence", 0)) < 0.4:
        action = "escalate"  # low confidence -> human
    return {
        "intent": intent,
        "intent_fa": INTENT_LABELS_FA.get(intent, intent),
        "intent_confidence": float(data.get("intent_confidence", 0.0)),
        "action": action if action in ("auto_reply", "escalate", "human_only", "none") else "escalate",
        "escalation_reason_fa": str(data.get("escalation_reason_fa", "")),
        "urgency": str(data.get("urgency", "normal")),
        "draft_reply_fa": str(data.get("draft_reply_fa", "")),
        "pending_questions": list(data.get("pending_questions", [])),
        "model": f"{provider_name}/{model_name}",
    }


def select_profile(db: Session):
    return select(CompanyProfile).limit(1)


async def draft_followup(db: Session, opp: Opportunity | None, proposal: Proposal | None,
                         attempt_no: int, max_attempts: int, history: str) -> str:
    profile = db.scalar(select(CompanyProfile).limit(1))
    if should_use_local(db):
        return local_engine.followup_text(
            title=opp.title if opp else "(نامشخص)",
            attempt_no=attempt_no, max_attempts=max_attempts,
            identity=(profile.communication_identity if profile else "") or "تیم فروش فایاتک",
        )
    hub = AIHub(db)
    system = FOLLOWUP_SYSTEM.format(identity=(profile.communication_identity if profile else "") or "تیم فروش فایاتک")
    user = FOLLOWUP_USER.format(
        title=opp.title if opp else "(نامشخص)",
        proposal_summary=(proposal.content[:600] if proposal else "(بدون پیشنهاد)"),
        attempt_no=attempt_no, max_attempts=max_attempts,
        history=history[:1500] or "(بدون تاریخچه)",
    )
    try:
        resp = await hub.complete("followup", system, user, agent="followup_agent", expect_json=True)
        text = str(resp.json().get("followup_text", "")).strip()
        if text:
            return text
    except (AIError, ValueError):
        pass
    return ""  # empty means: do not send anything; escalate to human instead
