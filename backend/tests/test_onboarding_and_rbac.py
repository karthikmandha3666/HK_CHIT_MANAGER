"""Company onboarding, Super Admin review, invitations, and RBAC tests."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from tests.conftest import (
    create_super_admin_session,
    login_via_otp,
    sample_company_payload,
)


def test_unauthorised_users_cannot_create_organisations(client, sms_spy, migration_engine):
    # Unauthenticated request rejected
    unauth = client.post("/api/v1/organisations/register", json=sample_company_payload())
    assert unauth.status_code == 401

    # Platform Super Admin cannot register a tenant company directly
    super_admin = create_super_admin_session(client, sms_spy, migration_engine)
    sa_resp = client.post(
        "/api/v1/organisations/register",
        headers={"Authorization": f"Bearer {super_admin['access_token']}"},
        json=sample_company_payload(),
    )
    assert sa_resp.status_code == 403
    assert sa_resp.json()["detail"]["code"] == "SUPER_ADMIN_CANNOT_REGISTER_COMPANY"


def test_company_registration_activates_immediately_with_admin_subscription(
    client, sms_spy, migration_engine
):
    admin_session = login_via_otp(client, sms_spy, "9876511111", full_name="Vikram Patel")
    admin_headers = {"Authorization": f"Bearer {admin_session['access_token']}"}

    # Subscription pricing summary endpoint exposes ₹499/month + 100% launch discount for admins
    plan_resp = client.get("/api/v1/organisations/subscription-plan", headers=admin_headers)
    assert plan_resp.status_code == 200, plan_resp.text
    plan = plan_resp.json()
    assert plan["plan_code"] == "STANDARD"
    assert plan["applicable_role"] == "COMPANY_ADMIN"
    assert plan["monthly_price_inr"] == "499.00"
    assert plan["discount_percent"] == 100
    assert plan["payable_today_inr"] == "0.00"
    assert plan["member_and_agent_fee_inr"] == "0.00"

    # 1. Register company -> activates immediately as ACTIVE without waiting for Super Admin
    reg_resp = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload("Kaveri Chit Funds"),
    )
    assert reg_resp.status_code == 201, reg_resp.text
    org = reg_resp.json()
    org_id = org["id"]
    assert org["status"] == "ACTIVE"
    assert org["subscription"]["monthly_price_inr"] == "499.00"
    assert org["subscription"]["discount_percent"] == 100
    assert org["subscription"]["payable_today_inr"] == "0.00"

    # Creator sees ACTIVE company immediately
    apps_resp = client.get("/api/v1/organisations/my-applications", headers=admin_headers)
    assert apps_resp.status_code == 200
    assert apps_resp.json()[0]["status"] == "ACTIVE"

    # Non-super-admin cannot access admin moderation endpoints
    forged_approve = client.post(
        f"/api/v1/admin/organisations/{org_id}/approve",
        headers=admin_headers,
    )
    assert forged_approve.status_code == 403

    sa_session = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa_session['access_token']}"}

    # Super Admin CANNOT access tenant internal workspace
    sa_tenant_attempt = client.get(
        "/api/v1/company/dashboard",
        headers={**sa_headers, "X-Company-ID": org_id},
    )
    assert sa_tenant_attempt.status_code == 403

    # 2. Company Admin accesses workspace immediately after registration
    dash_resp = client.get(
        "/api/v1/company/dashboard",
        headers={**admin_headers, "X-Company-ID": org_id},
    )
    assert dash_resp.status_code == 200, dash_resp.text
    dash = dash_resp.json()
    assert dash["organisation"]["id"] == org_id
    assert dash["current_role"] == "COMPANY_ADMIN"
    assert dash["branch_count"] == 1
    assert dash["subscription"]["monthly_price_inr"] == "499.00"
    assert dash["subscription"]["discount_percent"] == 100
    assert dash["subscription"]["payable_today_inr"] == "0.00"

    # 3. Disabled organisation loses workspace access immediately
    disable_resp = client.post(
        f"/api/v1/admin/organisations/{org_id}/disable",
        headers=sa_headers,
        json={"reason": "Compliance review hold"},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["status"] == "DISABLED"

    disabled_dash = client.get(
        "/api/v1/company/dashboard",
        headers={**admin_headers, "X-Company-ID": org_id},
    )
    assert disabled_dash.status_code == 403
    assert disabled_dash.json()["detail"]["code"] == "ORGANISATION_DISABLED"


def test_company_disable_requires_reason_and_blocks_workspace(client, sms_spy, migration_engine):
    admin = login_via_otp(client, sms_spy, "9876511112")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    reg = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload("Disabled Chit Co"),
    )
    assert reg.status_code == 201
    assert reg.json()["status"] == "ACTIVE"
    org_id = reg.json()["id"]

    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}

    # Short invalid reason rejected by schema validation
    bad_disable = client.post(
        f"/api/v1/admin/organisations/{org_id}/disable",
        headers=sa_headers,
        json={"reason": "ab"},
    )
    assert bad_disable.status_code == 422

    # Valid disable
    disable = client.post(
        f"/api/v1/admin/organisations/{org_id}/disable",
        headers=sa_headers,
        json={"reason": "Subscription compliance hold"},
    )
    assert disable.status_code == 200
    assert disable.json()["status"] == "DISABLED"
    assert disable.json()["disabled_reason"] == "Subscription compliance hold"

    # Re-disabling an already disabled org returns conflict
    dup_disable = client.post(
        f"/api/v1/admin/organisations/{org_id}/disable",
        headers=sa_headers,
        json={"reason": "Duplicate disable"},
    )
    assert dup_disable.status_code == 409

    blocked = client.get(
        "/api/v1/company/dashboard",
        headers={**admin_headers, "X-Company-ID": org_id},
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "ORGANISATION_DISABLED"


def test_invitations_expired_and_membership_removal_revocation(client, sms_spy, migration_engine):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}

    admin = login_via_otp(client, sms_spy, "9876511113")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    org_id = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload("Invite Test Chits"),
    ).json()["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_headers)

    tenant_headers = {**admin_headers, "X-Company-ID": org_id}

    # Invite user 2 as COLLECTION_AGENT and expire it in DB
    expired_inv = client.post(
        "/api/v1/company/invitations",
        headers=tenant_headers,
        json={"invited_mobile_number": "9876522221", "role": "COLLECTION_AGENT"},
    )
    assert expired_inv.status_code == 201
    expired_inv_id = expired_inv.json()["id"]

    past = datetime.now(UTC) - timedelta(hours=1)
    with migration_engine.begin() as conn:
        conn.execute(
            text(
                "SELECT set_config('app.current_scope', 'tenant', true), "
                "set_config('app.current_organisation_id', :org_id, true)"
            ),
            {"org_id": org_id},
        )
        conn.execute(
            text("UPDATE company_invitations SET expires_at = :exp WHERE id = :iid"),
            {"exp": past, "iid": expired_inv_id},
        )

    user2 = login_via_otp(client, sms_spy, "9876522221")
    user2_headers = {"Authorization": f"Bearer {user2['access_token']}"}
    accept_expired = client.post(
        f"/api/v1/invitations/{expired_inv_id}/accept",
        headers=user2_headers,
    )
    assert accept_expired.status_code == 410
    assert accept_expired.json()["detail"]["code"] == "INVITATION_EXPIRED"

    # Invite user 3 as COMPANY_ADMIN, accept, verify access, then remove membership
    valid_inv = client.post(
        "/api/v1/company/invitations",
        headers=tenant_headers,
        json={"invited_mobile_number": "9876522222", "role": "COMPANY_ADMIN"},
    )
    assert valid_inv.status_code == 201
    valid_inv_id = valid_inv.json()["id"]

    user3 = login_via_otp(client, sms_spy, "9876522222", full_name="Co Admin")
    user3_headers = {"Authorization": f"Bearer {user3['access_token']}"}

    pending_list = client.get("/api/v1/invitations/pending", headers=user3_headers)
    assert pending_list.status_code == 200
    assert len(pending_list.json()) == 1

    accepted = client.post(
        f"/api/v1/invitations/{valid_inv_id}/accept",
        headers=user3_headers,
    )
    assert accepted.status_code == 200
    assert accepted.json()[0]["organisation_id"] == org_id
    membership_id = accepted.json()[0]["membership_id"]

    # Co-admin can access company dashboard
    assert (
        client.get(
            "/api/v1/company/dashboard",
            headers={**user3_headers, "X-Company-ID": org_id},
        ).status_code
        == 200
    )

    # Primary admin removes co-admin membership
    removed = client.delete(
        f"/api/v1/company/memberships/{membership_id}",
        headers=tenant_headers,
    )
    assert removed.status_code == 200
    assert removed.json()["status"] == "REMOVED"

    # Removed member immediately loses access
    revoked_access = client.get(
        "/api/v1/company/dashboard",
        headers={**user3_headers, "X-Company-ID": org_id},
    )
    assert revoked_access.status_code == 403
    assert revoked_access.json()["detail"]["code"] == "TENANT_ACCESS_DENIED"


def test_rbac_blocks_non_admin_member_from_admin_endpoints(client, sms_spy, migration_engine):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}

    admin = login_via_otp(client, sms_spy, "9876511114")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    org_id = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload("RBAC Chits"),
    ).json()["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_headers)

    inv = client.post(
        "/api/v1/company/invitations",
        headers={**admin_headers, "X-Company-ID": org_id},
        json={"invited_mobile_number": "9876533331", "role": "MEMBER"},
    ).json()

    member = login_via_otp(client, sms_spy, "9876533331")
    member_headers = {"Authorization": f"Bearer {member['access_token']}"}
    client.post(f"/api/v1/invitations/{inv['id']}/accept", headers=member_headers)

    # Member cannot access Company Admin dashboard or branches
    forbidden = client.get(
        "/api/v1/company/dashboard",
        headers={**member_headers, "X-Company-ID": org_id},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "PERMISSION_DENIED"
