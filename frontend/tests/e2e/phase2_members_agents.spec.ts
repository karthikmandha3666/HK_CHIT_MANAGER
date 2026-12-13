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

test.describe("Phase 2 Member & Agent Management End-to-End Flow", () => {
  test("admin manages agents & members -> agent sees assigned members -> member sees own profile", async ({
    page,
  }) => {
    // 1. Founder signs in and registers Cauvery Chits
    await otpSignIn(page, "9876599101", "+919876599101", "Cauvery Admin");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("link", { name: /Register a Company/i }).first().click();
    await expect(page).toHaveURL(/\/register-company$/);

    await page.getByLabel("Organisation Display Name").fill("Cauvery Chits");
    await page
      .getByLabel("Registered Legal Name")
      .fill("Cauvery Chits Pvt Ltd");
    await page.getByLabel("Address Line 1").fill("18 Cathedral Road");
    await page.getByLabel("City").fill("Chennai");
    await page.getByLabel("State").fill("Tamil Nadu");
    await page.getByLabel("Pincode (6 digits)").fill("600086");
    await page
      .getByRole("button", { name: /Submit Company Application/i })
      .click();
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 2. Super Admin approves Cauvery Chits
    await otpSignIn(page, "9999900001", "+919999900001");
    await expect(page).toHaveURL(/\/admin\/organisations$/);
    const cauveryRow = page.locator("tr", { hasText: "Cauvery Chits" });
    await expect(cauveryRow).toBeVisible();
    await cauveryRow.getByRole("button", { name: "Approve" }).click();
    await expect(cauveryRow).toHaveCount(0);
    await page.getByRole("button", { name: /Logout/i }).click();

    // 3. Founder enters workspace and creates Agent AGT-201
    await otpSignIn(page, "9876599101", "+919876599101");
    await expect(page).toHaveURL(/\/company\/dashboard$/);
    await page.getByRole("link", { name: "Agents", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/agents$/);

    await page.getByPlaceholder("AGT-101").fill("AGT-201");
    await page.getByPlaceholder("Suresh Babu").fill("Karthik Agent");
    await page.getByPlaceholder("9876543210").fill("9876599102");
    await page.getByPlaceholder("Anna Nagar").fill("T. Nagar");
    await page.getByRole("button", { name: "Add Agent" }).click();

    await expect(page.getByText("AGT-201")).toBeVisible();
    await expect(page.getByText("Karthik Agent")).toBeVisible();
    await maybeScreenshot(page, "phase2-company-agents.png");

    // 4. Admin creates Member MEM-201 assigned to Karthik Agent
    await page.getByRole("link", { name: "Members", exact: true }).click();
    await expect(page).toHaveURL(/\/company\/members$/);
    await page.getByRole("link", { name: /Add New Member/i }).first().click();
    await expect(page).toHaveURL(/\/company\/members\/new$/);

    await page.getByPlaceholder("e.g., MEM-2026-001").fill("MEM-201");
    await page.getByPlaceholder("e.g., Arjun Subramanian").fill("Ramesh Member");
    await page.getByPlaceholder("9876543210").fill("9876599103");
    await page
      .getByLabel("Assigned Collection Agent")
      .selectOption({ label: "Karthik Agent (AGT-201)" });
    await page.getByRole("button", { name: "Create Member" }).click();

    await expect(page).toHaveURL(/\/company\/members\/.+$/);
    await expect(
      page.getByRole("heading", { name: /Ramesh Member \(MEM-201\)/i }),
    ).toBeVisible();
    await maybeScreenshot(page, "phase2-company-member-detail.png");

    // Verify Members Directory search & screenshot
    await page.getByRole("link", { name: "Back to Members" }).click();
    await expect(page).toHaveURL(/\/company\/members$/);
    await page.getByPlaceholder(/Search by name/i).fill("Ramesh");
    await expect(page.getByText("MEM-201")).toBeVisible();
    await maybeScreenshot(page, "phase2-company-members.png");
    await page.getByRole("button", { name: /Logout/i }).click();

    // 5. Agent logs in via OTP, accepts invite, and sees assigned member
    await otpSignIn(page, "9876599102", "+919876599102", "Karthik Agent");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await expect(page).toHaveURL(/\/select-company$/);
    await page.getByRole("button", { name: /Open Agent Portal/i }).click();
    await expect(page).toHaveURL(/\/agent\/members$/);
    await expect(page.getByText("Ramesh Member")).toBeVisible();
    await maybeScreenshot(page, "phase2-agent-assigned-members.png");

    await page.getByRole("link", { name: "View Details" }).click();
    await expect(page).toHaveURL(/\/agent\/members\/.+$/);
    await expect(
      page.getByRole("heading", { name: "Ramesh Member" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Logout" }).click();

    // 6. Member logs in via OTP, accepts invite, and views own profile
    await otpSignIn(page, "9876599103", "+919876599103", "Ramesh Member");
    await expect(page).toHaveURL(/\/company-status$/);
    await page.getByRole("button", { name: "Accept Invitation" }).click();
    await expect(page).toHaveURL(/\/select-company$/);
    await page.getByRole("button", { name: /View My Profile/i }).click();
    await expect(page).toHaveURL(/\/member\/profile$/);
    await expect(
      page.getByRole("heading", { name: "Ramesh Member" }),
    ).toBeVisible();
    await expect(page.getByText("MEM-201")).toBeVisible();
    await expect(page.getByText("Karthik Agent")).toBeVisible();
    await maybeScreenshot(page, "phase2-member-profile.png");
  });
});
