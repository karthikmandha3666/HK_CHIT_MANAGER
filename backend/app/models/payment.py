"""Tenant-scoped Phase 4 payment submission, due allocation, and private proof models."""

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
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import PaymentMode, SubmissionStatus, SubmittedByRole


class PaymentSubmission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Unapproved payment information or provisional cash collection record.

    Kept strictly separate from approved financial ledger records (Phase 5).
    """

    __tablename__ = "payment_submissions"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_payment_submissions_org_id_id"),
        UniqueConstraint(
            "organisation_id",
            "submission_reference",
            name="uq_payment_submissions_org_ref",
        ),
        UniqueConstraint(
            "organisation_id",
            "submitted_by_user_id",
            "idempotency_key",
            name="uq_payment_submissions_idempotency",
        ),
        Index(
            "uq_payment_submissions_active_ext_ref",
            "organisation_id",
            "payment_mode",
            text("lower(external_transaction_ref)"),
            unique=True,
            postgresql_where=text(
                "external_transaction_ref IS NOT NULL AND status NOT IN ('REJECTED', 'REVERSED')"
            ),
        ),
        Index(
            "uq_payment_submissions_org_prov_ack",
            "organisation_id",
            "provisional_ack_number",
            unique=True,
            postgresql_where=text("provisional_ack_number IS NOT NULL"),
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_payment_submissions_org_member",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "collected_by_agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_payment_submissions_org_agent",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount_inr > 0", name="ck_payment_submissions_amount_positive"),
        CheckConstraint(
            "payment_mode = 'CASH' OR (external_transaction_ref IS NOT NULL "
            "AND length(trim(external_transaction_ref)) >= 4)",
            name="ck_payment_submissions_ext_ref_required",
        ),
        CheckConstraint(
            "payment_mode <> 'CASH' OR submitted_by_role = 'COLLECTION_AGENT'",
            name="ck_payment_submissions_cash_agent_only",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    collected_by_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    submitted_by_role: Mapped[SubmittedByRole] = mapped_column(
        Enum(SubmittedByRole, name="submitted_by_role_enum"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    submission_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    payment_mode: Mapped[PaymentMode] = mapped_column(
        Enum(PaymentMode, name="payment_mode_enum"),
        nullable=False,
        index=True,
    )
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    external_transaction_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[SubmissionStatus] = mapped_column(
        Enum(SubmissionStatus, name="submission_status_enum"),
        nullable=False,
        default=SubmissionStatus.SUBMITTED,
        index=True,
    )
    provisional_ack_issued: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provisional_ack_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_proof_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verification_started_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    allocations: Mapped[list["PaymentSubmissionAllocation"]] = relationship(
        back_populates="submission",
        cascade="all, delete-orphan",
    )
    proof_files: Mapped[list["PaymentProofFile"]] = relationship(
        back_populates="submission",
        cascade="all, delete-orphan",
    )


class PaymentSubmissionAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Proposed allocation of a payment submission against specific member instalment dues."""

    __tablename__ = "payment_submission_allocations"
    __table_args__ = (
        UniqueConstraint(
            "payment_submission_id",
            "subscription_due_id",
            name="uq_psa_submission_due",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_psa_org_submission",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "subscription_due_id"],
            ["subscription_dues.organisation_id", "subscription_dues.id"],
            name="fk_psa_org_due",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_psa_org_scheme",
            ondelete="RESTRICT",
        ),
        CheckConstraint("allocated_amount_inr > 0", name="ck_psa_amount_positive"),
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
    subscription_due_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    allocated_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    submission: Mapped[PaymentSubmission] = relationship(
        back_populates="allocations",
        overlaps="proof_files",
    )


class PaymentProofFile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Access-controlled metadata for private payment proof documents/screenshots."""

    __tablename__ = "payment_proof_files"
    __table_args__ = (
        UniqueConstraint("storage_key", name="uq_payment_proof_files_storage_key"),
        ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_ppf_org_submission",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ppf_org_member",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 5242880",
            name="ck_ppf_size_bounds",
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
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)

    submission: Mapped[PaymentSubmission] = relationship(
        back_populates="proof_files",
        overlaps="allocations",
    )
