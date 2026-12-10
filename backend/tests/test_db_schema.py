"""Tests for SQLAlchemy 2.0 PostgreSQL engine, ORM models, and Decimal precision."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.db import (
    AtrCacheModel,
    Base,
    DemoSessionModel,
    HoldingLotModel,
    HoldingModel,
    OrderModel,
    OrderSubmissionModel,
    create_db_engine,
    create_session_factory,
)


def test_orm_metadata_uses_numeric_for_all_financial_columns() -> None:
    """Guard against accidental Float columns in any financial table."""
    float_columns: list[str] = []
    for table in Base.metadata.tables.values():
        for column in table.columns:
            type_name = type(column.type).__name__.lower()
            if "float" in type_name or "real" in type_name or "double" in type_name:
                float_columns.append(f"{table.name}.{column.name} ({type_name})")
    assert float_columns == []


def test_postgres_schema_decimal_precision_and_constraints() -> None:
    """Verify PostgreSQL NUMERIC round-trip precision and partial unique constraints."""
    settings = Settings.from_env()
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)

    test_session_id = "test-step11-schema-check"
    test_cache_key = "TEST11_2026-11-23"

    try:
        with session_factory() as db:
            # Clean any leftover test rows from a prior interrupted run
            db.execute(
                text("DELETE FROM order_submissions WHERE session_id = :sid"),
                {"sid": test_session_id},
            )
            db.execute(text("DELETE FROM orders WHERE session_id = :sid"), {"sid": test_session_id})
            db.execute(
                text("DELETE FROM holdings WHERE session_id = :sid"), {"sid": test_session_id}
            )
            db.execute(
                text("DELETE FROM demo_sessions WHERE session_id = :sid"), {"sid": test_session_id}
            )
            db.execute(text("DELETE FROM atr_cache WHERE cache_key = :ck"), {"ck": test_cache_key})
            db.commit()

            now = datetime.now(UTC)
            db.add(
                DemoSessionModel(
                    session_id=test_session_id,
                    expires_at=now + timedelta(hours=24),
                )
            )
            holding = HoldingModel(
                id="00000000-0000-0000-0000-000000000101",
                session_id=test_session_id,
                symbol="AAPL",
                budget=Decimal("10000.00"),
                initial_price=Decimal("225.50"),
                base_ratio=Decimal("0.30"),
                grid_step_atr_mult=Decimal("0.6"),
                trail_buffer_atr_mult=Decimal("0.1"),
                take_profit_atr_mult=Decimal("0.5"),
                max_depth_atr_mult=Decimal("6"),
                realized_profit=Decimal("123.45"),
                base_profit_pool=Decimal("37.04"),
                atr_14_pct=Decimal("0.023456"),
                atr_50_pct=Decimal("0.019876"),
                atr_source="fetched",
                atr_date="2026-11-23",
            )
            holding.lots.append(
                HoldingLotModel(
                    id="00000000-0000-0000-0000-000000000201",
                    session_id=test_session_id,
                    type="base",
                    price=Decimal("225.50"),
                    shares=13,
                    sort_order=0,
                )
            )
            db.add(holding)
            db.add(
                AtrCacheModel(
                    cache_key=test_cache_key,
                    symbol="TEST11",
                    trading_date=date(2026, 11, 23),
                    close=Decimal("225.50"),
                    atr_14_pct=Decimal("0.023456"),
                    atr_50_pct=Decimal("0.019876"),
                )
            )
            db.add(
                OrderModel(
                    id="00000000-0000-0000-0000-000000000301",
                    session_id=test_session_id,
                    order_group_id="00000000-0000-0000-0000-000000000901",
                    symbol="AAPL",
                    side="BUY",
                    order_type="STP_LMT",
                    source_kind="future_grid_buy",
                    grid_level=1,
                    shares=5,
                    trigger_price=Decimal("220.15"),
                    stop_price=Decimal("220.67"),
                    limit_price=Decimal("221.19"),
                    trail_pct=Decimal("0.002300"),
                    outside_rth=True,
                    estimated_notional=Decimal("1100.75"),
                    status="pending_review",
                    idempotency_key="batch-key-1",
                )
            )
            db.add(
                OrderSubmissionModel(
                    session_id=test_session_id,
                    idempotency_key="batch-key-1",
                )
            )
            db.commit()

            fetched = db.get(HoldingModel, "00000000-0000-0000-0000-000000000101")
            assert fetched is not None
            assert fetched.budget == Decimal("10000.00")
            assert fetched.base_ratio == Decimal("0.30")
            assert str(fetched.grid_step_atr_mult) == "0.6"
            assert fetched.atr_14_pct == Decimal("0.023456")
            assert len(fetched.lots) == 1
            assert fetched.lots[0].price == Decimal("225.50")

            # Partial unique index must reject a second base lot for the same holding
            db.add(
                HoldingLotModel(
                    id="00000000-0000-0000-0000-000000000202",
                    holding_id=fetched.id,
                    session_id=test_session_id,
                    type="base",
                    price=Decimal("220.00"),
                    shares=5,
                    sort_order=1,
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            # Clean up test rows
            db.execute(
                text("DELETE FROM order_submissions WHERE session_id = :sid"),
                {"sid": test_session_id},
            )
            db.execute(text("DELETE FROM orders WHERE session_id = :sid"), {"sid": test_session_id})
            db.execute(
                text("DELETE FROM holdings WHERE session_id = :sid"), {"sid": test_session_id}
            )
            db.execute(
                text("DELETE FROM demo_sessions WHERE session_id = :sid"), {"sid": test_session_id}
            )
            db.execute(text("DELETE FROM atr_cache WHERE cache_key = :ck"), {"ck": test_cache_key})
            db.commit()
    finally:
        engine.dispose()
