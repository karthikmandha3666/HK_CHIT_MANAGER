import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, isValidNonLocalStagingUrl } from "../../src/lib/apiClient";

describe("Mobile Pilot Staging Safeguards", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it("validates HTTPS non-local staging API URLs", () => {
    expect(isValidNonLocalStagingUrl("http://127.0.0.1:8000/api/v1")).toBe(false);
    expect(isValidNonLocalStagingUrl("http://localhost:8000/api/v1")).toBe(false);
    expect(isValidNonLocalStagingUrl("http://api.example.in/api/v1")).toBe(false);
    expect(isValidNonLocalStagingUrl("https://api-staging.example.in/api/v1")).toBe(true);
  });

  it("translates fetch failures cleanly into ApiError(NETWORK_ERROR)", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(apiRequest("/health")).rejects.toMatchObject({
      status: 0,
      code: "NETWORK_ERROR",
    });
    expect(ApiError).toBeDefined();
  });

  it("renders StagingBuildBadge only in staging mode", async () => {
    vi.stubEnv("VITE_APP_ENV", "staging");
    vi.resetModules();
    const { StagingBuildBadge } = await import("../../src/components/common/StagingBuildBadge");
    expect(renderToStaticMarkup(<StagingBuildBadge />)).toContain("STAGING / TEST BUILD");

    vi.stubEnv("VITE_APP_ENV", "production");
    vi.resetModules();
    const prodMod = await import("../../src/components/common/StagingBuildBadge");
    expect(renderToStaticMarkup(<prodMod.StagingBuildBadge />)).toBe("");
  });
});
