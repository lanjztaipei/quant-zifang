"""Initial PostgreSQL schema for holdings, lots, ATR cache, demo sessions, and orders.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 22:45:00+08:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "demo_sessions",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("session_id", name=op.f("pk_demo_sessions")),
    )
    op.create_index(
        op.f("ix_demo_sessions_expires_at"),
        "demo_sessions",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "holdings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("budget", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("initial_price", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("base_ratio", sa.Numeric(), nullable=False),
        sa.Column("grid_step_atr_mult", sa.Numeric(), nullable=False),
        sa.Column("trail_buffer_atr_mult", sa.Numeric(), nullable=False),
        sa.Column("take_profit_atr_mult", sa.Numeric(), nullable=False),
        sa.Column("max_depth_atr_mult", sa.Numeric(), nullable=False),
        sa.Column("realized_profit", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("base_profit_pool", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("atr_14_pct", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("atr_50_pct", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("atr_source", sa.String(length=16), nullable=True),
        sa.Column("atr_date", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("budget > 0", name=op.f("ck_holdings_budget_positive")),
        sa.CheckConstraint("initial_price > 0", name=op.f("ck_holdings_initial_price_positive")),
        sa.CheckConstraint(
            "base_ratio > 0 AND base_ratio <= 1",
            name=op.f("ck_holdings_base_ratio_range"),
        ),
        sa.CheckConstraint(
            "realized_profit >= 0",
            name=op.f("ck_holdings_realized_profit_non_negative"),
        ),
        sa.CheckConstraint(
            "base_profit_pool >= 0",
            name=op.f("ck_holdings_base_profit_pool_non_negative"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holdings")),
        sa.UniqueConstraint("session_id", "symbol", name="uq_holdings_session_symbol"),
    )
    op.create_index(
        op.f("ix_holdings_session_id"),
        "holdings",
        ["session_id"],
        unique=False,
    )

    op.create_table(
        "holding_lots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("holding_id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=8), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("shares", sa.Integer(), nullable=False),
        sa.Column("filled_at", sa.String(length=32), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("type IN ('base', 'grid')", name=op.f("ck_holding_lots_lot_type_valid")),
        sa.CheckConstraint("price > 0", name=op.f("ck_holding_lots_lot_price_positive")),
        sa.CheckConstraint("shares >= 1", name=op.f("ck_holding_lots_lot_shares_positive")),
        sa.ForeignKeyConstraint(
            ["holding_id"],
            ["holdings.id"],
            name=op.f("fk_holding_lots_holding_id_holdings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holding_lots")),
    )
    op.create_index(
        op.f("ix_holding_lots_holding_id"),
        "holding_lots",
        ["holding_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_holding_lots_session_id"),
        "holding_lots",
        ["session_id"],
        unique=False,
    )
    op.create_index(
        "uq_holding_lots_one_base_per_holding",
        "holding_lots",
        ["holding_id"],
        unique=True,
        postgresql_where=sa.text("type = 'base'"),
    )

    op.create_table(
        "atr_cache",
        sa.Column("cache_key", sa.String(length=32), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("trading_date", sa.Date(), nullable=False),
        sa.Column("close", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("atr_14_pct", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("atr_50_pct", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("close > 0", name=op.f("ck_atr_cache_atr_cache_close_positive")),
        sa.CheckConstraint(
            "atr_14_pct > 0 AND atr_14_pct < 1",
            name=op.f("ck_atr_cache_atr_cache_atr14_range"),
        ),
        sa.CheckConstraint(
            "atr_50_pct > 0 AND atr_50_pct < 1",
            name=op.f("ck_atr_cache_atr_cache_atr50_range"),
        ),
        sa.PrimaryKeyConstraint("cache_key", name=op.f("pk_atr_cache")),
    )
    op.create_index(op.f("ix_atr_cache_symbol"), "atr_cache", ["symbol"], unique=False)

    op.create_table(
        "orders",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("order_group_id", sa.String(length=36), nullable=True),
        sa.Column("parent_order_id", sa.String(length=36), nullable=True),
        sa.Column("broker_name", sa.String(length=32), nullable=False),
        sa.Column("broker_order_id", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("order_type", sa.String(length=16), nullable=False),
        sa.Column("source_kind", sa.String(length=32), nullable=False),
        sa.Column("source_lot_id", sa.String(length=36), nullable=True),
        sa.Column("grid_level", sa.Integer(), nullable=True),
        sa.Column("shares", sa.Integer(), nullable=False),
        sa.Column("trigger_price", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("stop_price", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("limit_price", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("trail_pct", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("outside_rth", sa.Boolean(), nullable=False),
        sa.Column("estimated_notional", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("filled_price", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("filled_shares", sa.Integer(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("side IN ('BUY', 'SELL')", name=op.f("ck_orders_order_side_valid")),
        sa.CheckConstraint(
            "order_type IN ('LMT', 'STP_LMT', 'TRAIL', 'TRAIL_LMT')",
            name=op.f("ck_orders_order_type_valid"),
        ),
        sa.CheckConstraint(
            "source_kind IN ('initial_base', 'future_grid_buy', 'holding_take_profit', 'reverse_buy', 'reverse_sell')",
            name=op.f("ck_orders_order_source_kind_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'pending_review', 'submitted', 'filled', 'cancelled', 'rejected')",
            name=op.f("ck_orders_order_status_valid"),
        ),
        sa.CheckConstraint("shares >= 1", name=op.f("ck_orders_order_shares_positive")),
        sa.ForeignKeyConstraint(
            ["parent_order_id"],
            ["orders.id"],
            name=op.f("fk_orders_parent_order_id_orders"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
    )
    op.create_index(op.f("ix_orders_broker_order_id"), "orders", ["broker_order_id"], unique=False)
    op.create_index(op.f("ix_orders_order_group_id"), "orders", ["order_group_id"], unique=False)
    op.create_index(op.f("ix_orders_parent_order_id"), "orders", ["parent_order_id"], unique=False)
    op.create_index(op.f("ix_orders_session_id"), "orders", ["session_id"], unique=False)
    op.create_index(
        "ix_orders_session_symbol_status",
        "orders",
        ["session_id", "symbol", "status"],
        unique=False,
    )
    op.create_index(
        "ix_orders_session_idempotency_key",
        "orders",
        ["session_id", "idempotency_key"],
        unique=False,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "order_submissions",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint(
            "session_id",
            "idempotency_key",
            name=op.f("pk_order_submissions"),
        ),
    )


def downgrade() -> None:
    op.drop_table("order_submissions")

    op.drop_index(
        "ix_orders_session_idempotency_key",
        table_name="orders",
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_index("ix_orders_session_symbol_status", table_name="orders")
    op.drop_index(op.f("ix_orders_session_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_parent_order_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_group_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_broker_order_id"), table_name="orders")
    op.drop_table("orders")

    op.drop_index(op.f("ix_atr_cache_symbol"), table_name="atr_cache")
    op.drop_table("atr_cache")

    op.drop_index(
        "uq_holding_lots_one_base_per_holding",
        table_name="holding_lots",
        postgresql_where=sa.text("type = 'base'"),
    )
    op.drop_index(op.f("ix_holding_lots_session_id"), table_name="holding_lots")
    op.drop_index(op.f("ix_holding_lots_holding_id"), table_name="holding_lots")
    op.drop_table("holding_lots")

    op.drop_index(op.f("ix_holdings_session_id"), table_name="holdings")
    op.drop_table("holdings")

    op.drop_index(op.f("ix_demo_sessions_expires_at"), table_name="demo_sessions")
    op.drop_table("demo_sessions")
