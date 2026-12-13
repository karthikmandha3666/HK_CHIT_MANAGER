"""Tenant-scoped Phase 7 cash handover, discrepancy history, and bank reconciliation models."""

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
    CashHandoverStatus,
    DiscrepancyStatus,
    DiscrepancyType,
    HandoverMode,
    SettlementStatus,
)


class AgentCashHandover(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Batch of provisional agent cash collections submitted for Company Admin verification."""

    __tablename__ = "agent_cash_handovers"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_ach_org_id_id"),
        UniqueConstraint("organisation_id", "handover_reference", name="uq_ach_org_ref"),
        ForeignKeyConstraint(
            ["organisation_id", "agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_ach_org_agent",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_ach_org_branch",
            ondelete="RESTRICT",
        ),
        CheckConstraint("expected_total_inr > 0", name="ck_ach_expected_positive"),
        CheckConstraint("reported_total_inr > 0", name="ck_ach_reported_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    handover_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    handover_mode: Mapped[HandoverMode] = mapped_column(
        Enum(HandoverMode, name="handover_mode_enum"),
        nullable=False,
    )
    handover_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    expected_total_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reported_total_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    verified_total_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    status: Mapped[CashHandoverStatus] = mapped_column(
        Enum(CashHandoverStatus, name="cash_handover_status_enum"),
        nullable=False,
        default=CashHandoverStatus.SUBMITTED,
        index=True,
    )
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)

    items: Mapped[list["CashHandoverItem"]] = relationship(
        back_populates="handover",
        cascade="all, delete-orphan",
    )


class CashHandoverItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual agent cash submission included in an AgentCashHandover batch."""

    __tablename__ = "cash_handover_items"
    __table_args__ = (
        Index(
            "uq_chi_active_submission",
            "payment_submission_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        ForeignKeyConstraint(
            ["organisation_id", "cash_handover_id"],
            ["agent_cash_handovers.organisation_id", "agent_cash_handovers.id"],
            name="fk_chi_org_handover",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "payment_submission_id"],
            ["payment_submissions.organisation_id", "payment_submissions.id"],
            name="fk_chi_org_submission",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount_inr > 0", name="ck_chi_amount_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cash_handover_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    payment_submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    handover: Mapped[AgentCashHandover] = relationship(back_populates="items")


class CashDiscrepancy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Recorded variance between expected agent cash handover and actual verified cash."""

    __tablename__ = "cash_discrepancies"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_cd_org_id_id"),
        UniqueConstraint("organisation_id", "discrepancy_reference", name="uq_cd_org_ref"),
        ForeignKeyConstraint(
            ["organisation_id", "cash_handover_id"],
            ["agent_cash_handovers.organisation_id", "agent_cash_handovers.id"],
            name="fk_cd_org_handover",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "agent_id"],
            ["agent_profiles.organisation_id", "agent_profiles.id"],
            name="fk_cd_org_agent",
            ondelete="RESTRICT",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cash_handover_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    discrepancy_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    expected_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    actual_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    variance_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discrepancy_type: Mapped[DiscrepancyType] = mapped_column(
        Enum(DiscrepancyType, name="discrepancy_type_enum"),
        nullable=False,
    )
    status: Mapped[DiscrepancyStatus] = mapped_column(
        Enum(DiscrepancyStatus, name="discrepancy_status_enum"),
        nullable=False,
        default=DiscrepancyStatus.OPEN,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    resolution_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    history: Mapped[list["CashDiscrepancyHistory"]] = relationship(
        back_populates="discrepancy",
        order_by="CashDiscrepancyHistory.acted_at.asc()",
    )


class CashDiscrepancyHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only adjustment & resolution log preserving full discrepancy history."""

    __tablename__ = "cash_discrepancy_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organisation_id", "cash_discrepancy_id"],
            ["cash_discrepancies.organisation_id", "cash_discrepancies.id"],
            name="fk_cdh_org_discrepancy",
            ondelete="RESTRICT",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cash_discrepancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_status: Mapped[DiscrepancyStatus | None] = mapped_column(
        Enum(DiscrepancyStatus, name="discrepancy_status_enum", create_type=False),
        nullable=True,
    )
    new_status: Mapped[DiscrepancyStatus] = mapped_column(
        Enum(DiscrepancyStatus, name="discrepancy_status_enum", create_type=False),
        nullable=False,
    )
    notes: Mapped[str] = mapped_column(String(500), nullable=False)
    acted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    discrepancy: Mapped[CashDiscrepancy] = relationship(back_populates="history")


class BankReconciliation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Bank statement settlement match distinct from payment approval (prevents double matching)."""

    __tablename__ = "bank_reconciliations"
    __table_args__ = (
        UniqueConstraint("approved_payment_id", name="uq_br_approved_payment"),
        UniqueConstraint("organisation_id", "reconciliation_reference", name="uq_br_org_ref"),
        UniqueConstraint("organisation_id", "bank_statement_ref", name="uq_br_org_stmt_ref"),
        ForeignKeyConstraint(
            ["organisation_id", "approved_payment_id"],
            ["approved_payments.organisation_id", "approved_payments.id"],
            name="fk_br_org_approved_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_br_org_branch",
            ondelete="RESTRICT",
        ),
        CheckConstraint("settled_amount_inr > 0", name="ck_br_settled_positive"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approved_payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reconciliation_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    bank_statement_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    bank_account_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    settled_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    settled_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    settlement_status: Mapped[SettlementStatus] = mapped_column(
        Enum(SettlementStatus, name="settlement_status_enum"),
        nullable=False,
        default=SettlementStatus.SETTLED,
    )
    remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reconciled_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reconciled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
