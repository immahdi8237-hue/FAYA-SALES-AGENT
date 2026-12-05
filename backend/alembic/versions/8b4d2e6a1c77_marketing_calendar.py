"""marketing editorial calendar: planned publishing slots

Revision ID: 8b4d2e6a1c77
Revises: 7f3c1a9b2e45
Create Date: 2026-12-05 12:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '8b4d2e6a1c77'
down_revision: Union[str, None] = '7f3c1a9b2e45'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps():
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'marketing_calendar_slots',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=False),
        sa.Column('channel_key', sa.String(length=64), nullable=False),
        sa.Column('slot_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('angle', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('content_piece_id', sa.Integer(), nullable=True),
        sa.Column('note', sa.String(length=512), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['content_piece_id'], ['marketing_content.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_marketing_calendar_slots_campaign_id'), 'marketing_calendar_slots', ['campaign_id'], unique=False)
    op.create_index(op.f('ix_marketing_calendar_slots_channel_key'), 'marketing_calendar_slots', ['channel_key'], unique=False)
    op.create_index(op.f('ix_marketing_calendar_slots_slot_date'), 'marketing_calendar_slots', ['slot_date'], unique=False)
    op.create_index(op.f('ix_marketing_calendar_slots_status'), 'marketing_calendar_slots', ['status'], unique=False)
    op.create_index(op.f('ix_marketing_calendar_slots_content_piece_id'), 'marketing_calendar_slots', ['content_piece_id'], unique=False)
    op.create_index('ix_calendar_slot_campaign_date', 'marketing_calendar_slots', ['campaign_id', 'slot_date'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_calendar_slot_campaign_date', table_name='marketing_calendar_slots')
    op.drop_index(op.f('ix_marketing_calendar_slots_content_piece_id'), table_name='marketing_calendar_slots')
    op.drop_index(op.f('ix_marketing_calendar_slots_status'), table_name='marketing_calendar_slots')
    op.drop_index(op.f('ix_marketing_calendar_slots_slot_date'), table_name='marketing_calendar_slots')
    op.drop_index(op.f('ix_marketing_calendar_slots_channel_key'), table_name='marketing_calendar_slots')
    op.drop_index(op.f('ix_marketing_calendar_slots_campaign_id'), table_name='marketing_calendar_slots')
    op.drop_table('marketing_calendar_slots')
