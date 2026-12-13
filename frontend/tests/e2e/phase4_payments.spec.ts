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

test.describe("Phase 4 Payment Submissions & Evidence End-to-End Flow", () => {
  test("member submits partial UPI proof -> agent records cash provisional slip -> admin marks under verification", async ({
    page,
  }) => {
    // 1. Founder registers Chola Chits & Super Admin approves
    await otpSignIn(page, "9876577101", "+919876577101", "Chola Admin");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await page.getByLabel("Organisation Display Name").fill("Chola Chits");
    await page.getByLabel("Registered Legal Name").fill("Chola Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("10 Gandhi Road");
    await page.getByLabel("City").fill("Coimbatore");
    await page.getByLabel("State").fill("Tamil Nadu");
    await page.getByLabel("Pincode (6 digits)").fill("641001");
    await page.getByRole("button", { name: /Submit Company Application/i }).click();
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: /Logout/i }).click();

    await otpSignIn(page, "9999900001", "+919999900001");
    await expect(page).toHaveURL(/\/admin\/organisations$/);
    const row = page.locator("tr", { hasText: "Chola Chits" });
    await row.getByRole("button", { name: "Approve" }).click();
    await expect(row).toHaveCount(0);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 2. Admin creates Agent + Member (assigned), creates & activates scheme
    await otpSignIn(page, "9876577101", "+919876577101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);

    await page.getByRole("link", { name: "Agents", exact: true }).click();
    await page.getByPlaceholder("AGT-101").fill("AGT-401");
    await page.getByPlaceholder("Suresh Babu").fill("Vijay Agent");
    await page.getByPlaceholder("9876543210").fill("9876577102");
    await page.getByRole("button", { name: "Add Agent" }).click();
    await expect(page.getByText("AGT-401")).toBeVisible();

    await page.getByRole("link", { name: "Members", exact: true }).click();
    await expect(page.getByText(/Loading members/i)).toHaveCount(0);
    await page.getByRole("link", { name: /Add New Member/i }).first().click();
    await page.getByPlaceholder("e.g., MEM-2026-001").fill("MEM-401");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Divya Member");
    await page.getByPlaceholder("9876543210").fill("9876577103");
    await page
      .getByLabel("Assigned Collection Agent")
      .selectOption({ label: "Vijay Agent (AGT-401)" });
    await page.getByRole("button", { name: "Create Member" }).click();
    await expect(page).toHaveURL(/\/company\/members\/.+$/);

    await page.getByRole("link", { name: "Chit Schemes", exact: true }).click();
    await page.getByRole("link", { name: /Create New Scheme/i }).click();
    await page.getByLabel(/Scheme Name/i).fill("Chola Silver 1L");
    await page.getByLabel(/Unique Scheme Code/i).fill("SCH-401");
    await page.getByLabel(/Monthly Instalment/i).fill("10000.00");
    await page.getByLabel("Duration Months").fill("10");
    await page.getByLabel("Subscriber Count").fill("10");
    await page.getByLabel(/Start Date/i).fill("2026-01-05");
    await page.getByLabel(/Instalment Due Day/i).fill("15");
    await page.getByRole("button", { name: /Create Draft Scheme/i }).click();
    await expect(page).toHaveURL(/\/company\/schemes\/[0-9a-f-]{36}$/, {
      timeout: 30_000,
    });
    await expect(page.getByText("Chola Silver 1L (SCH-401)")).toBeVisible({
      timeout: 30_000,
    });
    await page.getByRole("button", { name: "Enrol Member" }).click();
    await expect(
      page.locator("table").getByText("Divya Member", { exact: true }),
    ).toBeVisible({ timeout: 30_000 });
    await page
      .getByRole("button", { name: /Activate Scheme & Generate Schedule/i })
      .click();
    await expect(
      page.getByText(/Version 1 is now locked/i),
    ).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: /Logout/i }).click();

    // 3. Member submits partial UPI payment (₹4,000 of ₹10,000) with proof screenshot
    await otpSignIn(page, "9876577103", "+919876577103", "Divya Member");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await expect(page).toHaveURL(/\/select-company$/);
    await page.getByRole("button", { name: /View My Profile/i }).click();
    await expect(page).toHaveURL(/\/member\/profile$/);

    await page.getByRole("link", { name: "Submit Proof" }).click();
    await expect(page).toHaveURL(/\/member\/payments\/submit$/);
    await page.getByLabel(/Amount Paid/i).fill("4000.00");
    await page.getByLabel(/UTR \/ Transaction Reference/i).fill("UTR401998877");
    await page.locator('input[type="file"]').setInputFiles({
      name: "upi_proof.png",
      mimeType: "image/png",
      buffer: TINY_PNG,
    });
    await maybeScreenshot(page, "phase4-member-submit-proof.png");
    await page
      .getByRole("button", { name: /Submit Payment for Verification/i })
      .click();
    await expect(page.getByText(/Payment Submission Recorded!/i)).toBeVisible({
      timeout: 30_000,
    });

    await page.getByRole("link", { name: "Track Submission Status" }).click();
    await expect(page).toHaveURL(/\/member\/payments$/);
    await expect(page.getByText("UTR401998877")).toBeVisible();
    await maybeScreenshot(page, "phase4-member-payment-history.png");
    await page.getByRole("button", { name: "Logout" }).click();

    // 4. Agent logs in, accepts invite, records partial Cash collection (₹6,000) -> Provisional Slip
    await otpSignIn(page, "9876577102", "+919876577102", "Vijay Agent");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await expect(page).toHaveURL(/\/select-company$/);
    await page.getByRole("button", { name: /Open Agent Portal/i }).click();
    await expect(page).toHaveURL(/\/agent\/members$/);

    await page.getByRole("link", { name: "Record Cash" }).click();
    await expect(page).toHaveURL(/\/agent\/collect/);
    await expect(page.getByLabel(/Cash Amount Received/i)).toHaveValue("6000.00", {
      timeout: 30_000,
    });
    await page.getByLabel(/Remarks/i).fill("Collected balance ₹6,000 in cash");
    await page
      .getByRole("button", { name: /Save & Issue Provisional Slip/i })
      .click();
    await expect(
      page.getByText(/Provisional — Pending Admin Verification/i),
    ).toBeVisible({ timeout: 30_000 });
    await maybeScreenshot(page, "phase4-agent-provisional-slip.png");
    await page.getByRole("button", { name: "Logout" }).click();

    // 5. Company Admin views intake queue & moves one submission UNDER_VERIFICATION
    await otpSignIn(page, "9876577101", "+919876577101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await page
      .getByRole("link", { name: "Verification Queue", exact: true })
      .click();
    await expect(page).toHaveURL(/\/company\/payment-submissions$/);
    await expect(page.getByText("UTR401998877")).toBeVisible();
    await expect(page.getByText(/PROV-/)).toBeVisible();

    await page
      .getByRole("button", { name: "Mark Under Verification" })
      .first()
      .click();
    await expect(page.getByText(/moved to UNDER_VERIFICATION/i)).toBeVisible({
      timeout: 30_000,
    });
    await maybeScreenshot(page, "phase4-company-submissions-queue.png");
  });
});
