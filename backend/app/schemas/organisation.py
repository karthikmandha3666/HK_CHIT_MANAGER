"""Organisation onboarding, profile, branch, invitation, and audit schemas."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    InvitationStatus,
    MembershipStatus,
    OrganisationRole,
    OrganisationStatus,
)


class CompanyRegistrationIn(BaseModel):
    """Payload submitted by an authenticated admin to register a chit fund company."""

    name: str = Field(..., min_length=2, max_length=200)
    legal_name: str = Field(..., min_length=2, max_length=220)
    registration_number: str | None = Field(default=None, max_length=100)
    pan_or_tax_id: str | None = Field(default=None, max_length=50)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str = Field(..., min_length=10, max_length=20)
    address_line1: str = Field(..., min_length=3, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(..., min_length=2, max_length=100)
    pincode: str = Field(..., min_length=6, max_length=10, pattern=r"^\d{6}$")
    head_office_branch_name: str = Field(default="Head Office", min_length=2, max_length=150)
    head_office_branch_code: str = Field(default="HO", min_length=2, max_length=40)


class AdminSubscriptionSummaryOut(BaseModel):
    """Company Admin subscription pricing summary (₹499/month, 100% launch discount)."""

    plan_code: str = "STANDARD"
    plan_name: str = "Company Admin Standard Plan"
    applicable_role: str = "COMPANY_ADMIN"
    billing_cycle: str = "MONTHLY"
    monthly_price_inr: Decimal = Decimal("499.00")
    discount_percent: int = 100
    discount_amount_inr: Decimal = Decimal("499.00")
    payable_today_inr: Decimal = Decimal("0.00")
    currency: str = "INR"
    member_and_agent_fee_inr: Decimal = Decimal("0.00")
    payment_gateway_required: bool = False
    discount_label: str = "100% Launch Discount Applied (₹0 payable now)"


class CompanyProfileOut(BaseModel):
    """Company legal and contact details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    legal_name: str
    registration_number: str | None
    pan_or_tax_id: str | None
    contact_email: str | None
    contact_phone: str
    address_line1: str
    address_line2: str | None
    city: str
    state: str
    pincode: str


class OrganisationApplicationOut(BaseModel):
    """Organisation onboarding application view (non-financial metadata only)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    status: OrganisationStatus
    rejection_reason: str | None
    disabled_reason: str | None
    created_by_user_id: uuid.UUID
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    created_at: datetime
    profile: CompanyProfileOut | None = None
    subscription: AdminSubscriptionSummaryOut = Field(default_factory=AdminSubscriptionSummaryOut)


class AdminDecisionIn(BaseModel):
    """Platform Super Admin approval/rejection/disable payload."""

    reason: str | None = Field(default=None, min_length=3, max_length=500)


class BranchCreateIn(BaseModel):
    """Create a branch within an active organisation."""

    name: str = Field(..., min_length=2, max_length=150)
    code: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=10)
    is_head_office: bool = False


class BranchOut(BaseModel):
    """Organisation branch DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    name: str
    code: str
    address: str | None
    city: str | None
    state: str | None
    pincode: str | None
    is_head_office: bool
    is_active: bool


class InvitationCreateIn(BaseModel):
    """Invite a mobile user to an active organisation."""

    invited_mobile_number: str = Field(..., min_length=10, max_length=20)
    role: OrganisationRole
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class InvitationOut(BaseModel):
    """Company invitation DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    invited_mobile_number: str
    role: OrganisationRole
    status: InvitationStatus
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class OrganisationMemberOut(BaseModel):
    """Membership entry inside a company workspace."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    user_id: uuid.UUID
    mobile_number: str
    full_name: str | None
    role: OrganisationRole
    status: MembershipStatus
    created_at: datetime


class CompanyDashboardOut(BaseModel):
    """Company Admin welcome dashboard summary (non-financial)."""

    organisation: OrganisationApplicationOut
    current_role: OrganisationRole
    branch_count: int
    active_member_count: int
    pending_invitation_count: int
    member_profile_count: int = 0
    agent_profile_count: int = 0
    subscription: AdminSubscriptionSummaryOut = Field(default_factory=AdminSubscriptionSummaryOut)
    notice: str


class CompanyBrandingOut(BaseModel):
    """Company white-label branding and SaaS pilot quota details."""

    organisation_id: uuid.UUID
    organisation_name: str
    legal_name: str
    brand_display_name: str | None
    brand_tagline: str | None
    primary_color_hex: str
    secondary_color_hex: str
    logo_url: str | None
    subscription_plan: str
    pilot_max_members: int
    pilot_max_schemes: int
    data_export_enabled: bool
    subscription: AdminSubscriptionSummaryOut = Field(default_factory=AdminSubscriptionSummaryOut)


class CompanyBrandingUpdateIn(BaseModel):
    """Company Admin white-label branding update payload."""

    model_config = ConfigDict(extra="forbid")

    brand_display_name: str | None = Field(default=None, max_length=120)
    brand_tagline: str | None = Field(default=None, max_length=200)
    primary_color_hex: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    secondary_color_hex: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("logo_url")
    @classmethod
    def validate_safe_logo_url(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return None
        cleaned = value.strip()
        if not (cleaned.startswith("https://") or cleaned.startswith("/")):
            raise ValueError("logo_url must be an https:// URL or relative '/' path.")
        return cleaned


class AuditLogOut(BaseModel):
    """Audit trail entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    event_type: str
    resource_type: str | None
    resource_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    request_id: str | None
    created_at: datetime
