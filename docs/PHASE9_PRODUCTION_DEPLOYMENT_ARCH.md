# Phase 9 — Production Deployment Architecture & SaaS Configuration

## 1. Platform Boundaries & Disclaimer
HK Chit Manager provides **software technology only** to independent Indian chit fund companies. The platform operator does **not** hold chit funds, act as a foreman/collection agent, process bank payouts directly, or guarantee scheme returns.

## 2. Target Production Topology
- **Frontend PWA:** Static React + Vite + TypeScript bundle hosted on HTTPS CDN (e.g., Cloudflare Pages), strict `Cache-Control` separation (`/api/*` set `NetworkOnly` in Service Worker).
- **Backend API:** Stateless FastAPI + Uvicorn container(s) behind TLS termination, connecting exclusively via TLS to PostgreSQL using the restricted **`hk_app`** non-superuser role (`NOBYPASSRLS`).
- **Database:** Isolated Production PostgreSQL instance/branch (separate from development/staging branches), with Alembic migrations executed separately via `DATABASE_MIGRATION_URL`.
- **Private Document Storage:** Persistent encrypted volume or private S3-compatible bucket outside static web roots (`PAYMENT_PROOF_STORAGE_DIR`) for payment screenshots/PDFs.
- **Outbound OTP Delivery:** Environment-configured `WebhookSMSProvider` (`SMS_PROVIDER=webhook`) pointing to an approved Indian DLT SMS gateway over HTTPS (`SMS_WEBHOOK_URL`, `SMS_WEBHOOK_AUTH_TOKEN`, `SMS_DLT_TEMPLATE_ID`). `dev_local` is rejected at startup in `production`.

## 3. Production Startup Guardrails (`Settings.enforce_production_guards`)
When `APP_ENV=production`:
1. `SMS_PROVIDER="dev_local"` raises `ValidationError` and refuses startup.
2. `SMS_PROVIDER="webhook"` requires `https://` `SMS_WEBHOOK_URL` and non-empty `SMS_WEBHOOK_AUTH_TOKEN`.
3. Placeholder/dev/test `SESSION_SECRET_KEY` strings and short (<32 char) keys are rejected.
4. Wildcard `CORS_ORIGINS="*"` is rejected.
5. `DEV_OTP_CAPTURE_FILE` is forced to `None`.
6. `/api/v1/docs` and `/api/v1/openapi.json` are disabled unless `EXPOSE_API_DOCS_IN_PROD=true`.
