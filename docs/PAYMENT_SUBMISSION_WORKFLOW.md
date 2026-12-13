# HK Chit Manager — Phase 4 Payment Submission & Evidence Workflow

This document defines the implemented workflow, statuses, financial safety controls, and privacy guarantees for **Phase 4 — Payment Submission and Evidence Management**.

---

## 1. Architectural Separation: Submission vs Approved Financial Records

- **`payment_submissions`:** Records unapproved payment evidence (`UPI`, `BANK_TRANSFER`) or agent-recorded provisional cash collections (`CASH`).
- **`payment_submission_allocations`:** Records how a submission proposes to allocate its `amount_inr` across one or more `subscription_dues` rows.
- **`payment_proof_files`:** Metadata for uploaded screenshots/documents stored privately outside web-accessible roots.
- **No Final Approvals or Receipts in Phase 4:** Neither `MEMBER` nor `COLLECTION_AGENT` nor any frontend request can mark a submission `APPROVED`, alter `subscription_dues` to `APPROVED`, or generate final company receipts (reserved strictly for independent Company Admin verification in Phase 5).

---

## 2. Status Lifecycle & Transitions

| Entity | Phase 4 Statuses | Governance |
| :--- | :--- | :--- |
| **`payment_submissions.status`** | `SUBMITTED` -> `UNDER_VERIFICATION` | Created exclusively as `SUBMITTED` by `MEMBER` (`UPI`/`BANK_TRANSFER`) or assigned `COLLECTION_AGENT` (`CASH`/`UPI`/`BANK_TRANSFER`). Only `COMPANY_ADMIN` may advance `SUBMITTED -> UNDER_VERIFICATION` via `/company/payment-submissions/{id}/start-verification`. Frontend `status` inputs on submission create are forbidden (`extra="forbid"`). |
| **`subscription_dues.status`** | `PENDING` / `DUE` / `PARTIALLY_PAID` / `APPROVED` / `WAIVED` / `CANCELLED` | Remains unapproved during Phase 4 submission; `/member/payment-dues` and `/agent/members/{id}/payment-dues` calculate `submitted_pending_inr`, `approved_paid_inr`, and `remaining_submittable_inr` dynamically. |
| **Phase 5 Final Statuses** | `APPROVED`, `REJECTED`, `REVERSED` | Enum-defined and RLS-protected from non-admin modification; operational approval, rejection reasons, ledger posting, receipts, and reversals belong to Phase 5. |

---

## 3. Channel Rules & Provisional Cash Workflow

1. **Member Self-Submission (`UPI` / `BANK_TRANSFER`):**
   - Requires a valid `external_transaction_ref` (UTR / NEFT / IMPS reference, >= 4 chars).
   - `UPI` submissions require an uploaded payment proof file (`PNG`, `JPEG`, `WEBP`, or `PDF`, <= 5 MB) in the same atomic transaction (`422` if omitted).
   - `BANK_TRANSFER` supports optional proof at creation and subsequent attachment via `POST /member/payment-submissions/{id}/proof`.
   - `CASH` mode is strictly rejected for `MEMBER` callers (`403 Forbidden`) at both FastAPI and PostgreSQL RLS (`ck_payment_submissions_cash_agent_only` + insert policy).
2. **Assigned Agent Collection (`CASH` / Assisted Submission):**
   - `COLLECTION_AGENT` can record `CASH` only for `ACTIVE` members assigned via `member_profiles.assigned_agent_id` (`403`/`404` otherwise).
   - Automatically generates a unique `provisional_ack_number` (`PROV-YYYYMMDD-...`) and sets `provisional_ack_issued = true` with an explicit non-receipt disclaimer: *"PROVISIONAL ACKNOWLEDGEMENT ONLY — NOT A FINAL RECEIPT."*

---

## 4. Partial Payments, Multiple Payments & Over-Allocation Prevention

- Members and agents can submit partial amounts (`> 0.00`) and split across multiple dues (`payment_submission_allocations`, exact `NUMERIC(14,2)` / `Decimal` equality check: sum of allocations `== amount_inr`).
- Multiple submissions against a single `subscription_due` are allowed up to its remaining submittable balance.
- Before allocating, PostgreSQL acquires transaction-scoped advisory locks (`pg_advisory_xact_lock`) per target `subscription_due_id` in sorted order (preserving read-only RLS on `subscription_dues`) and blocks any submission where `active_submitted_plus_approved + allocated_amount_inr > due.amount_due_inr` (`409 Conflict`).

---

## 5. Idempotency, Duplicate Protection & Private Proof Storage

- **Idempotency Keys:** Every submission requires `idempotency_key` (`UNIQUE (organisation_id, submitted_by_user_id, idempotency_key)`). Re-sending an identical payload returns the original submission (`200 OK`); reusing a key with different amounts/refs/allocations returns `409 Conflict`.
- **Duplicate Reference Protection:** Partial unique index `uq_payment_submissions_active_ext_ref` prevents reusing any `(organisation_id, payment_mode, lower(external_transaction_ref))` across non-`REJECTED`, non-`REVERSED` submissions (`409 Conflict`).
- **Private Proof File Storage:**
  - Verified strictly by magic bytes (`PNG`, `JPEG`, `WEBP`, `PDF`) and declared MIME match (`<= 5 MB`), rejecting HTML/SVG/scripts.
  - Stored outside public web roots (`PAYMENT_PROOF_STORAGE_DIR/<org_id>/<uuid>.<ext>`) with SHA-256 checksums and no static file route.
  - Downloaded strictly via `GET /api/v1/payments/proofs/{proof_id}/download`, enforcing tenant + role ownership (`MEMBER` own proofs, `COLLECTION_AGENT` assigned members only, `COMPANY_ADMIN` company-wide, Platform Super Admin blocked) with `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, and `PAYMENT_PROOF_DOWNLOADED` audit logs.
