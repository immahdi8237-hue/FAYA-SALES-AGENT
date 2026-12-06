"""Invoicing and revenue tracking for projects.

Only humans move money: an invoice can be drafted from the agreed project price, but a payment is
recorded by a person (later: a gateway webhook), so the revenue figures this app reports are always
records of real receipts — never assumptions. `overdue` is derived from the due date, not stored, so
it cannot drift out of sync.

RBAC: read needs `projects:read`; create/update/send/record-payment need `projects:write`;
cancelling an invoice needs admin.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import CurrentUser, DbSession, audit, has_permission, require_admin
from app.db.models import Invoice, Payment, Project, User
from app.services.notifications import notify_role

router = APIRouter(prefix="/invoices", tags=["invoices"])

OPEN_STATUSES = ["draft", "sent", "partially_paid"]  # cancelled/paid are settled


class InvoiceIn(BaseModel):
    project_id: int
    title: str = ""
    amount: float | None = None
    currency: str = "IRR"
    due: str = ""          # ISO date, optional
    note: str = ""


class InvoiceUpdate(BaseModel):
    title: str | None = None
    amount: float | None = None
    currency: str | None = None
    due: str | None = None
    note: str | None = None


class PaymentIn(BaseModel):
    amount: float
    method: str = "manual"
    reference: str = ""
    note: str = ""
    paid_at: str = ""      # ISO date, optional; defaults to now


def _require_read(user: User) -> None:
    if not has_permission(user, "projects:read"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _require_write(user: User) -> None:
    if not has_permission(user, "projects:write"):
        raise HTTPException(403, "شما دسترسی لازم را ندارید")


def _parse_date(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        raise HTTPException(422, "تاریخ معتبر نیست؛ قالب ISO انتظار می‌رود")


def _paid(db, invoice_id: int) -> float:
    return db.scalar(select(func.coalesce(func.sum(Payment.amount), 0.0)).where(
        Payment.invoice_id == invoice_id)) or 0.0


def _settle(inv: Invoice, paid: float) -> None:
    """Derive status from recorded money. A cancelled invoice keeps its cancellation."""
    if inv.status == "cancelled":
        return
    if paid <= 0:
        inv.status = "draft" if inv.issued_at is None else "sent"
        inv.paid_at = None
    elif paid + 1e-6 < (inv.amount or 0):
        inv.status = "partially_paid"
        inv.paid_at = None
    else:
        inv.status = "paid"
        inv.paid_at = inv.paid_at or datetime.now(timezone.utc)


def _get(db, invoice_id: int) -> Invoice:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(404, "فاکتور یافت نشد")
    return inv


def _out(db, inv: Invoice, project: Project | None = None) -> dict:
    paid = _paid(db, inv.id)
    project = project or db.get(Project, inv.project_id)
    now = datetime.now(timezone.utc)
    due = inv.due_at
    overdue = bool(
        due and inv.status in ("sent", "partially_paid")
        and (due if due.tzinfo else due.replace(tzinfo=timezone.utc)) < now
    )
    return {
        "id": inv.id, "code": inv.code, "project_id": inv.project_id,
        "project_title": project.title if project else "",
        "customer_id": inv.customer_id, "title": inv.title,
        "amount": inv.amount, "currency": inv.currency, "status": inv.status,
        "paid_amount": paid, "outstanding": max((inv.amount or 0) - paid, 0.0),
        "is_overdue": overdue,
        "issued_at": inv.issued_at.isoformat() if inv.issued_at else None,
        "due_at": inv.due_at.isoformat() if inv.due_at else None,
        "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
        "note": inv.note,
        "payment_count": db.scalar(select(func.count(Payment.id)).where(Payment.invoice_id == inv.id)) or 0,
        "created_at": inv.created_at.isoformat() if inv.created_at else None,
    }


def _payment_out(p: Payment) -> dict:
    return {
        "id": p.id, "amount": p.amount, "method": p.method, "reference": p.reference,
        "note": p.note, "paid_at": p.paid_at.isoformat() if p.paid_at else None,
    }


def _next_code(db) -> str:
    n = db.scalar(select(func.count(Invoice.id))) or 0
    return f"INV-{n + 1:04d}"


@router.get("")
def list_invoices(db: DbSession, user: CurrentUser, project_id: int | None = None,
                  status: str | None = None, overdue: bool = False):
    _require_read(user)
    q = select(Invoice).order_by(Invoice.id.desc())
    if project_id:
        q = q.where(Invoice.project_id == project_id)
    if status:
        q = q.where(Invoice.status == status)
    rows = db.scalars(q).all()
    projects = {p.id: p for p in db.scalars(select(Project)).all()}
    out = [_out(db, inv, projects.get(inv.project_id)) for inv in rows]
    if overdue:
        out = [o for o in out if o["is_overdue"]]
    return out


@router.get("/summary")
def revenue_summary(db: DbSession, user: CurrentUser):
    """Rollup of real receipts. Open exposure counts only non-cancelled invoices."""
    _require_read(user)
    rows = db.scalars(select(Invoice)).all()
    projects = {p.id: p for p in db.scalars(select(Project)).all()}
    invoiced = paid = 0.0
    open_count = overdue_count = 0
    by_status: dict[str, int] = {}
    for inv in rows:
        by_status[inv.status] = by_status.get(inv.status, 0) + 1
        if inv.status == "cancelled":
            continue
        view = _out(db, inv, projects.get(inv.project_id))
        invoiced += view["amount"]
        paid += view["paid_amount"]
        open_count += 1 if view["status"] in OPEN_STATUSES else 0
        overdue_count += 1 if view["is_overdue"] else 0
    monthly: dict[str, float] = {}
    for p in db.scalars(select(Payment).order_by(Payment.paid_at)).all():
        if p.paid_at:
            key = p.paid_at.strftime("%Y-%m")
            monthly[key] = monthly.get(key, 0.0) + (p.amount or 0)
    return {
        "invoiced_total": invoiced,
        "paid_total": paid,
        "outstanding_total": max(invoiced - paid, 0.0),
        "collection_rate": round(paid / invoiced, 4) if invoiced else 0.0,
        "invoice_count": len(rows),
        "open_count": open_count,
        "overdue_count": overdue_count,
        "by_status": by_status,
        "paid_by_month": [{"month": k, "amount": v} for k, v in sorted(monthly.items())],
    }


@router.get("/{invoice_id}")
def get_invoice(invoice_id: int, db: DbSession, user: CurrentUser):
    _require_read(user)
    inv = _get(db, invoice_id)
    body = _out(db, inv)
    body["payments"] = [_payment_out(p) for p in db.scalars(
        select(Payment).where(Payment.invoice_id == inv.id).order_by(Payment.id)).all()]
    return body


@router.post("", status_code=201)
def create_invoice(body: InvoiceIn, db: DbSession, user: CurrentUser):
    _require_write(user)
    project = db.get(Project, body.project_id)
    if project is None:
        raise HTTPException(404, "پروژه یافت نشد")
    amount = body.amount if body.amount is not None else (project.price or 0)
    if amount <= 0:
        raise HTTPException(422, "مبلغ فاکتور باید بزرگ‌تر از صفر باشد")
    inv = Invoice(
        code=_next_code(db), project_id=project.id, customer_id=project.customer_id,
        title=(body.title or project.title).strip(), amount=float(amount),
        currency=body.currency or "IRR", status="draft",
        due_at=_parse_date(body.due), note=body.note.strip(),
        created_by_id=user.id,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    audit(db, user, "invoice_created", "invoice", inv.id,
          {"code": inv.code, "project_id": project.id, "amount": inv.amount})
    return _out(db, inv, project)


@router.patch("/{invoice_id}")
def update_invoice(invoice_id: int, body: InvoiceUpdate, db: DbSession, user: CurrentUser):
    _require_write(user)
    inv = _get(db, invoice_id)
    if inv.status in ("paid", "cancelled"):
        raise HTTPException(409, "این فاکتور قطعی شده و قابل ویرایش نیست")
    if body.title is not None:
        inv.title = body.title.strip()
    if body.currency is not None:
        inv.currency = body.currency
    if body.due is not None:
        inv.due_at = _parse_date(body.due)
    if body.note is not None:
        inv.note = body.note.strip()
    if body.amount is not None:
        if body.amount <= 0:
            raise HTTPException(422, "مبلغ فاکتور باید بزرگ‌تر از صفر باشد")
        inv.amount = float(body.amount)
    db.commit()
    db.refresh(inv)
    _settle(inv, _paid(db, inv.id))
    db.commit()
    db.refresh(inv)
    audit(db, user, "invoice_updated", "invoice", inv.id, {"code": inv.code})
    return _out(db, inv)


@router.post("/{invoice_id}/send")
def send_invoice(invoice_id: int, db: DbSession, user: CurrentUser):
    _require_write(user)
    inv = _get(db, invoice_id)
    if inv.status != "draft":
        raise HTTPException(409, "فقط فاکتور پیش‌نویس قابل ارسال است")
    inv.status = "sent"
    inv.issued_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(inv)
    audit(db, user, "invoice_sent", "invoice", inv.id, {"code": inv.code})
    notify_role(db, "sales_manager", "urgent_task", "فاکتور صادر شد",
                f"فاکتور {inv.code} به مبلغ {inv.amount:,.0f} {inv.currency} صادر و برای مشتری ثبت شد.",
                link=f"/projects?project_id={inv.project_id}", urgency="normal")
    return _out(db, inv)


@router.post("/{invoice_id}/payments", status_code=201)
def add_payment(invoice_id: int, body: PaymentIn, db: DbSession, user: CurrentUser):
    """A receipt is a human-confirmed fact — this is the only path that increases reported revenue."""
    _require_write(user)
    inv = _get(db, invoice_id)
    if inv.status == "cancelled":
        raise HTTPException(409, "این فاکتور لغو شده است")
    if body.amount <= 0:
        raise HTTPException(422, "مبلغ پرداخت باید بزرگ‌تر از صفر باشد")
    if inv.status == "draft":
        inv.status = "sent"
        inv.issued_at = inv.issued_at or datetime.now(timezone.utc)
    pay = Payment(invoice_id=inv.id, amount=float(body.amount), method=body.method or "manual",
                  reference=body.reference.strip(), note=body.note.strip(),
                  paid_at=_parse_date(body.paid_at) or datetime.now(timezone.utc),
                  recorded_by_id=user.id)
    db.add(pay)
    db.commit()
    db.refresh(pay)
    paid = _paid(db, inv.id)
    _settle(inv, paid)
    db.commit()
    db.refresh(inv)
    audit(db, user, "payment_recorded", "invoice", inv.id,
          {"invoice_code": inv.code, "amount": pay.amount, "paid_total": paid})
    if inv.status == "paid":
        notify_role(db, "sales_manager", "proposal_submitted", "فاکتور تسویه شد",
                    f"فاکتور {inv.code} کامل پرداخت شد ({paid:,.0f} {inv.currency}).",
                    link=f"/projects?project_id={inv.project_id}", urgency="normal")
    return _out(db, inv) | {"payments": [_payment_out(pay)]}


@router.delete("/{invoice_id}/payments/{payment_id}")
def delete_payment(invoice_id: int, payment_id: int, db: DbSession, user: CurrentUser):
    _require_write(user)
    inv = _get(db, invoice_id)
    pay = db.get(Payment, payment_id)
    if pay is None or pay.invoice_id != inv.id:
        raise HTTPException(404, "پرداخت یافت نشد")
    db.delete(pay)
    db.commit()
    _settle(inv, _paid(db, inv.id))
    db.commit()
    db.refresh(inv)
    audit(db, user, "payment_removed", "invoice", inv.id,
          {"invoice_code": inv.code, "amount": pay.amount})
    return _out(db, inv)


@router.post("/{invoice_id}/cancel")
def cancel_invoice(invoice_id: int, db: DbSession, admin: CurrentUser):
    """Cancelling erases expected revenue, so it stays an admin-only, audited decision."""
    require_admin(admin)
    inv = _get(db, invoice_id)
    if inv.status == "cancelled":
        raise HTTPException(409, "این فاکتور پیش‌تر لغو شده است")
    if _paid(db, inv.id) > 0:
        raise HTTPException(409, "فاکتوری که پرداخت خورده لغو نمی‌شود؛ ابتدا پرداخت‌ها را حذف کنید")
    inv.status = "cancelled"
    db.commit()
    db.refresh(inv)
    audit(db, admin, "invoice_cancelled", "invoice", inv.id, {"code": inv.code})
    return _out(db, inv)
