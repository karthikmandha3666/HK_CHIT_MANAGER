"""Security, downgrade safety, and app compatibility tests for migration 0009."""

import secrets
from datetime import date
from decimal import Decimal
from urllib.parse import urlparse

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from alembic import command
from app.db.session import set_rls_context
from app.models.directory import MemberProfile
from app.models.enums import (
    DueStatus,
    InstalmentStatus,
    MemberStatus,
    OrganisationRole,
    SchemeStatus,
    SubscriptionStatus,
)
from app.models.scheme import (
    ChitScheme,
    ChitSchemeVersion,
    SchemeInstalment,
    SchemeSubscription,
    SubscriptionDue,
)
from tests.conftest import (
    TEST_APP_URL,
    TEST_MIGRATION_URL,
    create_super_admin_session,
    login_via_otp,
    sample_company_payload,
)


def _build_role_url(base_url: str, role: str, password: str) -> str:
    parsed = urlparse(base_url)
    # Bypass PgBouncer pooler so repeated DROP/CREATE ROLE in tests never hits cached role OIDs
    host = (parsed.hostname or "127.0.0.1").replace("-pooler", "")
    port_part = f":{parsed.port}" if parsed.port else ""
    query = f"?{parsed.query}" if parsed.query else ""
    return f"postgresql+psycopg://{role}:{password}@{host}{port_part}{parsed.path}{query}"


def test_migration_0009_downgrade_safety_rls_immutability_and_scheme_delete(
    client, sms_spy, migration_engine, app_engine
) -> None:
    # Guard against accidentally running against non-test databases
    assert urlparse(TEST_MIGRATION_URL).path == "/hk_chit_manager_test"

    pw = secrets.token_urlsafe(20)
    alembic_cfg = Config("alembic.ini")
    runtime_url = _build_role_url(TEST_APP_URL, "hk_staging_runtime", pw)

    # Create temporary restricted SQL-only role inside hk_chit_manager_test
    admin_engine = create_engine(TEST_MIGRATION_URL, isolation_level="AUTOCOMMIT", future=True)
    with admin_engine.connect() as conn:
        conn.execute(text("DROP ROLE IF EXISTS hk_staging_runtime"))
        conn.execute(
            text(
                f"CREATE ROLE hk_staging_runtime WITH LOGIN NOCREATEDB NOCREATEROLE "
                f"NOBYPASSRLS NOINHERIT PASSWORD '{pw}'"
            )
        )

    runtime_engine = None
    try:
        # 1. Verify downgrade leaves pre-existing hk_app intact and revokes only 0009 grants
        command.downgrade(alembic_cfg, "0008_saas_branding_pilot")
        with admin_engine.connect() as conn:
            stg_grants_before = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.role_table_grants "
                    "WHERE grantee = 'hk_staging_runtime' AND table_schema = 'public'"
                )
            ).scalar_one()
            hk_app_grants_during_down = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.role_table_grants "
                    "WHERE grantee = 'hk_app' AND table_schema = 'public'"
                )
            ).scalar_one()
        assert stg_grants_before == 0
        assert hk_app_grants_during_down > 0

        # 2. Upgrade to 0009 and verify grants, no PUBLIC table grants, and restore_verify
        command.upgrade(alembic_cfg, "0009_hk_staging_runtime_grants")
        with admin_engine.connect() as conn:
            public_grants = conn.execute(
                text(
                    "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
                    "WHERE grantee = 'PUBLIC' AND table_schema = 'public'"
                )
            ).all()
            assert public_grants == []

        from scripts.restore_verify import _inspect_role

        with migration_engine.connect() as conn:
            role_check = _inspect_role(conn, "hk_staging_runtime", require_noinherit=True)
            assert role_check["present"] is True
            assert role_check["least_privilege_valid"] is True
            assert role_check["memberships"] == []

        # Seed two isolated tenants via existing API client
        sa = create_super_admin_session(client, sms_spy, migration_engine)
        sa_h = {"Authorization": f"Bearer {sa['access_token']}"}
        admin_a = login_via_otp(client, sms_spy, "9876511001", full_name="Admin A")
        org_a = client.post(
            "/api/v1/organisations/register",
            headers={"Authorization": f"Bearer {admin_a['access_token']}"},
            json=sample_company_payload("M0009 Org A"),
        ).json()
        client.post(f"/api/v1/admin/organisations/{org_a['id']}/approve", headers=sa_h)

        admin_b = login_via_otp(client, sms_spy, "9876511002", full_name="Admin B")
        org_b = client.post(
            "/api/v1/organisations/register",
            headers={"Authorization": f"Bearer {admin_b['access_token']}"},
            json=sample_company_payload("M0009 Org B"),
        ).json()
        client.post(f"/api/v1/admin/organisations/{org_b['id']}/approve", headers=sa_h)

        runtime_engine = create_engine(runtime_url, poolclass=NullPool, future=True)

        # 3. Direct security verification as hk_staging_runtime
        with runtime_engine.begin() as rconn:
            # alembic_version is SELECT-only
            rev = rconn.execute(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            ).scalar_one()
            assert rev == "0009_hk_staging_runtime_grants"

        for bad_stmt in (
            "INSERT INTO alembic_version (version_num) VALUES ('hack')",
            "UPDATE alembic_version SET version_num = 'hack'",
            "DELETE FROM alembic_version",
            "TRUNCATE TABLE alembic_version",
            "CREATE TABLE public.unauthorized_ddl (id int)",
            "TRUNCATE TABLE users",
            "ALTER TABLE users ADD COLUMN evil text",
            "DELETE FROM audit_logs",
            "UPDATE audit_logs SET event_type = 'TAMPERED'",
            "DELETE FROM approved_payments",
            "DELETE FROM payment_receipts",
            "DELETE FROM cash_discrepancy_history",
            "UPDATE cash_discrepancy_history SET action = 'TAMPERED'",
            "DELETE FROM auction_bids",
            "UPDATE auction_bids SET bid_discount_inr = 0",
            "DELETE FROM users",
        ):
            with pytest.raises(ProgrammingError):
                with runtime_engine.begin() as rconn:
                    rconn.execute(text(bad_stmt))

        # 4. Verify hk_staging_runtime cannot bypass FORCE RLS & cross-tenant access is denied
        with runtime_engine.begin() as rconn:
            visible_without_scope = rconn.execute(
                text("SELECT count(*) FROM organisation_branches")
            ).scalar_one()
            assert visible_without_scope == 0

            rconn.execute(
                text(
                    "SELECT set_config('app.current_scope', 'tenant', true), "
                    "set_config('app.current_organisation_id', :org_id, true)"
                ),
                {"org_id": org_a["id"]},
            )
            org_ids_seen = (
                rconn.execute(
                    text("SELECT DISTINCT organisation_id::text FROM organisation_branches")
                )
                .scalars()
                .all()
            )
            assert org_ids_seen == [org_a["id"]]

            cross_update = rconn.execute(
                text(
                    "UPDATE organisation_branches SET name = 'HACKED' "
                    "WHERE organisation_id = :org_b"
                ),
                {"org_b": org_b["id"]},
            ).rowcount
            assert cross_update == 0

        # 5. Compatibility: DELETE scheme_instalments + CASCADE subscription_dues
        RuntimeSession = sessionmaker(bind=runtime_engine, autoflush=False, autocommit=False)
        with RuntimeSession() as db:
            set_rls_context(
                db,
                scope="tenant",
                user_id=admin_a["user"]["id"],
                organisation_id=org_a["id"],
                role=OrganisationRole.COMPANY_ADMIN.value,
            )
            scheme = ChitScheme(
                organisation_id=org_a["id"],
                scheme_code="M0009-CHK",
                name="M0009 Compat Scheme",
                status=SchemeStatus.DRAFT,
                current_version_number=1,
                created_by_user_id=admin_a["user"]["id"],
            )
            db.add(scheme)
            db.flush()
            ver = ChitSchemeVersion(
                organisation_id=org_a["id"],
                scheme_id=scheme.id,
                version_number=1,
                effective_from=date(2026, 1, 1),
                chit_value_inr=Decimal("100000.00"),
                monthly_instalment_inr=Decimal("50000.00"),
                duration_months=2,
                subscriber_count=2,
                start_date=date(2026, 1, 1),
                due_day_of_month=5,
                auction_day_of_month=20,
                foreman_commission_percent=Decimal("5.00"),
                admission_fee_inr=Decimal("0.00"),
                late_fee_percent=Decimal("0.00"),
                min_bid_discount_percent=Decimal("5.00"),
                max_bid_discount_percent=Decimal("25.00"),
                created_by_user_id=admin_a["user"]["id"],
            )
            db.add(ver)
            db.flush()
            member = MemberProfile(
                organisation_id=org_a["id"],
                member_code="MEM-009",
                full_name="M0009 Member",
                mobile_number="+919876511099",
                status=MemberStatus.ACTIVE,
            )
            db.add(member)
            db.flush()
            sub = SchemeSubscription(
                organisation_id=org_a["id"],
                scheme_id=scheme.id,
                member_id=member.id,
                ticket_number=1,
                status=SubscriptionStatus.ACTIVE,
            )
            db.add(sub)
            db.flush()
            inst = SchemeInstalment(
                organisation_id=org_a["id"],
                scheme_id=scheme.id,
                scheme_version_id=ver.id,
                instalment_number=2,
                due_date=date(2026, 2, 5),
                scheduled_amount_inr=Decimal("50000.00"),
                status=InstalmentStatus.UPCOMING,
            )
            db.add(inst)
            db.flush()
            due = SubscriptionDue(
                organisation_id=org_a["id"],
                scheme_id=scheme.id,
                subscription_id=sub.id,
                instalment_id=inst.id,
                member_id=member.id,
                scheme_version_id=ver.id,
                instalment_number=2,
                due_date=date(2026, 2, 5),
                base_due_amount_inr=Decimal("50000.00"),
                dividend_rebate_inr=Decimal("0.00"),
                amount_due_inr=Decimal("50000.00"),
                status=DueStatus.PENDING,
            )
            db.add(due)
            db.flush()
            # Deleting shortened instalment + ORM cascade on subscription_dues works
            db.delete(inst)
            db.commit()

        # 6. Verify downgrade revokes ONLY 0009 grants and leaves hk_app functional
        command.downgrade(alembic_cfg, "0008_saas_branding_pilot")
        with admin_engine.connect() as conn:
            stg_grants_after = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.role_table_grants "
                    "WHERE grantee = 'hk_staging_runtime' AND table_schema = 'public'"
                )
            ).scalar_one()
            hk_app_grants_after = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.role_table_grants "
                    "WHERE grantee = 'hk_app' AND table_schema = 'public'"
                )
            ).scalar_one()
        assert stg_grants_after == 0
        assert hk_app_grants_after == hk_app_grants_during_down

        # Confirm hk_app still reads/operates cleanly after 0009 downgrade
        hk_app_engine = create_engine(TEST_APP_URL, future=True)
        with hk_app_engine.begin() as hconn:
            assert (
                hconn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar_one()
                == "0008_saas_branding_pilot"
            )
        hk_app_engine.dispose()
    finally:
        if runtime_engine is not None:
            runtime_engine.dispose()
        # Re-upgrade test DB cleanly to head and remove temporary test-DB role
        command.upgrade(alembic_cfg, "head")
        with admin_engine.connect() as conn:
            conn.execute(text("REVOKE ALL PRIVILEGES ON SCHEMA public FROM hk_staging_runtime"))
            conn.execute(
                text("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM hk_staging_runtime")
            )
            conn.execute(
                text(
                    "REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public "
                    "FROM hk_staging_runtime"
                )
            )
            conn.execute(
                text(
                    "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                    "REVOKE USAGE, SELECT ON SEQUENCES FROM hk_staging_runtime"
                )
            )
            conn.execute(text("DROP ROLE IF EXISTS hk_staging_runtime"))
        admin_engine.dispose()
