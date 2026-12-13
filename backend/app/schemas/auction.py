"""Pydantic schemas for Phase 8 chit auctions, bids, dividends, and payouts."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import AuctionMode, AuctionStatus, PayoutStatus


class AuctionBidInput(BaseModel):
    subscription_id: uuid.UUID
    bid_discount_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("40.00"))
    bid_discount_inr: Decimal | None = Field(default=None, ge=Decimal("0"))
    remarks: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_discount_supplied(self) -> "AuctionBidInput":
        if self.bid_discount_percent is None and self.bid_discount_inr is None:
            raise ValueError("Provide either bid_discount_percent or bid_discount_inr.")
        return self


class AuctionRecordCreateIn(BaseModel):
    scheme_id: uuid.UUID
    instalment_id: uuid.UUID
    auction_date: date
    auction_mode: AuctionMode = AuctionMode.COMPETITIVE_BID
    winning_subscription_id: uuid.UUID
    bid_discount_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("40.00"))
    bid_discount_inr: Decimal | None = Field(default=None, ge=Decimal("0"))
    require_zero_overdue: bool = True
    eligibility_waiver_reason: str | None = Field(default=None, max_length=500)
    other_deductions_inr: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=500)
    bids: list[AuctionBidInput] = Field(default_factory=list, max_length=100)


class AuctionCancelIn(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class PayoutSuretyVerifyIn(BaseModel):
    surety_notes: str = Field(..., min_length=3, max_length=500)


class PayoutApproveIn(BaseModel):
    approval_notes: str | None = Field(default=None, max_length=500)


class PayoutBankPaidIn(BaseModel):
    bank_transfer_ref: str = Field(..., min_length=3, max_length=100)
    bank_transfer_mode: str = Field(default="NEFT", min_length=2, max_length=40)
    bank_paid_date: date


class PayoutReverseIn(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class EligibleSubscriberOut(BaseModel):
    subscription_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    ticket_number: int
    is_prized: bool
    overdue_dues_count: int
    overdue_amount_inr: Decimal
    is_eligible_strict: bool


class EligibleSubscribersResponseOut(BaseModel):
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    instalment_id: uuid.UUID
    instalment_number: int
    due_date: date
    scheme_version_number: int
    chit_value_inr: Decimal
    subscriber_count: int
    foreman_commission_percent: Decimal
    min_bid_discount_percent: Decimal
    max_bid_discount_percent: Decimal
    min_bid_discount_inr: Decimal
    max_bid_discount_inr: Decimal
    already_auctioned: bool
    eligible_subscribers: list[EligibleSubscriberOut]


class AuctionScheduleCycleOut(BaseModel):
    instalment_id: uuid.UUID
    instalment_number: int
    due_date: date
    scheduled_amount_inr: Decimal
    auction_id: uuid.UUID | None
    auction_reference: str | None
    auction_status: AuctionStatus | None
    winning_ticket_number: int | None
    winning_member_name: str | None
    net_payout_inr: Decimal | None
    per_ticket_dividend_inr: Decimal | None


class AuctionBidOut(BaseModel):
    id: uuid.UUID
    subscription_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    ticket_number: int
    bid_discount_percent: Decimal
    bid_discount_inr: Decimal
    is_winning_bid: bool
    remarks: str | None
    entered_at: datetime


class AuctionDividendAllocationOut(BaseModel):
    id: uuid.UUID
    subscription_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    ticket_number: int
    target_due_id: uuid.UUID | None
    dividend_amount_inr: Decimal
    applied_to_next_due: bool
    reversed: bool


class PayoutHistoryOut(BaseModel):
    id: uuid.UUID
    action: str
    previous_status: PayoutStatus | None
    new_status: PayoutStatus
    notes: str
    acted_by_user_id: uuid.UUID
    acted_at: datetime


class PrizePayoutOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    branch_id: uuid.UUID | None
    branch_name: str | None
    auction_id: uuid.UUID
    auction_reference: str
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    instalment_number: int
    winning_subscription_id: uuid.UUID
    winning_ticket_number: int
    winning_member_id: uuid.UUID
    winning_member_code: str
    winning_member_name: str
    payout_reference: str
    gross_chit_value_inr: Decimal
    bid_discount_inr: Decimal
    foreman_commission_inr: Decimal
    other_deductions_inr: Decimal
    net_payout_inr: Decimal
    status: PayoutStatus
    surety_verified: bool
    surety_notes: str | None
    surety_verified_at: datetime | None
    approved_at: datetime | None
    approval_notes: str | None
    bank_transfer_ref: str | None
    bank_transfer_mode: str | None
    bank_paid_date: date | None
    bank_paid_at: datetime | None
    reversal_reason: str | None
    reversed_at: datetime | None
    history: list[PayoutHistoryOut] = Field(default_factory=list)
    created_at: datetime


class PrizePayoutListOut(BaseModel):
    items: list[PrizePayoutOut]
    total: int
    pending_surety_count: int
    approved_awaiting_bank_count: int
    bank_paid_total_inr: Decimal


class ChitAuctionOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    branch_id: uuid.UUID | None
    branch_name: str | None
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    scheme_version_id: uuid.UUID
    instalment_id: uuid.UUID
    instalment_number: int
    auction_reference: str
    auction_date: date
    auction_mode: AuctionMode
    status: AuctionStatus
    winning_subscription_id: uuid.UUID
    winning_member_id: uuid.UUID
    winning_member_code: str
    winning_member_name: str
    winning_ticket_number: int
    chit_value_inr: Decimal
    bid_discount_percent: Decimal
    bid_discount_inr: Decimal
    foreman_commission_percent: Decimal
    foreman_commission_inr: Decimal
    net_payout_inr: Decimal
    dividend_pool_inr: Decimal
    per_ticket_dividend_inr: Decimal
    dividend_remainder_inr: Decimal
    subscriber_count_snapshot: int
    dividend_target_instalment_number: int | None
    require_zero_overdue_applied: bool
    eligibility_waiver_reason: str | None
    notes: str | None
    recorded_at: datetime
    cancelled_at: datetime | None
    cancellation_reason: str | None
    latest_payout: PrizePayoutOut | None = None
    bids: list[AuctionBidOut] = Field(default_factory=list)
    dividends: list[AuctionDividendAllocationOut] = Field(default_factory=list)


class ChitAuctionListOut(BaseModel):
    items: list[ChitAuctionOut]
    total: int


class MemberOwnAuctionItemOut(BaseModel):
    auction_id: uuid.UUID
    auction_reference: str
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    instalment_number: int
    auction_date: date
    auction_mode: AuctionMode
    auction_status: AuctionStatus
    ticket_number: int
    is_my_winning_ticket: bool
    per_ticket_dividend_inr: Decimal
    applied_to_next_due: bool
    my_payout_reference: str | None
    my_payout_status: PayoutStatus | None
    my_net_payout_inr: Decimal | None
    my_bank_transfer_ref: str | None


class MemberOwnAuctionSummaryOut(BaseModel):
    total_dividends_credited_inr: Decimal
    won_auctions_count: int
    items: list[MemberOwnAuctionItemOut]


class SchemeAuctionReportRowOut(BaseModel):
    auction_id: uuid.UUID
    auction_reference: str
    scheme_code: str
    scheme_name: str
    instalment_number: int
    auction_date: date
    auction_mode: AuctionMode
    status: AuctionStatus
    winning_member_code: str
    winning_member_name: str
    winning_ticket_number: int
    bid_discount_inr: Decimal
    foreman_commission_inr: Decimal
    per_ticket_dividend_inr: Decimal
    net_payout_inr: Decimal
    payout_status: PayoutStatus | None


class SchemeAuctionReportOut(BaseModel):
    scheme_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    total_auctions: int
    total_net_payouts_inr: Decimal
    total_foreman_commission_inr: Decimal
    total_dividends_distributed_inr: Decimal
    rows: list[SchemeAuctionReportRowOut]
