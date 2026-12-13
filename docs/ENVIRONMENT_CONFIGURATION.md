# Stage A — Environment Configuration Inventory (`ENVIRONMENT_CONFIGURATION.md`)

> **Secret Safety:** No passwords, connection strings, tokens, or signing keys are stored in this file or any documentation.

## 1. Observed `.env` Key Inventory
Verified present in local untracked `.env` and templated in [`.env.example`](../.env.example):

| Variable | Purpose | Local Dev Status | Staging Requirement |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | `development` / `staging` / `test` / `production` | Set (`development`) | Use `staging` for pilot test OTP mode (never `development`) |
| `DATABASE_MIGRATION_URL` | Owner role URL for Alembic DDL & scripts | Set (Neon `development` / `test`) | Isolated Neon `staging` branch owner URL |
| `DATABASE_URL` | Runtime `hk_app` role URL (`NOBYPASSRLS`) | Set (Neon `development` / `test`) | Isolated Neon `staging` branch `hk_app` URL |
| `TEST_DATABASE_MIGRATION_URL` / `TEST_DATABASE_URL` | Pytest dedicated test DB | Set (`/hk_chit_manager_test`) | CI ephemeral Postgres or isolated CI test DB |
| `SESSION_SECRET_KEY` | HMAC key for OTPs & Bearer sessions (`>= 32` chars) | Set | Distinct cryptographically random 64-char secret |
| `OTP_PROVIDER` / `SMS_PROVIDER` | `dev_local`, `static_test` (staging only), or `webhook` | `dev_local` | Set `OTP_PROVIDER=static_test` + `STAGING_TEST_OTP_ENABLED=true` for free pilot testing (or `webhook` for DLT SMS) |
| `STAGING_TEST_OTP_ENABLED` | Enables Staging Test OTP provider (`false` mandatory in prod) | `false` | `true` (when using staging test OTP without paid SMS) |
| `STAGING_TEST_RANDOM_OTP` | Generates a random 6-digit OTP per request when `static_test` is active (`false` mandatory in prod) | Unset | `true` (default in staging when `static_test` is enabled) |
| `STAGING_TEST_ALLOW_ANY_MOBILE` | Accepts any valid Indian mobile number in staging OTP mode (`false` mandatory in prod) | Unset | `true` (default in staging; set `false` + `STAGING_TEST_ALLOWED_MOBILES` to restrict) |
| `STAGING_TEST_OTP` | Optional fixed 6-digit test OTP when `STAGING_TEST_RANDOM_OTP=false` | Unset | Optional when random OTP is enabled |
| `STAGING_TEST_ALLOWED_MOBILES` | Optional comma-separated tester mobiles when `STAGING_TEST_ALLOW_ANY_MOBILE=false` | Empty | Empty when allow-any-mobile is active |
| `OTP_RESEND_COOLDOWN_SECONDS` | Per-mobile resend cooldown delay (`429 OTP_RESEND_COOLDOWN`) | `0` in tests | `30` recommended for staging/prod |
| `SMS_WEBHOOK_URL` / `SMS_WEBHOOK_AUTH_TOKEN` / `SMS_DLT_TEMPLATE_ID` | HTTPS DLT SMS webhook configuration | Template only | Required when switching from `static_test` to `webhook` / prod |
| `CORS_ORIGINS` | Allowed browser / WebView origins | Local Vite URLs | Staging Cloudflare URL + Capacitor WebView origins |
| `PAYMENT_PROOF_STORAGE_DIR` | Private upload storage root outside static path | Default `.storage/payment_proofs` | Persistent Render disk / isolated bucket path |
| `AUTH_IP_RATE_LIMIT_REQUESTS` / `WINDOW_SECONDS` | Per-IP auth burst protection | Defaults `30` / `60s` | Tuned for pilot concurrency (e.g., `30` / `60s`) |
| `VITE_API_BASE_URL` | Frontend / APK API root URL | `http://127.0.0.1:8000/api/v1` | `https://<staging-api-domain>/api/v1` |
| `VITE_APP_ENV` | Controls Staging Test OTP notice compilation (`staging` vs `production`) | `development` | Set `VITE_APP_ENV=staging` ONLY for Staging builds; unset/`production` strips the test OTP banner from prod bundles |

## 2. Switching Off Staging Test OTP Before Production
1. Set `APP_ENV=production`, `OTP_PROVIDER=webhook` (`SMS_PROVIDER=webhook`), `STAGING_TEST_OTP_ENABLED=false`, and remove `STAGING_TEST_OTP`, `STAGING_TEST_ALLOWED_MOBILES`, `STAGING_TEST_RANDOM_OTP`, and `STAGING_TEST_ALLOW_ANY_MOBILE`.
2. Production startup validation (`Settings.enforce_production_guards`) will refuse to boot if `static_test`, `dev_local`, or `STAGING_TEST_OTP_ENABLED=true` remains set.
3. Build the production frontend without `VITE_APP_ENV=staging` so `StagingTestOtpNotice` is omitted by dead-code elimination.
