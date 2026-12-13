import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const OUTBOX_PATH = path.resolve(process.cwd(), "..", ".dev_otp_outbox.json");
const SCREENSHOT_DIR = process.env.E2E_SCREENSHOT_DIR || "";

function readCapturedOtp(normalizedMobile: string): string {
  const raw = fs.readFileSync(OUTBOX_PATH, "utf-8");
  const parsed = JSON.parse(raw) as Record<string, { otp: string }>;
  const entry = parsed[normalizedMobile];
  if (!entry?.otp) {
    throw new Error(`No captured OTP found for ${normalizedMobile}`);
  }
  return entry.otp;
}

async function maybeScreenshot(page: Page, filename: string) {
  if (!SCREENSHOT_DIR) return;
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, filename),
    fullPage: true,
  });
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

test.describe("Phase 3 Chit Scheme Management End-to-End Flow", () => {
  test("admin creates, activates, enrols, amends scheme -> member views generated dues schedule", async ({
    page,
  }) => {
    // 1. Founder signs in and registers Pallava Chits
    await otpSignIn(page, "9876588101", "+919876588101", "Pallava Admin");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await expect(page).toHaveURL(/\/register-company$/);

    await page.getByLabel("Organisation Display Name").fill("Pallava Chits");
    await page
      .getByLabel("Registered Legal Name")
      .fill("Pallava Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("42 Mount Road");
    await page.getByLabel("City").fill("Chennai");
    await page.getByLabel("State").fill("Tamil Nadu");
    await page.getByLabel("Pincode (6 digits)").fill("600002");
    await page
      .getByRole("button", { name: /Submit Company Application/i })
      .click();
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 2. Super Admin approves Pallava Chits
    await otpSignIn(page, "9999900001", "+919999900001");
    await expect(page).toHaveURL(/\/admin\/organisations$/);
    const pallavaRow = page.locator("tr", { hasText: "Pallava Chits" });
    await expect(pallavaRow).toBeVisible();
    await pallavaRow.getByRole("button", { name: "Approve" }).click();
    await expect(pallavaRow).toHaveCount(0);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 3. Company Admin creates a member MEM-301
    await otpSignIn(page, "9876588101", "+919876588101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await page.getByRole("link", { name: "Members", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/members$/);
    await expect(page.getByText(/Loading members/i)).toHaveCount(0);
    await page.getByRole("link", { name: /Add New Member/i }).first().click();
    await expect(page).toHaveURL(/\/company\/members\/new$/);

    await page.getByPlaceholder("e.g., MEM-2026-001").fill("MEM-301");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Ananya Member");
    await page.getByPlaceholder("9876543210").fill("9876588102");
    await page.getByRole("button", { name: "Create Member" }).click();
    await expect(page).toHaveURL(/\/company\/members\/.+$/);

    // 4. Navigate to Chit Schemes -> Create New Scheme
    await page.getByRole("link", { name: "Chit Schemes", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/schemes$/);
    await page.getByRole("link", { name: /Create New Scheme/i }).click();
    await expect(page).toHaveURL(/\/company\/schemes\/new$/);

    await page.getByLabel(/Scheme Name/i).fill("Pallava Gold 1L Chit");
    await page.getByLabel(/Unique Scheme Code/i).fill("SCH-301");
    await page.getByLabel(/Monthly Instalment/i).fill("10000.00");
    await page.getByLabel("Duration Months").fill("10");
    await page.getByLabel("Subscriber Count").fill("10");
    await page.getByLabel(/Start Date/i).fill("2026-01-05");
    await page.getByLabel(/Instalment Due Day/i).fill("15");
    await page.getByLabel(/PSO \/ Registrar Sanction No\./i).fill("PSO-TN-301");

    await expect(page.getByText(/Exact Pool Summary: ₹1,00,000/)).toBeVisible();
    await maybeScreenshot(page, "phase3-create-scheme.png");

    await page.getByRole("button", { name: /Create Draft Scheme/i }).click();
    await expect(page).toHaveURL(/\/company\/schemes\/[0-9a-f-]{36}$/, {
      timeout: 30_000,
    });
    await expect(
      page.getByText("Pallava Gold 1L Chit (SCH-301)"),
    ).toBeVisible({ timeout: 30_000 });

    // 5. Enrol Ananya Member on Ticket #1 and Activate Scheme
    await page.getByLabel("Ticket # (Optional)").fill("1");
    await page.getByRole("button", { name: "Enrol Member" }).click();
    await expect(
      page.locator("table").getByText("Ananya Member", { exact: true }),
    ).toBeVisible({ timeout: 30_000 });

    await page
      .getByRole("button", { name: /Activate Scheme & Generate Schedule/i })
      .click();
    await expect(
      page.getByText(/Version 1 is now locked and monthly schedules/i),
    ).toBeVisible({ timeout: 30_000 });

    // Inspect Schedule & Member-Wise Dues tabs
    await page.getByRole("tab", { name: /Instalment Schedule \(10\)/i }).click();
    await expect(page.getByText("15 Jan 2026")).toBeVisible();

    await page.getByRole("tab", { name: /Member-Wise Dues \(10\)/i }).click();
    await expect(page.getByText("#01").first()).toBeVisible();
    await maybeScreenshot(page, "phase3-scheme-dues.png");

    // 6. Amend Active Scheme to v2 effective 2026-06-01
    await page.getByRole("tab", { name: /Terms & Amend/i }).click();
    await page.getByLabel(/Amendment Effective From/i).fill("2026-06-01");
    await page
      .getByLabel(/Audit Change Reason/i)
      .fill("Board approved revision from June cycle");
    await page.getByLabel("Monthly Instalment (₹)").fill("12000.00");
    await page.getByLabel("Chit Value (₹)").fill("120000.00");
    await page
      .getByRole("button", { name: /Create Versioned Amendment/i })
      .click();
    await expect(
      page.getByText(/Versioned amendment created/i),
    ).toBeVisible({ timeout: 30_000 });

    await page.getByRole("tab", { name: /Version History \(2\)/i }).click();
    await expect(page.getByText("Version v2", { exact: true })).toBeVisible();
    await expect(page.getByText("Version v1", { exact: true })).toBeVisible();
    await maybeScreenshot(page, "phase3-scheme-versions.png");

    // 7. Return to Chit Schemes list and verify SCH-301 appears as ACTIVE v2
    await page.getByRole("link", { name: "Chit Schemes", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/schemes$/);
    await expect(page.getByText("SCH-301", { exact: true })).toBeVisible();
    await expect(page.getByText("1 / 10", { exact: true })).toBeVisible();
    await maybeScreenshot(page, "phase3-schemes-list.png");
    await page.getByRole("button", { name: /Logout/i }).click();

    // 8. Member logs in, accepts invitation, and views own read-only Chit Schemes & Dues
    await otpSignIn(page, "9876588102", "+919876588102", "Ananya Member");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await expect(page).toHaveURL(/\/select-company$/);
    await page.getByRole("button", { name: /View My Profile/i }).click();
    await expect(page).toHaveURL(/\/member\/profile$/);
    await page.getByRole("link", { name: "View Schemes" }).click();
    await expect(page).toHaveURL(/\/member\/schemes$/);
    await expect(
      page.getByText("Pallava Gold 1L Chit", { exact: true }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: /View Full Schedule & Dues/i })
      .click();
    await expect(page.getByText("Instalment #1", { exact: true })).toBeVisible();
    await maybeScreenshot(page, "phase3-member-schemes.png");
  });
});
