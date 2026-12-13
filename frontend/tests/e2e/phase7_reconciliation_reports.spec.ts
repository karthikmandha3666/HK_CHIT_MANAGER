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

test.describe("Phase 7 Cash Reconciliation & Financial Reporting E2E", () => {
  test("agent submits cash handover -> admin logs discrepancy & reconciles bank -> views & exports reports", async ({
    page,
  }) => {
    // 1. Founder registers Tungabhadra Chits & Super Admin approves
    await otpSignIn(page, "9876544101", "+919876544101", "Tungabhadra Admin");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await page.getByLabel("Organisation Display Name").fill("Tungabhadra Chits");
    await page.getByLabel("Registered Legal Name").fill("Tungabhadra Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("22 Gandhi Nagar");
    await page.getByLabel("City").fill("Mysuru");
    await page.getByLabel("State").fill("Karnataka");
    await page.getByLabel("Pincode (6 digits)").fill("570001");
    await page.getByRole("button", { name: /Submit Company Application/i }).click();
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: /Logout/i }).click();

    await otpSignIn(page, "9999900001", "+919999900001");
    await expect(page).toHaveURL(/\/admin\/organisations$/);
    const orgRow = page.locator("tr", { hasText: "Tungabhadra Chits" });
    await orgRow.getByRole("button", { name: "Approve" }).click();
    await expect(orgRow).toHaveCount(0);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 2. Admin adds Agent, Member, and Active Scheme
    await otpSignIn(page, "9876544101", "+919876544101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);

    await page.getByRole("link", { name: "Agents", exact: true }).click();
    await page.getByPlaceholder("AGT-101").fill("AGT-701");
    await page.getByPlaceholder("Suresh Babu").fill("Harish Agent");
    await page.getByPlaceholder("9876543210").fill("9876544102");
    await page.getByRole("button", { name: "Add Agent" }).click();
    await expect(page.getByText("AGT-701")).toBeVisible({ timeout: 30_000 });

    await page.getByRole("link", { name: "Members", exact: true }).click();
    await expect(page.getByText(/Loading members/i)).toHaveCount(0);
    await page.getByRole("link", { name: /Add New Member/i }).first().click();
    await page.getByPlaceholder("e.g., MEM-2026-001").fill("MEM-701");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Latha Member");
    await page.getByPlaceholder("9876543210").fill("9876544103");
    await page.getByLabel("Assigned Collection Agent").selectOption({ label: "Harish Agent (AGT-701)" });
    await page.getByRole("button", { name: "Create Member" }).click();
    await expect(page).toHaveURL(/\/company\/members\/.+$/);

    await page.getByRole("link", { name: "Chit Schemes", exact: true }).click();
    await page.getByRole("link", { name: /Create New Scheme/i }).click();
    await page.getByLabel(/Scheme Name/i).fill("Tungabhadra Prime 20K");
    await page.getByLabel(/Unique Scheme Code/i).fill("SCH-701");
    await page.getByLabel(/Monthly Instalment/i).fill("10000.00");
    await page.getByLabel("Duration Months").fill("2");
    await page.getByLabel("Subscriber Count").fill("2");
    await page.getByLabel(/Start Date/i).fill("2026-01-05");
    await page.getByLabel(/Instalment Due Day/i).fill("15");
    await page.getByRole("button", { name: /Create Draft Scheme/i }).click();
    await expect(page).toHaveURL(/\/company\/schemes\/[0-9a-f-]{36}$/, { timeout: 30_000 });
    await page.getByRole("button", { name: "Enrol Member" }).click();
    await expect(page.locator("table").getByText("Latha Member", { exact: true })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Activate Scheme & Generate Schedule/i }).click();
    await expect(page.getByText(/Version 1 is now locked/i)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Logout/i }).click();

    // 3. Member submits ₹4,000 UPI
    await otpSignIn(page, "9876544103", "+919876544103", "Latha Member");
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await page.getByRole("button", { name: /View My Profile/i }).click();
    await page.getByRole("link", { name: "Submit Proof" }).click();
    await page.getByLabel(/Amount Paid/i).fill("4000.00");
    await page.getByLabel(/UTR \/ Transaction Reference/i).fill("UTR7014455");
    await page.locator('input[type="file"]').setInputFiles({
      name: "latha_upi.png",
      mimeType: "image/png",
      buffer: TINY_PNG,
    });
    await page.getByRole("button", { name: /Submit Payment for Verification/i }).click();
    await expect(page.getByText(/Payment Submission Recorded!/i)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "Logout" }).click();

    // 4. Agent collects ₹6,000 cash -> creates Cash Handover batch
    await otpSignIn(page, "9876544102", "+919876544102", "Harish Agent");
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await page.getByRole("button", { name: /Open Agent Portal/i }).click();
    await page.getByRole("link", { name: /Record Cash/i }).click();
    await expect(page.getByLabel(/Cash Amount Received/i)).toHaveValue("6000.00", { timeout: 30_000 });
    await page.getByRole("button", { name: /Save & Issue Provisional Slip/i }).click();
    await expect(page.getByText(/Provisional — Pending Admin Verification/i)).toBeVisible({ timeout: 30_000 });

    await page.goto("/agent/handovers");
    await expect(page.getByText(/Latha Member \(MEM-701\)/i)).toBeVisible({ timeout: 30_000 });
    await page.getByLabel(/Denomination \/ Notes for Admin/i).fill("12 x ₹500 notes");
    await page.getByRole("button", { name: /Submit ₹6,000 Handover/i }).click();
    await expect(page.getByText(/sent to Company Admin for cash verification/i)).toBeVisible({
      timeout: 30_000,
    });
    await maybeScreenshot(page, "phase7-agent-cash-handover.png");
    await page.getByRole("button", { name: "Logout" }).click();

    // 5. Company Admin approves payments, verifies handover with discrepancy + resolution, reconciles bank
    await otpSignIn(page, "9876544101", "+919876544101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await page.getByRole("link", { name: "Verification Queue", exact: true }).click();

    await page.locator("tr").filter({ hasText: "UTR7014455" }).getByRole("button", { name: "Approve" }).click();
    await page.getByRole("button", { name: /Confirm Approval & Generate Receipt/i }).click();
    await expect(page.getByText(/Official receipt RCPT-\d{4}-00001 issued/i)).toBeVisible({ timeout: 30_000 });

    await page.locator("tr").filter({ hasText: "CASH" }).getByRole("button", { name: "Approve" }).click();
    await page.getByRole("button", { name: /Confirm Approval & Generate Receipt/i }).click();
    await expect(page.getByText(/Official receipt RCPT-\d{4}-00002 issued/i)).toBeVisible({ timeout: 30_000 });

    // Open Reconciliation
    await page.getByRole("link", { name: "Reconciliation", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/reconciliation$/);
    await page.getByRole("button", { name: "Verify Cash" }).first().click();
    await page.getByLabel(/Actual Physical Cash Received/i).fill("5500.00");
    await page.getByLabel(/Mandatory Discrepancy Reason/i).fill("Short one ₹500 note in bundle");
    await page.getByRole("button", { name: "Confirm VERIFY" }).click();
    await expect(page.getByText(/updated to DISCREPANCY/i)).toBeVisible({ timeout: 30_000 });

    // Adjust & Resolve Discrepancy (full 3-step history)
    await page.getByRole("button", { name: /Discrepancies \(1\)/i }).click();
    await page.getByRole("button", { name: "Adjust / Resolve" }).first().click();
    await page.getByLabel(/Adjustment \/ Resolution Notes/i).fill("Agent deposited remaining ₹500");
    await page.getByRole("button", { name: "Save Discrepancy Adjustment" }).click();
    await expect(page.getByText(/transitioned to ADJUSTED/i)).toBeVisible({ timeout: 30_000 });

    await page.getByRole("button", { name: "Adjust / Resolve" }).first().click();
    await page.getByLabel(/Adjustment \/ Resolution Notes/i).fill("Cash drawer balanced and closed");
    await page.getByRole("button", { name: "Save Discrepancy Adjustment" }).click();
    await expect(page.getByText(/transitioned to RESOLVED/i)).toBeVisible({ timeout: 30_000 });
    await maybeScreenshot(page, "phase7-admin-discrepancy.png");

    // Bank Statement Matching
    await page.getByRole("button", { name: /Bank Settlement Tracking/i }).click();
    await page.locator("tr").filter({ hasText: "UPI" }).getByRole("button", { name: "Match Bank Statement" }).click();
    await page.getByLabel(/Bank Statement Reference/i).fill("STMT-SBI-70101");
    await page.getByLabel(/Bank Account Label/i).fill("SBI Current *1108");
    await page.getByRole("button", { name: "Confirm Bank Settlement Match" }).click();
    await expect(page.getByText(/Matched payment .* to statement STMT-SBI-70101/i)).toBeVisible({
      timeout: 30_000,
    });
    await maybeScreenshot(page, "phase7-admin-bank-reconciliation.png");

    // 6. Reports & CSV/PDF Exports
    await page.getByRole("link", { name: "Reports & Exports", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/reports$/);
    await expect(page.getByText("₹10,000").first()).toBeVisible({ timeout: 30_000 });
    await maybeScreenshot(page, "phase7-company-reports.png");

    await page.getByRole("button", { name: "Receipt Register" }).click();
    await expect(page.getByText(/RCPT-\d{4}-00001/).first()).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "Outstanding Dues" }).click();
    await expect(page.getByText("Latha Member", { exact: false })).toBeVisible({ timeout: 30_000 });

    const [csvDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Export CSV" }).click(),
    ]);
    expect(csvDownload.suggestedFilename()).toBe("outstanding_dues.csv");

    const [pdfDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Download PDF" }).click(),
    ]);
    expect(pdfDownload.suggestedFilename()).toBe("outstanding_dues.pdf");
  });
});
