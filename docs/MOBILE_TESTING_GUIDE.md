# Stage A — Mobile & Automated Testing Separation (`MOBILE_TESTING_GUIDE.md`)

## 1. Clear Testing Scope Separation

| Layer | Runner & Scope | Target Database | What It Proves (and Limits) |
| :--- | :--- | :--- | :--- |
| **Frontend Unit** | Vitest (`frontend/tests/unit`) | None (mocked fetch) | API client headers (`X-Company-ID`, `Bearer`) & error formatting. |
| **Backend Integration & RLS** | Pytest (`backend/tests`) | Dedicated `hk_chit_manager_test` (never touches dev/staging data) | OTP auth, IP/mobile rate limits, RBAC, Chit formulas, ledgers, handovers, auctions, `hk_app` PostgreSQL `FORCE RLS`. |
| **Browser E2E** | Playwright (`frontend/tests/e2e`) | `hk_chit_manager_test` / staging smoke | Desktop & mobile-viewport Chromium PWA flows. **Does not prove native Android WebView, APK signing, soft keyboard, or hardware back-button behavior.** |
| **Physical Android Pilot** | Signed Staging APK on 2–5 Android handsets | Isolated Neon `staging` DB | Native APK installation/upgrade, carrier mobile networks, intermittent offline/reconnect, Android back button, hardware camera/file upload picker, real DLT OTP SMS flow. |

## 2. Mandatory Physical Android Scenarios (Stage H)
- Fresh APK sideload (`Install unknown apps`) + verified app icon, name (`HK Chit Manager`), and visible `STAGING` environment badge.
- Sign-in with mobile OTP:
  - In free pilot mode (`APP_ENV=staging`, `OTP_PROVIDER=static_test`, `STAGING_TEST_OTP_ENABLED=true`), **approved numbers** listed in `STAGING_TEST_ALLOWED_MOBILES` see `"STAGING TEST MODE — SMS delivery is disabled."` and `"Your test OTP is: <code>"` on the verification screen, while unapproved numbers are blocked with `403`.
  - When real SMS credits are later enabled (`SMS_PROVIDER=webhook`), testers verify OTPs received over cellular SMS.
- File upload proof submission (`gallery` / `PDF` picker) on Android WebView.
- App background -> resume -> Android hardware back button navigation + session persistence across app restarts.
- Cross-tenant and cross-member isolation checks using distinct tester phones.

## 3. Staging Test OTP Login Walkthrough (No SMS Charges)
When staging runs with `APP_ENV=staging`, `OTP_PROVIDER=static_test`, `STAGING_TEST_OTP_ENABLED=true`, `STAGING_TEST_OTP=<6-digit>`, `STAGING_TEST_ALLOWED_MOBILES=<allowlisted-numbers>`, and frontend built with `VITE_APP_ENV=staging`:
1. Pilot tester enters their allowlisted mobile number on the login screen.
2. Backend verifies the number is in `STAGING_TEST_ALLOWED_MOBILES` (unapproved numbers receive `403 STAGING_MOBILE_NOT_ALLOWLISTED` and audit event `AUTH_OTP_DENIED_UNAPPROVED_MOBILE`).
3. Backend skips outbound SMS and creates a standard `OtpChallenge` (HMAC-SHA256 hashed OTP, 5-minute TTL, single-use, attempt lockout, rate limit, resend cooldown).
4. The OTP verification screen displays `"STAGING TEST MODE — SMS delivery is disabled."` and `"Your test OTP is: <6-digit>"` alongside the normal 6-digit OTP input.
5. Tester enters the displayed OTP; `/api/v1/auth/otp/verify` authenticates the challenge and navigates the tester to their assigned company workspace/role.
6. Production builds (`VITE_APP_ENV=production` / unset) omit the notice component, and `APP_ENV=production` rejects `OTP_PROVIDER=static_test` and `STAGING_TEST_OTP_ENABLED=true` at backend startup.
