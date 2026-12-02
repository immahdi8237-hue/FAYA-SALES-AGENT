"""Pipeline / CRM service (spec §17): stage transitions with full activity history,
notes, tasks, lost reasons, and outcome learning data."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ActivityLog, Opportunity, PipelineStage, User


def valid_stages(db: Session) -> list[PipelineStage]:
    return list(db.scalars(select(PipelineStage).order_by(PipelineStage.order)).all())


def move_stage(db: Session, opp: Opportunity, new_stage: str, user: User | None,
               note: str = "", lost_reason: str = "") -> Opportunity:
    stages = {s.key: s for s in valid_stages(db)}
    if new_stage not in stages:
        raise ValueError(f"مرحله نامعتبر: {new_stage}")
    old = opp.stage
    opp.stage = new_stage
    if new_stage == "lost":
        opp.lost_reason = lost_reason or "ذکر نشده"
    if new_stage == "won":
        opp.lost_reason = ""
    db.add(ActivityLog(entity_type="opportunity", entity_id=opp.id, action="stage_changed",
                       detail={"from": old, "to": new_stage,
                               "user": user.username if user else "system", "note": note},
                       user_id=user.id if user else None, note=note))
    db.commit()
    db.refresh(opp)
    return opp


def add_note(db: Session, opp: Opportunity, user: User | None, note: str) -> None:
    db.add(ActivityLog(entity_type="opportunity", entity_id=opp.id, action="note",
                       detail={"user": user.username if user else "system"},
                       user_id=user.id if user else None, note=note))
    db.commit()


def activity_history(db: Session, entity_type: str, entity_id: int) -> list[ActivityLog]:
    return list(db.scalars(select(ActivityLog)
                           .where(ActivityLog.entity_type == entity_type,
                                  ActivityLog.entity_id == entity_id)
                           .order_by(ActivityLog.created_at.asc())).all())


def merge_duplicates(db: Session, keep_id: int, merge_ids: list[int]) -> None:
    """Manual duplicate merge: keep one canonical record, link the others, preserve URLs."""
    from app.db.models import OpportunitySource
    from app.services import dedup as dedup_svc

    keep = db.get(Opportunity, keep_id)
    if not keep:
        raise ValueError("فرصت اصلی یافت نشد")
    for mid in merge_ids:
        if mid == keep_id:
            continue
        dup = db.get(Opportunity, mid)
        if not dup or dup.is_duplicate:
            continue
        dedup_svc.link_duplicate(db, keep, dup, "manual_merge")
        db.add(ActivityLog(entity_type="opportunity", entity_id=keep.id, action="manual_merge",
                           detail={"merged_id": mid, "url": dup.url}))
    db.commit()
