"""Grant least-privilege runtime permissions to SQL-only role hk_staging_runtime.

Revision ID: 0009_hk_staging_runtime_grants
Revises: 0008_saas_branding_pilot
Create Date: 2026-12-13
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_hk_staging_runtime_grants"
down_revision: str | Sequence[str] | None = "0008_saas_branding_pilot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPERATIONAL_TABLES = """
    users,
    organisations,
    organisation_users,
    company_profiles,
    organisation_branches,
    company_invitations,
    otp_challenges,
    user_sessions,
    agent_profiles,
    member_profiles,
    chit_schemes,
    chit_scheme_versions,
    scheme_subscriptions,
    payment_submissions,
    payment_submission_allocations,
    payment_proof_files,
    member_notifications
"""

_IMMUTABLE_LEDGER_TABLES = """
    organisation_receipt_counters,
    approved_payments,
    approved_payment_allocations,
    payment_decisions,
    payment_receipts,
    payment_reversals,
    agent_cash_handovers,
    cash_handover_items,
    cash_discrepancies,
    bank_reconciliations,
    chit_auctions,
    prize_payouts,
    auction_dividend_allocations
"""

_APPEND_ONLY_TABLES = """
    audit_logs,
    cash_discrepancy_history,
    auction_bids,
    payout_histories
"""


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_staging_runtime') THEN
                -- Minimum schema & sequence access (never grant CREATE or PUBLIC defaults)
                GRANT USAGE ON SCHEMA public TO hk_staging_runtime;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO hk_staging_runtime;
                ALTER DEFAULT PRIVILEGES IN SCHEMA public
                    GRANT USAGE, SELECT ON SEQUENCES TO hk_staging_runtime;

                -- Readiness check requires SELECT-only access on alembic_version
                GRANT SELECT ON alembic_version TO hk_staging_runtime;
                REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON alembic_version FROM hk_staging_runtime;

                -- Draft/amended schedule shortening deletes UPCOMING scheme_instalments
                -- and ORM cascade="all, delete-orphan" deletes linked PENDING subscription_dues.
                GRANT SELECT, INSERT, UPDATE, DELETE
                    ON scheme_instalments, subscription_dues TO hk_staging_runtime;
                REVOKE TRUNCATE ON scheme_instalments, subscription_dues FROM hk_staging_runtime;

                -- Operational tables (DELETE omitted; soft/status deactivation used instead)
                GRANT SELECT, INSERT, UPDATE ON
                {_OPERATIONAL_TABLES}
                TO hk_staging_runtime;
                REVOKE DELETE, TRUNCATE ON
                {_OPERATIONAL_TABLES}
                FROM hk_staging_runtime;

                -- Financial ledger & workflow tables (DELETE explicitly disallowed)
                GRANT SELECT, INSERT, UPDATE ON
                {_IMMUTABLE_LEDGER_TABLES}
                TO hk_staging_runtime;
                REVOKE DELETE, TRUNCATE ON
                {_IMMUTABLE_LEDGER_TABLES}
                FROM hk_staging_runtime;

                -- Immutable append-only audit & history tables (UPDATE & DELETE disallowed)
                GRANT SELECT, INSERT ON
                {_APPEND_ONLY_TABLES}
                TO hk_staging_runtime;
                REVOKE UPDATE, DELETE, TRUNCATE ON
                {_APPEND_ONLY_TABLES}
                FROM hk_staging_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            -- Surgical revoke: remove only privileges granted by 0009 to hk_staging_runtime.
            -- Never touches hk_app, owner roles, or unrelated objects.
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_staging_runtime') THEN
                ALTER DEFAULT PRIVILEGES IN SCHEMA public
                    REVOKE USAGE, SELECT ON SEQUENCES FROM hk_staging_runtime;

                REVOKE SELECT ON alembic_version FROM hk_staging_runtime;
                REVOKE SELECT, INSERT, UPDATE, DELETE
                    ON scheme_instalments, subscription_dues FROM hk_staging_runtime;
                REVOKE SELECT, INSERT, UPDATE ON
                {_OPERATIONAL_TABLES}
                FROM hk_staging_runtime;
                REVOKE SELECT, INSERT, UPDATE ON
                {_IMMUTABLE_LEDGER_TABLES}
                FROM hk_staging_runtime;
                REVOKE SELECT, INSERT ON
                {_APPEND_ONLY_TABLES}
                FROM hk_staging_runtime;

                REVOKE USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public FROM hk_staging_runtime;
                REVOKE USAGE ON SCHEMA public FROM hk_staging_runtime;
            END IF;
        END $$;
        """
    )
