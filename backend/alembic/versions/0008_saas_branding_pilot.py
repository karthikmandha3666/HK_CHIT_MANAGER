"""Add Phase 9 SaaS white-label branding, pilot plan quotas, and tighten company_profiles RLS.

Revision ID: 0008_saas_branding_pilot
Revises: 0007_auctions_and_payouts
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_saas_branding_pilot"
down_revision: str | Sequence[str] | None = "0007_auctions_and_payouts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "company_profiles", sa.Column("brand_display_name", sa.String(120), nullable=True)
    )
    op.add_column("company_profiles", sa.Column("brand_tagline", sa.String(200), nullable=True))
    op.add_column(
        "company_profiles",
        sa.Column(
            "primary_color_hex",
            sa.String(7),
            nullable=False,
            server_default="#001428",
        ),
    )
    op.add_column(
        "company_profiles",
        sa.Column(
            "secondary_color_hex",
            sa.String(7),
            nullable=False,
            server_default="#006965",
        ),
    )
    op.add_column("company_profiles", sa.Column("logo_url", sa.String(500), nullable=True))
    op.add_column(
        "company_profiles",
        sa.Column(
            "subscription_plan",
            sa.String(40),
            nullable=False,
            server_default="PILOT_FREE",
        ),
    )
    op.add_column(
        "company_profiles",
        sa.Column("pilot_max_members", sa.Integer(), nullable=False, server_default="50"),
    )
    op.add_column(
        "company_profiles",
        sa.Column("pilot_max_schemes", sa.Integer(), nullable=False, server_default="5"),
    )
    op.add_column(
        "company_profiles",
        sa.Column(
            "data_export_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )

    op.create_check_constraint(
        "ck_cp_primary_color_hex",
        "company_profiles",
        "primary_color_hex ~ '^#[0-9A-Fa-f]{6}$'",
    )
    op.create_check_constraint(
        "ck_cp_secondary_color_hex",
        "company_profiles",
        "secondary_color_hex ~ '^#[0-9A-Fa-f]{6}$'",
    )
    op.create_check_constraint(
        "ck_cp_pilot_max_members", "company_profiles", "pilot_max_members >= 1"
    )
    op.create_check_constraint(
        "ck_cp_pilot_max_schemes", "company_profiles", "pilot_max_schemes >= 1"
    )
    op.create_check_constraint(
        "ck_cp_subscription_plan",
        "company_profiles",
        "subscription_plan IN ('PILOT_FREE', 'STANDARD', 'ENTERPRISE')",
    )

    op.execute(
        """
        DROP POLICY IF EXISTS company_profiles_update_policy ON company_profiles;
        CREATE POLICY company_profiles_update_policy ON company_profiles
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
        """
    )


def downgrade() -> None:
    op.drop_constraint("ck_cp_subscription_plan", "company_profiles", type_="check")
    op.drop_constraint("ck_cp_pilot_max_schemes", "company_profiles", type_="check")
    op.drop_constraint("ck_cp_pilot_max_members", "company_profiles", type_="check")
    op.drop_constraint("ck_cp_secondary_color_hex", "company_profiles", type_="check")
    op.drop_constraint("ck_cp_primary_color_hex", "company_profiles", type_="check")

    op.drop_column("company_profiles", "data_export_enabled")
    op.drop_column("company_profiles", "pilot_max_schemes")
    op.drop_column("company_profiles", "pilot_max_members")
    op.drop_column("company_profiles", "subscription_plan")
    op.drop_column("company_profiles", "logo_url")
    op.drop_column("company_profiles", "secondary_color_hex")
    op.drop_column("company_profiles", "primary_color_hex")
    op.drop_column("company_profiles", "brand_tagline")
    op.drop_column("company_profiles", "brand_display_name")
