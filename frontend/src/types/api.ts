/**
 * TypeScript API contracts strictly aligned with `docs/backend-spec.md`
 * and FastAPI Pydantic schemas (`backend/app/schemas/*.py`).
 *
 * All monetary, price, and ratio values returned by the backend are exact
 * decimal strings to preserve Decimal precision across JSON boundaries.
 */

export type DecimalString = string;

export type AppMode = "demo" | "self_hosted";
export type BrokerName = "mock" | "ibkr";
export type BrokerMode = "mock" | "paper" | "live";

export type LotType = "base" | "grid";
export type AtrSource = "fetched" | "manual";
export type StrategyMode = "new" | "rebalance";

export type OrderSide = "BUY" | "SELL";
export type OrderType = "LMT" | "STP_LMT" | "TRAIL" | "TRAIL_LMT";
export type OrderSourceKind =
  | "initial_base"
  | "future_grid_buy"
  | "holding_take_profit"
  | "reverse_buy"
  | "reverse_sell";
export type OrderStatus =
  | "draft"
  | "pending_review"
  | "submitted"
  | "filled"
  | "cancelled"
  | "rejected";
export type QueueInitialStatus = "draft" | "pending_review";

export interface WarningItem {
  code: string;
  message: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
}

export interface HealthResponse {
  status: string;
}

export interface AppMetaResponse {
  app_mode: AppMode;
  broker: BrokerName;
  demo_reset_enabled: boolean;
}

export interface DemoResetResponse {
  reset: boolean;
  symbols: string[];
}

export interface MarketDataResponse {
  symbol: string;
  trading_date: string;
  close: DecimalString;
  atr_14_pct: DecimalString;
  atr_50_pct: DecimalString;
  cache_hit: boolean;
  warnings: WarningItem[];
}

export interface LotInput {
  id?: string | null;
  type: LotType;
  price: DecimalString;
  shares: number;
  filled_at?: string | null;
  note?: string | null;
}

export interface CalculatorComputeRequest {
  symbol: string;
  budget: DecimalString;
  initial_price: DecimalString;
  base_ratio?: DecimalString;
  grid_step_atr_mult?: DecimalString;
  trail_buffer_atr_mult?: DecimalString;
  stop_limit_slippage_atr_mult?: DecimalString;
  take_profit_atr_mult?: DecimalString;
  max_depth_atr_mult?: DecimalString;
  realized_profit?: DecimalString;
  base_profit_pool?: DecimalString;
  atr_14_pct: DecimalString;
  atr_50_pct: DecimalString;
  holdings?: LotInput[];
  current_price?: DecimalString | null;
}

export interface ReverseBuy {
  buy_trigger_price: DecimalString;
  buy_trail_pct: DecimalString;
  buy_max_price: DecimalString;
  buy_stop_limit_price: DecimalString;
  shares: number;
}

export interface ComputedLot {
  id: string | null;
  type: LotType;
  price: DecimalString;
  shares: number;
  filled_at: string | null;
  note: string | null;
  take_profit_price: DecimalString | null;
  take_profit_trail_pct: DecimalString | null;
  take_profit_reached: boolean | null;
  expected_profit: DecimalString | null;
  projected_base_pool: DecimalString | null;
  retain_shares: number;
  sell_shares: number;
  reverse_buy: ReverseBuy | null;
}

export interface ReverseSell {
  sell_trigger_price: DecimalString;
  sell_trail_pct: DecimalString;
  expected_profit: DecimalString;
  projected_base_pool: DecimalString;
  retain_shares: number;
  sell_shares: number;
}

export interface FutureGridLevel {
  level: number;
  buy_trigger_price: DecimalString;
  buy_trail_pct: DecimalString;
  buy_max_price: DecimalString;
  buy_stop_limit_price: DecimalString;
  buy_shares: number;
  cumulative_investment: DecimalString;
  take_profit_price: DecimalString;
  breached: boolean | null;
  reverse_sell: ReverseSell;
}

export interface StrategyParamsSummary {
  effective_atr_pct: DecimalString;
  grid_step_pct: DecimalString;
  trail_buffer_pct: DecimalString;
  stop_limit_slippage_pct: DecimalString;
  take_profit_pct: DecimalString;
  total_grid_levels: number;
  remaining_grid_levels: number;
  max_safe_drop_pct: DecimalString;
}

export interface StrategyDashboard {
  total_shares: number;
  base_shares: number;
  grid_shares: number;
  average_cost: DecimalString | null;
  budget: DecimalString;
  realized_profit: DecimalString;
  effective_budget: DecimalString;
  base_profit_pool: DecimalString;
  invested_capital: DecimalString;
  remaining_cash: DecimalString;
  utilization_pct: DecimalString;
  remaining_coverage_pct: DecimalString;
  anchor_price: DecimalString | null;
  warnings: WarningItem[];
}

export interface CalculatorComputeResponse {
  symbol: string;
  mode: StrategyMode;
  params_summary: StrategyParamsSummary;
  dashboard: StrategyDashboard;
  holdings: ComputedLot[];
  future_grid: FutureGridLevel[];
}

export interface StoredLot {
  id: string;
  type: LotType;
  price: DecimalString;
  shares: number;
  filled_at: string | null;
  note: string | null;
}

export interface HoldingResponse {
  symbol: string;
  budget: DecimalString;
  initial_price: DecimalString;
  base_ratio: DecimalString;
  grid_step_atr_mult: DecimalString;
  trail_buffer_atr_mult: DecimalString;
  stop_limit_slippage_atr_mult: DecimalString;
  take_profit_atr_mult: DecimalString;
  max_depth_atr_mult: DecimalString;
  realized_profit: DecimalString;
  base_profit_pool: DecimalString;
  atr_14_pct: DecimalString | null;
  atr_50_pct: DecimalString | null;
  atr_source: AtrSource | null;
  atr_date: string | null;
  lots: StoredLot[];
}

export interface HoldingsListResponse {
  symbols: string[];
}

export interface UpsertHoldingRequest {
  budget: DecimalString;
  initial_price: DecimalString;
  base_ratio?: DecimalString;
  grid_step_atr_mult?: DecimalString;
  trail_buffer_atr_mult?: DecimalString;
  stop_limit_slippage_atr_mult?: DecimalString;
  take_profit_atr_mult?: DecimalString;
  max_depth_atr_mult?: DecimalString;
  realized_profit?: DecimalString;
  base_profit_pool?: DecimalString;
  atr_14_pct?: DecimalString | null;
  atr_50_pct?: DecimalString | null;
  atr_source?: AtrSource | null;
  atr_date?: string | null;
}

export interface LotMutationRequest {
  type: LotType;
  price: DecimalString;
  shares: number;
  filled_at?: string | null;
  note?: string | null;
}

export interface AddLotResponse {
  id: string;
  holding: HoldingResponse;
}

export interface DeleteHoldingResponse {
  deleted: boolean;
  symbol: string;
}

export interface SettleLotRequest {
  exit_price: DecimalString;
  retain_shares?: number | null;
}

export interface SettlementSummary {
  lot_id: string;
  exit_price: DecimalString;
  realized_gain: DecimalString;
  retain_shares: number;
  sell_shares: number;
  realized_profit: DecimalString;
  base_profit_pool: DecimalString;
}

export interface SettleLotResponse {
  settlement: SettlementSummary;
  holding: HoldingResponse;
}

export interface BrokerHealthResponse {
  broker: BrokerName;
  connected: boolean;
  mode: BrokerMode;
  stage_only: boolean;
  message: string;
}

export interface OrderDraftRequest {
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  source_kind: OrderSourceKind;
  shares: number;
  trigger_price?: DecimalString | null;
  stop_price?: DecimalString | null;
  limit_price?: DecimalString | null;
  trail_pct?: DecimalString | null;
  outside_rth?: boolean;
  source_lot_id?: string | null;
  grid_level?: number | null;
  order_group_id?: string | null;
  parent_order_id?: string | null;
  client_ref?: string | null;
  parent_client_ref?: string | null;
}

export interface OrderPreviewRequest {
  orders: OrderDraftRequest[];
}

export interface OrderPreviewItem {
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  source_kind: OrderSourceKind;
  source_lot_id: string | null;
  grid_level: number | null;
  shares: number;
  trigger_price: DecimalString | null;
  stop_price: DecimalString | null;
  limit_price: DecimalString | null;
  trail_pct: DecimalString | null;
  outside_rth: boolean;
  reference_price: DecimalString;
  estimated_notional: DecimalString;
  warnings: WarningItem[];
}

export interface OrderPreviewResponse {
  previews: OrderPreviewItem[];
  total_estimated_notional: DecimalString;
}

export interface QueueOrdersRequest {
  orders: OrderDraftRequest[];
  initial_status?: QueueInitialStatus;
}

export interface OrderIdsRequest {
  order_ids: string[];
}

export interface SubmitOrdersRequest {
  order_ids: string[];
  idempotency_key: string;
}

export interface RejectOrderRequest {
  reason: string;
}

export interface SimulateFillRequest {
  filled_price?: DecimalString | null;
  filled_shares?: number | null;
}

export interface OrderResponse {
  id: string;
  order_group_id: string | null;
  parent_order_id: string | null;
  broker_name: BrokerName;
  broker_order_id: string | null;
  idempotency_key: string | null;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  source_kind: OrderSourceKind;
  source_lot_id: string | null;
  grid_level: number | null;
  shares: number;
  trigger_price: DecimalString | null;
  stop_price: DecimalString | null;
  limit_price: DecimalString | null;
  trail_pct: DecimalString | null;
  outside_rth: boolean;
  estimated_notional: DecimalString | null;
  status: OrderStatus;
  filled_price: DecimalString | null;
  filled_shares: number | null;
  rejection_reason: string | null;
  created_at: string;
  reviewed_at: string | null;
  submitted_at: string | null;
  filled_at: string | null;
  cancelled_at: string | null;
  updated_at: string;
}

export interface OrdersListResponse {
  orders: OrderResponse[];
}

export interface SubmitOrdersResponse {
  idempotency_key: string;
  idempotent_replay: boolean;
  orders: OrderResponse[];
}
