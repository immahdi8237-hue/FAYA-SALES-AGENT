"""Content-idea backlog — turn real demand signals into topics the calendar can consume.

Ideas are harvested from rows that already exist: fresh, non-duplicate opportunities (their title,
category and skill tags) and the include-keywords of active search profiles. Nothing is invented and
nothing is published from here. Turning an idea into content goes through the *same* local engine,
quality gate and human-approval gate as any other draft (produce_from_idea reuses marketing._make_piece),
so an idea can never bypass review or smuggle in an unverified claim. Ideas are deduplicated on
(source, source_ref) so repeated scans are idempotent.
"""
from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    ActivityLog,
    Campaign,
    ContentIdea,
    ContentPiece,
    Keyword,
    MarketingChannel,
    Opportunity,
    SearchProfile,
)

# Stages that mean the opportunity is finished and no longer a useful topic signal.
_CLOSED_STAGES = {"closed_won", "closed_lost", "lost", "won", "archive", "archived"}


def _existing_refs(db: Session, source: str) -> set[str]:
    return set(db.scalars(select(ContentIdea.source_ref).where(ContentIdea.source == source)).all())


def generate_from_sources(db: Session, *, campaign_id: int | None = None,
                          max_opportunities: int = 15, max_keywords: int = 12,
                          within_days: int = 45) -> dict:
    """Scan fresh opportunities + active keywords and add any new ideas (idempotent).

    Returns counts of what was created vs. already present. Existing ideas are left untouched
    (a dismissed idea is not resurrected; a used one stays used).
    """
    from app.services.keyword_engine import load_active_profiles, profile_terms

    created = {"opportunity": 0, "keyword": 0}
    skipped = {"opportunity": 0, "keyword": 0}
    since = None
    try:
        from datetime import datetime
        since = datetime.now(timezone.utc) - timedelta(days=within_days)
    except Exception:  # pragma: no cover
        since = None

    seen_opp = _existing_refs(db, "opportunity")
    opp_stmt = (select(Opportunity)
                .where(Opportunity.is_duplicate.is_(False))
                .order_by(Opportunity.collected_at.desc()))
    if since is not None:
        opp_stmt = opp_stmt.where(Opportunity.collected_at >= since)
    for opp in db.scalars(opp_stmt).all():
        if created["opportunity"] >= max_opportunities:
            break
        ref = str(opp.id)
        if ref in seen_opp:
            skipped["opportunity"] += 1
            continue
        if (opp.stage or "").lower() in _CLOSED_STAGES:
            continue
        title = (opp.title or "").strip()
        if not title:
            continue
        score = opp.score if opp.score is not None else 0.0
        tags = list(dict.fromkeys((opp.skills or []) + (opp.technologies or [])))[:6]
        db.add(ContentIdea(
            title=title[:500], summary=(opp.description_normalized or "")[:600],
            source="opportunity", source_ref=ref, category=opp.category or "",
            campaign_id=campaign_id, priority=int(max(0, min(score, 100))), tags=tags,
        ))
        seen_opp.add(ref)
        created["opportunity"] += 1

    seen_kw = _existing_refs(db, "keyword")
    kw_count = 0
    for profile in load_active_profiles(db):
        if kw_count >= max_keywords:
            break
        includes, _, _ = profile_terms(db, profile)
        for kw in includes:
            if kw_count >= max_keywords:
                break
            text = (kw.text or "").strip()
            if not text or text in seen_kw:
                skipped["keyword"] += 1
                continue
            db.add(ContentIdea(
                title=text[:500], summary=f"کلیدواژهٔ فعال از پروفیل «{profile.name}»",
                source="keyword", source_ref=text, category=profile.service_category or "",
                campaign_id=campaign_id, priority=int(profile.priority or 0),
                tags=[profile.name] if profile.name else [],
            ))
            seen_kw.add(text)
            created["keyword"] += 1
            kw_count += 1

    db.commit()
    return {"created": created, "skipped_existing": skipped, "since_days": within_days}


def list_ideas(db: Session, *, status: str = "", source: str = "", campaign_id: int | None = None,
               limit: int = 100) -> list[ContentIdea]:
    stmt = select(ContentIdea)
    if status:
        stmt = stmt.where(ContentIdea.status == status)
    if source:
        stmt = stmt.where(ContentIdea.source == source)
    if campaign_id is not None:
        stmt = stmt.where(ContentIdea.campaign_id == campaign_id)
    stmt = stmt.order_by(ContentIdea.priority.desc(), ContentIdea.id.desc())
    return list(db.scalars(stmt.limit(min(limit, 250))).all())


def idea_counts(db: Session) -> dict:
    rows = db.execute(select(ContentIdea.status, func.count(ContentIdea.id))
                      .group_by(ContentIdea.status)).all()
    counts = {s: int(c or 0) for s, c in rows}
    return {"new": counts.get("new", 0), "queued": counts.get("queued", 0),
            "used": counts.get("used", 0), "dismissed": counts.get("dismissed", 0),
            "total": sum(counts.values())}


def add_manual(db: Session, title: str, *, summary: str = "", channel_key: str = "",
               category: str = "", campaign_id: int | None = None, priority: int = 0,
               tags: list[str] | None = None) -> ContentIdea:
    """Human-entered idea. A unique source_ref keeps manual ideas from colliding on the dedup key."""
    idea = ContentIdea(title=title.strip()[:500], summary=summary, source="manual",
                       source_ref=uuid.uuid4().hex, channel_key=channel_key, category=category,
                       campaign_id=campaign_id, priority=priority, tags=tags or [])
    db.add(idea)
    db.flush()
    db.add(ActivityLog(entity_type="content_idea", entity_id=idea.id, action="idea_added",
                       detail={"source": "manual", "title": idea.title}))
    db.commit()
    db.refresh(idea)
    return idea


def set_status(db: Session, idea: ContentIdea, status: str, *, user=None) -> ContentIdea:
    if status not in ("new", "queued", "used", "dismissed"):
        raise ValueError("وضعیت ایده نامعتبر است")
    idea.status = status
    db.add(ActivityLog(entity_type="content_idea", entity_id=idea.id, action=f"idea_{status}",
                       detail={"by": getattr(user, "username", "system")}))
    db.commit()
    db.refresh(idea)
    return idea


def produce_from_idea(db: Session, idea: ContentIdea, campaign: Campaign, channel_key: str,
                      *, angle: str | None = None, user=None) -> ContentPiece:
    """Draft a gate-compliant piece themed on this idea. Lands in the approval queue; never auto-published."""
    from app.ai import marketing_engine as me
    from app.services import marketing_learning
    from app.services.marketing import _make_piece, produced_count

    channel = db.scalar(select(MarketingChannel).where(MarketingChannel.key == channel_key))
    if not channel:
        raise ValueError("کانال بازاریابی یافت نشد")

    context = me.build_campaign_context(db, campaign)
    context["audience"] = campaign.audience or {}
    context["theme"] = idea.title or context.get("theme", "")
    if idea.category:
        context["primary_category"] = idea.category

    produced = produced_count(db, campaign.id)
    boost = marketing_learning.best_angle(db, campaign.id)
    if not angle:
        angle = me.next_angle(campaign.id, produced, context.get("has_case", False), boost=boost)

    piece = _make_piece(db, campaign, channel, context, angle, produced, record_activity=False)
    insight = dict(piece.source_insight or {})
    insight.update({"idea_id": idea.id, "idea_source": idea.source,
                    "idea_ref": idea.source_ref, "idea_title": idea.title})
    piece.source_insight = insight
    idea.status = "used"
    db.add(ActivityLog(entity_type="content_idea", entity_id=idea.id, action="idea_produced",
                       detail={"piece_id": piece.id, "channel": channel_key,
                               "by": getattr(user, "username", "system")}))
    db.add(ActivityLog(entity_type="content", entity_id=piece.id, action="content_generated",
                       detail={"idea_id": idea.id, "channel": channel_key, "angle": angle,
                               "engine": piece.engine, "passed": (piece.validation or {}).get("passed")}))
    db.commit()
    db.refresh(piece)
    return piece


# ------------------------------------------------------------------ demand-weighted scoring
def _keyword_demand(db: Session, text: str) -> int:
    """How many *active* search profiles currently seek this term as an include keyword."""
    if not text:
        return 0
    return int(db.scalar(
        select(func.count(func.distinct(SearchProfile.id)))
        .select_from(Keyword)
        .join(SearchProfile, Keyword.search_profile_id == SearchProfile.id)
        .where(SearchProfile.is_active.is_(True), Keyword.kind == "include", Keyword.text == text)
    ) or 0)


def _opportunity_priority(db: Session, ref: str) -> int | None:
    """Re-score an idea from its origin opportunity: real score + budget signal + recency."""
    if not (ref or "").isdigit():
        return None
    opp = db.get(Opportunity, int(ref))
    if not opp:
        return None
    base = int(max(0, min(opp.score if opp.score is not None else 0.0, 100)))
    if opp.budget_min or opp.budget_max:
        base += 8
    collected = opp.collected_at
    if collected is not None:
        age = (datetime.now(timezone.utc) - (collected if collected.tzinfo else
               collected.replace(tzinfo=timezone.utc))).days
        if age <= 14:
            base += 15
        elif age <= 30:
            base += 10
        elif age <= 45:
            base += 5
    return int(max(0, min(base, 100)))


def score_backlog(db: Session, *, campaign_id: int | None = None, sources: tuple[str, ...] =
                  ("opportunity", "keyword")) -> dict:
    """Recompute idea priority from real demand signals. Never touches manual ideas, and never
    changes an idea into content — scoring is a backlog ordering, not production or publishing."""
    updated = {"opportunity": 0, "keyword": 0}
    stmt = select(ContentIdea).where(ContentIdea.source.in_(sources),
                                     ContentIdea.status.in_(["new", "queued"]))
    if campaign_id is not None:
        stmt = stmt.where(ContentIdea.campaign_id == campaign_id)
    for idea in db.scalars(stmt).all():
        if idea.source == "keyword":
            idea.priority = int(max(0, min(10 + _keyword_demand(db, idea.source_ref) * 15, 100)))
            updated["keyword"] += 1
        elif idea.source == "opportunity":
            p = _opportunity_priority(db, idea.source_ref)
            if p is not None:
                idea.priority = p
                updated["opportunity"] += 1
    db.commit()
    return {"updated": updated}


def auto_queue_top(db: Session, *, n: int = 5, campaign_id: int | None = None) -> dict:
    """Promote the top-`n` highest-priority NEW ideas to queued. Ordering the backlog only — it does
    not produce content (that still needs a human to convert an idea through the approval gate)."""
    stmt = select(ContentIdea).where(ContentIdea.status == "new")
    if campaign_id is not None:
        stmt = stmt.where(ContentIdea.campaign_id == campaign_id)
    ideas = db.scalars(stmt.order_by(ContentIdea.priority.desc(), ContentIdea.id.asc())
                       .limit(max(1, min(n, 50)))).all()
    queued = []
    for idea in ideas:
        idea.status = "queued"
        db.add(ActivityLog(entity_type="content_idea", entity_id=idea.id, action="idea_auto_queued",
                           detail={"priority": idea.priority, "source": idea.source}))
        queued.append(idea.id)
    db.commit()
    return {"queued": queued, "count": len(queued)}
