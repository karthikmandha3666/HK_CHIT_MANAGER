"""Add Phase 7 cash handovers, discrepancy history, bank reconciliations, and RLS.

Revision ID: 0006_reconciliation_reports
Revises: 0005_approvals_receipts
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_reconciliation_reports"
down_revision: str | Sequence[str] | None = "0005_approvals_receipts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'cash_handover_status_enum') THEN
                CREATE TYPE cash_handover_status_enum AS ENUM ('SUBMITTED', 'VERIFIED', 'DISCREPANCY', 'REJECTED');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'handover_mode_enum') THEN
                CREATE TYPE handover_mode_enum AS ENUM ('OFFICE_CASH', 'BANK_DEPOSIT');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'discrepancy_type_enum') THEN
                CREATE TYPE discrepancy_type_enum AS ENUM ('SHORTAGE', 'EXCESS', 'MISMATCH');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'discrepancy_status_enum') THEN
                CREATE TYPE discrepancy_status_enum AS ENUM ('OPEN', 'ADJUSTED', 'RESOLVED');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'settlement_status_enum') THEN
                CREATE TYPE settlement_status_enum AS ENUM ('SETTLED', 'DISPUTED');
            END IF;
        END $$;
        """
    )

    op.create_table(
        "agent_cash_handovers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("handover_reference", sa.String(40), nullable=False),
        sa.Column(
            "handover_mode",
            postgresql.ENUM("OFFICE_CASH", "BANK_DEPOSIT", name="handover_mode_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("handover_date", sa.Date(), nullable=False),
        sa.Column("expected_total_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("reported_total_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("verified_total_inr", sa.Numeric(14, 2), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "SUBMITTED",
                "VERIFIED",
                "DISCREPANCY",
                "REJECTED",
                name="cash_handover_status_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "submitted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "verified_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_notes", sa.String(500), nullable=True),
        sa.Column("verification_remarks", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organisation_id", "id", name="uq_ach_org_id_id"),
        sa.UniqueConstraint("organisation_id", "handover_reference", name="uq_ach_org_ref"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_ach_org_agent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_ach_org_branch",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("expected_total_inr > 0", name="ck_ach_expected_positive"),
        sa.CheckConstraint("reported_total_inr > 0", name="ck_ach_reported_positive"),
    )
    op.create_index("ix_agent_cash_handovers_org", "agent_cash_handovers", ["organisation_id"])
    op.create_index("ix_agent_cash_handovers_agent", "agent_cash_handovers", ["agent_id"])
    op.create_index("ix_agent_cash_handovers_date", "agent_cash_handovers", ["handover_date"])
    op.create_index("ix_agent_cash_handovers_status", "agent_cash_handovers", ["status"])

    op.create_table(
        "cash_handover_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cash_handover_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_submission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["organisation_id", "cash_handover_id"],
            ["agent_cash_handovers.organisation_id", "agent_cash_handovers.id"],
            name="fk_chi_org_handover",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_chi_org_submission",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount_inr > 0", name="ck_chi_amount_positive"),
    )
    op.create_index("ix_cash_handover_items_org", "cash_handover_items", ["organisation_id"])
    op.create_index("ix_cash_handover_items_handover", "cash_handover_items", ["cash_handover_id"])
    op.create_index("ix_cash_handover_items_sub", "cash_handover_items", ["payment_submission_id"])
    op.create_index(
        "uq_chi_active_submission",
        "cash_handover_items",
        ["payment_submission_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )

    op.create_table(
        "cash_discrepancies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cash_handover_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("discrepancy_reference", sa.String(40), nullable=False),
        sa.Column("expected_amount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("actual_amount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("variance_amount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "discrepancy_type",
            postgresql.ENUM("SHORTAGE", "EXCESS", "MISMATCH", name="discrepancy_type_enum", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM("OPEN", "ADJUSTED", "RESOLVED", name="discrepancy_status_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("resolution_notes", sa.String(500), nullable=True),
        sa.Column(
            "recorded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "resolved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organisation_id", "id", name="uq_cd_org_id_id"),
        sa.UniqueConstraint("organisation_id", "discrepancy_reference", name="uq_cd_org_ref"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "cash_handover_id"],
            ["agent_cash_handovers.organisation_id", "agent_cash_handovers.id"],
            name="fk_cd_org_handover",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_cd_org_agent",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_cash_discrepancies_org", "cash_discrepancies", ["organisation_id"])
    op.create_index("ix_cash_discrepancies_handover", "cash_discrepancies", ["cash_handover_id"])
    op.create_index("ix_cash_discrepancies_agent", "cash_discrepancies", ["agent_id"])
    op.create_index("ix_cash_discrepancies_status", "cash_discrepancies", ["status"])

    op.create_table(
        "cash_discrepancy_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cash_discrepancy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column(
            "previous_status",
            postgresql.ENUM("OPEN", "ADJUSTED", "RESOLVED", name="discrepancy_status_enum", create_type=False),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            postgresql.ENUM("OPEN", "ADJUSTED", "RESOLVED", name="discrepancy_status_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("notes", sa.String(500), nullable=False),
        sa.Column(
            "acted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["organisation_id", "cash_discrepancy_id"],
            ["cash_discrepancies.organisation_id", "cash_discrepancies.id"],
            name="fk_cdh_org_discrepancy",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_cash_discrepancy_history_org", "cash_discrepancy_history", ["organisation_id"])
    op.create_index("ix_cash_discrepancy_history_disc", "cash_discrepancy_history", ["cash_discrepancy_id"])

    op.create_table(
        "bank_reconciliations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("approved_payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reconciliation_reference", sa.String(40), nullable=False),
        sa.Column("bank_statement_ref", sa.String(120), nullable=False),
        sa.Column("bank_account_label", sa.String(120), nullable=True),
        sa.Column("settled_amount_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("settled_date", sa.Date(), nullable=False),
        sa.Column(
            "settlement_status",
            postgresql.ENUM("SETTLED", "DISPUTED", name="settlement_status_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("remarks", sa.String(500), nullable=True),
        sa.Column(
            "reconciled_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("approved_payment_id", name="uq_br_approved_payment"),
        sa.UniqueConstraint("organisation_id", "reconciliation_reference", name="uq_br_org_ref"),
        sa.UniqueConstraint("organisation_id", "bank_statement_ref", name="uq_br_org_stmt_ref"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_br_org_approved_payment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_br_org_branch",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("settled_amount_inr > 0", name="ck_br_settled_positive"),
    )
    op.create_index("ix_bank_reconciliations_org", "bank_reconciliations", ["organisation_id"])
    op.create_index("ix_bank_reconciliations_date", "bank_reconciliations", ["settled_date"])

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT SELECT, INSERT, UPDATE ON
                    agent_cash_handovers,
                    cash_handover_items,
                    cash_discrepancies,
                    bank_reconciliations
                TO hk_app;
                GRANT SELECT, INSERT ON cash_discrepancy_history TO hk_app;
                REVOKE DELETE ON
                    agent_cash_handovers,
                    cash_handover_items,
                    cash_discrepancies,
                    cash_discrepancy_history,
                    bank_reconciliations
                FROM hk_app;
                REVOKE UPDATE ON cash_discrepancy_history FROM hk_app;
            END IF;
        END $$;

        ALTER TABLE agent_cash_handovers ENABLE ROW LEVEL SECURITY;
        ALTER TABLE agent_cash_handovers FORCE ROW LEVEL SECURITY;
        CREATE POLICY ach_select_policy ON agent_cash_handovers
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                        AND agent_id IN (
                            SELECT ap.id FROM agent_profiles ap
                            WHERE ap.organisation_id = agent_cash_handovers.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        CREATE POLICY ach_insert_policy ON agent_cash_handovers
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND status = 'SUBMITTED'
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                        AND agent_id IN (
                            SELECT ap.id FROM agent_profiles ap
                            WHERE ap.organisation_id = agent_cash_handovers.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        CREATE POLICY ach_admin_update_policy ON agent_cash_handovers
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

        ALTER TABLE cash_handover_items ENABLE ROW LEVEL SECURITY;
        ALTER TABLE cash_handover_items FORCE ROW LEVEL SECURITY;
        CREATE POLICY chi_select_policy ON cash_handover_items
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND cash_handover_id IN (
                    SELECT ach.id FROM agent_cash_handovers ach
                    WHERE ach.organisation_id = cash_handover_items.organisation_id
                )
            );
        CREATE POLICY chi_insert_policy ON cash_handover_items
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND cash_handover_id IN (
                    SELECT ach.id FROM agent_cash_handovers ach
                    WHERE ach.organisation_id = cash_handover_items.organisation_id
                )
            );
        CREATE POLICY chi_admin_update_policy ON cash_handover_items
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

        ALTER TABLE cash_discrepancies ENABLE ROW LEVEL SECURITY;
        ALTER TABLE cash_discrepancies FORCE ROW LEVEL SECURITY;
        CREATE POLICY cd_select_policy ON cash_discrepancies
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                        AND agent_id IN (
                            SELECT ap.id FROM agent_profiles ap
                            WHERE ap.organisation_id = cash_discrepancies.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        CREATE POLICY cd_admin_write_policy ON cash_discrepancies
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );
        CREATE POLICY cd_admin_update_policy ON cash_discrepancies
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

        ALTER TABLE cash_discrepancy_history ENABLE ROW LEVEL SECURITY;
        ALTER TABLE cash_discrepancy_history FORCE ROW LEVEL SECURITY;
        CREATE POLICY cdh_select_policy ON cash_discrepancy_history
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND cash_discrepancy_id IN (
                    SELECT cd.id FROM cash_discrepancies cd
                    WHERE cd.organisation_id = cash_discrepancy_history.organisation_id
                )
            );
        CREATE POLICY cdh_admin_insert_policy ON cash_discrepancy_history
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        ALTER TABLE bank_reconciliations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE bank_reconciliations FORCE ROW LEVEL SECURITY;
        CREATE POLICY br_admin_select_policy ON bank_reconciliations
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );
        CREATE POLICY br_admin_write_policy ON bank_reconciliations
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );
        CREATE POLICY br_admin_update_policy ON bank_reconciliations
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
        """
    )


def downgrade() -> None:
    for policy, table in (
        ("br_admin_update_policy", "bank_reconciliations"),
        ("br_admin_write_policy", "bank_reconciliations"),
        ("br_admin_select_policy", "bank_reconciliations"),
        ("cdh_admin_insert_policy", "cash_discrepancy_history"),
        ("cdh_select_policy", "cash_discrepancy_history"),
        ("cd_admin_update_policy", "cash_discrepancies"),
        ("cd_admin_write_policy", "cash_discrepancies"),
        ("cd_select_policy", "cash_discrepancies"),
        ("chi_admin_update_policy", "cash_handover_items"),
        ("chi_insert_policy", "cash_handover_items"),
        ("chi_select_policy", "cash_handover_items"),
        ("ach_admin_update_policy", "agent_cash_handovers"),
        ("ach_insert_policy", "agent_cash_handovers"),
        ("ach_select_policy", "agent_cash_handovers"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

    for table in (
        "bank_reconciliations",
        "cash_discrepancy_history",
        "cash_discrepancies",
        "cash_handover_items",
        "agent_cash_handovers",
    ):
        op.execute(f"ALTER TABLE IF EXISTS {table} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("bank_reconciliations")
    op.drop_table("cash_discrepancy_history")
    op.drop_table("cash_discrepancies")
    op.drop_table("cash_handover_items")
    op.drop_table("agent_cash_handovers")

    op.execute("DROP TYPE IF EXISTS settlement_status_enum;")
    op.execute("DROP TYPE IF EXISTS discrepancy_status_enum;")
    op.execute("DROP TYPE IF EXISTS discrepancy_type_enum;")
    op.execute("DROP TYPE IF EXISTS handover_mode_enum;")
    op.execute("DROP TYPE IF EXISTS cash_handover_status_enum;")
