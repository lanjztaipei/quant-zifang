import { describe, expect, it } from "vitest";
import {
  computeSettlementPreview,
  suggestTakeProfitPrice,
} from "./settlementPreview";

describe("settlementPreview utilities", () => {
  it("computes auto retain shares and merges weighted average cost into existing base lot", () => {
    const outcome = computeSettlementPreview({
      lotType: "grid",
      lotPrice: "100.00",
      lotShares: 10,
      exitPrice: "120.00",
      retainSharesOverride: "",
      baseRatio: "0.30",
      realizedProfit: "500.00",
      baseProfitPool: "100.00",
      existingBaseShares: 20,
      existingBasePrice: "105.00",
    });

    expect(outcome.ok).toBe(true);
    if (!outcome.ok) return;

    // realizedGain = 10 * (120 - 100) = 200.00
    // profitToBasePool = 200 * 0.30 = 60.00
    // availableBasePool = 100 + 60 = 160.00 -> floor(160 / 120) = 1 share retained
    // newBaseProfitPool = 160 - 120 = 40.00
    // newBaseShares = 20 + 1 = 21, newBasePrice = (20*105 + 1*120) / 21 = 2220 / 21 = 105.71
    expect(outcome.preview.realizedGain).toBe("200.00");
    expect(outcome.preview.autoRetainShares).toBe(1);
    expect(outcome.preview.retainShares).toBe(1);
    expect(outcome.preview.sellShares).toBe(9);
    expect(outcome.preview.newRealizedProfit).toBe("700.00");
    expect(outcome.preview.newBaseProfitPool).toBe("40.00");
    expect(outcome.preview.newBaseShares).toBe(21);
    expect(outcome.preview.newBasePrice).toBe("105.71");
    expect(outcome.preview.createsNewBaseLot).toBe(false);
  });

  it("creates a new base lot preview when no base lot currently exists", () => {
    const outcome = computeSettlementPreview({
      lotType: "grid",
      lotPrice: "50.00",
      lotShares: 10,
      exitPrice: "60.00",
      retainSharesOverride: "",
      baseRatio: "0.50",
      realizedProfit: "0.00",
      baseProfitPool: "20.00",
      existingBaseShares: null,
      existingBasePrice: null,
    });

    expect(outcome.ok).toBe(true);
    if (!outcome.ok) return;
    // gain = 100, toPool = 50, available = 70 -> retain 1 @ 60, pool left = 10
    expect(outcome.preview.retainShares).toBe(1);
    expect(outcome.preview.sellShares).toBe(9);
    expect(outcome.preview.newBaseShares).toBe(1);
    expect(outcome.preview.newBasePrice).toBe("60.00");
    expect(outcome.preview.createsNewBaseLot).toBe(true);
  });

  it("rejects exit_price <= lotPrice and excessive manual retain_shares", () => {
    const badExit = computeSettlementPreview({
      lotType: "grid",
      lotPrice: "100.00",
      lotShares: 10,
      exitPrice: "100.00",
      retainSharesOverride: "",
      baseRatio: "0.30",
      realizedProfit: "0.00",
      baseProfitPool: "0.00",
      existingBaseShares: null,
      existingBasePrice: null,
    });
    expect(badExit.ok).toBe(false);

    const overRetain = computeSettlementPreview({
      lotType: "grid",
      lotPrice: "100.00",
      lotShares: 10,
      exitPrice: "120.00",
      retainSharesOverride: "2",
      baseRatio: "0.30",
      realizedProfit: "0.00",
      baseProfitPool: "100.00",
      existingBaseShares: null,
      existingBasePrice: null,
    });
    expect(overRetain.ok).toBe(false);
  });

  it("suggests take-profit price based on ATR14% and take_profit_atr_mult", () => {
    // 225.96 * (1 + 0.5 * 0.0185) = 225.96 * 1.00925 = 228.05013 -> 228.05
    expect(suggestTakeProfitPrice("225.96", "0.5", "0.018500")).toBe("228.05");
  });

  it("supports explicit zero retain_shares override (sell all)", () => {
    const outcome = computeSettlementPreview({
      lotType: "grid",
      lotPrice: "100.00",
      lotShares: 10,
      exitPrice: "120.00",
      retainSharesOverride: "0",
      baseRatio: "0.30",
      realizedProfit: "500.00",
      baseProfitPool: "100.00",
      existingBaseShares: 20,
      existingBasePrice: "105.00",
    });

    expect(outcome.ok).toBe(true);
    if (!outcome.ok) return;
    expect(outcome.preview.autoRetainShares).toBe(1);
    expect(outcome.preview.retainShares).toBe(0);
    expect(outcome.preview.sellShares).toBe(10);
    expect(outcome.preview.newBaseProfitPool).toBe("160.00");
    expect(outcome.preview.newBaseShares).toBe(20);
    expect(outcome.preview.newBasePrice).toBe("105.00");
  });
});
