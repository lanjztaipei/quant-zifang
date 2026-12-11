import type {
  AppMetaResponse,
  DemoResetResponse,
  HealthResponse,
} from "../types/api";
import { apiRequest } from "./client";

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { signal });
}

export function fetchAppMeta(signal?: AbortSignal): Promise<AppMetaResponse> {
  return apiRequest<AppMetaResponse>("/api/v1/meta", { signal });
}

export function resetDemoSession(): Promise<DemoResetResponse> {
  return apiRequest<DemoResetResponse>("/api/v1/demo/reset", {
    method: "POST",
  });
}
