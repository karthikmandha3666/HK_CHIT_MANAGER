"""Pydantic schemas for Phase 4 payment submissions, allocations, and proof evidence."""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.models.enums import DueStatus, PaymentMode, SubmissionStatus, SubmittedByRole

MoneyDecimal = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str, when_used="json"),
]


class PaymentAllocationIn(BaseModel):
    """Proposed split of a payment submission against a specific subscription due."""

    model_config = ConfigDict(extra="forbid")

    subscription_due_id: uuid.UUID
    allocated_amount_inr: Decimal = Field(..., gt=Decimal("0"), max_digits=14, decimal_places=2)


class PaymentSubmissionCreateIn(BaseModel):
    """Validated payload for creating a Phase 4 payment submission (never APPROVED)."""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(..., min_length=8, max_length=128)
    payment_mode: PaymentMode
    amount_inr: Decimal = Field(..., gt=Decimal("0"), max_digits=14, decimal_places=2)
    transaction_date: date
    external_transaction_ref: str | None = Field(default=None, max_length=120)
    bank_name: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)
    member_id: uuid.UUID | None = None
    allocations: list[PaymentAllocationIn] = Field(..., min_length=1, max_length=25)

    @model_validator(mode="after")
    def validate_submission_rules(self) -> "PaymentSubmissionCreateIn":
        """Enforce exact decimal sum, mode reference requirements, and non-future dates."""
        if self.transaction_date > (date.today() + timedelta(days=1)):
            raise ValueError("transaction_date cannot be in the future.")

        seen_dues: set[uuid.UUID] = set()
        alloc_total = Decimal("0.00")
        for alloc in self.allocations:
            if alloc.subscription_due_id in seen_dues:
                raise ValueError("Duplicate subscription_due_id in allocations is not allowed.")
            seen_dues.add(alloc.subscription_due_id)
            alloc_total += alloc.allocated_amount_inr.quantize(Decimal("0.01"))

        if alloc_total != self.amount_inr.quantize(Decimal("0.01")):
            raise ValueError("Sum of allocated_amount_inr values must equal amount_inr.")

        if self.payment_mode in (PaymentMode.UPI, PaymentMode.BANK_TRANSFER):
            ref = (self.external_transaction_ref or "").strip()
            if len(ref) < 4:
                raise ValueError(
                    "external_transaction_ref (UTR / transaction ID) of at least 4 characters "
                    "is required for UPI and BANK_TRANSFER submissions."
                )
        return self


class SubmittableDueOut(BaseModel):
    """Member instalment due enriched with active submission vs remaining submittable INR."""

    subscription_due_id: uuid.UUID
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    subscription_id: uuid.UUID
    ticket_number: int
    instalment_number: int
    due_date: date
    amount_due_inr: MoneyDecimal
    due_status: DueStatus
    submitted_pending_inr: MoneyDecimal
    approved_paid_inr: MoneyDecimal
    remaining_submittable_inr: MoneyDecimal


class PaymentAllocationOut(BaseModel):
    """Serialized allocation line on a payment submission."""

    id: uuid.UUID
    subscription_due_id: uuid.UUID
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    ticket_number: int
    instalment_number: int
    due_date: date
    allocated_amount_inr: MoneyDecimal


class PaymentProofFileOut(BaseModel):
    """Serialized private proof metadata (never exposes public static filesystem paths)."""

    id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_hex: str
    download_path: str
    created_at: datetime


class ProvisionalAckOut(BaseModel):
    """Provisional acknowledgement slip metadata for agent-recorded cash collection."""

    issued: bool
    provisional_ack_number: str | None
    disclaimer: str | None


class PaymentSubmissionOut(BaseModel):
    """Full serialized payment submission detail and status tracking record."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    collected_by_agent_id: uuid.UUID | None
    collected_by_agent_name: str | None
    submitted_by_user_id: uuid.UUID
    submitted_by_role: SubmittedByRole
    idempotency_key: str
    submission_reference: str
    payment_mode: PaymentMode
    amount_inr: MoneyDecimal
    transaction_date: date
    external_transaction_ref: str | None
    bank_name: str | None
    notes: str | None
    status: SubmissionStatus
    provisional_acknowledgement: ProvisionalAckOut
    is_proof_required: bool
    verification_started_at: datetime | None
    rejection_reason: str | None
    allocations: list[PaymentAllocationOut]
    proof_files: list[PaymentProofFileOut]
    created_at: datetime
    updated_at: datetime


class PaymentSubmissionListOut(BaseModel):
    """Paginated payment submission list."""

    items: list[PaymentSubmissionOut]
    total: int
    page: int
    page_size: int
