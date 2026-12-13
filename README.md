# HK Chit Manager

HK Chit Manager is a mobile-first, multi-tenant SaaS platform built for independent Indian chit fund companies.

> **Platform Boundary:** HK Chit Manager provides software technology only. It does not operate chit funds, collect or hold chit money, act as a foreman or agent, or guarantee payouts.

---

## Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, `vite-plugin-pwa` (styled using the approved Google Stitch design system)
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, `structlog`
- **Database:** PostgreSQL 16 with Alembic migrations and Row-Level Security (RLS)
- **Testing:** Pytest (`httpx`/TestClient against real PostgreSQL), Vitest, Playwright, TypeScript (`tsc --noEmit`), Vite production build

---

## Current Phase Scope (Phases 1–9 — Complete Core SaaS + Production Security Readiness)

Implemented through Phase 9 (`0008_saas_branding_pilot`):
- Mobile number OTP authentication with rate limiting, expiry, attempt lockouts, and server-tracked sessions
- Development/test-only local OTP provider (`DevLocalSMSProvider`) behind an `SMSProvider` abstraction (blocked in production)
- Global identity & multi-company membership (`users`, `organisations`, `organisation_users`, `company_profiles`, `organisation_branches`, `company_invitations`, `agent_profiles`, `member_profiles`, `chit_schemes`, `chit_scheme_versions`, `scheme_subscriptions`, `scheme_instalments`, `subscription_dues`, `payment_submissions`, `payment_submission_allocations`, `payment_proof_files`, `organisation_receipt_counters`, `approved_payments`, `approved_payment_allocations`, `payment_decisions`, `payment_receipts`, `payment_reversals`, `member_notifications`, `audit_logs`, `otp_challenges`, `user_sessions`)
- Company onboarding workflow (`PENDING_APPROVAL` -> Platform Super Admin `ACTIVE` / `REJECTED` / `DISABLED`)
- Server-side tenant isolation + PostgreSQL Row-Level Security (`hk_app` non-superuser role, `FORCE ROW LEVEL SECURITY`)
- Member & Agent creation/profiles, unique codes per organisation, OTP invitation onboarding, agent-to-member assignment, and Agent/Member portals
- Phase 3 Chit Scheme Management: validated scheme configuration (exact INR `NUMERIC(14,2)` / `Decimal`), draft editing, scheme activation, versioned amendments preserving historical cycles, closure, member enrolment & ticket allocation, instalment schedules, and member-wise dues
- Phase 4 Payment Submissions & Evidence: Member `UPI` (proof required) and `BANK_TRANSFER` submissions, assigned Agent `CASH` collections with provisional `PROV-...` acknowledgements, partial & multiple payments per due, idempotency keys, duplicate UTR blocking, private proof storage + RBAC download endpoint, and Company Admin triage intake
- Phase 5 Payment Approval & Receipts: Exclusive Company Admin verification queue (inspect, approve, reject with mandatory reason), atomic due allocation settlement (`PARTIALLY_PAID` / `APPROVED`), immutable `approved_payments` ledger (`REVOKE DELETE`), sequential `RCPT-YYYY-00001` numbering, pure-Python `%PDF-1.4` receipt export, code/QR authenticity verification, member payment notifications, and controlled payment reversals preserving original records
- Phase 6 Member Self-Service Portal: Mobile-first PWA portal with Member Dashboard, Chit Schemes & Schedules, Payment Options, Proof Submission, Payment Status, Official Receipts & PDFs, Notifications Center, Editable Contact/Nominee Profile, Help & Support, bottom mobile navigation, and offline banner
- Phase 7 Cash Reconciliation & Financial Reporting (`agent_cash_handovers`, `cash_handover_items`, `cash_discrepancies`, `cash_discrepancy_history`, `bank_reconciliations`): Agent cash handover batches (`OFFICE_CASH` / `BANK_DEPOSIT`), admin handover verification, cash discrepancy recording (`SHORTAGE` / `EXCESS` / `MISMATCH`) with append-only resolution history, bank transfer settlement reconciliation (strictly separated from payment approval), backend-computed settlement tracking, 7 financial & compliance reports with date and branch filters, and formula-sanitized CSV + multi-page `%PDF-1.4` exports
- Phase 8 Chit Auctions & Prize Payouts (`chit_auctions`, `auction_bids`, `auction_dividend_allocations`, `prize_payouts`, `payout_histories`): Competitive bid & lottery draw auctions within versioned discount bounds, Standard Chit Funds Act commission & next-cycle dividend rebates, mandatory surety verification gate, separation of payout approval (`APPROVED_FOR_PAYOUT`) from bank transfer ref (`BANK_PAID`), controlled cancellations/reversals, and strictly self-scoped member auction/dividend view (`/member/auctions`)
- Phase 9 Production Hardening, Reliability & SaaS Readiness: Production security headers, per-IP OTP burst rate limiting, disabled production OpenAPI docs, `WebhookSMSProvider` HTTPS gateway adapter, automated backup & RLS restore verification CLI scripts (`backend/scripts/backup_db.py`, `backend/scripts/restore_verify.py`), company white-label branding & `PILOT_FREE` tier (`/company/settings`), and audited tenant JSON data export (`/api/v1/company/data-export`)
- React PWA frontend styled with the approved Google Stitch design system

Pending Deployment / Infrastructure Rollout:
- Stages B–K (`backend/Dockerfile`, GitHub Actions CI/CD, online staging deployment, Capacitor Android signed APK) await Stage A audit approval. Real payment gateway collection remains out of scope.

---

## Documentation Index

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Database ERD & RLS Design](docs/DATABASE_ERD.md)
- [API v1 Reference](docs/API.md)
- [Security Design Notes](docs/SECURITY.md)
- [Scheme Rules & Unresolved Assumptions](docs/SCHEME_RULES_AND_ASSUMPTIONS.md)
- [Payment Submission Workflow (Phase 4)](docs/PAYMENT_SUBMISSION_WORKFLOW.md)
- [Payment Approval, Receipts & Member Portal (Phases 5–6)](docs/PAYMENT_APPROVAL_AND_MEMBER_PORTAL.md)
- [Cash Reconciliation & Financial Reporting (Phase 7)](docs/PHASE7_RECONCILIATION_AND_REPORTING.md)
- [Phase 8 Pre-Implementation Chit Rules Review](docs/PHASE8_CHIT_RULES_REVIEW.md)
- [Auction & Prize Payouts (Phase 8)](docs/PHASE8_AUCTION_AND_PAYOUTS.md)
- [Production Deployment Architecture (Phase 9)](docs/PHASE9_PRODUCTION_DEPLOYMENT_ARCH.md)
- [Security Audit Report (Phase 9)](docs/PHASE9_SECURITY_AUDIT_REPORT.md)
- [Backup & Disaster Recovery Guide (Phase 9)](docs/PHASE9_BACKUP_AND_RECOVERY.md)
- [SaaS Onboarding, Privacy & SLA (Phase 9)](docs/PHASE9_SAAS_ONBOARDING_PRIVACY_SLA.md)
- [Pilot Launch Report (Phase 9)](docs/PHASE9_PILOT_LAUNCH_REPORT.md)
- [Stage A DevOps & Mobile Pilot Audit](docs/DEVOPS_AUDIT.md)
- [Project Status](docs/PROJECT_STATUS.md)
- [Phase Plan](docs/PHASE_PLAN.md)
- [Technical Risks](docs/TECHNICAL_RISKS.md)

---

## Environment Setup Guide

### 1. Prerequisites
- Python 3.12+
- Node.js 22+ and npm (on Windows with `Restricted` PowerShell policy, use `npm.cmd` / `npx.cmd`)
- PostgreSQL 16+ (local service, WSL2 PostgreSQL, or `docker compose up -d postgres`)

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and replace all placeholder secrets:
```powershell
Copy-Item .env.example .env
```
Key variables:
- `DATABASE_MIGRATION_URL`: Database owner URL used by Alembic (`hk_migrator`)
- `DATABASE_URL`: Non-superuser runtime URL used by FastAPI (`hk_app`, `NOBYPASSRLS`)
- `TEST_DATABASE_MIGRATION_URL` / `TEST_DATABASE_URL`: Dedicated test database URLs
- `SESSION_SECRET_KEY`: Random string >= 32 characters (must not be a placeholder in production)
- `SMS_PROVIDER`: `dev_local` in `development`/`test` (blocked at startup if `APP_ENV=production`)

### 3. Provision PostgreSQL Roles & Databases
Create the migration owner (`hk_migrator`), least-privilege runtime role (`hk_app` with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`), and both `hk_chit_manager` and `hk_chit_manager_test` databases.

### 4. Backend Setup & Migrations
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -e "backend[dev]"
backend\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head
```

Run the backend API server:
```powershell
backend\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Promote a synthetic local dev Platform Super Admin (never commit real numbers):
```powershell
backend\.venv\Scripts\python.exe -m app.cli promote-super-admin --mobile 9999900001 --name "Platform Admin"
```

### 5. Frontend Setup
```powershell
Set-Location frontend
npm.cmd install
npm.cmd run dev
```

---

## Test Execution Guide

### Backend Tests (Pytest against real PostgreSQL + RLS)
```powershell
backend\.venv\Scripts\pytest.exe backend\tests -v
```

### Backend Lint
```powershell
backend\.venv\Scripts\ruff.exe check backend\app backend\tests
```

### Frontend Type-Check, Unit Tests & Production Build
```powershell
Set-Location frontend
npm.cmd run typecheck
npm.cmd run test:unit
npm.cmd run build
```

### Frontend Playwright E2E Tests
Requires the backend (`127.0.0.1:8000`) and frontend (`127.0.0.1:5173`) running with `APP_ENV=development` and `SMS_PROVIDER=dev_local`:
```powershell
Set-Location frontend
npx.cmd playwright install chromium
npm.cmd run test:e2e
```
