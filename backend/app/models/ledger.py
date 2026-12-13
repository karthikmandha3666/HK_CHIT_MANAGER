"""Tenant-scoped Phase 5 approved payment ledger, decisions, receipts, reversals, and alerts."""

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
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import PaymentDecisionType, PaymentMode, ReceiptStatus


class OrganisationReceiptCounter(Base):
    """Per-organisation atomic counter guaranteeing unique sequential receipt numbers."""

    __tablename__ = "organisation_receipt_counters"

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    last_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ApprovedPayment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable Company Admin verified financial payment record (Phase 5).

    Kept strictly separate from unapproved payment_submissions. Never deleted;
    reversals set is_reversed=True and append a PaymentReversal record.
    """

    __tablename__ = "approved_payments"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_approved_payments_org_id_id"),
        UniqueConstraint("payment_submission_id", name="uq_approved_payments_submission"),
        ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_ap_org_submission",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ap_org_member",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "collected_by_agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_ap_org_agent",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount_inr > 0", name="ck_ap_amount_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_submission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    collected_by_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    approved_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    payment_mode: Mapped[PaymentMode] = mapped_column(
        Enum(PaymentMode, name="payment_mode_enum", create_type=False),
        nullable=False,
    )
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    external_transaction_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provisional_ack_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    approval_remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_reversed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    allocations: Mapped[list["ApprovedPaymentAllocation"]] = relationship(
        back_populates="approved_payment",
        cascade="all, delete-orphan",
    )
    receipt: Mapped["PaymentReceipt | None"] = relationship(
        back_populates="approved_payment",
        uselist=False,
    )
    reversal: Mapped["PaymentReversal | None"] = relationship(
        back_populates="approved_payment",
        uselist=False,
    )


class ApprovedPaymentAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Verified allocation settling a full or partial member instalment due."""

    __tablename__ = "approved_payment_allocations"
    __table_args__ = (
        UniqueConstraint("approved_payment_id", "subscription_due_id", name="uq_apa_pay_due"),
        ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_apa_org_approved_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "subscription_due_id"],
            ["subscription_dues.organisation_id", "subscription_dues.id"],
            name="fk_apa_org_due",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_apa_org_scheme",
            ondelete="RESTRICT",
        ),
        CheckConstraint("allocated_amount_inr > 0", name="ck_apa_amount_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approved_payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    subscription_due_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    allocated_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_reversed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    approved_payment: Mapped[ApprovedPayment] = relationship(back_populates="allocations")


class PaymentDecision(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only verification decision log (approve / reject / reverse)."""

    __tablename__ = "payment_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_pd_org_submission",
            ondelete="RESTRICT",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    decided_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[PaymentDecisionType] = mapped_column(
        Enum(PaymentDecisionType, name="payment_decision_type_enum"),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PaymentReceipt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Official numbered company receipt generated solely after approval."""

    __tablename__ = "payment_receipts"
    __table_args__ = (
        UniqueConstraint("approved_payment_id", name="uq_payment_receipts_approved_payment"),
        UniqueConstraint("organisation_id", "receipt_number", name="uq_payment_receipts_org_num"),
        UniqueConstraint("verification_code", name="uq_payment_receipts_verification_code"),
        ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_pr_org_approved_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_pr_org_member",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount_inr > 0", name="ck_pr_amount_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approved_payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    receipt_number: Mapped[str] = mapped_column(String(40), nullable=False)
    verification_code: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[ReceiptStatus] = mapped_column(
        Enum(ReceiptStatus, name="receipt_status_enum"),
        nullable=False,
        default=ReceiptStatus.ISSUED,
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    approved_payment: Mapped[ApprovedPayment] = relationship(
        back_populates="receipt",
        overlaps="reversal",
    )


class PaymentReversal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Controlled reversal / adjustment entry preserving the original approved payment."""

    __tablename__ = "payment_reversals"
    __table_args__ = (
        UniqueConstraint("approved_payment_id", name="uq_payment_reversals_approved_payment"),
        UniqueConstraint("organisation_id", "reversal_reference", name="uq_payment_reversals_ref"),
        ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_prev_org_approved_payment",
            ondelete="RESTRICT",
        ),
        CheckConstraint("reversal_amount_inr > 0", name="ck_prev_amount_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approved_payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reversed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reversal_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    reversal_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    adjustment_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reversed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    approved_payment: Mapped[ApprovedPayment] = relationship(
        back_populates="reversal",
        overlaps="receipt",
    )


class MemberNotification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tenant-scoped in-app payment & receipt notifications for members."""

    __tablename__ = "member_notifications"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_mn_org_member",
            ondelete="CASCADE",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    body: Mapped[str] = mapped_column(String(500), nullable=False)
    related_resource_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    related_resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
