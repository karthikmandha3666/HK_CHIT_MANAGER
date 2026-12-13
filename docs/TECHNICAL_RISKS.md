# HK Chit Manager — Technical & Security Risk Register

This document tracks technical, security, data-integrity, and environment risks identified during Phase 0, along with mandatory mitigations.

---

## 1. Multi-Tenancy & Access Control Risks

| ID | Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **SEC-01** | **Cross-tenant data leakage via trusted `company_id`** (IDOR / spoofed header or path parameter) | Critical | Never trust client-supplied `company_id`. Resolve tenant strictly via server-side lookup in `company_memberships` (`status = 'active'`) + `companies` (`status = 'active'`). Enforce PostgreSQL RLS on every tenant-scoped table as defense in depth. |
| **SEC-02** | **PostgreSQL RLS bypass via privileged DB role or pooled connection** | Critical | Backend runtime must connect as a non-superuser role without `BYPASSRLS`. Apply `FORCE ROW LEVEL SECURITY` on tenant tables. Set session variables with `SET LOCAL` inside explicit transactions so context resets on commit/rollback and never leaks across pooled connections. |
| **SEC-03** | **Platform Super Admin unrestricted financial data access** | High | Enforce explicit RBAC denial + RLS denial preventing `platform_super_admin` from reading company member ledgers, payment submissions, or financial records. Super Admin accesses only non-financial platform administration metadata. |
| **SEC-04** | **Horizontal privilege escalation among Members or Agents** | High | Members must only access rows tied to their own `membership_id`/`user_id`. Collection Agents must only access members explicitly assigned to them. Enforce both in service queries and RLS policies, and verify with negative Playwright/Pytest tests. |
| **SEC-05** | **Multi-company user role confusion** | Medium | A user can hold different roles in Company A (e.g., `company_admin`) and Company B (e.g., `member`). Never store a single global tenant role on `users`; always derive role from `(user_id, company_id)` in `company_memberships` per request. |

---

## 2. Financial & Business-Logic Integrity Risks

| ID | Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **FIN-01** | **Floating-point rounding drift in INR calculations** | Critical | Store monetary values as `NUMERIC(14, 2)` in PostgreSQL, process with Python `decimal.Decimal` (explicit rounding policy where needed), and serialize in JSON APIs as exact decimal strings (or integer paise) rather than JS `number`. Never use `float`. |
| **FIN-02** | **Submitted/provisional payment treated as approved balance** | High | Keep `payment_submissions` strictly separate from `ledger_entries`. Only `company_admin` approval transitions a submission and atomically writes a `ledger_entries` credit row. |
| **FIN-03** | **Silent deletion or mutation of financial history** | Critical | Forbid `DELETE` and `UPDATE` on `ledger_entries` and `audit_logs` via service design and PostgreSQL triggers/permissions. Corrections must create linked reversal and adjustment rows. |
| **FIN-04** | **Uncontrolled edits to active chit scheme terms** | High | Version all scheme rules (`chit_scheme_versions`). Lock a scheme version as soon as enrollments or cycles start; require creating a new version for term changes. |
| **FIN-05** | **Regulatory / platform liability boundary blur** | Medium | Keep Phase 1 free of payment gateway integrations or fund-holding flows; ensure copy, logs, and acknowledgements reflect that HK Chit Manager is a SaaS technology provider only and provisional cash receipts are not company-approved settlements. |

---

## 3. Application, PWA & Supply-Chain Risks

| ID | Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **APP-01** | **PWA service worker caching sensitive API responses** | High | Configure `vite-plugin-pwa` / Workbox so `/api/*` routes are strictly `NetworkOnly` and never cached in browser Cache Storage. Clear client auth/tenant memory state on logout or tenant switch. |
| **APP-02** | **Secret or OTP leakage in logs, code, or git history** | Critical | Store secrets exclusively in environment variables; add `.env` and key files to `.gitignore` before any code is written; configure structured logger redaction for `Authorization`, cookies, passwords, and OTPs. |
| **APP-03** | **Premature UI coupling before Google Stitch designs** | Low | Keep Phase 1 frontend components strictly structural with minimal, easily replaceable placeholder styling and clean separation between data hooks/contexts and presentation components. |

---

## 4. Environment & Tooling Risks (Observed in Phase 0)

| ID | Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **ENV-01** | **PostgreSQL and Docker are not currently installed on the host** | High | Install PostgreSQL 16+ or Docker Desktop (or configure a reachable dev PostgreSQL instance) before executing Phase 1 migrations and RLS integration tests. Never substitute SQLite for RLS validation. |
| **ENV-02** | **PowerShell `Restricted` execution policy blocks `npm.ps1`** | Low | Invoke `npm.cmd` / `npx.cmd` in automated scripts and command runs, or allow `RemoteSigned` for the current Windows user if preferred. |
| **ENV-03** | **Tests skipped or mocked around RLS** | High | Configure Pytest integration tests to run against a real PostgreSQL database using the non-superuser `hk_app_user` role so RLS policies are genuinely exercised on every test run. |
