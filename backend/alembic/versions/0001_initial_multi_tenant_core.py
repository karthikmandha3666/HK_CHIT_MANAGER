"""Initial multi-tenant core schema, constraints, audit immutability, and RLS policies.

Revision ID: 0001_initial_core
Revises: None
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_core"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Core tables
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("mobile_number", sa.String(length=20), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=True),
        sa.Column(
            "is_platform_super_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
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
    )
    op.create_index("ix_users_mobile_number", "users", ["mobile_number"], unique=True)

    op.create_table(
        "organisations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING_APPROVAL",
                "ACTIVE",
                "REJECTED",
                "DISABLED",
                name="organisation_status_enum",
            ),
            nullable=False,
            server_default="PENDING_APPROVAL",
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("disabled_reason", sa.Text(), nullable=True),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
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
    )
    op.create_index("ix_organisations_slug", "organisations", ["slug"], unique=True)
    op.create_index("ix_organisations_status", "organisations", ["status"], unique=False)
    op.create_index(
        "ix_organisations_created_by_user_id",
        "organisations",
        ["created_by_user_id"],
        unique=False,
    )

    op.create_table(
        "organisation_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "role",
            sa.Enum(
                "COMPANY_ADMIN",
                "COLLECTION_AGENT",
                "MEMBER",
                name="organisation_role_enum",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "INVITED",
                "SUSPENDED",
                "REMOVED",
                name="membership_status_enum",
            ),
            nullable=False,
            server_default="ACTIVE",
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
        sa.UniqueConstraint("organisation_id", "user_id", name="uq_organisation_users_org_user"),
        sa.UniqueConstraint("organisation_id", "id", name="uq_organisation_users_org_id_id"),
    )
    op.create_index(
        "ix_organisation_users_organisation_id",
        "organisation_users",
        ["organisation_id"],
        unique=False,
    )
    op.create_index("ix_organisation_users_user_id", "organisation_users", ["user_id"], unique=False)
    op.create_index("ix_organisation_users_status", "organisation_users", ["status"], unique=False)

    op.create_table(
        "company_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("legal_name", sa.String(length=220), nullable=False),
        sa.Column("registration_number", sa.String(length=100), nullable=True),
        sa.Column("pan_or_tax_id", sa.String(length=50), nullable=True),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column("contact_phone", sa.String(length=20), nullable=False),
        sa.Column("address_line1", sa.String(length=255), nullable=False),
        sa.Column("address_line2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("pincode", sa.String(length=10), nullable=False),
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
    )
    op.create_index(
        "ix_company_profiles_organisation_id",
        "company_profiles",
        ["organisation_id"],
        unique=True,
    )

    op.create_table(
        "organisation_branches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("pincode", sa.String(length=10), nullable=True),
        sa.Column(
            "is_head_office",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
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
        sa.UniqueConstraint("organisation_id", "code", name="uq_organisation_branches_org_code"),
        sa.UniqueConstraint("organisation_id", "id", name="uq_organisation_branches_org_id_id"),
    )
    op.create_index(
        "ix_organisation_branches_organisation_id",
        "organisation_branches",
        ["organisation_id"],
        unique=False,
    )

    op.create_table(
        "company_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("invited_mobile_number", sa.String(length=20), nullable=False),
        sa.Column(
            "role",
            postgresql.ENUM(
                "COMPANY_ADMIN",
                "COLLECTION_AGENT",
                "MEMBER",
                name="organisation_role_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "ACCEPTED",
                "EXPIRED",
                "REVOKED",
                name="invitation_status_enum",
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column(
            "invited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "accepted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("token_hash", name="uq_company_invitations_token_hash"),
    )
    op.create_index(
        "ix_company_invitations_organisation_id",
        "company_invitations",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        "ix_company_invitations_invited_mobile_number",
        "company_invitations",
        ["invited_mobile_number"],
        unique=False,
    )
    op.create_index(
        "ix_company_invitations_status",
        "company_invitations",
        ["status"],
        unique=False,
    )

    op.create_table(
        "otp_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("mobile_number", sa.String(length=20), nullable=False),
        sa.Column("otp_hash", sa.String(length=128), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False, server_default="LOGIN"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("request_ip", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_otp_challenges_mobile_number",
        "otp_challenges",
        ["mobile_number"],
        unique=False,
    )
    op.create_index("ix_otp_challenges_created_at", "otp_challenges", ["created_at"], unique=False)

    op.create_table(
        "user_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column(
            "active_organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"], unique=False)
    op.create_index("ix_user_sessions_token_hash", "user_sessions", ["token_hash"], unique=True)

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("actor_role", sa.String(length=50), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=True),
        sa.Column("resource_id", sa.String(length=80), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_audit_logs_organisation_id", "audit_logs", ["organisation_id"], unique=False)
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"], unique=False)
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"], unique=False)
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)

    # 2. Audit log immutability trigger (no silent edits or deletions)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only; % is prohibited', TG_OP;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_log_mutation();
        """
    )

    # 3. Grant least-privilege permissions to non-superuser application role hk_app (if present)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT USAGE ON SCHEMA public TO hk_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO hk_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO hk_app;
                REVOKE UPDATE, DELETE ON audit_logs FROM hk_app;
            END IF;
        END $$;
        """
    )

    # 4. PostgreSQL Row-Level Security (RLS) on tenant-scoped tables
    op.execute(
        """
        -- Helper expression patterns use NULLIF(current_setting(..., true), '')::uuid
        -- so empty session values evaluate cleanly to NULL rather than throwing cast errors.

        ALTER TABLE organisations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE organisations FORCE ROW LEVEL SECURITY;

        CREATE POLICY organisations_select_policy ON organisations
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'platform_onboarding'
                OR (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) IN ('user_self', 'auth')
                    AND (
                        created_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        OR id IN (
                            SELECT ou.organisation_id
                            FROM organisation_users ou
                            WHERE ou.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                        OR id IN (
                            SELECT ci.organisation_id
                            FROM company_invitations ci
                            WHERE ci.invited_mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                        )
                    )
                )
            );

        CREATE POLICY organisations_insert_policy ON organisations
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'user_self'
                AND created_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );

        CREATE POLICY organisations_update_policy ON organisations
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'platform_onboarding'
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'platform_onboarding'
            );

        -- organisation_users (no subquery back to organisations to avoid RLS recursion)
        ALTER TABLE organisation_users ENABLE ROW LEVEL SECURITY;
        ALTER TABLE organisation_users FORCE ROW LEVEL SECURITY;

        CREATE POLICY organisation_users_select_policy ON organisation_users
            FOR SELECT
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) IN ('user_self', 'auth')
                    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
            );

        CREATE POLICY organisation_users_insert_policy ON organisation_users
            FOR INSERT
            WITH CHECK (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
            );

        CREATE POLICY organisation_users_update_policy ON organisation_users
            FOR UPDATE
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
            )
            WITH CHECK (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
            );

        -- company_profiles
        ALTER TABLE company_profiles ENABLE ROW LEVEL SECURITY;
        ALTER TABLE company_profiles FORCE ROW LEVEL SECURITY;

        CREATE POLICY company_profiles_select_policy ON company_profiles
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'platform_onboarding'
                OR (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND EXISTS (
                        SELECT 1 FROM organisations o
                        WHERE o.id = company_profiles.organisation_id
                          AND o.created_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                    )
                )
            );

        CREATE POLICY company_profiles_insert_policy ON company_profiles
            FOR INSERT
            WITH CHECK (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND EXISTS (
                        SELECT 1 FROM organisations o
                        WHERE o.id = company_profiles.organisation_id
                          AND o.created_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                    )
                )
            );

        CREATE POLICY company_profiles_update_policy ON company_profiles
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        -- organisation_branches (strictly tenant-isolated; NO platform_onboarding access)
        ALTER TABLE organisation_branches ENABLE ROW LEVEL SECURITY;
        ALTER TABLE organisation_branches FORCE ROW LEVEL SECURITY;

        CREATE POLICY organisation_branches_select_policy ON organisation_branches
            FOR SELECT
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        CREATE POLICY organisation_branches_insert_policy ON organisation_branches
            FOR INSERT
            WITH CHECK (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND EXISTS (
                        SELECT 1 FROM organisations o
                        WHERE o.id = organisation_branches.organisation_id
                          AND o.created_by_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                    )
                )
            );

        CREATE POLICY organisation_branches_update_policy ON organisation_branches
            FOR UPDATE
            USING (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        -- company_invitations (strictly tenant + matching invited mobile; NO platform_onboarding access)
        ALTER TABLE company_invitations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE company_invitations FORCE ROW LEVEL SECURITY;

        CREATE POLICY company_invitations_select_policy ON company_invitations
            FOR SELECT
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND invited_mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                )
            );

        CREATE POLICY company_invitations_insert_policy ON company_invitations
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
            );

        CREATE POLICY company_invitations_update_policy ON company_invitations
            FOR UPDATE
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND invited_mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                )
            )
            WITH CHECK (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND invited_mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                )
            );

        -- audit_logs
        ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;

        CREATE POLICY audit_logs_insert_policy ON audit_logs
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) IN ('auth', 'user_self', 'tenant', 'platform_onboarding')
            );

        CREATE POLICY audit_logs_select_policy ON audit_logs
            FOR SELECT
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR current_setting('app.current_scope', true) = 'platform_onboarding'
            );

        CREATE POLICY audit_logs_update_policy ON audit_logs
            FOR UPDATE
            USING (current_setting('app.current_scope', true) = 'platform_onboarding');
        """
    )


def downgrade() -> None:
    for policy, table in (
        ("audit_logs_update_policy", "audit_logs"),
        ("audit_logs_select_policy", "audit_logs"),
        ("audit_logs_insert_policy", "audit_logs"),
        ("company_invitations_update_policy", "company_invitations"),
        ("company_invitations_insert_policy", "company_invitations"),
        ("company_invitations_select_policy", "company_invitations"),
        ("organisation_branches_update_policy", "organisation_branches"),
        ("organisation_branches_insert_policy", "organisation_branches"),
        ("organisation_branches_select_policy", "organisation_branches"),
        ("company_profiles_update_policy", "company_profiles"),
        ("company_profiles_insert_policy", "company_profiles"),
        ("company_profiles_select_policy", "company_profiles"),
        ("organisation_users_update_policy", "organisation_users"),
        ("organisation_users_insert_policy", "organisation_users"),
        ("organisation_users_select_policy", "organisation_users"),
        ("organisations_update_policy", "organisations"),
        ("organisations_insert_policy", "organisations"),
        ("organisations_select_policy", "organisations"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

    for table in (
        "audit_logs",
        "company_invitations",
        "organisation_branches",
        "company_profiles",
        "organisation_users",
        "organisations",
    ):
        op.execute(f"ALTER TABLE IF EXISTS {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation();")

    op.drop_table("audit_logs")
    op.drop_table("user_sessions")
    op.drop_table("otp_challenges")
    op.drop_table("company_invitations")
    op.drop_table("organisation_branches")
    op.drop_table("company_profiles")
    op.drop_table("organisation_users")
    op.drop_table("organisations")
    op.drop_table("users")

    op.execute("DROP TYPE IF EXISTS invitation_status_enum;")
    op.execute("DROP TYPE IF EXISTS membership_status_enum;")
    op.execute("DROP TYPE IF EXISTS organisation_role_enum;")
    op.execute("DROP TYPE IF EXISTS organisation_status_enum;")
