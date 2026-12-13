# HK Chit Manager — Project Status

**Updated:** 2026-12-13  
**Workspace Path:** `E:\Projects\HK-Chit-Manager`  
**Current Phase:** Phases 8 & 9 — Auction/Payout Management & Production Readiness (Completed; Stage A DevOps Audit ready ahead of Docker/CI/Staging/Capacitor implementation)

---

## 1. Executive Summary

- **Phase 8 (`0007_auctions_and_payouts`):** Implements monthly chit auctions (`COMPETITIVE_BID` / `LOTTERY_DRAW`), strict single-win ticket locking (`is_prized`), Standard Chit Funds Act foreman commission & next-cycle dividend rebates, surety verification gate (`surety_verified`), separation of `APPROVED_FOR_PAYOUT` from `BANK_PAID`, controlled reversals/cancellations, `/company/auctions`, member-scoped `/member/auctions`, Playwright E2E (`1 passed` in `1.9m`), and backend integration/RLS tests (`3 passed`).
- **Phase 9 (`0008_saas_branding_pilot`):** Implements production security headers & per-IP auth burst rate limiting, disabled prod Swagger docs, configurable HTTPS `WebhookSMSProvider`, PostgreSQL RLS tightening on `company_profiles`, white-label branding & `PILOT_FREE` quotas (`/company/settings`), tenant JSON data export, automated backup & RLS restore verification scripts (`scripts/backup_db.py`, `scripts/restore_verify.py` -> `PASS` across `33` forced RLS tables), `npm audit` (`0` vulnerabilities), Vite PWA production build (`82 modules transformed`), and Phase 9 security/penetration suite (`4 passed`).
- **DevOps / Staging / Mobile Pilot (Stage A):** Read-only audit complete; implementation of Stages B–K (Dockerfiles, GitHub Actions CI/CD, live staging host setup, Capacitor Android APK) awaits approval.

Phase 7 implements agent cash handovers, admin physical verification, cash discrepancy recording with immutable history, bank transfer settlement reconciliation (strictly separated from payment approval), backend-computed settlement status tracking, 7 financial/compliance reports with date/branch filters, and formula-sanitized CSV + `%PDF-1.4` exports on top of Phases 1–6:

- **Phase 7 Backend & DB (`0006_reconciliation_reports`):** `36 passed` across all backend test suites (`4 passed` in `tests/test_reconciliation_reports_phase7.py`), `ruff check app tests` clean (`All checks passed!`).
- **Phase 7 E2E:** `6 passed (10.0m)` across all 6 Playwright specs (`onboarding`, `phase2`, `phase3`, `phase4`, `phase5_6`, `phase7_reconciliation_reports`).
- **Phase 8 Rules Prep:** Unresolved business-rule questions documented in [PHASE8_CHIT_RULES_REVIEW.md](docs/PHASE8_CHIT_RULES_REVIEW.md) (zero Phase 8 code written).

Phases 5 and 6 implement Company Admin verification, sequential official receipts, controlled reversals, and the mobile-first Member Self-Service Portal on top of Phases 1–4:
- **Backend (`backend/`):** FastAPI `/api/v1`, Alembic `0005_approvals_receipts` (`organisation_receipt_counters`, `approved_payments`, `approved_payment_allocations`, `payment_decisions`, `payment_receipts`, `payment_reversals`, `member_notifications`), pure-Python `%PDF-1.4` receipt generation (`pdf_service.py`), verification endpoint (`/receipts/verify`), immutable financial ledger controls (`REVOKE DELETE` + `FORCE ROW LEVEL SECURITY`), and strictly member-owned portal endpoints (`/member/dashboard`, `/member/approved-payments`, `/member/receipts/*`, `/member/notifications/*`, `PATCH /member/profile`, `/member/support`).
- **Frontend (`frontend/`):** Admin `Payment Verification Queue` (`/company/payment-submissions`) with Inspect/Approve/Reject and `Digital Receipts & Approved Ledger` (`/company/receipts`) with PDF downloads, verification tool, and reversals; Member mobile-first PWA (`MemberDashboardPage`, `MemberSchemesPage`, `MemberPaymentOptionsPage`, `MemberReceiptsPage`, `MemberNotificationsPage`, editable `MemberProfilePage`, `MemberSupportPage`, bottom tab bar & offline detection).
- **Verification:** `ruff check app tests` (`0` errors), `pytest tests -v` (`32 passed, 0 failed`), `tsc --noEmit` (`0` errors), Vitest (`1 passed`), `vite build` (`76 modules transformed`), and Playwright E2E (`onboarding`, `phase2`, `phase3`, `phase4`, `phase5_6_approvals_portal` — all `5` specs passed across Phases 1–6).
- **Excluded per Phases 5–6 scope:** Cash reconciliation, bank statement matching, reporting exports (Phase 7), and chit auction execution/payouts.
- **Workflow Documentation:** [PAYMENT_APPROVAL_AND_MEMBER_PORTAL.md](PAYMENT_APPROVAL_AND_MEMBER_PORTAL.md).

---

## 2. Repository & Git Audit Findings

| Audit Check | Observed State | Details |
| :--- | :--- | :--- |
| **Directory Structure** | Empty | `Get-ChildItem -Force` on `E:\Projects\HK-Chit-Manager` returned zero files and zero subdirectories before Phase 0 docs were added. |
| **Git Status & Branch** | Not initialized | `git status` failed (`fatal: not a git repository`). No `.git` directory, branches, tags, or commit history exist. |
| **Frontend Application** | Missing | No `package.json`, `vite.config.*`, `tsconfig.json`, React source files, or PWA manifest/service worker exist. |
| **Backend Application** | Missing | No `pyproject.toml`, `requirements*.txt`, FastAPI entrypoint, Pydantic schemas, SQLAlchemy models, or logging setup exist. |
| **Database & Migrations** | Missing | No PostgreSQL instance configured, no `alembic.ini`, no `alembic/` folder, and no initial schema migration. |
| **Tests & QA Tooling** | Missing | No `pytest` configuration, test suites, Playwright E2E setup, or frontend build/type-check scripts exist. |
| **Environment & Secrets** | Clean (none present) | No `.env`, `.env.*`, credential files, OTP secrets, or git history exist. No secret exposure risk at this time. |
| **Documentation** | Phase 0 only | Prior to Phase 0, no `README.md` or `docs/` existed. Phase 0 introduces only the four planning/audit documents under `docs/`. |

---

## 3. Existing Files and Their Purpose

Prior to Phase 0 deliverables, **no files existed** in `E:\Projects\HK-Chit-Manager`.

After Phase 0 completion, the repository contains only:

| File Path | Purpose |
| :--- | :--- |
| `docs/PROJECT_STATUS.md` | Records the Phase 0 audit findings, missing components, stack verification, and development prerequisites. |
| `docs/ARCHITECTURE.md` | Defines the recommended repository layout, multi-tenant FastAPI + React PWA architecture, PostgreSQL RLS data model, monetary precision, and audit strategy. |
| `docs/PHASE_PLAN.md` | Outlines the step-by-step Phase 1 implementation sequence and subsequent high-level delivery phases with quality gates. |
| `docs/TECHNICAL_RISKS.md` | Catalogs security, multi-tenancy, financial integrity, compliance, and environment risks with concrete mitigations. |

---

## 4. Approved Stack Configuration Check

| Stack Layer | Approved Technology | Current Configuration Status |
| :--- | :--- | :--- |
| **Frontend** | React + TypeScript + Vite + PWA | **Not configured.** Node.js `v24.21.0` and npm `11.19.0` are installed on the host, but no frontend project exists. |
| **Backend** | Python + FastAPI + Pydantic + SQLAlchemy | **Not configured.** Python `3.12.10` (`pip 25.0.1`) is installed on the host; global `pip list` shows only `pip` (no virtualenv or backend packages installed). |
| **Database** | PostgreSQL + Alembic | **Not configured / Not installed locally.** `psql` is not on `PATH`, `C:\Program Files\PostgreSQL` does not exist, and no PostgreSQL Windows service was found. |
| **Testing** | Pytest + Playwright + Vite build/`tsc` | **Not configured.** No test runner or browser binaries installed. |
| **Containers** | Docker (where appropriate) | **Not available.** `docker` is not on `PATH`; `C:\Program Files\Docker` is an empty directory. |

---

## 5. Missing Architecture Components

All foundational layers are currently missing and must be built cleanly in the appropriate phases:

1. **Version Control & Hygiene:** `.git` repository, `.gitignore`, `.editorconfig`, `.env.example` (never real secrets).
2. **Backend Core (`backend/`):**
   - FastAPI application factory, health/readiness endpoints, structured JSON logging, and request/correlation ID middleware.
   - Environment-based configuration (`pydantic-settings`).
   - SQLAlchemy async/sync engine setup with PostgreSQL connection pooling and session-scoped RLS context setter (`SET LOCAL app.current_tenant_id` / `app.current_user_id`).
   - Alembic migration framework configured for PostgreSQL (schemas, constraints, triggers, RLS policies).
3. **Identity, Multi-Tenancy & RBAC:**
   - User accounts, active company memberships (many-to-many with roles: `company_admin`, `collection_agent`, `member`), and platform-level `super_admin` flag/role with strictly bounded scope (no unrestricted access to tenant financial data).
   - Server-side tenant membership verification (never trusting client-supplied `company_id` without active membership check).
   - Immutable `audit_logs` table and service helper.
4. **Core Domain Foundations (for respective phases):**
   - Company profile & settings (tenant root).
   - Versioned chit scheme configuration & validation.
   - Member enrollment, agent-to-member assignment, and immutable financial ledger (pending/submitted vs. approved transactions, controlled reversals/adjustments, `NUMERIC`/paise precision).
5. **Frontend Foundation (`frontend/`):**
   - React + TypeScript + Vite + PWA scaffold (`vite-plugin-pwa`).
   - Typed API client, auth/tenant switcher state, role-aware route guards, error/loading/empty state primitives, and clearly marked placeholder layouts awaiting approved Google Stitch UI designs.
6. **Quality & Verification Harness:**
   - `pytest` + PostgreSQL test database fixture verifying RLS isolation, RBAC boundaries, and monetary precision.
   - Playwright E2E harness + `tsc --noEmit` + Vite production build checks.

---

## 6. Development Prerequisites (Before Starting Phase 1)

Before Phase 1 implementation and verification can pass all quality gates, the following local environment prerequisites must be addressed:

1. **PostgreSQL Runtime (Required):**
   - Install **PostgreSQL 16+** locally (e.g., via `winget` or official installer) OR install **Docker Desktop** to run PostgreSQL in a container (`docker-compose.yml`), OR provide connection details to a dedicated local/dev PostgreSQL instance.
   - PostgreSQL is mandatory from Phase 1 because **Row-Level Security (RLS)** and **Alembic migrations** cannot be faithfully tested on SQLite.
2. **PowerShell Execution Policy / Script Invocation (Windows Note):**
   - Current PowerShell execution policy is `Restricted`, causing bare `npm` (`npm.ps1`) to fail with `UnauthorizedAccess`.
   - Resolution options: run `npm.cmd` / `npx.cmd` in scripts, use `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or run frontend commands via `cmd /c npm ...`.
3. **Python Virtual Environment:**
   - Create an isolated virtual environment (e.g., `backend/.venv`) before installing FastAPI, Pydantic, SQLAlchemy, Alembic, Psycopg, and Pytest.
4. **Git Initialization:**
   - Confirm whether `git init` (with `main` branch and `.gitignore`) should be executed as the first step of Phase 1. (No commits/pushes will be made without explicit approval.)
