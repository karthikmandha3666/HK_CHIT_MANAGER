# HK Chit Manager — Proposed Architecture

This document defines the target architecture for **HK Chit Manager** in accordance with the Master Development Instructions.

---

## 1. Architectural Principles

1. **Multi-Tenancy from Day One:** Every company-owned entity includes `company_id` and is isolated at both the **FastAPI service layer** and the **PostgreSQL Row-Level Security (RLS)** layer.
2. **Server-Side Authority:** Client-supplied tenant headers or path parameters (e.g., `X-Company-ID` or `/companies/{company_id}/...`) are treated as *selection hints* only and must be validated against an **active membership** record for the authenticated user on every request.
3. **Role & Boundary Separation:**
   - **Platform Super Admin:** Manages platform-level company onboarding/status and system health. Explicitly blocked (by RBAC and RLS) from unrestricted access to tenant financial records, member ledgers, and payment approvals.
   - **Company Admin:** Full operational control within their own active company/companies. **Only role authorised to approve or reject payments.**
   - **Collection Agent:** Scoped to **assigned members** within their active company. May record cash collections and issue provisional acknowledgements, but **cannot approve payments**.
   - **Member:** Scoped strictly to **their own records** within their active company. May submit payment information and supporting evidence. Never sees other members' financial data.
4. **Financial Integrity:**
   - All money values use **INR** with exact fixed-point representation (`NUMERIC(14, 2)` in PostgreSQL, `Decimal` in Python/SQLAlchemy/Pydantic, serialized as exact decimal strings in JSON to prevent JS IEEE-754 float precision loss). Never use `float`.
   - **Submitted/provisional payments != approved ledger entries.**
   - **Append-only financial truth:** Approved financial records are never silently deleted or overwritten; corrections require explicit **reversal** and **adjustment** entries linked to the original record.
   - **No payment gateway / real-money processing in Phase 1:** The platform provides technology only and never holds funds or acts as foreman/agent.
5. **Design-Deferral Rule (Google Stitch):**
   - Frontend architecture establishes clean routing, typed API integration, state/auth/tenant context, and minimal structural placeholder components. Final visual design tokens and layouts wait for approved Google Stitch designs.

---

## 2. Recommended Repository Structure

```text
HK-Chit-Manager/
├── README.md
├── .gitignore
├── .editorconfig
├── .env.example                     # Safe template only; never real secrets
├── docker-compose.yml               # Local PostgreSQL (+ optional dev services)
├── docs/
│   ├── PROJECT_STATUS.md
│   ├── ARCHITECTURE.md
│   ├── PHASE_PLAN.md
│   └── TECHNICAL_RISKS.md
├── backend/
│   ├── pyproject.toml               # Dependencies, pytest, ruff/mypy config
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/                # Ordered schema + RLS migrations
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, lifespan, routers
│   │   ├── core/
│   │   │   ├── config.py            # Environment-based Pydantic Settings
│   │   │   ├── logging.py           # Structured JSON logging + correlation ID
│   │   │   ├── security.py          # Password/OTP hashing, JWT/session tokens
│   │   │   ├── tenancy.py           # Tenant context & membership verification
│   │   │   └── rbac.py              # Role & permission dependencies
│   │   ├── db/
│   │   │   ├── base.py              # SQLAlchemy DeclarativeBase + TenantMixin
│   │   │   ├── session.py           # Engine, session factory, RLS SET LOCAL hook
│   │   │   └── types.py             # MoneyDecimal (NUMERIC 14,2) & audit mixins
│   │   ├── models/                  # SQLAlchemy ORM models (split by domain)
│   │   │   ├── user.py
│   │   │   ├── company.py
│   │   │   ├── membership.py
│   │   │   ├── audit_log.py
│   │   │   ├── scheme.py            # Later phase: versioned chit schemes
│   │   │   ├── member.py            # Later phase: member profiles & agent map
│   │   │   └── payment.py           # Later phase: submissions & ledger entries
│   │   ├── schemas/                 # Pydantic v2 request/response DTOs
│   │   ├── services/                # Pure business rules & DB orchestration
│   │   └── api/
│   │       └── v1/
│   │           ├── router.py
│   │           ├── health.py
│   │           ├── auth.py
│   │           ├── companies.py
│   │           ├── memberships.py
│   │           └── audit_logs.py
│   └── tests/
│       ├── conftest.py              # PostgreSQL test DB + isolated tenant fixtures
│       ├── unit/                    # Monetary math, validators, RBAC helpers
│       ├── integration/             # API + DB + RLS cross-tenant isolation tests
│       └── security/                # Privilege escalation & super-admin boundary tests
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts               # React + Vite + PWA plugin configuration
    ├── index.html
    ├── public/
    │   └── icons/                   # PWA icons (placeholder until Stitch assets)
    ├── src/
    │   ├── main.tsx
    │   ├── App.tsx
    │   ├── config/
    │   │   └── env.ts               # Typed VITE_* env vars
    │   ├── lib/
    │   │   ├── apiClient.ts         # Fetch wrapper + auth + X-Company-ID header
    │   │   └── money.ts             # Safe INR display formatting (no float math)
    │   ├── contexts/
    │   │   ├── AuthContext.tsx      # Authenticated user & active memberships
    │   │   └── TenantContext.tsx    # Active company selection
    │   ├── components/
    │   │   ├── common/              # LoadingState, EmptyState, ErrorBanner
    │   │   └── layout/              # Minimal structural shell (placeholders)
    │   ├── routes/
    │   │   └── ProtectedRoute.tsx   # Auth + role + active tenant guards
    │   └── pages/                   # Placeholder role/workspace views
    └── tests/
        └── e2e/                     # Playwright end-to-end tests
```

---

## 3. Proposed Database Architecture (PostgreSQL + RLS)

### 3.1 Core Multi-Tenant & Identity Schema (Foundation)

```text
users
  - id (UUID, PK)
  - email / phone (unique, normalized)
  - full_name
users
  - id (UUID, PK)
  - mobile_number (VARCHAR(20), UNIQUE, normalized +91XXXXXXXXXX)
  - full_name (VARCHAR(150), nullable)
  - is_platform_super_admin (BOOLEAN, default FALSE)
  - is_active (BOOLEAN, default TRUE)
  - created_at, updated_at

organisations
  - id (UUID, PK)
  - name, slug (UNIQUE)
  - status (ENUM: PENDING_APPROVAL, ACTIVE, REJECTED, DISABLED)
  - rejection_reason, disabled_reason
  - approved_by_user_id (UUID, FK -> users.id, nullable)
  - approved_at (TIMESTAMPTZ, nullable)
  - created_by_user_id (UUID, FK -> users.id)
  - created_at, updated_at

organisation_users
  - id (UUID, PK)
  - organisation_id (UUID, FK -> organisations.id, NOT NULL)
  - user_id (UUID, FK -> users.id, NOT NULL)
  - role (ENUM: COMPANY_ADMIN, COLLECTION_AGENT, MEMBER)
  - status (ENUM: ACTIVE, INVITED, SUSPENDED, REMOVED)
  - UNIQUE (organisation_id, user_id)
  - UNIQUE (organisation_id, id)  -- composite FK target for future tenant tables

company_profiles
  - id (UUID, PK)
  - organisation_id (UUID, FK -> organisations.id, UNIQUE)
  - legal_name, registration_number, pan_or_tax_id
  - contact_email, contact_phone, address_line1, address_line2, city, state, pincode

organisation_branches
  - id (UUID, PK)
  - organisation_id (UUID, FK -> organisations.id, NOT NULL)
  - name, code, address, city, state, pincode, is_head_office, is_active
  - UNIQUE (organisation_id, code), UNIQUE (organisation_id, id)

company_invitations
  - id (UUID, PK)
  - organisation_id (UUID, FK -> organisations.id, NOT NULL)
  - invited_mobile_number, role, status (PENDING, ACCEPTED, EXPIRED, REVOKED)
  - token_hash (UNIQUE), invited_by_user_id, accepted_by_user_id, expires_at, accepted_at

otp_challenges & user_sessions
  - otp_challenges: time-limited, attempt-limited HMAC-SHA256 OTP challenges
  - user_sessions: tracked opaque bearer sessions with expiry & revocation

audit_logs
  - id (UUID, PK)
  - organisation_id (UUID, FK -> organisations.id, NULLABLE for platform/auth events)
  - actor_user_id (UUID, FK -> users.id, NULLABLE)
  - actor_role, event_type, resource_type, resource_id
  - details (JSONB, sanitized; never stores OTP/tokens/secrets)
  - ip_address, request_id, created_at (immutable via PostgreSQL trigger)
```

### 3.2 Domain Tables (Subsequent Phases, Designed Now for Cohesion)

- **`chit_schemes` & `chit_scheme_versions`** (`company_id` scoped):
  - `chit_schemes`: immutable identity of a scheme (`id`, `company_id`, `code`, `name`, `status`).
  - `chit_scheme_versions`: versioned terms (`version_number`, `chit_value_inr NUMERIC(14,2)`, `duration_months`, `member_count`, `installment_amount_inr NUMERIC(14,2)`, `commission_percent NUMERIC(5,2)`, `rules_json JSONB`, `effective_from`, `is_locked`). Once members are enrolled or auctions/installments begin, active versions are locked; edits create a new version.
- **`company_member_profiles`** (`company_id` scoped):
  - Links a `company_membership` (`member`) to company-specific member code, KYC/contact metadata, and `assigned_agent_membership_id` (for Collection Agent scoping).
- **`payment_submissions`** (`company_id` scoped):
  - Created by Member (self-submitted evidence) or Collection Agent (cash collected + provisional acknowledgement number).
  - Status lifecycle: `submitted` / `provisional_cash_collected` → `approved` | `rejected` (only `company_admin` can transition to `approved` or `rejected`).
  - Does **not** itself alter member balance until approved into the ledger.
- **`ledger_entries`** (`company_id` scoped, append-only):
  - Created **only** upon Company Admin approval of a payment, scheduled installment debit, dividend/payout posting, or explicit **reversal/adjustment** referencing `reverses_entry_id`.
  - `amount_inr NUMERIC(14, 2)` with `CHECK (amount_inr > 0)` and explicit `entry_direction` (`debit` / `credit`) + `entry_type` (`installment_due`, `payment_credit`, `reversal`, `adjustment`).
  - Database trigger/permissions prevent `UPDATE` or `DELETE` on `ledger_entries` and `audit_logs`.

### 3.3 PostgreSQL Row-Level Security (RLS) Design

1. **Application DB Role:** The FastAPI backend connects using a **non-superuser** PostgreSQL role (e.g., `hk_app_user`) that does **not** have `BYPASSRLS`. (Migrations run under a dedicated migration role or table owner, and tables use `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`.)
2. **Transaction-Scoped Context:** At the start of every tenant-scoped DB transaction, the backend dependency sets PostgreSQL session settings via `SET LOCAL`:
   - `app.current_user_id`
   - `app.current_company_id`
   - `app.current_role` (`company_admin`, `collection_agent`, `member`, or `platform_super_admin`)
   - Using `SET LOCAL` ensures settings automatically clear when the transaction ends, preventing connection-pool context leakage.
3. **RLS Policies on Tenant-Scoped Tables:**
   - Base tenant isolation policy on every table containing `company_id`:
     ```sql
     company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid
     ```
   - **Role-narrowing policies** (defense in depth alongside FastAPI service checks):
     - `platform_super_admin`: denied `SELECT`/`INSERT`/`UPDATE`/`DELETE` on financial tables (`payment_submissions`, `ledger_entries`, `company_member_profiles`) unless an explicit sanitized non-financial support table is permitted.
     - `collection_agent`: `SELECT` restricted to assigned members and their payment submissions.
     - `member`: `SELECT` restricted to rows belonging to `app.current_user_id` (own profile, own submissions, own ledger entries).
4. **Defense-in-Depth:** FastAPI services *also* include explicit `.where(Model.company_id == ctx.company_id)` and role checks so a bug in either layer cannot leak cross-tenant data.

---

## 4. API & Frontend Architecture

- **API Style:** RESTful JSON under `/api/v1`, OpenAPI docs auto-generated by FastAPI (`/docs` / `/openapi.json`, configurable to disable in production if needed).
- **Tenant Resolution Flow:**
  1. Client authenticates → receives short-lived access token + user memberships list (`[{company_id, company_name, role, status}]`).
  2. Client passes active company selection via `X-Company-ID` header (or explicit route param).
  3. Backend `get_tenant_context` dependency verifies: valid token → user active → `company_memberships` has `(user_id, company_id, status='active')` → company `status='active'` → injects immutable `TenantContext(user_id, company_id, role)` and binds `SET LOCAL` on the DB session.
- **Frontend PWA Foundation:**
  - Mobile-first viewport and `vite-plugin-pwa` manifest/service worker configured with **network-only** strategy for `/api/*` (never cache sensitive financial API responses in the service worker cache).
  - Structural placeholders only (`AppShell`, `AuthGuard`, `TenantSwitcher`, `EmptyState`, `ErrorBanner`, `LoadingSpinner`) until Google Stitch designs are supplied.
