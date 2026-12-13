"""Phase 8 tenant-scoped chit auction, bid, dividend, and prize payout models."""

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
from app.models.enums import AuctionMode, AuctionStatus, PayoutStatus


class ChitAuction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Completed or cancelled monthly auction event bound to an exact scheme version."""

    __tablename__ = "chit_auctions"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_ca_org_id_id"),
        UniqueConstraint("organisation_id", "auction_reference", name="uq_ca_org_reference"),
        Index(
            "uq_ca_active_scheme_instalment",
            "scheme_id",
            "instalment_id",
            unique=True,
            postgresql_where=text("status <> 'CANCELLED'"),
        ),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_ca_org_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_ca_org_scheme",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_version_id"],
            ["chit_scheme_versions.organisation_id", "chit_scheme_versions.id"],
            name="fk_ca_org_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "instalment_id"],
            ["scheme_instalments.organisation_id", "scheme_instalments.id"],
            name="fk_ca_org_instalment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "winning_subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_ca_org_winning_sub",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "winning_member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ca_org_winning_member",
            ondelete="RESTRICT",
        ),
        CheckConstraint("instalment_number >= 1", name="ck_ca_instalment_positive"),
        CheckConstraint("winning_ticket_number >= 1", name="ck_ca_ticket_positive"),
        CheckConstraint("chit_value_inr > 0", name="ck_ca_chit_value_positive"),
        CheckConstraint(
            "bid_discount_percent >= 0 AND bid_discount_percent <= 40.00",
            name="ck_ca_bid_discount_pct",
        ),
        CheckConstraint("bid_discount_inr >= 0", name="ck_ca_bid_discount_nonneg"),
        CheckConstraint(
            "foreman_commission_percent >= 0 AND foreman_commission_percent <= 7.00",
            name="ck_ca_commission_pct",
        ),
        CheckConstraint("foreman_commission_inr >= 0", name="ck_ca_commission_nonneg"),
        CheckConstraint("net_payout_inr >= 0", name="ck_ca_net_payout_nonneg"),
        CheckConstraint("dividend_pool_inr >= 0", name="ck_ca_dividend_pool_nonneg"),
        CheckConstraint("per_ticket_dividend_inr >= 0", name="ck_ca_per_ticket_div_nonneg"),
        CheckConstraint("dividend_remainder_inr >= 0", name="ck_ca_div_remainder_nonneg"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    scheme_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    instalment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    winning_subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    winning_member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    auction_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    instalment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    winning_ticket_number: Mapped[int] = mapped_column(Integer, nullable=False)
    auction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    auction_mode: Mapped[AuctionMode] = mapped_column(
        Enum(AuctionMode, name="auction_mode_enum"),
        nullable=False,
    )
    status: Mapped[AuctionStatus] = mapped_column(
        Enum(AuctionStatus, name="auction_status_enum"),
        nullable=False,
        default=AuctionStatus.COMPLETED,
        index=True,
    )

    chit_value_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    bid_discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    bid_discount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    foreman_commission_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    foreman_commission_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    net_payout_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    dividend_pool_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    per_ticket_dividend_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    dividend_remainder_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    subscriber_count_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    dividend_target_instalment_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    require_zero_overdue_applied: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    eligibility_waiver_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    bids: Mapped[list["AuctionBid"]] = relationship(
        back_populates="auction",
        order_by="AuctionBid.bid_discount_inr.desc()",
    )
    dividends: Mapped[list["AuctionDividendAllocation"]] = relationship(
        back_populates="auction",
        order_by="AuctionDividendAllocation.ticket_number.asc()",
    )
    payouts: Mapped[list["PrizePayout"]] = relationship(
        back_populates="auction",
        order_by="PrizePayout.created_at.desc()",
    )


class AuctionBid(UUIDPrimaryKeyMixin, Base):
    """Append-only bid log entries recorded for an auction cycle."""

    __tablename__ = "auction_bids"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organisation_id", "auction_id"],
            ["chit_auctions.organisation_id", "chit_auctions.id"],
            name="fk_ab_org_auction",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_ab_org_subscription",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ab_org_member",
            ondelete="RESTRICT",
        ),
        CheckConstraint("ticket_number >= 1", name="ck_ab_ticket_positive"),
        CheckConstraint(
            "bid_discount_percent >= 0 AND bid_discount_percent <= 40.00",
            name="ck_ab_discount_pct",
        ),
        CheckConstraint("bid_discount_inr >= 0", name="ck_ab_discount_nonneg"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    auction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ticket_number: Mapped[int] = mapped_column(Integer, nullable=False)
    bid_discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    bid_discount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    is_winning_bid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    entered_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    auction: Mapped[ChitAuction] = relationship(back_populates="bids")


class AuctionDividendAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-ticket auction dividend allocation and due rebate linkage."""

    __tablename__ = "auction_dividend_allocations"
    __table_args__ = (
        UniqueConstraint("auction_id", "subscription_id", name="uq_ada_auction_subscription"),
        ForeignKeyConstraint(
            ["organisation_id", "auction_id"],
            ["chit_auctions.organisation_id", "chit_auctions.id"],
            name="fk_ada_org_auction",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_ada_org_subscription",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_ada_org_member",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "target_due_id"],
            ["subscription_dues.organisation_id", "subscription_dues.id"],
            name="fk_ada_org_target_due",
            ondelete="RESTRICT",
        ),
        CheckConstraint("dividend_amount_inr >= 0", name="ck_ada_amount_nonneg"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    auction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    target_due_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ticket_number: Mapped[int] = mapped_column(Integer, nullable=False)
    dividend_amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    applied_to_next_due: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reversed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    auction: Mapped[ChitAuction] = relationship(back_populates="dividends")


class PrizePayout(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Winner prize payout record separating approval from executed bank transfer."""

    __tablename__ = "prize_payouts"
    __table_args__ = (
        UniqueConstraint("organisation_id", "id", name="uq_pp_org_id_id"),
        UniqueConstraint("organisation_id", "payout_reference", name="uq_pp_org_reference"),
        Index(
            "uq_pp_active_auction",
            "auction_id",
            unique=True,
            postgresql_where=text("status <> 'REVERSED'"),
        ),
        ForeignKeyConstraint(
            ["organisation_id", "branch_id"],
            ["organisation_branches.organisation_id", "organisation_branches.id"],
            name="fk_pp_org_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "auction_id"],
            ["chit_auctions.organisation_id", "chit_auctions.id"],
            name="fk_pp_org_auction",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "scheme_id"],
            ["chit_schemes.organisation_id", "chit_schemes.id"],
            name="fk_pp_org_scheme",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "winning_subscription_id"],
            ["scheme_subscriptions.organisation_id", "scheme_subscriptions.id"],
            name="fk_pp_org_subscription",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organisation_id", "winning_member_id"],
            ["member_profiles.organisation_id", "member_profiles.id"],
            name="fk_pp_org_member",
            ondelete="RESTRICT",
        ),
        CheckConstraint("gross_chit_value_inr > 0", name="ck_pp_gross_positive"),
        CheckConstraint("bid_discount_inr >= 0", name="ck_pp_discount_nonneg"),
        CheckConstraint("foreman_commission_inr >= 0", name="ck_pp_commission_nonneg"),
        CheckConstraint("other_deductions_inr >= 0", name="ck_pp_deductions_nonneg"),
        CheckConstraint("net_payout_inr >= 0", name="ck_pp_net_nonneg"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    auction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    scheme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    winning_subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    winning_member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )

    payout_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    gross_chit_value_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    bid_discount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    foreman_commission_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    other_deductions_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    net_payout_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[PayoutStatus] = mapped_column(
        Enum(PayoutStatus, name="payout_status_enum"),
        nullable=False,
        default=PayoutStatus.RECORDED,
        index=True,
    )

    surety_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    surety_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    surety_verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    surety_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    bank_transfer_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bank_transfer_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    bank_paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    bank_paid_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    bank_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reversed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversal_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    auction: Mapped[ChitAuction] = relationship(back_populates="payouts")
    history: Mapped[list["PayoutHistory"]] = relationship(
        back_populates="payout",
        order_by="PayoutHistory.acted_at.asc()",
    )


class PayoutHistory(UUIDPrimaryKeyMixin, Base):
    """Append-only immutable audit history for prize payout workflow transitions."""

    __tablename__ = "payout_histories"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organisation_id", "payout_id"],
            ["prize_payouts.organisation_id", "prize_payouts.id"],
            name="fk_ph_org_payout",
            ondelete="RESTRICT",
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payout_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_status: Mapped[PayoutStatus | None] = mapped_column(
        Enum(PayoutStatus, name="payout_status_enum"),
        nullable=True,
    )
    new_status: Mapped[PayoutStatus] = mapped_column(
        Enum(PayoutStatus, name="payout_status_enum"),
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

    payout: Mapped[PrizePayout] = relationship(back_populates="history")
