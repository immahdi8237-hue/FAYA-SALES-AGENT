"""user signup review: distinguish pending self-service signups from disabled accounts

Revision ID: b7a4e2c19d30
Revises: 9c5e3f7b2d88
Create Date: 2026-12-06 12:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7a4e2c19d30'
down_revision: Union[str, None] = '9c5e3f7b2d88'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('signup_status', sa.String(length=16), nullable=False, server_default='approved'))
    op.add_column('users', sa.Column('review_note', sa.String(length=255), nullable=False, server_default=''))
    op.create_index(op.f('ix_users_signup_status'), 'users', ['signup_status'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_users_signup_status'), table_name='users')
    op.drop_column('users', 'review_note')
    op.drop_column('users', 'signup_status')
