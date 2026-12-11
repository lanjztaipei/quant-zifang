import Decimal from "decimal.js";
import type { DecimalString, LotType } from "../types/api";

const CalcDecimal = Decimal.clone({
  precision: 40,
  rounding: Decimal.ROUND_HALF_EVEN,
});

function roundPrice(val: Decimal): Decimal {
  return val.toDecimalPlaces(2, Decimal.ROUND_HALF_EVEN);
}

/**
 * Mirrors backend `floor_int`: quantize to 10 decimal places with ROUND_HALF_EVEN,
 * then take floor to avoid floating/repeating-decimal boundary artifacts.
 */
function floorInt(val: Decimal): number {
  return val
    .toDecimalPlaces(10, Decimal.ROUND_HALF_EVEN)
    .toDecimalPlaces(0, Decimal.ROUND_FLOOR)
    .toNumber();
}

export interface SettlementPreviewInput {
  lotType: LotType;
  lotPrice: DecimalString;
  lotShares: number;
  exitPrice: string;
  retainSharesOverride: string;
  baseRatio: DecimalString;
  realizedProfit: DecimalString;
  baseProfitPool: DecimalString;
  existingBaseShares: number | null;
  existingBasePrice: DecimalString | null;
}

export interface SettlementPreviewResult {
  exitPrice: DecimalString;
  realizedGain: DecimalString;
  profitToBasePool: DecimalString;
  availableBasePool: DecimalString;
  autoRetainShares: number;
  retainShares: number;
  sellShares: number;
  newRealizedProfit: DecimalString;
  newBaseProfitPool: DecimalString;
  newBaseShares: number | null;
  newBasePrice: DecimalString | null;
  createsNewBaseLot: boolean;
}

export type SettlementPreviewOutcome =
  | { ok: true; preview: SettlementPreviewResult }
  | { ok: false; error: string };

export function computeSettlementPreview(
  input: SettlementPreviewInput,
): SettlementPreviewOutcome {
  if (input.lotType !== "grid") {
    return { ok: false, error: "僅支援對 grid 網格持股執行停利結算" };
  }

  const trimmedExit = input.exitPrice.trim();
  if (!trimmedExit) {
    return { ok: false, error: "請輸入實際出場價（exit_price）" };
  }

  let exitPrice: Decimal;
  let lotPrice: Decimal;
  let baseRatio: Decimal;
  let realizedProfit: Decimal;
  let baseProfitPool: Decimal;

  try {
    exitPrice = new CalcDecimal(trimmedExit);
    lotPrice = new CalcDecimal(input.lotPrice);
    baseRatio = new CalcDecimal(input.baseRatio);
    realizedProfit = new CalcDecimal(input.realizedProfit);
    baseProfitPool = new CalcDecimal(input.baseProfitPool);
  } catch {
    return { ok: false, error: "請輸入合法的數值格式" };
  }

  if (!exitPrice.isFinite() || exitPrice.lte(0)) {
    return { ok: false, error: "實際出場價必須大於 0" };
  }
  if (exitPrice.lte(lotPrice)) {
    return {
      ok: false,
      error: `停利出場價必須高於買入成交價（$${lotPrice.toFixed(2)}）`,
    };
  }

  const lotSharesDec = new CalcDecimal(input.lotShares);
  const realizedGain = lotSharesDec.times(exitPrice.minus(lotPrice));
  const profitToBasePool = realizedGain.times(baseRatio);
  const availableBasePool = baseProfitPool.plus(profitToBasePool);

  const rawMaxRetain = floorInt(availableBasePool.div(exitPrice));
  const autoRetainShares = Math.min(input.lotShares, Math.max(0, rawMaxRetain));

  let retainShares = autoRetainShares;
  const trimmedRetain = input.retainSharesOverride.trim();
  if (trimmedRetain !== "") {
    if (!/^\d+$/.test(trimmedRetain)) {
      return { ok: false, error: "自訂留股數必須為非負整數" };
    }
    const parsedRetain = Number(trimmedRetain);
    if (!Number.isSafeInteger(parsedRetain) || parsedRetain > input.lotShares) {
      return {
        ok: false,
        error: `自訂留股數須介於 0 與 ${input.lotShares} 之間`,
      };
    }
    const needed = new CalcDecimal(parsedRetain).times(exitPrice);
    if (needed.gt(availableBasePool)) {
      return {
        ok: false,
        error: `自訂留股 ${parsedRetain} 股需 $${roundPrice(needed).toFixed(2)}，超過可用底倉獲利池 $${roundPrice(availableBasePool).toFixed(2)}（最多可留 ${autoRetainShares} 股）`,
      };
    }
    retainShares = parsedRetain;
  }

  const sellShares = input.lotShares - retainShares;
  const newRealizedProfit = roundPrice(realizedProfit.plus(realizedGain));
  const newBaseProfitPool = roundPrice(
    availableBasePool.minus(new CalcDecimal(retainShares).times(exitPrice)),
  );

  let newBaseShares: number | null = input.existingBaseShares;
  let newBasePrice: DecimalString | null = input.existingBasePrice;
  let createsNewBaseLot = false;

  if (retainShares > 0) {
    if (
      input.existingBaseShares !== null &&
      input.existingBasePrice !== null
    ) {
      const existingSharesDec = new CalcDecimal(input.existingBaseShares);
      const existingPriceDec = new CalcDecimal(input.existingBasePrice);
      const retainDec = new CalcDecimal(retainShares);
      const mergedShares = input.existingBaseShares + retainShares;
      const mergedPrice = roundPrice(
        existingSharesDec
          .times(existingPriceDec)
          .plus(retainDec.times(exitPrice))
          .div(mergedShares),
      );
      newBaseShares = mergedShares;
      newBasePrice = mergedPrice.toFixed(2);
    } else {
      newBaseShares = retainShares;
      newBasePrice = roundPrice(exitPrice).toFixed(2);
      createsNewBaseLot = true;
    }
  }

  return {
    ok: true,
    preview: {
      exitPrice: roundPrice(exitPrice).toFixed(2),
      realizedGain: roundPrice(realizedGain).toFixed(2),
      profitToBasePool: roundPrice(profitToBasePool).toFixed(2),
      availableBasePool: roundPrice(availableBasePool).toFixed(2),
      autoRetainShares,
      retainShares,
      sellShares,
      newRealizedProfit: newRealizedProfit.toFixed(2),
      newBaseProfitPool: newBaseProfitPool.toFixed(2),
      newBaseShares,
      newBasePrice,
      createsNewBaseLot,
    },
  };
}

export function suggestTakeProfitPrice(
  lotPrice: DecimalString,
  takeProfitAtrMult: DecimalString,
  atr14Pct: DecimalString | null,
): string {
  try {
    const price = new CalcDecimal(lotPrice);
    if (!atr14Pct) {
      return roundPrice(price.times("1.02")).toFixed(2);
    }
    const mult = new CalcDecimal(takeProfitAtrMult);
    const atr = new CalcDecimal(atr14Pct);
    const tpPct = mult.times(atr);
    const suggested = roundPrice(price.times(new CalcDecimal(1).plus(tpPct)));
    return suggested.gt(price)
      ? suggested.toFixed(2)
      : roundPrice(price.plus("0.01")).toFixed(2);
  } catch {
    return "";
  }
}
