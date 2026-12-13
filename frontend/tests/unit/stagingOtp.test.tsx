import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

describe("StagingTestOtpNotice", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("renders test OTP banner only when VITE_APP_ENV is staging", async () => {
    vi.stubEnv("VITE_APP_ENV", "staging");
    vi.resetModules();
    const { ENV } = await import("../../src/config/env");
    const { StagingTestOtpNotice } = await import("../../src/components/auth/StagingTestOtpNotice");

    expect(ENV.IS_STAGING_OTP_UI_ENABLED).toBe(true);
    const html = renderToStaticMarkup(<StagingTestOtpNotice otp="482916" />);
    expect(html).toContain("STAGING TEST MODE");
    expect(html).toContain("SMS delivery is disabled.");
    expect(html).toContain("Your test OTP is: 482916");
  });

  it("renders nothing in production even if otp is passed", async () => {
    vi.stubEnv("VITE_APP_ENV", "production");
    vi.resetModules();
    const { ENV } = await import("../../src/config/env");
    const { StagingTestOtpNotice } = await import("../../src/components/auth/StagingTestOtpNotice");

    expect(ENV.IS_STAGING_OTP_UI_ENABLED).toBe(false);
    const html = renderToStaticMarkup(<StagingTestOtpNotice otp="482916" />);
    expect(html).toBe("");
  });
});
