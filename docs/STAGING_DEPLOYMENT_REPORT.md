# Stage C — Online Staging Deployment Report (`STAGING_DEPLOYMENT_REPORT.md`)

**Report Date:** 2026-12-13  
**Scope:** Online Staging Preparation (Cloudflare Pages + Render Docker + Neon PostgreSQL Staging Branch)  
**Production Impact:** None (production branch and production hosting remain untouched; no Android APK built).

---

## 1. Deployment Artifacts Prepared in Repository

| Artifact | Purpose |
| :--- | :--- |
| [`backend/Dockerfile`](../backend/Dockerfile) | Slim `python:3.12-slim` non-root (`appuser`) FastAPI container exposing port `8000` with `/api/v1/health` `HEALTHCHECK` and `--proxy-headers`. |
| [`.dockerignore`](../.dockerignore), [`backend/.dockerignore`](../backend/.dockerignore) | Prevents `.env`, `.venv`, `.storage`, tests, and local capture files from entering Docker build contexts. |
| [`docker-compose.yml`](../docker-compose.yml) | Runs the containerized FastAPI backend against `.env` (Neon-compatible); local Postgres moved under optional `local-db` profile. |
| [`render.yaml`](../render.yaml) | Render Blueprint targeting `plan: free`, `region: singapore` (aligned with Neon `ap-southeast-1`), `/api/v1/health`, `APP_ENV=staging`, and `OTP_PROVIDER=static_test` (`sync: false` for all secrets/URLs). |
| [`frontend/public/_redirects`](../frontend/public/_redirects) | Cloudflare Pages SPA fallback (`/* /index.html 200`) so mobile browser deep links and reloads do not 404. |
| [`.gitignore`](../.gitignore) | Added `.storage/`, `*.jks`, and `*.keystore` exclusions alongside `.env`. |

---

## 2. Hosting Evaluation, Costs & Free-Tier Limitations

No paid plan, custom domain, or SMS service has been purchased ($0 spent).

| Layer | Recommended Free Tier | Cost | Free-Tier Limitations for 2–5 Pilot Testers | Optional Paid Upgrade (Requires Approval) |
| :--- | :--- | :--- | :--- | :--- |
| **Frontend + HTTPS** | **Cloudflare Pages (Free)** | **$0/mo** | Unlimited bandwidth & HTTPS (`*.pages.dev`), 500 builds/month. Sufficient for staging and production static SPA hosting. | None needed for pilot. |
| **Backend Docker API** | **Render Web Service (Free)** | **$0/mo** | **Spins down after 15 min idle** → first mobile request takes **~30–60s cold start**; **ephemeral local disk** (`PAYMENT_PROOF_STORAGE_DIR` resets on restart/redeploy); 750 free instance hours/month; no pre-deploy paid hooks needed if Alembic runs out-of-band. | **Render Starter ($7/month USD)** eliminates sleeping/cold starts; Render Persistent Disk adds ~$0.25/GB/month. |
| **PostgreSQL + RLS** | **Neon Free Tier** | **$0/mo** | 0.5 GB storage, 191.9 compute hours/month, **scales to zero after 5 min idle** (~1–3s DB wakeup delay). Keep Render health check on `/api/v1/health` (liveness) rather than `/api/v1/ready` so periodic checks do not burn Neon compute hours 24/7. | Neon Launch (~$19/mo) if exceeding compute/storage limits. |
| **SMS / OTP** | **Staging Test OTP Mode (`static_test`)** | **$0/mo** | Works **only** in `APP_ENV=staging` for mobile numbers listed in `STAGING_TEST_ALLOWED_MOBILES`. Rejected by production startup guards. | India DLT + SMS gateway credits (~₹5,000–₹5,900 one-time + ~₹0.15–₹0.25/SMS) only when enabling real SMS. |

---

## 3. Target Staging URLs & External Prerequisites

Because this workspace has **not** yet been pushed to GitHub (`git` not initialized locally), and **Docker Desktop**, **Cloudflare Wrangler**, **Render CLI**, and **Neon CLI** are not installed locally with active credentials, live external URLs cannot yet be provisioned automatically:

- **Expected Staging Frontend URL:** `https://<cf-pages-project>.pages.dev` (assigned automatically by Cloudflare Pages)
- **Expected Staging Backend URL:** `https://hk-chit-manager-staging-api.onrender.com` (assigned automatically by Render Blueprint)
- **API Docs (Staging):** `https://<staging-api>.onrender.com/api/v1/docs` (set `EXPOSE_API_DOCS_IN_PROD=false` or disable if undesired)

### Required Environment Variables (Set in Dashboards, Never in Git)

**Render Staging Web Service (`hk_app` runtime role):**
- `APP_ENV=staging`
- `DATABASE_URL=<Neon staging branch hk_app connection string with sslmode=require>` (never `development` or `production`)
- `SESSION_SECRET_KEY=<64-char random secret distinct from local/prod>`
- `OTP_PROVIDER=static_test`
- `STAGING_TEST_OTP_ENABLED=true`
- `STAGING_TEST_OTP=<6-digit secret code>`
- `STAGING_TEST_ALLOWED_MOBILES=<comma-separated 2-5 pilot numbers>`
- `OTP_RESEND_COOLDOWN_SECONDS=30`
- `CORS_ORIGINS=https://<cf-pages-project>.pages.dev`

**Cloudflare Pages (`frontend` build settings):**
- Build command: `npm run build`
- Build output directory: `dist`
- `VITE_APP_ENV=staging`
- `VITE_API_BASE_URL=https://<staging-api>.onrender.com/api/v1`

---

## 4. Validation Status (Observed vs. Blocked Pending Hosting Setup)

### Verified Locally in Workspace
- **Frontend Staging Build & Cloudflare SPA Routing:** `tsc --noEmit`, Vitest unit tests, and `VITE_APP_ENV=staging vite build` compile cleanly (`_redirects` included in `dist/`).
- **Backend Staging OTP, Auth, RBAC & Multi-Tenant RLS Isolation:** Full `pytest` suite (`47 passed`) + `ruff check` (`All checks passed!`) against isolated test DB (`hk_chit_manager_test`).

### Blocked Until External Accounts / Git Push Are Executed
The following live external checks require pushing to GitHub and connecting your Neon staging branch, Render service, and Cloudflare Pages project:
1. Docker image build (`docker compose build backend`) — Docker Desktop is not installed locally; Render will build [`backend/Dockerfile`](../backend/Dockerfile) remotely on deploy.
2. Running `alembic upgrade head` + `python scripts/restore_verify.py` against the **Neon `staging` branch**.
3. Live external HTTPS checks (`GET /api/v1/health`, `GET /api/v1/ready`, Cloudflare Pages URL over cellular/external Wi-Fi, CORS preflight, and multi-device login/tenant isolation tests on mobile browsers).

---

## 5. Remaining Tasks (Requires Your Approval / Manual Action)
1. Confirm free tiers (**Render Free + Cloudflare Pages Free + Neon Free Staging Branch**) or approve Render Starter ($7/mo) if cold starts are unacceptable.
2. Approve `git init`, initial commit verification, and push to `https://github.com/karthikmandha3666/HK_CHIT_MANAGER.git` (after verifying `git status` excludes `.env`).
3. Create the isolated **Neon `staging` branch** (with `hk_app` role) and run `alembic upgrade head` against `staging` `DATABASE_MIGRATION_URL`.
4. Connect the GitHub repo in **Render** (via `render.yaml`) and **Cloudflare Pages**, enter environment variables, and share the resulting URLs for live Stage C external validation (health, DB, OTP login, multi-account isolation, HTTPS, mobile browser checks).
