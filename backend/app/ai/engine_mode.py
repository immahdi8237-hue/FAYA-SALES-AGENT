"""Engine-mode resolution: choose between the local rules engine and a hosted AI provider.

AppSetting key `ai_engine` controls the policy:
- "local" : always use the deterministic local engine (no external AI, no cost).
- "ai"    : always try a hosted AI provider (raises AINotConfiguredError if none healthy).
- "auto"  : use AI if an enabled+healthy provider exists, otherwise fall back to local. (default)

This keeps the system fully operational offline while allowing an AI/self-hosted model to be
opted-in later without code changes.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AIProvider, AppSetting

VALID = {"local", "ai", "auto"}


def get_engine_mode(db: Session) -> str:
    setting = db.scalar(select(AppSetting).where(AppSetting.key == "ai_engine"))
    mode = None
    if setting and isinstance(setting.value, str):
        mode = setting.value.strip().lower()
    return mode if mode in VALID else "auto"


def ai_available(db: Session) -> bool:
    """True if at least one enabled provider is not marked unhealthy (down)."""
    rows = db.scalars(select(AIProvider).where(AIProvider.is_enabled.is_(True))).all()
    return any(p.health_status != "down" for p in rows)


def should_use_local(db: Session) -> bool:
    mode = get_engine_mode(db)
    if mode == "local":
        return True
    if mode == "ai":
        return False
    # auto: local unless a healthy AI provider is configured
    return not ai_available(db)
