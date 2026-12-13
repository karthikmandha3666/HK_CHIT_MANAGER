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
  - In staging pilot mode (`APP_ENV=staging`, `OTP_PROVIDER=static_test`, `STAGING_TEST_OTP_ENABLED=true`), any valid Indian mobile number receives a fresh per-request 6-digit OTP displayed in `"STAGING TEST MODE — SMS delivery is disabled."` on the verification screen (or an allowlist + fixed OTP if `STAGING_TEST_ALLOW_ANY_MOBILE=false` and `STAGING_TEST_RANDOM_OTP=false`).
  - When real SMS credits are later enabled (`SMS_PROVIDER=webhook`), testers verify OTPs received over cellular SMS.
- File upload proof submission (`gallery` / `PDF` picker) on Android WebView.
- App background -> resume -> Android hardware back button navigation + session persistence across app restarts.
- Cross-tenant and cross-member isolation checks using distinct tester phones.

## 3. Staging Test OTP Login Walkthrough (No SMS Charges)
When staging runs with `APP_ENV=staging`, `OTP_PROVIDER=static_test`, `STAGING_TEST_OTP_ENABLED=true` (with `STAGING_TEST_RANDOM_OTP=true` and `STAGING_TEST_ALLOW_ANY_MOBILE=true` active by default in staging), and frontend built with `VITE_APP_ENV=staging`:
1. Pilot tester enters any valid Indian mobile number (`10` digits starting with `6–9`) on the login screen.
2. Backend validates the mobile number, enforces resend cooldown and per-IP/per-mobile rate limits, skips outbound SMS, and generates a fresh cryptographic 6-digit `OtpChallenge` (HMAC-SHA256 hashed OTP, 5-minute TTL, single-use, attempt lockout).
3. The OTP verification screen displays `"STAGING TEST MODE — SMS delivery is disabled."` and `"Your test OTP is: <6-digit>"` alongside the normal 6-digit OTP input.
4. Tester enters the displayed OTP; `/api/v1/auth/otp/verify` authenticates the challenge and routes Company Admins directly to their active workspace (₹499/month Admin plan with 100% launch discount) or Agents/Members straight to their invited workspace.
5. Production builds (`VITE_APP_ENV=production` / unset) omit the notice component, and `APP_ENV=production` rejects `OTP_PROVIDER=static_test`, `STAGING_TEST_OTP_ENABLED=true`, `STAGING_TEST_RANDOM_OTP=true`, and `STAGING_TEST_ALLOW_ANY_MOBILE=true` at backend startup.
