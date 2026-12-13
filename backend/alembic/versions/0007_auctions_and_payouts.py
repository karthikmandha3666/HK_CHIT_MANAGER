"""Add Phase 8 chit auctions, bids, dividend allocations, prize payouts, and RLS.

Revision ID: 0007_auctions_and_payouts
Revises: 0006_reconciliation_reports
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_auctions_and_payouts"
down_revision: str | Sequence[str] | None = "0006_reconciliation_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'auction_mode_enum') THEN
                CREATE TYPE auction_mode_enum AS ENUM ('COMPETITIVE_BID', 'LOTTERY_DRAW');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'auction_status_enum') THEN
                CREATE TYPE auction_status_enum AS ENUM ('SCHEDULED', 'COMPLETED', 'CANCELLED');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'payout_status_enum') THEN
                CREATE TYPE payout_status_enum AS ENUM ('RECORDED', 'APPROVED_FOR_PAYOUT', 'BANK_PAID', 'REVERSED');
            END IF;
        END $$;
        """
    )

    op.add_column(
        "scheme_subscriptions",
        sa.Column(
            "is_prized",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "scheme_subscriptions",
        sa.Column("prized_instalment_number", sa.Integer(), nullable=True),
    )

    op.add_column(
        "subscription_dues",
        sa.Column(
            "base_due_amount_inr",
            sa.Numeric(14, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
    )
    op.add_column(
        "subscription_dues",
        sa.Column(
            "dividend_rebate_inr",
            sa.Numeric(14, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
    )
    op.execute("UPDATE subscription_dues SET base_due_amount_inr = amount_due_inr")
    op.create_check_constraint(
        "ck_subscription_dues_base_nonneg",
        "subscription_dues",
        "base_due_amount_inr >= 0",
    )
    op.create_check_constraint(
        "ck_subscription_dues_rebate_nonneg",
        "subscription_dues",
        "dividend_rebate_inr >= 0",
    )

    op.create_table(
        "chit_auctions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheme_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instalment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("winning_subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("winning_member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("auction_reference", sa.String(40), nullable=False),
        sa.Column("instalment_number", sa.Integer(), nullable=False),
        sa.Column("winning_ticket_number", sa.Integer(), nullable=False),
        sa.Column("auction_date", sa.Date(), nullable=False),
        sa.Column(
            "auction_mode",
            postgresql.ENUM(
                "COMPETITIVE_BID", "LOTTERY_DRAW", name="auction_mode_enum", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "SCHEDULED", "COMPLETED", "CANCELLED", name="auction_status_enum", create_type=False
            ),
            nullable=False,
            server_default="COMPLETED",
        ),
        sa.Column("chit_value_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("bid_discount_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("bid_discount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("foreman_commission_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("foreman_commission_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("net_payout_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("dividend_pool_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("per_ticket_dividend_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("dividend_remainder_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("subscriber_count_snapshot", sa.Integer(), nullable=False),
        sa.Column("dividend_target_instalment_number", sa.Integer(), nullable=True),
        sa.Column(
            "require_zero_overdue_applied",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("eligibility_waiver_reason", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column(
            "recorded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "cancelled_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.String(500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_ca_org_id_id"),
        sa.UniqueConstraint("organisation_id", "auction_reference", name="uq_ca_org_reference"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_ca_org_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_ca_org_scheme",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_version_id"],
            ["chit_scheme_versions.organisation_id", "chit_scheme_versions.id"],
            name="fk_ca_org_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "instalment_id"],
            ["scheme_instalments.organisation_id", "scheme_instalments.id"],
            name="fk_ca_org_instalment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "winning_subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_ca_org_winning_sub",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "winning_member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ca_org_winning_member",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("instalment_number >= 1", name="ck_ca_instalment_positive"),
        sa.CheckConstraint("winning_ticket_number >= 1", name="ck_ca_ticket_positive"),
        sa.CheckConstraint("chit_value_inr > 0", name="ck_ca_chit_value_positive"),
        sa.CheckConstraint(
            "bid_discount_percent >= 0 AND bid_discount_percent <= 40.00",
            name="ck_ca_bid_discount_pct",
        ),
        sa.CheckConstraint("bid_discount_inr >= 0", name="ck_ca_bid_discount_nonneg"),
        sa.CheckConstraint(
            "foreman_commission_percent >= 0 AND foreman_commission_percent <= 7.00",
            name="ck_ca_commission_pct",
        ),
        sa.CheckConstraint("foreman_commission_inr >= 0", name="ck_ca_commission_nonneg"),
        sa.CheckConstraint("net_payout_inr >= 0", name="ck_ca_net_payout_nonneg"),
        sa.CheckConstraint("dividend_pool_inr >= 0", name="ck_ca_dividend_pool_nonneg"),
        sa.CheckConstraint("per_ticket_dividend_inr >= 0", name="ck_ca_per_ticket_div_nonneg"),
        sa.CheckConstraint("dividend_remainder_inr >= 0", name="ck_ca_div_remainder_nonneg"),
    )
    op.create_index("ix_chit_auctions_org", "chit_auctions", ["organisation_id"])
    op.create_index("ix_chit_auctions_scheme", "chit_auctions", ["scheme_id"])
    op.create_index("ix_chit_auctions_date", "chit_auctions", ["auction_date"])
    op.create_index("ix_chit_auctions_status", "chit_auctions", ["status"])
    op.execute(
        """
        CREATE UNIQUE INDEX uq_ca_active_scheme_instalment
        ON chit_auctions (scheme_id, instalment_id)
        WHERE status <> 'CANCELLED';
        """
    )

    op.create_table(
        "auction_bids",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("auction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_number", sa.Integer(), nullable=False),
        sa.Column("bid_discount_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("bid_discount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_winning_bid", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("remarks", sa.String(300), nullable=True),
        sa.Column(
            "entered_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "entered_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "auction_id"],
            ["chit_auctions.organisation_id", "chit_auctions.id"],
            name="fk_ab_org_auction",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_ab_org_subscription",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ab_org_member",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("ticket_number >= 1", name="ck_ab_ticket_positive"),
        sa.CheckConstraint(
            "bid_discount_percent >= 0 AND bid_discount_percent <= 40.00",
            name="ck_ab_discount_pct",
        ),
        sa.CheckConstraint("bid_discount_inr >= 0", name="ck_ab_discount_nonneg"),
    )
    op.create_index("ix_auction_bids_org", "auction_bids", ["organisation_id"])
    op.create_index("ix_auction_bids_auction", "auction_bids", ["auction_id"])

    op.create_table(
        "auction_dividend_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("auction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_due_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ticket_number", sa.Integer(), nullable=False),
        sa.Column("dividend_amount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "applied_to_next_due", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("reversed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("auction_id", "subscription_id", name="uq_ada_auction_subscription"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "auction_id"],
            ["chit_auctions.organisation_id", "chit_auctions.id"],
            name="fk_ada_org_auction",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_ada_org_subscription",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ada_org_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "target_due_id"],
            ["subscription_dues.organisation_id", "subscription_dues.id"],
            name="fk_ada_org_target_due",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("dividend_amount_inr >= 0", name="ck_ada_amount_nonneg"),
    )
    op.create_index("ix_ada_org", "auction_dividend_allocations", ["organisation_id"])
    op.create_index("ix_ada_auction", "auction_dividend_allocations", ["auction_id"])
    op.create_index("ix_ada_member", "auction_dividend_allocations", ["member_id"])

    op.create_table(
        "prize_payouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("auction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("winning_subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("winning_member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payout_reference", sa.String(40), nullable=False),
        sa.Column("gross_chit_value_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("bid_discount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("foreman_commission_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "other_deductions_inr",
            sa.Numeric(14, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("net_payout_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "RECORDED",
                "APPROVED_FOR_PAYOUT",
                "BANK_PAID",
                "REVERSED",
                name="payout_status_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="RECORDED",
        ),
        sa.Column("surety_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("surety_notes", sa.String(500), nullable=True),
        sa.Column(
            "surety_verified_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("surety_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approval_notes", sa.String(500), nullable=True),
        sa.Column("bank_transfer_ref", sa.String(100), nullable=True),
        sa.Column("bank_transfer_mode", sa.String(40), nullable=True),
        sa.Column("bank_paid_date", sa.Date(), nullable=True),
        sa.Column(
            "bank_paid_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("bank_paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reversed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversal_reason", sa.String(500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_pp_org_id_id"),
        sa.UniqueConstraint("organisation_id", "payout_reference", name="uq_pp_org_reference"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_pp_org_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "auction_id"],
            ["chit_auctions.organisation_id", "chit_auctions.id"],
            name="fk_pp_org_auction",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_pp_org_scheme",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "winning_subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_pp_org_subscription",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "winning_member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_pp_org_member",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("gross_chit_value_inr > 0", name="ck_pp_gross_positive"),
        sa.CheckConstraint("bid_discount_inr >= 0", name="ck_pp_discount_nonneg"),
        sa.CheckConstraint("foreman_commission_inr >= 0", name="ck_pp_commission_nonneg"),
        sa.CheckConstraint("other_deductions_inr >= 0", name="ck_pp_deductions_nonneg"),
        sa.CheckConstraint("net_payout_inr >= 0", name="ck_pp_net_nonneg"),
    )
    op.create_index("ix_prize_payouts_org", "prize_payouts", ["organisation_id"])
    op.create_index("ix_prize_payouts_auction", "prize_payouts", ["auction_id"])
    op.create_index("ix_prize_payouts_scheme", "prize_payouts", ["scheme_id"])
    op.create_index("ix_prize_payouts_member", "prize_payouts", ["winning_member_id"])
    op.create_index("ix_prize_payouts_status", "prize_payouts", ["status"])
    op.execute(
        """
        CREATE UNIQUE INDEX uq_pp_active_auction
        ON prize_payouts (auction_id)
        WHERE status <> 'REVERSED';
        """
    )

    op.create_table(
        "payout_histories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payout_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column(
            "previous_status",
            postgresql.ENUM(
                "RECORDED",
                "APPROVED_FOR_PAYOUT",
                "BANK_PAID",
                "REVERSED",
                name="payout_status_enum",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            postgresql.ENUM(
                "RECORDED",
                "APPROVED_FOR_PAYOUT",
                "BANK_PAID",
                "REVERSED",
                name="payout_status_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("notes", sa.String(500), nullable=False),
        sa.Column(
            "acted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "payout_id"],
            ["prize_payouts.organisation_id", "prize_payouts.id"],
            name="fk_ph_org_payout",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_payout_histories_org", "payout_histories", ["organisation_id"])
    op.create_index("ix_payout_histories_payout", "payout_histories", ["payout_id"])

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT SELECT, INSERT, UPDATE ON chit_auctions, prize_payouts TO hk_app;
                GRANT SELECT, INSERT, UPDATE ON auction_dividend_allocations TO hk_app;
                GRANT SELECT, INSERT ON auction_bids, payout_histories TO hk_app;
                REVOKE DELETE ON
                    chit_auctions,
                    auction_bids,
                    auction_dividend_allocations,
                    prize_payouts,
                    payout_histories
                FROM hk_app;
                REVOKE UPDATE ON auction_bids, payout_histories FROM hk_app;
            END IF;
        END $$;

        -- chit_auctions RLS (COMPANY_ADMIN manage; MEMBER read-only within own enrolled schemes)
        ALTER TABLE chit_auctions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE chit_auctions FORCE ROW LEVEL SECURITY;
        CREATE POLICY ca_select_policy ON chit_auctions
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND scheme_id IN (
                            SELECT ss.scheme_id
                            FROM scheme_subscriptions ss
                            JOIN member_profiles mp ON mp.id = ss.member_id
                            WHERE ss.organisation_id = chit_auctions.organisation_id
                              AND mp.organisation_id = chit_auctions.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        CREATE POLICY ca_admin_insert_policy ON chit_auctions
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );
        CREATE POLICY ca_admin_update_policy ON chit_auctions
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        -- auction_bids RLS (COMPANY_ADMIN only; prevents cross-member bid disclosure)
        ALTER TABLE auction_bids ENABLE ROW LEVEL SECURITY;
        ALTER TABLE auction_bids FORCE ROW LEVEL SECURITY;
        CREATE POLICY ab_admin_select_policy ON auction_bids
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );
        CREATE POLICY ab_admin_insert_policy ON auction_bids
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        -- auction_dividend_allocations RLS (COMPANY_ADMIN full; MEMBER own member_id rows only)
        ALTER TABLE auction_dividend_allocations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE auction_dividend_allocations FORCE ROW LEVEL SECURITY;
        CREATE POLICY ada_select_policy ON auction_dividend_allocations
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id FROM member_profiles mp
                            WHERE mp.organisation_id = auction_dividend_allocations.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        CREATE POLICY ada_admin_insert_policy ON auction_dividend_allocations
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );
        CREATE POLICY ada_admin_update_policy ON auction_dividend_allocations
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        -- prize_payouts RLS (COMPANY_ADMIN full; MEMBER own winning_member_id only)
        ALTER TABLE prize_payouts ENABLE ROW LEVEL SECURITY;
        ALTER TABLE prize_payouts FORCE ROW LEVEL SECURITY;
        CREATE POLICY pp_select_policy ON prize_payouts
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND winning_member_id IN (
                            SELECT mp.id FROM member_profiles mp
                            WHERE mp.organisation_id = prize_payouts.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        CREATE POLICY pp_admin_insert_policy ON prize_payouts
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );
        CREATE POLICY pp_admin_update_policy ON prize_payouts
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        -- payout_histories RLS (COMPANY_ADMIN only)
        ALTER TABLE payout_histories ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payout_histories FORCE ROW LEVEL SECURITY;
        CREATE POLICY ph_admin_select_policy ON payout_histories
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );
        CREATE POLICY ph_admin_insert_policy ON payout_histories
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS payout_histories CASCADE;
        DROP TABLE IF EXISTS prize_payouts CASCADE;
        DROP TABLE IF EXISTS auction_dividend_allocations CASCADE;
        DROP TABLE IF EXISTS auction_bids CASCADE;
        DROP TABLE IF EXISTS chit_auctions CASCADE;
        DROP TYPE IF EXISTS payout_status_enum;
        DROP TYPE IF EXISTS auction_status_enum;
        DROP TYPE IF EXISTS auction_mode_enum;
        """
    )
    op.drop_constraint("ck_subscription_dues_rebate_nonneg", "subscription_dues", type_="check")
    op.drop_constraint("ck_subscription_dues_base_nonneg", "subscription_dues", type_="check")
    op.drop_column("subscription_dues", "dividend_rebate_inr")
    op.drop_column("subscription_dues", "base_due_amount_inr")
    op.drop_column("scheme_subscriptions", "prized_instalment_number")
    op.drop_column("scheme_subscriptions", "is_prized")
