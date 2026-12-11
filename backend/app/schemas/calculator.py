"""Calculator API request and response schemas."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalInput, StrictIntInput, WarningSchema


class LotInputSchema(BaseModel):
    id: str | None = None
    type: Literal["base", "grid"]
    price: DecimalInput
    shares: StrictIntInput
    filled_at: str | None = None
    note: str | None = None


class CalculatorComputeRequest(BaseModel):
    symbol: str
    budget: DecimalInput
    initial_price: DecimalInput
    base_ratio: DecimalInput = Decimal("0.30")
    grid_step_atr_mult: DecimalInput = Decimal("0.6")
    trail_buffer_atr_mult: DecimalInput = Decimal("0.15")
    stop_limit_slippage_atr_mult: DecimalInput = Decimal("0.05")
    take_profit_atr_mult: DecimalInput = Decimal("0.5")
    max_depth_atr_mult: DecimalInput = Decimal("6")
    realized_profit: DecimalInput = Decimal("0")
    base_profit_pool: DecimalInput = Decimal("0")
    atr_14_pct: DecimalInput
    atr_50_pct: DecimalInput
    holdings: list[LotInputSchema] = Field(default_factory=list)
    current_price: DecimalInput | None = None


class ReverseBuySchema(BaseModel):
    buy_trigger_price: str
    buy_trail_pct: str
    buy_max_price: str
    buy_stop_limit_price: str
    shares: int


class ComputedLotSchema(BaseModel):
    id: str | None
    type: Literal["base", "grid"]
    price: str
    shares: int
    filled_at: str | None
    note: str | None
    take_profit_price: str | None
    take_profit_trail_pct: str | None
    take_profit_reached: bool | None
    expected_profit: str | None
    projected_base_pool: str | None
    retain_shares: int
    sell_shares: int
    reverse_buy: ReverseBuySchema | None


class ReverseSellSchema(BaseModel):
    sell_trigger_price: str
    sell_trail_pct: str
    expected_profit: str
    projected_base_pool: str
    retain_shares: int
    sell_shares: int


class FutureGridLevelSchema(BaseModel):
    level: int
    buy_trigger_price: str
    buy_trail_pct: str
    buy_max_price: str
    buy_stop_limit_price: str
    buy_shares: int
    cumulative_investment: str
    take_profit_price: str
    breached: bool | None
    reverse_sell: ReverseSellSchema


class StrategyParamsSummarySchema(BaseModel):
    effective_atr_pct: str
    grid_step_pct: str
    trail_buffer_pct: str
    stop_limit_slippage_pct: str
    take_profit_pct: str
    total_grid_levels: int
    remaining_grid_levels: int
    max_safe_drop_pct: str


class StrategyDashboardSchema(BaseModel):
    total_shares: int
    base_shares: int
    grid_shares: int
    average_cost: str | None
    budget: str
    realized_profit: str
    effective_budget: str
    base_profit_pool: str
    invested_capital: str
    remaining_cash: str
    utilization_pct: str
    remaining_coverage_pct: str
    anchor_price: str | None
    warnings: list[WarningSchema]


class CalculatorComputeResponse(BaseModel):
    symbol: str
    mode: Literal["new", "rebalance"]
    params_summary: StrategyParamsSummarySchema
    dashboard: StrategyDashboardSchema
    holdings: list[ComputedLotSchema]
    future_grid: list[FutureGridLevelSchema]
