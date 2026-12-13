# HK Chit Manager — Phase 3 Chit Scheme Rules & Unresolved Assumptions

This document records the exact financial and regulatory business rules implemented in Phase 3, alongside explicit unresolved business rules/assumptions flagged instead of inventing company-specific or state-specific exceptions.

---

## 1. Implemented Scheme Validation & Lifecycle Rules

1. **Exact Monetary Precision (Zero Floats):**
   - All INR values (`chit_value_inr`, `monthly_instalment_inr`, `admission_fee_inr`, `scheduled_amount_inr`, `amount_due_inr`) use PostgreSQL `NUMERIC(14, 2)` and Python `Decimal`.
   - Commission and discount percentages (`foreman_commission_percent`, `late_fee_percent`, `min_bid_discount_percent`, `max_bid_discount_percent`) use `NUMERIC(5, 2)`.
   - JSON responses serialize monetary and percentage fields as fixed 2-decimal strings (e.g. `"500000.00"`).

2. **Chit Pool Mathematical & Tenure Symmetry:**
   - `duration_months >= 2` and `subscriber_count >= 2` (capped at `120` months in Phase 3 schemas; enforced by DB `CHECK` constraints as well).
   - `duration_months == subscriber_count` so every subscriber ticket receives one turn over the scheme tenure.
   - `monthly_instalment_inr * subscriber_count == chit_value_inr` (exact decimal product equality) — arbitrary mismatched combinations of chit pool value, monthly instalment, duration, and subscriber count are rejected (`422 Unprocessable Entity`).

3. **Statutory Commission & Bid Discount Limits (Chit Funds Act, 1982 Reference):**
   - `0.00 <= foreman_commission_percent <= 7.00` (reflecting the Chit Funds (Amendment) Act, 2019 Section 21 ceiling of 7%).
   - `0.00 <= min_bid_discount_percent <= max_bid_discount_percent <= 40.00` (preventing negative or inverted bid discount bounds and exceeding the standard 40% cap).
   - `admission_fee_inr >= 0.00` and `0.00 <= late_fee_percent <= 24.00`.

4. **Draft Editing vs Activated Scheme Immutability & Versioned Amendments:**
   - Schemes begin in `DRAFT` (`version_number = 1`, `is_locked = False`). Only `DRAFT` schemes may be edited in place (`PATCH /company/schemes/{id}`) or have ticket allocations withdrawn (`POST .../withdraw`).
   - Activating a scheme (`POST /company/schemes/{id}/activate`) permanently locks Version 1 (`is_locked = True`), transitions status to `ACTIVE`, generates `duration_months` monthly rows in `scheme_instalments`, and generates `subscription_dues` (`PENDING`) for enrolled active tickets.
   - Direct edits (`PATCH`) or withdrawals on `ACTIVE` or `CLOSED` schemes are rejected with HTTP `409 Conflict`.
   - Any modification to an `ACTIVE` scheme MUST use versioned amendments (`POST /company/schemes/{id}/amendments`) with mandatory `effective_from` date and `change_reason`:
     - Appends a new locked `chit_scheme_versions` row (`version_number + 1`).
     - Preserves all past/locked cycles (`due_date < effective_from` or `status != UPCOMING`) and their associated historical `scheme_version_id` and amounts untouched.
     - Updates only future `UPCOMING` cycles on or after `effective_from` (and `PENDING` member dues for those cycles).
   - Closing an `ACTIVE` scheme (`POST /company/schemes/{id}/close`) requires a `closure_reason`, sets `CLOSED`, transitions active subscriptions to `COMPLETED`, and blocks all further enrolments or amendments.

5. **Enrolment & Ticket Allocation Guards:**
   - Only `ACTIVE` `member_profiles` belonging to the same `organisation_id` (enforced via composite FK `(organisation_id, member_id)`) may be enrolled.
   - `ticket_number` must be between `1` and `subscriber_count`, and PostgreSQL partial unique index `uq_scheme_subscriptions_active_ticket` prevents duplicate active ticket allocations within a scheme.
   - Duplicate member enrolment in the same scheme is prohibited by default (`allow_multiple_tickets_per_member = False`) and explicitly allowed only when configured on the scheme terms.
   - Enrolling a member into an already-`ACTIVE` scheme automatically generates `subscription_dues` rows across existing `scheme_instalments` cycles for that ticket.

6. **Tenant Isolation & Role Boundaries:**
   - Unique `scheme_code` scoped per `organisation_id` (`uq_chit_schemes_org_code`), allowing independent companies to reuse codes cleanly.
   - All 5 tables (`chit_schemes`, `chit_scheme_versions`, `scheme_subscriptions`, `scheme_instalments`, `subscription_dues`) enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`hk_app` `NOBYPASSRLS`) with composite foreign keys.
   - Platform Super Admin (`platform_onboarding`) has zero RLS access; `COLLECTION_AGENT` sees only schemes/dues of assigned members; `MEMBER` sees only their own ticket subscriptions and dues.

---

## 2. Unresolved Business Rules & Assumptions Documented for Stakeholder Sign-off

Rather than inventing undocumented company policies, the following operational variations are explicitly documented as **open decisions for future phases or company-level settings**:

1. **Full vs Partial Enrolment Required for Activation:**
   - *Current Phase 3 behavior:* A Company Admin may activate a `DRAFT` scheme before all `subscriber_count` slots are filled (supporting companies that activate upon PSO sanction while allocating remaining/foreman vacant tickets; enrolling later auto-generates dues for existing cycles).
   - *Unresolved question:* Should certain companies require `enrolled_count == subscriber_count` strictly before activation, or auto-allocate unsubscribed tickets to the foreman?
2. **State-Specific Maximum Bid Discount Ceiling:**
   - *Current Phase 3 behavior:* Enforces `max_bid_discount_percent <= 40.00%` as an upper platform safeguard.
   - *Unresolved question:* Some state Chit Fund Rules impose a 30% or 35% cap (or tenure-linked caps). Should `company_profiles.state` enforce state-specific statutory ceilings automatically?
3. **Auction Day vs Instalment Due Day Ordering & Calendar Clamping:**
   - *Current Phase 3 behavior:* `due_day_of_month` and `auction_day_of_month` accept `1..31` independently (because some companies hold auctions before the due date while others collect instalments before the auction). Days `29..31` clamp safely to month-end (e.g., `31` becomes `28`/`29` Feb), and Cycle #1 starts in `start_date`'s month unless `due_day < start_date.day` (shifting to the next month so due dates never precede `start_date`).
   - *Unresolved question:* Confirm whether companies need holiday-shifting rules (e.g., moving Sunday/bank-holiday due dates to the next working day) or pro-rata handling for mid-tenure vacant ticket replacements.
4. **Vacant / Defaulted Ticket Substitutions After Activation:**
   - *Current Phase 3 behavior:* Withdrawals are blocked after activation (`409 Conflict`) to preserve financial audit history.
   - *Unresolved question:* Future Phase 4/5 must define formal **subscriber substitution/transfer** (`WITHDRAWN` -> replacement member inheriting prior vs remaining dues) rather than deleting or overwriting original subscriptions.
5. **Admission Fees, Late Fees & Future Dividend Deductions:**
   - *Current Phase 3 behavior:* `admission_fee_inr` and `late_fee_percent` are captured and versioned on scheme terms, and `subscription_dues.amount_due_inr` reflects gross monthly scheduled instalments (`PENDING`).
   - *Unresolved question:* Phase 4 (Collections) & Phase 5 (Auctions/Dividends) will specify whether admission fees generate a separate initial due line, exact grace days before late fees accrue, and whether auction dividends reduce `amount_due_inr` net payable or appear as separate dividend credit lines.
