"""Project delivery spine: turn won opportunities into projects that carry the agreed scope from
sale to delivery. This is the backbone the future coding-agent (MCP) dispatch will hang off; today
delivery_mode stays "manual" so nothing reaches a real client without a human gate.

RBAC: read needs `projects:read`; create/update/advance need `projects:write`; archive needs admin.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession, audit, has_permission, require_admin
from app.db.models import AgentTask, Customer, Invoice, Opportunity, Payment, Proposal, Project, User
from app.services.notifications import notify_role

router = APIRouter(prefix="/projects", tags=["projects"])

# forward order for the status pipeline; on_hold/archived are off the happy path
ADVANCE_ORDER = ["intake", "briefing", "in_delivery", "in_review", "delivered"]


class Deliverable(BaseModel):
    title: str
    note: str = ""


class Milestone(BaseModel):
    title: str
    due: str = ""
    status: str = "pending"  # pending|done


class ProjectIn(BaseModel):
    title: str
    summary: str = ""
    customer_id: int | None = None
    opportunity_id: int | None = None
    proposal_id: int | None = None
    price: float | None = None
    currency: str = "IRR"
    deliverables: list[Deliverable] = []
    milestones: list[Milestone] = []
    owner_id: int | None = None
    notes: str = ""


class ProjectFromOpportunityIn(BaseModel):
    opportunity_id: int
    title: str | None = None
    summary: str | None = None
    price: float | None = None
    owner_id: int | None = None
    deliverables: list[Deliverable] | None = None
    milestones: list[Milestone] | None = None
    notes: str = ""


class ProjectUpdate(BaseModel):
    title: str | None = None
    summary: str | None = None
    customer_id: int | None = None
    price: float | None = None
    currency: str | None = None
    deliverables: list[Deliverable] | None = None
    milestones: list[Milestone] | None = None
    owner_id: int | None = None
    notes: str | None = None


class AdvanceIn(BaseModel):
    to: str | None = None  # next stage by default; or an explicit target status


class DeliverIn(BaseModel):
    message: str = ""
    agent_task_id: int | None = None


def _require_read(user: User) -> None:
    if not has_permission(user, "projects:read"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _require_write(user: User) -> None:
    if not has_permission(user, "projects:write"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _summary_out(db, p: Project) -> dict:
    owner = db.get(User, p.owner_id) if p.owner_id else None
    return {
        "id": p.id, "code": p.code, "title": p.title, "status": p.status,
        "delivery_mode": p.delivery_mode, "currency": p.currency, "price": p.price,
        "deliverable_count": len(p.deliverables or []),
        "milestone_count": len(p.milestones or []),
        "milestones_done": sum(1 for m in (p.milestones or []) if m.get("status") == "done"),
        "owner": {"id": owner.id, "name": owner.full_name or owner.username} if owner else None,
        "opportunity_id": p.opportunity_id,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _money(db, p: Project) -> dict:
    """Invoiced vs actually received for one project. Cancelled invoices do not count as revenue."""
    rows = db.execute(
        select(Invoice.status, func.sum(Invoice.amount)).where(Invoice.project_id == p.id)
        .group_by(Invoice.status)
    ).all()
    invoiced = sum((amt or 0) for st, amt in rows if st != "cancelled")
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0.0))
        .select_from(Invoice)
        .join(Payment, Payment.invoice_id == Invoice.id)
        .where(Invoice.project_id == p.id, Invoice.status != "cancelled")
    ) or 0.0
    return {
        "invoiced_total": invoiced,
        "paid_total": paid,
        "outstanding_total": max(invoiced - paid, 0.0),
        "invoice_count": db.scalar(select(func.count(Invoice.id)).where(
            Invoice.project_id == p.id, Invoice.status != "cancelled")) or 0,
    }


def _full_out(db, p: Project) -> dict:
    owner = db.get(User, p.owner_id) if p.owner_id else None
    customer = db.get(Customer, p.customer_id) if p.customer_id else None
    return {
        "id": p.id, "code": p.code, "title": p.title, "summary": p.summary,
        "status": p.status, "delivery_mode": p.delivery_mode,
        "price": p.price, "currency": p.currency,
        "deliverables": p.deliverables or [], "milestones": p.milestones or [],
        "deliverable_count": len(p.deliverables or []),
        "milestone_count": len(p.milestones or []),
        "milestones_done": sum(1 for m in (p.milestones or []) if m.get("status") == "done"),
        "notes": p.notes,
        "opportunity_id": p.opportunity_id, "proposal_id": p.proposal_id,
        "customer_id": p.customer_id,
        "customer_name": (customer.name if customer else ""),
        "owner": {"id": owner.id, "name": owner.full_name or owner.username} if owner else None,
        "delivered_at": p.delivered_at.isoformat() if p.delivered_at else None,
        "delivery_note": p.delivery_note,
        "delivery_task_id": p.delivery_task_id,
        "completed_task_count": db.scalar(
            select(func.count(AgentTask.id)).where(
                AgentTask.project_id == p.id, AgentTask.status == "completed")
        ) or 0,
        **_money(db, p),
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _next_code(db) -> str:
    n = db.scalar(select(func.count(Project.id))) or 0
    return f"PRJ-{n + 1:04d}"


@router.get("")
def list_projects(db: DbSession, user: CurrentUser, status: str | None = None):
    _require_read(user)
    q = select(Project).order_by(Project.id.desc())
    if status:
        q = q.where(Project.status == status)
    return [_summary_out(db, p) for p in db.scalars(q).all()]


@router.get("/{project_id}")
def get_project(project_id: int, db: DbSession, user: CurrentUser):
    _require_read(user)
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "پروژه یافت نشد")
    return _full_out(db, p)


@router.post("", status_code=201)
def create_project(body: ProjectIn, db: DbSession, user: CurrentUser):
    _require_write(user)
    if not body.title.strip():
        raise HTTPException(422, "عنوان پروژه الزامی است")
    p = Project(
        code=_next_code(db), title=body.title.strip(), summary=body.summary,
        customer_id=body.customer_id, opportunity_id=body.opportunity_id, proposal_id=body.proposal_id,
        price=body.price, currency=body.currency,
        deliverables=[d.model_dump() for d in body.deliverables],
        milestones=[m.model_dump() for m in body.milestones],
        owner_id=body.owner_id or user.id, notes=body.notes, status="intake",
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, user, "project_created", "project", p.id, {"code": p.code, "title": p.title})
    return _full_out(db, p)


@router.post("/from-opportunity", status_code=201)
def create_from_opportunity(body: ProjectFromOpportunityIn, db: DbSession, user: CurrentUser):
    """Instantiate a project from an opportunity, defaulting title/scope/price from the opportunity
    and its most advanced proposal. Does not require the stage to be 'won' (a manager may prep early),
    but records the opportunity stage so the UI can flag un-won deals."""
    _require_write(user)
    opp = db.get(Opportunity, body.opportunity_id)
    if not opp:
        raise HTTPException(404, "فرصت یافت نشد")
    if db.scalar(select(Project).where(Project.opportunity_id == opp.id).limit(1)):
        raise HTTPException(409, "برای این فرصت از قبل پروژه‌ای ساخته شده است")

    proposal = db.scalar(
        select(Proposal).where(Proposal.opportunity_id == opp.id)
        .order_by(Proposal.id.desc()).limit(1)
    )
    summary = body.summary if body.summary is not None else (proposal.content if proposal else "")
    title = body.title.strip() if body.title else opp.title
    price = body.price if body.price is not None else opp.budget_max

    p = Project(
        code=_next_code(db), title=title or "پروژه بدون عنوان", summary=summary,
        opportunity_id=opp.id, proposal_id=proposal.id if proposal else None,
        customer_id=opp.customer_id, price=price, currency=opp.currency or "IRR",
        deliverables=[d.model_dump() for d in (body.deliverables or [])],
        milestones=[m.model_dump() for m in (body.milestones or [])],
        owner_id=body.owner_id or user.id, notes=body.notes, status="intake",
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    audit(db, user, "project_created", "project", p.id,
          {"code": p.code, "opportunity_id": opp.id, "stage": opp.stage})
    return _full_out(db, p)


@router.patch("/{project_id}")
def update_project(project_id: int, body: ProjectUpdate, db: DbSession, user: CurrentUser):
    _require_write(user)
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "پروژه یافت نشد")
    data = body.model_dump(exclude_unset=True)
    if "deliverables" in data and data["deliverables"] is not None:
        data["deliverables"] = [d if isinstance(d, dict) else d for d in data["deliverables"]]
    for field, value in data.items():
        setattr(p, field, value)
    db.commit()
    audit(db, user, "project_updated", "project", p.id, {"fields": list(data.keys())})
    return _full_out(db, p)


@router.post("/{project_id}/advance")
def advance_project(project_id: int, body: AdvanceIn, db: DbSession, user: CurrentUser):
    """Move a project along the delivery pipeline. Defaults to the next stage; an explicit target is
    allowed for on_hold/archived. `delivered` is terminal on the happy path."""
    _require_write(user)
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "پروژه یافت نشد")
    if body.to:
        allowed = set(ADVANCE_ORDER + ["on_hold", "archived"])
        if body.to not in allowed:
            raise HTTPException(422, "وضعیت نامعتبر است")
        target = body.to
    else:
        if p.status not in ADVANCE_ORDER:
            raise HTTPException(409, "این پروژه روی مسیر اصلی پیشرفت نیست؛ وضعیت را مشخص کنید")
        idx = ADVANCE_ORDER.index(p.status)
        if idx >= len(ADVANCE_ORDER) - 1:
            raise HTTPException(409, "پروژه پیش‌تر به آخرین مرحله (تحویل‌شده) رسیده است")
        target = ADVANCE_ORDER[idx + 1]
    prev = p.status
    p.status = target
    db.commit()
    db.refresh(p)
    audit(db, user, "project_advanced", "project", p.id, {"from": prev, "to": target})
    return _full_out(db, p)


@router.post("/{project_id}/deliver")
def deliver_to_client(project_id: int, body: DeliverIn, db: DbSession, user: CurrentUser):
    """Record the human-gated hand-off of finished work to the customer and mark the project delivered.
    The project must already be at the review stage; if an agent task is named it must be completed."""
    _require_write(user)
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "پروژه یافت نشد")
    if p.status == "delivered":
        raise HTTPException(409, "این پروژه پیش‌تر تحویل داده شده است")
    if p.status != "in_review":
        raise HTTPException(409, "فقط پروژه در مرحلهٔ بازبینی قابل تحویل به مشتری است")

    if body.agent_task_id is not None:
        t = db.get(AgentTask, body.agent_task_id)
        if not t or t.project_id != p.id:
            raise HTTPException(404, "تسک مربوط به این پروژه یافت نشد")
        if t.status != "completed":
            raise HTTPException(409, "خروجی این تسک هنوز در بازبینی نهایی نشده است")
        task_id = t.id
    else:
        task_id = db.scalar(
            select(AgentTask.id).where(AgentTask.project_id == p.id, AgentTask.status == "completed")
            .order_by(AgentTask.id.desc()).limit(1)
        )

    p.status = "delivered"
    p.delivered_at = datetime.now(timezone.utc)
    p.delivery_note = body.message.strip()
    p.delivery_task_id = task_id
    db.commit()
    db.refresh(p)
    audit(db, user, "project_delivered", "project", p.id,
          {"code": p.code, "agent_task_id": task_id})
    notify_role(db, "sales_manager", "proposal_submitted",
                "پروژه به مشتری تحویل شد",
                f"«{p.title}» ({p.code}) تحویل نهایی شد.", link="/projects", urgency="normal")
    return _full_out(db, p)


@router.delete("/{project_id}")
def archive_project(project_id: int, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "پروژه یافت نشد")
    p.status = "archived"
    db.commit()
    audit(db, admin, "project_archived", "project", p.id, {"code": p.code})
    return {"ok": True}
