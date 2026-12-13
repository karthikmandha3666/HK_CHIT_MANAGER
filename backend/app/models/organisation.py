"""Tenant organisation, memberships, company profiles, branches, and invitations."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    InvitationStatus,
    MembershipStatus,
    OrganisationRole,
    OrganisationStatus,
)


class Organisation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Top-level tenant entity representing an independent chit fund company."""

    __tablename__ = "organisations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    status: Mapped[OrganisationStatus] = mapped_column(
        Enum(OrganisationStatus, name="organisation_status_enum", native_enum=True),
        nullable=False,
        default=OrganisationStatus.PENDING_APPROVAL,
        server_default=OrganisationStatus.PENDING_APPROVAL.value,
        index=True,
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    disabled_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    profile = relationship(
        "CompanyProfile",
        back_populates="organisation",
        uselist=False,
        cascade="all, delete-orphan",
    )
    memberships = relationship(
        "OrganisationUser",
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    branches = relationship(
        "OrganisationBranch",
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    invitations = relationship(
        "CompanyInvitation",
        back_populates="organisation",
        cascade="all, delete-orphan",
    )


class OrganisationUser(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Membership linking a global user to an organisation with role and status."""

    __tablename__ = "organisation_users"
    __table_args__ = (
        UniqueConstraint("organisation_id", "user_id", name="uq_organisation_users_org_user"),
        UniqueConstraint("organisation_id", "id", name="uq_organisation_users_org_id_id"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[OrganisationRole] = mapped_column(
        Enum(OrganisationRole, name="organisation_role_enum", native_enum=True),
        nullable=False,
    )
    status: Mapped[MembershipStatus] = mapped_column(
        Enum(MembershipStatus, name="membership_status_enum", native_enum=True),
        nullable=False,
        default=MembershipStatus.ACTIVE,
        server_default=MembershipStatus.ACTIVE.value,
        index=True,
    )

    organisation = relationship("Organisation", back_populates="memberships")
    user = relationship("User", back_populates="memberships", foreign_keys=[user_id])


class CompanyProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Legal, registration, contact, branding, and SaaS pilot metadata for an organisation."""

    __tablename__ = "company_profiles"
    __table_args__ = (
        CheckConstraint(
            "primary_color_hex ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_cp_primary_color_hex",
        ),
        CheckConstraint(
            "secondary_color_hex ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_cp_secondary_color_hex",
        ),
        CheckConstraint("pilot_max_members >= 1", name="ck_cp_pilot_max_members"),
        CheckConstraint("pilot_max_schemes >= 1", name="ck_cp_pilot_max_schemes"),
        CheckConstraint(
            "subscription_plan IN ('PILOT_FREE', 'STANDARD', 'ENTERPRISE')",
            name="ck_cp_subscription_plan",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    legal_name: Mapped[str] = mapped_column(String(220), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pan_or_tax_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pincode: Mapped[str] = mapped_column(String(10), nullable=False)

    # Phase 9 white-label branding & free-pilot subscription configuration
    brand_display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    brand_tagline: Mapped[str | None] = mapped_column(String(200), nullable=True)
    primary_color_hex: Mapped[str] = mapped_column(
        String(7), nullable=False, default="#001428", server_default="#001428"
    )
    secondary_color_hex: Mapped[str] = mapped_column(
        String(7), nullable=False, default="#006965", server_default="#006965"
    )
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    subscription_plan: Mapped[str] = mapped_column(
        String(40), nullable=False, default="PILOT_FREE", server_default="PILOT_FREE"
    )
    pilot_max_members: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default="50"
    )
    pilot_max_schemes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default="5"
    )
    data_export_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    organisation = relationship("Organisation", back_populates="profile")


class OrganisationBranch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Physical or operational branch belonging to an organisation."""

    __tablename__ = "organisation_branches"
    __table_args__ = (
        UniqueConstraint("organisation_id", "code", name="uq_organisation_branches_org_code"),
        UniqueConstraint("organisation_id", "id", name="uq_organisation_branches_org_id_id"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_head_office: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    organisation = relationship("Organisation", back_populates="branches")


class CompanyInvitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Time-bound invitation for a mobile user to join an organisation."""

    __tablename__ = "company_invitations"

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invited_mobile_number: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    role: Mapped[OrganisationRole] = mapped_column(
        Enum(OrganisationRole, name="organisation_role_enum", create_type=False),
        nullable=False,
    )
    status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus, name="invitation_status_enum", native_enum=True),
        nullable=False,
        default=InvitationStatus.PENDING,
        server_default=InvitationStatus.PENDING.value,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    invited_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    accepted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    organisation = relationship("Organisation", back_populates="invitations")
