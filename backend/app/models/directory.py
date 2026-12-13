"""Tenant-scoped collection agent and chit member directory models."""

import uuid

from sqlalchemy import (
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import AgentStatus, MemberStatus


class AgentProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Collection agent profile scoped strictly to an organisation."""

    __tablename__ = "agent_profiles"
    __table_args__ = (
        UniqueConstraint("organisation_id", "agent_code", name="uq_agent_profiles_org_code"),
        UniqueConstraint("organisation_id", "mobile_number", name="uq_agent_profiles_org_mobile"),
        UniqueConstraint("organisation_id", "id", name="uq_agent_profiles_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_agent_profiles_org_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "organisation_user_id"],
            ["organisation_users.organisation_id", "organisation_users.id"],
            name="fk_agent_profiles_org_membership",
            ondelete="SET NULL",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    organisation_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    agent_code: Mapped[str] = mapped_column(String(40), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    zone: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[AgentStatus] = mapped_column(
        Enum(AgentStatus, name="agent_status_enum", native_enum=True),
        nullable=False,
        default=AgentStatus.ACTIVE,
        server_default=AgentStatus.ACTIVE.value,
        index=True,
    )

    assigned_members = relationship(
        "MemberProfile",
        back_populates="assigned_agent",
        foreign_keys="MemberProfile.assigned_agent_id",
    )


class MemberProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Member profile scoped strictly to an organisation."""

    __tablename__ = "member_profiles"
    __table_args__ = (
        UniqueConstraint("organisation_id", "member_code", name="uq_member_profiles_org_code"),
        UniqueConstraint("organisation_id", "mobile_number", name="uq_member_profiles_org_mobile"),
        UniqueConstraint("organisation_id", "id", name="uq_member_profiles_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_member_profiles_org_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "organisation_user_id"],
            ["organisation_users.organisation_id", "organisation_users.id"],
            name="fk_member_profiles_org_membership",
            ondelete="SET NULL",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "assigned_agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_member_profiles_org_agent",
            ondelete="SET NULL",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    organisation_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    assigned_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    member_code: Mapped[str] = mapped_column(String(40), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nominee_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    nominee_relationship: Mapped[str | None] = mapped_column(String(60), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[MemberStatus] = mapped_column(
        Enum(MemberStatus, name="member_status_enum", native_enum=True),
        nullable=False,
        default=MemberStatus.ACTIVE,
        server_default=MemberStatus.ACTIVE.value,
        index=True,
    )

    assigned_agent = relationship(
        "AgentProfile",
        back_populates="assigned_members",
        foreign_keys=[assigned_agent_id],
    )
