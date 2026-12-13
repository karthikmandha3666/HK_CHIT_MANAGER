"""Pydantic schemas for Phase 2 member and agent management."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AgentStatus, MembershipStatus, MemberStatus


class AgentCreateIn(BaseModel):
    """Create a collection agent profile within the active organisation."""

    agent_code: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    full_name: str = Field(..., min_length=2, max_length=150)
    mobile_number: str = Field(..., min_length=10, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    zone: str | None = Field(default=None, max_length=120)
    branch_id: uuid.UUID | None = None
    send_invitation: bool = True
    invitation_expires_in_hours: int = Field(default=72, ge=1, le=720)


class AgentUpdateIn(BaseModel):
    """Update a collection agent profile."""

    agent_code: str | None = Field(
        default=None, min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$"
    )
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    zone: str | None = Field(default=None, max_length=120)
    branch_id: uuid.UUID | None = None


class AgentStatusUpdateIn(BaseModel):
    """Change operational status of a collection agent."""

    status: AgentStatus


class AgentSummaryOut(BaseModel):
    """Compact agent summary embedded in member detail responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_code: str
    full_name: str
    mobile_number: str
    zone: str | None
    status: AgentStatus


class AgentProfileOut(BaseModel):
    """Full collection agent profile response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    branch_id: uuid.UUID | None
    user_id: uuid.UUID | None
    organisation_user_id: uuid.UUID | None
    agent_code: str
    full_name: str
    mobile_number: str
    email: str | None
    zone: str | None
    status: AgentStatus
    assigned_member_count: int = 0
    membership_status: MembershipStatus | None = None
    created_at: datetime
    updated_at: datetime


class AgentListOut(BaseModel):
    """Paginated list of collection agents."""

    items: list[AgentProfileOut]
    total: int
    page: int
    page_size: int


class MemberCreateIn(BaseModel):
    """Create a member profile within the active organisation."""

    member_code: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    full_name: str = Field(..., min_length=2, max_length=150)
    mobile_number: str = Field(..., min_length=10, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=10, pattern=r"^\d{6}$")
    nominee_name: str | None = Field(default=None, max_length=150)
    nominee_relationship: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=1000)
    branch_id: uuid.UUID | None = None
    assigned_agent_id: uuid.UUID | None = None
    send_invitation: bool = True
    invitation_expires_in_hours: int = Field(default=72, ge=1, le=720)


class MemberUpdateIn(BaseModel):
    """Update member profile details."""

    member_code: str | None = Field(
        default=None, min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$"
    )
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=10, pattern=r"^\d{6}$")
    nominee_name: str | None = Field(default=None, max_length=150)
    nominee_relationship: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=1000)
    branch_id: uuid.UUID | None = None


class MemberStatusUpdateIn(BaseModel):
    """Change operational status of a member."""

    status: MemberStatus


class MemberAssignAgentIn(BaseModel):
    """Assign or unassign a collection agent for a member."""

    agent_id: uuid.UUID | None = None


class MemberProfileOut(BaseModel):
    """Member profile response with assignment and branch metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    branch_id: uuid.UUID | None
    branch_name: str | None = None
    user_id: uuid.UUID | None
    organisation_user_id: uuid.UUID | None
    assigned_agent_id: uuid.UUID | None
    assigned_agent: AgentSummaryOut | None = None
    member_code: str
    full_name: str
    mobile_number: str
    email: str | None
    address: str | None
    city: str | None
    state: str | None
    pincode: str | None
    nominee_name: str | None
    nominee_relationship: str | None
    notes: str | None
    status: MemberStatus
    membership_status: MembershipStatus | None = None
    created_at: datetime
    updated_at: datetime


class MemberListOut(BaseModel):
    """Paginated list of members."""

    items: list[MemberProfileOut]
    total: int
    page: int
    page_size: int


class InvitationResendIn(BaseModel):
    """Optional expiry override when resending an invitation."""

    expires_in_hours: int = Field(default=72, ge=1, le=720)


class MemberSelfProfileOut(BaseModel):
    """Self-service view for an authenticated Member inside their active company."""

    organisation_id: uuid.UUID
    organisation_name: str
    profile: MemberProfileOut


class AgentSelfProfileOut(BaseModel):
    """Self-service view for an authenticated Collection Agent."""

    organisation_id: uuid.UUID
    organisation_name: str
    profile: AgentProfileOut
