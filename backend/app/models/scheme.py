"""Tenant-scoped chit scheme, version history, subscription, and schedule models."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    DueStatus,
    InstalmentStatus,
    SchemeStatus,
    SubscriptionStatus,
)


class ChitScheme(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tenant-scoped chit scheme master header."""

    __tablename__ = "chit_schemes"
    __table_args__ = (
        UniqueConstraint("organisation_id", "scheme_code", name="uq_chit_schemes_org_code"),
        UniqueConstraint("organisation_id", "id", name="uq_chit_schemes_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_chit_schemes_org_branch",
            ondelete="RESTRICT",
        ),
        CheckConstraint("current_version_number >= 1", name="ck_chit_schemes_version_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    scheme_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[SchemeStatus] = mapped_column(
        Enum(SchemeStatus, name="scheme_status_enum"),
        nullable=False,
        default=SchemeStatus.DRAFT,
        index=True,
    )
    current_version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    versions: Mapped[list["ChitSchemeVersion"]] = relationship(
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="ChitSchemeVersion.version_number.asc()",
    )
    subscriptions: Mapped[list["SchemeSubscription"]] = relationship(
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="SchemeSubscription.ticket_number.asc()",
    )
    instalments: Mapped[list["SchemeInstalment"]] = relationship(
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="SchemeInstalment.instalment_number.asc()",
    )


class ChitSchemeVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable versioned financial and statutory terms for a chit scheme."""

    __tablename__ = "chit_scheme_versions"
    __table_args__ = (
        UniqueConstraint("scheme_id", "version_number", name="uq_chit_scheme_versions_scheme_ver"),
        UniqueConstraint("organisation_id", "id", name="uq_chit_scheme_versions_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_chit_scheme_versions_org_scheme",
            ondelete="CASCADE",
        ),
        CheckConstraint("version_number >= 1", name="ck_csv_version_positive"),
        CheckConstraint("chit_value_inr > 0", name="ck_csv_chit_value_positive"),
        CheckConstraint("monthly_instalment_inr > 0", name="ck_csv_instalment_positive"),
        CheckConstraint("duration_months >= 2", name="ck_csv_duration_min"),
        CheckConstraint("subscriber_count >= 2", name="ck_csv_subscriber_min"),
        CheckConstraint(
            "duration_months = subscriber_count", name="ck_csv_duration_eq_subscribers"
        ),
        CheckConstraint(
            "monthly_instalment_inr * subscriber_count = chit_value_inr",
            name="ck_csv_value_equation",
        ),
        CheckConstraint("due_day_of_month >= 1 AND due_day_of_month <= 31", name="ck_csv_due_day"),
        CheckConstraint(
            "auction_day_of_month IS NULL OR "
            "(auction_day_of_month >= 1 AND auction_day_of_month <= 31)",
            name="ck_csv_auction_day",
        ),
        CheckConstraint(
            "foreman_commission_percent >= 0 AND foreman_commission_percent <= 7.00",
            name="ck_csv_foreman_commission",
        ),
        CheckConstraint("admission_fee_inr >= 0", name="ck_csv_admission_fee"),
        CheckConstraint(
            "late_fee_percent >= 0 AND late_fee_percent <= 24.00",
            name="ck_csv_late_fee",
        ),
        CheckConstraint(
            "min_bid_discount_percent >= 0 AND max_bid_discount_percent <= 40.00 "
            "AND min_bid_discount_percent <= max_bid_discount_percent",
            name="ck_csv_bid_discount_range",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    change_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    chit_value_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    monthly_instalment_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    duration_months: Mapped[int] = mapped_column(Integer, nullable=False)
    subscriber_count: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_day_of_month: Mapped[int] = mapped_column(Integer, nullable=False)
    auction_day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)

    foreman_commission_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("5.00")
    )
    admission_fee_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    late_fee_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )
    min_bid_discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("5.00")
    )
    max_bid_discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("30.00")
    )
    pso_or_sanction_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    allow_multiple_tickets_per_member: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    scheme: Mapped[ChitScheme] = relationship(back_populates="versions")


class SchemeSubscription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Member enrolment and ticket allocation inside a chit scheme."""

    __tablename__ = "scheme_subscriptions"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_scheme_subscriptions_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_scheme_subscriptions_org_scheme",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_scheme_subscriptions_org_member",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_scheme_subscriptions_active_ticket",
            "scheme_id",
            "ticket_number",
            unique=True,
            postgresql_where=text("status <> 'WITHDRAWN'"),
        ),
        CheckConstraint("ticket_number >= 1", name="ck_scheme_subscriptions_ticket_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    ticket_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, name="subscription_status_enum"),
        nullable=False,
        default=SubscriptionStatus.ACTIVE,
        index=True,
    )
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    enrolled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_prized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prized_instalment_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    scheme: Mapped[ChitScheme] = relationship(back_populates="subscriptions")
    dues: Mapped[list["SubscriptionDue"]] = relationship(
        back_populates="subscription",
        cascade="all, delete-orphan",
        order_by="SubscriptionDue.instalment_number.asc()",
    )


class SchemeInstalment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Generated monthly instalment cycle schedule for an activated chit scheme."""

    __tablename__ = "scheme_instalments"
    __table_args__ = (
        UniqueConstraint("scheme_id", "instalment_number", name="uq_scheme_instalments_scheme_num"),
        UniqueConstraint("organisation_id", "id", name="uq_scheme_instalments_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_scheme_instalments_org_scheme",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_version_id"],
            ["chit_scheme_versions.organisation_id", "chit_scheme_versions.id"],
            name="fk_scheme_instalments_org_version",
            ondelete="RESTRICT",
        ),
        CheckConstraint("instalment_number >= 1", name="ck_scheme_instalments_num_positive"),
        CheckConstraint("scheduled_amount_inr > 0", name="ck_scheme_instalments_amount_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    scheme_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    instalment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    scheduled_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[InstalmentStatus] = mapped_column(
        Enum(InstalmentStatus, name="instalment_status_enum"),
        nullable=False,
        default=InstalmentStatus.UPCOMING,
        index=True,
    )

    scheme: Mapped[ChitScheme] = relationship(back_populates="instalments")
    dues: Mapped[list["SubscriptionDue"]] = relationship(
        back_populates="instalment",
        cascade="all, delete-orphan",
        overlaps="dues,subscription",
    )


class SubscriptionDue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Generated member-wise instalment due linked to a scheme subscription and cycle."""

    __tablename__ = "subscription_dues"
    __table_args__ = (
        UniqueConstraint("subscription_id", "instalment_id", name="uq_subscription_dues_sub_inst"),
        UniqueConstraint("organisation_id", "id", name="uq_subscription_dues_org_id_id"),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_subscription_dues_org_scheme",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_subscription_dues_org_subscription",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "instalment_id"],
            ["scheme_instalments.organisation_id", "scheme_instalments.id"],
            name="fk_subscription_dues_org_instalment",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_subscription_dues_org_member",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_version_id"],
            ["chit_scheme_versions.organisation_id", "chit_scheme_versions.id"],
            name="fk_subscription_dues_org_version",
            ondelete="RESTRICT",
        ),
        CheckConstraint("instalment_number >= 1", name="ck_subscription_dues_num_positive"),
        CheckConstraint("amount_due_inr >= 0", name="ck_subscription_dues_amount_nonneg"),
        CheckConstraint("base_due_amount_inr >= 0", name="ck_subscription_dues_base_nonneg"),
        CheckConstraint("dividend_rebate_inr >= 0", name="ck_subscription_dues_rebate_nonneg"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    instalment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    scheme_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    instalment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    base_due_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    dividend_rebate_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    amount_due_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[DueStatus] = mapped_column(
        Enum(DueStatus, name="due_status_enum"),
        nullable=False,
        default=DueStatus.PENDING,
        index=True,
    )

    subscription: Mapped[SchemeSubscription] = relationship(
        back_populates="dues",
        overlaps="dues,instalment",
    )
    instalment: Mapped[SchemeInstalment] = relationship(
        back_populates="dues",
        overlaps="dues,subscription",
    )
