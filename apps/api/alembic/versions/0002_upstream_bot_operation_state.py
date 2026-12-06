"""Persist upstream-bot purchase state across Redis loss and worker crashes.

Revision ID: 0002_upstream_bot_operation_state
Revises: 0001_initial_baseline
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_upstream_bot_ops"
down_revision = "0001_initial_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("panel_operation_state", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "panel_operation_state")
