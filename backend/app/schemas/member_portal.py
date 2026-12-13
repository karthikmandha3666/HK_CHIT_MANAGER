"""Pydantic schemas for Phase 6 Member Self-Service Portal."""

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.directory import AgentSummaryOut
from app.schemas.ledger import PaymentReceiptOut
from app.schemas.payment import MoneyDecimal, PaymentSubmissionOut, SubmittableDueOut


class MemberSelfUpdateIn(BaseModel):
    """Editable safe profile fields for a member (never status, member_code, mobile, or agent)."""

    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=10)
    nominee_name: str | None = Field(default=None, max_length=150)
    nominee_relationship: str | None = Field(default=None, max_length=60)


class MemberDashboardOut(BaseModel):
    """Member mobile-first dashboard summary strictly scoped to the authenticated member."""

    organisation_id: uuid.UUID
    organisation_name: str
    member_id: uuid.UUID
    member_code: str
    full_name: str
    mobile_number: str
    assigned_agent: AgentSummaryOut | None
    total_approved_paid_inr: MoneyDecimal
    total_pending_submitted_inr: MoneyDecimal
    total_outstanding_balance_inr: MoneyDecimal
    active_schemes_count: int
    unread_notifications_count: int
    upcoming_due: SubmittableDueOut | None
    recent_receipts: list[PaymentReceiptOut]
    recent_submissions: list[PaymentSubmissionOut]


class MemberSupportOut(BaseModel):
    """Company support contact details and statutory platform disclaimer."""

    organisation_id: uuid.UUID
    organisation_name: str
    legal_name: str
    registration_number: str | None
    contact_phone: str | None
    contact_email: str | None
    address_line1: str | None
    address_line2: str | None
    city: str | None
    state: str | None
    pincode: str | None
    assigned_agent: AgentSummaryOut | None
    platform_disclaimer: str
