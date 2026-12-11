import type {
  CalculatorComputeRequest,
  CalculatorComputeResponse,
} from "../types/api";
import { apiRequest } from "./client";

export function computeStrategy(
  payload: CalculatorComputeRequest,
  signal?: AbortSignal,
): Promise<CalculatorComputeResponse> {
  return apiRequest<CalculatorComputeResponse>("/api/v1/calculator/compute", {
    method: "POST",
    body: payload,
    signal,
  });
}
