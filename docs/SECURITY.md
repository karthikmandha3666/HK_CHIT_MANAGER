# HK Chit Manager — Security Design Notes (Phase 7)

## 1. Authentication & OTP Hardening
- **Cryptographic OTPs:** OTPs are generated via `secrets.randbelow(1_000_000)` and stored exclusively as keyed HMAC-SHA256 digests (`otp_challenges.otp_hash`) bound to `(mobile_number, challenge_id)`. Plaintext OTPs are never persisted or returned in HTTP responses.
- **No Fixed OTP / Production Guardrail:** `Settings.enforce_production_guards` rejects `SMS_PROVIDER=dev_local` and placeholder `SESSION_SECRET_KEY` values at application startup when `APP_ENV=production`.
- **Rate Limiting & Attempt Lockout:**
  - Requesting OTPs is rate-limited per normalized mobile number (`OTP_RATE_LIMIT_REQUESTS` within `OTP_RATE_LIMIT_WINDOW_SECONDS`), returning HTTP `429`.
  - Each `OtpChallenge` enforces `OTP_MAX_ATTEMPTS` and `expires_at`. Failed verifications persist `attempts += 1` before returning `401`.
- **Tracked Revocable Sessions:** Bearer tokens are 36-byte random URL-safe strings hashed with HMAC-SHA256 (`user_sessions.token_hash`). Logout sets `revoked_at`, immediately invalidating the token.

## 2. Multi-Tenant Isolation (Defense in Depth)
1. **Server-Side Resolution:** `get_tenant_context` validates every request's `X-Company-ID` (or session `active_organisation_id`) against `organisation_users` (`status == ACTIVE`) and `organisations` (`status == ACTIVE`).
2. **PostgreSQL Row-Level Security (RLS):**
   - Runtime connects as `hk_app` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`).
   - Tenant tables use `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`.
   - `set_rls_context` sets `app.current_scope`, `app.current_user_id`, `app.current_organisation_id`, `app.current_role`, and `app.current_user_mobile` using `set_config(..., is_local=true)` (`SET LOCAL`), ensuring automatic cleanup at transaction end with zero connection-pool leakage.
3. **Platform Super Admin Boundary:**
   - `get_platform_super_admin` binds `app.current_scope = 'platform_onboarding'`, which grants read/status-review access only to `organisations`, `company_profiles`, and `audit_logs`.
   - `organisation_branches`, `company_invitations`, `agent_profiles`, `member_profiles`, and all future tenant operational/financial tables deny `platform_onboarding` at both FastAPI RBAC and PostgreSQL RLS layers.
   - `register_organisation` explicitly prevents `is_platform_super_admin` accounts from creating operational companies directly.

4. **Phase 2 Agent & Member Isolation:**
   - **Composite Tenant Foreign Keys:** `member_profiles` references `agent_profiles(organisation_id, id)` and `organisation_branches(organisation_id, id)` using composite keys so cross-tenant assignments or branch links are rejected by PostgreSQL itself.
   - **Row-Level Role Enforcement:** On `member_profiles`, `COLLECTION_AGENT` can `SELECT` only rows where `assigned_agent_id` matches their own `agent_profiles` row, and `MEMBER` can `SELECT` only their own row (`user_id = current_user_id`); `INSERT`/`UPDATE` in `tenant` scope is restricted to `COMPANY_ADMIN`.
   - **Status Synchronization:** Suspending or inactivating a member/agent profile or removing a membership immediately suspends/revokes the linked `organisation_users` access.

5. **Phase 3 Chit Scheme Versioning, Composite Isolation & Non-Circular RLS:**
   - **Composite Foreign Keys:** `chit_scheme_versions`, `scheme_subscriptions`, `scheme_instalments`, and `subscription_dues` bind `(organisation_id, scheme_id)`, `(organisation_id, member_id)`, and `(organisation_id, scheme_version_id)` to prevent cross-tenant linking at the PostgreSQL constraint layer.
   - **Non-Circular RLS DAG:** `scheme_subscriptions` and `subscription_dues` scope `SELECT` directly against `member_profiles` and `agent_profiles`; `chit_schemes`, `chit_scheme_versions`, and `scheme_instalments` authorize `MEMBER` / `COLLECTION_AGENT` reads via `scheme_subscriptions` in a strict one-way DAG. All writes require `COMPANY_ADMIN` in `tenant` scope, and `platform_onboarding` has zero access.
   - **Activated Scheme Immutability:** Activated `chit_scheme_versions` rows are locked (`is_locked = true`), direct `PATCH` edits and post-activation withdrawals return `409 Conflict`, and subsequent term changes append new audited versions (`vN+1`) without overwriting historical cycles.

6. **Phase 4 Payment Evidence, Idempotency & Private Proof Isolation:**
   - **No Client-Controlled Approval:** `PaymentSubmissionCreateIn` uses `extra="forbid"`, ignoring/rejecting any client `status`, and PostgreSQL `payment_submissions_insert_policy` enforces `WITH CHECK (status = 'SUBMITTED')` while `payment_submissions_admin_update_policy` restricts updates strictly to `COMPANY_ADMIN`.
   - **Agent Cash Constraint & Advisory Serialization:** `ck_payment_submissions_cash_agent_only` guarantees `MEMBER` roles cannot insert `CASH` records even directly; transaction-scoped `pg_advisory_xact_lock` serializes concurrent allocation checks without relaxing read-only RLS on `subscription_dues`.
   - **Private Proof Access Control:** Proof files undergo magic-byte inspection (`PNG`/`JPEG`/`WEBP`/`PDF`, max 5 MB), reside outside static web roots (`PAYMENT_PROOF_STORAGE_DIR`), and stream only via `/api/v1/payments/proofs/{proof_id}/download` with `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, and download audit events.

7. **Phases 5–6 Financial Ledger Immutability, Receipt Controls & Member Portal Isolation:**
   - **Exclusive Approver Separation:** Only `COMPANY_ADMIN` holds `payments:approve`, `payments:receipts:view`, and `payments:reverse`; `COLLECTION_AGENT`, `MEMBER`, and `Platform Super Admin` receive `403`.
   - **Row-Locked Transactions & Delete Revocation:** `approve_payment_submission` and `reverse_approved_payment` lock `payment_submissions`, `subscription_dues`, `organisation_receipt_counters`, and `approved_payments` (`FOR UPDATE`), blocking duplicate approvals or double reversals (`409 Conflict`). PostgreSQL revokes `DELETE` on `approved_payments`, `approved_payment_allocations`, `payment_decisions`, `payment_receipts`, and `payment_reversals` from `hk_app`.
   - **Strict Member Self-Service Ownership:** `/member/dashboard`, `/member/approved-payments`, `/member/receipts/*`, `/member/notifications/*`, and `PATCH /member/profile` validate member ownership both in backend services and via PostgreSQL RLS (`member_id` mapped to `current_user_id`), and `MemberSelfUpdateIn` uses `extra="forbid"` to prevent modifying privileged fields (`member_code`, `status`, `assigned_agent_id`).

8. **Phase 7 Reconciliation Integrity, Export Safety & Role Controls:**
   - **No Double Handover or Double Bank Reconciliation:** `uq_chi_active_submission` + transaction-scoped `pg_advisory_xact_lock` prevent a cash slip from entering multiple active handovers; `UNIQUE (approved_payment_id)` and `UNIQUE (organisation_id, bank_statement_ref)` prevent matching an approved payment or bank statement entry twice.
   - **Append-Only Discrepancy Audit Trail:** `cash_discrepancy_history` revokes `UPDATE` and `DELETE` from `hk_app`, guaranteeing every variance detection and adjustment remains tamper-evident.
   - **Report Access & CSV Injection Protection:** Financial reporting and exports require `COMPANY_ADMIN` (`reports:company:view`, `reports:company:export`), blocking Agents, Members, and Platform Super Admin (`403`). CSV exports prefix formula-trigger prefixes (`=`, `+`, `@`, `\t`, `\r`, or non-numeric `-`) to prevent spreadsheet formula injection.

9. **Phase 8 Auction & Payout Controls:**
   - **Version-Locked Auction Bounds & Duplicate Prevention:** `record_auction` locks the cycle via `pg_advisory_xact_lock`, enforces partial unique `uq_ca_active_scheme_instalment`, rejects out-of-range discounts against `chit_scheme_versions`, prevents already-prized tickets from winning again, and requires explicit `eligibility_waiver_reason` if `require_zero_overdue=false`.
   - **Surety Gate & Bank Transfer Separation:** `approve_payout` strictly requires `surety_verified == true`; `mark_payout_bank_paid` strictly requires `APPROVED_FOR_PAYOUT` and a bank reference, separating internal approval from bank transfer.
   - **Member Privacy & Ledger Immutability:** `/member/auctions` and RLS policies on `auction_dividend_allocations` and `prize_payouts` expose only a member's own tickets and dividends while hiding competitor bids and other members' financial data. `hk_app` cannot `DELETE` any Phase 8 table or `UPDATE` `auction_bids` / `payout_histories`.

10. **Phase 9 Production Hardening, Abuse Controls & SaaS Readiness:**
   - **Production SMS & Secret Guardrails:** `Settings.enforce_production_guards` strictly forbids `dev_local`, wildcard `CORS_ORIGINS=*`, insecure `http://` webhooks, and placeholder/dev/test session secrets in `production`, and disables `/api/v1/docs` & `/api/v1/openapi.json` by default.
   - **Webhook SMS Adapter & IP Rate Limiting:** `WebhookSMSProvider` posts to configured HTTPS DLT gateways without ever logging OTPs or bearer tokens; auth OTP endpoints enforce per-IP sliding-window burst limits (`HTTP 429` + `Retry-After`) in addition to per-mobile throttling.
   - **Security Response Headers & White-Label RLS:** All responses carry `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, strict `CSP`, `Cache-Control: no-store` on `/api/*`, and `Strict-Transport-Security` in production; `0008_saas_branding_pilot` tightens `company_profiles_update_policy` strictly to `COMPANY_ADMIN`.

## 3. Audit Log Integrity & Log Redaction
- `audit_logs` has a PostgreSQL `BEFORE UPDATE OR DELETE` trigger (`trg_audit_logs_immutable`) plus revoked `UPDATE`/`DELETE` privileges on `hk_app`, guaranteeing append-only tamper resistance.
- `structlog` processor `_redact_sensitive` and `audit_service._sanitize_details` automatically redact keys containing `otp`, `token`, `secret`, `password`, `authorization`, or `cookie`.

## 4. PWA Cache Safety
- `vite-plugin-pwa` configures Workbox `runtimeCaching` with `handler: "NetworkOnly"` for `/api/*` paths so authenticated responses are never cached in browser Cache Storage.
- Frontend session state lives in `sessionStorage` and is cleared on logout or `401` responses.
