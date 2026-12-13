# HK Chit Manager — Phased Implementation Plan

This roadmap sequences delivery into controlled, verifiable phases. Work proceeds **only** on the explicitly approved phase, and every phase must pass the Mandatory Quality Gates before moving forward.

---

## Phase 0 — Repository Audit and Implementation Plan (Current)
- **Goal:** Inspect repository, environment, stack readiness, and define architecture, risks, and Phase 1 plan.
- **Deliverables:** `docs/PROJECT_STATUS.md`, `docs/ARCHITECTURE.md`, `docs/PHASE_PLAN.md`, `docs/TECHNICAL_RISKS.md`.
- **Status:** Complete upon user review and approval.

---

## Phase 1 — Core Platform Foundation, Multi-Tenancy, Auth & RLS Skeleton
**Objective:** Establish the runnable vertical skeleton across PostgreSQL, FastAPI, and React/Vite PWA with real multi-tenant isolation, RBAC, audit logging, and automated tests—without implementing out-of-scope payment gateway or full chit auction features early.

### Phase 1 Implementation Sequence

1. **Workspace & Environment Hygiene**
   - Initialize Git repository (`main` branch, subject to approval; no auto-commits/pushes).
   - Add `.gitignore`, `.editorconfig`, `.env.example`, and root `README.md` with local setup instructions.
   - Add `docker-compose.yml` (optional PostgreSQL 16 service) and verify local PostgreSQL connectivity.

2. **Backend Project & Core Infrastructure (`backend/`)**
   - Set up `backend/pyproject.toml` with FastAPI, Pydantic v2, `pydantic-settings`, SQLAlchemy 2.x, `psycopg[binary]`, Alembic, `passlib`/`argon2-cffi`, `PyJWT`, `structlog` (or structured JSON logging), and `pytest` + `httpx`.
   - Implement `app/core/config.py` (strict env validation, no hardcoded secrets), `app/core/logging.py` (JSON logs + request IDs, secret redaction), and `app/main.py` (`/api/v1/health` and `/api/v1/ready` DB ping).

3. **Database Foundation, Migrations & PostgreSQL RLS**
   - Configure Alembic (`backend/alembic/`) targeting PostgreSQL.
   - Create initial migration (`0001_core_tenancy_auth_audit`):
     - `users`, `companies`, `company_memberships`, `audit_logs`.
     - Dedicated non-superuser app role (`hk_app_user`) or RLS-enforced session role configuration.
     - `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on `company_memberships` and tenant-scoped tables, plus immutability rules/triggers on `audit_logs`.
   - Implement `app/db/session.py` to set transaction-scoped `SET LOCAL app.current_user_id`, `app.current_company_id`, `app.current_role`.

4. **Authentication, Tenant Resolution, RBAC & Audit Service**
   - Implement auth endpoints (register/seed synthetic dev users via CLI or endpoint rules as approved, login, token refresh/me, logout).
   - Implement `get_current_user` and `get_tenant_context` dependencies:
     - Validates server-side active membership in `company_memberships` for any `X-Company-ID` / route `company_id`.
     - Rejects inactive/suspended companies or revoked memberships.
   - Implement RBAC guards (`require_platform_super_admin`, `require_company_admin`, `require_roles(...)`) ensuring Super Admin cannot query tenant financial endpoints/tables.
   - Implement `AuditService` recording login events, failed tenant access attempts, company creation, and membership/role changes.

5. **Minimal Tenant & Membership Endpoints**
   - Platform Super Admin: create/list companies (non-financial metadata only), suspend/activate company, assign initial Company Admin.
   - Company Admin: manage memberships within their active company (invite/create member or agent membership, update status/role within own company only).
   - Authenticated user: list own active companies/memberships (`/api/v1/me/memberships`) and view own profile.

6. **Frontend PWA Architectural Skeleton (`frontend/`)**
   - Scaffold Vite + React + TypeScript + `vite-plugin-pwa` (strict network-only for `/api/*`).
   - Implement `env.ts`, `apiClient.ts` (attaching auth token and `X-Company-ID`), `AuthContext`, `TenantContext`, and `ProtectedRoute`.
   - Create **temporary, clearly marked placeholder views** (`LoginPage`, `CompanySelectorPage`, `AdminPlaceholder`, `AgentPlaceholder`, `MemberPlaceholder`, `SuperAdminPlaceholder`) plus reusable `LoadingState`, `EmptyState`, and `ErrorBanner` foundations—deferring final visual design until Google Stitch designs arrive.

7. **Phase 1 Automated Test Suite & Quality Gate Verification**
   - **Pytest unit & integration tests (against real PostgreSQL):**
     - Cross-tenant isolation tests (User A in Company 1 cannot read/write Company 2 even by spoofing `X-Company-ID` or querying directly without `SET LOCAL` context).
     - Multi-company user switching tests (active membership vs. suspended/revoked membership).
     - Super Admin boundary tests (cannot access tenant-restricted data/endpoints).
     - Audit log creation and immutability tests.
   - **Frontend checks:** `tsc --noEmit`, `vite build`, and Playwright smoke tests (login, company switch, role-guarded placeholder routes, error/empty states).

---

## Subsequent Phases (High-Level Roadmap — Do Not Start Until Approved)

- **Phase 2 — Chit Schemes (Versioned), Members & Agent Assignments**
  - `chit_schemes`, `chit_scheme_versions` (validated rules, version locking), `company_member_profiles`, agent-to-member assignment scoping, and corresponding RLS policies + tests.
- **Phase 3 — Payment Submissions, Provisional Cash Collection & Approval Ledger**
  - Member payment evidence submission, Collection Agent cash collection + provisional acknowledgement, Company Admin approval/rejection workflow, immutable `ledger_entries` (INR `NUMERIC(14,2)`), and controlled reversal/adjustment entries.
- **Phase 4 — Chit Auctions / Draws, Installment Schedules & Statements**
  - Monthly installment generation, dividend/prize calculations using exact `Decimal` INR math, member statements, and Company Admin operational reports.
- **Phase 5 — Google Stitch UI Implementation & PWA Polish**
  - Replace Phase 1 placeholder views with approved Google Stitch designs, responsive mobile-first layouts, accessibility checks, and full Playwright visual/E2E verification.
- **Phase 6 — Hardening, Security Audit & Deployment Readiness**
  - Rate limiting, backup/restore drills, observability verification, load/RLS audit, and production deployment checklist.

---

## Mandatory Quality Gate Checklist (Applied at Every Phase End)
1. Features implemented.
2. Files created or modified.
3. Database changes and migration details.
4. Tests executed and actual results.
5. Frontend build and type-check results.
6. Security and tenant-isolation test results.
7. Known issues and limitations.
8. Screenshots or other evidence where applicable.
9. Updated documentation.
10. Recommended next step.
