"""Sales performance analytics (addendum §4E) and dashboard statistics.

Funnel: Discovery → Qualification → Proposal → Submission → Customer Reply → Negotiation →
Meeting → Won/Lost. Discovered opportunities and submitted proposals are never counted as
won revenue.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Conversation,
    Escalation,
    LeadScore,
    Message,
    Opportunity,
    Proposal,
    Source,
    Submission,
    UsageRecord,
    User,
)

WON_STAGES = ("won",)
LOST_STAGES = ("lost",)
NEGOTIATION_STAGES = ("under_negotiation", "customer_responded")


def _day_start(offset_days: int = 0) -> datetime:
    return (datetime.now(timezone.utc) - timedelta(days=offset_days)).replace(
        hour=0, minute=0, second=0, microsecond=0)


def dashboard_stats(db: Session) -> dict:
    today = _day_start(0)
    total_opps = db.scalar(select(func.count(Opportunity.id)).where(Opportunity.is_duplicate.is_(False))) or 0
    new_today = db.scalar(select(func.count(Opportunity.id))
                          .where(Opportunity.collected_at >= today,
                                 Opportunity.is_duplicate.is_(False))) or 0
    duplicates = db.scalar(select(func.count(Opportunity.id)).where(Opportunity.is_duplicate.is_(True))) or 0
    qualified = db.scalar(select(func.count(Opportunity.id))
                          .where(Opportunity.stage.in_(["qualified", "proposal_preparing", "awaiting_approval",
                                                         "proposal_submitted", "customer_responded",
                                                         "under_negotiation", "meeting_scheduled", "won"]))) or 0
    high_priority = db.scalar(select(func.count(Opportunity.id))
                              .where(Opportunity.priority.in_(["excellent", "high"]),
                                     Opportunity.is_duplicate.is_(False))) or 0
    proposals_total = db.scalar(select(func.count(Proposal.id))) or 0
    proposals_awaiting = db.scalar(select(func.count(Proposal.id))
                                   .where(Proposal.status == "awaiting_approval")) or 0
    submissions_confirmed = db.scalar(select(func.count(Submission.id))
                                      .where(Submission.status == "confirmed")) or 0
    submissions_failed = db.scalar(select(func.count(Submission.id))
                                   .where(Submission.status == "failed")) or 0
    replies_today = db.scalar(select(func.count(Message.id))
                              .where(Message.direction == "inbound", Message.created_at >= today)) or 0
    negotiations = db.scalar(select(func.count(Opportunity.id))
                             .where(Opportunity.stage.in_(NEGOTIATION_STAGES))) or 0
    won = db.scalar(select(func.count(Opportunity.id)).where(Opportunity.stage.in_(WON_STAGES))) or 0
    lost = db.scalar(select(func.count(Opportunity.id)).where(Opportunity.stage.in_(LOST_STAGES))) or 0
    open_escalations = db.scalar(select(func.count(Escalation.id)).where(Escalation.status == "open")) or 0

    # estimated pipeline value — only from opportunities with reliable budget data,
    # in active (non-lost/archived) stages. Explicitly an estimate, not revenue.
    budget_rows = db.execute(
        select(func.coalesce(func.sum(func.coalesce(Opportunity.budget_max, Opportunity.budget_min)), 0))
        .where(Opportunity.budget_min.is_not(None) | Opportunity.budget_max.is_not(None),
               Opportunity.stage.not_in(["lost", "archived", "won"]),
               Opportunity.is_duplicate.is_(False))
    ).scalar() or 0
    won_value = db.execute(
        select(func.coalesce(func.sum(func.coalesce(Opportunity.budget_max, Opportunity.budget_min)), 0))
        .where(Opportunity.stage == "won",
               Opportunity.budget_min.is_not(None) | Opportunity.budget_max.is_not(None))
    ).scalar() or 0

    # AI usage today
    usage_today = db.execute(
        select(func.coalesce(func.sum(UsageRecord.prompt_tokens), 0),
               func.coalesce(func.sum(UsageRecord.completion_tokens), 0),
               func.coalesce(func.sum(UsageRecord.estimated_cost), 0),
               func.count(UsageRecord.id))
        .where(UsageRecord.created_at >= today)
    ).one()

    per_source = db.execute(
        select(Source.key, Source.name_fa, Source.status, Source.last_sync_at, Source.last_error,
               func.count(Opportunity.id))
        .outerjoin(Opportunity, (Opportunity.source_id == Source.id) & (Opportunity.is_duplicate.is_(False)))
        .group_by(Source.id)
    ).all()

    return {
        "total_opportunities": total_opps,
        "new_today": new_today,
        "duplicates": duplicates,
        "qualified_leads": qualified,
        "high_priority": high_priority,
        "proposals_generated": proposals_total,
        "proposals_awaiting_approval": proposals_awaiting,
        "proposals_submitted": submissions_confirmed,
        "submission_failures": submissions_failed,
        "customer_replies_today": replies_today,
        "active_negotiations": negotiations,
        "won_projects": won,
        "lost_projects": lost,
        "open_escalations": open_escalations,
        "estimated_pipeline_value_irr": float(budget_rows),
        "won_value_irr": float(won_value),
        "ai_usage_today": {
            "prompt_tokens": int(usage_today[0] or 0),
            "completion_tokens": int(usage_today[1] or 0),
            "estimated_cost_usd": round(float(usage_today[2] or 0), 4),
            "calls": int(usage_today[3] or 0),
        },
        "connector_health": [
            {"key": k, "name_fa": n, "status": s,
             "last_sync_at": ls.isoformat() if ls else None, "last_error": e or "",
             "opportunities": int(c or 0)}
            for k, n, s, ls, e, c in per_source
        ],
    }


def funnel_report(db: Session, days: int = 90) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    stage_counts = db.execute(
        select(Opportunity.stage, func.count(Opportunity.id))
        .where(Opportunity.collected_at >= since, Opportunity.is_duplicate.is_(False))
        .group_by(Opportunity.stage)
    ).all()
    counts = dict(stage_counts)
    discovered = sum(counts.values())
    qualified = sum(v for k, v in counts.items() if k not in ("newly_discovered", "under_analysis", "archived", "lost"))
    proposals = db.scalar(select(func.count(Proposal.id)).where(Proposal.created_at >= since)) or 0
    submitted = db.scalar(select(func.count(Submission.id))
                          .where(Submission.created_at >= since, Submission.status == "confirmed")) or 0
    replied = db.scalar(select(func.count(func.distinct(Conversation.opportunity_id)))
                        .where(Conversation.created_at >= since)) or 0
    won = counts.get("won", 0)
    lost = counts.get("lost", 0)
    return {
        "days": days,
        "funnel": {
            "discovered": discovered, "qualified": qualified, "proposals_generated": proposals,
            "proposals_submitted": submitted, "customer_replied": replied,
            "negotiation": counts.get("under_negotiation", 0),
            "meeting": counts.get("meeting_scheduled", 0),
            "won": won, "lost": lost,
        },
        "conversion": {
            "discovery_to_qualified_pct": round(qualified / discovered * 100, 1) if discovered else 0,
            "qualified_to_proposal_pct": round(proposals / qualified * 100, 1) if qualified else 0,
            "proposal_to_submission_pct": round(submitted / proposals * 100, 1) if proposals else 0,
            "submission_to_reply_pct": round(replied / submitted * 100, 1) if submitted else 0,
            "reply_to_won_pct": round(won / replied * 100, 1) if replied else 0,
        },
        "stages": counts,
    }


def source_conversion_report(db: Session, days: int = 90) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(
        select(Source.key, Source.name_fa,
               func.count(Opportunity.id).filter(Opportunity.is_duplicate.is_(False)),
               func.count(Opportunity.id).filter(Opportunity.score >= 70),
               func.count(func.distinct(Submission.id)).filter(Submission.status == "confirmed"),
               func.count(Opportunity.id).filter(Opportunity.stage == "won"))
        .outerjoin(Opportunity, (Opportunity.source_id == Source.id) & (Opportunity.collected_at >= since))
        .outerjoin(Proposal, Proposal.opportunity_id == Opportunity.id)
        .outerjoin(Submission, Submission.proposal_id == Proposal.id)
        .group_by(Source.id)
    ).all()
    out = []
    for key, name_fa, discovered, qualified, submitted, won in rows:
        out.append({
            "source": key, "name_fa": name_fa, "discovered": int(discovered or 0),
            "qualified": int(qualified or 0), "submitted": int(submitted or 0), "won": int(won or 0),
            "qualification_rate_pct": round((qualified or 0) / discovered * 100, 1) if discovered else 0,
        })
    return out


def lost_reasons_report(db: Session) -> list[dict]:
    rows = db.execute(
        select(Opportunity.lost_reason, func.count(Opportunity.id))
        .where(Opportunity.stage == "lost", Opportunity.lost_reason != "")
        .group_by(Opportunity.lost_reason)
        .order_by(func.count(Opportunity.id).desc())
    ).all()
    return [{"reason": r, "count": int(c)} for r, c in rows]


def team_performance_report(db: Session, days: int = 90) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    owned = (select(func.count(Opportunity.id))
             .where(Opportunity.owner_id == User.id, Opportunity.created_at >= since)
             .correlate(User).scalar_subquery())
    won = (select(func.count(Opportunity.id))
           .where(Opportunity.owner_id == User.id, Opportunity.stage == "won",
                  Opportunity.created_at >= since)
           .correlate(User).scalar_subquery())
    resolved = (select(func.count(Escalation.id))
                .where(Escalation.assigned_to == User.id, Escalation.status == "resolved",
                       Escalation.created_at >= since)
                .correlate(User).scalar_subquery())
    rows = db.execute(
        select(User.id, User.username, User.full_name, User.role, owned, won, resolved)
        .where(User.is_active.is_(True))
        .order_by(User.id)
    ).all()
    return [{"user_id": uid, "username": u, "full_name": fn, "role": r,
             "owned": int(o or 0), "won": int(w or 0), "escalations_resolved": int(e or 0)}
            for uid, u, fn, r, o, w, e in rows]
