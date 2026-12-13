# Phase 8 — Auction and Payout Management

## 1. Confirmed Chit Auction & Payout Rules Implemented

1. **Eligibility Rules:**
   - Only `ACTIVE` schemes with full subscriber enrolment (`enrolled == subscriber_count`) can conduct auctions.
   - Each ticket (`scheme_subscriptions`) can win **at most once** (`is_prized = true`, `prized_instalment_number` locked upon auction win).
   - Overdue unpaid instalment dues are checked per ticket against `current_instalment_number` and `auction_date`. By default (`require_zero_overdue = true`), tickets with overdue balances are blocked (`422`); if waived (`require_zero_overdue = false`), an explicit written `eligibility_waiver_reason` is mandatory and recorded in `audit_logs`.
   - Zero-bid cycles support `LOTTERY_DRAW` mode defaulting to `min_bid_discount_percent` from `chit_scheme_versions`.
2. **Standard Chit Funds Act Monetary Formulas (`NUMERIC(14,2)` / `Decimal` only):**
   - `bid_discount_inr` must lie strictly inside `[min_bid_discount_inr, max_bid_discount_inr]` (max 40%).
   - `foreman_commission_inr = chit_value_inr * (foreman_commission_percent / 100)` (`<= 7.00%`).
   - `net_payout_inr = chit_value_inr - bid_discount_inr - other_deductions_inr`.
   - `dividend_pool_inr = max(0.00, bid_discount_inr - foreman_commission_inr)`.
   - `per_ticket_dividend_inr = floor_paise(dividend_pool_inr / subscriber_count)`.
   - `dividend_remainder_inr = dividend_pool_inr - (per_ticket_dividend_inr * subscriber_count)` stored for complete accounting reconciliation.
3. **Next-Cycle Dividend Rebate & Audit Reversal:**
   - Each active subscriber's `AuctionDividendAllocation` applies `per_ticket_dividend_inr` to the next instalment's `subscription_dues` (`amount_due_inr = max(approved_paid, base_due_amount_inr - dividend_rebate_inr)`), preserving `base_due_amount_inr`.
   - Cancelling an unpaid auction (`CANCELLED`) restores `is_prized = false`, reverses `PrizePayout`, and restores unapproved `subscription_dues.amount_due_inr` back to `base_due_amount_inr`.
4. **Payout Approval, Surety Gate & Bank Transfer Separation:**
   - Auction completion creates `PrizePayout(status='RECORDED', surety_verified=false)`.
   - Company Admin must complete `POST /company/payouts/{id}/verify-surety` before `POST /company/payouts/{id}/approve` (`APPROVED_FOR_PAYOUT`) succeeds.
   - Recording external disbursement (`POST /company/payouts/{id}/mark-bank-paid`) requires `APPROVED_FOR_PAYOUT` and mandatory `bank_transfer_ref`, `bank_transfer_mode`, and `bank_paid_date` (`BANK_PAID`).
   - All transitions append immutable `PayoutHistory` rows (`REVOKE UPDATE, DELETE FROM hk_app`).

## 2. Unresolved Operational / Legal Considerations

- **Statutory Stamp Duty & GST on Foreman Commission:** Optional `other_deductions_inr` captures documented deductions on payout, while automated GST invoice generation on foreman commission remains outside current scope until confirmed per state Chit Rules.
- **Last-Cycle Remainder Pooling:** Fractional paise remainders (`dividend_remainder_inr`) are tracked explicitly on `chit_auctions`; final cycle adjustment or charity/company-account transfer should follow local state Registrar of Chits guidance.
