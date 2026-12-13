# Stage A — DevOps & Environment Audit (`DEVOPS_AUDIT.md`)

**Audit Date:** 2026-12-13  
**Workspace:** `E:\Projects\HK-Chit-Manager`  
**Target Remote (not yet linked locally):** `https://github.com/karthikmandha3666/HK_CHIT_MANAGER.git`  
**Application State Audited:** Phases 1–9 implemented (`0008_saas_branding_pilot`, `43` backend tests collected, `7` Playwright E2E specs, Vite PWA frontend).

---

## 1. Local Tooling Availability

| Tool | Observed Status | Details |
| :--- | :--- | :--- |
| **Git** | Installed (`git version 2.54.0.windows.1`) | `.git` directory does **not** exist in `E:\Projects\HK-Chit-Manager` (`fatal: not a git repository`). No local commits or remote yet linked. |
| **Python & Venv** | Installed (`Python 3.12.10`) | Backend virtualenv present at `backend/.venv` with `fastapi`, `pydantic`, `sqlalchemy`, `psycopg`, `alembic`, `pytest`, `ruff`, `httpx`. |
| **Node.js & npm** | Installed (`v24.21.0` / `npm 11.19.0`) | Frontend dependencies installed (`frontend/node_modules`); `tsc --noEmit`, `vitest`, `vite build`, `playwright`, and `npm audit` operational. |
| **Docker Desktop / CLI** | **Missing** | `'docker'` and `'docker compose'` not found in PATH or `C:\Program Files\Docker\Docker\Docker Desktop.exe`. |
| **GitHub CLI (`gh`)** | **Missing** | Not installed; repo setup & branch/secrets push can use standard `git` + GitHub web settings. |
| **Java JDK** | Installed (`java version "25.0.4" 2026-07-21 LTS`) | **Compatibility note:** Android Gradle Plugin 8.x typically requires **JDK 17 or JDK 21**; JDK 25 may cause Gradle/Kotlin toolchain failures unless Android Studio JBR or JDK 17/21 is installed/configured. |
| **Android Studio** | **Missing at default path** | `C:\Program Files\Android\Android Studio` is `False` (and not found under `%LOCALAPPDATA%\Programs`). |
| **Android SDK** | Partially Present (`%LOCALAPPDATA%\Android\Sdk`) | Folders present: `build-tools`, `cmdline-tools`, `licenses`, `platform-tools`, `platforms`. **Missing env vars:** `ANDROID_HOME` and `ANDROID_SDK_ROOT` are currently unset. |

---

## 2. Classification Matrix (Stage A Audit)

### Already Implemented
- **Full Core SaaS Application (Phases 1–9):** React + TypeScript + Vite PWA frontend (`82 modules`), FastAPI backend (`/api/v1`), PostgreSQL `FORCE ROW LEVEL SECURITY` (`33` forced RLS tables via `hk_app` non-superuser role), Alembic migrations (`0001` through `0008_saas_branding_pilot`).
- **Security & Auth Controls:** OTP challenge flow, IP burst rate limit (`429`), RBAC, audit immutability triggers, security response headers, production guardrails (`dev_local` forbidden in prod), configurable `WebhookSMSProvider` (`SMS_PROVIDER=webhook`), backup/restore verification scripts (`backend/scripts/backup_db.py`, `restore_verify.py`).
- **Database Configuration:** `.gitignore` ignores `.env`, `.env.*`, `.dev_otp_outbox.json`, `*.pem`, `*.key`; `.env.example` provides sanitized templates; Neon PostgreSQL dev (`HK_Chit_manager_web`) & test (`hk_chit_manager_test`) branches separated on `ap-southeast-1`.

### Partially Implemented
- **Docker Compose:** Root `docker-compose.yml` exists but defines **only** a local `postgres:16-alpine` service (`hk_chit_postgres`); it lacks the FastAPI backend service and Dockerfile integration.
- **Android Build Tooling:** Android SDK components exist under `%LOCALAPPDATA%\Android\Sdk`, but environment variables (`ANDROID_HOME`/`ANDROID_SDK_ROOT`), compatible JDK 17/21, Capacitor packages, and `frontend/android` project do not exist yet.

### Missing
- Local Git initialization (`.git/`) & remote link to `https://github.com/karthikmandha3666/HK_CHIT_MANAGER.git`.
- `backend/Dockerfile`, `.dockerignore`, and full-stack `docker-compose.yml` backend definition.
- `.github/workflows/ci.yml` and `.github/workflows/staging-deploy.yml`.
- Online staging hosting bindings (Cloudflare Pages frontend + Render/Docker backend + isolated Neon `staging` branch/DB).
- Capacitor integration (`@capacitor/core`, `@capacitor/cli`, `@capacitor/android`, `capacitor.config.ts`, staging vs prod build flavors, Android back-button/App lifecycle listeners, generated signed release APK + key backup notes).
- Staging smoke Playwright workflow & monitoring runbooks (Stage I–K docs).

### Broken
- **None:** Backend lint (`ruff check app tests scripts`), full backend test suite (`43 passed` across Phases 1–9), TypeScript (`0` errors), Vitest (`1 passed`), Vite PWA build (`82 modules transformed`, built in `4.87s`), `npm audit --omit=dev` (`0 vulnerabilities`), and `scripts/restore_verify.py` (`PASS`, `33` forced RLS tables) all succeeded.

### Requires Manual Configuration
1. **Docker Desktop installation** (Windows) to build and verify containers locally in Stage B.
2. **GitHub repository & GitHub Actions Secrets** (`DATABASE_URL`, `DATABASE_MIGRATION_URL`, `SESSION_SECRET_KEY`, `SMS_WEBHOOK_URL`, `SMS_WEBHOOK_AUTH_TOKEN`, `RENDER_DEPLOY_HOOK` / `CLOUDFLARE_*`).
3. **Neon `staging` branch** creation (separate from `development` and `production`), ensuring `hk_app` role exists with `NOBYPASSRLS`.
4. **Live HTTPS Hosting Setup** (Render Docker service for API + Cloudflare Pages for static SPA/PWA).
5. **External DLT SMS Gateway Credentials** (`SMS_WEBHOOK_URL`, `SMS_WEBHOOK_AUTH_TOKEN`, `SMS_DLT_TEMPLATE_ID`) so external tester phones receive real OTPs in staging (`dev_local` cannot be used safely for real phone OTP delivery).
6. **JDK 17 or JDK 21 installation** (or Android Studio installation) + setting `ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk` + generating a private release keystore outside Git.

### Requires Paid External Services
- **Core Stack Free Tiers:** Neon (free tier / existing account), GitHub Actions (free tier for standard runners), Cloudflare Pages (free tier), Render Web Service (free tier sleeps after inactivity and may have slow cold-starts for mobile pilot — **Starter plan ~$7/month USD** recommended if continuous availability is needed during pilot testing; zero paid purchases executed).
- **SMS / OTP Delivery:** Real OTP SMS delivery in India via DLT-registered gateways (MSG91 / Twilio / Textlocal / Fast2SMS) requires **DLT registration (~₹5,000–₹5,900 one-time in India) + prepaid SMS credits (~₹0.15–₹0.25/SMS)** — explicit user action & payment required before external mobile OTP testing works.

### Requires Explicit User Approval
- Proceeding from Stage A audit into **Stage B (Docker Foundation)** and **Stage D (GitHub Actions CI)**.
- Confirming hosting providers (Render vs alternative Docker host; Cloudflare Pages for frontend), staging URL / CORS choices, and SMS gateway provisioning plan.
- Explicit authorization before initializing `.git`, committing, or pushing any code to `https://github.com/karthikmandha3666/HK_CHIT_MANAGER.git`.
