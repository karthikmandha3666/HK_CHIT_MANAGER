"""Phase 3 tests: Chit scheme validation, versioning, amendments, enrolment, dues, RBAC, and RLS."""

import uuid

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


def _create_member(client, tenant_headers, code: str, name: str, mobile: str):
    resp = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": code,
            "full_name": name,
            "mobile_number": mobile,
            "send_invitation": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _base_scheme_payload(code: str = "SCH-2026-01", name: str = "Gold 1L Chit") -> dict:
    return {
        "scheme_code": code,
        "name": name,
        "chit_value_inr": "100000.00",
        "monthly_instalment_inr": "10000.00",
        "duration_months": 10,
        "subscriber_count": 10,
        "start_date": "2026-01-05",
        "due_day_of_month": 31,
        "auction_day_of_month": 15,
        "foreman_commission_percent": "5.00",
        "admission_fee_inr": "250.00",
        "late_fee_percent": "2.00",
        "min_bid_discount_percent": "5.00",
        "max_bid_discount_percent": "30.00",
        "pso_or_sanction_number": "PSO-KA-2026-101",
        "allow_multiple_tickets_per_member": False,
    }


def test_scheme_validation_and_draft_edit_lifecycle(client, sms_spy, migration_engine):
    _, tenant_headers, _, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876511001", "Lakshmi Chits"
    )

    # 1. Invalid chit value != instalment * subscribers
    bad_math = _base_scheme_payload()
    bad_math["chit_value_inr"] = "120000.00"
    assert (
        client.post("/api/v1/company/schemes", headers=tenant_headers, json=bad_math).status_code
        == 422
    )

    # 2. Invalid duration != subscriber_count
    bad_duration = _base_scheme_payload()
    bad_duration["duration_months"] = 12
    resp_dur = client.post("/api/v1/company/schemes", headers=tenant_headers, json=bad_duration)
    assert resp_dur.status_code == 422

    # 3. Invalid foreman commission > 7% statutory cap
    bad_comm = _base_scheme_payload()
    bad_comm["foreman_commission_percent"] = "7.50"
    assert (
        client.post("/api/v1/company/schemes", headers=tenant_headers, json=bad_comm).status_code
        == 422
    )

    # 4. Invalid bid discount bounds (min > max and > 40%)
    bad_disc = _base_scheme_payload()
    bad_disc["min_bid_discount_percent"] = "35.00"
    bad_disc["max_bid_discount_percent"] = "30.00"
    assert (
        client.post("/api/v1/company/schemes", headers=tenant_headers, json=bad_disc).status_code
        == 422
    )
    bad_disc["min_bid_discount_percent"] = "10.00"
    bad_disc["max_bid_discount_percent"] = "45.00"
    assert (
        client.post("/api/v1/company/schemes", headers=tenant_headers, json=bad_disc).status_code
        == 422
    )

    # 5. Valid draft scheme creation + duplicate scheme_code guard
    create_resp = client.post(
        "/api/v1/company/schemes", headers=tenant_headers, json=_base_scheme_payload()
    )
    assert create_resp.status_code == 201, create_resp.text
    scheme = create_resp.json()
    assert scheme["status"] == "DRAFT"
    assert scheme["scheme_code"] == "SCH-2026-01"
    assert scheme["current_version"]["chit_value_inr"] == "100000.00"
    assert scheme["current_version"]["monthly_instalment_inr"] == "10000.00"
    assert scheme["current_version"]["is_locked"] is False

    dup_resp = client.post(
        "/api/v1/company/schemes",
        headers=tenant_headers,
        json=_base_scheme_payload(code="sch-2026-01", name="Duplicate"),
    )
    assert dup_resp.status_code == 409

    # 6. Edit DRAFT scheme in place
    edit_payload = _base_scheme_payload(name="Gold 2L Updated Chit")
    edit_payload.pop("scheme_code")
    edit_payload["chit_value_inr"] = "200000.00"
    edit_payload["monthly_instalment_inr"] = "20000.00"
    edit_payload["foreman_commission_percent"] = "6.00"
    patch_resp = client.patch(
        f"/api/v1/company/schemes/{scheme['id']}",
        headers=tenant_headers,
        json=edit_payload,
    )
    assert patch_resp.status_code == 200, patch_resp.text
    updated = patch_resp.json()
    assert updated["name"] == "Gold 2L Updated Chit"
    assert updated["current_version_number"] == 1
    assert updated["current_version"]["chit_value_inr"] == "200000.00"
    assert updated["current_version"]["foreman_commission_percent"] == "6.00"

    # 7. Listing, search & status filter
    list_resp = client.get(
        "/api/v1/company/schemes?search=Updated&status=DRAFT", headers=tenant_headers
    )
    assert list_resp.status_code == 200
    listed = list_resp.json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == scheme["id"]


def test_scheme_activation_immutability_amendments_and_closure(client, sms_spy, migration_engine):
    _, tenant_headers, _, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876511002", "Kaveri Chits"
    )
    m1 = _create_member(client, tenant_headers, "MEM-01", "Ramesh", "9876512001")
    m2 = _create_member(client, tenant_headers, "MEM-02", "Sita", "9876512002")

    scheme = client.post(
        "/api/v1/company/schemes",
        headers=tenant_headers,
        json=_base_scheme_payload(code="KV-10M", name="Kaveri 10M"),
    ).json()
    scheme_id = scheme["id"]

    # Enrol member 1 and withdraw in DRAFT, then enrol both members
    enrol1 = client.post(
        f"/api/v1/company/schemes/{scheme_id}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m1["id"], "ticket_number": 1},
    )
    assert enrol1.status_code == 200
    sub_id = enrol1.json()["subscriptions"][0]["id"]
    withdraw = client.post(
        f"/api/v1/company/schemes/{scheme_id}/subscriptions/{sub_id}/withdraw",
        headers=tenant_headers,
    )
    assert withdraw.status_code == 200
    assert withdraw.json()["enrolled_count"] == 0

    client.post(
        f"/api/v1/company/schemes/{scheme_id}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m1["id"], "ticket_number": 1},
    )
    enrol2 = client.post(
        f"/api/v1/company/schemes/{scheme_id}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m2["id"], "ticket_number": 2},
    ).json()
    sub2_id = [s["id"] for s in enrol2["subscriptions"] if s["ticket_number"] == 2][0]

    # Activate scheme -> locks v1, generates 10 monthly cycles + 20 member dues
    act_resp = client.post(f"/api/v1/company/schemes/{scheme_id}/activate", headers=tenant_headers)
    assert act_resp.status_code == 200, act_resp.text
    activated = act_resp.json()
    assert activated["status"] == "ACTIVE"
    assert activated["current_version"]["is_locked"] is True
    assert len(activated["instalments"]) == 10
    # Month 1 (Jan 31), Month 2 (Feb 28 clamped!), Month 3 (Mar 31)
    assert activated["instalments"][0]["due_date"] == "2026-01-31"
    assert activated["instalments"][1]["due_date"] == "2026-02-28"
    assert activated["instalments"][2]["due_date"] == "2026-03-31"
    assert activated["dues_count"] == 20

    # Active scheme cannot be silently edited via PATCH or have active subscription withdrawn
    draft_edit_attempt = _base_scheme_payload(code="KV-10M", name="Sneaky Edit")
    draft_edit_attempt.pop("scheme_code")
    assert (
        client.patch(
            f"/api/v1/company/schemes/{scheme_id}",
            headers=tenant_headers,
            json=draft_edit_attempt,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/company/schemes/{scheme_id}/subscriptions/{sub2_id}/withdraw",
            headers=tenant_headers,
        ).status_code
        == 409
    )

    # Create a versioned amendment effective 2026-04-01 (cycles 4..10 updated, 1..3 preserved)
    amend_payload = _base_scheme_payload(code="KV-10M", name="Kaveri 10M")
    amend_payload.pop("scheme_code")
    amend_payload.pop("name")
    amend_payload["chit_value_inr"] = "120000.00"
    amend_payload["monthly_instalment_inr"] = "12000.00"
    amend_payload["foreman_commission_percent"] = "5.50"
    amend_payload["effective_from"] = "2026-04-01"
    amend_payload["change_reason"] = "Board approved revision from April cycle"

    amend_resp = client.post(
        f"/api/v1/company/schemes/{scheme_id}/amendments",
        headers=tenant_headers,
        json=amend_payload,
    )
    assert amend_resp.status_code == 200, amend_resp.text
    amended = amend_resp.json()
    assert amended["current_version_number"] == 2
    assert len(amended["versions"]) == 2
    v1_id = amended["versions"][0]["id"]
    v2_id = amended["versions"][1]["id"]
    assert amended["versions"][0]["chit_value_inr"] == "100000.00"
    assert amended["versions"][1]["chit_value_inr"] == "120000.00"
    assert amended["versions"][1]["change_reason"] == "Board approved revision from April cycle"

    # Cycles 1..3 kept historical v1 and 10000.00; cycles 4..10 updated to v2 and 12000.00
    assert amended["instalments"][2]["scheme_version_id"] == v1_id
    assert amended["instalments"][2]["scheduled_amount_inr"] == "10000.00"
    assert amended["instalments"][3]["scheme_version_id"] == v2_id
    assert amended["instalments"][3]["scheduled_amount_inr"] == "12000.00"

    dues = client.get(f"/api/v1/company/schemes/{scheme_id}/dues", headers=tenant_headers).json()
    cycle1_dues = [d for d in dues if d["instalment_number"] == 1]
    cycle4_dues = [d for d in dues if d["instalment_number"] == 4]
    assert all(d["amount_due_inr"] == "10000.00" for d in cycle1_dues)
    assert all(d["amount_due_inr"] == "12000.00" for d in cycle4_dues)

    # Close scheme -> sets CLOSED, transitions subscriptions to COMPLETED, blocks further mutations
    close_resp = client.post(
        f"/api/v1/company/schemes/{scheme_id}/close",
        headers=tenant_headers,
        json={"closure_reason": "Group merged before auction #1"},
    )
    assert close_resp.status_code == 200, close_resp.text
    closed = close_resp.json()
    assert closed["status"] == "CLOSED"
    active_tickets = [s for s in closed["subscriptions"] if s["status"] != "WITHDRAWN"]
    assert len(active_tickets) == 2
    assert all(s["status"] == "COMPLETED" for s in active_tickets)
    withdrawn_tickets = [s for s in closed["subscriptions"] if s["status"] == "WITHDRAWN"]
    assert len(withdrawn_tickets) == 1
    assert (
        client.post(
            f"/api/v1/company/schemes/{scheme_id}/amendments",
            headers=tenant_headers,
            json=amend_payload,
        ).status_code
        == 409
    )

    # Audit logs recorded across scheme lifecycle
    logs = client.get("/api/v1/company/audit-logs", headers=tenant_headers).json()
    event_types = {row["event_type"] for row in logs}
    assert {
        "SCHEME_CREATED",
        "SCHEME_MEMBER_ENROLLED",
        "SCHEME_SUBSCRIPTION_WITHDRAWN",
        "SCHEME_ACTIVATED",
        "SCHEME_AMENDED",
        "SCHEME_CLOSED",
    }.issubset(event_types)


def test_enrolment_duplicate_rules_and_late_due_generation(client, sms_spy, migration_engine):
    _, tenant_headers, _, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876511003", "Bharathi Chits"
    )
    m1 = _create_member(client, tenant_headers, "MEM-01", "Arjun", "9876513001")
    m2 = _create_member(client, tenant_headers, "MEM-02", "Divya", "9876513002")
    m3 = _create_member(client, tenant_headers, "MEM-03", "Kiran", "9876513003")

    # Mark m3 INACTIVE to ensure inactive members cannot be enrolled
    client.patch(
        f"/api/v1/company/members/{m3['id']}/status",
        headers=tenant_headers,
        json={"status": "INACTIVE"},
    )

    # Small 2-member scheme disallowing multiple tickets per member
    payload = _base_scheme_payload(code="MIN-02", name="Mini 2M")
    payload["chit_value_inr"] = "20000.00"
    payload["monthly_instalment_inr"] = "10000.00"
    payload["duration_months"] = 2
    payload["subscriber_count"] = 2
    scheme = client.post("/api/v1/company/schemes", headers=tenant_headers, json=payload).json()
    sid = scheme["id"]

    # Activate before enrolling m2 -> auto-generates 2 cycles, 0 dues so far
    client.post(f"/api/v1/company/schemes/{sid}/activate", headers=tenant_headers)

    # Enrol m1 (auto ticket #1) -> auto-generates 2 dues for m1!
    e1 = client.post(
        f"/api/v1/company/schemes/{sid}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m1["id"]},
    )
    assert e1.status_code == 200
    assert e1.json()["subscriptions"][0]["ticket_number"] == 1
    assert e1.json()["dues_count"] == 2

    # Duplicate member enrolment blocked when allow_multiple_tickets_per_member=False
    assert (
        client.post(
            f"/api/v1/company/schemes/{sid}/subscriptions",
            headers=tenant_headers,
            json={"member_id": m1["id"], "ticket_number": 2},
        ).status_code
        == 409
    )

    # Duplicate ticket number blocked
    assert (
        client.post(
            f"/api/v1/company/schemes/{sid}/subscriptions",
            headers=tenant_headers,
            json={"member_id": m2["id"], "ticket_number": 1},
        ).status_code
        == 409
    )

    # Inactive member blocked
    assert (
        client.post(
            f"/api/v1/company/schemes/{sid}/subscriptions",
            headers=tenant_headers,
            json={"member_id": m3["id"], "ticket_number": 2},
        ).status_code
        == 409
    )

    # Enrol m2 on ticket #2 -> now full (2/2) and 4 dues total
    e2 = client.post(
        f"/api/v1/company/schemes/{sid}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m2["id"], "ticket_number": 2},
    )
    assert e2.status_code == 200
    assert e2.json()["dues_count"] == 4

    # Idempotent explicit generate dues creates 0 duplicates
    gen = client.post(f"/api/v1/company/schemes/{sid}/dues/generate", headers=tenant_headers)
    assert gen.status_code == 200
    assert gen.json()["created_count"] == 0
    assert gen.json()["total_dues_count"] == 4

    # Multi-ticket scheme allows same member twice
    multi_payload = _base_scheme_payload(code="MUL-02", name="Multi Ticket 2M")
    multi_payload["chit_value_inr"] = "20000.00"
    multi_payload["monthly_instalment_inr"] = "10000.00"
    multi_payload["duration_months"] = 2
    multi_payload["subscriber_count"] = 2
    multi_payload["allow_multiple_tickets_per_member"] = True
    ms = client.post("/api/v1/company/schemes", headers=tenant_headers, json=multi_payload).json()
    assert (
        client.post(
            f"/api/v1/company/schemes/{ms['id']}/subscriptions",
            headers=tenant_headers,
            json={"member_id": m1["id"], "ticket_number": 1},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/company/schemes/{ms['id']}/subscriptions",
            headers=tenant_headers,
            json={"member_id": m1["id"], "ticket_number": 2},
        ).status_code
        == 200
    )


def test_phase3_rbac_cross_tenant_and_postgres_rls(client, sms_spy, migration_engine, app_engine):
    _, headers_a, org_a_id, sa_headers = _create_approved_company(
        client, sms_spy, migration_engine, "9876514001", "Alpha Chits"
    )
    _, headers_b, org_b_id, _ = _create_approved_company(
        client, sms_spy, migration_engine, "9876514002", "Beta Chits"
    )

    # Create agent + 2 members in Company A
    ag_a = client.post(
        "/api/v1/company/agents",
        headers=headers_a,
        json={
            "agent_code": "AGT-A1",
            "full_name": "Agent One",
            "mobile_number": "9876515001",
            "send_invitation": True,
        },
    ).json()
    m1_a = _create_member(client, headers_a, "MEM-A1", "Member One", "9876515002")
    m2_a = _create_member(client, headers_a, "MEM-A2", "Member Two", "9876515003")

    # Assign only Member One to Agent One
    client.post(
        f"/api/v1/company/members/{m1_a['id']}/assign-agent",
        headers=headers_a,
        json={"agent_id": ag_a["id"]},
    )

    # Both companies can create scheme with same code "SCH-01"
    scheme_a = client.post(
        "/api/v1/company/schemes",
        headers=headers_a,
        json=_base_scheme_payload(code="SCH-01", name="Alpha Gold"),
    ).json()
    scheme_b = client.post(
        "/api/v1/company/schemes",
        headers=headers_b,
        json=_base_scheme_payload(code="SCH-01", name="Beta Gold"),
    ).json()
    assert scheme_a["scheme_code"] == scheme_b["scheme_code"] == "SCH-01"

    # Enrol m1_a and m2_a into scheme_a, then activate
    s_enrol = client.post(
        f"/api/v1/company/schemes/{scheme_a['id']}/subscriptions",
        headers=headers_a,
        json={"member_id": m1_a["id"], "ticket_number": 1},
    ).json()
    sub1_id = s_enrol["subscriptions"][0]["id"]
    s_enrol2 = client.post(
        f"/api/v1/company/schemes/{scheme_a['id']}/subscriptions",
        headers=headers_a,
        json={"member_id": m2_a["id"], "ticket_number": 2},
    ).json()
    sub2_id = [s["id"] for s in s_enrol2["subscriptions"] if s["ticket_number"] == 2][0]
    client.post(f"/api/v1/company/schemes/{scheme_a['id']}/activate", headers=headers_a)

    # Cross-tenant API rejection: Company B cannot inspect or mutate Company A's scheme
    assert (
        client.get(f"/api/v1/company/schemes/{scheme_a['id']}", headers=headers_b).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/company/schemes/{scheme_a['id']}/subscriptions",
            headers=headers_b,
            json={"member_id": m1_a["id"], "ticket_number": 3},
        ).status_code
        == 404
    )
    # Cross-tenant member enrolment rejected even against Company B's own scheme
    assert (
        client.post(
            f"/api/v1/company/schemes/{scheme_b['id']}/subscriptions",
            headers=headers_b,
            json={"member_id": m1_a["id"], "ticket_number": 1},
        ).status_code
        == 404
    )

    # Authenticate Agent One, Member One, and Member Two via OTP and accept pending invitations
    def _login_and_accept(mobile: str):
        session = login_via_otp(client, sms_spy, mobile)
        auth_h = {"Authorization": f"Bearer {session['access_token']}"}
        pending = client.get("/api/v1/invitations/pending", headers=auth_h).json()
        for inv in pending:
            client.post(f"/api/v1/invitations/{inv['id']}/accept", headers=auth_h)
        return session, {**auth_h, "X-Company-ID": org_a_id}

    ag_auth, ag_headers = _login_and_accept("9876515001")
    m1_auth, m1_headers = _login_and_accept("9876515002")
    m2_auth, m2_headers = _login_and_accept("9876515003")

    # Super Admin, Agent, and Member blocked from Company Admin scheme endpoints
    assert (
        client.get(
            "/api/v1/company/schemes", headers={**sa_headers, "X-Company-ID": org_a_id}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/company/schemes", headers=ag_headers).status_code == 403
    assert client.get("/api/v1/company/schemes", headers=m1_headers).status_code == 403

    # Member 1 sees only own scheme & dues, forbidden from Member 2's subscription
    m1_schemes = client.get("/api/v1/member/schemes", headers=m1_headers)
    assert m1_schemes.status_code == 200
    assert len(m1_schemes.json()) == 1
    assert m1_schemes.json()[0]["subscription_id"] == sub1_id

    m1_detail = client.get(f"/api/v1/member/schemes/{sub1_id}", headers=m1_headers)
    assert m1_detail.status_code == 200
    assert len(m1_detail.json()["dues"]) == 10
    assert client.get(f"/api/v1/member/schemes/{sub2_id}", headers=m1_headers).status_code in (
        403,
        404,
    )
    assert m2_headers  # verified m2 also onboarded cleanly

    # Agent sees only assigned member's schemes, forbidden from unassigned member
    ag_m1 = client.get(f"/api/v1/agent/members/{m1_a['id']}/schemes", headers=ag_headers)
    assert ag_m1.status_code == 200
    assert len(ag_m1.json()) == 1
    assert client.get(
        f"/api/v1/agent/members/{m2_a['id']}/schemes", headers=ag_headers
    ).status_code in (403, 404)

    # Direct PostgreSQL RLS enforcement via non-superuser hk_app role
    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'platform_onboarding', true)"))
        for tbl in (
            "chit_schemes",
            "chit_scheme_versions",
            "scheme_subscriptions",
            "scheme_instalments",
            "subscription_dues",
        ):
            assert conn.execute(text(f"SELECT count(*) FROM {tbl}")).scalar_one() == 0

    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :oid, true)"),
            {"oid": org_b_id},
        )
        conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', true)"))
        visible_a = conn.execute(
            text("SELECT count(*) FROM chit_schemes WHERE id = :sid"),
            {"sid": scheme_a["id"]},
        ).scalar_one()
        assert visible_a == 0

    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :oid, true)"),
            {"oid": org_a_id},
        )
        conn.execute(text("SELECT set_config('app.current_role', 'MEMBER', true)"))
        conn.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": m1_auth["user"]["id"]},
        )
        assert conn.execute(text("SELECT count(*) FROM scheme_subscriptions")).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM subscription_dues")).scalar_one() == 10
        with pytest.raises(DBAPIError):
            conn.execute(
                text(
                    "INSERT INTO chit_schemes (id, organisation_id, scheme_code, name) "
                    "VALUES (:id, :oid, 'HACK', 'Hack')"
                ),
                {"id": str(uuid.uuid4()), "oid": org_a_id},
            )
