"""Blueprint registry: maps a catalog branch key onto the builder that produces its files."""
from __future__ import annotations

from app.faya_agent.blueprints import automation, mobile, teaser, webapp, wordpress
from app.faya_agent.requirements import BuildContext

BUILDERS = {
    "webapp": webapp.build,
    "wordpress": wordpress.build,
    "teaser": teaser.build,
    "mobile": mobile.build,
    "automation": automation.build,
}


def build_files(ctx: BuildContext) -> dict[str, str]:
    builder = BUILDERS.get(ctx.branch_def().builder)
    if builder is None:  # a catalog entry without a builder must fail loudly, not emit an empty project
        raise KeyError(f"برای شاخه «{ctx.branch}» سازنده‌ای ثبت نشده است")
    return builder(ctx)
