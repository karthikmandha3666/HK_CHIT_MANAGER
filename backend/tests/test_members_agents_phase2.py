"""Phase 2 tests: Member & Agent management, invitations, assignments, RBAC, and RLS."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import (
    create_super_admin_session,
    login_via_otp,
    sample_company_payload,
)


def _create_approved_company(client, sms_spy, migration_engine, admin_mobile: str, name: str):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}
    admin = login_via_otp(client, sms_spy, admin_mobile, full_name=f"{name} Admin")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    org = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload(name),
    ).json()
    org_id = org["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_headers)
    return admin, {**admin_headers, "X-Company-ID": org_id}, org_id, sa_headers


def test_member_agent_crud_duplicates_search_filter_pagination_and_audit(
    client, sms_spy, migration_engine
):
    _, tenant_headers, org_id, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876501001", "Kaveri Chits"
    )

    # Create agent AGT-01
    ag1_resp = client.post(
        "/api/v1/company/agents",
        headers=tenant_headers,
        json={
            "agent_code": "AGT-01",
            "full_name": "Suresh Babu",
            "mobile_number": "9876501011",
            "zone": "Anna Nagar",
        },
    )
    assert ag1_resp.status_code == 201, ag1_resp.text
    ag1 = ag1_resp.json()
    assert ag1["agent_code"] == "AGT-01"
    assert ag1["mobile_number"] == "+919876501011"

    # Duplicate agent_code or mobile rejected
    assert (
        client.post(
            "/api/v1/company/agents",
            headers=tenant_headers,
            json={
                "agent_code": "agt-01",
                "full_name": "Dup Code",
                "mobile_number": "9876501012",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/company/agents",
            headers=tenant_headers,
            json={
                "agent_code": "AGT-02",
                "full_name": "Dup Mobile",
                "mobile_number": "9876501011",
            },
        ).status_code
        == 409
    )

    # Create 3 members (2 assigned to AGT-01, 1 unassigned)
    m1 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": "MEM-001",
            "full_name": "Ramesh Kulkarni",
            "mobile_number": "9876502001",
            "city": "Chennai",
            "assigned_agent_id": ag1["id"],
        },
    )
    assert m1.status_code == 201, m1.text
    m1_data = m1.json()
    assert m1_data["assigned_agent"]["agent_code"] == "AGT-01"

    m2 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": "MEM-002",
            "full_name": "Lakshmi Narayanan",
            "mobile_number": "9876502002",
            "city": "Madurai",
            "assigned_agent_id": ag1["id"],
        },
    )
    assert m2.status_code == 201

    m3 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": "MEM-003",
            "full_name": "Anand Murugan",
            "mobile_number": "9876502003",
            "city": "Chennai",
        },
    )
    assert m3.status_code == 201

    # Duplicate member code / mobile / invalid mobile
    assert (
        client.post(
            "/api/v1/company/members",
            headers=tenant_headers,
            json={
                "member_code": "MEM-001",
                "full_name": "Dup",
                "mobile_number": "9876502099",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/company/members",
            headers=tenant_headers,
            json={
                "member_code": "MEM-004",
                "full_name": "Dup Phone",
                "mobile_number": "9876502001",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/company/members",
            headers=tenant_headers,
            json={
                "member_code": "MEM-005",
                "full_name": "Bad Phone",
                "mobile_number": "12345",
            },
        ).status_code
        == 422
    )

    # Search, filtering & pagination
    page1 = client.get(
        "/api/v1/company/members?page=1&page_size=2",
        headers=tenant_headers,
    ).json()
    assert page1["total"] == 3
    assert len(page1["items"]) == 2

    search_resp = client.get(
        "/api/v1/company/members?search=Ramesh",
        headers=tenant_headers,
    ).json()
    assert search_resp["total"] == 1
    assert search_resp["items"][0]["member_code"] == "MEM-001"

    unassigned = client.get(
        "/api/v1/company/members?unassigned_only=true",
        headers=tenant_headers,
    ).json()
    assert unassigned["total"] == 1
    assert unassigned["items"][0]["member_code"] == "MEM-003"

    # Unassign & reassign
    unassign_resp = client.post(
        f"/api/v1/company/members/{m1_data['id']}/assign-agent",
        headers=tenant_headers,
        json={"agent_id": None},
    )
    assert unassign_resp.status_code == 200
    assert unassign_resp.json()["assigned_agent_id"] is None

    assign_resp = client.post(
        f"/api/v1/company/members/{m3.json()['id']}/assign-agent",
        headers=tenant_headers,
        json={"agent_id": ag1["id"]},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["assigned_agent"]["id"] == ag1["id"]

    # Audit log records changes
    audits = client.get("/api/v1/company/audit-logs", headers=tenant_headers).json()
    event_types = {a["event_type"] for a in audits}
    assert {
        "AGENT_CREATED",
        "MEMBER_CREATED",
        "MEMBER_UNASSIGNED_FROM_AGENT",
        "MEMBER_ASSIGNED_TO_AGENT",
    }.issubset(event_types)


def test_invitation_resend_cancel_and_otp_onboarding_linking(client, sms_spy, migration_engine):
    _, tenant_headers, org_id, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876501002", "Sri Lakshmi Chits"
    )

    # Create member (automatically issues PENDING invitation)
    m_resp = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": "MEM-101",
            "full_name": "Kavitha Devi",
            "mobile_number": "9876503001",
        },
    )
    assert m_resp.status_code == 201
    member_id = m_resp.json()["id"]

    invs = client.get("/api/v1/company/invitations", headers=tenant_headers).json()
    assert len(invs) == 1
    inv_id = invs[0]["id"]

    # Expire invitation, then resend -> restores PENDING with fresh expiry
    past = datetime.now(UTC) - timedelta(hours=2)
    with migration_engine.begin() as conn:
        conn.execute(
            text(
                "SELECT set_config('app.current_scope', 'tenant', true), "
                "set_config('app.current_organisation_id', :org_id, true)"
            ),
            {"org_id": org_id},
        )
        conn.execute(
            text(
                "UPDATE company_invitations SET status = 'EXPIRED', expires_at = :exp "
                "WHERE id = :iid"
            ),
            {"exp": past, "iid": inv_id},
        )

    resent = client.post(
        f"/api/v1/company/invitations/{inv_id}/resend",
        headers=tenant_headers,
        json={"expires_in_hours": 48},
    )
    assert resent.status_code == 200
    assert resent.json()["status"] == "PENDING"

    # Member logs in via OTP & accepts invitation -> links MemberProfile automatically
    member_session = login_via_otp(client, sms_spy, "9876503001", full_name="Kavitha Devi")
    member_headers = {
        "Authorization": f"Bearer {member_session['access_token']}",
        "X-Company-ID": org_id,
    }
    accept_resp = client.post(
        f"/api/v1/invitations/{inv_id}/accept",
        headers={"Authorization": f"Bearer {member_session['access_token']}"},
    )
    assert accept_resp.status_code == 200

    self_prof = client.get("/api/v1/member/profile", headers=member_headers)
    assert self_prof.status_code == 200
    assert self_prof.json()["profile"]["id"] == member_id
    assert self_prof.json()["profile"]["member_code"] == "MEM-101"

    # Separate invitation cancelled -> cannot be accepted
    ag_resp = client.post(
        "/api/v1/company/agents",
        headers=tenant_headers,
        json={
            "agent_code": "AGT-99",
            "full_name": "Cancelled Agent",
            "mobile_number": "9876503002",
        },
    )
    assert ag_resp.status_code == 201
    invs2 = client.get("/api/v1/company/invitations", headers=tenant_headers).json()
    ag_inv = next(i for i in invs2 if i["invited_mobile_number"] == "+919876503002")

    cancel_resp = client.post(
        f"/api/v1/company/invitations/{ag_inv['id']}/cancel",
        headers=tenant_headers,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "REVOKED"

    user2 = login_via_otp(client, sms_spy, "9876503002")
    accept_cancelled = client.post(
        f"/api/v1/invitations/{ag_inv['id']}/accept",
        headers={"Authorization": f"Bearer {user2['access_token']}"},
    )
    assert accept_cancelled.status_code == 409


def test_agent_and_member_permission_boundaries_and_status_revocation(
    client, sms_spy, migration_engine
):
    _, tenant_headers, org_id, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876501003", "Madurai Chits"
    )

    # Create agent AGT-10 & invite/onboard
    ag = client.post(
        "/api/v1/company/agents",
        headers=tenant_headers,
        json={
            "agent_code": "AGT-10",
            "full_name": "Field Agent",
            "mobile_number": "9876504001",
        },
    ).json()
    invs = client.get("/api/v1/company/invitations", headers=tenant_headers).json()
    ag_session = login_via_otp(client, sms_spy, "9876504001")
    client.post(
        f"/api/v1/invitations/{invs[0]['id']}/accept",
        headers={"Authorization": f"Bearer {ag_session['access_token']}"},
    )
    ag_headers = {
        "Authorization": f"Bearer {ag_session['access_token']}",
        "X-Company-ID": org_id,
    }

    # Create M1 (assigned to AGT-10) & M2 (unassigned)
    m1 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": "M-1",
            "full_name": "Assigned Member",
            "mobile_number": "9876504002",
            "assigned_agent_id": ag["id"],
        },
    ).json()
    m2 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": "M-2",
            "full_name": "Unassigned Member",
            "mobile_number": "9876504003",
        },
    ).json()

    # Agent sees ONLY M1, blocked from M2 and blocked from Company Admin endpoints
    ag_list = client.get("/api/v1/agent/members", headers=ag_headers).json()
    assert ag_list["total"] == 1
    assert ag_list["items"][0]["id"] == m1["id"]

    assert client.get(f"/api/v1/agent/members/{m1['id']}", headers=ag_headers).status_code == 200
    unassigned_attempt = client.get(f"/api/v1/agent/members/{m2['id']}", headers=ag_headers)
    assert unassigned_attempt.status_code == 403
    assert unassigned_attempt.json()["detail"]["code"] == "UNASSIGNED_MEMBER_ACCESS_DENIED"
    assert client.get("/api/v1/company/members", headers=ag_headers).status_code == 403

    # Onboard M1 & M2 -> M1 can view ONLY own profile, blocked from M2 & agent/admin routes
    invs_all = client.get("/api/v1/company/invitations", headers=tenant_headers).json()
    m1_inv = next(i for i in invs_all if i["invited_mobile_number"] == "+919876504002")
    m1_session = login_via_otp(client, sms_spy, "9876504002")
    client.post(
        f"/api/v1/invitations/{m1_inv['id']}/accept",
        headers={"Authorization": f"Bearer {m1_session['access_token']}"},
    )
    m1_headers = {
        "Authorization": f"Bearer {m1_session['access_token']}",
        "X-Company-ID": org_id,
    }
    assert client.get("/api/v1/member/profile", headers=m1_headers).status_code == 200
    assert client.get(f"/api/v1/member/profiles/{m1['id']}", headers=m1_headers).status_code == 200
    cross_member = client.get(f"/api/v1/member/profiles/{m2['id']}", headers=m1_headers)
    assert cross_member.status_code == 403
    assert cross_member.json()["detail"]["code"] == "MEMBER_SELF_ACCESS_ONLY"
    assert client.get("/api/v1/agent/members", headers=m1_headers).status_code == 403

    # Suspending member immediately revokes tenant access; reactivating restores
    susp = client.patch(
        f"/api/v1/company/members/{m1['id']}/status",
        headers=tenant_headers,
        json={"status": "SUSPENDED"},
    )
    assert susp.status_code == 200
    assert client.get("/api/v1/member/profile", headers=m1_headers).status_code == 403

    react = client.patch(
        f"/api/v1/company/members/{m1['id']}/status",
        headers=tenant_headers,
        json={"status": "ACTIVE"},
    )
    assert react.status_code == 200
    assert client.get("/api/v1/member/profile", headers=m1_headers).status_code == 200


def test_cross_company_isolation_multi_company_member_and_postgres_rls(
    client, sms_spy, migration_engine, app_engine
):
    _, headers_a, org_a, sa_headers = _create_approved_company(
        client, sms_spy, migration_engine, "9876501004", "Org Alpha"
    )
    admin_b = login_via_otp(client, sms_spy, "9876501005")
    headers_b_base = {"Authorization": f"Bearer {admin_b['access_token']}"}
    org_b = client.post(
        "/api/v1/organisations/register",
        headers=headers_b_base,
        json=sample_company_payload("Org Beta"),
    ).json()["id"]
    client.post(f"/api/v1/admin/organisations/{org_b}/approve", headers=sa_headers)
    headers_b = {**headers_b_base, "X-Company-ID": org_b}

    # Same global user invited as member to both Org Alpha and Org Beta
    ag_a = client.post(
        "/api/v1/company/agents",
        headers=headers_a,
        json={
            "agent_code": "AA-1",
            "full_name": "Agent Alpha",
            "mobile_number": "9876505001",
        },
    ).json()
    m_a = client.post(
        "/api/v1/company/members",
        headers=headers_a,
        json={
            "member_code": "MA-1",
            "full_name": "Multi Member",
            "mobile_number": "9876505002",
            "assigned_agent_id": ag_a["id"],
        },
    ).json()
    m_a_unassigned = client.post(
        "/api/v1/company/members",
        headers=headers_a,
        json={
            "member_code": "MA-2",
            "full_name": "Other Member",
            "mobile_number": "9876505003",
        },
    ).json()
    m_b = client.post(
        "/api/v1/company/members",
        headers=headers_b,
        json={
            "member_code": "MB-1",
            "full_name": "Multi Member",
            "mobile_number": "9876505002",
        },
    ).json()

    # Cross-tenant agent assignment rejected (Org B trying to assign Org A's agent)
    cross_assign = client.post(
        f"/api/v1/company/members/{m_b['id']}/assign-agent",
        headers=headers_b,
        json={"agent_id": ag_a["id"]},
    )
    assert cross_assign.status_code == 404

    # Super Admin blocked from tenant member/agent endpoints
    assert (
        client.get(
            "/api/v1/company/members",
            headers={**sa_headers, "X-Company-ID": org_a},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/company/agents",
            headers={**sa_headers, "X-Company-ID": org_a},
        ).status_code
        == 403
    )

    # Accept both invitations -> member sees both companies and separate profiles
    multi_session = login_via_otp(client, sms_spy, "9876505002")
    multi_auth = {"Authorization": f"Bearer {multi_session['access_token']}"}
    pending = client.get("/api/v1/invitations/pending", headers=multi_auth).json()
    assert len(pending) == 2
    for inv in pending:
        assert (
            client.post(f"/api/v1/invitations/{inv['id']}/accept", headers=multi_auth).status_code
            == 200
        )

    companies = client.get("/api/v1/member/companies", headers=multi_auth).json()
    assert {c["organisation_id"] for c in companies} == {org_a, org_b}

    prof_a = client.get(
        "/api/v1/member/profile", headers={**multi_auth, "X-Company-ID": org_a}
    ).json()
    prof_b = client.get(
        "/api/v1/member/profile", headers={**multi_auth, "X-Company-ID": org_b}
    ).json()
    assert prof_a["profile"]["member_code"] == "MA-1"
    assert prof_b["profile"]["member_code"] == "MB-1"

    # Accept Agent Alpha invite and test direct PostgreSQL RLS enforcement via hk_app
    ag_session = login_via_otp(client, sms_spy, "9876505001")
    ag_auth = {"Authorization": f"Bearer {ag_session['access_token']}"}
    ag_invs = client.get("/api/v1/invitations/pending", headers=ag_auth).json()
    client.post(f"/api/v1/invitations/{ag_invs[0]['id']}/accept", headers=ag_auth)

    with app_engine.begin() as conn:
        # 1. Agent role in RLS sees ONLY assigned member MA-1 (never MA-2 or MB-1)
        conn.execute(
            text(
                "SELECT set_config('app.current_scope', 'tenant', true), "
                "set_config('app.current_organisation_id', :org_id, true), "
                "set_config('app.current_role', 'COLLECTION_AGENT', true), "
                "set_config('app.current_user_id', :uid, true)"
            ),
            {"org_id": org_a, "uid": ag_session["user"]["id"]},
        )
        rows = conn.execute(text("SELECT id::text FROM member_profiles")).fetchall()
        assert [r[0] for r in rows] == [m_a["id"]]

        # 2. Agent role cannot INSERT into member_profiles at RLS level
        with pytest.raises(DBAPIError):
            conn.execute(
                text(
                    "INSERT INTO member_profiles "
                    "(id, organisation_id, member_code, full_name, mobile_number) "
                    "VALUES (:id, :org_id, 'FORGED', 'Forged', '+919876599999')"
                ),
                {"id": str(uuid.uuid4()), "org_id": org_a},
            )

    with app_engine.begin() as conn:
        # 3. Member role in RLS sees ONLY own profile MA-1
        conn.execute(
            text(
                "SELECT set_config('app.current_scope', 'tenant', true), "
                "set_config('app.current_organisation_id', :org_id, true), "
                "set_config('app.current_role', 'MEMBER', true), "
                "set_config('app.current_user_id', :uid, true)"
            ),
            {"org_id": org_a, "uid": multi_session["user"]["id"]},
        )
        rows = conn.execute(text("SELECT id::text FROM member_profiles")).fetchall()
        assert [r[0] for r in rows] == [m_a["id"]]
        assert m_a_unassigned["id"] not in [r[0] for r in rows]

    with app_engine.begin() as conn:
        # 4. Super Admin platform_onboarding sees 0 rows in member_profiles & agent_profiles
        conn.execute(text("SELECT set_config('app.current_scope', 'platform_onboarding', true)"))
        assert conn.execute(text("SELECT id FROM member_profiles")).fetchall() == []
        assert conn.execute(text("SELECT id FROM agent_profiles")).fetchall() == []
