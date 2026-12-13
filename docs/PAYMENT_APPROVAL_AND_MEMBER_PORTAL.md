# Payment Approval, Official Receipts & Member Self-Service Portal (Phases 5–6)

## Overview

Phases 5 and 6 implement strict separation between unverified submissions (`payment_submissions`), Company Admin approved ledger transactions (`approved_payments`), official numbered receipts (`payment_receipts`), controlled reversals (`payment_reversals`), and the mobile-first Member Self-Service Portal.

## Phase 5 Controls & Workflows

### 1. Verification Queue & Role Enforcement
- **Only `COMPANY_ADMIN`** holds `payments:approve`, `payments:receipts:view`, and `payments:reverse`.
- `COLLECTION_AGENT` can record cash collections and view `PROV-...` provisional acknowledgements only (`403` on approve, reject, reverse, receipt listing, or PDF export).
- `MEMBER` cannot self-approve or reverse payments (`403`).
- `Platform Super Admin` remains isolated in `platform_onboarding` RLS scope with zero access to company financial records.

### 2. Atomic Approval, Due Allocation & Receipt Numbering
- Approvals run inside one SERIALIZABLE/row-locked transaction (`SELECT ... FOR UPDATE` on `payment_submissions` and affected `subscription_dues` rows ordered deterministically by UUID).
- Duplicate approval returns `409 Conflict`; allocation sums exceeding remaining unpaid due balances are blocked (`409 Conflict`).
- Partial vs. full due settlement recomputes `subscription_dues.status`:
  - Settled INR `>= amount_due_inr` -> `APPROVED`
  - Settled INR `> 0` and `< amount_due_inr` -> `PARTIALLY_PAID`
- Sequential receipt numbering uses row-locked `organisation_receipt_counters` + `pg_advisory_xact_lock`, producing unique company-scoped numbers (`RCPT-YYYY-00001`) and tamper-evident verification codes (`HK-YYYY-00001-...`).
- Rejecting a submission requires a non-empty `rejection_reason` (`min_length=3`), records `PaymentDecision(REJECT)`, delivers a `PAYMENT_REJECTED` alert, creates zero `approved_payments` / `payment_receipts`, and frees the due for corrected re-submission.

### 3. Official PDF Generation & Code Verification
- Pure-Python `%PDF-1.4` builder (`app/services/pdf_service.py`) generates official receipts with INR precision (`INR 4,000.00`), company registration metadata, allocated scheme/ticket/instalment lines, verification code, and deterministic QR-style verification matrix graphic.
- `/api/v1/company/receipts/verify` and `/api/v1/member/receipts/verify` return live authenticity status (`valid = true` when `ISSUED`, `valid = false` with `cancellation_reason` when `CANCELLED_ON_REVERSAL`).

### 4. Immutable Financial Ledger & Controlled Reversals
- `approved_payments`, `approved_payment_allocations`, `payment_decisions`, `payment_receipts`, and `payment_reversals` enforce `REVOKE DELETE ON ... FROM hk_app` at the PostgreSQL role level.
- Reversing an approved payment preserves the original `amount_inr`, appends a `PaymentReversal` (`REV-...`), sets `approved_payments.is_reversed = true`, marks the receipt `CANCELLED_ON_REVERSAL` (stamped `CANCELLED / REVERSED` on PDF exports), logs a `REVERSE` decision + audit entry + member alert, and recomputes affected `subscription_dues.status` cleanly.

## Phase 6 Mobile-First Member Self-Service Portal

- **Dashboard (`/member/dashboard`):** Mobile-first overview showing Approved Paid INR, Pending Review INR, Outstanding Balance INR, Active Schemes count, Next Instalment Due hero card, Unread Alerts banner, and Recent Official Receipts.
- **My Chit Schemes & Instalment Schedules (`/member/schemes`):** Read-only cards with expandable version terms and per-instalment dues statuses.
- **Payment Options & Proof Upload (`/member/payment-options`, `/member/payments/submit`, `/member/payments`):** Direct UPI/Bank/Cash guidance with zero payment gateway handling, clearly distinguishing Submitted vs. Provisional Cash vs. Approved transactions.
- **Receipts & Authenticity Check (`/member/receipts`):** View sequential `RCPT-...` receipts, render verification matrix, run server verification check, download official PDFs, and inspect Approved Payment History.
- **Notifications (`/member/notifications`):** All/Unread filters and mark-read actions.
- **Editable Profile & Help/Support (`/member/profile`, `/member/support`):** Safe self-edit fields (`email`, `address`, `city`, `state`, `pincode`, `nominee_name`, `nominee_relationship`; privileged fields rejected via `extra="forbid"`), company office contact details, assigned collection agent card, and regulatory platform disclaimer.
- **PWA Offline Resilience:** Responsive mobile bottom tab navigation (`Home`, `Schemes`, `Payments`, `Receipts`, `Profile`) plus live online/offline banner (`NetworkOnly` Workbox rule on `/api/*` so protected data is never cached).
