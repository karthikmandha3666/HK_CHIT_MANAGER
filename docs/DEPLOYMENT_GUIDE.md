# Stage A — Deployment Guide Baseline (`DEPLOYMENT_GUIDE.md`)

> **Stage A Note:** Deployment automation (`backend/Dockerfile`, GitHub Actions, staging hosting links) will be implemented in Stages B–E only after Stage A audit approval.

## 1. Safe Local Verification Commands (Current Repository)
### Backend (`E:\Projects\HK-Chit-Manager\backend`)
```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\restore_verify.py
.\.venv\Scripts\ruff.exe check app tests scripts
.\.venv\Scripts\pytest.exe tests -v --tb=short
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### Frontend (`E:\Projects\HK-Chit-Manager\frontend`)
```powershell
npx.cmd tsc --noEmit
npm.cmd run test:unit -- --run
npm.cmd run build
npm.cmd run dev
```

## 2. Container & Staging Deployment Commands
### Local Docker Compose (Neon-compatible)
```powershell
docker compose build backend
docker compose up -d backend
docker compose logs -f backend
docker compose down
```
- Local Postgres is optional under the `local-db` profile (`docker compose --profile local-db up -d postgres`); Neon `DATABASE_URL` works without starting a local database container.

### Staging Release Sequence (Stage C — Cloudflare Pages + Render + Neon `staging`)
1. Initialize local Git repo cleanly (`.env` verified excluded by `.gitignore`) and push to `https://github.com/karthikmandha3666/HK_CHIT_MANAGER.git` only after user approval.
2. Create an isolated **Neon `staging` branch** (forked cleanly or initialized fresh, separate from `development` and `production`) and run Alembic migrations using `DATABASE_MIGRATION_URL`:
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```
   Verify `hk_app` has `NOBYPASSRLS` and all RLS policies are active via `python scripts/restore_verify.py`.
3. Create the Docker Web Service on Render using [`render.yaml`](../render.yaml) (`dockerfilePath: ./backend/Dockerfile`, `region: singapore`) and populate secret env vars (`DATABASE_URL` with `hk_app`, `SESSION_SECRET_KEY`, `STAGING_TEST_OTP`, `STAGING_TEST_ALLOWED_MOBILES`, `CORS_ORIGINS`) in the Render Dashboard.
4. Create the Cloudflare Pages project from `frontend/` (`Build command: npm run build`, `Output directory: dist`) with `VITE_APP_ENV=staging` and `VITE_API_BASE_URL=https://<staging-api>.onrender.com/api/v1`.
5. Verify `/api/v1/health`, `/api/v1/ready` (`alembic_revision == 0008_saas_branding_pilot`), CORS preflight from the Cloudflare Pages URL, and allowlisted Staging Test OTP login on mobile browsers.

## 3. Staging Test OTP Configuration vs. Production Hardening
- **Enabling Staging Test OTP (Free Pilot Mode):** Set `APP_ENV=staging`, `OTP_PROVIDER=static_test`, `STAGING_TEST_OTP_ENABLED=true`, `STAGING_TEST_OTP=<6-digit-code>`, `STAGING_TEST_ALLOWED_MOBILES=<comma-separated-tester-numbers>`, `OTP_RESEND_COOLDOWN_SECONDS=30` on the staging API host, and build the staging frontend/APK with `VITE_APP_ENV=staging`.
- **Disabling Before Production:** Set `APP_ENV=production`, `OTP_PROVIDER=webhook`, `STAGING_TEST_OTP_ENABLED=false`, clear `STAGING_TEST_OTP`, configure HTTPS `SMS_WEBHOOK_URL` + `SMS_WEBHOOK_AUTH_TOKEN`, and omit `VITE_APP_ENV=staging` on production frontend builds. Backend startup rejects `static_test`, `dev_local`, or `STAGING_TEST_OTP_ENABLED=true` whenever `APP_ENV=production`.
