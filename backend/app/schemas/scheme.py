"""Pydantic schemas for Phase 3 chit scheme management."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.models.enums import DueStatus, InstalmentStatus, SchemeStatus, SubscriptionStatus

MoneyDecimal = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str, when_used="json"),
]
PercentDecimal = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str, when_used="json"),
]


class SchemeTermsMixin(BaseModel):
    """Validated financial and statutory terms for drafts, edits, and amendments."""

    chit_value_inr: Decimal = Field(..., gt=Decimal("0"), max_digits=14, decimal_places=2)
    monthly_instalment_inr: Decimal = Field(..., gt=Decimal("0"), max_digits=14, decimal_places=2)
    duration_months: int = Field(..., ge=2, le=120)
    subscriber_count: int = Field(..., ge=2, le=120)
    start_date: date
    due_day_of_month: int = Field(..., ge=1, le=31)
    auction_day_of_month: int | None = Field(default=None, ge=1, le=31)
    foreman_commission_percent: Decimal = Field(
        default=Decimal("5.00"),
        ge=Decimal("0.00"),
        le=Decimal("7.00"),
        max_digits=5,
        decimal_places=2,
    )
    admission_fee_inr: Decimal = Field(
        default=Decimal("0.00"), ge=Decimal("0.00"), max_digits=14, decimal_places=2
    )
    late_fee_percent: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        le=Decimal("24.00"),
        max_digits=5,
        decimal_places=2,
    )
    min_bid_discount_percent: Decimal = Field(
        default=Decimal("5.00"),
        ge=Decimal("0.00"),
        le=Decimal("40.00"),
        max_digits=5,
        decimal_places=2,
    )
    max_bid_discount_percent: Decimal = Field(
        default=Decimal("30.00"),
        ge=Decimal("0.00"),
        le=Decimal("40.00"),
        max_digits=5,
        decimal_places=2,
    )
    pso_or_sanction_number: str | None = Field(default=None, max_length=100)
    allow_multiple_tickets_per_member: bool = False

    @model_validator(mode="after")
    def validate_chit_rules(self) -> "SchemeTermsMixin":
        """Enforce Chit Funds Act consistency and bounds without floating-point arithmetic."""
        if self.duration_months != self.subscriber_count:
            raise ValueError(
                "duration_months must equal subscriber_count so every subscriber "
                "receives one prize turn."
            )
        expected_chit_value = (
            self.monthly_instalment_inr * Decimal(self.subscriber_count)
        ).quantize(Decimal("0.01"))
        if expected_chit_value != self.chit_value_inr.quantize(Decimal("0.01")):
            raise ValueError("chit_value_inr must equal monthly_instalment_inr * subscriber_count.")
        if self.min_bid_discount_percent > self.max_bid_discount_percent:
            raise ValueError("min_bid_discount_percent cannot exceed max_bid_discount_percent.")
        return self


class SchemeCreateIn(SchemeTermsMixin):
    """Create a new draft chit scheme and its version 1 terms."""

    scheme_code: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(..., min_length=2, max_length=150)
    branch_id: uuid.UUID | None = None


class SchemeDraftUpdateIn(SchemeTermsMixin):
    """Edit an unactivated DRAFT chit scheme in place."""

    name: str = Field(..., min_length=2, max_length=150)
    branch_id: uuid.UUID | None = None


class SchemeAmendmentIn(SchemeTermsMixin):
    """Amend an ACTIVE chit scheme by appending an immutable new version."""

    effective_from: date
    change_reason: str = Field(..., min_length=5, max_length=500)


class SchemeCloseIn(BaseModel):
    """Close an ACTIVE chit scheme with an auditable closure reason."""

    closure_reason: str = Field(..., min_length=5, max_length=500)


class SchemeEnrolIn(BaseModel):
    """Enrol an active member into a chit scheme with an optional explicit ticket number."""

    member_id: uuid.UUID
    ticket_number: int | None = Field(default=None, ge=1, le=120)
    notes: str | None = Field(default=None, max_length=500)


class ChitSchemeVersionOut(BaseModel):
    """Serialized immutable chit scheme version record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    scheme_id: uuid.UUID
    version_number: int
    effective_from: date
    change_reason: str | None
    chit_value_inr: MoneyDecimal
    monthly_instalment_inr: MoneyDecimal
    duration_months: int
    subscriber_count: int
    start_date: date
    due_day_of_month: int
    auction_day_of_month: int | None
    foreman_commission_percent: PercentDecimal
    admission_fee_inr: MoneyDecimal
    late_fee_percent: PercentDecimal
    min_bid_discount_percent: PercentDecimal
    max_bid_discount_percent: PercentDecimal
    pso_or_sanction_number: str | None
    allow_multiple_tickets_per_member: bool
    is_locked: bool
    created_at: datetime
    updated_at: datetime


class SchemeSubscriptionOut(BaseModel):
    """Serialized member subscription / ticket allocation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    scheme_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    member_mobile: str
    ticket_number: int
    status: SubscriptionStatus
    enrolled_at: datetime
    notes: str | None


class SchemeInstalmentOut(BaseModel):
    """Serialized monthly instalment cycle schedule entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    scheme_id: uuid.UUID
    scheme_version_id: uuid.UUID
    instalment_number: int
    due_date: date
    scheduled_amount_inr: MoneyDecimal
    status: InstalmentStatus


class SubscriptionDueOut(BaseModel):
    """Serialized member-wise instalment due row."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    scheme_id: uuid.UUID
    subscription_id: uuid.UUID
    instalment_id: uuid.UUID
    member_id: uuid.UUID
    member_code: str
    member_name: str
    ticket_number: int
    scheme_version_id: uuid.UUID
    instalment_number: int
    due_date: date
    amount_due_inr: MoneyDecimal
    status: DueStatus


class ChitSchemeSummaryOut(BaseModel):
    """Scheme row returned in paginated listings."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    branch_id: uuid.UUID | None
    scheme_code: str
    name: str
    status: SchemeStatus
    current_version_number: int
    chit_value_inr: MoneyDecimal
    monthly_instalment_inr: MoneyDecimal
    duration_months: int
    subscriber_count: int
    enrolled_count: int
    start_date: date
    due_day_of_month: int
    foreman_commission_percent: PercentDecimal
    activated_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ChitSchemeListOut(BaseModel):
    """Paginated chit scheme listing response."""

    items: list[ChitSchemeSummaryOut]
    total: int
    page: int
    page_size: int


class ChitSchemeDetailOut(BaseModel):
    """Full chit scheme detail including version history, subscriptions, and schedule."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    branch_id: uuid.UUID | None
    scheme_code: str
    name: str
    status: SchemeStatus
    current_version_number: int
    activated_at: datetime | None
    closed_at: datetime | None
    closure_reason: str | None
    created_at: datetime
    updated_at: datetime
    current_version: ChitSchemeVersionOut
    versions: list[ChitSchemeVersionOut]
    enrolled_count: int
    subscriptions: list[SchemeSubscriptionOut]
    instalments: list[SchemeInstalmentOut]
    dues_count: int


class DuesGenerationOut(BaseModel):
    """Summary returned when generating member-wise dues."""

    scheme_id: uuid.UUID
    created_count: int
    total_dues_count: int


class MemberSchemeCardOut(BaseModel):
    """Member-facing read-only summary of an enrolled ticket in a scheme."""

    subscription_id: uuid.UUID
    scheme_id: uuid.UUID
    scheme_code: str
    scheme_name: str
    scheme_status: SchemeStatus
    subscription_status: SubscriptionStatus
    ticket_number: int
    chit_value_inr: MoneyDecimal
    monthly_instalment_inr: MoneyDecimal
    duration_months: int
    start_date: date
    due_day_of_month: int
    next_due_date: date | None
    next_due_amount_inr: MoneyDecimal | None
    pending_dues_count: int
    total_dues_count: int


class MemberSchemeDetailOut(BaseModel):
    """Member-facing read-only detail with schedule and own ticket dues."""

    card: MemberSchemeCardOut
    current_version: ChitSchemeVersionOut
    dues: list[SubscriptionDueOut]
