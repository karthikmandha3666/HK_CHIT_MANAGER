"""Phase 6 tests: Member Portal dashboard, receipts, notifications, profile, ownership."""

import json
from datetime import date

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


def _login_and_accept(client, sms_spy, mobile: str, org_id: str, full_name: str):
    session = login_via_otp(client, sms_spy, mobile, full_name=full_name)
    auth_h = {"Authorization": f"Bearer {session['access_token']}"}
    pending = client.get("/api/v1/invitations/pending", headers=auth_h).json()
    for inv in pending:
        assert (
            client.post(f"/api/v1/invitations/{inv['id']}/accept", headers=auth_h).status_code
            == 200
        )
    return {**auth_h, "X-Company-ID": org_id}


def _setup_two_members(client, sms_spy, migration_engine):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_headers = {"Authorization": f"Bearer {sa['access_token']}"}
    admin = login_via_otp(client, sms_spy, "9876561000", full_name="Portal Admin")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    org = client.post(
        "/api/v1/organisations/register",
        headers=admin_headers,
        json=sample_company_payload("Deccan Chit Funds"),
    ).json()
    org_id = org["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_headers)
    admin_h = {**admin_headers, "X-Company-ID": org_id}

    m1 = client.post(
        "/api/v1/company/members",
        headers=admin_h,
        json={
            "member_code": "M-101",
            "full_name": "Arjun Rao",
            "mobile_number": "9876561001",
            "send_invitation": True,
        },
    ).json()
    agent = client.post(
        "/api/v1/company/agents",
        headers=admin_h,
        json={
            "agent_code": "AGT-601",
            "full_name": "Portal Agent",
            "mobile_number": "9876561099",
            "send_invitation": False,
        },
    ).json()
    client.post(
        f"/api/v1/company/members/{m1['id']}/assign-agent",
        headers=admin_h,
        json={"agent_id": agent["id"]},
    )
    m2 = client.post(
        "/api/v1/company/members",
        headers=admin_h,
        json={
            "member_code": "M-102",
            "full_name": "Kavita Nair",
            "mobile_number": "9876561002",
            "send_invitation": True,
        },
    ).json()

    scheme = client.post(
        "/api/v1/company/schemes",
        headers=admin_h,
        json={
            "scheme_code": "DCF-100",
            "name": "Deccan Growth 100",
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
        headers=admin_h,
        json={"member_id": m1["id"], "ticket_number": 1},
    )
    client.post(
        f"/api/v1/company/schemes/{scheme['id']}/subscriptions",
        headers=admin_h,
        json={"member_id": m2["id"], "ticket_number": 2},
    )
    client.post(f"/api/v1/company/schemes/{scheme['id']}/activate", headers=admin_h)

    m1_h = _login_and_accept(client, sms_spy, "9876561001", org_id, "Arjun Rao")
    m2_h = _login_and_accept(client, sms_spy, "9876561002", org_id, "Kavita Nair")
    return {"org_id": org_id, "admin_h": admin_h, "m1": m1, "m2": m2, "m1_h": m1_h, "m2_h": m2_h}


def test_member_dashboard_receipts_notifications_and_strict_ownership(
    client, sms_spy, migration_engine
):
    env = _setup_two_members(client, sms_spy, migration_engine)

    # Initial dashboard shows INR 20,000 outstanding across 2 instalments, 0 paid, 0 pending
    dash0 = client.get("/api/v1/member/dashboard", headers=env["m1_h"]).json()
    assert dash0["total_outstanding_balance_inr"] == "20000.00"
    assert dash0["total_approved_paid_inr"] == "0.00"
    assert dash0["total_pending_submitted_inr"] == "0.00"
    assert dash0["active_schemes_count"] == 1
    assert dash0["upcoming_due"]["instalment_number"] == 1

    # Member 1 submits UPI payment for instalment #1
    due1_id = dash0["upcoming_due"]["subscription_due_id"]
    sub = client.post(
        "/api/v1/member/payment-submissions",
        headers=env["m1_h"],
        data={
            "idempotency_key": "portal-upi-1",
            "payment_mode": "UPI",
            "amount_inr": "10000.00",
            "transaction_date": date.today().isoformat(),
            "external_transaction_ref": "UTRPORTAL9911",
            "allocations_json": json.dumps(
                [{"subscription_due_id": due1_id, "allocated_amount_inr": "10000.00"}]
            ),
        },
        files={"proof_file": ("proof.png", TINY_PNG, "image/png")},
    ).json()

    # Submitted payment appears under pending_submitted_inr; balance stays 20000
    dash_pending = client.get("/api/v1/member/dashboard", headers=env["m1_h"]).json()
    assert dash_pending["total_pending_submitted_inr"] == "10000.00"
    assert dash_pending["total_approved_paid_inr"] == "0.00"
    assert dash_pending["total_outstanding_balance_inr"] == "20000.00"

    # Admin approves -> paid INR 10,000, outstanding INR 10,000, next due #2
    approve = client.post(
        f"/api/v1/company/payment-submissions/{sub['id']}/approve",
        headers=env["admin_h"],
        json={"approval_remarks": "Verified"},
    ).json()
    receipt = approve["approved_payment"]["receipt"]

    dash_paid = client.get("/api/v1/member/dashboard", headers=env["m1_h"]).json()
    assert dash_paid["total_pending_submitted_inr"] == "0.00"
    assert dash_paid["total_approved_paid_inr"] == "10000.00"
    assert dash_paid["total_outstanding_balance_inr"] == "10000.00"
    assert dash_paid["unread_notifications_count"] == 1
    assert dash_paid["upcoming_due"]["instalment_number"] == 2
    assert len(dash_paid["recent_receipts"]) == 1

    # Member 1 lists own approved payments, receipts & downloads PDF
    hist = client.get("/api/v1/member/approved-payments", headers=env["m1_h"]).json()
    assert hist["total"] == 1
    assert hist["total_active_inr"] == "10000.00"

    rcpts = client.get("/api/v1/member/receipts", headers=env["m1_h"]).json()
    assert rcpts["total"] == 1
    assert rcpts["items"][0]["pdf_download_path"].startswith("/api/v1/member/receipts/")

    m1_pdf = client.get(rcpts["items"][0]["pdf_download_path"], headers=env["m1_h"])
    assert m1_pdf.status_code == 200
    assert m1_pdf.content.startswith(b"%PDF-1.4")

    # Member 2 MUST NOT see or download or verify Member 1's receipts, notifications, or ledger
    # PostgreSQL RLS hides cross-member rows (404) and service layer also enforces 403
    assert client.get("/api/v1/member/receipts", headers=env["m2_h"]).json()["total"] == 0
    assert client.get("/api/v1/member/approved-payments", headers=env["m2_h"]).json()["total"] == 0
    assert client.get(rcpts["items"][0]["pdf_download_path"], headers=env["m2_h"]).status_code in (
        403,
        404,
    )
    assert client.get(
        f"/api/v1/member/receipts/verify?code={receipt['verification_code']}",
        headers=env["m2_h"],
    ).status_code in (403, 404)

    # Notifications ownership + mark read
    notifs = client.get("/api/v1/member/notifications", headers=env["m1_h"]).json()
    notif_id = notifs["items"][0]["id"]
    assert client.post(
        f"/api/v1/member/notifications/{notif_id}/read", headers=env["m2_h"]
    ).status_code in (403, 404)
    read_res = client.post(f"/api/v1/member/notifications/{notif_id}/read", headers=env["m1_h"])
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True
    assert (
        client.get("/api/v1/member/notifications", headers=env["m1_h"]).json()["unread_count"] == 0
    )


def test_member_self_profile_edit_and_support_endpoint(client, sms_spy, migration_engine):
    env = _setup_two_members(client, sms_spy, migration_engine)

    # Forbidden privileged fields rejected (extra="forbid")
    assert (
        client.patch(
            "/api/v1/member/profile",
            headers=env["m1_h"],
            json={"member_code": "HACKED", "status": "SUSPENDED"},
        ).status_code
        == 422
    )

    patch_res = client.patch(
        "/api/v1/member/profile",
        headers=env["m1_h"],
        json={
            "email": "arjun.rao@example.com",
            "address": "42 Jubilee Hills Road",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500033",
            "nominee_name": "Lakshmi Rao",
            "nominee_relationship": "Spouse",
        },
    )
    assert patch_res.status_code == 200
    prof = patch_res.json()["profile"]
    assert prof["email"] == "arjun.rao@example.com"
    assert prof["nominee_name"] == "Lakshmi Rao"
    assert prof["member_code"] == "M-101"

    support = client.get("/api/v1/member/support", headers=env["m1_h"])
    assert support.status_code == 200
    support_data = support.json()
    assert support_data["organisation_name"] == "Deccan Chit Funds"
    assert "does not operate chit funds" in support_data["platform_disclaimer"]
