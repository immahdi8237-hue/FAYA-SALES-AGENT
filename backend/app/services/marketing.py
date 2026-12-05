"""Marketing content service — produce, gate and schedule Persian marketing content.

Mirrors the sales-proposal discipline: content is generated (local engine by default, AI when a
healthy provider is configured), passed through a quality gate, and held at a human-approval gate.
Nothing is scheduled or published without explicit approval, and the agent never fabricates claims.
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
    MarketingChannel,
)

log = logging.getLogger("faya.marketing")

# Marketing tasks the AI provider layer may be given a model for; falls back to local engine.
AI_CONTENT_TASK = "marketing"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def active_channels(db: Session) -> list[MarketingChannel]:
    return db.scalars(select(MarketingChannel).where(MarketingChannel.is_enabled.is_(True))).all()


def campaign_channels(db: Session, campaign: Campaign) -> list[MarketingChannel]:
    keys = campaign.channels or []
    if not keys:
        return active_channels(db)
    return db.scalars(select(MarketingChannel).where(MarketingChannel.key.in_(keys))).all()


def produced_count(db: Session, campaign_id: int | None) -> int:
    if not campaign_id:
        return 0
    return db.scalar(select(func.count()).select_from(ContentPiece).where(
        ContentPiece.campaign_id == campaign_id)) or 0


async def _ai_piece(db: Session, context: dict, campaign: Campaign, channel_key: str,
                    angle: str) -> dict | None:
    """Best-effort AI content draft; returns None so caller falls back to the local engine."""
    from app.ai.engine_mode import should_use_local
    from app.ai.prompts import MARKETING_SYSTEM, MARKETING_USER
    from app.ai.providers import AIError, AIHub

    if should_use_local(db):
        return None
    try:
        hub = AIHub(db)
        user = MARKETING_USER.format(
            company_profile=context.get("company_description", ""),
            services="، ".join(context.get("services", [])[:40]),
            portfolio="(بدون نمونه‌کار تأییدشده)" if not context.get("has_case") else "(نمونه‌کار تأییدشده موجود است — فقط با ذکر منبع)",
            pricing_policy="(بدون سیاست قیمت‌گذاری — قیمت نده)",
            campaign_name=campaign.name, objective=campaign.objective,
            theme=campaign.theme or "-", campaign_services="، ".join(context.get("campaign_services", [])[:10]) or "-",
            audience=str(context.get("audience") or campaign.audience or "-"),
            channel_key=channel_key, kind="social_post", angle=angle,
            identity=context.get("signature", "تیم فایاتک"),
        )
        resp = await hub.complete(AI_CONTENT_TASK, MARKETING_SYSTEM, user,
                                  agent="marketing_writer", expect_json=True)
        data = resp.json()
        if not data or not str(data.get("body", "")).strip():
            return None
        return {
            "kind": str(data.get("kind", "social_post")),
            "title": str(data.get("title", "")),
            "body": str(data.get("body", "")),
            "hashtags": [str(h) for h in (data.get("hashtags") or [])][:8],
            "cta": str(data.get("cta", "")),
            "angle": str(data.get("angle", angle)),
            "engine": "ai",
            "model": resp.model,
        }
    except Exception as exc:  # any AI failure -> honest local fallback, never a fabricated claim
        log.info("AI content unavailable (%s); using local engine", exc)
        return None


def generate_for_campaign(db: Session, campaign: Campaign, *, channel_keys: list[str] | None = None,
                          count: int = 1, record_activity: bool = True) -> list[ContentPiece]:
    """Generate `count` marketing pieces per channel for a campaign. Returns created pieces."""
    from app.ai import marketing_engine as me
    from app.services import marketing_learning

    context = me.build_campaign_context(db, campaign)
    context["audience"] = campaign.audience or {}
    channels = campaign_channels(db, campaign)
    if channel_keys:
        channels = [c for c in channels if c.key in channel_keys]
    if not channels:
        log.warning("no marketing channel resolved for campaign %s", campaign.id)
        return []

    created: list[ContentPiece] = []
    produced = produced_count(db, campaign.id)
    boost = marketing_learning.best_angle(db, campaign.id)
    for channel in channels:
        for _ in range(max(1, count)):
            angle = me.next_angle(campaign.id, produced, context.get("has_case", False), boost=boost)
            piece = _make_piece(db, campaign, channel, context, angle, produced, record_activity)
            created.append(piece)
            produced += 1
    return created


def _make_piece(db: Session, campaign: Campaign, channel: MarketingChannel, context: dict,
                angle: str, produced: int, record_activity: bool) -> ContentPiece:
    from app.ai import marketing_engine as me

    draft = me.generate_piece(context, channel.key, angle, produced)
    validation = me.validate_content_local(draft["title"], draft["body"], draft["hashtags"], channel.key)
    piece = ContentPiece(
        campaign_id=campaign.id,
        channel_key=channel.key,
        kind=draft["kind"],
        title=draft["title"],
        body=draft["body"],
        hashtags=draft["hashtags"],
        cta=draft["cta"],
        angle=draft["angle"],
        engine=draft["engine"],
        model=draft.get("model", "local-rules/rules-v1"),
        validation=validation,
        source_insight={"campaign": campaign.name, "services": context.get("campaign_services", [])[:6],
                        "objective": campaign.objective},
        # content that clears quality goes to the human-approval gate; failures stay draft for editing
        status="awaiting_approval" if validation["passed"] else "draft",
    )
    db.add(piece)
    db.flush()
    if record_activity:
        db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_generated",
                           detail={"campaign_id": campaign.id, "channel": channel.key,
                                   "angle": angle, "engine": piece.engine,
                                   "passed": validation["passed"]}))
    db.commit()
    db.refresh(piece)
    return piece


async def generate_for_campaign_ai(db: Session, campaign: Campaign, *, channel_keys: list[str] | None = None,
                                   count: int = 1) -> list[ContentPiece]:
    """Async variant that tries AI first (per engine mode) then falls back to local per piece."""
    from app.ai import marketing_engine as me
    from app.services import marketing_learning

    context = me.build_campaign_context(db, campaign)
    context["audience"] = campaign.audience or {}
    channels = campaign_channels(db, campaign)
    if channel_keys:
        channels = [c for c in channels if c.key in channel_keys]
    created: list[ContentPiece] = []
    produced = produced_count(db, campaign.id)
    boost = marketing_learning.best_angle(db, campaign.id)
    for channel in channels:
        for _ in range(max(1, count)):
            angle = me.next_angle(campaign.id, produced, context.get("has_case", False), boost=boost)
            ai = await _ai_piece(db, context, campaign, channel.key, angle)
            if ai is None:
                created.append(_make_piece(db, campaign, channel, context, angle, produced, True))
            else:
                created.append(_persist_ai_piece(db, campaign, channel, context, ai))
            produced += 1
    return created


def _persist_ai_piece(db: Session, campaign: Campaign, channel: MarketingChannel,
                      context: dict, draft: dict) -> ContentPiece:
    from app.ai import marketing_engine as me

    validation = me.validate_content_local(draft["title"], draft["body"], draft["hashtags"], channel.key)
    piece = ContentPiece(
        campaign_id=campaign.id, channel_key=channel.key, kind=draft["kind"],
        title=draft["title"], body=draft["body"], hashtags=draft["hashtags"], cta=draft["cta"],
        angle=draft["angle"], engine="ai", model=draft.get("model", ""), validation=validation,
        source_insight={"campaign": campaign.name, "objective": campaign.objective, "ai": True},
        status="awaiting_approval" if validation["passed"] else "draft",
    )
    db.add(piece)
    db.flush()
    db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_generated",
                       detail={"channel": channel.key, "engine": "ai", "passed": validation["passed"]}))
    db.commit()
    db.refresh(piece)
    return piece


# --------------------------------------------------------------------------- approval gate
def approve_content(db: Session, piece: ContentPiece, user) -> ContentPiece:
    from app.ai import marketing_engine as me

    validation = me.validate_content_local(piece.title, piece.body, piece.hashtags or [], piece.channel_key)
    piece.validation = validation
    if not validation["passed"]:
        piece.status = "draft"  # cannot approve content that fails the gate
        db.commit()
        return piece
    piece.status = "approved"
    piece.approved_by = user.id if user else None
    piece.approved_at = _utcnow()
    db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_approved",
                       detail={"by": getattr(user, "username", "system")}))
    db.commit()
    db.refresh(piece)
    return piece


def reject_content(db: Session, piece: ContentPiece, user, reason: str = "") -> ContentPiece:
    piece.status = "rejected"
    piece.reject_reason = reason
    db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_rejected",
                       detail={"by": getattr(user, "username", "system"), "reason": reason}))
    db.commit()
    return piece


def schedule_content(db: Session, piece: ContentPiece, when: datetime, channel_key: str | None = None) -> ContentPiece:
    """Approve-then-schedule. Publishing still honours the channel verification gate."""
    if piece.status not in ("approved", "scheduled"):
        raise ValueError("فقط محتوای تأییدشده قابل زمان‌بندی است")
    if channel_key:
        piece.channel_key = channel_key
    piece.scheduled_at = when
    piece.status = "scheduled"
    db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_scheduled",
                       detail={"when": when.isoformat(), "channel": piece.channel_key}))
    db.commit()
    db.refresh(piece)
    return piece
