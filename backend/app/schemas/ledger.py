"""Pydantic schemas for Phase 5 payment approvals, ledger, receipts, reversals, and alerts."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import PaymentDecisionType, PaymentMode, ReceiptStatus, SubmissionStatus
from app.schemas.payment import MoneyDecimal, PaymentSubmissionOut


class PaymentApproveIn(BaseModel):
    """Payload for Company Admin approval of a payment submission."""

    model_config = ConfigDict(extra="forbid")

    approval_remarks: str | None = Field(default=None, max_length=500)


class PaymentRejectIn(BaseModel):
    """Payload requiring an explicit reason when rejecting a payment submission."""

    model_config = ConfigDict(extra="forbid")

    rejection_reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("rejection_reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 3:
            raise ValueError("rejection_reason must be at least 3 non-whitespace characters.")
        return cleaned


class PaymentReverseIn(BaseModel):
    """Payload requiring an explicit reason for reversing an approved payment."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=3, max_length=500)
    adjustment_notes: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 3:
            raise ValueError("reason must be at least 3 non-whitespace characters.")
        return cleaned


class PaymentDecisionOut(BaseModel):
    """Serialized append-only payment decision entry."""

    id: uuid.UUID
    payment_submission_id: uuid.UUID
    decided_by_user_id: uuid.UUID
    decision: PaymentDecisionType
    reason: str | None
    decided_at: datetime


class ApprovedAllocationOut(BaseModel):
    """Verified allocation settling a subscription due on an approved payment."""

    id: uuid.UUID
    subscription_due_id: uuid.UUID
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    ticket_number: int
    instalment_number: int
    due_date: date
    allocated_amount_inr: MoneyDecimal
    is_reversed: bool


class PaymentReceiptOut(BaseModel):
    """Official sequential company receipt generated only after payment approval."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    approved_payment_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    receipt_number: str
    verification_code: str
    amount_inr: MoneyDecimal
    payment_mode: PaymentMode
    transaction_date: date
    issued_at: datetime
    status: ReceiptStatus
    cancellation_reason: str | None
    pdf_download_path: str
    allocations: list[ApprovedAllocationOut]


class PaymentReceiptListOut(BaseModel):
    """Paginated receipt list."""

    items: list[PaymentReceiptOut]
    total: int
    total_issued_inr: MoneyDecimal
    page: int
    page_size: int


class PaymentReversalOut(BaseModel):
    """Controlled reversal entry linked to an immutable approved payment."""

    id: uuid.UUID
    approved_payment_id: uuid.UUID
    reversal_reference: str
    reversal_amount_inr: MoneyDecimal
    reason: str
    adjustment_notes: str | None
    reversed_by_user_id: uuid.UUID
    reversed_at: datetime


class ApprovedPaymentOut(BaseModel):
    """Serialized Company Admin approved financial transaction (immutable once created)."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    payment_submission_id: uuid.UUID
    submission_reference: str
    member_id: uuid.UUID
    member_code: str
    member_name: str
    collected_by_agent_id: uuid.UUID | None
    collected_by_agent_name: str | None
    approved_by_user_id: uuid.UUID
    approved_at: datetime
    payment_mode: PaymentMode
    amount_inr: MoneyDecimal
    transaction_date: date
    external_transaction_ref: str | None
    provisional_ack_number: str | None
    approval_remarks: str | None
    is_reversed: bool
    reversed_at: datetime | None
    receipt: PaymentReceiptOut | None
    reversal: PaymentReversalOut | None
    allocations: list[ApprovedAllocationOut]


class ApprovedPaymentListOut(BaseModel):
    """Paginated approved payment ledger response."""

    items: list[ApprovedPaymentOut]
    total: int
    total_active_inr: MoneyDecimal
    page: int
    page_size: int


class PaymentSubmissionReviewOut(BaseModel):
    """Admin review detail bundle with submission, decision history, ledger, and receipt."""

    submission: PaymentSubmissionOut
    decisions: list[PaymentDecisionOut]
    approved_payment: ApprovedPaymentOut | None


class ReceiptVerificationOut(BaseModel):
    """Verification response for checking receipt authenticity via QR / verification code."""

    valid: bool
    receipt_number: str
    verification_code: str
    organisation_name: str
    member_code: str
    member_name: str
    amount_inr: MoneyDecimal
    payment_mode: PaymentMode
    transaction_date: date
    issued_at: datetime
    status: ReceiptStatus
    cancellation_reason: str | None
    allocations: list[ApprovedAllocationOut]


class MemberNotificationOut(BaseModel):
    """In-app notification delivered to a member on payment approval, rejection, or reversal."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    member_id: uuid.UUID
    category: str
    title: str
    body: str
    related_resource_type: str | None
    related_resource_id: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class MemberNotificationListOut(BaseModel):
    """Notification list with unread badge count."""

    items: list[MemberNotificationOut]
    total: int
    unread_count: int


class ApprovalActionResultOut(BaseModel):
    """Unified response returned after approving or rejecting a submission."""

    submission_status: SubmissionStatus
    decision: PaymentDecisionOut
    approved_payment: ApprovedPaymentOut | None = None
