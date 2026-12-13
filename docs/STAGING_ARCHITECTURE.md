# Stage A — Staging Architecture (`STAGING_ARCHITECTURE.md`)

## 1. Environment Isolation Matrix

| Component | Local Dev | Staging (Mobile Pilot Target) | Production (Reserved / Untouched) |
| :--- | :--- | :--- | :--- |
| **Frontend Host** | `http://127.0.0.1:5173` (Vite) | Cloudflare Pages (`*.pages.dev` HTTPS) + Android Staging APK | Separate Production Hosting (not deployed) |
| **Backend API** | `http://127.0.0.1:8000` | Docker Container (`backend/Dockerfile`) on Render (`https://<staging-api>.onrender.com`, `render.yaml`) | Separate Production Backend |
| **PostgreSQL** | Neon `development` (`HK_Chit_manager_web`) | Dedicated Neon `staging` branch (isolated DB) | Neon `production` branch (untouched) |
| **DB Runtime Role** | `hk_app` (`FORCE RLS`) | `hk_app` (`FORCE RLS`, `NOBYPASSRLS`) | Separate `hk_app` prod credentials |
| **OTP Provider** | `dev_local` (test sink only) | `static_test` (allowlisted pilot testers, `APP_ENV=staging`) or `webhook` | `webhook` (separate prod DLT gateway creds) |
| **SPA Routing** | Vite dev server | `frontend/public/_redirects` (`/* /index.html 200`) for Cloudflare Pages | Separate Production Hosting |
| **OpenAPI Docs** | Enabled (`/api/v1/docs`) | Configurable via env (`false` recommended if external) | Disabled (`EXPOSE_API_DOCS_IN_PROD=false`) |

## 2. Android Connectivity & Security Boundaries
- **HTTPS Everywhere:** Android APK communicates solely over HTTPS (`VITE_API_BASE_URL=https://...`); cleartext HTTP (`http://`) will not be enabled for staging/production APK builds.
- **CORS Allowlist:** Staging API sets explicit `CORS_ORIGINS` containing only the Cloudflare Pages staging URL plus `https://localhost` / `capacitor://localhost` required by Capacitor's WebView origin. Wildcard `*` is forbidden in production.
- **No Secrets in Client/APK:** Database URLs, `SESSION_SECRET_KEY`, and `SMS_WEBHOOK_AUTH_TOKEN` stay strictly server-side; the Android APK contains only the public staging API base URL and a visible `STAGING` environment banner.
