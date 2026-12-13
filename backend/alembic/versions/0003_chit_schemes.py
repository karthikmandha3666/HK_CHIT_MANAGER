"""Add Phase 3 chit schemes, versions, subscriptions, instalments, dues, and PostgreSQL RLS.

Revision ID: 0003_chit_schemes
Revises: 0002_members_and_agents
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_chit_schemes"
down_revision: str | Sequence[str] | None = "0002_members_and_agents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chit_schemes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scheme_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "ACTIVE", "CLOSED", name="scheme_status_enum"),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("current_version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closure_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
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
        sa.UniqueConstraint("organisation_id", "scheme_code", name="uq_chit_schemes_org_code"),
        sa.UniqueConstraint("organisation_id", "id", name="uq_chit_schemes_org_id_id"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_chit_schemes_org_branch",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("current_version_number >= 1", name="ck_chit_schemes_version_positive"),
    )
    op.create_index("ix_chit_schemes_organisation_id", "chit_schemes", ["organisation_id"])
    op.create_index("ix_chit_schemes_status", "chit_schemes", ["status"])

    op.create_table(
        "chit_scheme_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("change_reason", sa.String(length=500), nullable=True),
        sa.Column("chit_value_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("monthly_instalment_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("duration_months", sa.Integer(), nullable=False),
        sa.Column("subscriber_count", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("due_day_of_month", sa.Integer(), nullable=False),
        sa.Column("auction_day_of_month", sa.Integer(), nullable=True),
        sa.Column(
            "foreman_commission_percent",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="5.00",
        ),
        sa.Column(
            "admission_fee_inr",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "late_fee_percent",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "min_bid_discount_percent",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="5.00",
        ),
        sa.Column(
            "max_bid_discount_percent",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="30.00",
        ),
        sa.Column("pso_or_sanction_number", sa.String(length=100), nullable=True),
        sa.Column(
            "allow_multiple_tickets_per_member",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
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
        sa.UniqueConstraint(
            "scheme_id", "version_number", name="uq_chit_scheme_versions_scheme_ver"
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_chit_scheme_versions_org_id_id"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_chit_scheme_versions_org_scheme",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("version_number >= 1", name="ck_csv_version_positive"),
        sa.CheckConstraint("chit_value_inr > 0", name="ck_csv_chit_value_positive"),
        sa.CheckConstraint("monthly_instalment_inr > 0", name="ck_csv_instalment_positive"),
        sa.CheckConstraint("duration_months >= 2", name="ck_csv_duration_min"),
        sa.CheckConstraint("subscriber_count >= 2", name="ck_csv_subscriber_min"),
        sa.CheckConstraint("duration_months = subscriber_count", name="ck_csv_duration_eq_subscribers"),
        sa.CheckConstraint(
            "monthly_instalment_inr * subscriber_count = chit_value_inr",
            name="ck_csv_value_equation",
        ),
        sa.CheckConstraint("due_day_of_month >= 1 AND due_day_of_month <= 31", name="ck_csv_due_day"),
        sa.CheckConstraint(
            "auction_day_of_month IS NULL OR "
            "(auction_day_of_month >= 1 AND auction_day_of_month <= 31)",
            name="ck_csv_auction_day",
        ),
        sa.CheckConstraint(
            "foreman_commission_percent >= 0 AND foreman_commission_percent <= 7.00",
            name="ck_csv_foreman_commission",
        ),
        sa.CheckConstraint("admission_fee_inr >= 0", name="ck_csv_admission_fee"),
        sa.CheckConstraint(
            "late_fee_percent >= 0 AND late_fee_percent <= 24.00",
            name="ck_csv_late_fee",
        ),
        sa.CheckConstraint(
            "min_bid_discount_percent >= 0 AND max_bid_discount_percent <= 40.00 "
            "AND min_bid_discount_percent <= max_bid_discount_percent",
            name="ck_csv_bid_discount_range",
        ),
    )
    op.create_index(
        "ix_chit_scheme_versions_organisation_id", "chit_scheme_versions", ["organisation_id"]
    )
    op.create_index("ix_chit_scheme_versions_scheme_id", "chit_scheme_versions", ["scheme_id"])

    op.create_table(
        "scheme_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "WITHDRAWN", "COMPLETED", name="subscription_status_enum"),
            nullable=False,
            server_default="ACTIVE",
        ),
        sa.Column(
            "enrolled_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "enrolled_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.String(length=500), nullable=True),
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
        sa.UniqueConstraint("organisation_id", "id", name="uq_scheme_subscriptions_org_id_id"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_scheme_subscriptions_org_scheme",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_scheme_subscriptions_org_member",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("ticket_number >= 1", name="ck_scheme_subscriptions_ticket_positive"),
    )
    op.create_index(
        "uq_scheme_subscriptions_active_ticket",
        "scheme_subscriptions",
        ["scheme_id", "ticket_number"],
        unique=True,
        postgresql_where=sa.text("status <> 'WITHDRAWN'"),
    )
    op.create_index(
        "ix_scheme_subscriptions_organisation_id", "scheme_subscriptions", ["organisation_id"]
    )
    op.create_index("ix_scheme_subscriptions_scheme_id", "scheme_subscriptions", ["scheme_id"])
    op.create_index("ix_scheme_subscriptions_member_id", "scheme_subscriptions", ["member_id"])
    op.create_index("ix_scheme_subscriptions_status", "scheme_subscriptions", ["status"])

    op.create_table(
        "scheme_instalments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheme_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instalment_number", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("scheduled_amount_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum("UPCOMING", "DUE", "COMPLETED", name="instalment_status_enum"),
            nullable=False,
            server_default="UPCOMING",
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
        sa.UniqueConstraint(
            "scheme_id", "instalment_number", name="uq_scheme_instalments_scheme_num"
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_scheme_instalments_org_id_id"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_scheme_instalments_org_scheme",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_version_id"],
            ["chit_scheme_versions.organisation_id", "chit_scheme_versions.id"],
            name="fk_scheme_instalments_org_version",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("instalment_number >= 1", name="ck_scheme_instalments_num_positive"),
        sa.CheckConstraint(
            "scheduled_amount_inr > 0", name="ck_scheme_instalments_amount_positive"
        ),
    )
    op.create_index(
        "ix_scheme_instalments_organisation_id", "scheme_instalments", ["organisation_id"]
    )
    op.create_index("ix_scheme_instalments_scheme_id", "scheme_instalments", ["scheme_id"])
    op.create_index("ix_scheme_instalments_due_date", "scheme_instalments", ["due_date"])
    op.create_index("ix_scheme_instalments_status", "scheme_instalments", ["status"])

    op.create_table(
        "subscription_dues",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scheme_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instalment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheme_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instalment_number", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount_due_inr", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "WAIVED", "CANCELLED", name="due_status_enum"),
            nullable=False,
            server_default="PENDING",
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
        sa.UniqueConstraint("subscription_id", "instalment_id", name="uq_subscription_dues_sub_inst"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_subscription_dues_org_scheme",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_subscription_dues_org_subscription",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "instalment_id"],
            ["scheme_instalments.organisation_id", "scheme_instalments.id"],
            name="fk_subscription_dues_org_instalment",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_subscription_dues_org_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "scheme_version_id"],
            ["chit_scheme_versions.organisation_id", "chit_scheme_versions.id"],
            name="fk_subscription_dues_org_version",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("instalment_number >= 1", name="ck_subscription_dues_num_positive"),
        sa.CheckConstraint("amount_due_inr >= 0", name="ck_subscription_dues_amount_nonneg"),
    )
    op.create_index(
        "ix_subscription_dues_organisation_id", "subscription_dues", ["organisation_id"]
    )
    op.create_index("ix_subscription_dues_scheme_id", "subscription_dues", ["scheme_id"])
    op.create_index(
        "ix_subscription_dues_subscription_id", "subscription_dues", ["subscription_id"]
    )
    op.create_index("ix_subscription_dues_instalment_id", "subscription_dues", ["instalment_id"])
    op.create_index("ix_subscription_dues_member_id", "subscription_dues", ["member_id"])
    op.create_index("ix_subscription_dues_due_date", "subscription_dues", ["due_date"])
    op.create_index("ix_subscription_dues_status", "subscription_dues", ["status"])

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    chit_schemes,
                    chit_scheme_versions,
                    scheme_subscriptions,
                    scheme_instalments,
                    subscription_dues
                TO hk_app;
            END IF;
        END
        $$;

        -- 1. scheme_subscriptions (DAG root for scheme visibility)
        ALTER TABLE scheme_subscriptions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE scheme_subscriptions FORCE ROW LEVEL SECURITY;

        CREATE POLICY scheme_subscriptions_select_policy ON scheme_subscriptions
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
                            WHERE mp.organisation_id = scheme_subscriptions.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = scheme_subscriptions.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY scheme_subscriptions_write_policy ON scheme_subscriptions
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

        -- 2. subscription_dues
        ALTER TABLE subscription_dues ENABLE ROW LEVEL SECURITY;
        ALTER TABLE subscription_dues FORCE ROW LEVEL SECURITY;

        CREATE POLICY subscription_dues_select_policy ON subscription_dues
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
                            WHERE mp.organisation_id = subscription_dues.organisation_id
                              AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                    OR (
                        current_setting('app.current_role', true) = 'MEMBER'
                        AND member_id IN (
                            SELECT mp.id
                            FROM member_profiles mp
                            WHERE mp.organisation_id = subscription_dues.organisation_id
                              AND mp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
            );

        CREATE POLICY subscription_dues_write_policy ON subscription_dues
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

        -- 3. chit_schemes
        ALTER TABLE chit_schemes ENABLE ROW LEVEL SECURITY;
        ALTER TABLE chit_schemes FORCE ROW LEVEL SECURITY;

        CREATE POLICY chit_schemes_select_policy ON chit_schemes
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) IN ('COLLECTION_AGENT', 'MEMBER')
                        AND id IN (
                            SELECT ss.scheme_id
                            FROM scheme_subscriptions ss
                            WHERE ss.organisation_id = chit_schemes.organisation_id
                        )
                    )
                )
            );

        CREATE POLICY chit_schemes_write_policy ON chit_schemes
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

        -- 4. chit_scheme_versions
        ALTER TABLE chit_scheme_versions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE chit_scheme_versions FORCE ROW LEVEL SECURITY;

        CREATE POLICY chit_scheme_versions_select_policy ON chit_scheme_versions
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) IN ('COLLECTION_AGENT', 'MEMBER')
                        AND scheme_id IN (
                            SELECT ss.scheme_id
                            FROM scheme_subscriptions ss
                            WHERE ss.organisation_id = chit_scheme_versions.organisation_id
                        )
                    )
                )
            );

        CREATE POLICY chit_scheme_versions_write_policy ON chit_scheme_versions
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

        -- 5. scheme_instalments
        ALTER TABLE scheme_instalments ENABLE ROW LEVEL SECURITY;
        ALTER TABLE scheme_instalments FORCE ROW LEVEL SECURITY;

        CREATE POLICY scheme_instalments_select_policy ON scheme_instalments
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND (
                    current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                    OR (
                        current_setting('app.current_role', true) IN ('COLLECTION_AGENT', 'MEMBER')
                        AND scheme_id IN (
                            SELECT ss.scheme_id
                            FROM scheme_subscriptions ss
                            WHERE ss.organisation_id = scheme_instalments.organisation_id
                        )
                    )
                )
            );

        CREATE POLICY scheme_instalments_write_policy ON scheme_instalments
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
        """
    )


def downgrade() -> None:
    for policy, table in (
        ("scheme_instalments_write_policy", "scheme_instalments"),
        ("scheme_instalments_select_policy", "scheme_instalments"),
        ("chit_scheme_versions_write_policy", "chit_scheme_versions"),
        ("chit_scheme_versions_select_policy", "chit_scheme_versions"),
        ("chit_schemes_write_policy", "chit_schemes"),
        ("chit_schemes_select_policy", "chit_schemes"),
        ("subscription_dues_write_policy", "subscription_dues"),
        ("subscription_dues_select_policy", "subscription_dues"),
        ("scheme_subscriptions_write_policy", "scheme_subscriptions"),
        ("scheme_subscriptions_select_policy", "scheme_subscriptions"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

    for table in (
        "subscription_dues",
        "scheme_instalments",
        "scheme_subscriptions",
        "chit_scheme_versions",
        "chit_schemes",
    ):
        op.execute(f"ALTER TABLE IF EXISTS {table} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("subscription_dues")
    op.drop_table("scheme_instalments")
    op.drop_table("scheme_subscriptions")
    op.drop_table("chit_scheme_versions")
    op.drop_table("chit_schemes")

    op.execute("DROP TYPE IF EXISTS due_status_enum;")
    op.execute("DROP TYPE IF EXISTS instalment_status_enum;")
    op.execute("DROP TYPE IF EXISTS subscription_status_enum;")
    op.execute("DROP TYPE IF EXISTS scheme_status_enum;")
