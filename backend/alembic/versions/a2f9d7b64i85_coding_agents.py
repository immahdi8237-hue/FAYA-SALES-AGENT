"""coding agent connectors: admin-configurable endpoints for build-brief dispatch

Revision ID: a2f9d7b64i85
Revises: f1e8c6a53h74
Create Date: 2026-12-07 14:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a2f9d7b64i85'
down_revision: Union[str, None] = 'f1e8c6a53h74'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps():
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'coding_agents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('agent_key', sa.String(length=64), nullable=False),
        sa.Column('display_name', sa.String(length=128), nullable=False),
        sa.Column('base_url', sa.String(length=512), nullable=False),
        sa.Column('dispatch_path', sa.String(length=256), nullable=False),
        sa.Column('health_path', sa.String(length=256), nullable=False),
        sa.Column('encrypted_token', sa.Text(), nullable=False),
        sa.Column('timeout_seconds', sa.Integer(), nullable=False),
        sa.Column('is_enabled', sa.Boolean(), nullable=False),
        sa.Column('health_status', sa.String(length=16), nullable=False),
        sa.Column('last_checked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=False),
        sa.Column('last_dispatch_ref', sa.String(length=512), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_coding_agents_agent_key'), 'coding_agents', ['agent_key'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_coding_agents_agent_key'), table_name='coding_agents')
    op.drop_table('coding_agents')
