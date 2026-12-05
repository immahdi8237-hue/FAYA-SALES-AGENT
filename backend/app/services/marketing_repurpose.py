"""Content repurposing — adapt one existing piece into channel-appropriate variants.

A single strong, already-written message (e.g. a blog article) is re-fitted to other owned channels:
its body is trimmed to each channel's character budget, the `kind` and hashtags are switched to match
the destination channel, and the origin is recorded. It deliberately reuses the *same* verified text
— it adds no new claims, statistics, prices or case studies — so honesty-by-design is preserved.

Every variant lands at the human-approval gate (awaiting_approval / draft) like any generated piece.
Nothing is auto-approved, scheduled or published here.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ActivityLog, Campaign, ContentPiece, MarketingChannel

log = logging.getLogger("faya.marketing_repurpose")


def _fit(body: str, max_chars: int) -> str:
    if len(body) <= max_chars:
        return body
    return body[:max_chars].rsplit(" ", 1)[0].rstrip() + "…"


def _category_for(db: Session, source: ContentPiece) -> str:
    from app.ai import marketing_engine as me

    if source.campaign_id:
        campaign = db.get(Campaign, source.campaign_id)
        if campaign:
            return me.build_campaign_context(db, campaign).get("primary_category", "software")
    return me._category_for([])


def repurpose_piece(db: Session, source: ContentPiece, target_channels: list[str],
                    *, record_activity: bool = True) -> list[ContentPiece]:
    """Create gate-compliant variants of `source` on each requested channel. Returns new pieces.

    Skips the source's own channel and any target channel that does not exist. Never changes the
    message content beyond channel fitting, and never approves or publishes the result.
    """
    from app.ai import marketing_engine as me

    targets = [k for k in dict.fromkeys(target_channels or []) if k and k != source.channel_key]
    if not targets:
        return []
    channels = db.scalars(select(MarketingChannel).where(MarketingChannel.key.in_(targets))).all()
    by_key = {c.key: c for c in channels}
    category = _category_for(db, source)

    created: list[ContentPiece] = []
    for key in targets:
        channel = by_key.get(key)
        if not channel:
            log.info("repurpose target channel %s not found; skipping", key)
            continue
        spec = me.CHANNEL_SPECS.get(key, me.CHANNEL_SPECS["telegram_channel"])
        body = _fit(source.body, spec["max_chars"])
        hashtags = me._hashtags(key, category)
        validation = me.validate_content_local(source.title, body, hashtags, key)
        piece = ContentPiece(
            campaign_id=source.campaign_id,
            channel_key=key,
            kind=spec["kind"],
            title=source.title,
            body=body,
            hashtags=hashtags,
            cta=source.cta,
            angle=source.angle,
            engine="local-rules",
            model="repurpose-rules-v1",
            validation=validation,
            source_insight={
                "repurposed_from": source.id,
                "origin_channel": source.channel_key,
                "origin_kind": source.kind,
            },
            status="awaiting_approval" if validation["passed"] else "draft",
        )
        db.add(piece)
        db.flush()
        if record_activity:
            db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_repurposed",
                               detail={"from": source.id, "to": key, "passed": validation["passed"]}))
        created.append(piece)
    db.commit()
    for p in created:
        db.refresh(p)
    return created
