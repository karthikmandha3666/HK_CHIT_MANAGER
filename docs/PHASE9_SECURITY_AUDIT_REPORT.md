# Phase 9 — Security Audit & Penetration Test Summary

## 1. Controls Implemented & Verified

| Security Domain | Controls Verified | Automated Verification |
| :--- | :--- | :--- |
| **Authentication & OTP** | Cryptographic 6-digit OTPs hashed via keyed HMAC-SHA256; per-mobile rate limit + attempt lockout; per-IP burst rate limit (`AUTH_IP_RATE_LIMIT_*` -> HTTP `429` + `Retry-After`); revocable HMAC-hashed sessions; `dev_local` blocked in `production`. | `test_auth_otp.py`, `test_security_phase9.py` |
| **Multi-Tenant Isolation & RLS** | Server-side `X-Company-ID` membership + active org checks; PostgreSQL `FORCE ROW LEVEL SECURITY` as `hk_app`; composite `(organisation_id, id)` FKs; `company_profiles` UPDATE tightened strictly to `COMPANY_ADMIN`. | `test_multi_tenant_rls_isolation.py`, `test_security_phase9.py`, `scripts/restore_verify.py` |
| **Role Permissions & Privacy** | Company Admin sole approver of payments, handovers, reconciliations, payouts, reports, branding & exports; Agents strictly scoped to assigned members; Members strictly self-scoped (including `/member/auctions`); Platform Super Admin restricted to onboarding review (`403` on financial endpoints). | `test_*_phase2..8.py`, `test_security_phase9.py` |
| **Input & File Upload Security** | Pydantic `extra="forbid"` schemas; SVG/script uploads rejected via magic-byte header verification (`PNG`/`JPEG`/`WEBP`/`PDF`, max 5 MB); SQL injection strings neutralized via parameterized SQLAlchemy ORM; XSS URLs rejected on branding `logo_url`; CSV formula injection prefixes escaped. | `test_payment_submissions_phase4.py`, `test_reconciliation_reports_phase7.py`, `test_security_phase9.py` |
| **HTTP Security Headers & Docs** | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, strict `CSP`, `Cache-Control: no-store` on `/api/*`, `HSTS` & disabled `/docs` in production. | `test_security_phase9.py` |
| **Audit Log & Ledger Immutability** | PostgreSQL `trg_audit_logs_immutable` trigger + `REVOKE DELETE/UPDATE` on financial ledgers, receipts, discrepancy history, auction bids, and payout history; automatic `structlog` & audit redaction (`otp`, `token`, `secret`, `password`, `dsn`). | `test_multi_tenant_rls_isolation.py`, `test_approvals_receipts_phase5.py`, `test_auctions_payouts_phase8.py` |

## 2. Dependency Hygiene Check
- Verified Python dependencies in [pyproject.toml](backend/pyproject.toml) (`fastapi`, `pydantic`, `sqlalchemy`, `psycopg`, `alembic`, `structlog`, `python-multipart`, `httpx`) and Node lockfile dependencies (`frontend/package.json`) with clean TypeScript/Vite build and Ruff lint. Continuous `pip-audit` / `npm audit` automation is included in the planned Stage D CI pipeline.
