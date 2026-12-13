import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const OUTBOX_PATH = path.resolve(process.cwd(), "..", ".dev_otp_outbox.json");
const SCREENSHOT_DIR = process.env.E2E_SCREENSHOT_DIR || "";

const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
  "base64",
);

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

test.describe("Phase 5 & Phase 6 Approvals, Receipts, Reversals & Member Portal E2E", () => {
  test("admin approves UPI & reverses cash -> member views dashboard, QR receipt, notifications & editable profile on mobile", async ({
    page,
  }) => {
    // 1. Founder registers Kaveri Chits & Super Admin approves
    await otpSignIn(page, "9876566101", "+919876566101", "Kaveri Founder");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await page.getByLabel("Organisation Display Name").fill("Kaveri Chits");
    await page.getByLabel("Registered Legal Name").fill("Kaveri Chit Funds Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("18 MG Road, Indiranagar");
    await page.getByLabel("City").fill("Bengaluru");
    await page.getByLabel("State").fill("Karnataka");
    await page.getByLabel("Pincode (6 digits)").fill("560038");
    await page.getByRole("button", { name: /Submit Company Application/i }).click();
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: /Logout/i }).click();

    await otpSignIn(page, "9999900001", "+919999900001");
    await expect(page).toHaveURL(/\/admin\/organisations$/);
    const orgRow = page.locator("tr", { hasText: "Kaveri Chits" });
    await orgRow.getByRole("button", { name: "Approve" }).click();
    await expect(orgRow).toHaveCount(0);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 2. Company Admin creates Agent, Member, and active 2-month Chit Scheme
    await otpSignIn(page, "9876566101", "+919876566101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);

    await page.getByRole("link", { name: "Agents", exact: true }).click();
    await page.getByPlaceholder("AGT-101").fill("AGT-501");
    await page.getByPlaceholder("Suresh Babu").fill("Prakash Agent");
    await page.getByPlaceholder("9876543210").fill("9876566102");
    await page.getByRole("button", { name: "Add Agent" }).click();
    await expect(page.getByText("AGT-501")).toBeVisible({ timeout: 30_000 });

    await page.getByRole("link", { name: "Members", exact: true }).click();
    await expect(page.getByText(/Loading members/i)).toHaveCount(0);
    await page.getByRole("link", { name: /Add New Member/i }).first().click();
    await page.getByPlaceholder("e.g., MEM-2026-001").fill("MEM-501");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Sita Member");
    await page.getByPlaceholder("9876543210").fill("9876566103");
    await page.getByLabel("Assigned Collection Agent").selectOption({ label: "Prakash Agent (AGT-501)" });
    await page.getByRole("button", { name: "Create Member" }).click();
    await expect(page).toHaveURL(/\/company\/members\/.+$/);

    await page.getByRole("link", { name: "Chit Schemes", exact: true }).click();
    await page.getByRole("link", { name: /Create New Scheme/i }).click();
    await page.getByLabel(/Scheme Name/i).fill("Kaveri Emerald 20K");
    await page.getByLabel(/Unique Scheme Code/i).fill("SCH-501");
    await page.getByLabel(/Monthly Instalment/i).fill("10000.00");
    await page.getByLabel("Duration Months").fill("2");
    await page.getByLabel("Subscriber Count").fill("2");
    await page.getByLabel(/Start Date/i).fill("2026-01-05");
    await page.getByLabel(/Instalment Due Day/i).fill("15");
    await page.getByRole("button", { name: /Create Draft Scheme/i }).click();
    await expect(page).toHaveURL(/\/company\/schemes\/[0-9a-f-]{36}$/, { timeout: 30_000 });
    await page.getByRole("button", { name: "Enrol Member" }).click();
    await expect(page.locator("table").getByText("Sita Member", { exact: true })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Activate Scheme & Generate Schedule/i }).click();
    await expect(page.getByText(/Version 1 is now locked/i)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Logout/i }).click();

    // 3. Agent records ₹6,000 cash collection
    await otpSignIn(page, "9876566102", "+919876566102", "Prakash Agent");
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await page.getByRole("button", { name: /Open Agent Portal/i }).click();
    await page.getByRole("link", { name: /Record Cash/i }).click();
    await expect(page.getByLabel(/Cash Amount Received/i)).toHaveValue("10000.00", {
      timeout: 30_000,
    });
    await page.getByLabel(/Cash Amount Received/i).fill("6000.00");
    await page.getByRole("button", { name: /Save & Issue Provisional Slip/i }).click();
    await expect(page.getByText(/Provisional — Pending Admin Verification/i)).toBeVisible({
      timeout: 30_000,
    });
    await page.getByRole("button", { name: "Logout" }).click();

    // 4. Member accepts invite, visits Payment Options & submits ₹4,000 UPI proof
    await otpSignIn(page, "9876566103", "+919876566103", "Sita Member");
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await page.getByRole("button", { name: /View My Profile/i }).click();
    await page.getByRole("link", { name: "Submit Proof" }).click();
    await page.getByLabel(/Amount Paid/i).fill("4000.00");
    await page.getByLabel(/UTR \/ Transaction Reference/i).fill("UTR501778899");
    await page.locator('input[type="file"]').setInputFiles({
      name: "sita_upi.png",
      mimeType: "image/png",
      buffer: TINY_PNG,
    });
    await page.getByRole("button", { name: /Submit Payment for Verification/i }).click();
    await expect(page.getByText(/Payment Submission Recorded!/i)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "Logout" }).click();

    // 5. Company Admin approves UPI (RCPT-00001) & Cash (RCPT-00002), checks Receipts, then reverses Cash
    await otpSignIn(page, "9876566101", "+919876566101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await page.getByRole("link", { name: "Verification Queue", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/payment-submissions$/);

    // Approve Sita's UPI first
    const upiRow = page.locator("tr").filter({ hasText: "UTR501778899" });
    await upiRow.getByRole("button", { name: "Approve" }).click();
    await page.getByLabel(/Verification Remarks/i).fill("Verified in bank statement");
    await page.getByRole("button", { name: /Confirm Approval & Generate Receipt/i }).click();
    await expect(page.getByText(/Official receipt RCPT-\d{4}-00001 issued/i)).toBeVisible({ timeout: 30_000 });

    // Approve Agent's Cash collection
    const cashRow = page.locator("tr").filter({ hasText: "CASH" });
    await cashRow.getByRole("button", { name: "Approve" }).click();
    await page.getByLabel(/Verification Remarks/i).fill("Cash received at desk");
    await page.getByRole("button", { name: /Confirm Approval & Generate Receipt/i }).click();
    await expect(page.getByText(/Official receipt RCPT-\d{4}-00002 issued/i)).toBeVisible({ timeout: 30_000 });
    await maybeScreenshot(page, "phase5-verification-queue.png");

    // Visit Receipts & Ledger -> verify & reverse cash entry
    await page.getByRole("link", { name: "Receipts & Ledger", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/receipts$/);
    await expect(page.getByText(/RCPT-\d{4}-00001/).first()).toBeVisible();
    await expect(page.getByText(/RCPT-\d{4}-00002/).first()).toBeVisible();
    await maybeScreenshot(page, "phase5-company-receipts.png");

    await page.getByRole("button", { name: /Approved Ledger & Reversals/i }).click();
    const cashLedgerRow = page.locator("tr").filter({ hasText: /RCPT-\d{4}-00002/ });
    await cashLedgerRow.getByRole("button", { name: "Reverse Entry" }).click();
    await page.getByLabel(/Mandatory Reversal Reason/i).fill("Counter handover discrepancy");
    await page.getByRole("button", { name: "Confirm Payment Reversal" }).click();
    await expect(page.getByText(/receipt marked CANCELLED_ON_REVERSAL/i)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Logout/i }).click();

    // 6. Member logs in on Mobile Viewport (390x844) & verifies entire Phase 6 Portal
    await page.setViewportSize({ width: 390, height: 844 });
    await otpSignIn(page, "9876566103", "+919876566103");
    await expect(page).toHaveURL(/\/member\/profile$/);

    // Edit profile first
    await page.getByRole("button", { name: /Edit Contact & Nominee/i }).click();
    await page.getByLabel("Email").fill("sita.member@example.com");
    await page.getByLabel("Nominee Name").fill("Raghav Member");
    await page.getByRole("button", { name: "Save Profile Changes" }).click();
    await expect(page.getByText("Profile details updated successfully.")).toBeVisible({ timeout: 30_000 });

    // Open Member Dashboard
    await page.getByRole("link", { name: "Member Dashboard" }).click();
    await expect(page).toHaveURL(/\/member\/dashboard$/);
    await expect(page.getByText(/Welcome, Sita Member/i)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("Approved Paid")).toBeVisible();
    await expect(page.getByText("₹4,000").first()).toBeVisible();
    await maybeScreenshot(page, "phase6-member-dashboard.png");

    // Open Payment Options
    await page.getByRole("link", { name: "Payment Options" }).click();
    await expect(page).toHaveURL(/\/member\/payment-options$/);
    await expect(page.getByText(/1\. UPI App Transfer/i)).toBeVisible();

    // Open Receipts via bottom tab
    await page.getByRole("navigation", { name: "Member portal navigation" }).getByRole("link", { name: "Receipts" }).click();
    await expect(page).toHaveURL(/\/member\/receipts$/);
    await expect(page.getByText(/RCPT-\d{4}-00001/).first()).toBeVisible();
    await page
      .locator("article")
      .filter({ hasText: /RCPT-\d{4}-00001/ })
      .getByRole("button", { name: "Verify Code" })
      .click();
    await expect(page.getByText("Authenticity Verified by Server")).toBeVisible({ timeout: 30_000 });
    await maybeScreenshot(page, "phase6-member-receipts.png");

    // Open Notifications via header bell
    await page.getByRole("link", { name: "Notifications" }).click();
    await expect(page).toHaveURL(/\/member\/notifications$/);
    await expect(page.getByText(/Payment Approved/i).first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/Payment Reversed/i).first()).toBeVisible();
    await maybeScreenshot(page, "phase6-member-notifications.png");

    // Open Support
    await page.getByRole("link", { name: "Help & Support" }).click();
    await expect(page).toHaveURL(/\/member\/support$/);
    await expect(page.getByText("Kaveri Chit Funds Pvt Ltd")).toBeVisible();
    await expect(page.getByText(/does not operate chit funds/i)).toBeVisible();
    await maybeScreenshot(page, "phase6-member-support.png");
  });
});
