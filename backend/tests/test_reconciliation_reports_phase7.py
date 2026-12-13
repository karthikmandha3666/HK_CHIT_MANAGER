"""Phase 7 tests: Cash handovers, discrepancies, bank reconciliation, reports, exports, RLS."""

import json
import uuid
from datetime import date, timedelta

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
    return {**auth_h, "X-Company-ID": org_id}


def _setup_phase7_org(client, sms_spy, migration_engine, seed: str, company: str):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_h = {"Authorization": f"Bearer {sa['access_token']}"}
    admin = login_via_otp(client, sms_spy, f"98765{seed}000", full_name=f"{company} Admin")
    admin_auth = {"Authorization": f"Bearer {admin['access_token']}"}
    org = client.post(
        "/api/v1/organisations/register",
        headers=admin_auth,
        json=sample_company_payload(company),
    ).json()
    org_id = org["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_h)
    admin_h = {**admin_auth, "X-Company-ID": org_id}

    branches = client.get("/api/v1/company/branches", headers=admin_h).json()
    hq_branch_id = branches[0]["id"]
    south_branch = client.post(
        "/api/v1/company/branches",
        headers=admin_h,
        json={"name": "South Branch", "code": f"STH-{seed}", "is_head_office": False},
    ).json()

    agent = client.post(
        "/api/v1/company/agents",
        headers=admin_h,
        json={
            "agent_code": f"AGT-{seed}",
            "full_name": "Agent Mani",
            "mobile_number": f"98765{seed}001",
            "branch_id": hq_branch_id,
            "send_invitation": True,
        },
    ).json()
    m1 = client.post(
        "/api/v1/company/members",
        headers=admin_h,
        json={
            "member_code": f"MEM-{seed}1",
            "full_name": "Srinivas Rao",
            "mobile_number": f"98765{seed}002",
            "branch_id": hq_branch_id,
            "send_invitation": True,
        },
    ).json()
    m2 = client.post(
        "/api/v1/company/members",
        headers=admin_h,
        json={
            "member_code": f"MEM-{seed}2",
            "full_name": "Meera Nair",
            "mobile_number": f"98765{seed}003",
            "branch_id": south_branch["id"],
            "send_invitation": True,
        },
    ).json()

    for m in (m1, m2):
        client.post(
            f"/api/v1/company/members/{m['id']}/assign-agent",
            headers=admin_h,
            json={"agent_id": agent["id"]},
        )

    scheme = client.post(
        "/api/v1/company/schemes",
        headers=admin_h,
        json={
            "scheme_code": f"SCH-{seed}",
            "name": f"{company} Classic",
            "branch_id": hq_branch_id,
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

    agent_h = _login_and_accept(client, sms_spy, f"98765{seed}001", org_id, "Agent Mani")
    m1_h = _login_and_accept(client, sms_spy, f"98765{seed}002", org_id, "Srinivas Rao")
    m2_h = _login_and_accept(client, sms_spy, f"98765{seed}003", org_id, "Meera Nair")
    dues_m1 = client.get("/api/v1/member/payment-dues", headers=m1_h).json()
    dues_m2 = client.get("/api/v1/member/payment-dues", headers=m2_h).json()

    return {
        "org_id": org_id,
        "hq_branch_id": hq_branch_id,
        "south_branch_id": south_branch["id"],
        "sa_h": sa_h,
        "admin_h": admin_h,
        "agent": agent,
        "agent_h": agent_h,
        "m1": m1,
        "m2": m2,
        "m1_h": m1_h,
        "m2_h": m2_h,
        "dues_m1": dues_m1,
        "dues_m2": dues_m2,
        "scheme": scheme,
    }


def test_cash_handover_duplicate_prevention_discrepancy_and_history(
    client, sms_spy, migration_engine
):
    env = _setup_phase7_org(client, sms_spy, migration_engine, "71", "Godavari Chits")
    today = date.today()

    s1 = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env["agent_h"],
        data={
            "idempotency_key": "ho-cash-1",
            "payment_mode": "CASH",
            "amount_inr": "4000.00",
            "transaction_date": today.isoformat(),
            "member_id": env["m1"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m1"][0]["subscription_due_id"],
                        "allocated_amount_inr": "4000.00",
                    }
                ]
            ),
        },
    ).json()
    s2 = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env["agent_h"],
        data={
            "idempotency_key": "ho-cash-2",
            "payment_mode": "CASH",
            "amount_inr": "6000.00",
            "transaction_date": today.isoformat(),
            "member_id": env["m2"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m2"][0]["subscription_due_id"],
                        "allocated_amount_inr": "6000.00",
                    }
                ]
            ),
        },
    ).json()

    eligible = client.get("/api/v1/agent/cash-handovers/eligible-slips", headers=env["agent_h"])
    assert eligible.status_code == 200
    assert len(eligible.json()) == 2

    # Agent creates handover batch for both slips
    ho = client.post(
        "/api/v1/agent/cash-handovers",
        headers=env["agent_h"],
        json={
            "handover_mode": "OFFICE_CASH",
            "handover_date": today.isoformat(),
            "submission_ids": [s1["id"], s2["id"]],
            "reported_total_inr": "10000.00",
            "agent_notes": "Bundled evening cash",
        },
    )
    assert ho.status_code == 201
    ho_data = ho.json()
    assert ho_data["expected_total_inr"] == "10000.00"
    assert ho_data["status"] == "SUBMITTED"

    # Duplicate handover including s1 must fail cleanly (409 Conflict)
    dup = client.post(
        "/api/v1/agent/cash-handovers",
        headers=env["agent_h"],
        json={
            "handover_mode": "OFFICE_CASH",
            "handover_date": today.isoformat(),
            "submission_ids": [s1["id"]],
            "reported_total_inr": "4000.00",
        },
    )
    assert dup.status_code == 409

    # Rejecting batch frees slips cleanly for resubmission
    rej = client.post(
        f"/api/v1/company/cash-handovers/{ho_data['id']}/verify",
        headers=env["admin_h"],
        json={"action": "REJECT", "verification_remarks": "Recount envelope before sealing"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"
    assert (
        len(
            client.get("/api/v1/agent/cash-handovers/eligible-slips", headers=env["agent_h"]).json()
        )
        == 2
    )

    # Re-submit batch and verify with cash shortage discrepancy (9500 actual vs 10000 expected)
    ho2 = client.post(
        "/api/v1/agent/cash-handovers",
        headers=env["agent_h"],
        json={
            "handover_mode": "OFFICE_CASH",
            "handover_date": today.isoformat(),
            "submission_ids": [s1["id"], s2["id"]],
            "reported_total_inr": "10000.00",
        },
    ).json()

    ver_disc = client.post(
        f"/api/v1/company/cash-handovers/{ho2['id']}/verify",
        headers=env["admin_h"],
        json={
            "action": "VERIFY",
            "verified_total_inr": "9500.00",
            "discrepancy_reason": "One INR 500 note missing from bundle",
            "verification_remarks": "Physical count INR 9,500",
        },
    )
    assert ver_disc.status_code == 200
    assert ver_disc.json()["status"] == "DISCREPANCY"

    discs = client.get("/api/v1/company/cash-discrepancies", headers=env["admin_h"]).json()
    assert discs["open_count"] == 1
    d_item = discs["items"][0]
    assert d_item["discrepancy_type"] == "SHORTAGE"
    assert d_item["variance_amount_inr"] == "-500.00"
    assert len(d_item["history"]) == 1

    # Adjust then resolve while keeping full append-only discrepancy history
    adj = client.patch(
        f"/api/v1/company/cash-discrepancies/{d_item['id']}",
        headers=env["admin_h"],
        json={"status": "ADJUSTED", "resolution_notes": "Logged against agent petty cash"},
    )
    assert adj.status_code == 200
    assert len(adj.json()["history"]) == 2

    res = client.patch(
        f"/api/v1/company/cash-discrepancies/{d_item['id']}",
        headers=env["admin_h"],
        json={"status": "RESOLVED", "resolution_notes": "Agent deposited balance INR 500"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "RESOLVED"
    assert len(res.json()["history"]) == 3


def test_bank_reconciliation_prevents_double_reconcile_and_tracks_settlement(
    client, sms_spy, migration_engine
):
    env = _setup_phase7_org(client, sms_spy, migration_engine, "72", "Krishna Chits")
    today = date.today()

    sub = client.post(
        "/api/v1/member/payment-submissions",
        headers=env["m1_h"],
        data={
            "idempotency_key": "br-upi-1",
            "payment_mode": "UPI",
            "amount_inr": "5000.00",
            "transaction_date": today.isoformat(),
            "external_transaction_ref": "UTRBR72001",
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m1"][0]["subscription_due_id"],
                        "allocated_amount_inr": "5000.00",
                    }
                ]
            ),
        },
        files={"proof_file": ("upi.png", TINY_PNG, "image/png")},
    ).json()

    ap = client.post(
        f"/api/v1/company/payment-submissions/{sub['id']}/approve",
        headers=env["admin_h"],
        json={"approval_remarks": "Approved pending bank statement check"},
    ).json()["approved_payment"]

    # Approved payment is UNRECONCILED until explicitly matched with bank statement
    tracking0 = client.get("/api/v1/company/settlement-tracking", headers=env["admin_h"]).json()
    assert tracking0["unreconciled_count"] == 1
    assert tracking0["total_bank_settled_inr"] == "0.00"
    assert tracking0["items"][0]["settlement_tracking_status"] == "UNRECONCILED"

    # Mismatched settled amount rejected for SETTLED
    bad = client.post(
        "/api/v1/company/bank-reconciliations",
        headers=env["admin_h"],
        json={
            "approved_payment_id": ap["id"],
            "bank_statement_ref": "STMT-HDFC-001",
            "settled_amount_inr": "4900.00",
            "settled_date": today.isoformat(),
            "settlement_status": "SETTLED",
        },
    )
    assert bad.status_code == 422

    # Match to bank statement
    ok = client.post(
        "/api/v1/company/bank-reconciliations",
        headers=env["admin_h"],
        json={
            "approved_payment_id": ap["id"],
            "bank_statement_ref": "STMT-HDFC-001",
            "bank_account_label": "HDFC Current *4421",
            "settled_amount_inr": "5000.00",
            "settled_date": today.isoformat(),
            "settlement_status": "SETTLED",
        },
    )
    assert ok.status_code == 201
    assert ok.json()["bank_statement_ref"] == "STMT-HDFC-001"

    # Cannot reconcile the same approved payment twice!
    twice = client.post(
        "/api/v1/company/bank-reconciliations",
        headers=env["admin_h"],
        json={
            "approved_payment_id": ap["id"],
            "bank_statement_ref": "STMT-HDFC-002",
            "settled_amount_inr": "5000.00",
            "settled_date": today.isoformat(),
            "settlement_status": "SETTLED",
        },
    )
    assert twice.status_code == 409

    tracking1 = client.get("/api/v1/company/settlement-tracking", headers=env["admin_h"]).json()
    assert tracking1["unreconciled_count"] == 0
    assert tracking1["total_bank_settled_inr"] == "5000.00"
    assert tracking1["items"][0]["settlement_tracking_status"] == "BANK_SETTLED"


def test_all_seven_reports_date_branch_filters_and_csv_pdf_exports(
    client, sms_spy, migration_engine
):
    env = _setup_phase7_org(client, sms_spy, migration_engine, "73", "Narmada Chits")
    today = date.today()
    yesterday = today - timedelta(days=1)

    # m1 (HQ Branch): UPI INR 4000 approved today + UPI INR 1000 rejected
    sub_m1_ok = client.post(
        "/api/v1/member/payment-submissions",
        headers=env["m1_h"],
        data={
            "idempotency_key": "rep-m1-ok",
            "payment_mode": "UPI",
            "amount_inr": "4000.00",
            "transaction_date": today.isoformat(),
            "external_transaction_ref": "UTRREP7301",
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m1"][0]["subscription_due_id"],
                        "allocated_amount_inr": "4000.00",
                    }
                ]
            ),
        },
        files={"proof_file": ("m1.png", TINY_PNG, "image/png")},
    ).json()
    client.post(
        f"/api/v1/company/payment-submissions/{sub_m1_ok['id']}/approve",
        headers=env["admin_h"],
        json={},
    )

    sub_m1_rej = client.post(
        "/api/v1/member/payment-submissions",
        headers=env["m1_h"],
        data={
            "idempotency_key": "rep-m1-rej",
            "payment_mode": "BANK_TRANSFER",
            "amount_inr": "1000.00",
            "transaction_date": today.isoformat(),
            "external_transaction_ref": "=REJ7302",
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m1"][0]["subscription_due_id"],
                        "allocated_amount_inr": "1000.00",
                    }
                ]
            ),
        },
        files={"proof_file": ("rej.png", TINY_PNG, "image/png")},
    ).json()
    client.post(
        f"/api/v1/company/payment-submissions/{sub_m1_rej['id']}/reject",
        headers=env["admin_h"],
        json={"rejection_reason": "Unmatched IMPS ref"},
    )

    # m2 (South Branch): Cash INR 6000 approved yesterday + INR 2000 approved & reversed
    sub_m2_ok = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env["agent_h"],
        data={
            "idempotency_key": "rep-m2-ok",
            "payment_mode": "CASH",
            "amount_inr": "6000.00",
            "transaction_date": yesterday.isoformat(),
            "member_id": env["m2"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m2"][0]["subscription_due_id"],
                        "allocated_amount_inr": "6000.00",
                    }
                ]
            ),
        },
    ).json()
    client.post(
        f"/api/v1/company/payment-submissions/{sub_m2_ok['id']}/approve",
        headers=env["admin_h"],
        json={},
    )

    sub_m2_rev = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env["agent_h"],
        data={
            "idempotency_key": "rep-m2-rev",
            "payment_mode": "CASH",
            "amount_inr": "2000.00",
            "transaction_date": today.isoformat(),
            "member_id": env["m2"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env["dues_m2"][0]["subscription_due_id"],
                        "allocated_amount_inr": "2000.00",
                    }
                ]
            ),
        },
    ).json()
    ap_rev = client.post(
        f"/api/v1/company/payment-submissions/{sub_m2_rev['id']}/approve",
        headers=env["admin_h"],
        json={},
    ).json()["approved_payment"]
    client.post(
        f"/api/v1/company/approved-payments/{ap_rev['id']}/reverse",
        headers=env["admin_h"],
        json={"reason": "Duplicate cash entry reversed"},
    )

    # 1. Daily report: today = 4000 (reversed 2000 excluded!); yesterday = 6000; HQ branch filter
    d_today = client.get(
        f"/api/v1/company/reports/daily-collections?report_date={today.isoformat()}",
        headers=env["admin_h"],
    ).json()
    assert d_today["total_transactions"] == 1
    assert d_today["total_collected_inr"] == "4000.00"

    d_yest = client.get(
        f"/api/v1/company/reports/daily-collections?report_date={yesterday.isoformat()}&branch_id={env['hq_branch_id']}",
        headers=env["admin_h"],
    ).json()
    assert d_yest["total_transactions"] == 0

    # 2. Monthly report (exact union of today + yesterday if same month, or verify sum)
    m_rep = client.get(
        f"/api/v1/company/reports/monthly-collections?year={today.year}&month={today.month}",
        headers=env["admin_h"],
    ).json()
    expected_month_total = "10000.00" if yesterday.month == today.month else "4000.00"
    assert m_rep["total_collected_inr"] == expected_month_total

    # 3. Member outstanding dues report (40,000 total due - 10,000 paid = 30,000)
    out_rep = client.get(
        f"/api/v1/company/reports/outstanding-dues?as_of_date={today.isoformat()}",
        headers=env["admin_h"],
    ).json()
    assert out_rep["total_members_with_dues"] == 2
    assert out_rep["total_outstanding_inr"] == "30000.00"

    out_hq = client.get(
        f"/api/v1/company/reports/outstanding-dues?as_of_date={today.isoformat()}&branch_id={env['hq_branch_id']}",
        headers=env["admin_h"],
    ).json()
    assert out_hq["total_members_with_dues"] == 1
    assert out_hq["total_outstanding_inr"] == "16000.00"

    # 4. Scheme-wise report
    sch_rep = client.get(
        "/api/v1/company/reports/scheme-collections", headers=env["admin_h"]
    ).json()
    assert sch_rep["total_collected_inr"] == "10000.00"
    assert sch_rep["rows"][0]["reversed_inr"] == "2000.00"

    # 5. Agent-wise report
    agt_rep = client.get("/api/v1/company/reports/agent-collections", headers=env["admin_h"]).json()
    assert agt_rep["total_approved_inr"] == "6000.00"

    # 6. Rejected & reversed report
    rr_rep = client.get("/api/v1/company/reports/rejected-reversed", headers=env["admin_h"]).json()
    assert rr_rep["rejected_count"] == 1
    assert rr_rep["rejected_total_inr"] == "1000.00"
    assert rr_rep["reversed_count"] == 1
    assert rr_rep["reversed_total_inr"] == "2000.00"

    # 7. Receipt register
    reg_rep = client.get("/api/v1/company/reports/receipt-register", headers=env["admin_h"]).json()
    assert reg_rep["total_issued_count"] == 2
    assert reg_rep["total_issued_inr"] == "10000.00"
    assert reg_rep["total_cancelled_count"] == 1

    # Exports: CSV & PDF for reports
    for r_type in ("daily_collections", "outstanding_dues", "receipt_register"):
        csv_res = client.get(
            f"/api/v1/company/reports/export?report_type={r_type}&format=csv",
            headers=env["admin_h"],
        )
        assert csv_res.status_code == 200
        assert csv_res.headers["content-type"].startswith("text/csv")

        pdf_res = client.get(
            f"/api/v1/company/reports/export?report_type={r_type}&format=pdf",
            headers=env["admin_h"],
        )
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"].startswith("application/pdf")
        assert pdf_res.content.startswith(b"%PDF-1.4")


def test_phase7_permissions_cross_tenant_and_rls_immutability(
    client, sms_spy, migration_engine, app_engine
):
    env_a = _setup_phase7_org(client, sms_spy, migration_engine, "74", "Kaveri Reports")
    env_b = _setup_phase7_org(client, sms_spy, migration_engine, "75", "Vaigai Reports")

    # Non-admins cannot access reconciliation verification, bank matching, reports, or exports
    for bad_h in (
        env_a["agent_h"],
        env_a["m1_h"],
        {**env_a["sa_h"], "X-Company-ID": env_a["org_id"]},
    ):
        assert (
            client.get("/api/v1/company/reports/daily-collections", headers=bad_h).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/company/reports/export?report_type=receipt_register&format=csv",
                headers=bad_h,
            ).status_code
            == 403
        )
        assert client.get("/api/v1/company/settlement-tracking", headers=bad_h).status_code == 403

    # Members also cannot submit/list cash handovers
    assert (
        client.get("/api/v1/agent/cash-handovers/eligible-slips", headers=env_a["m1_h"]).status_code
        == 403
    )

    # Create a handover in Org B -> Org A admin cannot verify or see it
    s_b = client.post(
        "/api/v1/agent/payment-submissions",
        headers=env_b["agent_h"],
        data={
            "idempotency_key": "rls-b-cash",
            "payment_mode": "CASH",
            "amount_inr": "5000.00",
            "transaction_date": date.today().isoformat(),
            "member_id": env_b["m1"]["id"],
            "allocations_json": json.dumps(
                [
                    {
                        "subscription_due_id": env_b["dues_m1"][0]["subscription_due_id"],
                        "allocated_amount_inr": "5000.00",
                    }
                ]
            ),
        },
    ).json()
    ho_b = client.post(
        "/api/v1/agent/cash-handovers",
        headers=env_b["agent_h"],
        json={
            "handover_mode": "OFFICE_CASH",
            "handover_date": date.today().isoformat(),
            "submission_ids": [s_b["id"]],
            "reported_total_inr": "5000.00",
        },
    ).json()

    assert (
        len(client.get("/api/v1/company/cash-handovers", headers=env_a["admin_h"]).json()["items"])
        == 0
    )
    assert (
        client.post(
            f"/api/v1/company/cash-handovers/{ho_b['id']}/verify",
            headers=env_a["admin_h"],
            json={"action": "VERIFY", "verified_total_inr": "5000.00"},
        ).status_code
        == 404
    )

    # PostgreSQL RLS + REVOKE DELETE/UPDATE enforcement via hk_app
    with app_engine.connect() as conn:
        assert len(conn.execute(text("SELECT id FROM agent_cash_handovers")).all()) == 0
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', false)"))
        conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', false)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :org_id, false)"),
            {"org_id": str(uuid.UUID(env_a["org_id"]))},
        )
        assert len(conn.execute(text("SELECT id FROM agent_cash_handovers")).all()) == 0

        with pytest.raises(DBAPIError):
            conn.execute(text("DELETE FROM agent_cash_handovers"))
        conn.rollback()

        with pytest.raises(DBAPIError):
            conn.execute(text("DELETE FROM bank_reconciliations"))
        conn.rollback()

        with pytest.raises(DBAPIError):
            conn.execute(text("UPDATE cash_discrepancy_history SET notes = 'tampered'"))
        conn.rollback()
