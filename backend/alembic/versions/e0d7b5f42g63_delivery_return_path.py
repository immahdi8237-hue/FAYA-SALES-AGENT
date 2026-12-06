"""delivery return path: agent task outputs/progress log and project client hand-off fields

Revision ID: e0d7b5f42g63
Revises: d9c6a4e31f52
Create Date: 2026-12-07 10:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e0d7b5f42g63'
down_revision: Union[str, None] = 'd9c6a4e31f52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('agent_tasks') as batch:
        batch.add_column(sa.Column('outputs', sa.JSON(), nullable=False, server_default='[]'))
        batch.add_column(sa.Column('progress_log', sa.JSON(), nullable=False, server_default='[]'))
    with op.batch_alter_table('projects') as batch:
        batch.add_column(sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('delivery_note', sa.Text(), nullable=False, server_default=''))
        batch.add_column(sa.Column('delivery_task_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('projects') as batch:
        batch.drop_column('delivery_task_id')
        batch.drop_column('delivery_note')
        batch.drop_column('delivered_at')
    with op.batch_alter_table('agent_tasks') as batch:
        batch.drop_column('progress_log')
        batch.drop_column('outputs')
