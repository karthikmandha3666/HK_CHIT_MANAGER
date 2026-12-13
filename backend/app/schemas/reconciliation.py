"""Pydantic schemas for Phase 7 cash handovers, discrepancies, bank reconciliation, and reports."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    CashHandoverStatus,
    DiscrepancyStatus,
    DiscrepancyType,
    HandoverMode,
    PaymentMode,
    ReceiptStatus,
    SettlementStatus,
    SubmissionStatus,
)
from app.schemas.payment import MoneyDecimal


class EligibleCashSlipOut(BaseModel):
    """Agent cash collection eligible to be grouped into an unsubmitted cash handover."""

    payment_submission_id: uuid.UUID
    submission_reference: str
    provisional_ack_number: str | None
    member_id: uuid.UUID
    member_code: str
    member_name: str
    branch_id: uuid.UUID | None
    branch_name: str | None
    collected_by_agent_id: uuid.UUID
    collected_by_agent_name: str
    amount_inr: MoneyDecimal
    transaction_date: date
    status: SubmissionStatus


class CashHandoverCreateIn(BaseModel):
    """Validated payload to submit a batch of collected cash slips for admin handover."""

    model_config = ConfigDict(extra="forbid")

    agent_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    handover_mode: HandoverMode
    handover_date: date
    submission_ids: list[uuid.UUID] = Field(..., min_length=1, max_length=100)
    reported_total_inr: Decimal = Field(..., gt=Decimal("0"), max_digits=14, decimal_places=2)
    agent_notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def ensure_unique_submissions(self) -> "CashHandoverCreateIn":
        if len(set(self.submission_ids)) != len(self.submission_ids):
            raise ValueError("Duplicate submission_ids in a handover batch are not allowed.")
        return self


class CashHandoverVerifyIn(BaseModel):
    """Admin verification decision on an agent cash handover batch."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["VERIFY", "DISCREPANCY", "REJECT"]
    verified_total_inr: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=14, decimal_places=2
    )
    discrepancy_reason: str | None = Field(default=None, max_length=500)
    verification_remarks: str | None = Field(default=None, max_length=500)


class CashHandoverItemOut(BaseModel):
    """Line item belonging to a cash handover batch."""

    id: uuid.UUID
    payment_submission_id: uuid.UUID
    submission_reference: str
    provisional_ack_number: str | None
    member_code: str
    member_name: str
    amount_inr: MoneyDecimal
    transaction_date: date
    submission_status: SubmissionStatus
    is_active: bool


class CashHandoverOut(BaseModel):
    """Serialized agent cash handover batch with item slips."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    agent_id: uuid.UUID
    agent_code: str
    agent_name: str
    branch_id: uuid.UUID | None
    branch_name: str | None
    handover_reference: str
    handover_mode: HandoverMode
    handover_date: date
    expected_total_inr: MoneyDecimal
    reported_total_inr: MoneyDecimal
    verified_total_inr: MoneyDecimal | None
    status: CashHandoverStatus
    agent_notes: str | None
    verification_remarks: str | None
    verified_by_user_id: uuid.UUID | None
    verified_at: datetime | None
    items: list[CashHandoverItemOut]
    created_at: datetime


class CashHandoverListOut(BaseModel):
    """Paginated cash handovers summary."""

    items: list[CashHandoverOut]
    total: int
    pending_total_inr: MoneyDecimal
    verified_total_inr: MoneyDecimal


class CashDiscrepancyHistoryOut(BaseModel):
    """Append-only adjustment/resolution log entry for a cash discrepancy."""

    id: uuid.UUID
    action: str
    previous_status: DiscrepancyStatus | None
    new_status: DiscrepancyStatus
    notes: str
    acted_by_user_id: uuid.UUID
    acted_at: datetime


class CashDiscrepancyOut(BaseModel):
    """Serialized cash discrepancy with full adjustment timeline."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    cash_handover_id: uuid.UUID
    handover_reference: str
    agent_id: uuid.UUID
    agent_code: str
    agent_name: str
    discrepancy_reference: str
    expected_amount_inr: MoneyDecimal
    actual_amount_inr: MoneyDecimal
    variance_amount_inr: MoneyDecimal
    discrepancy_type: DiscrepancyType
    status: DiscrepancyStatus
    reason: str
    resolution_notes: str | None
    resolved_by_user_id: uuid.UUID | None
    resolved_at: datetime | None
    history: list[CashDiscrepancyHistoryOut]
    created_at: datetime


class CashDiscrepancyListOut(BaseModel):
    """List of cash handover discrepancies."""

    items: list[CashDiscrepancyOut]
    total: int
    open_count: int


class DiscrepancyUpdateIn(BaseModel):
    """Admin adjustment or resolution action recorded cleanly to discrepancy history."""

    model_config = ConfigDict(extra="forbid")

    status: DiscrepancyStatus
    resolution_notes: str = Field(..., min_length=3, max_length=500)


class BankReconcileCreateIn(BaseModel):
    """Match an approved payment once to a bank statement settlement reference."""

    model_config = ConfigDict(extra="forbid")

    approved_payment_id: uuid.UUID
    bank_statement_ref: str = Field(..., min_length=3, max_length=120)
    bank_account_label: str | None = Field(default=None, max_length=120)
    settled_amount_inr: Decimal = Field(..., gt=Decimal("0"), max_digits=14, decimal_places=2)
    settled_date: date
    settlement_status: SettlementStatus = SettlementStatus.SETTLED
    remarks: str | None = Field(default=None, max_length=500)


class BankReconciliationOut(BaseModel):
    """Bank statement settlement match entry."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    approved_payment_id: uuid.UUID
    branch_id: uuid.UUID | None
    reconciliation_reference: str
    bank_statement_ref: str
    bank_account_label: str | None
    settled_amount_inr: MoneyDecimal
    settled_date: date
    settlement_status: SettlementStatus
    remarks: str | None
    reconciled_by_user_id: uuid.UUID
    reconciled_at: datetime


class SettlementTrackingRowOut(BaseModel):
    """Unified payment settlement tracking view (approved vs bank settlement vs handover)."""

    approved_payment_id: uuid.UUID
    submission_reference: str
    receipt_number: str | None
    member_code: str
    member_name: str
    branch_id: uuid.UUID | None
    branch_name: str | None
    payment_mode: PaymentMode
    amount_inr: MoneyDecimal
    transaction_date: date
    approved_at: datetime
    is_reversed: bool
    settlement_tracking_status: Literal[
        "UNRECONCILED",
        "BANK_SETTLED",
        "BANK_DISPUTED",
        "CASH_HANDOVER_PENDING",
        "CASH_HANDOVER_VERIFIED",
        "CASH_HANDOVER_DISCREPANCY",
        "REVERSED",
    ]
    bank_reconciliation: BankReconciliationOut | None
    handover_reference: str | None


class SettlementTrackingListOut(BaseModel):
    """Paginated settlement tracking list."""

    items: list[SettlementTrackingRowOut]
    total: int
    total_approved_inr: MoneyDecimal
    total_bank_settled_inr: MoneyDecimal
    unreconciled_count: int


# ---------------------------------------------------------------------------
# Phase 7 Reporting Schemas
# ---------------------------------------------------------------------------


class ModeBreakdownOut(BaseModel):
    """INR sum and transaction count per payment mode."""

    payment_mode: PaymentMode
    transaction_count: int
    total_inr: MoneyDecimal


class DailyCollectionRowOut(BaseModel):
    """Single verified approved collection in daily/monthly report."""

    approved_payment_id: uuid.UUID
    receipt_number: str | None
    member_code: str
    member_name: str
    branch_name: str | None
    agent_name: str | None
    payment_mode: PaymentMode
    amount_inr: MoneyDecimal
    transaction_date: date
    settlement_status: str


class DailyCollectionReportOut(BaseModel):
    """Daily verified collection report."""

    report_date: date
    branch_id: uuid.UUID | None
    branch_name: str | None
    total_transactions: int
    total_collected_inr: MoneyDecimal
    mode_breakdown: list[ModeBreakdownOut]
    rows: list[DailyCollectionRowOut]


class MonthlyDayTrendOut(BaseModel):
    """Per-day total within a monthly collection report."""

    collection_date: date
    transaction_count: int
    total_inr: MoneyDecimal


class MonthlyCollectionReportOut(BaseModel):
    """Monthly verified collection report."""

    year: int
    month: int
    branch_id: uuid.UUID | None
    branch_name: str | None
    total_transactions: int
    total_collected_inr: MoneyDecimal
    mode_breakdown: list[ModeBreakdownOut]
    daily_breakdown: list[MonthlyDayTrendOut]


class MemberOutstandingDueRowOut(BaseModel):
    """Member-wise unpaid instalment balances as of a given cutoff date."""

    member_id: uuid.UUID
    member_code: str
    member_name: str
    mobile_number: str
    branch_name: str | None
    assigned_agent_name: str | None
    unpaid_dues_count: int
    total_due_inr: MoneyDecimal
    total_approved_paid_inr: MoneyDecimal
    outstanding_inr: MoneyDecimal


class MemberOutstandingDuesReportOut(BaseModel):
    """Company member outstanding dues report."""

    as_of_date: date
    branch_id: uuid.UUID | None
    branch_name: str | None
    total_members_with_dues: int
    total_outstanding_inr: MoneyDecimal
    rows: list[MemberOutstandingDueRowOut]


class SchemeCollectionRowOut(BaseModel):
    """Scheme-wise collection progress within optional date & branch filters."""

    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    branch_name: str | None
    active_subscriptions: int
    approved_transactions: int
    collected_inr: MoneyDecimal
    reversed_inr: MoneyDecimal


class SchemeCollectionReportOut(BaseModel):
    """Scheme-wise collection report."""

    from_date: date | None
    to_date: date | None
    branch_id: uuid.UUID | None
    branch_name: str | None
    total_collected_inr: MoneyDecimal
    rows: list[SchemeCollectionRowOut]


class AgentCollectionRowOut(BaseModel):
    """Agent-wise collection, provisional cash, and handover summary."""

    agent_id: uuid.UUID
    agent_code: str
    agent_name: str
    branch_name: str | None
    approved_collections_count: int
    approved_collected_inr: MoneyDecimal
    pending_cash_slips_inr: MoneyDecimal
    verified_handover_inr: MoneyDecimal
    open_discrepancy_count: int


class AgentCollectionReportOut(BaseModel):
    """Agent-wise collection & handover performance report."""

    from_date: date | None
    to_date: date | None
    branch_id: uuid.UUID | None
    branch_name: str | None
    total_approved_inr: MoneyDecimal
    rows: list[AgentCollectionRowOut]


class RejectedReversedRowOut(BaseModel):
    """Rejected submission or reversed approved payment audit entry."""

    event_kind: Literal["REJECTED_SUBMISSION", "REVERSED_PAYMENT"]
    reference_number: str
    member_code: str
    member_name: str
    branch_name: str | None
    payment_mode: PaymentMode
    amount_inr: MoneyDecimal
    event_date: date
    reason: str | None


class RejectedReversedReportOut(BaseModel):
    """Rejected and reversed payments report."""

    from_date: date | None
    to_date: date | None
    branch_id: uuid.UUID | None
    branch_name: str | None
    rejected_count: int
    rejected_total_inr: MoneyDecimal
    reversed_count: int
    reversed_total_inr: MoneyDecimal
    rows: list[RejectedReversedRowOut]


class ReceiptRegisterRowOut(BaseModel):
    """Sequential receipt register line item."""

    receipt_id: uuid.UUID
    receipt_number: str
    verification_code: str
    member_code: str
    member_name: str
    branch_name: str | None
    payment_mode: PaymentMode
    amount_inr: MoneyDecimal
    issued_date: date
    status: ReceiptStatus
    cancellation_reason: str | None


class ReceiptRegisterReportOut(BaseModel):
    """Company receipt register report."""

    from_date: date | None
    to_date: date | None
    branch_id: uuid.UUID | None
    branch_name: str | None
    total_issued_count: int
    total_issued_inr: MoneyDecimal
    total_cancelled_count: int
    rows: list[ReceiptRegisterRowOut]
