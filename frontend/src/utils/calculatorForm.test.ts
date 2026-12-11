import { describe, expect, it } from "vitest";
import type { HoldingResponse } from "../types/api";
import {
  buildComputeRequest,
  DEFAULT_CALCULATOR_FORM,
  formFromHolding,
  pctInputToRatio,
  ratioToPctInput,
} from "./calculatorForm";

describe("calculatorForm utilities", () => {
  it("converts ratios and percentage inputs without floating point drift", () => {
    expect(ratioToPctInput("0.018500")).toBe("1.85");
    expect(ratioToPctInput("0.30")).toBe("30");
    expect(pctInputToRatio("1.85")).toBe("0.018500");
    expect(pctInputToRatio("30")).toBe("0.300000");
    expect(pctInputToRatio("")).toBeNull();
  });

  it("maps HoldingResponse into CalculatorFormState", () => {
    const holding: HoldingResponse = {
      symbol: "AAPL",
      budget: "20000.00",
      initial_price: "228.50",
      base_ratio: "0.30",
      grid_step_atr_mult: "0.6",
      trail_buffer_atr_mult: "0.15",
      stop_limit_slippage_atr_mult: "0.05",
      take_profit_atr_mult: "0.5",
      max_depth_atr_mult: "6",
      realized_profit: "485.60",
      base_profit_pool: "145.68",
      atr_14_pct: "0.018500",
      atr_50_pct: "0.017200",
      atr_source: "fetched",
      atr_date: "2026-11-20",
      lots: [],
    };
    const form = formFromHolding(holding, "230.00");
    expect(form.symbol).toBe("AAPL");
    expect(form.base_ratio_pct).toBe("30");
    expect(form.trail_buffer_atr_mult).toBe("0.15");
    expect(form.stop_limit_slippage_atr_mult).toBe("0.05");
    expect(form.atr_14_pct_input).toBe("1.85");
    expect(form.atr_50_pct_input).toBe("1.72");
    expect(form.current_price).toBe("230.00");
  });

  it("builds compute request and respects simulateNewMode flag", () => {
    const lots = [{ id: "lot-1", type: "base" as const, price: "220.00", shares: 27 }];
    const rebalance = buildComputeRequest(DEFAULT_CALCULATOR_FORM, lots, false);
    expect(rebalance.error).toBeNull();
    expect(rebalance.request?.holdings).toHaveLength(1);
    expect(rebalance.request?.trail_buffer_atr_mult).toBe("0.15");
    expect(rebalance.request?.stop_limit_slippage_atr_mult).toBe("0.05");
    expect(rebalance.request?.atr_14_pct).toBe("0.020000");

    const simulatedNew = buildComputeRequest(DEFAULT_CALCULATOR_FORM, lots, true);
    expect(simulatedNew.error).toBeNull();
    expect(simulatedNew.request?.holdings).toHaveLength(0);
  });
});
