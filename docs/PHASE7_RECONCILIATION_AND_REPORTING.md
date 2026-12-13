# Phase 7 — Cash Reconciliation & Financial Reporting

## 1. Cash Handover & Discrepancy Controls

- **Eligible Slips Grouping:** Un-handed `CASH` submissions (`SUBMITTED`, `UNDER_VERIFICATION`, `APPROVED`) collected by an agent are selected into a handover batch (`agent_cash_handovers`, `HND-YYYYMMDD-...`).
- **Duplicate Batch Prevention:** Partial unique index `uq_chi_active_submission` (`WHERE is_active = true`) + transaction-scoped `pg_advisory_xact_lock` ensures no provisional cash slip can enter two active handover batches (`409 Conflict`). Rejecting a batch marks its items `is_active = false` so slips can be re-submitted cleanly.
- **Physical Verification & Variance Recording:** Company Admins verify actual physical cash received (`OFFICE_CASH` or `BANK_DEPOSIT`). Any variance (`actual != expected`) records a `CashDiscrepancy` (`SHORTAGE` / `EXCESS` / `MISMATCH`, `OPEN`) and appends an immutable `CashDiscrepancyHistory` log (`RECORDED` -> `ADJUSTED` -> `RESOLVED`).

## 2. Bank Settlement Separation & Tracking

- Approving a member payment (`approved_payments`) is strictly separated from confirming bank statement settlement (`bank_reconciliations`).
- `UNIQUE (approved_payment_id)` and `UNIQUE (organisation_id, bank_statement_ref)` guarantee an approved payment or bank statement entry can never be reconciled twice (`409 Conflict`).
- `/company/settlement-tracking` computes live statuses (`UNRECONCILED`, `BANK_SETTLED`, `BANK_DISPUTED`, `CASH_HANDOVER_PENDING`, `CASH_HANDOVER_VERIFIED`, `CASH_HANDOVER_DISCREPANCY`, `REVERSED`) on the backend.

## 3. Financial Reports, Filters & Exports

All 7 reports run pure-backend `NUMERIC(14,2)` / `Decimal` aggregations with `branch_id` and date bounds:
1. **Daily Collections** (`GET /api/v1/company/reports/daily-collections`)
2. **Monthly Collections** (`GET /api/v1/company/reports/monthly-collections`)
3. **Member Outstanding Dues** (`GET /api/v1/company/reports/outstanding-dues`)
4. **Scheme-Wise Collections** (`GET /api/v1/company/reports/scheme-collections`)
5. **Agent-Wise Collections & Handovers** (`GET /api/v1/company/reports/agent-collections`)
6. **Rejected & Reversed Payments** (`GET /api/v1/company/reports/rejected-reversed`)
7. **Official Receipt Register** (`GET /api/v1/company/reports/receipt-register`)

Exports (`GET /api/v1/company/reports/export?report_type=...&format=csv|pdf`) sanitize CSV formula characters and generate multi-page `%PDF-1.4` tabular reports while auditing `REPORT_EXPORTED` events.
