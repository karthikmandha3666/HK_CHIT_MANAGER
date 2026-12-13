"""Add agent_profiles and member_profiles with composite FKs and PostgreSQL RLS.

Revision ID: 0002_members_and_agents
Revises: 0001_initial_core
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_members_and_agents"
down_revision: str | Sequence[str] | None = "0001_initial_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("organisation_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_code", sa.String(length=40), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("mobile_number", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("zone", sa.String(length=120), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "INACTIVE", "SUSPENDED", name="agent_status_enum"),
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
        sa.UniqueConstraint("organisation_id", "agent_code", name="uq_agent_profiles_org_code"),
        sa.UniqueConstraint(
            "organisation_id", "mobile_number", name="uq_agent_profiles_org_mobile"
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_agent_profiles_org_id_id"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_agent_profiles_org_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "organisation_user_id"],
            ["organisation_users.organisation_id", "organisation_users.id"],
            name="fk_agent_profiles_org_membership",
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_agent_profiles_organisation_id", "agent_profiles", ["organisation_id"], unique=False
    )
    op.create_index("ix_agent_profiles_user_id", "agent_profiles", ["user_id"], unique=False)
    op.create_index("ix_agent_profiles_status", "agent_profiles", ["status"], unique=False)

    op.create_table(
        "member_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("organisation_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("member_code", sa.String(length=40), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("mobile_number", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("pincode", sa.String(length=10), nullable=True),
        sa.Column("nominee_name", sa.String(length=150), nullable=True),
        sa.Column("nominee_relationship", sa.String(length=60), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "INACTIVE", "SUSPENDED", name="member_status_enum"),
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
        sa.UniqueConstraint("organisation_id", "member_code", name="uq_member_profiles_org_code"),
        sa.UniqueConstraint(
            "organisation_id", "mobile_number", name="uq_member_profiles_org_mobile"
        ),
        sa.UniqueConstraint("organisation_id", "id", name="uq_member_profiles_org_id_id"),
        sa.ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_member_profiles_org_branch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "organisation_user_id"],
            ["organisation_users.organisation_id", "organisation_users.id"],
            name="fk_member_profiles_org_membership",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id", "assigned_agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_member_profiles_org_agent",
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_member_profiles_organisation_id", "member_profiles", ["organisation_id"], unique=False
    )
    op.create_index("ix_member_profiles_user_id", "member_profiles", ["user_id"], unique=False)
    op.create_index(
        "ix_member_profiles_assigned_agent_id",
        "member_profiles",
        ["assigned_agent_id"],
        unique=False,
    )
    op.create_index("ix_member_profiles_status", "member_profiles", ["status"], unique=False)

    # Grant least-privilege table access to hk_app
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hk_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON agent_profiles, member_profiles TO hk_app;
            END IF;
        END $$;
        """
    )

    # Row-Level Security policies (one-way DAG: member_profiles -> agent_profiles, no recursion)
    op.execute(
        """
        ALTER TABLE agent_profiles ENABLE ROW LEVEL SECURITY;
        ALTER TABLE agent_profiles FORCE ROW LEVEL SECURITY;

        CREATE POLICY agent_profiles_select_policy ON agent_profiles
            FOR SELECT
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                )
            );

        CREATE POLICY agent_profiles_insert_policy ON agent_profiles
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        CREATE POLICY agent_profiles_update_policy ON agent_profiles
            FOR UPDATE
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                    AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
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
                    AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
            );

        ALTER TABLE member_profiles ENABLE ROW LEVEL SECURITY;
        ALTER TABLE member_profiles FORCE ROW LEVEL SECURITY;

        CREATE POLICY member_profiles_select_policy ON member_profiles
            FOR SELECT
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                    AND (
                        current_setting('app.current_role', true) = 'COMPANY_ADMIN'
                        OR (
                            current_setting('app.current_role', true) = 'COLLECTION_AGENT'
                            AND assigned_agent_id IN (
                                SELECT ap.id
                                FROM agent_profiles ap
                                WHERE ap.organisation_id = member_profiles.organisation_id
                                  AND ap.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                            )
                        )
                        OR (
                            current_setting('app.current_role', true) = 'MEMBER'
                            AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                        )
                    )
                )
                OR (
                    current_setting('app.current_scope', true) = 'user_self'
                    AND mobile_number = NULLIF(current_setting('app.current_user_mobile', true), '')
                )
            );

        CREATE POLICY member_profiles_insert_policy ON member_profiles
            FOR INSERT
            WITH CHECK (
                current_setting('app.current_scope', true) = 'tenant'
                AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
            );

        CREATE POLICY member_profiles_update_policy ON member_profiles
            FOR UPDATE
            USING (
                (
                    current_setting('app.current_scope', true) = 'tenant'
                    AND organisation_id = NULLIF(current_setting('app.current_organisation_id', true), '')::uuid
                    AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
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
                    AND current_setting('app.current_role', true) = 'COMPANY_ADMIN'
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
        ("member_profiles_update_policy", "member_profiles"),
        ("member_profiles_insert_policy", "member_profiles"),
        ("member_profiles_select_policy", "member_profiles"),
        ("agent_profiles_update_policy", "agent_profiles"),
        ("agent_profiles_insert_policy", "agent_profiles"),
        ("agent_profiles_select_policy", "agent_profiles"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

    op.execute("ALTER TABLE IF EXISTS member_profiles DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE IF EXISTS agent_profiles DISABLE ROW LEVEL SECURITY;")

    op.drop_table("member_profiles")
    op.drop_table("agent_profiles")

    op.execute("DROP TYPE IF EXISTS member_status_enum;")
    op.execute("DROP TYPE IF EXISTS agent_status_enum;")
