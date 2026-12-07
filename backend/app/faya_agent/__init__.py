"""FAYA local builder agent — the in-house, offline replacement for a paid coding agent.

Public entry points:
- `engine.plan(task)` / `engine.run_build(db, task)` — prepare and produce a deliverable.
- `engine.register()` — expose `faya_local_agent` as a dispatch adapter.
- `catalog.BRANCHES` — the service branches the agent can build and the parameters each needs.
"""
from app.faya_agent.engine import (
    AGENT_KIND,
    AGENT_NAME,
    accept_dispatch,
    artifacts,
    branch_of,
    builder_mode,
    manifest,
    pending_questions,
    plan,
    read_artifact,
    register,
    run_build,
)

__all__ = [
    "AGENT_KIND", "AGENT_NAME", "accept_dispatch", "artifacts", "branch_of", "builder_mode",
    "manifest", "pending_questions", "plan", "read_artifact", "register", "run_build",
]
