import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const OUTBOX_PATH = path.resolve(process.cwd(), "..", ".dev_otp_outbox.json");
const SCREENSHOT_DIR = process.env.E2E_SCREENSHOT_DIR || "";

async function maybeScreenshot(page: Page, filename: string) {
  if (!SCREENSHOT_DIR) return;
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, filename), fullPage: true });
}

function readCapturedOtp(normalizedMobile: string): string {
  const raw = fs.readFileSync(OUTBOX_PATH, "utf-8");
  const parsed = JSON.parse(raw) as Record<string, { otp: string }>;
  const entry = parsed[normalizedMobile];
  if (!entry?.otp) {
    throw new Error(`No captured OTP found for ${normalizedMobile}`);
  }
  return entry.otp;
}

async function otpSignIn(
  page: Page,
  rawMobile: string,
  normalizedMobile: string,
  fullName?: string,
) {
  await page.goto("/login");
  await page.getByLabel(/Mobile Number/i).fill(rawMobile);
  await page.getByRole("button", { name: /Request OTP/i }).click();
  await expect(page).toHaveURL(/\/verify-otp$/);

  const otp = readCapturedOtp(normalizedMobile);
  await page.getByLabel(/6-Digit OTP/i).fill(otp);
  if (fullName) {
    await page.getByLabel(/Full Name/i).fill(fullName);
  }
  await page.getByRole("button", { name: /Verify & Sign In/i }).click();
}

test.describe("Phase 8 Auctions & Prize Payouts E2E", () => {
  test("admin conducts auction -> surety verify -> approve payout -> record bank transfer -> member views dividend & win", async ({
    page,
  }) => {
    // 1. Founder registers Narmada Chits & Super Admin approves
    await otpSignIn(page, "9876548101", "+919876548101", "Narmada Admin");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await page.getByLabel("Organisation Display Name").fill("Narmada Chits");
    await page.getByLabel("Registered Legal Name").fill("Narmada Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("14 Palace Road");
    await page.getByLabel("City").fill("Mysuru");
    await page.getByLabel("State").fill("Karnataka");
    await page.getByLabel("Pincode (6 digits)").fill("570001");
    await page.getByRole("button", { name: /Submit Company Application/i }).click();
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: /Logout/i }).click();

    await otpSignIn(page, "9999900001", "+919999900001");
    await expect(page).toHaveURL(/\/admin\/organisations$/);
    const orgRow = page.locator("tr", { hasText: "Narmada Chits" });
    await orgRow.getByRole("button", { name: "Approve" }).click();
    await expect(orgRow).toHaveCount(0);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 2. Admin adds 2 Members + 2-month Chit Scheme + enrols both + activates
    await otpSignIn(page, "9876548101", "+919876548101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);

    await page.goto("/company/members/new");
    await page.getByPlaceholder("e.g., MEM-2026-001").fill("NAR-01");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Raghavendra Hegde");
    await page.getByPlaceholder("9876543210").fill("9876548102");
    await page.getByRole("button", { name: "Create Member" }).click();
    await expect(page).toHaveURL(/\/company\/members\/.+$/);

    await page.goto("/company/members/new");
    await page.getByPlaceholder("e.g., MEM-2026-001").fill("NAR-02");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Lakshmi Shenoy");
    await page.getByPlaceholder("9876543210").fill("9876548103");
    await page.getByRole("button", { name: "Create Member" }).click();
    await expect(page).toHaveURL(/\/company\/members\/.+$/);

    await page.goto("/company/schemes/new");
    await page.getByLabel(/Scheme Name/i).fill("Narmada 4K Pilot Chit");
    await page.getByLabel(/Unique Scheme Code/i).fill("NAR-G4K");
    await page.getByLabel(/Monthly Instalment/i).fill("2000.00");
    await page.getByLabel("Duration Months").fill("2");
    await page.getByLabel("Subscriber Count").fill("2");
    await page.getByLabel(/Start Date/i).fill("2026-01-05");
    await page.getByLabel(/Instalment Due Day/i).fill("10");
    await page.getByRole("button", { name: /Create Draft Scheme/i }).click();
    await expect(page).toHaveURL(/\/company\/schemes\/[0-9a-f-]{36}$/, { timeout: 30_000 });

    const memberSelect = page.locator("form").filter({ hasText: "Enrol Member" }).locator("select");
    await memberSelect.selectOption({ label: "NAR-01 — Raghavendra Hegde (+919876548102)" });
    await page.getByLabel("Ticket # (Optional)").fill("1");
    await page.getByRole("button", { name: "Enrol Member" }).click();
    await expect(page.locator("table").getByText("Raghavendra Hegde", { exact: true })).toBeVisible({
      timeout: 30_000,
    });

    await memberSelect.selectOption({ label: "NAR-02 — Lakshmi Shenoy (+919876548103)" });
    await page.getByLabel("Ticket # (Optional)").fill("2");
    await page.getByRole("button", { name: "Enrol Member" }).click();
    await expect(page.locator("table").getByText("Lakshmi Shenoy", { exact: true })).toBeVisible({
      timeout: 30_000,
    });

    await page.getByRole("button", { name: /Activate Scheme & Generate Schedule/i }).click();
    await expect(
      page.getByText(/Version 1 is now locked and monthly schedules/i),
    ).toBeVisible({ timeout: 30_000 });

    // 3. Admin navigates to Auctions & Payouts -> conducts auction -> Surety Verify -> Approve -> Bank Transfer
    await page.getByRole("link", { name: "Auctions & Payouts", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/auctions$/);
    await expect(page.getByText("Record Monthly Auction")).toBeVisible({ timeout: 30_000 });

    await page.getByLabel(/Bid Discount INR/i).fill("600");
    await page.getByLabel(/Require zero overdue unpaid dues/i).uncheck();
    await page.getByLabel(/Eligibility Waiver Reason/i).fill("Cycle 1 E2E auction waiver");
    await page.getByRole("button", { name: /Confirm Auction & Post Dividend/i }).click();
    await expect(page.getByText(/recorded! Dividend ₹200/i)).toBeVisible({
      timeout: 30_000,
    });

    await page.getByRole("button", { name: /^Manage$/i }).first().click();
    await page.getByPlaceholder(/Surety & guarantor/i).fill("Promissory note checked");
    await page.getByRole("button", { name: /Verify Surety/i }).click();
    await expect(page.getByText(/Ready for approval/i)).toBeVisible({ timeout: 30_000 });

    await page.getByRole("button", { name: /Approve Payout/i }).click();
    await expect(page.getByText(/APPROVED_FOR_PAYOUT/i).first()).toBeVisible({ timeout: 30_000 });

    await page.getByPlaceholder(/Bank UTR \/ NEFT Ref/i).fill("NEFT-NAR-8801");
    await page.getByRole("button", { name: /Record Bank Transfer/i }).click();
    await expect(page.getByText(/marked BANK_PAID/i)).toBeVisible({ timeout: 30_000 });
    await maybeScreenshot(page, "phase8-auctions-payouts.png");
    await page.getByRole("button", { name: /Logout/i }).click();

    // 4. Member 1 accepts invitation -> checks My Auctions & Dividends
    await otpSignIn(page, "9876548102", "+919876548102", "Raghavendra Hegde");
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await page.getByRole("button", { name: "View My Profile" }).click();
    await page.getByRole("link", { name: "Home", exact: true }).click();
    await expect(page).toHaveURL(/\/member\/dashboard$/);
    await page.getByRole("link", { name: /My Auctions & Dividends/i }).click();
    await expect(page).toHaveURL(/\/member\/auctions$/);
    await expect(page.getByText(/NEFT-NAR-8801/i)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/₹200/i).first()).toBeVisible();
    await maybeScreenshot(page, "phase8-member-auctions.png");
  });
});
