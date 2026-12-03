from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.core.deps import CurrentUser, DbSession, audit, has_permission
from app.db.models import (
    LeadScore,
    Opportunity,
    OpportunityAnalysis,
    OpportunitySource,
    OpportunityTask,
    Proposal,
    Source,
    Submission,
    User,
)
from app.services import pipeline as pipeline_svc

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def _opp_out(db, o: Opportunity) -> dict:
    source = db.get(Source, o.source_id)
    owner = db.get(User, o.owner_id) if o.owner_id else None
    proposal = db.scalar(select(Proposal).where(Proposal.opportunity_id == o.id)
                         .order_by(Proposal.id.desc()).limit(1))
    return {
        "id": o.id, "title": o.title, "description_excerpt": (o.description_raw or "")[:300],
        "url": o.url, "source": {"key": source.key if source else "", "name_fa": source.name_fa if source else ""},
        "score": o.score, "priority": o.priority, "stage": o.stage, "is_duplicate": o.is_duplicate,
        "duplicate_of_id": o.duplicate_of_id,
        "budget": {"min": o.budget_min, "max": o.budget_max, "currency": o.currency},
        "category": o.category, "skills": o.skills, "proposal_count": o.proposal_count,
        "published_at": o.published_at.isoformat() if o.published_at else None,
        "collected_at": o.collected_at.isoformat() if o.collected_at else None,
        "match_reason": o.match_reason, "tags": o.tags or [],
        "owner": {"id": owner.id, "name": owner.full_name or owner.username} if owner else None,
        "proposal_status": proposal.status if proposal else None,
        "proposal_id": proposal.id if proposal else None,
    }


@router.get("")
def list_opportunities(
    db: DbSession, user: CurrentUser,
    q: str = "", source: str = "", stage: str = "", priority: str = "",
    min_score: float | None = None, include_duplicates: bool = False,
    include_unmatched: bool = False, owner_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(Opportunity)
    if not include_duplicates:
        stmt = stmt.where(Opportunity.is_duplicate.is_(False))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Opportunity.title.ilike(like), Opportunity.description_normalized.ilike(like)))
    if source:
        stmt = stmt.join(Source, Opportunity.source_id == Source.id).where(Source.key == source)
    if stage:
        stmt = stmt.where(Opportunity.stage == stage)
    if priority:
        stmt = stmt.where(Opportunity.priority == priority)
    if min_score is not None:
        stmt = stmt.where(Opportunity.score >= min_score)
    if owner_id is not None:
        stmt = stmt.where(Opportunity.owner_id == owner_id)
    if not include_unmatched:
        from sqlalchemy import String, cast
        stmt = stmt.where(or_(Opportunity.tags.is_(None),
                              cast(Opportunity.tags, String).not_like('%unmatched%')))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Opportunity.score.desc().nullslast(), Opportunity.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size,
            "items": [_opp_out(db, o) for o in rows]}


@router.get("/{opp_id}")
def opportunity_detail(opp_id: int, db: DbSession, user: CurrentUser):
    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    analyses = db.scalars(select(OpportunityAnalysis)
                          .where(OpportunityAnalysis.opportunity_id == opp_id)
                          .order_by(OpportunityAnalysis.id.desc())).all()
    scores = db.scalars(select(LeadScore).where(LeadScore.opportunity_id == opp_id)
                        .order_by(LeadScore.id.desc())).all()
    proposals = db.scalars(select(Proposal).where(Proposal.opportunity_id == opp_id)
                           .order_by(Proposal.id.desc())).all()
    submissions = db.scalars(select(Submission).where(Submission.opportunity_id == opp_id)
                             .order_by(Submission.id.desc())).all()
    extra_links = db.scalars(select(OpportunitySource).where(OpportunitySource.opportunity_id == opp_id)).all()
    tasks = db.scalars(select(OpportunityTask).where(OpportunityTask.opportunity_id == opp_id)).all()
    activity = pipeline_svc.activity_history(db, "opportunity", opp_id)
    customer = None
    if o.customer_id:
        from app.db.models import Customer
        c = db.get(Customer, o.customer_id)
        customer = {"id": c.id, "name": c.name, "url": c.url} if c else None
    return {
        **_opp_out(db, o),
        "description_raw": o.description_raw,
        "external_ref": o.external_ref,
        "external_status": o.external_status,
        "deadline": o.deadline.isoformat() if o.deadline else None,
        "raw_data_keys": list((o.raw_data or {}).keys()),
        "customer": customer,
        "duplicate_candidates": o.duplicate_candidates or [],
        "extra_source_links": [{"source_id": l.source_id, "url": l.url, "external_ref": l.external_ref,
                                "collected_at": l.collected_at.isoformat() if l.collected_at else None}
                               for l in extra_links],
        "analyses": [_analysis_out(a) for a in analyses],
        "lead_scores": [_score_out(s) for s in scores],
        "proposals": [_proposal_out(p) for p in proposals],
        "submissions": [{"id": s.id, "status": s.status, "mode": s.mode,
                         "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
                         "external_ref": s.external_ref, "result_url": s.result_url,
                         "error_detail": s.error_detail} for s in submissions],
        "tasks": [{"id": t.id, "title": t.title, "due_at": t.due_at.isoformat() if t.due_at else None,
                   "status": t.status} for t in tasks],
        "activity": [{"id": a.id, "action": a.action, "note": a.note, "detail": a.detail,
                      "created_at": a.created_at.isoformat() if a.created_at else None} for a in activity],
    }


def _analysis_out(a: OpportunityAnalysis) -> dict:
    return {
        "id": a.id, "model": a.model, "summary_fa": a.summary_fa, "real_need_fa": a.real_need_fa,
        "business_problem_fa": a.business_problem_fa, "proposed_solution_fa": a.proposed_solution_fa,
        "matched_services": a.matched_services, "technologies": a.technologies,
        "capability_match": a.capability_match, "ambiguities": a.ambiguities, "risks": a.risks,
        "upsell_opportunities": a.upsell_opportunities, "entry_strategy_fa": a.entry_strategy_fa,
        "worth_pursuing": a.worth_pursuing, "confidence": a.confidence, "assumptions": a.assumptions,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _score_out(s: LeadScore) -> dict:
    return {"id": s.id, "total_score": s.total_score, "classification": s.classification,
            "dimensions": s.dimensions, "explanation_fa": s.explanation_fa, "scored_by": s.scored_by,
            "created_at": s.created_at.isoformat() if s.created_at else None}


def _proposal_out(p: Proposal) -> dict:
    return {"id": p.id, "style": p.style, "content": p.content, "status": p.status,
            "char_limit": p.char_limit, "budget_field": p.budget_field,
            "duration_field": p.duration_field,
            "validation_passed": (p.validation or {}).get("passed"),
            "validation_issues": (p.validation or {}).get("hard_issues", []),
            "model": p.model, "created_at": p.created_at.isoformat() if p.created_at else None}


class StageMove(BaseModel):
    stage: str
    note: str = ""
    lost_reason: str = ""


@router.post("/{opp_id}/stage")
def move_stage(opp_id: int, body: StageMove, db: DbSession, user: CurrentUser):
    if not has_permission(user, "pipeline:write"):
        raise HTTPException(403, "دسترسی ندارید")
    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    try:
        o = pipeline_svc.move_stage(db, o, body.stage, user, body.note, body.lost_reason)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit(db, user, "stage_changed", "opportunity", opp_id, {"stage": body.stage})
    return {"id": o.id, "stage": o.stage}


class NoteIn(BaseModel):
    note: str


@router.post("/{opp_id}/notes")
def add_note(opp_id: int, body: NoteIn, db: DbSession, user: CurrentUser):
    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    pipeline_svc.add_note(db, o, user, body.note)
    return {"ok": True}


class TaskIn(BaseModel):
    title: str
    description: str = ""
    due_at: str | None = None


@router.post("/{opp_id}/tasks", status_code=201)
def add_task(opp_id: int, body: TaskIn, db: DbSession, user: CurrentUser):
    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    from app.services.normalization import parse_any_date
    t = OpportunityTask(opportunity_id=opp_id, title=body.title, description=body.description,
                        due_at=parse_any_date(body.due_at), owner_id=user.id)
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id}


class MergeIn(BaseModel):
    keep_id: int
    merge_ids: list[int]


@router.post("/merge")
def merge(body: MergeIn, db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "فقط مدیر یا مدیر فروش")
    pipeline_svc.merge_duplicates(db, body.keep_id, body.merge_ids)
    audit(db, user, "merge_duplicates", "opportunity", body.keep_id, {"merged": body.merge_ids})
    return {"ok": True}


@router.post("/{opp_id}/analyze")
async def run_analysis(opp_id: int, db: DbSession, user: CurrentUser):
    """Manual AI analysis + scoring trigger for one opportunity."""
    from app.ai.agents.analyst import analyze_opportunity
    from app.ai.agents.scorer import score_opportunity
    from app.ai.providers import AIError

    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    try:
        analysis = await analyze_opportunity(db, o)
    except AIError as exc:
        raise HTTPException(503, f"تحلیل AI ناموفق: {exc}")
    score = await score_opportunity(db, o)
    audit(db, user, "manual_analysis", "opportunity", opp_id)
    return {"analysis": _analysis_out(analysis), "score": _score_out(score)}


@router.post("/{opp_id}/generate-proposal")
async def generate_proposal_route(opp_id: int, db: DbSession, user: CurrentUser):
    from app.ai.agents.proposal_writer import generate_proposal, generate_test_proposal
    from app.ai.providers import AIError, AINotConfiguredError

    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    source = db.get(Source, o.source_id)
    if source and source.key == "test_adapter":
        # TEST-ONLY adapter: emit the clearly-labeled test artifact (never a real-looking proposal).
        p = generate_test_proposal(db, o)
    else:
        try:
            p = await generate_proposal(db, o)
        except AINotConfiguredError:
            # Only reachable when engine mode is forced to "ai" with no healthy provider.
            # Real sources must not be given a fabricated AI proposal in that case.
            raise HTTPException(503, "موتور AI انتخاب شده ولی ارائه‌دهنده سالمی در دسترس نیست؛ موتور را روی local/auto بگذارید.")
        except AIError as exc:
            raise HTTPException(503, f"تولید پیشنهاد ناموفق: {exc}")
    audit(db, user, "proposal_generated", "opportunity", opp_id,
          {"proposal_id": p.id, "test_only": p.model == "test-template"})
    return _proposal_out(p)


class ProposalDecision(BaseModel):
    decision: str  # approve | reject
    reason: str = ""
    edited_content: str | None = None


@router.post("/proposals/{proposal_id}/decision")
def proposal_decision(proposal_id: int, body: ProposalDecision, db: DbSession, user: CurrentUser):
    if not has_permission(user, "proposals:approve") and user.role != "admin":
        raise HTTPException(403, "فقط مدیران فروش یا ادمین می‌توانند پیشنهاد را تأیید کنند")
    from datetime import datetime, timezone
    p = db.get(Proposal, proposal_id)
    if not p:
        raise HTTPException(404, "پیشنهاد یافت نشد")
    if body.decision == "approve":
        if not (p.validation or {}).get("passed"):
            raise HTTPException(400, "پیشنهاد اعتبارسنجی کیفیت را نگذرانده است؛ ابتدا متن را اصلاح کنید")
        if body.edited_content is not None:
            p.content = body.edited_content[: p.char_limit or len(body.edited_content)]
        p.status = "approved"
        p.approved_by = user.id
        p.approved_at = datetime.now(timezone.utc)
    elif body.decision == "reject":
        p.status = "rejected"
        p.rejection_reason = body.reason
    else:
        raise HTTPException(400, "تصمیم نامعتبر")
    db.commit()
    audit(db, user, f"proposal_{body.decision}", "proposal", proposal_id)
    return _proposal_out(p)


@router.post("/proposals/{proposal_id}/submit")
async def manual_submit(proposal_id: int, db: DbSession, user: CurrentUser):
    """Mode A manual submission by an authorized employee after approval."""
    if not has_permission(user, "submissions:trigger") and user.role != "admin":
        raise HTTPException(403, "دسترسی ارسال پیشنهاد ندارید")
    from app.services.submission import submit_proposal

    p = db.get(Proposal, proposal_id)
    if not p:
        raise HTTPException(404, "پیشنهاد یافت نشد")
    if p.status != "approved":
        raise HTTPException(400, "پیشنهاد باید ابتدا تأیید شود (Mode A)")
    sub = await submit_proposal(db, p, user, mode="manual")
    audit(db, user, "manual_submission", "proposal", proposal_id, {"submission_id": sub.id})
    return {"id": sub.id, "status": sub.status, "external_ref": sub.external_ref,
            "result_url": sub.result_url, "error_detail": sub.error_detail}
