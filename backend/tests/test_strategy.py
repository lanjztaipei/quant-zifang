"""Golden case tests for StrategyEngine (GC-01..04, GC-05A/B/C/G, GC-06)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from app.core.decimal_utils import round_trail_pct
from app.core.errors import ValidationError
from app.core.strategy import HoldingLotInput, StrategyInput, compute_strategy


def test_gc01_new_position_n10() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="aapl",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("6"),
            atr_14_pct=Decimal("0.025"),
            atr_50_pct=Decimal("0.02"),
            realized_profit=Decimal("0"),
            base_profit_pool=Decimal("0"),
        )
    )

    assert result.symbol == "AAPL"
    assert result.mode == "new"
    assert result.initial_base_shares == 30
    assert result.filled_grid_count == 0
    assert result.capital_growth_rate is not None
    assert abs(result.capital_growth_rate - Decimal("0.1279448730054994")) < Decimal("1e-14")

    params_summary = result.params_summary
    assert params_summary.effective_atr_pct == Decimal("0.025000")
    assert params_summary.grid_step_pct == Decimal("0.015000")
    assert params_summary.trail_buffer_pct == Decimal("0.002500")
    assert params_summary.stop_limit_slippage_pct == Decimal("0.001250")
    assert params_summary.take_profit_pct == Decimal("0.012500")
    assert params_summary.total_grid_levels == 10
    assert params_summary.remaining_grid_levels == 10
    assert params_summary.max_safe_drop_pct == Decimal("0.140270")

    dashboard = result.dashboard
    assert dashboard.effective_budget == Decimal("10000.00")
    assert dashboard.invested_capital == Decimal("3000.00")
    assert dashboard.anchor_price == Decimal("100.00")
    assert dashboard.total_shares == 30
    assert dashboard.base_shares == 30
    assert dashboard.grid_shares == 0
    assert dashboard.average_cost == Decimal("100.00")
    assert dashboard.remaining_cash == Decimal("7000.00")
    assert dashboard.utilization_pct == Decimal("0.300000")
    assert dashboard.remaining_coverage_pct == Decimal("0.140270")
    assert dashboard.warnings == ()

    # Suggested base lot
    assert len(result.holdings) == 1
    base_lot = result.holdings[0]
    assert base_lot.id is None
    assert base_lot.type == "base"
    assert base_lot.price == Decimal("100.00")
    assert base_lot.shares == 30
    assert base_lot.take_profit_price is None
    assert base_lot.take_profit_trail_pct is None
    assert base_lot.take_profit_reached is None
    assert base_lot.expected_profit is None
    assert base_lot.projected_base_pool is None
    assert base_lot.retain_shares == 0
    assert base_lot.sell_shares == 0
    assert base_lot.reverse_buy is None

    # All 10 future grid levels:
    # (level, buy_trigger, buy_max, buy_stop_limit, buy_shares, cumulative_investment, take_profit, retain, sell)
    expected_grid = [
        (
            1,
            Decimal("98.50"),
            Decimal("98.75"),
            Decimal("98.87"),
            3,
            Decimal("3295.87"),
            Decimal("99.73"),
            0,
            3,
        ),
        (
            2,
            Decimal("97.02"),
            Decimal("97.26"),
            Decimal("97.38"),
            5,
            Decimal("3781.58"),
            Decimal("98.23"),
            0,
            5,
        ),
        (
            3,
            Decimal("95.57"),
            Decimal("95.81"),
            Decimal("95.93"),
            5,
            Decimal("4260.02"),
            Decimal("96.76"),
            0,
            5,
        ),
        (
            4,
            Decimal("94.13"),
            Decimal("94.37"),
            Decimal("94.49"),
            6,
            Decimal("4825.51"),
            Decimal("95.31"),
            0,
            6,
        ),
        (
            5,
            Decimal("92.72"),
            Decimal("92.95"),
            Decimal("93.07"),
            7,
            Decimal("5475.36"),
            Decimal("93.88"),
            0,
            7,
        ),
        (
            6,
            Decimal("91.33"),
            Decimal("91.56"),
            Decimal("91.67"),
            7,
            Decimal("6115.47"),
            Decimal("92.47"),
            0,
            7,
        ),
        (
            7,
            Decimal("89.96"),
            Decimal("90.18"),
            Decimal("90.29"),
            9,
            Decimal("6926.12"),
            Decimal("91.08"),
            0,
            9,
        ),
        (
            8,
            Decimal("88.61"),
            Decimal("88.83"),
            Decimal("88.94"),
            10,
            Decimal("7813.33"),
            Decimal("89.72"),
            0,
            10,
        ),
        (
            9,
            Decimal("87.28"),
            Decimal("87.50"),
            Decimal("87.61"),
            12,
            Decimal("8862.00"),
            Decimal("88.37"),
            0,
            12,
        ),
        (
            10,
            Decimal("85.97"),
            Decimal("86.18"),
            Decimal("86.29"),
            13,
            Decimal("9981.01"),
            Decimal("87.04"),
            0,
            13,
        ),
    ]
    assert len(result.future_grid) == len(expected_grid)
    for grid_level, expected in zip(result.future_grid, expected_grid, strict=True):
        (
            level,
            buy_trigger,
            buy_max,
            buy_stop_limit,
            buy_shares,
            cumulative_investment,
            take_profit,
            retain_shares,
            sell_shares,
        ) = expected
        assert grid_level.level == level
        assert grid_level.buy_trigger_price == buy_trigger
        assert grid_level.buy_trail_pct == Decimal("0.002500")
        assert grid_level.buy_max_price == buy_max
        assert grid_level.buy_stop_limit_price == buy_stop_limit
        assert grid_level.buy_shares == buy_shares
        assert grid_level.cumulative_investment == cumulative_investment
        assert grid_level.take_profit_price == take_profit
        assert grid_level.breached is None
        assert grid_level.reverse_sell.sell_trigger_price == take_profit
        assert grid_level.reverse_sell.sell_trail_pct == Decimal("0.002500")
        assert grid_level.reverse_sell.retain_shares == retain_shares
        assert grid_level.reverse_sell.sell_shares == sell_shares


def test_gc02_atr50_gt_atr14() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="MSFT",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
        )
    )

    assert result.mode == "new"
    assert result.initial_base_shares == 30
    assert result.capital_growth_rate is not None
    assert abs(result.capital_growth_rate - Decimal("0.8257418583505537")) < Decimal("1e-14")

    params_summary = result.params_summary
    assert params_summary.effective_atr_pct == Decimal("0.050000")
    assert params_summary.grid_step_pct == Decimal("0.030000")
    assert params_summary.trail_buffer_pct == Decimal("0.004000")
    assert params_summary.take_profit_pct == Decimal("0.020000")
    assert params_summary.total_grid_levels == 2
    assert params_summary.remaining_grid_levels == 2
    assert params_summary.max_safe_drop_pct == Decimal("0.059100")

    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("3000.00")
    assert dashboard.remaining_cash == Decimal("7000.00")
    assert dashboard.utilization_pct == Decimal("0.300000")
    assert dashboard.remaining_coverage_pct == Decimal("0.059100")
    assert dashboard.warnings == ()

    expected_grid = [
        (1, Decimal("97.00"), Decimal("97.39"), 25, Decimal("5429.85"), Decimal("98.94"), 0, 25),
        (2, Decimal("94.09"), Decimal("94.47"), 48, Decimal("9955.20"), Decimal("95.97"), 0, 48),
    ]
    assert len(result.future_grid) == 2
    for grid_level, expected in zip(result.future_grid, expected_grid, strict=True):
        (
            level,
            buy_trigger,
            buy_max,
            buy_shares,
            cumulative_investment,
            take_profit,
            retain_shares,
            sell_shares,
        ) = expected
        assert grid_level.level == level
        assert grid_level.buy_trigger_price == buy_trigger
        assert grid_level.buy_max_price == buy_max
        assert grid_level.buy_shares == buy_shares
        assert grid_level.cumulative_investment == cumulative_investment
        assert grid_level.take_profit_price == take_profit
        assert grid_level.reverse_sell.retain_shares == retain_shares
        assert grid_level.reverse_sell.sell_shares == sell_shares


def test_gc03_high_price_initial_base_shares_rollover() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="NVDA",
            budget=Decimal("1000"),
            initial_price=Decimal("500"),
            base_ratio=Decimal("0.9"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
        )
    )

    assert result.mode == "new"
    assert result.initial_base_shares == 1
    assert result.capital_growth_rate is not None
    assert abs(result.capital_growth_rate - Decimal("0.414213562373095")) < Decimal("1e-14")

    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("500.00")
    assert dashboard.anchor_price == Decimal("500.00")
    assert dashboard.total_shares == 1
    assert dashboard.base_shares == 1
    assert dashboard.grid_shares == 0
    assert dashboard.average_cost == Decimal("500.00")
    assert dashboard.remaining_cash == Decimal("500.00")
    assert dashboard.utilization_pct == Decimal("0.500000")
    assert dashboard.remaining_coverage_pct == Decimal("0.059100")
    assert dashboard.warnings == ()

    expected_grid = [
        (1, Decimal("485.00"), Decimal("486.94"), 0, Decimal("500.00"), Decimal("494.70"), 0, 0),
        (2, Decimal("470.45"), Decimal("472.33"), 1, Decimal("971.39"), Decimal("479.86"), 0, 1),
    ]
    assert len(result.future_grid) == 2
    for grid_level, expected in zip(result.future_grid, expected_grid, strict=True):
        (
            level,
            buy_trigger,
            buy_max,
            buy_shares,
            cumulative_investment,
            take_profit,
            retain_shares,
            sell_shares,
        ) = expected
        assert grid_level.level == level
        assert grid_level.buy_trigger_price == buy_trigger
        assert grid_level.buy_max_price == buy_max
        assert grid_level.buy_shares == buy_shares
        assert grid_level.cumulative_investment == cumulative_investment
        assert grid_level.take_profit_price == take_profit
        assert grid_level.reverse_sell.retain_shares == retain_shares
        assert grid_level.reverse_sell.sell_shares == sell_shares


def test_gc04_rebalance_bankers_rounding_and_bidirectional_orders() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="lot-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="lot-2", type="grid", price=Decimal("96.5"), shares=25),
            ),
            current_price=Decimal("98.43"),
        )
    )

    assert result.mode == "rebalance"
    assert result.initial_base_shares is None
    assert result.filled_grid_count == 1
    assert result.params_summary.total_grid_levels == 2
    assert result.params_summary.remaining_grid_levels == 1
    assert result.capital_growth_rate is not None
    assert abs(result.capital_growth_rate - Decimal("0.8475750577367206")) < Decimal("1e-14")

    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("5412.50")
    assert dashboard.anchor_price == Decimal("100.00")
    assert dashboard.total_shares == 55
    assert dashboard.base_shares == 30
    assert dashboard.grid_shares == 25
    assert dashboard.average_cost == Decimal("98.41")
    assert dashboard.remaining_cash == Decimal("4587.50")
    assert dashboard.utilization_pct == Decimal("0.541250")
    assert dashboard.remaining_coverage_pct == Decimal("0.030000")
    assert dashboard.warnings == ()

    # Holdings verification
    assert len(result.holdings) == 2
    base_lot, grid_lot = result.holdings
    assert base_lot.id == "lot-1"
    assert base_lot.take_profit_price is None
    assert base_lot.reverse_buy is None

    assert grid_lot.id == "lot-2"
    assert grid_lot.take_profit_price == Decimal("98.43")
    assert grid_lot.take_profit_trail_pct == Decimal("0.004000")
    assert grid_lot.take_profit_reached is True
    # Conservative midpoint exit price: 98.43 * (1 - 0.5 * 0.004) = 98.23314
    assert grid_lot.expected_profit == Decimal("43.33")
    assert grid_lot.projected_base_pool == Decimal("13.00")
    assert grid_lot.retain_shares == 0
    assert grid_lot.sell_shares == 25
    assert grid_lot.reverse_buy is not None
    assert grid_lot.reverse_buy.buy_trigger_price == Decimal("95.48")
    assert grid_lot.reverse_buy.buy_trail_pct == Decimal("0.004000")
    assert grid_lot.reverse_buy.buy_max_price == Decimal("95.86")
    assert grid_lot.reverse_buy.buy_stop_limit_price == Decimal("96.05")
    assert grid_lot.reverse_buy.shares == 25

    # Future grid L2 (fixed anchor 100.00, filled_grid_count=1 -> level=2): 100 * 0.97^2 = 94.09
    assert len(result.future_grid) == 1
    level_2 = result.future_grid[0]
    assert level_2.level == 2
    assert level_2.buy_trigger_price == Decimal("94.09")
    assert level_2.buy_max_price == Decimal("94.47")
    assert level_2.buy_stop_limit_price == Decimal("94.66")
    assert level_2.buy_shares == 48
    assert level_2.cumulative_investment == Decimal("9937.85")
    assert level_2.take_profit_price == Decimal("95.97")
    assert level_2.breached is False
    assert level_2.reverse_sell.retain_shares == 0
    assert level_2.reverse_sell.sell_shares == 48


def test_gc05a_no_position() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="NVDA",
            budget=Decimal("100"),
            initial_price=Decimal("500"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("6"),
            atr_14_pct=Decimal("0.025"),
            atr_50_pct=Decimal("0.02"),
        )
    )
    assert result.mode == "new"
    assert result.initial_base_shares == 0
    assert result.capital_growth_rate is None
    assert result.holdings == ()
    assert result.future_grid == ()
    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("0.00")
    assert dashboard.anchor_price is None
    assert dashboard.total_shares == 0
    assert dashboard.average_cost is None
    assert dashboard.remaining_cash == Decimal("100.00")
    assert dashboard.utilization_pct == Decimal("0.000000")
    assert dashboard.remaining_coverage_pct == Decimal("0.140270")
    assert [warning.code for warning in dashboard.warnings] == ["NO_POSITION"]


def test_gc05b_budget_exhausted() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(HoldingLotInput(id="lot-1", type="base", price=Decimal("100"), shares=100),),
        )
    )
    assert result.mode == "rebalance"
    assert result.capital_growth_rate is None
    assert result.future_grid == ()
    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("10000.00")
    assert dashboard.anchor_price == Decimal("100.00")
    assert dashboard.total_shares == 100
    assert dashboard.base_shares == 100
    assert dashboard.grid_shares == 0
    assert dashboard.average_cost == Decimal("100.00")
    assert dashboard.remaining_cash == Decimal("0.00")
    assert dashboard.utilization_pct == Decimal("1.000000")
    assert dashboard.remaining_coverage_pct == Decimal("0.059100")
    assert [warning.code for warning in dashboard.warnings] == ["BUDGET_EXHAUSTED"]


def test_gc05c_grid_full() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="lot-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="lot-2", type="grid", price=Decimal("97"), shares=25),
                HoldingLotInput(id="lot-3", type="grid", price=Decimal("94.09"), shares=48),
            ),
        )
    )
    assert result.mode == "rebalance"
    assert result.filled_grid_count == 2
    assert result.params_summary.remaining_grid_levels == 0
    assert result.capital_growth_rate is None
    assert result.future_grid == ()

    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("9941.32")
    assert dashboard.anchor_price == Decimal("100.00")
    assert dashboard.total_shares == 103
    assert dashboard.base_shares == 30
    assert dashboard.grid_shares == 73
    assert dashboard.average_cost == Decimal("96.52")
    assert dashboard.remaining_cash == Decimal("58.68")
    assert dashboard.utilization_pct == Decimal("0.994132")
    assert dashboard.remaining_coverage_pct == Decimal("0.000000")
    assert [warning.code for warning in dashboard.warnings] == ["GRID_FULL"]

    lot1, lot2, lot3 = result.holdings
    assert lot1.take_profit_price is None
    assert lot2.take_profit_price == Decimal("98.94")
    assert lot2.retain_shares == 0
    assert lot2.sell_shares == 25
    assert lot2.reverse_buy is not None
    assert lot2.reverse_buy.buy_trigger_price == Decimal("95.97")
    assert lot2.reverse_buy.buy_max_price == Decimal("96.35")
    assert lot2.reverse_buy.shares == 25

    assert lot3.take_profit_price == Decimal("95.97")
    assert lot3.retain_shares == 0
    assert lot3.sell_shares == 48
    assert lot3.reverse_buy is not None
    assert lot3.reverse_buy.buy_trigger_price == Decimal("93.09")
    assert lot3.reverse_buy.buy_max_price == Decimal("93.46")
    assert lot3.reverse_buy.shares == 48


def test_gc05g_budget_exhausted_and_grid_full() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="lot-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="lot-2", type="grid", price=Decimal("97"), shares=25),
                HoldingLotInput(id="lot-3", type="grid", price=Decimal("94.09"), shares=60),
            ),
        )
    )
    assert result.future_grid == ()
    dashboard = result.dashboard
    assert dashboard.invested_capital == Decimal("11070.40")
    assert dashboard.anchor_price == Decimal("100.00")
    assert dashboard.total_shares == 115
    assert dashboard.base_shares == 30
    assert dashboard.grid_shares == 85
    assert dashboard.average_cost == Decimal("96.26")
    assert dashboard.remaining_cash == Decimal("-1070.40")
    assert dashboard.utilization_pct == Decimal("1.107040")
    assert dashboard.remaining_coverage_pct == Decimal("0.000000")
    assert [warning.code for warning in dashboard.warnings] == ["BUDGET_EXHAUSTED", "GRID_FULL"]

    lot3 = result.holdings[2]
    assert lot3.take_profit_price == Decimal("95.97")
    assert lot3.sell_shares == 60
    assert lot3.reverse_buy is not None
    assert lot3.reverse_buy.buy_trigger_price == Decimal("93.09")
    assert lot3.reverse_buy.buy_max_price == Decimal("93.46")
    assert lot3.reverse_buy.shares == 60


def test_gc06_profit_rollover_and_retain_shares() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            realized_profit=Decimal("500"),
            base_profit_pool=Decimal("90"),
            holdings=(
                HoldingLotInput(id="lot-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="lot-2", type="grid", price=Decimal("96.5"), shares=25),
            ),
            current_price=Decimal("93.60"),
        )
    )

    assert result.mode == "rebalance"
    assert result.capital_growth_rate is not None
    assert abs(result.capital_growth_rate - Decimal("0.9399538106235565")) < Decimal("1e-14")

    dashboard = result.dashboard
    assert dashboard.effective_budget == Decimal("10500.00")
    assert dashboard.invested_capital == Decimal("5412.50")
    assert dashboard.anchor_price == Decimal("100.00")
    assert dashboard.total_shares == 55
    assert dashboard.base_shares == 30
    assert dashboard.grid_shares == 25
    assert dashboard.average_cost == Decimal("98.41")
    assert dashboard.remaining_cash == Decimal("5087.50")
    assert dashboard.utilization_pct == Decimal("0.515476")
    assert dashboard.remaining_coverage_pct == Decimal("0.030000")
    assert dashboard.warnings == ()

    lot2 = result.holdings[1]
    assert lot2.take_profit_price == Decimal("98.43")
    assert lot2.take_profit_reached is False
    assert lot2.expected_profit == Decimal("43.33")
    assert lot2.projected_base_pool == Decimal("4.77")
    assert lot2.retain_shares == 1
    assert lot2.sell_shares == 24
    assert lot2.reverse_buy is not None
    assert lot2.reverse_buy.buy_trigger_price == Decimal("95.48")
    assert lot2.reverse_buy.buy_max_price == Decimal("95.86")
    assert lot2.reverse_buy.shares == 24

    assert len(result.future_grid) == 1
    level_2 = result.future_grid[0]
    assert level_2.level == 2
    assert level_2.buy_trigger_price == Decimal("94.09")
    assert level_2.buy_max_price == Decimal("94.47")
    assert level_2.buy_shares == 53
    assert level_2.cumulative_investment == Decimal("10409.24")
    assert level_2.take_profit_price == Decimal("95.97")
    assert level_2.breached is True
    assert level_2.reverse_sell.expected_profit == Decimal("89.47")
    assert level_2.reverse_sell.projected_base_pool == Decimal("21.06")
    assert level_2.reverse_sell.retain_shares == 1
    assert level_2.reverse_sell.sell_shares == 52


@pytest.mark.parametrize(
    "kwargs",
    [
        {"symbol": "INVALID SYMBOL!"},
        {"symbol": "TOOLONGSYMBOL1"},
        {"budget": Decimal("0")},
        {"initial_price": Decimal("-1")},
        {"base_ratio": Decimal("0")},
        {"base_ratio": Decimal("1.01")},
        {"grid_step_atr_mult": Decimal("0")},
        {"trail_buffer_atr_mult": Decimal("-0.01")},
        {"take_profit_atr_mult": Decimal("0")},
        {"max_depth_atr_mult": Decimal("0")},
        {"realized_profit": Decimal("-1")},
        {"base_profit_pool": Decimal("-0.01")},
        {"atr_14_pct": Decimal("0")},
        {"atr_14_pct": Decimal("1")},
        {"atr_50_pct": Decimal("0")},
        {"atr_50_pct": Decimal("1")},
        {"current_price": Decimal("0")},
        {
            "holdings": (
                HoldingLotInput(type="base", price=Decimal("100"), shares=10),
                HoldingLotInput(type="base", price=Decimal("95"), shares=5),
            )
        },
        {"holdings": (HoldingLotInput(type="grid", price=Decimal("100"), shares=0),)},
    ],
)
def test_strategy_validation_rejects_invalid_inputs(kwargs: dict[str, Any]) -> None:
    base_params: dict[str, Any] = {
        "symbol": "AAPL",
        "budget": Decimal("10000"),
        "initial_price": Decimal("100"),
        "base_ratio": Decimal("0.3"),
        "grid_step_atr_mult": Decimal("0.6"),
        "trail_buffer_atr_mult": Decimal("0.1"),
        "take_profit_atr_mult": Decimal("0.5"),
        "max_depth_atr_mult": Decimal("6"),
        "atr_14_pct": Decimal("0.025"),
        "atr_50_pct": Decimal("0.02"),
    }
    base_params.update(kwargs)
    with pytest.raises(ValidationError):
        compute_strategy(StrategyInput(**base_params))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (Decimal("0.002567"), Decimal("0.0026")),
        (Decimal("0.002549"), Decimal("0.0025")),
        (Decimal("0.00255"), Decimal("0.0026")),  # banker's rounding -> even
        (Decimal("0.00245"), Decimal("0.0024")),  # banker's rounding -> even
        (Decimal("0.00004"), Decimal("0.0000")),
        (Decimal("0"), Decimal("0.0000")),
    ],
)
def test_round_trail_pct_bankers_rounding(raw: Decimal, expected: Decimal) -> None:
    assert round_trail_pct(raw) == expected


def test_trail_buffer_rounded_before_downstream_calculations() -> None:
    # trail_buffer_atr_mult * atr_14_pct = 0.1 * 0.0255 = 0.00255 -> banker's rounding to 0.0026 (0.26%)
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("100000"),
            initial_price=Decimal("1000"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.0255"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="lot-1", type="base", price=Decimal("1000"), shares=30),
                HoldingLotInput(id="lot-2", type="grid", price=Decimal("970"), shares=25),
            ),
        )
    )

    assert result.params_summary.trail_buffer_pct == Decimal("0.002600")

    grid_lot = result.holdings[1]
    assert grid_lot.take_profit_price == Decimal("982.37")
    assert grid_lot.take_profit_trail_pct == Decimal("0.002600")
    assert grid_lot.reverse_buy is not None
    assert grid_lot.reverse_buy.buy_trigger_price == Decimal("952.90")
    assert grid_lot.reverse_buy.buy_trail_pct == Decimal("0.002600")
    # 952.90 * (1 + 0.0026) = 955.37754 -> 955.38 (raw 0.00255 would give 955.33)
    assert grid_lot.reverse_buy.buy_max_price == Decimal("955.38")

    assert result.dashboard.anchor_price == Decimal("1000.00")
    assert len(result.future_grid) == 1
    level_2 = result.future_grid[0]
    assert level_2.level == 2
    assert level_2.buy_trigger_price == Decimal("940.90")
    assert level_2.buy_trail_pct == Decimal("0.002600")
    # 940.90 * (1 + 0.0026) = 943.34634 -> 943.35 (raw 0.00255 would give 943.30)
    assert level_2.buy_max_price == Decimal("943.35")
    assert level_2.buy_shares == 48
    # 54250 + 48 * 940.90 * (1 + 0.0013) = 99471.91216 -> 99471.91 (raw 0.00255 would give 99470.78)
    assert level_2.cumulative_investment == Decimal("99471.91")
    assert level_2.reverse_sell.sell_trail_pct == Decimal("0.002600")


def test_trail_buffer_rounded_affects_buy_shares_denominator() -> None:
    # filled_grid_count=1 -> level=2, buy_trigger_price = 100 * 0.97^2 = 94.09, level_budget = 2043.32 - 1100 = 943.32
    # With raw trail_buffer_pct=0.00255: 943.32 / (94.09 * 1.00255) = 10.00022 -> buy_shares = 10
    # With rounded trail_buffer_pct=0.0026: 943.32 / (94.09 * 1.0026) = 9.99972 -> buy_shares = 9
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("2043.32"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.0255"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="lot-1", type="base", price=Decimal("100"), shares=10),
                HoldingLotInput(id="lot-2", type="grid", price=Decimal("100"), shares=1),
            ),
        )
    )

    assert result.params_summary.trail_buffer_pct == Decimal("0.002600")
    assert len(result.future_grid) == 1
    assert result.future_grid[0].level == 2
    assert result.future_grid[0].buy_trigger_price == Decimal("94.09")
    assert result.future_grid[0].buy_shares == 9


def test_cumulative_pool_prevents_double_spending_and_keeps_future_grid_independent() -> None:
    # Input grid lots in descending price order (high take-profit first, low take-profit second).
    # Lower TP (98.43) sells first, retains 1 share, leaving 4.77 in the pool.
    # Higher TP (98.94) receives 4.76541 + 13.0659 = 17.83 -> retains 0 shares (no double spending).
    # Future grid reverse_sell still starts independently from base_profit_pool=90.
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("20000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("6"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            base_profit_pool=Decimal("90"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="grid-hi", type="grid", price=Decimal("97.00"), shares=25),
                HoldingLotInput(id="grid-lo", type="grid", price=Decimal("96.50"), shares=25),
            ),
        )
    )

    # Original order preserved in output
    assert [lot.id for lot in result.holdings] == ["base-1", "grid-hi", "grid-lo"]
    _, grid_hi, grid_lo = result.holdings

    assert grid_lo.take_profit_price == Decimal("98.43")
    assert grid_lo.expected_profit == Decimal("43.33")
    assert grid_lo.retain_shares == 1
    assert grid_lo.sell_shares == 24
    assert grid_lo.projected_base_pool == Decimal("4.77")
    assert grid_lo.reverse_buy is not None
    assert grid_lo.reverse_buy.shares == 24

    assert grid_hi.take_profit_price == Decimal("98.94")
    assert grid_hi.expected_profit == Decimal("43.55")
    assert grid_hi.retain_shares == 0
    assert grid_hi.sell_shares == 25
    assert grid_hi.projected_base_pool == Decimal("17.83")
    assert grid_hi.reverse_buy is not None
    assert grid_hi.reverse_buy.shares == 25

    # Future grid L3 (filled_grid_count=2 -> level=3) independently uses initial base_profit_pool=90
    # (not running_pool=17.83): buy_trigger_price=91.27, buy_shares=10, take_profit_price=93.10,
    # estimated_exit_price=92.9138 -> expected_profit=16.44, available_base_pool=94.93 -> retains 1 share,
    # post-retain balance=2.02
    assert len(result.future_grid) == 8
    level_3 = result.future_grid[0]
    assert level_3.level == 3
    assert level_3.buy_trigger_price == Decimal("91.27")
    assert level_3.buy_shares == 10
    assert level_3.reverse_sell.expected_profit == Decimal("16.44")
    assert level_3.reverse_sell.projected_base_pool == Decimal("2.02")
    assert level_3.reverse_sell.retain_shares == 1
    assert level_3.reverse_sell.sell_shares == 9


def test_cumulative_pool_accumulates_across_lots_to_unlock_retain_share() -> None:
    # With base_profit_pool=80, neither grid-lo nor grid-hi alone reaches 1 share,
    # but accumulating grid-lo (80 + 13.00 = 93.00) -> grid-hi (93.00 + 13.07 = 106.06 >= 98.74)
    # unlocks 1 retain share on grid-hi with post-retain balance 7.32.
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("20000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("6"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            base_profit_pool=Decimal("80"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="grid-hi", type="grid", price=Decimal("97.00"), shares=25),
                HoldingLotInput(id="grid-lo", type="grid", price=Decimal("96.50"), shares=25),
            ),
        )
    )

    _, grid_hi, grid_lo = result.holdings
    assert grid_lo.retain_shares == 0
    assert grid_lo.sell_shares == 25
    assert grid_lo.projected_base_pool == Decimal("93.00")

    assert grid_hi.retain_shares == 1
    assert grid_hi.sell_shares == 24
    assert grid_hi.projected_base_pool == Decimal("7.32")


def test_cumulative_pool_equal_tp_breaks_tie_by_input_order() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("20000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("6"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            base_profit_pool=Decimal("90"),
            holdings=(
                HoldingLotInput(id="grid-first", type="grid", price=Decimal("96.50"), shares=25),
                HoldingLotInput(id="grid-second", type="grid", price=Decimal("96.50"), shares=25),
            ),
        )
    )

    first, second = result.holdings
    assert first.id == "grid-first"
    assert first.retain_shares == 1
    assert first.projected_base_pool == Decimal("4.77")

    assert second.id == "grid-second"
    assert second.retain_shares == 0
    assert second.projected_base_pool == Decimal("17.76")


def test_bankers_rounding_on_grid_price() -> None:
    # 96.50 * 0.97 = 93.605 -> 93.60 (round to even)
    # 95.50 * 0.97 = 92.635 -> 92.64 (round to even)
    result_even_down = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("96.50"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("0.6"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
        )
    )
    assert result_even_down.future_grid[0].buy_trigger_price == Decimal("93.60")

    result_even_up = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("95.50"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("0.6"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
        )
    )
    assert result_even_up.future_grid[0].buy_trigger_price == Decimal("92.64")


def test_fixed_anchor_ignores_base_weighted_cost_after_settlement() -> None:
    # After settling all grid lots with retain_shares=1, base lot cost shifted to 99.95,
    # but anchor_price stays fixed at initial_price=100.00 and future grid starts at level=1..3.
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100.00"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.8"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            realized_profit=Decimal("48.25"),
            base_profit_pool=Decimal("6.04"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("99.95"), shares=31),
            ),
        )
    )

    assert result.mode == "rebalance"
    assert result.filled_grid_count == 0
    assert result.params_summary.total_grid_levels == 3
    assert result.params_summary.remaining_grid_levels == 3
    assert result.dashboard.anchor_price == Decimal("100.00")
    assert [grid_level.level for grid_level in result.future_grid] == [1, 2, 3]
    assert [grid_level.buy_trigger_price for grid_level in result.future_grid] == [
        Decimal("97.00"),
        Decimal("94.09"),
        Decimal("91.27"),
    ]


def test_rebalance_strict_fixed_levels_no_filtering_on_gap_down_or_overlap() -> None:
    # Gap-down / slippage: filled_grid_count=1 grid lot filled at 88.00 (below L2=94.09, L3=91.27, L4=88.53).
    # Future grid strictly emits level=2..4 at fixed coordinates without filtering or deduplication.
    result_gap = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100.00"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("2.4"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("100.00"), shares=30),
                HoldingLotInput(id="grid-gap", type="grid", price=Decimal("88.00"), shares=25),
            ),
            current_price=Decimal("90.00"),
        )
    )

    assert result_gap.filled_grid_count == 1
    assert result_gap.params_summary.total_grid_levels == 4
    assert result_gap.params_summary.remaining_grid_levels == 3
    assert result_gap.dashboard.anchor_price == Decimal("100.00")
    assert [grid_level.level for grid_level in result_gap.future_grid] == [2, 3, 4]
    assert [grid_level.buy_trigger_price for grid_level in result_gap.future_grid] == [
        Decimal("94.09"),
        Decimal("91.27"),
        Decimal("88.53"),
    ]
    assert [grid_level.breached for grid_level in result_gap.future_grid] == [True, True, False]

    # Partial take-profit overlap: L1 settled, only L2 (94.09) remains -> filled_grid_count=1,
    # next future grid still emits level=2 at 94.09 without skipping duplicate price.
    result_overlap = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100.00"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.8"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("100.00"), shares=30),
                HoldingLotInput(id="grid-l2", type="grid", price=Decimal("94.09"), shares=25),
            ),
        )
    )

    assert result_overlap.dashboard.anchor_price == Decimal("100.00")
    assert [grid_level.level for grid_level in result_overlap.future_grid] == [2, 3]
    assert [grid_level.buy_trigger_price for grid_level in result_overlap.future_grid] == [
        Decimal("94.09"),
        Decimal("91.27"),
    ]


def test_rebalance_grid_only_without_base_uses_initial_price_anchor() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100.00"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.8"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="grid-1", type="grid", price=Decimal("92.00"), shares=25),
            ),
        )
    )

    assert result.mode == "rebalance"
    assert result.filled_grid_count == 1
    assert result.dashboard.anchor_price == Decimal("100.00")
    assert [grid_level.level for grid_level in result.future_grid] == [2, 3]
    assert [grid_level.buy_trigger_price for grid_level in result.future_grid] == [
        Decimal("94.09"),
        Decimal("91.27"),
    ]


def test_buy_stop_limit_price_uses_rounded_max_price_and_handles_zero_trail() -> None:
    # Verify stop limit price = round_price(buy_max_price * (1 + stop_limit_slippage_pct)) using rounded buy_max_price.
    # For initial_price=100.00, grid_step_pct=0.03 (buy_trigger_price=97.00), trail_buffer_pct=0.0045,
    # stop_limit_slippage_pct = 0.05 * 0.045 = 0.00225:
    # buy_max_price = round_price(97.00 * 1.0045) = round_price(97.4365) = 97.44
    # From rounded buy_max_price: round_price(97.44 * 1.00225) = round_price(97.65924) = 97.66
    result_rounded_chain = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100.00"),
            base_ratio=Decimal("0.30"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            stop_limit_slippage_atr_mult=Decimal("0.05"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("0.6"),
            atr_14_pct=Decimal("0.045"),
            atr_50_pct=Decimal("0.05"),
        )
    )
    assert result_rounded_chain.params_summary.trail_buffer_pct == Decimal("0.004500")
    assert result_rounded_chain.params_summary.stop_limit_slippage_pct == Decimal("0.002250")
    level_1 = result_rounded_chain.future_grid[0]
    assert level_1.buy_trigger_price == Decimal("97.00")
    assert level_1.buy_max_price == Decimal("97.44")
    assert level_1.buy_stop_limit_price == Decimal("97.66")

    result = compute_strategy(
        StrategyInput(
            symbol="NVDA",
            budget=Decimal("8500"),
            initial_price=Decimal("134.39"),
            base_ratio=Decimal("0.30"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0.1"),
            stop_limit_slippage_atr_mult=Decimal("0.05"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("6"),
            atr_14_pct=Decimal("0.085085"),
            atr_50_pct=Decimal("0.068424"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("134.39"), shares=19),
                HoldingLotInput(id="grid-1", type="grid", price=Decimal("128.57"), shares=2),
            ),
        )
    )
    # trail_buffer_pct = round_trail_pct(0.1 * 0.085085) = 0.0085
    # stop_limit_slippage_pct = 0.05 * 0.085085 = 0.00425425
    assert result.params_summary.trail_buffer_pct == Decimal("0.008500")
    assert result.params_summary.stop_limit_slippage_pct == Decimal("0.004254")
    grid_lot = result.holdings[1]
    assert grid_lot.reverse_buy is not None
    # buy_trigger = 127.20, buy_max = round(127.20 * 1.0085) = 128.28,
    # buy_stop_limit = round(128.28 * 1.00425425) = round(128.82573519) = 128.83
    assert grid_lot.reverse_buy.buy_max_price == Decimal("128.28")
    assert grid_lot.reverse_buy.buy_stop_limit_price == Decimal("128.83")

    # Future grid level=2: buy_trigger_price=121.02, buy_max_price=round(121.02 * 1.0085)=122.05,
    # buy_stop_limit_price=round(122.05 * 1.00425425)=round(122.5692312125)=122.57
    level_2 = result.future_grid[0]
    assert level_2.level == 2
    assert level_2.buy_trigger_price == Decimal("121.02")
    assert level_2.buy_max_price == Decimal("122.05")
    assert level_2.buy_stop_limit_price == Decimal("122.57")

    # Zero trail buffer and zero stop-limit slippage:
    # stop limit equals max price equals trigger price
    result_zero_trail = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100"),
            base_ratio=Decimal("0.3"),
            grid_step_atr_mult=Decimal("0.6"),
            trail_buffer_atr_mult=Decimal("0"),
            stop_limit_slippage_atr_mult=Decimal("0"),
            take_profit_atr_mult=Decimal("0.5"),
            max_depth_atr_mult=Decimal("1.2"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
            holdings=(
                HoldingLotInput(id="base-1", type="base", price=Decimal("100"), shares=30),
                HoldingLotInput(id="grid-1", type="grid", price=Decimal("97"), shares=25),
            ),
        )
    )
    assert result_zero_trail.params_summary.trail_buffer_pct == Decimal("0.000000")
    assert result_zero_trail.params_summary.stop_limit_slippage_pct == Decimal("0.000000")
    reverse_buy = result_zero_trail.holdings[1].reverse_buy
    assert reverse_buy is not None
    assert (
        reverse_buy.buy_stop_limit_price
        == reverse_buy.buy_max_price
        == reverse_buy.buy_trigger_price
    )
    level_zero = result_zero_trail.future_grid[0]
    assert (
        level_zero.buy_stop_limit_price == level_zero.buy_max_price == level_zero.buy_trigger_price
    )


def test_default_trail_015_and_stop_limit_slippage_005_and_validation() -> None:
    result = compute_strategy(
        StrategyInput(
            symbol="AAPL",
            budget=Decimal("10000"),
            initial_price=Decimal("100.00"),
            atr_14_pct=Decimal("0.04"),
            atr_50_pct=Decimal("0.05"),
        )
    )
    # Default trail_buffer_atr_mult=0.15 -> 0.15 * 0.04 = 0.0060
    # Default stop_limit_slippage_atr_mult=0.05 -> 0.05 * 0.04 = 0.0020
    assert result.params_summary.trail_buffer_pct == Decimal("0.006000")
    assert result.params_summary.stop_limit_slippage_pct == Decimal("0.002000")
    level_1 = result.future_grid[0]
    # buy_trigger = 97.00, buy_max = round(97.00 * 1.006) = 97.58,
    # buy_stop_limit = round(97.58 * 1.002) = 97.78
    assert level_1.buy_trigger_price == Decimal("97.00")
    assert level_1.buy_max_price == Decimal("97.58")
    assert level_1.buy_stop_limit_price == Decimal("97.78")

    with pytest.raises(ValidationError, match="stop_limit_slippage_atr_mult"):
        compute_strategy(
            StrategyInput(
                symbol="AAPL",
                budget=Decimal("10000"),
                initial_price=Decimal("100.00"),
                stop_limit_slippage_atr_mult=Decimal("-0.01"),
                atr_14_pct=Decimal("0.04"),
                atr_50_pct=Decimal("0.05"),
            )
        )
