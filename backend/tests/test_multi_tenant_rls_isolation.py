"""Multi-company membership, cross-tenant API rejection, and PostgreSQL RLS isolation tests."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from tests.conftest import (
    create_super_admin_session,
    login_via_otp,
    sample_company_payload,
)


def _setup_two_active_orgs(client, sms_spy, migration_engine):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}

    user_a = login_via_otp(client, sms_spy, "9876544441", full_name="Admin Alpha")
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    org_a = client.post(
        "/api/v1/organisations/register",
        headers=headers_a,
        json=sample_company_payload("Alpha Chits"),
    ).json()["id"]
    client.post(f"/api/v1/admin/organisations/{org_a}/approve", headers=sa_headers)

    user_b = login_via_otp(client, sms_spy, "9876544442", full_name="Admin Beta")
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}
    org_b = client.post(
        "/api/v1/organisations/register",
        headers=headers_b,
        json=sample_company_payload("Beta Chits"),
    ).json()["id"]
    client.post(f"/api/v1/admin/organisations/{org_b}/approve", headers=sa_headers)

    return (user_a, headers_a, org_a), (user_b, headers_b, org_b), sa_headers


def test_cross_tenant_api_access_and_switch_rejected(client, sms_spy, migration_engine):
    (user_a, headers_a, org_a), (_, headers_b, org_b), _ = _setup_two_active_orgs(
        client, sms_spy, migration_engine
    )

    # Create a branch in Org B
    branch_b = client.post(
        "/api/v1/company/branches",
        headers={**headers_b, "X-Company-ID": org_b},
        json={"name": "Beta South", "code": "BETA-S"},
    )
    assert branch_b.status_code == 201

    # User A attempts to access Org B using spoofed X-Company-ID header -> 403
    spoof_resp = client.get(
        "/api/v1/company/branches",
        headers={**headers_a, "X-Company-ID": org_b},
    )
    assert spoof_resp.status_code == 403
    assert spoof_resp.json()["detail"]["code"] == "TENANT_ACCESS_DENIED"

    # User A attempts to switch session to Org B -> 403
    switch_resp = client.post(
        "/api/v1/auth/switch-organisation",
        headers=headers_a,
        json={"organisation_id": org_b},
    )
    assert switch_resp.status_code == 403

    # Verify cross-tenant denial was recorded in audit_logs
    with migration_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'platform_onboarding', true)"))
        count = conn.execute(
            text(
                "SELECT count(*) FROM audit_logs "
                "WHERE actor_user_id = :uid "
                "AND event_type = 'CROSS_TENANT_OR_INACTIVE_MEMBERSHIP_DENIED'"
            ),
            {"uid": user_a["user"]["id"]},
        ).scalar_one()
        assert count >= 1


def test_multi_company_membership_and_company_switching(client, sms_spy, migration_engine):
    (_, headers_a, org_a), (_, headers_b, org_b), _ = _setup_two_active_orgs(
        client, sms_spy, migration_engine
    )

    # Invite a multi-company admin into both Org A and Org B
    inv_a = client.post(
        "/api/v1/company/invitations",
        headers={**headers_a, "X-Company-ID": org_a},
        json={"invited_mobile_number": "9876544449", "role": "COMPANY_ADMIN"},
    ).json()
    inv_b = client.post(
        "/api/v1/company/invitations",
        headers={**headers_b, "X-Company-ID": org_b},
        json={"invited_mobile_number": "9876544449", "role": "COMPANY_ADMIN"},
    ).json()

    multi_user = login_via_otp(client, sms_spy, "9876544449", full_name="Multi Admin")
    multi_headers = {"Authorization": f"Bearer {multi_user['access_token']}"}
    client.post(f"/api/v1/invitations/{inv_a['id']}/accept", headers=multi_headers)
    client.post(f"/api/v1/invitations/{inv_b['id']}/accept", headers=multi_headers)

    me = client.get("/api/v1/auth/me", headers=multi_headers).json()
    org_ids = {m["organisation_id"] for m in me["memberships"]}
    assert org_ids == {org_a, org_b}

    # Switch to Org A -> dashboard reflects Alpha Chits
    sw_a = client.post(
        "/api/v1/auth/switch-organisation",
        headers=multi_headers,
        json={"organisation_id": org_a},
    )
    assert sw_a.status_code == 200
    assert sw_a.json()["active_organisation_id"] == org_a
    dash_a = client.get("/api/v1/company/dashboard", headers=multi_headers).json()
    assert dash_a["organisation"]["name"] == "Alpha Chits"

    # Switch to Org B -> dashboard reflects Beta Chits
    sw_b = client.post(
        "/api/v1/auth/switch-organisation",
        headers=multi_headers,
        json={"organisation_id": org_b},
    )
    assert sw_b.status_code == 200
    assert sw_b.json()["active_organisation_id"] == org_b
    dash_b = client.get("/api/v1/company/dashboard", headers=multi_headers).json()
    assert dash_b["organisation"]["name"] == "Beta Chits"


def test_postgres_rls_enforces_isolation_at_database_layer(
    client, sms_spy, migration_engine, app_engine
):
    (_, headers_a, org_a), (_, headers_b, org_b), _ = _setup_two_active_orgs(
        client, sms_spy, migration_engine
    )

    # 1. With no RLS tenant context set, hk_app sees ZERO branches
    with app_engine.connect() as conn:
        rows_without_context = conn.execute(text("SELECT id FROM organisation_branches")).fetchall()
        assert rows_without_context == []

    # 2. With Org A RLS context set, hk_app sees ONLY Org A's branch (never Org B's)
    with app_engine.begin() as conn:
        conn.execute(
            text(
                "SELECT set_config('app.current_scope', 'tenant', true), "
                "set_config('app.current_organisation_id', :org_id, true)"
            ),
            {"org_id": org_a},
        )
        rows_for_a = conn.execute(
            text("SELECT organisation_id::text FROM organisation_branches")
        ).fetchall()
        assert len(rows_for_a) == 1
        assert rows_for_a[0][0] == org_a

        # 3. Attempting direct INSERT into Org B while scoped to Org A fails PostgreSQL RLS!
        with pytest.raises(DBAPIError):
            conn.execute(
                text(
                    "INSERT INTO organisation_branches (id, organisation_id, name, code) "
                    "VALUES (:id, :org_id, 'Forged Branch', 'FORGED')"
                ),
                {"id": str(uuid.uuid4()), "org_id": org_b},
            )

    # 4. Super Admin 'platform_onboarding' scope also sees ZERO tenant branches
    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'platform_onboarding', true)"))
        sa_branches = conn.execute(text("SELECT id FROM organisation_branches")).fetchall()
        assert sa_branches == []


def test_audit_logs_cannot_be_updated_or_deleted(client, sms_spy, app_engine, migration_engine):
    login_via_otp(client, sms_spy, "9876544455")

    with app_engine.begin() as conn:
        with pytest.raises(ProgrammingError):
            conn.execute(text("DELETE FROM audit_logs"))

    with migration_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'platform_onboarding', true)"))
        with pytest.raises(DBAPIError, match="append-only"):
            conn.execute(text("UPDATE audit_logs SET event_type = 'TAMPERED'"))
