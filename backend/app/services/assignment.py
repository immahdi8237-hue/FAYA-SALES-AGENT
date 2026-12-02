"""Human handoff & team assignment (spec §15): manual and rule-based automatic assignment.

Rules: match employee expertise to the opportunity's service category, then pick the
least-loaded active user. Every assignment is recorded and notified.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ActivityLog, Assignment, Opportunity, User

CATEGORY_ROLE_MAP = {
    "software": ["employee", "sales_manager"],
    "design": ["employee"],
    "ai": ["technical_reviewer", "employee"],
    "digital": ["sales_manager", "employee"],
    "infra": ["technical_reviewer"],
    "education": ["employee"],
}


def _workload(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count(Assignment.id))
                     .where(Assignment.user_id == user_id,
                            Assignment.released_at.is_(None))) or 0


def auto_assign(db: Session, opp: Opportunity | None) -> User | None:
    """Rule-based assignment. Returns the chosen user or None when no rule matches."""
    if opp is None:
        return None
    if opp.owner_id:
        return db.get(User, opp.owner_id)
    analysis = None
    if opp.id:
        from app.db.models import OpportunityAnalysis
        analysis = db.scalar(select(OpportunityAnalysis)
                             .where(OpportunityAnalysis.opportunity_id == opp.id)
                             .order_by(OpportunityAnalysis.id.desc()).limit(1))
    candidates: list[User] = []
    category = (opp.category or "").lower()
    matched_service = None
    if analysis and analysis.matched_services:
        matched_service = str(analysis.matched_services[0])
    # expertise match on service category or matched service name
    users = db.scalars(select(User).where(User.is_active.is_(True),
                                          User.role != "readonly")).all()
    for u in users:
        expertise = [str(e).lower() for e in (u.expertise or [])]
        if not expertise:
            continue
        if any(category and category in e for e in expertise):
            candidates.append(u)
        elif matched_service and any(matched_service.lower() in e or e in matched_service.lower() for e in expertise):
            candidates.append(u)
    if not candidates:
        # fall back to least-loaded sales manager / employee
        users = [u for u in users if u.role in CATEGORY_ROLE_MAP.get("software", ["employee"])]
        candidates = users
    if not candidates:
        return None
    best = min(candidates, key=lambda u: _workload(db, u.id))
    assign(db, "opportunity", opp.id, best, rule="workload")
    opp.owner_id = best.id
    db.commit()
    return best


def assign(db: Session, entity_type: str, entity_id: int, user: User,
           rule: str = "manual", note: str = "") -> Assignment:
    a = Assignment(entity_type=entity_type, entity_id=entity_id, user_id=user.id,
                   rule=rule, note=note)
    db.add(a)
    db.add(ActivityLog(entity_type=entity_type, entity_id=entity_id, action="assigned",
                       detail={"user_id": user.id, "user": user.username, "rule": rule}))
    db.commit()
    from app.services.notifications import notify_user
    title = "فرصت جدید به شما اختصاص یافت" if entity_type == "opportunity" else "مکالمه به شما اختصاص یافت"
    link = f"/{entity_type}s/{entity_id}"
    notify_user(db, user, "urgent_task", title, note or title, link=link)
    db.refresh(a)
    return a


def release(db: Session, assignment_id: int) -> None:
    a = db.get(Assignment, assignment_id)
    if a:
        a.released_at = datetime.now(timezone.utc)
        db.commit()
