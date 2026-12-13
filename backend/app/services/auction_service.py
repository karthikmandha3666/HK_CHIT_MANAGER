"""Service layer for Phase 8 chit auctions, dividend calculations, and prize payouts."""

import uuid
from datetime import UTC, date, datetime
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.tenancy import TenantContext
from app.models.auction import (
    AuctionBid,
    AuctionDividendAllocation,
    ChitAuction,
    PayoutHistory,
    PrizePayout,
)
from app.models.directory import MemberProfile
from app.models.enums import (
    AuctionMode,
    AuctionStatus,
    DueStatus,
    PayoutStatus,
    SchemeStatus,
    SubscriptionStatus,
)
from app.models.ledger import ApprovedPayment, ApprovedPaymentAllocation, MemberNotification
from app.models.organisation import OrganisationBranch
from app.models.scheme import (
    ChitScheme,
    ChitSchemeVersion,
    SchemeInstalment,
    SchemeSubscription,
    SubscriptionDue,
)
from app.schemas.auction import (
    AuctionBidOut,
    AuctionCancelIn,
    AuctionDividendAllocationOut,
    AuctionRecordCreateIn,
    AuctionScheduleCycleOut,
    ChitAuctionListOut,
    ChitAuctionOut,
    EligibleSubscriberOut,
    EligibleSubscribersResponseOut,
    MemberOwnAuctionItemOut,
    MemberOwnAuctionSummaryOut,
    PayoutApproveIn,
    PayoutBankPaidIn,
    PayoutHistoryOut,
    PayoutReverseIn,
    PayoutSuretyVerifyIn,
    PrizePayoutListOut,
    PrizePayoutOut,
    SchemeAuctionReportOut,
    SchemeAuctionReportRowOut,
)
from app.services.audit_service import record_audit_event

TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _gen_ref(prefix: str) -> str:
    return f"{prefix}-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _advisory_lock(db: Session, key: str) -> None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": key},
    )


def _approved_paid_map(db: Session, due_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    if not due_ids:
        return {}
    rows = db.execute(
        select(
            ApprovedPaymentAllocation.subscription_due_id,
            func.coalesce(func.sum(ApprovedPaymentAllocation.allocated_amount_inr), 0),
        )
        .join(ApprovedPayment, ApprovedPayment.id == ApprovedPaymentAllocation.approved_payment_id)
        .where(
            ApprovedPaymentAllocation.subscription_due_id.in_(due_ids),
            ApprovedPaymentAllocation.is_reversed.is_(False),
            ApprovedPayment.is_reversed.is_(False),
        )
        .group_by(ApprovedPaymentAllocation.subscription_due_id)
    ).all()
    return {due_id: _q2(Decimal(total)) for due_id, total in rows}


def _overdue_stats_for_subscriptions(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    scheme_id: uuid.UUID,
    current_instalment_number: int,
    as_of_date: date,
    subscription_ids: list[uuid.UUID],
) -> dict[uuid.UUID, tuple[int, Decimal]]:
    if not subscription_ids:
        return {}
    dues = list(
        db.scalars(
            select(SubscriptionDue).where(
                SubscriptionDue.organisation_id == organisation_id,
                SubscriptionDue.scheme_id == scheme_id,
                SubscriptionDue.subscription_id.in_(subscription_ids),
                SubscriptionDue.status.notin_(
                    [DueStatus.APPROVED, DueStatus.WAIVED, DueStatus.CANCELLED]
                ),
            )
        )
    )
    paid_map = _approved_paid_map(db, [d.id for d in dues])
    stats: dict[uuid.UUID, tuple[int, Decimal]] = {
        sid: (0, Decimal("0.00")) for sid in subscription_ids
    }
    for d in dues:
        is_past_cycle = d.instalment_number < current_instalment_number
        is_past_date = d.instalment_number <= current_instalment_number and d.due_date < as_of_date
        if not (is_past_cycle or is_past_date):
            continue
        remaining = max(
            Decimal("0.00"), Decimal(d.amount_due_inr) - paid_map.get(d.id, Decimal("0.00"))
        )
        if remaining > Decimal("0.00"):
            cnt, amt = stats[d.subscription_id]
            stats[d.subscription_id] = (cnt + 1, _q2(amt + remaining))
    return stats


def _resolve_discount_pair(
    *,
    chit_value_inr: Decimal,
    min_pct: Decimal,
    max_pct: Decimal,
    bid_discount_percent: Decimal | None,
    bid_discount_inr: Decimal | None,
    mode: AuctionMode,
) -> tuple[Decimal, Decimal]:
    min_inr = _q2(chit_value_inr * min_pct / Decimal("100"))
    max_inr = _q2(chit_value_inr * max_pct / Decimal("100"))

    if bid_discount_inr is not None:
        amt = _q2(Decimal(bid_discount_inr))
        pct = ((amt / chit_value_inr) * Decimal("100")).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    elif bid_discount_percent is not None:
        pct = _q2(Decimal(bid_discount_percent))
        amt = _q2(chit_value_inr * pct / Decimal("100"))
    elif mode == AuctionMode.LOTTERY_DRAW:
        pct = _q2(min_pct)
        amt = min_inr
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Competitive auction requires winning bid_discount_percent or bid_discount_inr.",
        )

    if amt < min_inr or amt > max_inr:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Bid discount INR {amt} is outside scheme version range "
                f"[INR {min_inr} ({min_pct}%), INR {max_inr} ({max_pct}%)]."
            ),
        )
    if pct > Decimal("40.00"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Bid discount percentage cannot exceed 40.00%.",
        )
    return pct, amt


def _serialize_payout(
    db: Session,
    payout: PrizePayout,
    *,
    include_history: bool = False,
) -> PrizePayoutOut:
    scheme = db.scalar(select(ChitScheme).where(ChitScheme.id == payout.scheme_id))
    auction = db.scalar(select(ChitAuction).where(ChitAuction.id == payout.auction_id))
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == payout.winning_member_id))
    branch = (
        db.scalar(select(OrganisationBranch).where(OrganisationBranch.id == payout.branch_id))
        if payout.branch_id
        else None
    )
    history_out: list[PayoutHistoryOut] = []
    if include_history:
        rows = list(
            db.scalars(
                select(PayoutHistory)
                .where(PayoutHistory.payout_id == payout.id)
                .order_by(PayoutHistory.acted_at.asc())
            )
        )
        history_out = [
            PayoutHistoryOut(
                id=h.id,
                action=h.action,
                previous_status=h.previous_status,
                new_status=h.new_status,
                notes=h.notes,
                acted_by_user_id=h.acted_by_user_id,
                acted_at=h.acted_at,
            )
            for h in rows
        ]

    return PrizePayoutOut(
        id=payout.id,
        organisation_id=payout.organisation_id,
        branch_id=payout.branch_id,
        branch_name=branch.name if branch else None,
        auction_id=payout.auction_id,
        auction_reference=auction.auction_reference if auction else "",
        scheme_id=payout.scheme_id,
        scheme_code=scheme.scheme_code if scheme else "",
        scheme_name=scheme.name if scheme else "",
        instalment_number=auction.instalment_number if auction else 0,
        winning_subscription_id=payout.winning_subscription_id,
        winning_ticket_number=auction.winning_ticket_number if auction else 0,
        winning_member_id=payout.winning_member_id,
        winning_member_code=member.member_code if member else "",
        winning_member_name=member.full_name if member else "",
        payout_reference=payout.payout_reference,
        gross_chit_value_inr=Decimal(payout.gross_chit_value_inr),
        bid_discount_inr=Decimal(payout.bid_discount_inr),
        foreman_commission_inr=Decimal(payout.foreman_commission_inr),
        other_deductions_inr=Decimal(payout.other_deductions_inr),
        net_payout_inr=Decimal(payout.net_payout_inr),
        status=payout.status,
        surety_verified=payout.surety_verified,
        surety_notes=payout.surety_notes,
        surety_verified_at=payout.surety_verified_at,
        approved_at=payout.approved_at,
        approval_notes=payout.approval_notes,
        bank_transfer_ref=payout.bank_transfer_ref,
        bank_transfer_mode=payout.bank_transfer_mode,
        bank_paid_date=payout.bank_paid_date,
        bank_paid_at=payout.bank_paid_at,
        reversal_reason=payout.reversal_reason,
        reversed_at=payout.reversed_at,
        history=history_out,
        created_at=payout.created_at,
    )


def _serialize_auction(
    db: Session,
    auction: ChitAuction,
    *,
    include_details: bool = False,
) -> ChitAuctionOut:
    scheme = db.scalar(select(ChitScheme).where(ChitScheme.id == auction.scheme_id))
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == auction.winning_member_id))
    branch = (
        db.scalar(select(OrganisationBranch).where(OrganisationBranch.id == auction.branch_id))
        if auction.branch_id
        else None
    )
    payout = db.scalar(
        select(PrizePayout)
        .where(PrizePayout.auction_id == auction.id)
        .order_by(PrizePayout.created_at.desc())
    )
    bids_out: list[AuctionBidOut] = []
    divs_out: list[AuctionDividendAllocationOut] = []

    if include_details:
        bid_rows = db.execute(
            select(AuctionBid, MemberProfile)
            .join(MemberProfile, MemberProfile.id == AuctionBid.member_id)
            .where(AuctionBid.auction_id == auction.id)
            .order_by(AuctionBid.is_winning_bid.desc(), AuctionBid.bid_discount_inr.desc())
        ).all()
        bids_out = [
            AuctionBidOut(
                id=b.id,
                subscription_id=b.subscription_id,
                member_id=b.member_id,
                member_code=mp.member_code,
                member_name=mp.full_name,
                ticket_number=b.ticket_number,
                bid_discount_percent=Decimal(b.bid_discount_percent),
                bid_discount_inr=Decimal(b.bid_discount_inr),
                is_winning_bid=b.is_winning_bid,
                remarks=b.remarks,
                entered_at=b.entered_at,
            )
            for b, mp in bid_rows
        ]
        div_rows = db.execute(
            select(AuctionDividendAllocation, MemberProfile)
            .join(MemberProfile, MemberProfile.id == AuctionDividendAllocation.member_id)
            .where(AuctionDividendAllocation.auction_id == auction.id)
            .order_by(AuctionDividendAllocation.ticket_number.asc())
        ).all()
        divs_out = [
            AuctionDividendAllocationOut(
                id=d.id,
                subscription_id=d.subscription_id,
                member_id=d.member_id,
                member_code=mp.member_code,
                member_name=mp.full_name,
                ticket_number=d.ticket_number,
                target_due_id=d.target_due_id,
                dividend_amount_inr=Decimal(d.dividend_amount_inr),
                applied_to_next_due=d.applied_to_next_due,
                reversed=d.reversed,
            )
            for d, mp in div_rows
        ]

    return ChitAuctionOut(
        id=auction.id,
        organisation_id=auction.organisation_id,
        branch_id=auction.branch_id,
        branch_name=branch.name if branch else None,
        scheme_id=auction.scheme_id,
        scheme_code=scheme.scheme_code if scheme else "",
        scheme_name=scheme.name if scheme else "",
        scheme_version_id=auction.scheme_version_id,
        instalment_id=auction.instalment_id,
        instalment_number=auction.instalment_number,
        auction_reference=auction.auction_reference,
        auction_date=auction.auction_date,
        auction_mode=auction.auction_mode,
        status=auction.status,
        winning_subscription_id=auction.winning_subscription_id,
        winning_member_id=auction.winning_member_id,
        winning_member_code=member.member_code if member else "",
        winning_member_name=member.full_name if member else "",
        winning_ticket_number=auction.winning_ticket_number,
        chit_value_inr=Decimal(auction.chit_value_inr),
        bid_discount_percent=Decimal(auction.bid_discount_percent),
        bid_discount_inr=Decimal(auction.bid_discount_inr),
        foreman_commission_percent=Decimal(auction.foreman_commission_percent),
        foreman_commission_inr=Decimal(auction.foreman_commission_inr),
        net_payout_inr=Decimal(auction.net_payout_inr),
        dividend_pool_inr=Decimal(auction.dividend_pool_inr),
        per_ticket_dividend_inr=Decimal(auction.per_ticket_dividend_inr),
        dividend_remainder_inr=Decimal(auction.dividend_remainder_inr),
        subscriber_count_snapshot=auction.subscriber_count_snapshot,
        dividend_target_instalment_number=auction.dividend_target_instalment_number,
        require_zero_overdue_applied=auction.require_zero_overdue_applied,
        eligibility_waiver_reason=auction.eligibility_waiver_reason,
        notes=auction.notes,
        recorded_at=auction.recorded_at,
        cancelled_at=auction.cancelled_at,
        cancellation_reason=auction.cancellation_reason,
        latest_payout=_serialize_payout(db, payout, include_history=include_details)
        if payout
        else None,
        bids=bids_out,
        dividends=divs_out,
    )


def get_auction_schedule(
    db: Session,
    *,
    ctx: TenantContext,
    scheme_id: uuid.UUID,
) -> list[AuctionScheduleCycleOut]:
    scheme = db.scalar(
        select(ChitScheme).where(
            ChitScheme.organisation_id == ctx.organisation.id,
            ChitScheme.id == scheme_id,
        )
    )
    if scheme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chit scheme not found.")

    instalments = list(
        db.scalars(
            select(SchemeInstalment)
            .where(
                SchemeInstalment.organisation_id == ctx.organisation.id,
                SchemeInstalment.scheme_id == scheme_id,
            )
            .order_by(SchemeInstalment.instalment_number.asc())
        )
    )
    active_auctions = db.execute(
        select(ChitAuction, MemberProfile)
        .join(MemberProfile, MemberProfile.id == ChitAuction.winning_member_id)
        .where(
            ChitAuction.organisation_id == ctx.organisation.id,
            ChitAuction.scheme_id == scheme_id,
            ChitAuction.status != AuctionStatus.CANCELLED,
        )
    ).all()
    by_inst = {auc.instalment_id: (auc, mp) for auc, mp in active_auctions}

    out: list[AuctionScheduleCycleOut] = []
    for inst in instalments:
        match = by_inst.get(inst.id)
        auc, mp = match if match else (None, None)
        out.append(
            AuctionScheduleCycleOut(
                instalment_id=inst.id,
                instalment_number=inst.instalment_number,
                due_date=inst.due_date,
                scheduled_amount_inr=Decimal(inst.scheduled_amount_inr),
                auction_id=auc.id if auc else None,
                auction_reference=auc.auction_reference if auc else None,
                auction_status=auc.status if auc else None,
                winning_ticket_number=auc.winning_ticket_number if auc else None,
                winning_member_name=mp.full_name if mp else None,
                net_payout_inr=Decimal(auc.net_payout_inr) if auc else None,
                per_ticket_dividend_inr=Decimal(auc.per_ticket_dividend_inr) if auc else None,
            )
        )
    return out


def get_eligible_subscribers(
    db: Session,
    *,
    ctx: TenantContext,
    scheme_id: uuid.UUID,
    instalment_id: uuid.UUID,
) -> EligibleSubscribersResponseOut:
    scheme = db.scalar(
        select(ChitScheme).where(
            ChitScheme.organisation_id == ctx.organisation.id,
            ChitScheme.id == scheme_id,
        )
    )
    if scheme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chit scheme not found.")
    if scheme.status != SchemeStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Auction eligibility requires an ACTIVE chit scheme.",
        )

    inst = db.scalar(
        select(SchemeInstalment).where(
            SchemeInstalment.organisation_id == ctx.organisation.id,
            SchemeInstalment.scheme_id == scheme_id,
            SchemeInstalment.id == instalment_id,
        )
    )
    if inst is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Scheme instalment not found."
        )

    version = db.scalar(
        select(ChitSchemeVersion).where(
            ChitSchemeVersion.organisation_id == ctx.organisation.id,
            ChitSchemeVersion.id == inst.scheme_version_id,
        )
    )
    assert version is not None

    existing = db.scalar(
        select(ChitAuction.id).where(
            ChitAuction.organisation_id == ctx.organisation.id,
            ChitAuction.scheme_id == scheme_id,
            ChitAuction.instalment_id == instalment_id,
            ChitAuction.status != AuctionStatus.CANCELLED,
        )
    )

    subs_rows = db.execute(
        select(SchemeSubscription, MemberProfile)
        .join(MemberProfile, MemberProfile.id == SchemeSubscription.member_id)
        .where(
            SchemeSubscription.organisation_id == ctx.organisation.id,
            SchemeSubscription.scheme_id == scheme_id,
            SchemeSubscription.status == SubscriptionStatus.ACTIVE,
        )
        .order_by(SchemeSubscription.ticket_number.asc())
    ).all()

    overdue_stats = _overdue_stats_for_subscriptions(
        db,
        organisation_id=ctx.organisation.id,
        scheme_id=scheme_id,
        current_instalment_number=inst.instalment_number,
        as_of_date=date.today(),
        subscription_ids=[s.id for s, _ in subs_rows],
    )

    eligible: list[EligibleSubscriberOut] = []
    for sub, mp in subs_rows:
        cnt, amt = overdue_stats.get(sub.id, (0, Decimal("0.00")))
        if sub.is_prized:
            continue
        eligible.append(
            EligibleSubscriberOut(
                subscription_id=sub.id,
                member_id=mp.id,
                member_code=mp.member_code,
                member_name=mp.full_name,
                ticket_number=sub.ticket_number,
                is_prized=sub.is_prized,
                overdue_dues_count=cnt,
                overdue_amount_inr=amt,
                is_eligible_strict=(not sub.is_prized and cnt == 0),
            )
        )

    chit_val = Decimal(version.chit_value_inr)
    min_pct = Decimal(version.min_bid_discount_percent)
    max_pct = Decimal(version.max_bid_discount_percent)
    return EligibleSubscribersResponseOut(
        scheme_id=scheme.id,
        scheme_code=scheme.scheme_code,
        scheme_name=scheme.name,
        instalment_id=inst.id,
        instalment_number=inst.instalment_number,
        due_date=inst.due_date,
        scheme_version_number=version.version_number,
        chit_value_inr=chit_val,
        subscriber_count=version.subscriber_count,
        foreman_commission_percent=Decimal(version.foreman_commission_percent),
        min_bid_discount_percent=min_pct,
        max_bid_discount_percent=max_pct,
        min_bid_discount_inr=_q2(chit_val * min_pct / Decimal("100")),
        max_bid_discount_inr=_q2(chit_val * max_pct / Decimal("100")),
        already_auctioned=existing is not None,
        eligible_subscribers=eligible,
    )


def record_auction(
    db: Session,
    *,
    ctx: TenantContext,
    payload: AuctionRecordCreateIn,
    request_ip: str | None = None,
) -> ChitAuctionOut:
    _advisory_lock(db, f"auction:{ctx.organisation.id}:{payload.scheme_id}:{payload.instalment_id}")

    scheme = db.scalar(
        select(ChitScheme).where(
            ChitScheme.organisation_id == ctx.organisation.id,
            ChitScheme.id == payload.scheme_id,
        )
    )
    if scheme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chit scheme not found.")
    if scheme.status != SchemeStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only ACTIVE chit schemes can conduct auctions.",
        )

    inst = db.scalar(
        select(SchemeInstalment).where(
            SchemeInstalment.organisation_id == ctx.organisation.id,
            SchemeInstalment.scheme_id == scheme.id,
            SchemeInstalment.id == payload.instalment_id,
        )
    )
    if inst is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Scheme instalment cycle not found."
        )

    duplicate = db.scalar(
        select(ChitAuction).where(
            ChitAuction.organisation_id == ctx.organisation.id,
            ChitAuction.scheme_id == scheme.id,
            ChitAuction.instalment_id == inst.id,
            ChitAuction.status != AuctionStatus.CANCELLED,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Instalment cycle #{inst.instalment_number} already has active auction "
                f"{duplicate.auction_reference}."
            ),
        )

    version = db.scalar(
        select(ChitSchemeVersion).where(
            ChitSchemeVersion.organisation_id == ctx.organisation.id,
            ChitSchemeVersion.id == inst.scheme_version_id,
        )
    )
    assert version is not None

    active_subs = list(
        db.scalars(
            select(SchemeSubscription)
            .where(
                SchemeSubscription.organisation_id == ctx.organisation.id,
                SchemeSubscription.scheme_id == scheme.id,
                SchemeSubscription.status == SubscriptionStatus.ACTIVE,
            )
            .order_by(SchemeSubscription.ticket_number.asc())
        )
    )
    if len(active_subs) != version.subscriber_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Cannot conduct auction until all {version.subscriber_count} subscriber tickets "
                f"are active (currently {len(active_subs)})."
            ),
        )

    sub_by_id = {s.id: s for s in active_subs}
    winning_sub = sub_by_id.get(payload.winning_subscription_id)
    if winning_sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected winning subscription is not an active ticket in this scheme.",
        )
    if winning_sub.is_prized:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Ticket #{winning_sub.ticket_number} is already PRIZED in cycle "
                f"#{winning_sub.prized_instalment_number}."
            ),
        )

    overdue_stats = _overdue_stats_for_subscriptions(
        db,
        organisation_id=ctx.organisation.id,
        scheme_id=scheme.id,
        current_instalment_number=inst.instalment_number,
        as_of_date=payload.auction_date,
        subscription_ids=[s.id for s in active_subs],
    )
    win_overdue_cnt, win_overdue_amt = overdue_stats.get(winning_sub.id, (0, Decimal("0.00")))
    if win_overdue_cnt > 0:
        if payload.require_zero_overdue:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Ticket #{winning_sub.ticket_number} has {win_overdue_cnt} overdue unpaid "
                    f"dues (INR {win_overdue_amt}) and needs an explicit waiver reason."
                ),
            )
        if (
            not payload.eligibility_waiver_reason
            or len(payload.eligibility_waiver_reason.strip()) < 5
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    "Waiving overdue-dues eligibility requires an explicit "
                    "eligibility_waiver_reason."
                ),
            )

    chit_val = Decimal(version.chit_value_inr)
    min_pct = Decimal(version.min_bid_discount_percent)
    max_pct = Decimal(version.max_bid_discount_percent)
    comm_pct = Decimal(version.foreman_commission_percent)

    bid_pct, bid_inr = _resolve_discount_pair(
        chit_value_inr=chit_val,
        min_pct=min_pct,
        max_pct=max_pct,
        bid_discount_percent=payload.bid_discount_percent,
        bid_discount_inr=payload.bid_discount_inr,
        mode=payload.auction_mode,
    )

    if payload.other_deductions_inr > (chit_val - bid_inr):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="other_deductions_inr cannot exceed gross prize amount after bid discount.",
        )

    # Standard Indian Chit Funds Act calculation:
    # Net Prize Payout (before optional deductions) = Chit Value - Bid Discount
    # Foreman Commission = Chit Value * (foreman_commission_percent / 100)
    # Dividend Pool = max(0, Bid Discount - Foreman Commission) split across all subscriber tickets
    foreman_commission_inr = _q2(chit_val * comm_pct / Decimal("100"))
    net_prize_gross = _q2(chit_val - bid_inr)
    net_payout_inr = _q2(net_prize_gross - _q2(payload.other_deductions_inr))
    dividend_pool_inr = max(Decimal("0.00"), _q2(bid_inr - foreman_commission_inr))
    sub_count = int(version.subscriber_count)
    per_ticket_div = (dividend_pool_inr / Decimal(sub_count)).quantize(TWO_DP, rounding=ROUND_DOWN)
    dividend_remainder = _q2(dividend_pool_inr - _q2(per_ticket_div * Decimal(sub_count)))

    next_inst_num = (
        inst.instalment_number + 1 if inst.instalment_number < version.duration_months else None
    )

    auction = ChitAuction(
        organisation_id=ctx.organisation.id,
        branch_id=scheme.branch_id,
        scheme_id=scheme.id,
        scheme_version_id=version.id,
        instalment_id=inst.id,
        winning_subscription_id=winning_sub.id,
        winning_member_id=winning_sub.member_id,
        auction_reference=_gen_ref("AUC"),
        instalment_number=inst.instalment_number,
        winning_ticket_number=winning_sub.ticket_number,
        auction_date=payload.auction_date,
        auction_mode=payload.auction_mode,
        status=AuctionStatus.COMPLETED,
        chit_value_inr=chit_val,
        bid_discount_percent=bid_pct,
        bid_discount_inr=bid_inr,
        foreman_commission_percent=comm_pct,
        foreman_commission_inr=foreman_commission_inr,
        net_payout_inr=net_payout_inr,
        dividend_pool_inr=dividend_pool_inr,
        per_ticket_dividend_inr=per_ticket_div,
        dividend_remainder_inr=dividend_remainder,
        subscriber_count_snapshot=sub_count,
        dividend_target_instalment_number=next_inst_num,
        require_zero_overdue_applied=payload.require_zero_overdue,
        eligibility_waiver_reason=(
            payload.eligibility_waiver_reason.strip() if payload.eligibility_waiver_reason else None
        ),
        notes=payload.notes.strip() if payload.notes else None,
        recorded_by_user_id=ctx.user.id,
    )
    db.add(auction)
    db.flush()

    # Record bid logs; always guarantee winning bid log exists
    has_win_bid_logged = False
    for bid_in in payload.bids:
        b_sub = sub_by_id.get(bid_in.subscription_id)
        if b_sub is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Bid entry references an invalid subscription.",
            )
        b_pct, b_inr = _resolve_discount_pair(
            chit_value_inr=chit_val,
            min_pct=min_pct,
            max_pct=max_pct,
            bid_discount_percent=bid_in.bid_discount_percent,
            bid_discount_inr=bid_in.bid_discount_inr,
            mode=payload.auction_mode,
        )
        if b_inr > bid_inr:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Competitor bid discount cannot exceed winning bid discount.",
            )
        is_win = b_sub.id == winning_sub.id and b_inr == bid_inr
        if is_win:
            has_win_bid_logged = True
        db.add(
            AuctionBid(
                organisation_id=ctx.organisation.id,
                auction_id=auction.id,
                subscription_id=b_sub.id,
                member_id=b_sub.member_id,
                ticket_number=b_sub.ticket_number,
                bid_discount_percent=b_pct,
                bid_discount_inr=b_inr,
                is_winning_bid=is_win,
                remarks=bid_in.remarks.strip() if bid_in.remarks else None,
                entered_by_user_id=ctx.user.id,
            )
        )

    if not has_win_bid_logged:
        db.add(
            AuctionBid(
                organisation_id=ctx.organisation.id,
                auction_id=auction.id,
                subscription_id=winning_sub.id,
                member_id=winning_sub.member_id,
                ticket_number=winning_sub.ticket_number,
                bid_discount_percent=bid_pct,
                bid_discount_inr=bid_inr,
                is_winning_bid=True,
                remarks="Winning auction record",
                entered_by_user_id=ctx.user.id,
            )
        )

    # Mark winning subscription prized
    winning_sub.is_prized = True
    winning_sub.prized_instalment_number = inst.instalment_number

    # Allocate dividend across ALL active subscriber tickets & apply to next cycle due
    next_dues_by_sub: dict[uuid.UUID, SubscriptionDue] = {}
    paid_next_map: dict[uuid.UUID, Decimal] = {}
    if next_inst_num is not None:
        next_dues = list(
            db.scalars(
                select(SubscriptionDue).where(
                    SubscriptionDue.organisation_id == ctx.organisation.id,
                    SubscriptionDue.scheme_id == scheme.id,
                    SubscriptionDue.instalment_number == next_inst_num,
                )
            )
        )
        next_dues_by_sub = {d.subscription_id: d for d in next_dues}
        paid_next_map = _approved_paid_map(db, [d.id for d in next_dues])

    member_ids = list({s.member_id for s in active_subs})
    member_user_map = dict(
        db.execute(
            select(MemberProfile.id, MemberProfile.user_id).where(MemberProfile.id.in_(member_ids))
        ).all()
    )

    for sub in active_subs:
        target_due = next_dues_by_sub.get(sub.id)
        applied = False
        if (
            target_due is not None
            and per_ticket_div > Decimal("0.00")
            and target_due.status in (DueStatus.PENDING, DueStatus.DUE, DueStatus.PARTIALLY_PAID)
        ):
            already_paid = paid_next_map.get(target_due.id, Decimal("0.00"))
            proposed_rebate = _q2(Decimal(target_due.dividend_rebate_inr) + per_ticket_div)
            floor_due = max(
                already_paid, _q2(Decimal(target_due.base_due_amount_inr) - proposed_rebate)
            )
            target_due.dividend_rebate_inr = proposed_rebate
            target_due.amount_due_inr = floor_due
            if floor_due <= already_paid and already_paid > Decimal("0.00"):
                target_due.status = DueStatus.APPROVED
            applied = True

        db.add(
            AuctionDividendAllocation(
                organisation_id=ctx.organisation.id,
                auction_id=auction.id,
                subscription_id=sub.id,
                member_id=sub.member_id,
                target_due_id=target_due.id if target_due else None,
                ticket_number=sub.ticket_number,
                dividend_amount_inr=per_ticket_div,
                applied_to_next_due=applied,
                reversed=False,
            )
        )

        # Notify member privately about their own dividend
        if per_ticket_div > Decimal("0.00"):
            db.add(
                MemberNotification(
                    organisation_id=ctx.organisation.id,
                    member_id=sub.member_id,
                    user_id=member_user_map.get(sub.member_id),
                    category="AUCTION_DIVIDEND",
                    title=f"Auction #{inst.instalment_number} Dividend Credited",
                    body=(
                        f"Scheme {scheme.scheme_code} Ticket #{sub.ticket_number}: "
                        f"Dividend of INR {per_ticket_div} "
                        + (
                            f"applied to Cycle #{next_inst_num}."
                            if applied
                            else "recorded on auction ledger."
                        )
                    ),
                    related_resource_type="chit_auction",
                    related_resource_id=str(auction.id),
                )
            )

    payout = PrizePayout(
        organisation_id=ctx.organisation.id,
        branch_id=scheme.branch_id,
        auction_id=auction.id,
        scheme_id=scheme.id,
        winning_subscription_id=winning_sub.id,
        winning_member_id=winning_sub.member_id,
        payout_reference=_gen_ref("PAY"),
        gross_chit_value_inr=chit_val,
        bid_discount_inr=bid_inr,
        foreman_commission_inr=foreman_commission_inr,
        other_deductions_inr=_q2(payload.other_deductions_inr),
        net_payout_inr=net_payout_inr,
        status=PayoutStatus.RECORDED,
        surety_verified=False,
    )
    db.add(payout)
    db.flush()

    db.add(
        PayoutHistory(
            organisation_id=ctx.organisation.id,
            payout_id=payout.id,
            action="PAYOUT_RECORDED",
            previous_status=None,
            new_status=PayoutStatus.RECORDED,
            notes=f"Initial prize payout obligation recorded from {auction.auction_reference}",
            acted_by_user_id=ctx.user.id,
        )
    )

    db.add(
        MemberNotification(
            organisation_id=ctx.organisation.id,
            member_id=winning_sub.member_id,
            user_id=member_user_map.get(winning_sub.member_id),
            category="PRIZE_PAYOUT",
            title=f"Cycle #{inst.instalment_number} Prize Winner Recorded",
            body=(
                f"Ticket #{winning_sub.ticket_number} won {scheme.scheme_code} "
                f"Cycle #{inst.instalment_number} (Net Payout INR {net_payout_inr}, "
                f"Ref {payout.payout_reference}). Surety verification pending."
            ),
            related_resource_type="prize_payout",
            related_resource_id=str(payout.id),
        )
    )

    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="AUCTION_RECORDED",
        resource_type="chit_auction",
        resource_id=str(auction.id),
        ip_address=request_ip,
        details={
            "auction_reference": auction.auction_reference,
            "scheme_id": str(scheme.id),
            "instalment_number": inst.instalment_number,
            "winning_ticket_number": winning_sub.ticket_number,
            "bid_discount_inr": str(bid_inr),
            "net_payout_inr": str(net_payout_inr),
            "per_ticket_dividend_inr": str(per_ticket_div),
            "require_zero_overdue": payload.require_zero_overdue,
        },
    )
    db.flush()
    db.refresh(auction)
    out = _serialize_auction(db, auction, include_details=True)
    db.commit()
    return out


def list_auctions(
    db: Session,
    *,
    ctx: TenantContext,
    scheme_id: uuid.UUID | None = None,
    status_filter: AuctionStatus | None = None,
) -> ChitAuctionListOut:
    query = select(ChitAuction).where(ChitAuction.organisation_id == ctx.organisation.id)
    if scheme_id is not None:
        query = query.where(ChitAuction.scheme_id == scheme_id)
    if status_filter is not None:
        query = query.where(ChitAuction.status == status_filter)
    rows = list(
        db.scalars(query.order_by(ChitAuction.auction_date.desc(), ChitAuction.created_at.desc()))
    )
    return ChitAuctionListOut(
        items=[_serialize_auction(db, a, include_details=False) for a in rows],
        total=len(rows),
    )


def get_auction_detail(db: Session, *, ctx: TenantContext, auction_id: uuid.UUID) -> ChitAuctionOut:
    auction = db.scalar(
        select(ChitAuction).where(
            ChitAuction.organisation_id == ctx.organisation.id,
            ChitAuction.id == auction_id,
        )
    )
    if auction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Auction record not found."
        )
    return _serialize_auction(db, auction, include_details=True)


def cancel_auction(
    db: Session,
    *,
    ctx: TenantContext,
    auction_id: uuid.UUID,
    payload: AuctionCancelIn,
    request_ip: str | None = None,
) -> ChitAuctionOut:
    _advisory_lock(db, f"auction-cancel:{ctx.organisation.id}:{auction_id}")
    auction = db.scalar(
        select(ChitAuction).where(
            ChitAuction.organisation_id == ctx.organisation.id,
            ChitAuction.id == auction_id,
        )
    )
    if auction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Auction record not found."
        )
    if auction.status == AuctionStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Auction is already cancelled.",
        )

    payout = db.scalar(
        select(PrizePayout).where(
            PrizePayout.organisation_id == ctx.organisation.id,
            PrizePayout.auction_id == auction.id,
            PrizePayout.status != PayoutStatus.REVERSED,
        )
    )
    if payout is not None and payout.status == PayoutStatus.BANK_PAID:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot cancel auction after bank transfer is marked paid; "
                "reverse payout first."
            ),
        )

    if payout is not None:
        prev_status = payout.status
        payout.status = PayoutStatus.REVERSED
        payout.reversed_by_user_id = ctx.user.id
        payout.reversed_at = datetime.now(UTC)
        payout.reversal_reason = f"Auction cancelled: {payload.reason.strip()}"
        db.add(
            PayoutHistory(
                organisation_id=ctx.organisation.id,
                payout_id=payout.id,
                action="PAYOUT_REVERSED",
                previous_status=prev_status,
                new_status=PayoutStatus.REVERSED,
                notes=f"Reversed on auction cancellation: {payload.reason.strip()}",
                acted_by_user_id=ctx.user.id,
            )
        )

    winning_sub = db.scalar(
        select(SchemeSubscription).where(SchemeSubscription.id == auction.winning_subscription_id)
    )
    if winning_sub is not None:
        winning_sub.is_prized = False
        winning_sub.prized_instalment_number = None

    div_rows = list(
        db.scalars(
            select(AuctionDividendAllocation).where(
                AuctionDividendAllocation.organisation_id == ctx.organisation.id,
                AuctionDividendAllocation.auction_id == auction.id,
            )
        )
    )
    target_due_ids = [d.target_due_id for d in div_rows if d.target_due_id is not None]
    dues_map = (
        {
            due.id: due
            for due in db.scalars(
                select(SubscriptionDue).where(SubscriptionDue.id.in_(target_due_ids))
            )
        }
        if target_due_ids
        else {}
    )
    paid_map = _approved_paid_map(db, target_due_ids)

    for div in div_rows:
        if div.applied_to_next_due and div.target_due_id in dues_map:
            due = dues_map[div.target_due_id]
            new_rebate = max(
                Decimal("0.00"),
                _q2(Decimal(due.dividend_rebate_inr) - Decimal(div.dividend_amount_inr)),
            )
            due.dividend_rebate_inr = new_rebate
            already_paid = paid_map.get(due.id, Decimal("0.00"))
            due.amount_due_inr = max(
                already_paid, _q2(Decimal(due.base_due_amount_inr) - new_rebate)
            )
            if due.status == DueStatus.APPROVED and due.amount_due_inr > already_paid:
                due.status = DueStatus.PARTIALLY_PAID if already_paid > 0 else DueStatus.DUE
        div.reversed = True

    auction.status = AuctionStatus.CANCELLED
    auction.cancelled_by_user_id = ctx.user.id
    auction.cancelled_at = datetime.now(UTC)
    auction.cancellation_reason = payload.reason.strip()

    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="AUCTION_CANCELLED",
        resource_type="chit_auction",
        resource_id=str(auction.id),
        ip_address=request_ip,
        details={"auction_reference": auction.auction_reference, "reason": payload.reason.strip()},
    )
    db.flush()
    db.refresh(auction)
    out = _serialize_auction(db, auction, include_details=True)
    db.commit()
    return out


def list_payouts(
    db: Session,
    *,
    ctx: TenantContext,
    scheme_id: uuid.UUID | None = None,
    status_filter: PayoutStatus | None = None,
) -> PrizePayoutListOut:
    query = select(PrizePayout).where(PrizePayout.organisation_id == ctx.organisation.id)
    if scheme_id is not None:
        query = query.where(PrizePayout.scheme_id == scheme_id)
    if status_filter is not None:
        query = query.where(PrizePayout.status == status_filter)
    rows = list(db.scalars(query.order_by(PrizePayout.created_at.desc())))

    all_org_payouts = list(
        db.scalars(select(PrizePayout).where(PrizePayout.organisation_id == ctx.organisation.id))
    )
    pending_surety = sum(
        1 for p in all_org_payouts if p.status == PayoutStatus.RECORDED and not p.surety_verified
    )
    awaiting_bank = sum(1 for p in all_org_payouts if p.status == PayoutStatus.APPROVED_FOR_PAYOUT)
    bank_paid_total = _q2(
        sum(
            (
                Decimal(p.net_payout_inr)
                for p in all_org_payouts
                if p.status == PayoutStatus.BANK_PAID
            ),
            Decimal("0.00"),
        )
    )

    return PrizePayoutListOut(
        items=[_serialize_payout(db, p, include_history=True) for p in rows],
        total=len(rows),
        pending_surety_count=pending_surety,
        approved_awaiting_bank_count=awaiting_bank,
        bank_paid_total_inr=bank_paid_total,
    )


def verify_payout_surety(
    db: Session,
    *,
    ctx: TenantContext,
    payout_id: uuid.UUID,
    payload: PayoutSuretyVerifyIn,
    request_ip: str | None = None,
) -> PrizePayoutOut:
    payout = db.scalar(
        select(PrizePayout).where(
            PrizePayout.organisation_id == ctx.organisation.id,
            PrizePayout.id == payout_id,
        )
    )
    if payout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prize payout not found.")
    if payout.status != PayoutStatus.RECORDED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Surety verification requires status RECORDED "
                f"(current: {payout.status.value})."
            ),
        )

    payout.surety_verified = True
    payout.surety_notes = payload.surety_notes.strip()
    payout.surety_verified_by_user_id = ctx.user.id
    payout.surety_verified_at = datetime.now(UTC)

    db.add(
        PayoutHistory(
            organisation_id=ctx.organisation.id,
            payout_id=payout.id,
            action="SURETY_VERIFIED",
            previous_status=payout.status,
            new_status=payout.status,
            notes=payload.surety_notes.strip(),
            acted_by_user_id=ctx.user.id,
        )
    )
    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="PAYOUT_SURETY_VERIFIED",
        resource_type="prize_payout",
        resource_id=str(payout.id),
        ip_address=request_ip,
        details={"payout_reference": payout.payout_reference},
    )
    db.flush()
    db.refresh(payout)
    out = _serialize_payout(db, payout, include_history=True)
    db.commit()
    return out


def approve_payout(
    db: Session,
    *,
    ctx: TenantContext,
    payout_id: uuid.UUID,
    payload: PayoutApproveIn,
    request_ip: str | None = None,
) -> PrizePayoutOut:
    payout = db.scalar(
        select(PrizePayout).where(
            PrizePayout.organisation_id == ctx.organisation.id,
            PrizePayout.id == payout_id,
        )
    )
    if payout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prize payout not found.")
    if payout.status != PayoutStatus.RECORDED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only RECORDED payouts can be approved (current: {payout.status.value}).",
        )
    if not payout.surety_verified:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Surety verification must be completed before approving prize payout.",
        )

    prev = payout.status
    payout.status = PayoutStatus.APPROVED_FOR_PAYOUT
    payout.approved_by_user_id = ctx.user.id
    payout.approved_at = datetime.now(UTC)
    payout.approval_notes = (
        payload.approval_notes.strip() if payload.approval_notes else "Approved for disbursement"
    )

    db.add(
        PayoutHistory(
            organisation_id=ctx.organisation.id,
            payout_id=payout.id,
            action="PAYOUT_APPROVED",
            previous_status=prev,
            new_status=PayoutStatus.APPROVED_FOR_PAYOUT,
            notes=payout.approval_notes,
            acted_by_user_id=ctx.user.id,
        )
    )
    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="PAYOUT_APPROVED",
        resource_type="prize_payout",
        resource_id=str(payout.id),
        ip_address=request_ip,
        details={
            "payout_reference": payout.payout_reference,
            "net_payout_inr": str(payout.net_payout_inr),
        },
    )
    db.flush()
    db.refresh(payout)
    out = _serialize_payout(db, payout, include_history=True)
    db.commit()
    return out


def mark_payout_bank_paid(
    db: Session,
    *,
    ctx: TenantContext,
    payout_id: uuid.UUID,
    payload: PayoutBankPaidIn,
    request_ip: str | None = None,
) -> PrizePayoutOut:
    payout = db.scalar(
        select(PrizePayout).where(
            PrizePayout.organisation_id == ctx.organisation.id,
            PrizePayout.id == payout_id,
        )
    )
    if payout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prize payout not found.")
    if payout.status != PayoutStatus.APPROVED_FOR_PAYOUT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Bank disbursement requires status APPROVED_FOR_PAYOUT "
                f"(current: {payout.status.value})."
            ),
        )

    prev = payout.status
    payout.status = PayoutStatus.BANK_PAID
    payout.bank_transfer_ref = payload.bank_transfer_ref.strip()
    payout.bank_transfer_mode = payload.bank_transfer_mode.strip().upper()
    payout.bank_paid_date = payload.bank_paid_date
    payout.bank_paid_by_user_id = ctx.user.id
    payout.bank_paid_at = datetime.now(UTC)

    db.add(
        PayoutHistory(
            organisation_id=ctx.organisation.id,
            payout_id=payout.id,
            action="BANK_PAID",
            previous_status=prev,
            new_status=PayoutStatus.BANK_PAID,
            notes=(
                f"{payout.bank_transfer_mode} Ref {payout.bank_transfer_ref} "
                f"dated {payout.bank_paid_date}"
            ),
            acted_by_user_id=ctx.user.id,
        )
    )
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == payout.winning_member_id))
    db.add(
        MemberNotification(
            organisation_id=ctx.organisation.id,
            member_id=payout.winning_member_id,
            user_id=member.user_id if member else None,
            category="PRIZE_PAYOUT",
            title=f"Prize Payout Disbursed ({payout.payout_reference})",
            body=(
                f"INR {payout.net_payout_inr} marked as transferred via "
                f"{payout.bank_transfer_mode} (Ref: {payout.bank_transfer_ref}) "
                f"on {payout.bank_paid_date}."
            ),
            related_resource_type="prize_payout",
            related_resource_id=str(payout.id),
        )
    )
    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="PAYOUT_BANK_PAID",
        resource_type="prize_payout",
        resource_id=str(payout.id),
        ip_address=request_ip,
        details={
            "payout_reference": payout.payout_reference,
            "bank_transfer_ref": payout.bank_transfer_ref,
            "bank_transfer_mode": payout.bank_transfer_mode,
        },
    )
    db.flush()
    db.refresh(payout)
    out = _serialize_payout(db, payout, include_history=True)
    db.commit()
    return out


def reverse_payout(
    db: Session,
    *,
    ctx: TenantContext,
    payout_id: uuid.UUID,
    payload: PayoutReverseIn,
    request_ip: str | None = None,
) -> PrizePayoutOut:
    payout = db.scalar(
        select(PrizePayout).where(
            PrizePayout.organisation_id == ctx.organisation.id,
            PrizePayout.id == payout_id,
        )
    )
    if payout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prize payout not found.")
    if payout.status == PayoutStatus.REVERSED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Prize payout is already reversed.",
        )

    prev = payout.status
    payout.status = PayoutStatus.REVERSED
    payout.reversed_by_user_id = ctx.user.id
    payout.reversed_at = datetime.now(UTC)
    payout.reversal_reason = payload.reason.strip()

    db.add(
        PayoutHistory(
            organisation_id=ctx.organisation.id,
            payout_id=payout.id,
            action="PAYOUT_REVERSED",
            previous_status=prev,
            new_status=PayoutStatus.REVERSED,
            notes=payload.reason.strip(),
            acted_by_user_id=ctx.user.id,
        )
    )
    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="PAYOUT_REVERSED",
        resource_type="prize_payout",
        resource_id=str(payout.id),
        ip_address=request_ip,
        details={"payout_reference": payout.payout_reference, "reason": payload.reason.strip()},
    )
    db.flush()
    db.refresh(payout)
    out = _serialize_payout(db, payout, include_history=True)
    db.commit()
    return out


def get_member_own_auctions(db: Session, *, ctx: TenantContext) -> MemberOwnAuctionSummaryOut:
    """Return strictly member-scoped auction dividends and own prize payout info only."""
    member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.user_id == ctx.user.id,
        )
    )
    if member is None:
        return MemberOwnAuctionSummaryOut(
            total_dividends_credited_inr=Decimal("0.00"),
            won_auctions_count=0,
            items=[],
        )

    rows = db.execute(
        select(AuctionDividendAllocation, ChitAuction, ChitScheme)
        .join(ChitAuction, ChitAuction.id == AuctionDividendAllocation.auction_id)
        .join(ChitScheme, ChitScheme.id == ChitAuction.scheme_id)
        .where(
            AuctionDividendAllocation.organisation_id == ctx.organisation.id,
            AuctionDividendAllocation.member_id == member.id,
        )
        .order_by(ChitAuction.auction_date.desc(), ChitAuction.instalment_number.desc())
    ).all()

    own_payouts = {
        p.auction_id: p
        for p in db.scalars(
            select(PrizePayout).where(
                PrizePayout.organisation_id == ctx.organisation.id,
                PrizePayout.winning_member_id == member.id,
            )
        )
    }

    items: list[MemberOwnAuctionItemOut] = []
    total_div = Decimal("0.00")
    won_count = 0

    for alloc, auc, scheme in rows:
        is_winner = (
            auc.winning_subscription_id == alloc.subscription_id
            and auc.status != AuctionStatus.CANCELLED
        )
        if not alloc.reversed and auc.status != AuctionStatus.CANCELLED:
            total_div += Decimal(alloc.dividend_amount_inr)
        if is_winner:
            won_count += 1
        payout = own_payouts.get(auc.id) if is_winner else None
        items.append(
            MemberOwnAuctionItemOut(
                auction_id=auc.id,
                auction_reference=auc.auction_reference,
                scheme_id=scheme.id,
                scheme_code=scheme.scheme_code,
                scheme_name=scheme.name,
                instalment_number=auc.instalment_number,
                auction_date=auc.auction_date,
                auction_mode=auc.auction_mode,
                auction_status=auc.status,
                ticket_number=alloc.ticket_number,
                is_my_winning_ticket=is_winner,
                per_ticket_dividend_inr=Decimal(alloc.dividend_amount_inr),
                applied_to_next_due=alloc.applied_to_next_due,
                my_payout_reference=payout.payout_reference if payout else None,
                my_payout_status=payout.status if payout else None,
                my_net_payout_inr=Decimal(payout.net_payout_inr) if payout else None,
                my_bank_transfer_ref=payout.bank_transfer_ref if payout else None,
            )
        )

    return MemberOwnAuctionSummaryOut(
        total_dividends_credited_inr=_q2(total_div),
        won_auctions_count=won_count,
        items=items,
    )


def get_scheme_auction_report(
    db: Session,
    *,
    ctx: TenantContext,
    scheme_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
) -> SchemeAuctionReportOut:
    query = (
        select(ChitAuction, ChitScheme, MemberProfile)
        .join(ChitScheme, ChitScheme.id == ChitAuction.scheme_id)
        .join(MemberProfile, MemberProfile.id == ChitAuction.winning_member_id)
        .where(ChitAuction.organisation_id == ctx.organisation.id)
    )
    if scheme_id is not None:
        query = query.where(ChitAuction.scheme_id == scheme_id)
    if branch_id is not None:
        query = query.where(ChitAuction.branch_id == branch_id)

    rows_raw = db.execute(
        query.order_by(ChitAuction.auction_date.desc(), ChitAuction.instalment_number.desc())
    ).all()

    auction_ids = [a.id for a, _, _ in rows_raw]
    payout_map = (
        {
            p.auction_id: p
            for p in db.scalars(select(PrizePayout).where(PrizePayout.auction_id.in_(auction_ids)))
        }
        if auction_ids
        else {}
    )

    out_rows: list[SchemeAuctionReportRowOut] = []
    tot_payout = Decimal("0.00")
    tot_comm = Decimal("0.00")
    tot_div = Decimal("0.00")

    for a, scheme, mp in rows_raw:
        p = payout_map.get(a.id)
        if a.status != AuctionStatus.CANCELLED:
            tot_payout += Decimal(a.net_payout_inr)
            tot_comm += Decimal(a.foreman_commission_inr)
            tot_div += _q2(
                Decimal(a.per_ticket_dividend_inr) * Decimal(a.subscriber_count_snapshot)
            )
        out_rows.append(
            SchemeAuctionReportRowOut(
                auction_id=a.id,
                auction_reference=a.auction_reference,
                scheme_code=scheme.scheme_code,
                scheme_name=scheme.name,
                instalment_number=a.instalment_number,
                auction_date=a.auction_date,
                auction_mode=a.auction_mode,
                status=a.status,
                winning_member_code=mp.member_code,
                winning_member_name=mp.full_name,
                winning_ticket_number=a.winning_ticket_number,
                bid_discount_inr=Decimal(a.bid_discount_inr),
                foreman_commission_inr=Decimal(a.foreman_commission_inr),
                per_ticket_dividend_inr=Decimal(a.per_ticket_dividend_inr),
                net_payout_inr=Decimal(a.net_payout_inr),
                payout_status=p.status if p else None,
            )
        )

    return SchemeAuctionReportOut(
        scheme_id=scheme_id,
        branch_id=branch_id,
        total_auctions=len(out_rows),
        total_net_payouts_inr=_q2(tot_payout),
        total_foreman_commission_inr=_q2(tot_comm),
        total_dividends_distributed_inr=_q2(tot_div),
        rows=out_rows,
    )
