"""Phase 5 tests: Payment approvals, rejections, receipts, PDF, verification, reversals, RLS."""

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


def _setup_org_with_due(client, sms_spy, migration_engine, seed: str, company: str):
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
            "full_name": "Agent Suresh",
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
            "name": f"{company} Silver",
            "chit_value_inr": "20000.00",
            "monthly_instalment_inr": "10000.00",
            "duration_months": 2,
            "subscriber_count": 2,
            "start_date": "2026-01-05",
            "due_day_of_month": 15,
            "foreman_commission_percent": "5.00",
            "min_bid_discount_percent": "5.00",
            "max_bid_discount_percent": "25.00",
        },
    ).json()
    client.post(
        f"/api/v1/company/schemes/{scheme['id']}/subscriptions",
        headers=tenant_headers,
        json={"member_id": m1["id"], "ticket_number": 1},
    )
    assert (
        client.post(
            f"/api/v1/company/schemes/{scheme['id']}/activate",
            headers=tenant_headers,
        ).status_code
        == 200
    )

    _, agent_h = _login_and_accept(client, sms_spy, f"98765{seed}001", org_id, "Agent Suresh")
    _, m1_h = _login_and_accept(client, sms_spy, f"98765{seed}002", org_id, "Ramesh Kumar")
    dues = client.get("/api/v1/member/payment-dues", headers=m1_h).json()
    return {
        "org_id": org_id,
        "sa_h": sa_headers,
        "admin_h": tenant_headers,
        "agent_h": agent_h,
        "m1_h": m1_h,
        "m1": m1,
        "dues": dues,
    }


def test_approve_partial_cash_and_upi_settlement_receipts_pdf_and_rbac(
    client, sms_spy, migration_engine
):
    env = _setup_org_with_due(client, sms_spy, migration_engine, "51", "Apex Chits")
    due1 = env["dues"][0]
    due_id = due1["subscription_due_id"]

    # 1. Agent records partial cash INR 4000 (provisional slip only; cannot approve)
    cash_res = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env["agent_h"],
        data={
            "idempotency_key": "cash-p5-0001",
            "payment_mode": "CASH",
            "amount_inr": "4000.00",
            "transaction_date": date.today().isoformat(),
            "member_id": env["m1"]["id"],
            "notes": "Collected first partial instalment",
            "allocations_json": json.dumps(
                [{"subscription_due_id": due_id, "allocated_amount_inr": "4000.00"}]
            ),
        },
    )
    assert cash_res.status_code == 201
    cash_sub = cash_res.json()
    assert cash_sub["status"] == "SUBMITTED"
    assert cash_sub["provisional_acknowledgement"]["issued"] is True

    # Before approval: zero company receipts exist
    assert client.get("/api/v1/company/receipts", headers=env["admin_h"]).json()["total"] == 0

    # RBAC: Agent, Member, and Platform Super Admin cannot approve or reject payments
    for bad_h in (env["agent_h"], env["m1_h"], {**env["sa_h"], "X-Company-ID": env["org_id"]}):
        assert (
            client.post(
                f"/api/v1/company/payment-submissions/{cash_sub['id']}/approve",
                headers=bad_h,
                json={"approval_remarks": "Unauthorized attempt"},
            ).status_code
            == 403
        )

    # 2. Company Admin approves partial cash INR 4000 -> RCPT-YYYY-00001 + PARTIALLY_PAID due
    approve_res = client.post(
        f"/api/v1/company/payment-submissions/{cash_sub['id']}/approve",
        headers=env["admin_h"],
        json={"approval_remarks": "Cash handed over at branch counter"},
    )
    assert approve_res.status_code == 200
    body1 = approve_res.json()
    assert body1["submission_status"] == "APPROVED"
    assert body1["decision"]["decision"] == "APPROVE"
    ap1 = body1["approved_payment"]
    assert ap1["amount_inr"] == "4000.00"
    receipt1 = ap1["receipt"]
    assert receipt1["receipt_number"].endswith("-00001")
    assert receipt1["status"] == "ISSUED"

    # Duplicate approval must fail atomically with 409
    dup = client.post(
        f"/api/v1/company/payment-submissions/{cash_sub['id']}/approve",
        headers=env["admin_h"],
        json={},
    )
    assert dup.status_code == 409

    # Due status updated to PARTIALLY_PAID with 6000.00 remaining
    dues_after_p1 = client.get("/api/v1/member/payment-dues", headers=env["m1_h"]).json()
    assert dues_after_p1[0]["due_status"] == "PARTIALLY_PAID"
    assert dues_after_p1[0]["approved_paid_inr"] == "4000.00"
    assert dues_after_p1[0]["remaining_submittable_inr"] == "6000.00"

    # Receipt verification & PDF download (Company Admin + Member)
    verify_res = client.get(
        f"/api/v1/company/receipts/verify?code={receipt1['verification_code']}",
        headers=env["admin_h"],
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["valid"] is True
    assert verify_res.json()["receipt_number"] == receipt1["receipt_number"]

    pdf_res = client.get(receipt1["pdf_download_path"], headers=env["admin_h"])
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content.startswith(b"%PDF-1.4")
    assert receipt1["receipt_number"].encode("ascii") in pdf_res.content

    # 3. Member submits remaining INR 6000 via UPI with PNG proof -> Admin approves -> APPROVED due
    upi_res = client.post(
        "/api/v1/member/payment-submissions",
        headers=env["m1_h"],
        data={
            "idempotency_key": "upi-p5-0002",
            "payment_mode": "UPI",
            "amount_inr": "6000.00",
            "transaction_date": date.today().isoformat(),
            "external_transaction_ref": "UTR4455667788",
            "allocations_json": json.dumps(
                [{"subscription_due_id": due_id, "allocated_amount_inr": "6000.00"}]
            ),
        },
        files={"proof_file": ("upi.png", TINY_PNG, "image/png")},
    )
    assert upi_res.status_code == 201
    upi_sub = upi_res.json()

    approve2 = client.post(
        f"/api/v1/company/payment-submissions/{upi_sub['id']}/approve",
        headers=env["admin_h"],
        json={"approval_remarks": "Bank UTR matched"},
    )
    assert approve2.status_code == 200
    receipt2 = approve2.json()["approved_payment"]["receipt"]
    assert receipt2["receipt_number"].endswith("-00002")

    dues_final = client.get("/api/v1/member/payment-dues", headers=env["m1_h"]).json()
    assert dues_final[0]["due_status"] == "APPROVED"
    assert dues_final[0]["approved_paid_inr"] == "10000.00"
    assert dues_final[0]["remaining_submittable_inr"] == "0.00"

    # Member received 2 unread PAYMENT_APPROVED notifications
    notifs = client.get("/api/v1/member/notifications", headers=env["m1_h"]).json()
    assert notifs["unread_count"] == 2
    assert all(item["category"] == "PAYMENT_APPROVED" for item in notifs["items"])


def test_reject_submission_requires_reason_creates_zero_receipts_and_frees_due(
    client, sms_spy, migration_engine
):
    env = _setup_org_with_due(client, sms_spy, migration_engine, "52", "Bharati Chits")
    due_id = env["dues"][0]["subscription_due_id"]

    sub_res = client.post(
        "/api/v1/member/payment-submissions",
        headers=env["m1_h"],
        data={
            "idempotency_key": "upi-rej-0001",
            "payment_mode": "UPI",
            "amount_inr": "10000.00",
            "transaction_date": date.today().isoformat(),
            "external_transaction_ref": "UTRREJECT01",
            "allocations_json": json.dumps(
                [{"subscription_due_id": due_id, "allocated_amount_inr": "10000.00"}]
            ),
        },
        files={"proof_file": ("blur.png", TINY_PNG, "image/png")},
    )
    assert sub_res.status_code == 201
    sub_id = sub_res.json()["id"]

    # Empty rejection reason must fail Pydantic validation
    assert (
        client.post(
            f"/api/v1/company/payment-submissions/{sub_id}/reject",
            headers=env["admin_h"],
            json={"rejection_reason": "  "},
        ).status_code
        == 422
    )

    rej_res = client.post(
        f"/api/v1/company/payment-submissions/{sub_id}/reject",
        headers=env["admin_h"],
        json={"rejection_reason": "UTR mismatched in bank statement"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["submission_status"] == "REJECTED"
    assert rej_res.json()["approved_payment"] is None

    # No ledger entry or receipt was created
    assert (
        client.get("/api/v1/company/approved-payments", headers=env["admin_h"]).json()["total"] == 0
    )
    assert client.get("/api/v1/company/receipts", headers=env["admin_h"]).json()["total"] == 0

    # Review detail preserves decision history
    review = client.get(
        f"/api/v1/company/payment-submissions/{sub_id}/review", headers=env["admin_h"]
    ).json()
    assert len(review["decisions"]) == 1
    assert review["decisions"][0]["decision"] == "REJECT"
    assert review["decisions"][0]["reason"] == "UTR mismatched in bank statement"

    # Member notification delivered and due balance freed for re-submission
    notifs = client.get("/api/v1/member/notifications", headers=env["m1_h"]).json()
    assert notifs["items"][0]["category"] == "PAYMENT_REJECTED"
    assert (
        client.get("/api/v1/member/payment-dues", headers=env["m1_h"]).json()[0][
            "remaining_submittable_inr"
        ]
        == "10000.00"
    )


def test_reverse_approved_payment_preserves_ledger_cancels_receipt_and_resets_due(
    client, sms_spy, migration_engine
):
    env = _setup_org_with_due(client, sms_spy, migration_engine, "53", "Cauvery Chits")
    due_id = env["dues"][0]["subscription_due_id"]

    sub = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env["agent_h"],
        data={
            "idempotency_key": "cash-rev-0001",
            "payment_mode": "CASH",
            "amount_inr": "10000.00",
            "transaction_date": date.today().isoformat(),
            "member_id": env["m1"]["id"],
            "allocations_json": json.dumps(
                [{"subscription_due_id": due_id, "allocated_amount_inr": "10000.00"}]
            ),
        },
    ).json()
    ap = client.post(
        f"/api/v1/company/payment-submissions/{sub['id']}/approve",
        headers=env["admin_h"],
        json={},
    ).json()["approved_payment"]

    # Non-admins cannot reverse
    for bad_h in (env["agent_h"], env["m1_h"]):
        assert (
            client.post(
                f"/api/v1/company/approved-payments/{ap['id']}/reverse",
                headers=bad_h,
                json={"reason": "Should be forbidden"},
            ).status_code
            == 403
        )

    rev_res = client.post(
        f"/api/v1/company/approved-payments/{ap['id']}/reverse",
        headers=env["admin_h"],
        json={
            "reason": "Cheque returned unpaid / wrong entry",
            "adjustment_notes": "Adjusted in next bank reconciliation",
        },
    )
    assert rev_res.status_code == 200
    reversed_ap = rev_res.json()
    assert reversed_ap["amount_inr"] == "10000.00"  # Original transaction amount preserved
    assert reversed_ap["is_reversed"] is True
    assert reversed_ap["reversal"]["reversal_amount_inr"] == "10000.00"
    assert reversed_ap["receipt"]["status"] == "CANCELLED_ON_REVERSAL"

    # Double reversal blocked
    assert (
        client.post(
            f"/api/v1/company/approved-payments/{ap['id']}/reverse",
            headers=env["admin_h"],
            json={"reason": "Second reverse attempt"},
        ).status_code
        == 409
    )

    # Verification reports invalid & PDF stamps CANCELLED / REVERSED
    verify = client.get(
        f"/api/v1/company/receipts/verify?code={ap['receipt']['verification_code']}",
        headers=env["admin_h"],
    ).json()
    assert verify["valid"] is False
    assert verify["status"] == "CANCELLED_ON_REVERSAL"

    pdf_res = client.get(ap["receipt"]["pdf_download_path"], headers=env["admin_h"])
    assert b"CANCELLED / REVERSED" in pdf_res.content

    # Due reopened for fresh payment submission
    dues = client.get("/api/v1/member/payment-dues", headers=env["m1_h"]).json()
    assert dues[0]["due_status"] in ("DUE", "PENDING")
    assert dues[0]["approved_paid_inr"] == "0.00"
    assert dues[0]["remaining_submittable_inr"] == "10000.00"


def test_receipt_sequence_isolation_and_db_delete_immutability(
    client, sms_spy, migration_engine, app_engine
):
    env_a = _setup_org_with_due(client, sms_spy, migration_engine, "54", "Tenant One Chits")
    env_b = _setup_org_with_due(client, sms_spy, migration_engine, "55", "Tenant Two Chits")

    sub_a = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env_a["agent_h"],
        data={
            "idempotency_key": "iso-a-0001",
            "payment_mode": "CASH",
            "amount_inr": "5000.00",
            "transaction_date": date.today().isoformat(),
            "member_id": env_a["m1"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env_a["dues"][0]["subscription_due_id"],
                        "allocated_amount_inr": "5000.00",
                    }
                ]
            ),
        },
    ).json()
    sub_b = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env_b["agent_h"],
        data={
            "idempotency_key": "iso-b-0001",
            "payment_mode": "CASH",
            "amount_inr": "5000.00",
            "transaction_date": date.today().isoformat(),
            "member_id": env_b["m1"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env_b["dues"][0]["subscription_due_id"],
                        "allocated_amount_inr": "5000.00",
                    }
                ]
            ),
        },
    ).json()

    rcpt_a = client.post(
        f"/api/v1/company/payment-submissions/{sub_a['id']}/approve",
        headers=env_a["admin_h"],
        json={},
    ).json()["approved_payment"]["receipt"]
    rcpt_b = client.post(
        f"/api/v1/company/payment-submissions/{sub_b['id']}/approve",
        headers=env_b["admin_h"],
        json={},
    ).json()["approved_payment"]["receipt"]

    # Each company has independent sequential receipt counter starting at 00001
    assert rcpt_a["receipt_number"].endswith("-00001")
    assert rcpt_b["receipt_number"].endswith("-00001")

    # Cross-tenant receipt access / PDF download / verification denied
    assert (
        client.get(
            f"/api/v1/company/receipts/{rcpt_b['id']}/pdf",
            headers=env_a["admin_h"],
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/company/receipts/verify?code={rcpt_b['verification_code']}",
            headers=env_a["admin_h"],
        ).status_code
        == 404
    )

    # Role hk_app has REVOKE DELETE on approved ledger/receipts & RLS isolates tenants
    with app_engine.connect() as conn:
        assert (
            len(
                conn.execute(
                    text("SELECT receipt_number, organisation_id FROM payment_receipts")
                ).all()
            )
            == 0
        )
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', false)"))
        conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', false)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :org_id, false)"),
            {"org_id": str(uuid.UUID(env_a["org_id"]))},
        )
        rows = conn.execute(
            text("SELECT receipt_number, organisation_id FROM payment_receipts")
        ).all()
        assert len(rows) == 1
        assert str(rows[0][1]) == env_a["org_id"]

        with pytest.raises(DBAPIError):
            conn.execute(text("DELETE FROM approved_payments"))
        conn.rollback()

        with pytest.raises(DBAPIError):
            conn.execute(text("DELETE FROM payment_receipts"))
        conn.rollback()
