import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, getErrorMessage } from "./client";

describe("API client helpers", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends same-origin credentials and parses JSON responses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const data = await apiRequest<{ status: string }>("/health");
    expect(data).toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/health",
      expect.objectContaining({
        method: "GET",
        credentials: "same-origin",
      }),
    );
  });

  it("maps structured backend error responses into ApiError", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          code: "BASE_LOT_EXISTS",
          message: "代號 AAPL 已存在底倉",
        }),
        {
          status: 409,
          headers: { "content-type": "application/json" },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/api/v1/holdings/AAPL/lots", { method: "POST", body: {} })).rejects.toMatchObject({
      name: "ApiError",
      status: 409,
      code: "BASE_LOT_EXISTS",
      message: "代號 AAPL 已存在底倉",
    });
  });

  it("formats user-friendly error messages for ApiError and unknown values", () => {
    expect(getErrorMessage(new ApiError(422, "VALIDATION_ERROR", "參數錯誤"))).toBe(
      "參數錯誤",
    );
    expect(getErrorMessage(new Error("boom"))).toBe("boom");
    expect(getErrorMessage(null, "fallback")).toBe("fallback");
  });
});
