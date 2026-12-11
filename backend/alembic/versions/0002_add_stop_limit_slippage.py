"""Add stop_limit_slippage_atr_mult column to holdings table.

Revision ID: 0002_add_stop_limit_slippage
Revises: 0001_initial_schema
Create Date: 2026-12-11 15:30:00+08:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_stop_limit_slippage"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "holdings",
        sa.Column(
            "stop_limit_slippage_atr_mult",
            sa.Numeric(),
            nullable=False,
            server_default=sa.text("0.05"),
        ),
    )
    op.alter_column("holdings", "stop_limit_slippage_atr_mult", server_default=None)


def downgrade() -> None:
    op.drop_column("holdings", "stop_limit_slippage_atr_mult")
