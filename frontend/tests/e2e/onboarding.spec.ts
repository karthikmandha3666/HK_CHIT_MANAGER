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

test.describe("Phase 1 End-to-End Multi-Tenant Flows (All 7 Screens)", () => {
  test("founder onboarding -> pending status -> super admin approval -> company select & workspace", async ({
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

    // Lands on Company Registration Status (empty state)
    await expect(page).toHaveURL(/\/company-status$/);
    await expect(page.getByText(/No Company Applications Yet/i)).toBeVisible();

    // 3. Company Registration
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await expect(page).toHaveURL(/\/register-company$/);

    await page.getByLabel("Organisation Display Name").fill("Meenakshi Chits");
    await page
      .getByLabel("Registered Legal Name")
      .fill("Meenakshi Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("45 West Masi Street");
    await page.getByLabel("City").fill("Madurai");
    await page.getByLabel("State").fill("Tamil Nadu");
    await page.getByLabel("Pincode (6 digits)").fill("625001");
    await page
      .getByRole("button", { name: /Submit Company Application/i })
      .click();

    // 4. Company Registration Status shows PENDING_APPROVAL
    await expect(page).toHaveURL(/\/company-status$/);
    await expect(page.getByText("Meenakshi Chits", { exact: true })).toBeVisible();
    await expect(page.getByText("PENDING_APPROVAL")).toBeVisible();

    // Founder logs out
    await page.getByRole("button", { name: /Logout/i }).click();
    await expect(page).toHaveURL(/\/login$/);

    // 5. Platform Super Admin signs in via OTP and approves application
    await page.getByLabel(/Mobile Number/i).fill("9999900001");
    await page.getByRole("button", { name: /Request OTP/i }).click();
    await expect(page).toHaveURL(/\/verify-otp$/);

    const saOtp = readCapturedOtp("+919999900001");
    await page.getByLabel(/6-Digit OTP/i).fill(saOtp);
    await page.getByRole("button", { name: /Verify & Sign In/i }).click();

    await expect(page).toHaveURL(/\/admin\/organisations$/);
    await expect(page.getByText("Meenakshi Chits", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Approve" }).first().click();
    await expect(page.getByText(/No Matching Applications/i)).toBeVisible();

    await page.getByRole("button", { name: /Logout/i }).click();
    await expect(page).toHaveURL(/\/login$/);

    // 6. Founder signs back in -> reaches Company Admin Welcome Dashboard & Company Select
    await page.getByLabel(/Mobile Number/i).fill("9876599001");
    await page.getByRole("button", { name: /Request OTP/i }).click();
    await expect(page).toHaveURL(/\/verify-otp$/);

    const founderOtp2 = readCapturedOtp("+919876599001");
    await page.getByLabel(/6-Digit OTP/i).fill(founderOtp2);
    await page.getByRole("button", { name: /Verify & Sign In/i }).click();

    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await expect(
      page.getByRole("heading", { name: /Meenakshi Chits — Welcome Dashboard/i }),
    ).toBeVisible();

    // Create a branch inside the approved tenant workspace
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
