# Phase 8 Pre-Implementation Business-Rule Review & Unresolved Questions

> **Status:** Prepared ahead of Phase 8 (*Auction and Payout Management*) per Master Development Instructions.  
> **Zero Phase 8 code has been written.** Implementation must wait until **Phase 7 is approved** and these chit scheme rules are explicitly confirmed.

---

## 1. Confirmed Versioned Scheme Inputs (Already Stored in `chit_scheme_versions`)

The following parameters are already captured per scheme version in Phase 3 (`chit_scheme_versions`):
- `chit_value_inr`: Total gross chit value (`monthly_instalment_inr * subscriber_count`).
- `monthly_instalment_inr`: Base monthly subscription amount per ticket.
- `duration_months` and `subscriber_count`: Equal cycle count and ticket count.
- `foreman_commission_percent`: Capped at `<= 7.00%` (Chit Funds Act alignment).
- `min_bid_discount_percent` and `max_bid_discount_percent`: Bounded `[0.00%, 40.00%]` (subject to amended Chit Funds Act / company rules).

---

## 2. Business Rules & Formulas Requiring Explicit Confirmation Before Phase 8

### A. Auction Eligibility & Bidding Rules
1. **Defaulted / Overdue Member Eligibility:** Can a subscriber with overdue unpaid instalments participate in a monthly auction, or must all dues up to the current instalment cycle be `APPROVED` (settled) before bidding?
2. **Minimum & Maximum Bid Discount Enforcement:** Should every auction bid discount be strictly bounded by `[min_bid_discount_percent, max_bid_discount_percent]` of `chit_value_inr` (or of `chit_value_inr - foreman_commission`), and what happens if zero subscribers bid in a cycle (e.g., draw by lot among remaining non-prized subscribers at minimum discount)?
3. **One Prize Per Ticket vs. Single Ticket Priority:** Can a subscriber holding multiple tickets win multiple auctions in different cycles, and once a ticket wins, is it marked `PRIZED` and permanently excluded from future auctions in the same scheme?

### B. Foreman Commission, Dividend Distribution & Net Payout Formula
4. **Foreman Commission Deduction:** Is foreman commission calculated strictly as `chit_value_inr * (foreman_commission_percent / 100)` deducted from the gross chit value/bid, and how is GST on foreman commission (or statutory stamps/documentation charges, if any) accounted for on the payout voucher?
5. **Dividend Distribution Among Subscribers:** When a winning bid offers a discount (`discount_inr`), after deducting `foreman_commission_inr`:
   - Is `net_dividend_pool = discount_inr - foreman_commission_inr` (or is foreman commission deducted separately from the prized winner's payout)?
   - Should the per-ticket dividend share `net_dividend_pool / subscriber_count` be **credited equally to all subscribers (including prized subscribers)** vs. **non-prized subscribers only**, and how should rounding remainders (paise differences when dividing by subscriber count) be handled?
6. **Future Instalment Rebate Timing:** Does an auction dividend credit reduce the *next* instalment due amount for subscribers (`monthly_instalment_inr - per_ticket_dividend`), OR is it only recorded as a payout/ledger report line without modifying previously generated `subscription_dues` amounts?

### C. Winner Security / Surety & Payout Workflow Controls
7. **Surety & Guarantor Verification Gate:** Must a Company Admin mark physical security/surety documents (promissory note, guarantor KYC, PDCs) as verified before a `RECORDED` prize payout can be approved (`APPROVED_FOR_PAYOUT`)?
8. **Maker-Checker Approval & Bank Transfer Distinction:** Who is authorised to record auction minutes vs. approve net payout vouchers (`COMPANY_ADMIN` only, or separate maker/checker?), and what reference fields are mandatory when marking a payout as `BANK_PAID` (distinguishing an approved payout obligation from an executed NEFT/RTGS bank transfer)?
9. **Auction Cancellation & Payout Reversal Rules:** If an auction result or recorded payout was entered with an error (or if a winner forfeits due to non-submission of sureties within N days), should the scheme support re-auctioning the cycle and controlled reversal of payout records without deleting historical minutes?
