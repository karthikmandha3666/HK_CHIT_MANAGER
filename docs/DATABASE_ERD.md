# HK Chit Manager — Database ERD (Phase 7)

## Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ organisation_users : "has memberships"
    organisations ||--o{ organisation_users : "has members"
    organisations ||--|| company_profiles : "has profile"
    organisations ||--o{ organisation_branches : "owns branches"
    organisations ||--o{ company_invitations : "issues invitations"
    organisations ||--o{ agent_profiles : "employs agents"
    organisations ||--o{ member_profiles : "enrolls members"
    organisation_branches ||--o{ agent_profiles : "assigns branch"
    organisation_branches ||--o{ member_profiles : "assigns branch"
    agent_profiles ||--o{ member_profiles : "assigned to"
    organisation_users ||--o| agent_profiles : "links account"
    organisation_users ||--o| member_profiles : "links account"
    organisations ||--o{ chit_schemes : "owns schemes"
    organisation_branches ||--o{ chit_schemes : "assigns branch"
    chit_schemes ||--o{ chit_scheme_versions : "tracks versions"
    chit_schemes ||--o{ scheme_subscriptions : "allocates tickets"
    member_profiles ||--o{ scheme_subscriptions : "enrols in"
    chit_schemes ||--o{ scheme_instalments : "schedules cycles"
    chit_scheme_versions ||--o{ scheme_instalments : "governs terms"
    scheme_subscriptions ||--o{ subscription_dues : "owes per cycle"
    scheme_instalments ||--o{ subscription_dues : "generates dues"
    member_profiles ||--o{ subscription_dues : "assigned member due"
    organisations ||--o{ audit_logs : "scopes events"
    users ||--o{ user_sessions : "owns sessions"
    users ||--o{ organisations : "creates / approves"
    users ||--o{ company_invitations : "invites / accepts"
    users ||--o{ audit_logs : "performs action"
    organisations ||--o{ user_sessions : "active workspace"

    users {
        uuid id PK
        varchar mobile_number UK
        varchar full_name
        boolean is_platform_super_admin
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    organisations {
        uuid id PK
        varchar name
        varchar slug UK
        enum status "PENDING_APPROVAL|ACTIVE|REJECTED|DISABLED"
        text rejection_reason
        text disabled_reason
        uuid approved_by_user_id FK
        timestamptz approved_at
        uuid created_by_user_id FK
        timestamptz created_at
        timestamptz updated_at
    }

    organisation_users {
        uuid id PK
        uuid organisation_id FK
        uuid user_id FK
        enum role "COMPANY_ADMIN|COLLECTION_AGENT|MEMBER"
        enum status "ACTIVE|INVITED|SUSPENDED|REMOVED"
        timestamptz created_at
        timestamptz updated_at
    }

    company_profiles {
        uuid id PK
        uuid organisation_id FK "UNIQUE"
        varchar legal_name
        varchar registration_number
        varchar pan_or_tax_id
        varchar contact_email
        varchar contact_phone
        varchar address_line1
        varchar address_line2
        varchar city
        varchar state
        varchar pincode
        timestamptz created_at
        timestamptz updated_at
    }

    organisation_branches {
        uuid id PK
        uuid organisation_id FK
        varchar name
        varchar code
        text address
        varchar city
        varchar state
        varchar pincode
        boolean is_head_office
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    company_invitations {
        uuid id PK
        uuid organisation_id FK
        varchar invited_mobile_number
        enum role
        enum status "PENDING|ACCEPTED|EXPIRED|REVOKED"
        varchar token_hash UK
        uuid invited_by_user_id FK
        uuid accepted_by_user_id FK
        timestamptz expires_at
        timestamptz accepted_at
        timestamptz created_at
        timestamptz updated_at
    }

    otp_challenges {
        uuid id PK
        varchar mobile_number
        varchar otp_hash
        varchar purpose
        integer attempts
        integer max_attempts
        timestamptz expires_at
        timestamptz consumed_at
        varchar request_ip
        timestamptz created_at
    }

    user_sessions {
        uuid id PK
        uuid user_id FK
        varchar token_hash UK
        uuid active_organisation_id FK
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz last_seen_at
        varchar ip_address
        varchar user_agent
        timestamptz created_at
    }

    audit_logs {
        uuid id PK
        uuid organisation_id FK
        uuid actor_user_id FK
        varchar actor_role
        varchar event_type
        varchar resource_type
        varchar resource_id
        jsonb details
        varchar ip_address
        varchar request_id
        timestamptz created_at
    }

    agent_profiles {
        uuid id PK
        uuid organisation_id FK
        uuid branch_id FK
        uuid user_id FK
        uuid organisation_user_id FK
        varchar agent_code
        varchar full_name
        varchar mobile_number
        varchar email
        varchar zone
        enum status "ACTIVE|INACTIVE|SUSPENDED"
        timestamptz created_at
        timestamptz updated_at
    }

    member_profiles {
        uuid id PK
        uuid organisation_id FK
        uuid branch_id FK
        uuid user_id FK
        uuid organisation_user_id FK
        uuid assigned_agent_id FK
        varchar member_code
        varchar full_name
        varchar mobile_number
        varchar email
        text address
        varchar city
        varchar state
        varchar pincode
        varchar nominee_name
        varchar nominee_relationship
        text notes
        enum status "ACTIVE|INACTIVE|SUSPENDED"
        timestamptz created_at
        timestamptz updated_at
    }

    chit_schemes {
        uuid id PK
        uuid organisation_id FK
        uuid branch_id FK
        varchar scheme_code
        varchar name
        enum status "DRAFT|ACTIVE|CLOSED"
        integer current_version_number
        timestamptz activated_at
        timestamptz closed_at
        varchar closure_reason
        timestamptz created_at
        timestamptz updated_at
    }

    chit_scheme_versions {
        uuid id PK
        uuid organisation_id FK
        uuid scheme_id FK
        integer version_number
        date effective_from
        varchar change_reason
        numeric chit_value_inr "NUMERIC(14,2)"
        numeric monthly_instalment_inr "NUMERIC(14,2)"
        integer duration_months
        integer subscriber_count
        date start_date
        integer due_day_of_month
        integer auction_day_of_month
        numeric foreman_commission_percent
        numeric admission_fee_inr
        numeric late_fee_percent
        numeric min_bid_discount_percent
        numeric max_bid_discount_percent
        varchar pso_or_sanction_number
        boolean allow_multiple_tickets_per_member
        boolean is_locked
    }

    scheme_subscriptions {
        uuid id PK
        uuid organisation_id FK
        uuid scheme_id FK
        uuid member_id FK
        integer ticket_number
        enum status "ACTIVE|WITHDRAWN|COMPLETED"
        timestamptz enrolled_at
    }

    scheme_instalments {
        uuid id PK
        uuid organisation_id FK
        uuid scheme_id FK
        uuid scheme_version_id FK
        integer instalment_number
        date due_date
        numeric scheduled_amount_inr "NUMERIC(14,2)"
        enum status "UPCOMING|DUE|COMPLETED"
    }

    subscription_dues {
        uuid id PK
        uuid organisation_id FK
        uuid scheme_id FK
        uuid subscription_id FK
        uuid instalment_id FK
        uuid member_id FK
        uuid scheme_version_id FK
        integer instalment_number
        date due_date
        numeric amount_due_inr "NUMERIC(14,2)"
        enum status "PENDING|DUE|PARTIALLY_PAID|APPROVED|WAIVED|CANCELLED"
    }

    payment_submissions {
        uuid id PK
        uuid organisation_id FK
        uuid member_id FK
        uuid collected_by_agent_id FK
        uuid submitted_by_user_id FK
        enum submitted_by_role "MEMBER|COLLECTION_AGENT"
        varchar idempotency_key
        varchar submission_reference UK
        enum payment_mode "UPI|BANK_TRANSFER|CASH"
        numeric amount_inr "NUMERIC(14,2)"
        date transaction_date
        varchar external_transaction_ref
        enum status "SUBMITTED|UNDER_VERIFICATION|APPROVED|REJECTED|REVERSED"
        boolean provisional_ack_issued
        varchar provisional_ack_number UK
    }

    payment_submission_allocations {
        uuid id PK
        uuid organisation_id FK
        uuid payment_submission_id FK
        uuid subscription_due_id FK
        uuid scheme_id FK
        numeric allocated_amount_inr "NUMERIC(14,2)"
    }

    payment_proof_files {
        uuid id PK
        uuid organisation_id FK
        uuid payment_submission_id FK
        uuid member_id FK
        uuid uploaded_by_user_id FK
        varchar storage_key UK
        varchar original_filename
        varchar content_type
        integer size_bytes
        varchar sha256_hex
    }

    organisation_receipt_counters {
        uuid organisation_id PK
        integer last_sequence
        timestamptz updated_at
    }

    approved_payments {
        uuid id PK
        uuid organisation_id FK
        uuid payment_submission_id FK "UNIQUE"
        uuid member_id FK
        uuid collected_by_agent_id FK
        uuid approved_by_user_id FK
        enum payment_mode "UPI|BANK_TRANSFER|CASH"
        numeric amount_inr "NUMERIC(14,2)"
        date transaction_date
        boolean is_reversed
        timestamptz approved_at
    }

    approved_payment_allocations {
        uuid id PK
        uuid organisation_id FK
        uuid approved_payment_id FK
        uuid subscription_due_id FK
        uuid scheme_id FK
        numeric allocated_amount_inr "NUMERIC(14,2)"
        boolean is_reversed
    }

    payment_decisions {
        uuid id PK
        uuid organisation_id FK
        uuid payment_submission_id FK
        uuid decided_by_user_id FK
        enum decision "APPROVE|REJECT|REVERSE"
        varchar reason
        timestamptz decided_at
    }

    payment_receipts {
        uuid id PK
        uuid organisation_id FK
        uuid approved_payment_id FK "UNIQUE"
        uuid member_id FK
        varchar receipt_number "UNIQUE per org"
        varchar verification_code UK
        numeric amount_inr "NUMERIC(14,2)"
        enum status "ISSUED|CANCELLED_ON_REVERSAL"
        varchar cancellation_reason
        timestamptz issued_at
    }

    payment_reversals {
        uuid id PK
        uuid organisation_id FK
        uuid approved_payment_id FK "UNIQUE"
        uuid reversed_by_user_id FK
        varchar reversal_reference "UNIQUE per org"
        numeric reversal_amount_inr "NUMERIC(14,2)"
        varchar reason
        timestamptz reversed_at
    }

    member_notifications {
        uuid id PK
        uuid organisation_id FK
        uuid member_id FK
        uuid user_id FK
        varchar category
        varchar title
        varchar body
        boolean is_read
        timestamptz read_at
    }

    agent_cash_handovers {
        uuid id PK
        uuid organisation_id FK
        uuid agent_id FK
        uuid branch_id FK
        varchar handover_reference "UNIQUE per org"
        enum handover_mode "OFFICE_CASH|BANK_DEPOSIT"
        date handover_date
        numeric expected_total_inr "NUMERIC(14,2)"
        numeric reported_total_inr "NUMERIC(14,2)"
        numeric verified_total_inr "NUMERIC(14,2)"
        enum status "SUBMITTED|VERIFIED|DISCREPANCY|REJECTED"
    }

    cash_handover_items {
        uuid id PK
        uuid organisation_id FK
        uuid cash_handover_id FK
        uuid payment_submission_id FK "UNIQUE when is_active=true"
        numeric amount_inr "NUMERIC(14,2)"
        boolean is_active
    }

    cash_discrepancies {
        uuid id PK
        uuid organisation_id FK
        uuid cash_handover_id FK
        uuid agent_id FK
        varchar discrepancy_reference "UNIQUE per org"
        numeric expected_amount_inr "NUMERIC(14,2)"
        numeric actual_amount_inr "NUMERIC(14,2)"
        numeric variance_amount_inr "NUMERIC(14,2)"
        enum discrepancy_type "SHORTAGE|EXCESS|MISMATCH"
        enum status "OPEN|ADJUSTED|RESOLVED"
    }

    cash_discrepancy_history {
        uuid id PK
        uuid organisation_id FK
        uuid cash_discrepancy_id FK
        varchar action
        enum previous_status "OPEN|ADJUSTED|RESOLVED"
        enum new_status "OPEN|ADJUSTED|RESOLVED"
        varchar notes
        uuid acted_by_user_id FK
        timestamptz acted_at
    }

    bank_reconciliations {
        uuid id PK
        uuid organisation_id FK
        uuid approved_payment_id FK "UNIQUE"
        uuid branch_id FK
        varchar reconciliation_reference "UNIQUE per org"
        varchar bank_statement_ref "UNIQUE per org"
        numeric settled_amount_inr "NUMERIC(14,2)"
        date settled_date
        enum settlement_status "SETTLED|DISPUTED"
    }

    chit_auctions {
        uuid id PK
        uuid organisation_id FK
        uuid scheme_id FK
        uuid scheme_version_id FK
        uuid instalment_id FK "UNIQUE when status != CANCELLED"
        uuid winning_subscription_id FK
        uuid winning_member_id FK
        varchar auction_reference "UNIQUE per org"
        integer instalment_number
        date auction_date
        enum auction_mode "COMPETITIVE_BID|LOTTERY_DRAW"
        enum status "SCHEDULED|COMPLETED|CANCELLED"
        numeric bid_discount_inr "NUMERIC(14,2)"
        numeric foreman_commission_inr "NUMERIC(14,2)"
        numeric net_payout_inr "NUMERIC(14,2)"
        numeric per_ticket_dividend_inr "NUMERIC(14,2)"
    }

    auction_bids {
        uuid id PK
        uuid organisation_id FK
        uuid auction_id FK
        uuid subscription_id FK
        uuid member_id FK
        numeric bid_discount_inr "NUMERIC(14,2)"
        boolean is_winning_bid
    }

    auction_dividend_allocations {
        uuid id PK
        uuid organisation_id FK
        uuid auction_id FK
        uuid subscription_id FK
        uuid member_id FK
        uuid target_due_id FK
        numeric dividend_amount_inr "NUMERIC(14,2)"
        boolean applied_to_next_due
        boolean reversed
    }

    prize_payouts {
        uuid id PK
        uuid organisation_id FK
        uuid auction_id FK "UNIQUE when status != REVERSED"
        uuid scheme_id FK
        uuid winning_member_id FK
        varchar payout_reference "UNIQUE per org"
        numeric net_payout_inr "NUMERIC(14,2)"
        enum status "RECORDED|APPROVED_FOR_PAYOUT|BANK_PAID|REVERSED"
        boolean surety_verified
        varchar bank_transfer_ref
    }

    payout_histories {
        uuid id PK
        uuid organisation_id FK
        uuid payout_id FK
        varchar action
        enum previous_status "RECORDED|APPROVED_FOR_PAYOUT|BANK_PAID|REVERSED"
        enum new_status "RECORDED|APPROVED_FOR_PAYOUT|BANK_PAID|REVERSED"
        varchar notes
        uuid acted_by_user_id FK
        timestamptz acted_at
    }
```

---

## Key Constraints & RLS Summary

- **`organisation_users`:** `UNIQUE (organisation_id, user_id)` and composite `UNIQUE (organisation_id, id)` for tenant-safe child FKs. RLS enabled and forced.
- **`organisation_branches`:** `UNIQUE (organisation_id, code)` and composite `UNIQUE (organisation_id, id)`. RLS strictly allows `app.current_scope = 'tenant'` matching `app.current_organisation_id` (plus initial head office insert by creator during onboarding). `platform_onboarding` has zero access.
- **`agent_profiles`:** `UNIQUE (organisation_id, agent_code)`, `UNIQUE (organisation_id, mobile_number)`, composite `UNIQUE (organisation_id, id)`, composite FKs to `organisation_branches(organisation_id, id)` and `organisation_users(organisation_id, id)`. RLS restricts `INSERT`/`UPDATE` to `COMPANY_ADMIN`, allows `user_self` only for OTP-matching self-linking, and denies `platform_onboarding`.
- **`member_profiles`:** `UNIQUE (organisation_id, member_code)`, `UNIQUE (organisation_id, mobile_number)`, composite FKs to `organisation_branches(organisation_id, id)`, `organisation_users(organisation_id, id)`, and `agent_profiles(organisation_id, id)` (making cross-tenant agent assignment impossible in PostgreSQL). RLS restricts `SELECT` to `COMPANY_ADMIN`, `COLLECTION_AGENT` (assigned members only), and `MEMBER` (own row only), and denies `platform_onboarding`.
- **`company_invitations`:** `UNIQUE (token_hash)`. RLS restricts access to the owning `organisation_id` in `tenant` scope, or matching `app.current_user_mobile` in `user_self` scope.
- **`audit_logs`:** Protected by `trg_audit_logs_immutable` PostgreSQL trigger prohibiting `UPDATE` and `DELETE`, plus `REVOKE UPDATE, DELETE` from `hk_app`.
- **`chit_schemes` & `chit_scheme_versions`:** `UNIQUE (organisation_id, scheme_code)` and `UNIQUE (scheme_id, version_number)`. Strict DB `CHECK` constraints enforce `duration_months = subscriber_count`, `monthly_instalment_inr * subscriber_count = chit_value_inr`, `foreman_commission_percent <= 7.00`, and `0 <= min_bid_discount_percent <= max_bid_discount_percent <= 40.00`. RLS restricts writes to `COMPANY_ADMIN`, reads to `COMPANY_ADMIN` / enrolled `MEMBER` / assigned `COLLECTION_AGENT`, and denies `platform_onboarding`.
- **`scheme_subscriptions`, `scheme_instalments` & `subscription_dues`:** Composite FKs `(organisation_id, scheme_id)`, `(organisation_id, member_id)`, `(organisation_id, scheme_version_id)`, plus partial unique index `uq_scheme_subscriptions_active_ticket` preventing duplicate active ticket allocations. RLS enforces strict member/agent row scoping and denies `platform_onboarding`.
- **`payment_submissions`, `payment_submission_allocations` & `payment_proof_files`:** Separate unapproved submission & proof records from Phase 5 approved ledgers. Enforces `UNIQUE (organisation_id, submitted_by_user_id, idempotency_key)`, partial unique `uq_payment_submissions_active_ext_ref`, `ck_payment_submissions_cash_agent_only`, composite FKs to `member_profiles`, `agent_profiles`, and `subscription_dues`. PostgreSQL RLS permits `MEMBER` / `COLLECTION_AGENT` inserts only with `status = 'SUBMITTED'`, restricts `UPDATE` to `COMPANY_ADMIN`, and denies `platform_onboarding`.
- **`organisation_receipt_counters`, `approved_payments`, `approved_payment_allocations`, `payment_decisions`, `payment_receipts` & `payment_reversals` (Phase 5):** Immutable approved financial ledger and sequential company receipt system (`RCPT-YYYY-00001`). Enforces `REVOKE DELETE` from `hk_app`, composite tenant FKs, `UNIQUE (approved_payment_id)` preventing duplicate approval or reversal, and `UNIQUE (organisation_id, receipt_number)`. PostgreSQL RLS allows reads only for owning `COMPANY_ADMIN` or owning `MEMBER` (`user_id = current_user_id`) and restricts writes strictly to `COMPANY_ADMIN`.
- **`member_notifications` (Phases 5–6):** Tenant-scoped member payment alerts protected by RLS (`COMPANY_ADMIN` write/read, own `MEMBER` read & read-status update only).
- **`agent_cash_handovers`, `cash_handover_items`, `cash_discrepancies`, `cash_discrepancy_history` & `bank_reconciliations` (Phase 7):** Tracks agent physical cash handover batches, enforces `uq_chi_active_submission` (`payment_submission_id` unique when `is_active=true`), immutable discrepancy adjustment logs (`REVOKE UPDATE, DELETE` on `cash_discrepancy_history`), and unique bank statement settlement matching (`UNIQUE (approved_payment_id)` & `REVOKE DELETE` on `bank_reconciliations`). RLS blocks `MEMBER` and `platform_onboarding` completely.
- **`chit_auctions`, `auction_bids`, `auction_dividend_allocations`, `prize_payouts` & `payout_histories` (Phase 8):** Enforces partial unique `uq_ca_active_scheme_instalment` (`(scheme_id, instalment_id)` active) and `uq_pp_active_auction`, versioned `CHECK` bounds, `REVOKE DELETE` across all 5 tables and `REVOKE UPDATE` on `auction_bids` & `payout_histories` for `hk_app`. RLS restricts auction writes/bids/payout approvals to `COMPANY_ADMIN`, scopes `auction_dividend_allocations` & `prize_payouts` reads for `MEMBER` strictly to own `member_id` only, and blocks `platform_onboarding`.
