"""marketing subsystem: channels, campaigns, content, distributions, nurture, metrics

Revision ID: 7f3c1a9b2e45
Revises: 433fe33950db
Create Date: 2026-12-03 14:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7f3c1a9b2e45'
down_revision: Union[str, None] = '433fe33950db'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps():
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'marketing_channels',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=128), nullable=False),
        sa.Column('name_fa', sa.String(length=128), nullable=False),
        sa.Column('integration_kind', sa.String(length=32), nullable=False),
        sa.Column('is_enabled', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.Column('encrypted_credentials', sa.Text(), nullable=False),
        sa.Column('verified_capabilities', sa.JSON(), nullable=False),
        sa.Column('max_items_per_day', sa.Integer(), nullable=False),
        sa.Column('last_publish_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_marketing_channels_key'), 'marketing_channels', ['key'], unique=True)

    op.create_table(
        'marketing_campaigns',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('objective', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('theme', sa.String(length=512), nullable=False),
        sa.Column('services', sa.JSON(), nullable=False),
        sa.Column('channels', sa.JSON(), nullable=False),
        sa.Column('audience', sa.JSON(), nullable=False),
        sa.Column('cadence_days', sa.Integer(), nullable=False),
        sa.Column('goal_pieces', sa.Integer(), nullable=False),
        sa.Column('goal_leads', sa.Integer(), nullable=False),
        sa.Column('budget', sa.Float(), nullable=True),
        sa.Column('currency', sa.String(length=16), nullable=False),
        sa.Column('start_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('end_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('auto_publish', sa.Boolean(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=True),
        sa.Column('created_from', sa.String(length=16), nullable=False),
        sa.Column('tags', sa.JSON(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_marketing_campaigns_objective'), 'marketing_campaigns', ['objective'], unique=False)
    op.create_index(op.f('ix_marketing_campaigns_status'), 'marketing_campaigns', ['status'], unique=False)

    op.create_table(
        'marketing_content',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=True),
        sa.Column('channel_key', sa.String(length=64), nullable=False),
        sa.Column('kind', sa.String(length=32), nullable=False),
        sa.Column('title', sa.String(length=512), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('hashtags', sa.JSON(), nullable=False),
        sa.Column('cta', sa.String(length=512), nullable=False),
        sa.Column('angle', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('engine', sa.String(length=32), nullable=False),
        sa.Column('model', sa.String(length=128), nullable=False),
        sa.Column('validation', sa.JSON(), nullable=False),
        sa.Column('source_insight', sa.JSON(), nullable=False),
        sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', sa.Integer(), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reject_reason', sa.Text(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_marketing_content_campaign_id'), 'marketing_content', ['campaign_id'], unique=False)
    op.create_index(op.f('ix_marketing_content_channel_key'), 'marketing_content', ['channel_key'], unique=False)
    op.create_index(op.f('ix_marketing_content_kind'), 'marketing_content', ['kind'], unique=False)
    op.create_index(op.f('ix_marketing_content_scheduled_at'), 'marketing_content', ['scheduled_at'], unique=False)
    op.create_index(op.f('ix_marketing_content_status'), 'marketing_content', ['status'], unique=False)

    op.create_table(
        'marketing_distributions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('content_piece_id', sa.Integer(), nullable=False),
        sa.Column('channel_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('attempted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('external_url', sa.String(length=768), nullable=False),
        sa.Column('external_ref', sa.String(length=255), nullable=False),
        sa.Column('error_detail', sa.Text(), nullable=False),
        sa.Column('mode', sa.String(length=32), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['channel_id'], ['marketing_channels.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['content_piece_id'], ['marketing_content.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_marketing_distributions_content_piece_id'), 'marketing_distributions', ['content_piece_id'], unique=False)
    op.create_index(op.f('ix_marketing_distributions_status'), 'marketing_distributions', ['status'], unique=False)

    op.create_table(
        'nurture_sequences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('goal', sa.String(length=32), nullable=False),
        sa.Column('channel_key', sa.String(length=64), nullable=False),
        sa.Column('steps', sa.JSON(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('stop_on_reply', sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'nurture_enrollments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sequence_id', sa.Integer(), nullable=False),
        sa.Column('customer_id', sa.Integer(), nullable=True),
        sa.Column('opportunity_id', sa.Integer(), nullable=True),
        sa.Column('current_step', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('next_due_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sent_count', sa.Integer(), nullable=False),
        sa.Column('last_message', sa.Text(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sequence_id'], ['nurture_sequences.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_nurture_enrollments_customer_id'), 'nurture_enrollments', ['customer_id'], unique=False)
    op.create_index(op.f('ix_nurture_enrollments_next_due_at'), 'nurture_enrollments', ['next_due_at'], unique=False)
    op.create_index(op.f('ix_nurture_enrollments_opportunity_id'), 'nurture_enrollments', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_nurture_enrollments_sequence_id'), 'nurture_enrollments', ['sequence_id'], unique=False)
    op.create_index(op.f('ix_nurture_enrollments_status'), 'nurture_enrollments', ['status'], unique=False)

    op.create_table(
        'marketing_metrics',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=True),
        sa.Column('content_piece_id', sa.Integer(), nullable=True),
        sa.Column('channel_key', sa.String(length=64), nullable=False),
        sa.Column('impressions', sa.Integer(), nullable=False),
        sa.Column('clicks', sa.Integer(), nullable=False),
        sa.Column('engagements', sa.Integer(), nullable=False),
        sa.Column('leads', sa.Integer(), nullable=False),
        sa.Column('mqls', sa.Integer(), nullable=False),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('source', sa.String(length=16), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['content_piece_id'], ['marketing_content.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_marketing_metrics_campaign_id'), 'marketing_metrics', ['campaign_id'], unique=False)
    op.create_index(op.f('ix_marketing_metrics_channel_key'), 'marketing_metrics', ['channel_key'], unique=False)
    op.create_index(op.f('ix_marketing_metrics_content_piece_id'), 'marketing_metrics', ['content_piece_id'], unique=False)
    op.create_index(op.f('ix_marketing_metrics_recorded_at'), 'marketing_metrics', ['recorded_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_marketing_metrics_recorded_at'), table_name='marketing_metrics')
    op.drop_index(op.f('ix_marketing_metrics_content_piece_id'), table_name='marketing_metrics')
    op.drop_index(op.f('ix_marketing_metrics_channel_key'), table_name='marketing_metrics')
    op.drop_index(op.f('ix_marketing_metrics_campaign_id'), table_name='marketing_metrics')
    op.drop_table('marketing_metrics')
    op.drop_index(op.f('ix_nurture_enrollments_status'), table_name='nurture_enrollments')
    op.drop_index(op.f('ix_nurture_enrollments_sequence_id'), table_name='nurture_enrollments')
    op.drop_index(op.f('ix_nurture_enrollments_opportunity_id'), table_name='nurture_enrollments')
    op.drop_index(op.f('ix_nurture_enrollments_next_due_at'), table_name='nurture_enrollments')
    op.drop_index(op.f('ix_nurture_enrollments_customer_id'), table_name='nurture_enrollments')
    op.drop_table('nurture_enrollments')
    op.drop_table('nurture_sequences')
    op.drop_index(op.f('ix_marketing_distributions_status'), table_name='marketing_distributions')
    op.drop_index(op.f('ix_marketing_distributions_content_piece_id'), table_name='marketing_distributions')
    op.drop_table('marketing_distributions')
    op.drop_index(op.f('ix_marketing_content_status'), table_name='marketing_content')
    op.drop_index(op.f('ix_marketing_content_scheduled_at'), table_name='marketing_content')
    op.drop_index(op.f('ix_marketing_content_kind'), table_name='marketing_content')
    op.drop_index(op.f('ix_marketing_content_channel_key'), table_name='marketing_content')
    op.drop_index(op.f('ix_marketing_content_campaign_id'), table_name='marketing_content')
    op.drop_table('marketing_content')
    op.drop_index(op.f('ix_marketing_campaigns_status'), table_name='marketing_campaigns')
    op.drop_index(op.f('ix_marketing_campaigns_objective'), table_name='marketing_campaigns')
    op.drop_table('marketing_campaigns')
    op.drop_index(op.f('ix_marketing_channels_key'), table_name='marketing_channels')
    op.drop_table('marketing_channels')
