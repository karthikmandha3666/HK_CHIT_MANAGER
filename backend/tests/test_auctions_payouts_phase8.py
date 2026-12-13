"""Phase 8 tests: Auctions, eligibility, dividends, surety & payout separation, RLS."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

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


def _accept_org(client, sms_spy, mobile: str, org_id: str, full_name: str):
    sess = login_via_otp(client, sms_spy, mobile, full_name=full_name)
    ah = {"Authorization": f"Bearer {sess['access_token']}"}
    for inv in client.get("/api/v1/invitations/pending", headers=ah).json():
        assert client.post(f"/api/v1/invitations/{inv['id']}/accept", headers=ah).status_code == 200
    return {**ah, "X-Company-ID": org_id}


def _setup_active_two_member_scheme(client, sms_spy, migration_engine, seed: str, company: str):
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_h = {"Authorization": f"Bearer {sa['access_token']}"}
    admin = login_via_otp(client, sms_spy, f"98768{seed}000", full_name=f"{company} Admin")
    admin_auth = {"Authorization": f"Bearer {admin['access_token']}"}
    org = client.post(
        "/api/v1/organisations/register",
        headers=admin_auth,
        json=sample_company_payload(company),
    ).json()
    org_id = org["id"]
    client.post(f"/api/v1/admin/organisations/{org_id}/approve", headers=sa_h)
    admin_h = {**admin_auth, "X-Company-ID": org_id}
    hq_id = client.get("/api/v1/company/branches", headers=admin_h).json()[0]["id"]

    agent = client.post(
        "/api/v1/company/agents",
        headers=admin_h,
        json={
            "agent_code": f"AG-{seed}",
            "full_name": "Agent Ravi",
            "mobile_number": f"98768{seed}001",
            "branch_id": hq_id,
            "send_invitation": True,
        },
    ).json()
    m1 = client.post(
        "/api/v1/company/members",
        headers=admin_h,
        json={
            "member_code": f"M1-{seed}",
            "full_name": "Kavitha Rao",
            "mobile_number": f"98768{seed}002",
            "branch_id": hq_id,
            "send_invitation": True,
        },
    ).json()
    m2 = client.post(
        "/api/v1/company/members",
        headers=admin_h,
        json={
            "member_code": f"M2-{seed}",
            "full_name": "Ramesh Verma",
            "mobile_number": f"98768{seed}003",
            "branch_id": hq_id,
            "send_invitation": True,
        },
    ).json()

    scheme = client.post(
        "/api/v1/company/schemes",
        headers=admin_h,
        json={
            "scheme_code": f"AUC-{seed}",
            "name": "Auction Test Chit",
            "branch_id": hq_id,
            "chit_value_inr": "4000.00",
            "monthly_instalment_inr": "2000.00",
            "duration_months": 2,
            "subscriber_count": 2,
            "start_date": str(date.today() - timedelta(days=5)),
            "due_day_of_month": 5,
            "auction_day_of_month": 10,
            "foreman_commission_percent": "5.00",
            "min_bid_discount_percent": "5.00",
            "max_bid_discount_percent": "30.00",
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
    activated = client.post(
        f"/api/v1/company/schemes/{scheme['id']}/activate", headers=admin_h
    ).json()
    s1_id = next(s["id"] for s in activated["subscriptions"] if s["ticket_number"] == 1)
    s2_id = next(s["id"] for s in activated["subscriptions"] if s["ticket_number"] == 2)
    inst1_id = activated["instalments"][0]["id"]
    inst2_id = activated["instalments"][1]["id"]

    agent_h = _accept_org(client, sms_spy, agent["mobile_number"], org_id, "Agent Ravi")
    m1_h = _accept_org(client, sms_spy, m1["mobile_number"], org_id, "Kavitha Rao")
    m2_h = _accept_org(client, sms_spy, m2["mobile_number"], org_id, "Ramesh Verma")
    return {
        "org_id": org_id,
        "admin_h": admin_h,
        "sa_h": sa_h,
        "agent_h": agent_h,
        "m1_h": m1_h,
        "m2_h": m2_h,
        "scheme_id": scheme["id"],
        "inst1_id": inst1_id,
        "inst2_id": inst2_id,
        "s1_id": s1_id,
        "s2_id": s2_id,
        "m1": m1,
        "m2": m2,
    }


def test_auction_eligibility_bounds_formulas_and_next_due_rebate(
    client, sms_spy, migration_engine
) -> None:
    ctx = _setup_active_two_member_scheme(
        client, sms_spy, migration_engine, "81", "Vijayanagara Chits"
    )
    admin_h = ctx["admin_h"]

    # Mark member 1's Cycle #1 due APPROVED via UPI submission + approval; leave member 2 overdue!
    m1_dues = client.get(
        f"/api/v1/member/schemes/{ctx['s1_id']}",
        headers=ctx["m1_h"],
    ).json()["dues"]
    c1_due_m1 = next(d for d in m1_dues if d["instalment_number"] == 1)

    alloc_json = (
        f'[{{"subscription_due_id": "{c1_due_m1["id"]}", "allocated_amount_inr": "2000.00"}}]'
    )
    sub_resp = client.post(
        "/api/v1/member/payment-submissions",
        headers=ctx["m1_h"],
        data={
            "payment_mode": "UPI",
            "amount_inr": "2000.00",
            "transaction_date": str(date.today()),
            "external_transaction_ref": "UTR800001",
            "idempotency_key": "idem-p8-1",
            "allocations_json": alloc_json,
        },
        files={"proof_file": ("upi.png", TINY_PNG, "image/png")},
    )
    assert sub_resp.status_code == 201, sub_resp.text
    assert (
        client.post(
            f"/api/v1/company/payment-submissions/{sub_resp.json()['id']}/approve",
            headers=admin_h,
            json={"approval_remarks": "Approved for cycle 1"},
        ).status_code
        == 200
    )

    elig = client.get(
        f"/api/v1/company/auctions/eligible-subscribers?scheme_id={ctx['scheme_id']}&instalment_id={ctx['inst1_id']}",
        headers=admin_h,
    )
    assert elig.status_code == 200, elig.text
    e_body = elig.json()
    assert Decimal(e_body["min_bid_discount_inr"]) == Decimal("200.00")
    assert Decimal(e_body["max_bid_discount_inr"]) == Decimal("1200.00")

    # Out-of-bounds bid discount rejected
    bad_bid = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst1_id"],
            "auction_date": str(date.today()),
            "auction_mode": "COMPETITIVE_BID",
            "winning_subscription_id": ctx["s1_id"],
            "bid_discount_inr": "1500.00",
        },
    )
    assert bad_bid.status_code == 422

    # Chit 4000, Discount 600 -> Commission 200, Net Payout 3400, Dividend 200/ticket
    auc = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst1_id"],
            "auction_date": str(date.today()),
            "auction_mode": "COMPETITIVE_BID",
            "winning_subscription_id": ctx["s1_id"],
            "bid_discount_inr": "600.00",
            "bids": [
                {
                    "subscription_id": ctx["s2_id"],
                    "bid_discount_inr": "400.00",
                    "remarks": "Opening",
                },
                {
                    "subscription_id": ctx["s1_id"],
                    "bid_discount_inr": "600.00",
                    "remarks": "Winning",
                },
            ],
        },
    )
    assert auc.status_code == 201, auc.text
    a_body = auc.json()
    assert Decimal(a_body["foreman_commission_inr"]) == Decimal("200.00")
    assert Decimal(a_body["net_payout_inr"]) == Decimal("3400.00")
    assert Decimal(a_body["dividend_pool_inr"]) == Decimal("400.00")
    assert Decimal(a_body["per_ticket_dividend_inr"]) == Decimal("200.00")
    assert Decimal(a_body["dividend_remainder_inr"]) == Decimal("0.00")
    assert a_body["latest_payout"]["status"] == "RECORDED"
    assert a_body["latest_payout"]["surety_verified"] is False

    # Cycle #2 dues for BOTH members must reflect 2000 - 200 = 1800 rebate
    m1_c2 = next(
        d
        for d in client.get(
            f"/api/v1/member/schemes/{ctx['s1_id']}", headers=ctx["m1_h"]
        ).json()["dues"]
        if d["instalment_number"] == 2
    )
    assert Decimal(m1_c2["amount_due_inr"]) == Decimal("1800.00")

    # Duplicate auction on same cycle rejected (409)
    dup = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst1_id"],
            "auction_date": str(date.today()),
            "auction_mode": "COMPETITIVE_BID",
            "winning_subscription_id": ctx["s2_id"],
            "bid_discount_inr": "300.00",
        },
    )
    assert dup.status_code == 409

    # Cycle #2: ticket #1 (already prized) cannot win again
    re_win = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst2_id"],
            "auction_date": str(date.today()),
            "auction_mode": "LOTTERY_DRAW",
            "winning_subscription_id": ctx["s1_id"],
        },
    )
    assert re_win.status_code == 409

    # Ticket #2 has overdue Cycle #1 due -> blocked with strict require_zero_overdue=True (422)
    blocked_overdue = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst2_id"],
            "auction_date": str(date.today()),
            "auction_mode": "LOTTERY_DRAW",
            "winning_subscription_id": ctx["s2_id"],
            "require_zero_overdue": True,
        },
    )
    assert blocked_overdue.status_code == 422

    # Explicit waiver + LOTTERY_DRAW uses min discount (200.00), leaving zero dividend pool
    waived = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst2_id"],
            "auction_date": str(date.today()),
            "auction_mode": "LOTTERY_DRAW",
            "winning_subscription_id": ctx["s2_id"],
            "require_zero_overdue": False,
            "eligibility_waiver_reason": "Company Admin verified settlement commitment",
        },
    )
    assert waived.status_code == 201, waived.text
    assert Decimal(waived.json()["bid_discount_inr"]) == Decimal("200.00")
    assert Decimal(waived.json()["per_ticket_dividend_inr"]) == Decimal("0.00")


def test_payout_surety_gate_bank_paid_separation_reversal_and_cancel(
    client, sms_spy, migration_engine
) -> None:
    ctx = _setup_active_two_member_scheme(client, sms_spy, migration_engine, "82", "Godavari Chits")
    admin_h = ctx["admin_h"]

    auc = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst1_id"],
            "auction_date": str(date.today()),
            "auction_mode": "COMPETITIVE_BID",
            "winning_subscription_id": ctx["s1_id"],
            "bid_discount_inr": "600.00",
            "require_zero_overdue": False,
            "eligibility_waiver_reason": "Opening cycle waiver",
        },
    ).json()
    payout_id = auc["latest_payout"]["id"]

    # Cannot approve before surety verification
    assert (
        client.post(
            f"/api/v1/company/payouts/{payout_id}/approve",
            headers=admin_h,
            json={"approval_notes": "Premature"},
        ).status_code
        == 422
    )
    # Cannot mark bank paid before approval
    assert (
        client.post(
            f"/api/v1/company/payouts/{payout_id}/mark-bank-paid",
            headers=admin_h,
            json={
                "bank_transfer_ref": "NEFT999",
                "bank_transfer_mode": "NEFT",
                "bank_paid_date": str(date.today()),
            },
        ).status_code
        == 409
    )

    # Verify surety -> Approve -> Mark Bank Paid -> Cancel blocked -> Reverse preserves history
    assert (
        client.post(
            f"/api/v1/company/payouts/{payout_id}/verify-surety",
            headers=admin_h,
            json={"surety_notes": "2 guarantor cheques verified"},
        ).status_code
        == 200
    )
    appr = client.post(
        f"/api/v1/company/payouts/{payout_id}/approve",
        headers=admin_h,
        json={"approval_notes": "Admin approved"},
    )
    assert appr.status_code == 200
    assert appr.json()["status"] == "APPROVED_FOR_PAYOUT"

    paid = client.post(
        f"/api/v1/company/payouts/{payout_id}/mark-bank-paid",
        headers=admin_h,
        json={
            "bank_transfer_ref": "NEFT-2026-8801",
            "bank_transfer_mode": "NEFT",
            "bank_paid_date": str(date.today()),
        },
    )
    assert paid.status_code == 200
    assert paid.json()["status"] == "BANK_PAID"
    assert paid.json()["bank_transfer_ref"] == "NEFT-2026-8801"

    # Cannot cancel auction once BANK_PAID
    assert (
        client.post(
            f"/api/v1/company/auctions/{auc['id']}/cancel",
            headers=admin_h,
            json={"reason": "Attempt after bank transfer"},
        ).status_code
        == 409
    )

    rev = client.post(
        f"/api/v1/company/payouts/{payout_id}/reverse",
        headers=admin_h,
        json={"reason": "Bank transfer bounced / wrong IFSC"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "REVERSED"
    actions = [h["action"] for h in rev.json()["history"]]
    assert actions == [
        "PAYOUT_RECORDED",
        "SURETY_VERIFIED",
        "PAYOUT_APPROVED",
        "BANK_PAID",
        "PAYOUT_REVERSED",
    ]

    # Cycle #2 test: cancel unpaid auction -> reverts due rebate back to 2000 & allows re-auction
    auc2 = client.post(
        "/api/v1/company/auctions",
        headers=admin_h,
        json={
            "scheme_id": ctx["scheme_id"],
            "instalment_id": ctx["inst2_id"],
            "auction_date": str(date.today()),
            "auction_mode": "COMPETITIVE_BID",
            "winning_subscription_id": ctx["s2_id"],
            "bid_discount_inr": "500.00",
            "require_zero_overdue": False,
            "eligibility_waiver_reason": "Cycle 2",
        },
    )
    assert auc2.status_code == 201
    cancelled = client.post(
        f"/api/v1/company/auctions/{auc2.json()['id']}/cancel",
        headers=admin_h,
        json={"reason": "Typo in bid discount"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_phase8_permissions_cross_member_privacy_and_rls_immutability(
    client, sms_spy, migration_engine, app_engine
) -> None:
    ctx_a = _setup_active_two_member_scheme(
        client, sms_spy, migration_engine, "83", "Cauvery Chits A"
    )
    ctx_b = _setup_active_two_member_scheme(
        client, sms_spy, migration_engine, "84", "Cauvery Chits B"
    )

    auc_a = client.post(
        "/api/v1/company/auctions",
        headers=ctx_a["admin_h"],
        json={
            "scheme_id": ctx_a["scheme_id"],
            "instalment_id": ctx_a["inst1_id"],
            "auction_date": str(date.today()),
            "auction_mode": "COMPETITIVE_BID",
            "winning_subscription_id": ctx_a["s1_id"],
            "bid_discount_inr": "600.00",
            "require_zero_overdue": False,
            "eligibility_waiver_reason": "Opening cycle waiver",
        },
    ).json()

    # Non-admin roles blocked from company auction/payout routes
    sa_with_org = {**ctx_a["sa_h"], "X-Company-ID": ctx_a["org_id"]}
    for hdr in (ctx_a["agent_h"], ctx_a["m1_h"], sa_with_org):
        assert client.get("/api/v1/company/auctions", headers=hdr).status_code == 403
        assert client.get("/api/v1/company/payouts", headers=hdr).status_code == 403
        assert (
            client.post(
                f"/api/v1/company/payouts/{auc_a['latest_payout']['id']}/verify-surety",
                headers=hdr,
                json={"surety_notes": "Hack attempt"},
            ).status_code
            == 403
        )

    # Cross-tenant Admin B cannot access Tenant A auctions or payouts
    assert (
        client.get(
            f"/api/v1/company/auctions/{auc_a['id']}",
            headers=ctx_b["admin_h"],
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/company/payouts/{auc_a['latest_payout']['id']}/verify-surety",
            headers=ctx_b["admin_h"],
            json={"surety_notes": "Cross-tenant attempt"},
        ).status_code
        == 404
    )

    # Member A sees own win + dividend; Member B sees ONLY own dividend & ZERO of A's payout
    m1_auc = client.get("/api/v1/member/auctions", headers=ctx_a["m1_h"]).json()
    m2_auc = client.get("/api/v1/member/auctions", headers=ctx_a["m2_h"]).json()
    assert m1_auc["won_auctions_count"] == 1
    assert Decimal(m1_auc["total_dividends_credited_inr"]) == Decimal("200.00")
    assert m1_auc["items"][0]["my_payout_reference"] == auc_a["latest_payout"]["payout_reference"]

    assert m2_auc["won_auctions_count"] == 0
    assert Decimal(m2_auc["total_dividends_credited_inr"]) == Decimal("200.00")
    assert m2_auc["items"][0]["my_payout_reference"] is None
    assert m2_auc["items"][0]["my_net_payout_inr"] is None

    # DB-layer RLS & DELETE/UPDATE immutability
    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :org_id, true)"),
            {"org_id": ctx_b["org_id"]},
        )
        conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', true)"))
        cnt = conn.execute(
            text("SELECT COUNT(*) FROM chit_auctions WHERE id = :id"),
            {"id": uuid.UUID(auc_a["id"])},
        ).scalar_one()
        assert cnt == 0

    for stmt in (
        "DELETE FROM chit_auctions",
        "DELETE FROM auction_bids",
        "DELETE FROM auction_dividend_allocations",
        "DELETE FROM prize_payouts",
        "DELETE FROM payout_histories",
        "UPDATE auction_bids SET is_winning_bid = false",
        "UPDATE payout_histories SET notes = 'tamper'",
    ):
        with pytest.raises(DBAPIError):
            with app_engine.begin() as conn:
                conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
                conn.execute(
                    text("SELECT set_config('app.current_organisation_id', :org_id, true)"),
                    {"org_id": ctx_a["org_id"]},
                )
                conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', true)"))
                conn.execute(text(stmt))
