"""marketing content ideas: demand-signal backlog feeding the calendar

Revision ID: 9c5e3f7b2d88
Revises: 8b4d2e6a1c77
Create Date: 2026-12-05 18:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9c5e3f7b2d88'
down_revision: Union[str, None] = '8b4d2e6a1c77'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps():
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'marketing_content_ideas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=512), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('source', sa.String(length=32), nullable=False),
        sa.Column('source_ref', sa.String(length=128), nullable=False),
        sa.Column('category', sa.String(length=128), nullable=False),
        sa.Column('channel_key', sa.String(length=64), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False),
        sa.Column('tags', sa.JSON(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source', 'source_ref', name='uq_content_idea_source_ref'),
    )
    op.create_index(op.f('ix_marketing_content_ideas_source'), 'marketing_content_ideas', ['source'], unique=False)
    op.create_index(op.f('ix_marketing_content_ideas_source_ref'), 'marketing_content_ideas', ['source_ref'], unique=False)
    op.create_index(op.f('ix_marketing_content_ideas_campaign_id'), 'marketing_content_ideas', ['campaign_id'], unique=False)
    op.create_index(op.f('ix_marketing_content_ideas_status'), 'marketing_content_ideas', ['status'], unique=False)
    op.create_index('ix_content_idea_status_source', 'marketing_content_ideas', ['status', 'source'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_content_idea_status_source', table_name='marketing_content_ideas')
    op.drop_index(op.f('ix_marketing_content_ideas_status'), table_name='marketing_content_ideas')
    op.drop_index(op.f('ix_marketing_content_ideas_campaign_id'), table_name='marketing_content_ideas')
    op.drop_index(op.f('ix_marketing_content_ideas_source_ref'), table_name='marketing_content_ideas')
    op.drop_index(op.f('ix_marketing_content_ideas_source'), table_name='marketing_content_ideas')
    op.drop_table('marketing_content_ideas')
