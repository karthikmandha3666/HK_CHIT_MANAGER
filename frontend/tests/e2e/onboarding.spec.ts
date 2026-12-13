import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const OUTBOX_PATH = path.resolve(process.cwd(), "..", ".dev_otp_outbox.json");

function readCapturedOtp(normalizedMobile: string): string {
  const raw = fs.readFileSync(OUTBOX_PATH, "utf-8");
  const parsed = JSON.parse(raw) as Record<string, { otp: string }>;
  const entry = parsed[normalizedMobile];
  if (!entry?.otp) {
    throw new Error(`No captured OTP found for ${normalizedMobile}`);
  }
  return entry.otp;
}

test.describe("Phase 1 End-to-End Multi-Tenant Flows (Direct Activation & Subscription)", () => {
  test("founder onboarding -> ₹499 plan 100% discount -> immediate active workspace", async ({
    page,
  }) => {
    // Unauthenticated route guard
    await page.goto("/company/dashboard");
    await expect(page).toHaveURL(/\/login$/);

    // 1. Mobile Login (Founder)
    await page.getByLabel(/Mobile Number/i).fill("9876599001");
    await page.getByRole("button", { name: /Request OTP/i }).click();
    await expect(page).toHaveURL(/\/verify-otp$/);

    // 2. OTP Verification
    const founderOtp = readCapturedOtp("+919876599001");
    await page.getByLabel(/6-Digit OTP/i).fill(founderOtp);
    await page.getByLabel(/Full Name/i).fill("E2E Founder");
    await page.getByRole("button", { name: /Verify & Sign In/i }).click();

    // Lands on Workspace & Onboarding selector showing Admin ₹499 plan with 100% discount
    await expect(page).toHaveURL(/\/select-company$/);
    await expect(page.getByText(/100% Launch Discount/i)).toBeVisible();

    // 3. Company Registration
    await page.getByRole("link", { name: /Register New Company|Create Company/i }).first().click();
    await expect(page).toHaveURL(/\/register-company$/);
    await expect(page.getByTestId("admin-subscription-card")).toContainText("499.00");
    await expect(page.getByTestId("admin-subscription-card")).toContainText("100% Launch Discount");

    await page.getByLabel("Organisation Display Name").fill("Meenakshi Chits");
    await page
      .getByLabel("Registered Legal Name")
      .fill("Meenakshi Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("45 West Masi Street");
    await page.getByLabel("City").fill("Madurai");
    await page.getByLabel("State").fill("Tamil Nadu");
    await page.getByLabel("Pincode (6 digits)").fill("625001");
    await page
      .getByRole("button", { name: /Activate Company Workspace/i })
      .click();

    // 4. Immediately enters active Company Admin Dashboard without Super Admin approval wait
    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await expect(
      page.getByRole("heading", { name: /Meenakshi Chits — Welcome Dashboard/i }),
    ).toBeVisible();

    // Create a branch inside the active tenant workspace
    await page.getByPlaceholder("Branch Name").fill("Madurai South");
    await page.getByPlaceholder(/Code/i).fill("MDU-S");
    await page.getByRole("button", { name: "Add Branch" }).click();
    await expect(page.getByText(/Madurai South \(MDU-S\)/i)).toBeVisible();

    // 7. Navigate to Company Selection screen and verify active company card
    await page.getByRole("link", { name: "Companies" }).click();
    await expect(page).toHaveURL(/\/select-company$/);
    await expect(
      page.locator("strong", { hasText: "Meenakshi Chits" }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: /Enter Workspace \(Current\)/i }),
    ).toBeVisible();
  });
});
