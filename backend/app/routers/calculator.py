"""Stateless VAG Grid calculator route."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.decimal_utils import fmt_price, fmt_ratio
from app.core.strategy import HoldingLotInput, StrategyInput, compute_strategy
from app.schemas.calculator import (
    CalculatorComputeRequest,
    CalculatorComputeResponse,
    ComputedLotSchema,
    FutureGridLevelSchema,
    ReverseBuySchema,
    ReverseSellSchema,
    StrategyDashboardSchema,
    StrategyParamsSummarySchema,
)
from app.schemas.common import WarningSchema

router = APIRouter(prefix="/calculator", tags=["calculator"])


@router.post("/compute", response_model=CalculatorComputeResponse)
def calculator_compute(payload: CalculatorComputeRequest) -> CalculatorComputeResponse:
    strategy_input = StrategyInput(
        symbol=payload.symbol,
        budget=payload.budget,
        initial_price=payload.initial_price,
        base_ratio=payload.base_ratio,
        grid_step_atr_mult=payload.grid_step_atr_mult,
        trail_buffer_atr_mult=payload.trail_buffer_atr_mult,
        stop_limit_slippage_atr_mult=payload.stop_limit_slippage_atr_mult,
        take_profit_atr_mult=payload.take_profit_atr_mult,
        max_depth_atr_mult=payload.max_depth_atr_mult,
        realized_profit=payload.realized_profit,
        base_profit_pool=payload.base_profit_pool,
        atr_14_pct=payload.atr_14_pct,
        atr_50_pct=payload.atr_50_pct,
        holdings=tuple(
            HoldingLotInput(
                id=lot.id,
                type=lot.type,
                price=lot.price,
                shares=lot.shares,
                filled_at=lot.filled_at,
                note=lot.note,
            )
            for lot in payload.holdings
        ),
        current_price=payload.current_price,
    )
    result = compute_strategy(strategy_input)

    params_summary = result.params_summary
    dashboard = result.dashboard
    return CalculatorComputeResponse(
        symbol=result.symbol,
        mode=result.mode,
        params_summary=StrategyParamsSummarySchema(
            effective_atr_pct=fmt_ratio(params_summary.effective_atr_pct),
            grid_step_pct=fmt_ratio(params_summary.grid_step_pct),
            trail_buffer_pct=fmt_ratio(params_summary.trail_buffer_pct),
            stop_limit_slippage_pct=fmt_ratio(params_summary.stop_limit_slippage_pct),
            take_profit_pct=fmt_ratio(params_summary.take_profit_pct),
            total_grid_levels=params_summary.total_grid_levels,
            remaining_grid_levels=params_summary.remaining_grid_levels,
            max_safe_drop_pct=fmt_ratio(params_summary.max_safe_drop_pct),
        ),
        dashboard=StrategyDashboardSchema(
            total_shares=dashboard.total_shares,
            base_shares=dashboard.base_shares,
            grid_shares=dashboard.grid_shares,
            average_cost=(
                fmt_price(dashboard.average_cost) if dashboard.average_cost is not None else None
            ),
            budget=fmt_price(dashboard.budget),
            realized_profit=fmt_price(dashboard.realized_profit),
            effective_budget=fmt_price(dashboard.effective_budget),
            base_profit_pool=fmt_price(dashboard.base_profit_pool),
            invested_capital=fmt_price(dashboard.invested_capital),
            remaining_cash=fmt_price(dashboard.remaining_cash),
            utilization_pct=fmt_ratio(dashboard.utilization_pct),
            remaining_coverage_pct=fmt_ratio(dashboard.remaining_coverage_pct),
            anchor_price=(
                fmt_price(dashboard.anchor_price) if dashboard.anchor_price is not None else None
            ),
            warnings=[
                WarningSchema(code=warning.code, message=warning.message)
                for warning in dashboard.warnings
            ],
        ),
        holdings=[
            ComputedLotSchema(
                id=lot.id,
                type=lot.type,
                price=fmt_price(lot.price),
                shares=lot.shares,
                filled_at=lot.filled_at,
                note=lot.note,
                take_profit_price=(
                    fmt_price(lot.take_profit_price) if lot.take_profit_price is not None else None
                ),
                take_profit_trail_pct=(
                    fmt_ratio(lot.take_profit_trail_pct)
                    if lot.take_profit_trail_pct is not None
                    else None
                ),
                take_profit_reached=lot.take_profit_reached,
                expected_profit=(
                    fmt_price(lot.expected_profit) if lot.expected_profit is not None else None
                ),
                projected_base_pool=(
                    fmt_price(lot.projected_base_pool)
                    if lot.projected_base_pool is not None
                    else None
                ),
                retain_shares=lot.retain_shares,
                sell_shares=lot.sell_shares,
                reverse_buy=(
                    ReverseBuySchema(
                        buy_trigger_price=fmt_price(lot.reverse_buy.buy_trigger_price),
                        buy_trail_pct=fmt_ratio(lot.reverse_buy.buy_trail_pct),
                        buy_max_price=fmt_price(lot.reverse_buy.buy_max_price),
                        buy_stop_limit_price=fmt_price(lot.reverse_buy.buy_stop_limit_price),
                        shares=lot.reverse_buy.shares,
                    )
                    if lot.reverse_buy is not None
                    else None
                ),
            )
            for lot in result.holdings
        ],
        future_grid=[
            FutureGridLevelSchema(
                level=grid_level.level,
                buy_trigger_price=fmt_price(grid_level.buy_trigger_price),
                buy_trail_pct=fmt_ratio(grid_level.buy_trail_pct),
                buy_max_price=fmt_price(grid_level.buy_max_price),
                buy_stop_limit_price=fmt_price(grid_level.buy_stop_limit_price),
                buy_shares=grid_level.buy_shares,
                cumulative_investment=fmt_price(grid_level.cumulative_investment),
                take_profit_price=fmt_price(grid_level.take_profit_price),
                breached=grid_level.breached,
                reverse_sell=ReverseSellSchema(
                    sell_trigger_price=fmt_price(grid_level.reverse_sell.sell_trigger_price),
                    sell_trail_pct=fmt_ratio(grid_level.reverse_sell.sell_trail_pct),
                    expected_profit=fmt_price(grid_level.reverse_sell.expected_profit),
                    projected_base_pool=fmt_price(grid_level.reverse_sell.projected_base_pool),
                    retain_shares=grid_level.reverse_sell.retain_shares,
                    sell_shares=grid_level.reverse_sell.sell_shares,
                ),
            )
            for grid_level in result.future_grid
        ],
    )
