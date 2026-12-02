"""Automation policy resolution (spec §13).

Policy precedence: service_category scope > source scope > global. Fail-safe default is
Mode A (manual approval) whenever no policy row exists.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AutomationPolicy, Source


def resolve_policy(db: Session, source: Source | None = None, service_category: str = "") -> AutomationPolicy:
    specific = None
    if service_category:
        specific = db.scalar(select(AutomationPolicy)
                             .where(AutomationPolicy.scope == "service_category",
                                    AutomationPolicy.scope_ref == service_category,
                                    AutomationPolicy.is_active.is_(True)).limit(1))
    if specific is None and source:
        specific = db.scalar(select(AutomationPolicy)
                             .where(AutomationPolicy.scope == "source",
                                    AutomationPolicy.scope_ref == source.key,
                                    AutomationPolicy.is_active.is_(True)).limit(1))
    if specific is None:
        specific = db.scalar(select(AutomationPolicy)
                             .where(AutomationPolicy.scope == "global",
                                    AutomationPolicy.is_active.is_(True)).limit(1))
    return specific or AutomationPolicy(approval_mode="A_manual")  # fail-safe default
