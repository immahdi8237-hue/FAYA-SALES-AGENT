from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession, audit, require_admin
from app.db.models import Opportunity, PipelineStage, User
from app.services import pipeline as pipeline_svc

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.get("/stages")
def list_stages(db: DbSession, user: CurrentUser):
    return [{"id": s.id, "key": s.key, "name_fa": s.name_fa, "order": s.order,
             "is_won": s.is_won, "is_lost": s.is_lost, "is_system": s.is_system}
            for s in pipeline_svc.valid_stages(db)]


class StageIn(BaseModel):
    name_fa: str
    order: int = 99


@router.post("/stages", status_code=201)
def create_stage(body: StageIn, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    import re
    key = "custom_" + re.sub(r"\W+", "_", body.name_fa)[:24] + f"_{int(__import__('time').time()) % 100000}"
    s = PipelineStage(key=key, name_fa=body.name_fa, order=body.order)
    db.add(s)
    db.commit()
    db.refresh(s)
    audit(db, admin, "stage_created", "pipeline_stage", s.id)
    return {"id": s.id, "key": s.key, "name_fa": s.name_fa}


@router.delete("/stages/{stage_id}")
def delete_stage(stage_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    s = db.get(PipelineStage, stage_id)
    if not s:
        raise HTTPException(404, "مرحله یافت نشد")
    if s.is_system:
        raise HTTPException(400, "مراحل سیستمی قابل حذف نیستند")
    in_use = db.scalar(select(func.count(Opportunity.id)).where(Opportunity.stage == s.key)) or 0
    if in_use:
        raise HTTPException(400, f"{in_use} فرصت در این مرحله قرار دارند؛ ابتدا منتقلشان کنید")
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.get("/board")
def board(db: DbSession, user: CurrentUser):
    """Kanban view: opportunities grouped by stage."""
    stages = pipeline_svc.valid_stages(db)
    opps = db.scalars(select(Opportunity).where(Opportunity.is_duplicate.is_(False),
                                                Opportunity.stage.not_in(["archived"]))
                      .order_by(Opportunity.score.desc().nullslast())).all()
    by_stage: dict[str, list] = {s.key: [] for s in stages}
    for o in opps:
        owner = db.get(User, o.owner_id) if o.owner_id else None
        entry = {"id": o.id, "title": o.title, "score": o.score, "priority": o.priority,
                 "url": o.url,
                 "owner": (owner.full_name or owner.username) if owner else None}
        by_stage.setdefault(o.stage, []).append(entry)
    return [{"key": s.key, "name_fa": s.name_fa, "is_won": s.is_won, "is_lost": s.is_lost,
             "items": by_stage.get(s.key, [])} for s in stages]


@router.get("/assignments")
def my_assignments(db: DbSession, user: CurrentUser):
    opps = db.scalars(select(Opportunity).where(Opportunity.owner_id == user.id,
                                                Opportunity.stage.not_in(["won", "lost", "archived"]))
                      .order_by(Opportunity.score.desc().nullslast())).all()
    return [{"id": o.id, "title": o.title, "score": o.score, "stage": o.stage,
             "follow_up_at": o.follow_up_at.isoformat() if o.follow_up_at else None} for o in opps]


class OwnerIn(BaseModel):
    owner_id: int | None


@router.post("/opportunities/{opp_id}/owner")
def set_owner(opp_id: int, body: OwnerIn, db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "دسترسی محدود")
    o = db.get(Opportunity, opp_id)
    if not o:
        raise HTTPException(404, "فرصت یافت نشد")
    o.owner_id = body.owner_id
    db.commit()
    if body.owner_id:
        target = db.get(User, body.owner_id)
        if target:
            from app.services.assignment import assign
            assign(db, "opportunity", opp_id, target, rule="manual")
    audit(db, user, "owner_set", "opportunity", opp_id, {"owner_id": body.owner_id})
    return {"ok": True}
