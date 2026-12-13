"""Phase 4 tests: Payment submissions, partial/multi-payments, proofs, idempotency, RBAC, RLS."""

import json
import uuid
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import (
    create_super_admin_session,
    login_via_otp,
    sample_company_payload,
)

TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00"
    b"\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
TINY_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _login_and_accept(client, sms_spy, mobile: str, org_id: str, full_name: str | None = None):
    session = login_via_otp(client, sms_spy, mobile, full_name=full_name)
    auth_h = {"Authorization": f"Bearer {session['access_token']}"}
    pending = client.get("/api/v1/invitations/pending", headers=auth_h).json()
    for inv in pending:
        assert (
            client.post(f"/api/v1/invitations/{inv['id']}/accept", headers=auth_h).status_code
            == 200
        )
    return session, {**auth_h, "X-Company-ID": org_id}


def _setup_active_scheme_with_members(client, sms_spy, migration_engine, seed: str, company: str):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}
    admin = login_via_otp(client, sms_spy, f"98765{seed}000", full_name=f"{company} Admin")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    org = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload(company),
    ).json()
    org_id = org["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_headers)
    tenant_headers = {**admin_headers, "X-Company-ID": org_id}

    agent = client.post(
        "/api/v1/company/agents",
        headers=tenant_headers,
        json={
            "agent_code": f"AGT-{seed}",
            "full_name": "Agent Kumar",
            "mobile_number": f"98765{seed}001",
            "send_invitation": True,
        },
    ).json()
    m1 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": f"MEM-{seed}1",
            "full_name": "Ramesh Kumar",
            "mobile_number": f"98765{seed}002",
            "send_invitation": True,
        },
    ).json()
    m2 = client.post(
        "/api/v1/company/members",
        headers=tenant_headers,
        json={
            "member_code": f"MEM-{seed}2",
            "full_name": "Priya Devi",
            "mobile_number": f"98765{seed}003",
            "send_invitation": True,
        },
    ).json()

    # Assign only Member 1 to Agent
    client.post(
        f"/api/v1/company/members/{m1['id']}/assign-agent",
        headers=tenant_headers,
        json={"agent_id": agent["id"]},
    )

    scheme = client.post(
        "/api/v1/company/schemes",
        headers=tenant_headers,
        json={
            "scheme_code": f"SCH-{seed}",
            "name": f"{company} Gold",
            "chit_value_inr": "20000.00",
            "monthly_instalment_inr": "10000.00",
            "duration_months": 2,
            "subscriber_count": 2,
            "start_date": "2026-01-05",
            "due_day_of_month": 15,
            "foreman_commission_percent": "5.00",
            "min_bid_discount_percent": "5.00",
            "max_bid_discount_percent": "30.00",
        },
    ).json()
    client.post(
        f"/api/v1/company/schemes/{scheme['id']}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m1["id"], "ticket_number": 1},
    )
    client.post(
        f"/api/v1/company/schemes/{scheme['id']}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m2["id"], "ticket_number": 2},
    )
    client.post(f"/api/v1/company/schemes/{scheme['id']}/activate", headers=tenant_headers)

    ag_auth, ag_headers = _login_and_accept(client, sms_spy, f"98765{seed}001", org_id)
    m1_auth, m1_headers = _login_and_accept(client, sms_spy, f"98765{seed}002", org_id)
    m2_auth, m2_headers = _login_and_accept(client, sms_spy, f"98765{seed}003", org_id)

    return {
        "org_id": org_id,
        "sa_headers": sa_headers,
        "admin_headers": tenant_headers,
        "agent": agent,
        "ag_auth": ag_auth,
        "ag_headers": ag_headers,
        "m1": m1,
        "m1_auth": m1_auth,
        "m1_headers": m1_headers,
        "m2": m2,
        "m2_auth": m2_auth,
        "m2_headers": m2_headers,
        "scheme": scheme,
    }


def _alloc(due_id: str, amount: str) -> str:
    return json.dumps([{"subscription_due_id": due_id, "allocated_amount_inr": amount}])


def test_member_upi_bank_partial_multi_payment_and_idempotency(client, sms_spy, migration_engine):
    env = _setup_active_scheme_with_members(client, sms_spy, migration_engine, "21", "Kaveri Chits")
    m1_headers = env["m1_headers"]

    dues = client.get("/api/v1/member/payment-dues", headers=m1_headers).json()
    assert len(dues) == 2
    due1 = dues[0]
    assert due1["amount_due_inr"] == "10000.00"
    assert due1["remaining_submittable_inr"] == "10000.00"

    today_str = date.today().isoformat()
    # 1. Partial UPI payment (4000.00 of 10000.00) with PNG screenshot
    alloc1 = _alloc(due1["subscription_due_id"], "4000.00")
    resp1 = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-upi-partial-0001",
            "payment_mode": "UPI",
            "amount_inr": "4000.00",
            "transaction_date": today_str,
            "external_transaction_ref": "UTR434619283701",
            "allocations_json": alloc1,
            "notes": "First partial UPI",
        },
        files={"proof_file": ("upi_receipt.png", TINY_PNG, "image/png")},
    )
    assert resp1.status_code == 201, resp1.text
    sub1 = resp1.json()
    assert sub1["status"] == "SUBMITTED"
    assert sub1["amount_inr"] == "4000.00"
    assert sub1["provisional_acknowledgement"]["issued"] is False
    assert len(sub1["proof_files"]) == 1

    # Idempotency retry returns same submission with 200 OK
    retry = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-upi-partial-0001",
            "payment_mode": "UPI",
            "amount_inr": "4000.00",
            "transaction_date": today_str,
            "external_transaction_ref": "UTR434619283701",
            "allocations_json": alloc1,
        },
        files={"proof_file": ("upi_receipt.png", TINY_PNG, "image/png")},
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == sub1["id"]

    # Same idempotency key with different amount rejected
    mismatch = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-upi-partial-0001",
            "payment_mode": "UPI",
            "amount_inr": "4500.00",
            "transaction_date": today_str,
            "external_transaction_ref": "UTR434619283701",
            "allocations_json": _alloc(due1["subscription_due_id"], "4500.00"),
        },
        files={"proof_file": ("upi_receipt.png", TINY_PNG, "image/png")},
    )
    assert mismatch.status_code == 409

    # Duplicate UTR reference rejected even with new idempotency key
    dup_ref = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-upi-partial-0002",
            "payment_mode": "UPI",
            "amount_inr": "2000.00",
            "transaction_date": today_str,
            "external_transaction_ref": "utr434619283701",
            "allocations_json": _alloc(due1["subscription_due_id"], "2000.00"),
        },
        files={"proof_file": ("upi2.png", TINY_PNG, "image/png")},
    )
    assert dup_ref.status_code == 409

    # Remaining balance updated accurately
    dues_after = client.get("/api/v1/member/payment-dues", headers=m1_headers).json()
    assert dues_after[0]["submitted_pending_inr"] == "4000.00"
    assert dues_after[0]["approved_paid_inr"] == "0.00"
    assert dues_after[0]["remaining_submittable_inr"] == "6000.00"

    # 2. Second partial payment via BANK_TRANSFER for remaining 6000.00 + post-attach PDF proof
    alloc2 = _alloc(due1["subscription_due_id"], "6000.00")
    resp2 = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-bank-0003",
            "payment_mode": "BANK_TRANSFER",
            "amount_inr": "6000.00",
            "transaction_date": today_str,
            "external_transaction_ref": "NEFT99887766",
            "bank_name": "HDFC Bank",
            "allocations_json": alloc2,
        },
    )
    assert resp2.status_code == 201, resp2.text
    sub2 = resp2.json()
    attach = client.post(
        f"/api/v1/member/payment-submissions/{sub2['id']}/proof",
        headers=m1_headers,
        files={"proof_file": ("neft_slip.pdf", TINY_PDF, "application/pdf")},
    )
    assert attach.status_code == 200
    assert len(attach.json()["proof_files"]) == 1

    # 3. Attempting any further submission against Cycle #1 (> remaining 0.00) blocked
    over = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-bank-over-0004",
            "payment_mode": "BANK_TRANSFER",
            "amount_inr": "100.00",
            "transaction_date": today_str,
            "external_transaction_ref": "NEFT11112222",
            "allocations_json": _alloc(due1["subscription_due_id"], "100.00"),
        },
    )
    assert over.status_code == 409

    # 4. Member cannot record CASH collection
    cash_attempt = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-member-cash-0005",
            "payment_mode": "CASH",
            "amount_inr": "1000.00",
            "transaction_date": today_str,
            "allocations_json": _alloc(dues[1]["subscription_due_id"], "1000.00"),
        },
    )
    assert cash_attempt.status_code == 403

    # History lists both submissions
    hist = client.get("/api/v1/member/payment-submissions", headers=m1_headers).json()
    assert hist["total"] == 2


def test_agent_cash_collection_provisional_ack_and_status_transitions(
    client, sms_spy, migration_engine
):
    env = _setup_active_scheme_with_members(
        client, sms_spy, migration_engine, "22", "Pallava Chits"
    )
    ag_headers = env["ag_headers"]
    admin_headers = env["admin_headers"]
    m1_id = env["m1"]["id"]
    m2_id = env["m2"]["id"]

    # Assigned member dues visible; unassigned member dues rejected
    m1_dues = client.get(f"/api/v1/agent/members/{m1_id}/payment-dues", headers=ag_headers).json()
    assert len(m1_dues) == 2
    assert client.get(
        f"/api/v1/agent/members/{m2_id}/payment-dues", headers=ag_headers
    ).status_code in (403, 404)

    today_str = date.today().isoformat()
    # Agent records cash received -> issues provisional acknowledgement only
    cash_resp = client.post(
        "/api/v1/agent/payment-submissions",
        headers=ag_headers,
        data={
            "member_id": m1_id,
            "idempotency_key": "idem-agent-cash-001",
            "payment_mode": "CASH",
            "amount_inr": "5000.00",
            "transaction_date": today_str,
            "notes": "Collected at member shop",
            "allocations_json": _alloc(m1_dues[0]["subscription_due_id"], "5000.00"),
        },
    )
    assert cash_resp.status_code == 201, cash_resp.text
    cash_sub = cash_resp.json()
    assert cash_sub["status"] == "SUBMITTED"
    assert cash_sub["payment_mode"] == "CASH"
    assert cash_sub["provisional_acknowledgement"]["issued"] is True
    assert cash_sub["provisional_acknowledgement"]["provisional_ack_number"].startswith("PROV-")

    # Agent cannot record cash for unassigned member M2
    assert client.post(
        "/api/v1/agent/payment-submissions",
        headers=ag_headers,
        data={
            "member_id": m2_id,
            "idempotency_key": "idem-agent-unassigned",
            "payment_mode": "CASH",
            "amount_inr": "1000.00",
            "transaction_date": today_str,
            "allocations_json": _alloc(m1_dues[0]["subscription_due_id"], "1000.00"),
        },
    ).status_code in (403, 404)

    # Agent and Member cannot move submission status to UNDER_VERIFICATION
    assert (
        client.post(
            f"/api/v1/company/payment-submissions/{cash_sub['id']}/start-verification",
            headers=ag_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/company/payment-submissions/{cash_sub['id']}/start-verification",
            headers=env["m1_headers"],
        ).status_code
        == 403
    )

    # Company Admin lists submissions and transitions SUBMITTED -> UNDER_VERIFICATION
    queue = client.get("/api/v1/company/payment-submissions", headers=admin_headers).json()
    assert queue["total"] == 1
    tr = client.post(
        f"/api/v1/company/payment-submissions/{cash_sub['id']}/start-verification",
        headers=admin_headers,
    )
    assert tr.status_code == 200
    assert tr.json()["status"] == "UNDER_VERIFICATION"

    # Re-transitioning UNDER_VERIFICATION rejected
    assert (
        client.post(
            f"/api/v1/company/payment-submissions/{cash_sub['id']}/start-verification",
            headers=admin_headers,
        ).status_code
        == 409
    )


def test_invalid_proof_uploads_private_file_access_and_cross_tenant_rls(
    client, sms_spy, migration_engine, app_engine
):
    env_a = _setup_active_scheme_with_members(
        client, sms_spy, migration_engine, "23", "Alpha Chits"
    )
    # Second independent company B
    admin_b = login_via_otp(client, sms_spy, "9876524000", full_name="Beta Admin")
    admin_b_headers = {"Authorization": f"Bearer {admin_b['access_token']}"}
    org_b = client.post(
        "/api/v1/organisations/register",
        headers=admin_b_headers,
        json=sample_company_payload("Beta Chits"),
    ).json()
    client.post(f"/api/v1/admin/organisations/{org_b['id']}/approve", headers=env_a["sa_headers"])
    headers_b = {**admin_b_headers, "X-Company-ID": org_b["id"]}

    m1_headers = env_a["m1_headers"]
    m2_headers = env_a["m2_headers"]
    ag_headers = env_a["ag_headers"]
    m1_dues = client.get("/api/v1/member/payment-dues", headers=m1_headers).json()
    alloc_json = _alloc(m1_dues[0]["subscription_due_id"], "3000.00")
    today_str = date.today().isoformat()

    # 1. UPI without proof rejected
    assert (
        client.post(
            "/api/v1/member/payment-submissions",
            headers=m1_headers,
            data={
                "idempotency_key": "idem-missing-proof",
                "payment_mode": "UPI",
                "amount_inr": "3000.00",
                "transaction_date": today_str,
                "external_transaction_ref": "UTR000111222",
                "allocations_json": alloc_json,
            },
        ).status_code
        == 422
    )

    # 2. Spoofed HTML/script uploaded as image/png rejected
    assert (
        client.post(
            "/api/v1/member/payment-submissions",
            headers=m1_headers,
            data={
                "idempotency_key": "idem-spoofed-proof",
                "payment_mode": "UPI",
                "amount_inr": "3000.00",
                "transaction_date": today_str,
                "external_transaction_ref": "UTR000111223",
                "allocations_json": alloc_json,
            },
            files={"proof_file": ("evil.png", b"<script>alert(1)</script>", "image/png")},
        ).status_code
        == 422
    )

    # 3. Oversized (> 5 MB) file rejected
    oversized = b"\x89PNG\r\n\x1a\n" + (b"A" * (5 * 1024 * 1024 + 10))
    assert (
        client.post(
            "/api/v1/member/payment-submissions",
            headers=m1_headers,
            data={
                "idempotency_key": "idem-big-proof",
                "payment_mode": "UPI",
                "amount_inr": "3000.00",
                "transaction_date": today_str,
                "external_transaction_ref": "UTR000111224",
                "allocations_json": alloc_json,
            },
            files={"proof_file": ("huge.png", oversized, "image/png")},
        ).status_code
        == 422
    )

    # 4. Valid UPI submission + private proof download access control
    ok_sub = client.post(
        "/api/v1/member/payment-submissions",
        headers=m1_headers,
        data={
            "idempotency_key": "idem-valid-proof-01",
            "payment_mode": "UPI",
            "amount_inr": "3000.00",
            "transaction_date": today_str,
            "external_transaction_ref": "UTR9988776655",
            "allocations_json": alloc_json,
        },
        files={"proof_file": ("receipt.png", TINY_PNG, "image/png")},
    ).json()
    dl_path = ok_sub["proof_files"][0]["download_path"]

    # Allowed: owning Member 1, assigned Agent, and Company A Admin
    dl_m1 = client.get(dl_path, headers=m1_headers)
    assert dl_m1.status_code == 200
    assert dl_m1.content == TINY_PNG
    assert dl_m1.headers["x-content-type-options"] == "nosniff"
    assert client.get(dl_path, headers=ag_headers).status_code == 200
    assert client.get(dl_path, headers=env_a["admin_headers"]).status_code == 200

    # Denied: Member 2 (same company!), Company B (cross-tenant), Super Admin
    assert client.get(dl_path, headers=m2_headers).status_code in (403, 404)
    assert client.get(dl_path, headers=headers_b).status_code == 404
    assert (
        client.get(
            dl_path, headers={**env_a["sa_headers"], "X-Company-ID": env_a["org_id"]}
        ).status_code
        == 403
    )

    # 5. Direct PostgreSQL RLS checks via non-superuser hk_app
    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'platform_onboarding', true)"))
        for tbl in ("payment_submissions", "payment_submission_allocations", "payment_proof_files"):
            assert conn.execute(text(f"SELECT count(*) FROM {tbl}")).scalar_one() == 0

    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :oid, true)"),
            {"oid": org_b["id"]},
        )
        conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', true)"))
        assert conn.execute(text("SELECT count(*) FROM payment_submissions")).scalar_one() == 0

    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :oid, true)"),
            {"oid": env_a["org_id"]},
        )
        conn.execute(text("SELECT set_config('app.current_role', 'MEMBER', true)"))
        conn.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": env_a["m2_auth"]["user"]["id"]},
        )
        # Member 2 sees 0 of Member 1's submissions/proofs
        assert conn.execute(text("SELECT count(*) FROM payment_submissions")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM payment_proof_files")).scalar_one() == 0

        # Member cannot insert APPROVED submission directly into DB under RLS!
        with pytest.raises(DBAPIError):
            conn.execute(
                text(
                    "INSERT INTO payment_submissions "
                    "(id, organisation_id, member_id, submitted_by_user_id, submitted_by_role, "
                    "idempotency_key, submission_reference, payment_mode, amount_inr, "
                    "transaction_date, external_transaction_ref, status) "
                    "VALUES (:id, :oid, :mid, :uid, 'MEMBER', 'raw-hack', 'HACK-1', "
                    "'UPI', 100.00, '2026-01-10', 'UTR1234', 'APPROVED')"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "oid": env_a["org_id"],
                    "mid": env_a["m2"]["id"],
                    "uid": env_a["m2_auth"]["user"]["id"],
                },
            )
