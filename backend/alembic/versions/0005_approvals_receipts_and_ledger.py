"""Add Phase 5 approved payment ledger, decisions, receipts, reversals, notifications, and RLS.

Revision ID: 0005_approvals_receipts
Revises: 0004_payment_submissions
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_approvals_receipts"
down_revision: str | Sequence[str] | None = "0004_payment_submissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organisation_receipt_counters",
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("last_sequence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_table(
        "approved_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payment_submission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("collected_by_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "approved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "payment_mode",
            postgresql.ENUM("UPI", "BANK_TRANSFER", "CASH", name="payment_mode_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("external_transaction_ref", sa.String(length=120), nullable=True),
        sa.Column("provisional_ack_number", sa.String(length=40), nullable=True),
        sa.Column("approval_remarks", sa.String(length=500), nullable=True),
        sa.Column("is_reversed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reversed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_approved_payments_org_id_id"),
        sa.UniqueConstraint("payment_submission_id", name="uq_approved_payments_submission"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_ap_org_submission",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ap_org_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "collected_by_agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_ap_org_agent",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount_inr > 0", name="ck_ap_amount_positive"),
    )
    op.create_index("ix_approved_payments_organisation_id", "approved_payments", ["organisation_id"])
    op.create_index("ix_approved_payments_member_id", "approved_payments", ["member_id"])
    op.create_index("ix_approved_payments_transaction_date", "approved_payments", ["transaction_date"])

    op.create_table(
        "approved_payment_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("approved_payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_due_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allocated_amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("is_reversed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("approved_payment_id", "subscription_due_id", name="uq_apa_pay_due"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_apa_org_approved_payment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "subscription_due_id"],
            ["subscription_dues.organisation_id", "subscription_dues.id"],
            name="fk_apa_org_due",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_apa_org_scheme",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("allocated_amount_inr > 0", name="ck_apa_amount_positive"),
    )
    op.create_index(
        "ix_approved_payment_allocations_organisation_id",
        "approved_payment_allocations",
        ["organisation_id"],
    )
    op.create_index(
        "ix_approved_payment_allocations_approved_payment_id",
        "approved_payment_allocations",
        ["approved_payment_id"],
    )
    op.create_index(
        "ix_approved_payment_allocations_subscription_due_id",
        "approved_payment_allocations",
        ["subscription_due_id"],
    )
    op.create_index(
        "ix_approved_payment_allocations_scheme_id",
        "approved_payment_allocations",
        ["scheme_id"],
    )

    op.create_table(
        "payment_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payment_submission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "decided_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "decision",
            sa.Enum("APPROVE", "REJECT", "REVERSE", name="payment_decision_type_enum"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_pd_org_submission",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_payment_decisions_organisation_id", "payment_decisions", ["organisation_id"])
    op.create_index(
        "ix_payment_decisions_payment_submission_id",
        "payment_decisions",
        ["payment_submission_id"],
    )

    op.create_table(
        "payment_receipts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("approved_payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_number", sa.String(length=40), nullable=False),
        sa.Column("verification_code", sa.String(length=64), nullable=False),
        sa.Column("amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "issued_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("ISSUED", "CANCELLED_ON_REVERSAL", name="receipt_status_enum"),
            nullable=False,
            server_default="ISSUED",
        ),
        sa.Column("cancellation_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("approved_payment_id", name="uq_payment_receipts_approved_payment"),
        sa.UniqueConstraint("organisation_id", "receipt_number", name="uq_payment_receipts_org_num"),
        sa.UniqueConstraint("verification_code", name="uq_payment_receipts_verification_code"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_pr_org_approved_payment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_pr_org_member",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount_inr > 0", name="ck_pr_amount_positive"),
    )
    op.create_index("ix_payment_receipts_organisation_id", "payment_receipts", ["organisation_id"])
    op.create_index("ix_payment_receipts_member_id", "payment_receipts", ["member_id"])

    op.create_table(
        "payment_reversals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("approved_payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "reversed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reversal_reference", sa.String(length=40), nullable=False),
        sa.Column("reversal_amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("adjustment_notes", sa.String(length=500), nullable=True),
        sa.Column(
            "reversed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("approved_payment_id", name="uq_payment_reversals_approved_payment"),
        sa.UniqueConstraint("organisation_id", "reversal_reference", name="uq_payment_reversals_ref"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_prev_org_approved_payment",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("reversal_amount_inr > 0", name="ck_prev_amount_positive"),
    )
    op.create_index("ix_payment_reversals_organisation_id", "payment_reversals", ["organisation_id"])

    op.create_table(
        "member_notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("body", sa.String(length=500), nullable=False),
        sa.Column("related_resource_type", sa.String(length=60), nullable=True),
        sa.Column("related_resource_id", sa.String(length=64), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_mn_org_member",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_member_notifications_organisation_id", "member_notifications", ["organisation_id"]
    )
    op.create_index("ix_member_notifications_member_id", "member_notifications", ["member_id"])
    op.create_index("ix_member_notifications_is_read", "member_notifications", ["is_read"])

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT SELECT, INSERT, UPDATE ON
                    organisation_receipt_counters,
                    approved_payments,
                    approved_payment_allocations,
                    payment_decisions,
                    payment_receipts,
                    payment_reversals
                TO hk_app;
                REVOKE DELETE ON
                    approved_payments,
                    approved_payment_allocations,
                    payment_decisions,
                    payment_receipts,
                    payment_reversals
                FROM hk_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON member_notifications TO hk_app;
            END IF;
        END
        $$;

        -- organisation_receipt_counters: COMPANY_ADMIN only
        ALTER TABLE organisation_receipt_counters ENABLE ROW LEVEL SECURITY;
        ALTER TABLE organisation_receipt_counters FORCE ROW LEVEL SECURITY;

        CREATE POLICY orc_admin_policy ON organisation_receipt_counters
            FOR ALL
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        -- approved_payments: SELECT company admin / assigned agent / own member; WRITE company admin only
        ALTER TABLE approved_payments ENABLE ROW LEVEL SECURITY;
        ALTER TABLE approved_payments FORCE ROW LEVEL SECURITY;

        CREATE POLICY ap_select_policy ON approved_payments
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            JOIN agent_profiles ap
                              ON ap.organisation_id = mp.organisation_id
                             AND ap.id = mp.assigned_agent_id
                            WHERE mp.organisation_id = approved_payments.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = approved_payments.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY ap_admin_write_policy ON approved_payments
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        CREATE POLICY ap_admin_update_policy ON approved_payments
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        -- approved_payment_allocations: 1-way DAG via approved_payments
        ALTER TABLE approved_payment_allocations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE approved_payment_allocations FORCE ROW LEVEL SECURITY;

        CREATE POLICY apa_select_policy ON approved_payment_allocations
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND approved_payment_id IN (
                    SELECT ap.id
                    FROM approved_payments ap
                    WHERE ap.organisation_id = approved_payment_allocations.organisation_id
                )
            );

        CREATE POLICY apa_admin_write_policy ON approved_payment_allocations
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        CREATE POLICY apa_admin_update_policy ON approved_payment_allocations
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        -- payment_decisions
        ALTER TABLE payment_decisions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payment_decisions FORCE ROW LEVEL SECURITY;

        CREATE POLICY pd_select_policy ON payment_decisions
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND payment_submission_id IN (
                    SELECT ps.id
                    FROM payment_submissions ps
                    WHERE ps.organisation_id = payment_decisions.organisation_id
                )
            );

        CREATE POLICY pd_admin_insert_policy ON payment_decisions
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        -- payment_receipts
        ALTER TABLE payment_receipts ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payment_receipts FORCE ROW LEVEL SECURITY;

        CREATE POLICY pr_select_policy ON payment_receipts
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            JOIN agent_profiles ap
                              ON ap.organisation_id = mp.organisation_id
                             AND ap.id = mp.assigned_agent_id
                            WHERE mp.organisation_id = payment_receipts.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = payment_receipts.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY pr_admin_insert_policy ON payment_receipts
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        CREATE POLICY pr_admin_update_policy ON payment_receipts
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        -- payment_reversals
        ALTER TABLE payment_reversals ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payment_reversals FORCE ROW LEVEL SECURITY;

        CREATE POLICY prev_select_policy ON payment_reversals
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND approved_payment_id IN (
                    SELECT ap.id
                    FROM approved_payments ap
                    WHERE ap.organisation_id = payment_reversals.organisation_id
                )
            );

        CREATE POLICY prev_admin_insert_policy ON payment_reversals
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        -- member_notifications
        ALTER TABLE member_notifications ENABLE ROW LEVEL SECURITY;
        ALTER TABLE member_notifications FORCE ROW LEVEL SECURITY;

        CREATE POLICY mn_select_policy ON member_notifications
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = member_notifications.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY mn_insert_policy ON member_notifications
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        CREATE POLICY mn_update_policy ON member_notifications
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = member_notifications.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = member_notifications.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        -- Allow MEMBER to update own safe self-service fields on member_profiles (Phase 6)
        DROP POLICY IF EXISTS member_profiles_update_policy ON member_profiles;
        CREATE POLICY member_profiles_update_policy ON member_profiles
            FOR UPDATE
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                    AND (
                        current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                        OR (
                            current_setting('app.current_role', true) = 'MEMBER'
                            AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                    AND (user_id IS NULL OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
                )
            )
            WITH CHECK (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                    AND (
                        current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                        OR (
                            current_setting('app.current_role', true) = 'MEMBER'
                            AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
            );
        """
    )


def downgrade() -> None:
    for policy, table in (
        ("mn_update_policy", "member_notifications"),
        ("mn_insert_policy", "member_notifications"),
        ("mn_select_policy", "member_notifications"),
        ("prev_admin_insert_policy", "payment_reversals"),
        ("prev_select_policy", "payment_reversals"),
        ("pr_admin_update_policy", "payment_receipts"),
        ("pr_admin_insert_policy", "payment_receipts"),
        ("pr_select_policy", "payment_receipts"),
        ("pd_admin_insert_policy", "payment_decisions"),
        ("pd_select_policy", "payment_decisions"),
        ("apa_admin_update_policy", "approved_payment_allocations"),
        ("apa_admin_write_policy", "approved_payment_allocations"),
        ("apa_select_policy", "approved_payment_allocations"),
        ("ap_admin_update_policy", "approved_payments"),
        ("ap_admin_write_policy", "approved_payments"),
        ("ap_select_policy", "approved_payments"),
        ("orc_admin_policy", "organisation_receipt_counters"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

    for table in (
        "member_notifications",
        "payment_reversals",
        "payment_receipts",
        "payment_decisions",
        "approved_payment_allocations",
        "approved_payments",
        "organisation_receipt_counters",
    ):
        op.execute(f"ALTER TABLE IF EXISTS {table} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("member_notifications")
    op.drop_table("payment_reversals")
    op.drop_table("payment_receipts")
    op.drop_table("payment_decisions")
    op.drop_table("approved_payment_allocations")
    op.drop_table("approved_payments")
    op.drop_table("organisation_receipt_counters")

    op.execute("DROP TYPE IF EXISTS receipt_status_enum;")
    op.execute("DROP TYPE IF EXISTS payment_decision_type_enum;")
