"""Authentication, OTP, session, and membership summary schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MembershipStatus, OrganisationRole, OrganisationStatus


class OtpRequestIn(BaseModel):
    """Request an OTP for mobile login."""

    mobile_number: str = Field(..., min_length=10, max_length=20)
    full_name: str | None = Field(default=None, max_length=150)


class OtpRequestOut(BaseModel):
    """Response confirming OTP dispatch (staging OTP only in allowlisted staging mode)."""

    challenge_id: uuid.UUID
    mobile_number: str
    expires_in_seconds: int
    message: str
    staging_test_mode: bool = False
    staging_test_otp: str | None = None


class OtpVerifyIn(BaseModel):
    """Verify an OTP and establish a session."""

    mobile_number: str = Field(..., min_length=10, max_length=20)
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    full_name: str | None = Field(default=None, max_length=150)


class MembershipSummaryOut(BaseModel):
    """Summary of a user's membership in an organisation."""

    model_config = ConfigDict(from_attributes=True)

    membership_id: uuid.UUID
    organisation_id: uuid.UUID
    organisation_name: str
    organisation_slug: str
    organisation_status: OrganisationStatus
    rejection_reason: str | None = None
    disabled_reason: str | None = None
    role: OrganisationRole
    membership_status: MembershipStatus


class UserOut(BaseModel):
    """Authenticated user profile."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mobile_number: str
    full_name: str | None
    is_platform_super_admin: bool
    is_active: bool


class AuthSessionOut(BaseModel):
    """Response returned after successful OTP verification or /me lookup."""

    access_token: str | None = None
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut
    active_organisation_id: uuid.UUID | None = None
    memberships: list[MembershipSummaryOut]


class SwitchOrganisationIn(BaseModel):
    """Request to set the active organisation on the current session."""

    organisation_id: uuid.UUID
