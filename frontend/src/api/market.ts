import type { MarketDataResponse } from "../types/api";
import { apiRequest } from "./client";

export function fetchMarketData(
  symbol: string,
  options: { forceRefresh?: boolean; signal?: AbortSignal } = {},
): Promise<MarketDataResponse> {
  const normalized = encodeURIComponent(symbol.trim().toUpperCase());
  const query = options.forceRefresh ? "?force_refresh=true" : "";
  return apiRequest<MarketDataResponse>(`/api/v1/market/${normalized}${query}`, {
    signal: options.signal,
  });
}
