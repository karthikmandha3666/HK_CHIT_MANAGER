"""Add Phase 4 payment_submissions, payment_submission_allocations, payment_proof_files, and RLS.

Revision ID: 0004_payment_submissions
Revises: 0003_chit_schemes
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_payment_submissions"
down_revision: str | Sequence[str] | None = "0003_chit_schemes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE due_status_enum ADD VALUE IF NOT EXISTS 'DUE';")
    op.execute("ALTER TYPE due_status_enum ADD VALUE IF NOT EXISTS 'PARTIALLY_PAID';")
    op.execute("ALTER TYPE due_status_enum ADD VALUE IF NOT EXISTS 'APPROVED';")

    op.create_unique_constraint(
        "uq_subscription_dues_org_id_id",
        "subscription_dues",
        ["organisation_id", "id"],
    )

    op.create_table(
        "payment_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("collected_by_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "submitted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "submitted_by_role",
            sa.Enum("MEMBER", "COLLECTION_AGENT", name="submitted_by_role_enum"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("submission_reference", sa.String(length=40), nullable=False),
        sa.Column(
            "payment_mode",
            sa.Enum("UPI", "BANK_TRANSFER", "CASH", name="payment_mode_enum"),
            nullable=False,
        ),
        sa.Column("amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("external_transaction_ref", sa.String(length=120), nullable=True),
        sa.Column("bank_name", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "SUBMITTED",
                "UNDER_VERIFICATION",
                "APPROVED",
                "REJECTED",
                "REVERSED",
                name="submission_status_enum",
            ),
            nullable=False,
            server_default="SUBMITTED",
        ),
        sa.Column(
            "provisional_ack_issued",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("provisional_ack_number", sa.String(length=40), nullable=True),
        sa.Column(
            "is_proof_required",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("verification_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "verification_started_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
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
        sa.UniqueConstraint("organisation_id", "id", name="uq_payment_submissions_org_id_id"),
        sa.UniqueConstraint(
            "organisation_id",
            "submission_reference",
            name="uq_payment_submissions_org_ref",
        ),
        sa.UniqueConstraint(
            "organisation_id",
            "submitted_by_user_id",
            "idempotency_key",
            name="uq_payment_submissions_idempotency",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_payment_submissions_org_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "collected_by_agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_payment_submissions_org_agent",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount_inr > 0", name="ck_payment_submissions_amount_positive"),
        sa.CheckConstraint(
            "payment_mode = 'CASH' OR "
            "(external_transaction_ref IS NOT NULL AND length(trim(external_transaction_ref)) >= 4)",
            name="ck_payment_submissions_ext_ref_required",
        ),
        sa.CheckConstraint(
            "payment_mode <> 'CASH' OR submitted_by_role = 'COLLECTION_AGENT'",
            name="ck_payment_submissions_cash_agent_only",
        ),
    )
    op.create_index(
        "uq_payment_submissions_active_ext_ref",
        "payment_submissions",
        ["organisation_id", "payment_mode", sa.text("lower(external_transaction_ref)")],
        unique=True,
        postgresql_where=sa.text(
            "external_transaction_ref IS NOT NULL AND status NOT IN ('REJECTED', 'REVERSED')"
        ),
    )
    op.create_index(
        "uq_payment_submissions_org_prov_ack",
        "payment_submissions",
        ["organisation_id", "provisional_ack_number"],
        unique=True,
        postgresql_where=sa.text("provisional_ack_number IS NOT NULL"),
    )
    op.create_index("ix_payment_submissions_organisation_id", "payment_submissions", ["organisation_id"])
    op.create_index("ix_payment_submissions_member_id", "payment_submissions", ["member_id"])
    op.create_index(
        "ix_payment_submissions_collected_by_agent_id",
        "payment_submissions",
        ["collected_by_agent_id"],
    )
    op.create_index(
        "ix_payment_submissions_submitted_by_user_id",
        "payment_submissions",
        ["submitted_by_user_id"],
    )
    op.create_index("ix_payment_submissions_payment_mode", "payment_submissions", ["payment_mode"])
    op.create_index(
        "ix_payment_submissions_transaction_date", "payment_submissions", ["transaction_date"]
    )
    op.create_index("ix_payment_submissions_status", "payment_submissions", ["status"])

    op.create_table(
        "payment_submission_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payment_submission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_due_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allocated_amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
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
        sa.UniqueConstraint(
            "payment_submission_id",
            "subscription_due_id",
            name="uq_psa_submission_due",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_psa_org_submission",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "subscription_due_id"],
            ["subscription_dues.organisation_id", "subscription_dues.id"],
            name="fk_psa_org_due",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_psa_org_scheme",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("allocated_amount_inr > 0", name="ck_psa_amount_positive"),
    )
    op.create_index(
        "ix_payment_submission_allocations_organisation_id",
        "payment_submission_allocations",
        ["organisation_id"],
    )
    op.create_index(
        "ix_payment_submission_allocations_payment_submission_id",
        "payment_submission_allocations",
        ["payment_submission_id"],
    )
    op.create_index(
        "ix_payment_submission_allocations_subscription_due_id",
        "payment_submission_allocations",
        ["subscription_due_id"],
    )
    op.create_index(
        "ix_payment_submission_allocations_scheme_id",
        "payment_submission_allocations",
        ["scheme_id"],
    )

    op.create_table(
        "payment_proof_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payment_submission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hex", sa.String(length=64), nullable=False),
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
        sa.UniqueConstraint("storage_key", name="uq_payment_proof_files_storage_key"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_ppf_org_submission",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ppf_org_member",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("size_bytes > 0 AND size_bytes <= 5242880", name="ck_ppf_size_bounds"),
    )
    op.create_index(
        "ix_payment_proof_files_organisation_id", "payment_proof_files", ["organisation_id"]
    )
    op.create_index(
        "ix_payment_proof_files_payment_submission_id",
        "payment_proof_files",
        ["payment_submission_id"],
    )
    op.create_index("ix_payment_proof_files_member_id", "payment_proof_files", ["member_id"])

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    payment_submissions,
                    payment_submission_allocations,
                    payment_proof_files
                TO hk_app;
            END IF;
        END
        $$;

        -- 1. payment_submissions
        ALTER TABLE payment_submissions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payment_submissions FORCE ROW LEVEL SECURITY;

        CREATE POLICY payment_submissions_select_policy ON payment_submissions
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
                            WHERE mp.organisation_id = payment_submissions.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = payment_submissions.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY payment_submissions_insert_policy ON payment_submissions
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND status = 'SUBMITTED'
                AND (
                    (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND submitted_by_role = 'MEMBER'
                        AND submitted_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        AND payment_mode IN ('UPI', 'BANK_TRANSFER')
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = payment_submissions.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                        AND submitted_by_role = 'COLLECTION_AGENT'
                        AND submitted_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            JOIN agent_profiles ap
                              ON ap.organisation_id = mp.organisation_id
                             AND ap.id = mp.assigned_agent_id
                            WHERE mp.organisation_id = payment_submissions.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                )
            );

        CREATE POLICY payment_submissions_admin_update_policy ON payment_submissions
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

        -- 2. payment_submission_allocations (1-way DAG via payment_submissions)
        ALTER TABLE payment_submission_allocations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payment_submission_allocations FORCE ROW LEVEL SECURITY;

        CREATE POLICY psa_select_policy ON payment_submission_allocations
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND payment_submission_id IN (
                    SELECT ps.id
                    FROM payment_submissions ps
                    WHERE ps.organisation_id = payment_submission_allocations.organisation_id
                )
            );

        CREATE POLICY psa_insert_policy ON payment_submission_allocations
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR payment_submission_id IN (
                        SELECT ps.id
                        FROM payment_submissions ps
                        WHERE ps.organisation_id = payment_submission_allocations.organisation_id
                          AND ps.submitted_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                    )
                )
            );

        CREATE POLICY psa_admin_update_policy ON payment_submission_allocations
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

        -- 3. payment_proof_files
        ALTER TABLE payment_proof_files ENABLE ROW LEVEL SECURITY;
        ALTER TABLE payment_proof_files FORCE ROW LEVEL SECURITY;

        CREATE POLICY ppf_select_policy ON payment_proof_files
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
                            WHERE mp.organisation_id = payment_proof_files.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = payment_proof_files.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY ppf_insert_policy ON payment_proof_files
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        uploaded_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        AND payment_submission_id IN (
                            SELECT ps.id
                            FROM payment_submissions ps
                            WHERE ps.organisation_id = payment_proof_files.organisation_id
                              AND ps.submitted_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );
        """
    )


def downgrade() -> None:
    for policy, table in (
        ("ppf_insert_policy", "payment_proof_files"),
        ("ppf_select_policy", "payment_proof_files"),
        ("psa_admin_update_policy", "payment_submission_allocations"),
        ("psa_insert_policy", "payment_submission_allocations"),
        ("psa_select_policy", "payment_submission_allocations"),
        ("payment_submissions_admin_update_policy", "payment_submissions"),
        ("payment_submissions_insert_policy", "payment_submissions"),
        ("payment_submissions_select_policy", "payment_submissions"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

    for table in (
        "payment_proof_files",
        "payment_submission_allocations",
        "payment_submissions",
    ):
        op.execute(f"ALTER TABLE IF EXISTS {table} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("payment_proof_files")
    op.drop_table("payment_submission_allocations")
    op.drop_table("payment_submissions")
    op.drop_constraint("uq_subscription_dues_org_id_id", "subscription_dues", type_="unique")

    op.execute("DROP TYPE IF EXISTS submission_status_enum;")
    op.execute("DROP TYPE IF EXISTS payment_mode_enum;")
    op.execute("DROP TYPE IF EXISTS submitted_by_role_enum;")
