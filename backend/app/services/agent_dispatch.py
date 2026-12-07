"""Coding-agent dispatch layer.

Turns a Project's agreed scope into a structured build brief and packages it as the payload an
external coding agent (e.g. an MCP-connected coding agent) receives. The brief is only a plan:
nothing here talks to an agent or a client. A hand-off happens through a registered adapter, and the
adapters are supplied by the connectors an operator configures in the admin panel
(see `app.services.coding_agent`). With no enabled connector there is no adapter, so dispatch is
refused. That keeps the human approval gate honest — approving a task marks it ready, but only a real
endpoint acknowledging the work can move it to dispatched.
"""
from __future__ import annotations

from typing import Callable, Optional

from sqlalchemy import select

from app.db.models import Customer, Opportunity, Proposal, Project, User


def _name(user: Optional[User]) -> str:
    if not user:
        return ""
    return user.full_name or user.username


def build_brief(db, project: Project) -> tuple[str, dict]:
    """Compose a human-readable Persian build brief plus a machine payload for the adapter."""
    opp = db.get(Opportunity, project.opportunity_id) if project.opportunity_id else None
    proposal = db.get(Proposal, project.proposal_id) if project.proposal_id else None
    if proposal is None and opp is not None:
        proposal = db.scalar(
            select(Proposal).where(Proposal.opportunity_id == opp.id)
            .order_by(Proposal.id.desc()).limit(1)
        )
    customer = db.get(Customer, project.customer_id) if project.customer_id else None
    owner = db.get(User, project.owner_id) if project.owner_id else None

    deliverables = project.deliverables or []
    milestones = project.milestones or []

    lines: list[str] = []
    lines.append(f"# بریف ساخت پروژه — {project.code}: {project.title}")
    lines.append("")
    if customer and customer.name:
        lines.append(f"کارفرما: {customer.name}")
    if owner:
        lines.append(f"مسئول داخلی: {_name(owner)}")
    if project.price is not None:
        lines.append(f"قیمت توافقی: {project.price:,.0f} {project.currency}")
    lines.append("")

    lines.append("## دامنه و اسکوپ توافقی")
    lines.append((project.summary or "—").strip())
    lines.append("")

    if opp is not None:
        lines.append("## شرح اولیه فرصت (منبع نیازمندی)")
        desc = (opp.description_normalized or opp.description_raw or "").strip()
        lines.append(desc or "—")
        if opp.technologies:
            lines.append(f"\nفناوری‌های اشاره‌شده: {', '.join(opp.technologies)}")
        if opp.category:
            lines.append(f"دسته: {opp.category}")
        lines.append("")

    lines.append("## اقلام قابل‌تحویل (Deliverables)")
    if deliverables:
        for i, d in enumerate(deliverables, 1):
            note = (d.get("note") or "").strip()
            title = (d.get("title") or "").strip()
            lines.append(f"{i}. {title}" + (f" — {note}" if note else ""))
    else:
        lines.append("— (هنوز قلمی ثبت نشده)")
    lines.append("")

    lines.append("## مایلستون‌ها")
    if milestones:
        for i, m in enumerate(milestones, 1):
            due = (m.get("due") or "").strip()
            status = "انجام‌شده" if m.get("status") == "done" else "در انتظار"
            title = (m.get("title") or "").strip()
            lines.append(f"{i}. {title} — سررسید: {due or '—'} ({status})")
    else:
        lines.append("— (هنوز مایلستونی ثبت نشده)")
    lines.append("")

    if proposal is not None and (proposal.content or "").strip():
        lines.append("## متن پروپوزال ارسال‌شده به کارفرما (ملاک تعهدات)")
        lines.append(proposal.content.strip())
        lines.append("")

    if project.notes.strip():
        lines.append("## یادداشت‌ها")
        lines.append(project.notes.strip())
        lines.append("")

    lines.append("## الزامات تحویل به ایجنت کدنویسی")
    lines.append("- خروجی باید دقیقاً با اقلام قابل‌تحویل و اسکوپ بالا مطابق باشد.")
    lines.append("- در صورت ابهام در نیازمندی، پیش از اجرا سؤال شود؛ از ساختن فرض پرهیز شود.")
    lines.append("- نتیجه و مستندات تحویل، برای بازبینی انسانی آماده شود (درگاه انسانی حذف نمی‌شود).")

    brief = "\n".join(lines)

    payload = {
        "project_id": project.id,
        "project_code": project.code,
        "code": project.code,
        "title": project.title,
        "brief": brief,
        "summary": project.summary,
        "price": project.price,
        "currency": project.currency,
        "deliverables": deliverables,
        "milestones": milestones,
        "customer_name": customer.name if customer else "",
        "opportunity_id": project.opportunity_id,
        "proposal_id": proposal.id if proposal else project.proposal_id,
        "technologies": (opp.technologies if opp else []),
        "category": (opp.category if opp else ""),
        "owner": _name(owner),
    }
    return brief, payload


# Adapter registry — a coding-agent integration registers itself here (e.g. an MCP client). Until one
# is registered for the requested agent_kind, dispatch is refused so no task can falsely report as sent.
_ADAPTERS: dict[str, Callable[[dict], dict]] = {}


def register_adapter(agent_kind: str, fn: Callable[[dict], dict]) -> None:
    _ADAPTERS[agent_kind] = fn


def get_adapter(agent_kind: str) -> Optional[Callable[[dict], dict]]:
    return _ADAPTERS.get(agent_kind)


def adapter_available(agent_kind: str) -> bool:
    return agent_kind in _ADAPTERS


def unregister_adapter(agent_kind: str) -> None:
    _ADAPTERS.pop(agent_kind, None)
