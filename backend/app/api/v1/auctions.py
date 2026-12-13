"""Phase 8 API endpoints for chit auctions, dividend calculations, and prize payouts."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.models.enums import AuctionStatus, PayoutStatus
from app.schemas.auction import (
    AuctionCancelIn,
    AuctionRecordCreateIn,
    AuctionScheduleCycleOut,
    ChitAuctionListOut,
    ChitAuctionOut,
    EligibleSubscribersResponseOut,
    MemberOwnAuctionSummaryOut,
    PayoutApproveIn,
    PayoutBankPaidIn,
    PayoutReverseIn,
    PayoutSuretyVerifyIn,
    PrizePayoutListOut,
    PrizePayoutOut,
    SchemeAuctionReportOut,
)
from app.services.auction_service import (
    approve_payout,
    cancel_auction,
    get_auction_detail,
    get_auction_schedule,
    get_eligible_subscribers,
    get_member_own_auctions,
    get_scheme_auction_report,
    list_auctions,
    list_payouts,
    mark_payout_bank_paid,
    record_auction,
    reverse_payout,
    verify_payout_surety,
)

router = APIRouter(tags=["auctions-and-payouts"])


@router.get(
    "/company/auctions/schedule",
    response_model=list[AuctionScheduleCycleOut],
)
def company_auction_schedule(
    scheme_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_AUCTIONS)),
) -> list[AuctionScheduleCycleOut]:
    return get_auction_schedule(db, ctx=ctx, scheme_id=scheme_id)


@router.get(
    "/company/auctions/eligible-subscribers",
    response_model=EligibleSubscribersResponseOut,
)
def company_eligible_subscribers(
    scheme_id: uuid.UUID = Query(...),
    instalment_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_AUCTIONS)),
) -> EligibleSubscribersResponseOut:
    return get_eligible_subscribers(db, ctx=ctx, scheme_id=scheme_id, instalment_id=instalment_id)


@router.post(
    "/company/auctions",
    response_model=ChitAuctionOut,
    status_code=status.HTTP_201_CREATED,
)
def company_record_auction(
    payload: AuctionRecordCreateIn,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AUCTIONS)),
) -> ChitAuctionOut:
    ip = request.client.host if request.client else None
    return record_auction(db, ctx=ctx, payload=payload, request_ip=ip)


@router.get("/company/auctions", response_model=ChitAuctionListOut)
def company_list_auctions(
    scheme_id: uuid.UUID | None = Query(default=None),
    status_filter: AuctionStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_AUCTIONS)),
) -> ChitAuctionListOut:
    return list_auctions(db, ctx=ctx, scheme_id=scheme_id, status_filter=status_filter)


@router.get("/company/auctions/{auction_id}", response_model=ChitAuctionOut)
def company_get_auction(
    auction_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_AUCTIONS)),
) -> ChitAuctionOut:
    return get_auction_detail(db, ctx=ctx, auction_id=auction_id)


@router.post("/company/auctions/{auction_id}/cancel", response_model=ChitAuctionOut)
def company_cancel_auction(
    auction_id: uuid.UUID,
    payload: AuctionCancelIn,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AUCTIONS)),
) -> ChitAuctionOut:
    ip = request.client.host if request.client else None
    return cancel_auction(db, ctx=ctx, auction_id=auction_id, payload=payload, request_ip=ip)


@router.get("/company/payouts", response_model=PrizePayoutListOut)
def company_list_payouts(
    scheme_id: uuid.UUID | None = Query(default=None),
    status_filter: PayoutStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_AUCTIONS)),
) -> PrizePayoutListOut:
    return list_payouts(db, ctx=ctx, scheme_id=scheme_id, status_filter=status_filter)


@router.post("/company/payouts/{payout_id}/verify-surety", response_model=PrizePayoutOut)
def company_verify_payout_surety(
    payout_id: uuid.UUID,
    payload: PayoutSuretyVerifyIn,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_PAYOUTS)),
) -> PrizePayoutOut:
    ip = request.client.host if request.client else None
    return verify_payout_surety(db, ctx=ctx, payout_id=payout_id, payload=payload, request_ip=ip)


@router.post("/company/payouts/{payout_id}/approve", response_model=PrizePayoutOut)
def company_approve_payout(
    payout_id: uuid.UUID,
    payload: PayoutApproveIn,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_PAYOUTS)),
) -> PrizePayoutOut:
    ip = request.client.host if request.client else None
    return approve_payout(db, ctx=ctx, payout_id=payout_id, payload=payload, request_ip=ip)


@router.post("/company/payouts/{payout_id}/mark-bank-paid", response_model=PrizePayoutOut)
def company_mark_payout_bank_paid(
    payout_id: uuid.UUID,
    payload: PayoutBankPaidIn,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_PAYOUTS)),
) -> PrizePayoutOut:
    ip = request.client.host if request.client else None
    return mark_payout_bank_paid(db, ctx=ctx, payout_id=payout_id, payload=payload, request_ip=ip)


@router.post("/company/payouts/{payout_id}/reverse", response_model=PrizePayoutOut)
def company_reverse_payout(
    payout_id: uuid.UUID,
    payload: PayoutReverseIn,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_PAYOUTS)),
) -> PrizePayoutOut:
    ip = request.client.host if request.client else None
    return reverse_payout(db, ctx=ctx, payout_id=payout_id, payload=payload, request_ip=ip)


@router.get("/company/reports/scheme-auctions", response_model=SchemeAuctionReportOut)
def company_scheme_auctions_report(
    scheme_id: uuid.UUID | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
) -> SchemeAuctionReportOut:
    return get_scheme_auction_report(db, ctx=ctx, scheme_id=scheme_id, branch_id=branch_id)


@router.get("/member/auctions", response_model=MemberOwnAuctionSummaryOut)
def member_own_auctions(
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_AUCTIONS)),
) -> MemberOwnAuctionSummaryOut:
    return get_member_own_auctions(db, ctx=ctx)
