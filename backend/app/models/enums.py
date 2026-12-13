"""Shared domain enumerations for identity, tenancy, and RBAC."""

from enum import StrEnum


class OrganisationStatus(StrEnum):
    """Lifecycle states of a tenant organisation."""

    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"
    DISABLED = "DISABLED"


class OrganisationRole(StrEnum):
    """Tenant-scoped membership roles.

    COLLECTION_AGENT and MEMBER are architected in Phase 1 for RBAC readiness;
    operational features for those roles are deferred to later phases.
    """

    COMPANY_ADMIN = "COMPANY_ADMIN"
    COLLECTION_AGENT = "COLLECTION_AGENT"
    MEMBER = "MEMBER"


class MembershipStatus(StrEnum):
    """Status of a user's membership within an organisation."""

    ACTIVE = "ACTIVE"
    INVITED = "INVITED"
    SUSPENDED = "SUSPENDED"
    REMOVED = "REMOVED"


class InvitationStatus(StrEnum):
    """Lifecycle states for company invitations."""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class MemberStatus(StrEnum):
    """Operational lifecycle states for a company member profile."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class AgentStatus(StrEnum):
    """Operational lifecycle states for a collection agent profile."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class SchemeStatus(StrEnum):
    """Lifecycle states for a tenant chit scheme."""

    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class SubscriptionStatus(StrEnum):
    """Lifecycle states for a member ticket subscription in a chit scheme."""

    ACTIVE = "ACTIVE"
    WITHDRAWN = "WITHDRAWN"
    COMPLETED = "COMPLETED"


class InstalmentStatus(StrEnum):
    """Lifecycle states for a generated monthly scheme instalment cycle."""

    UPCOMING = "UPCOMING"
    DUE = "DUE"
    COMPLETED = "COMPLETED"


class DueStatus(StrEnum):
    """Lifecycle states for generated member-wise instalment dues."""

    PENDING = "PENDING"
    DUE = "DUE"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    APPROVED = "APPROVED"
    WAIVED = "WAIVED"
    CANCELLED = "CANCELLED"


class PaymentMode(StrEnum):
    """Supported payment channels for Phase 4 payment submissions."""

    UPI = "UPI"
    BANK_TRANSFER = "BANK_TRANSFER"
    CASH = "CASH"


class SubmissionStatus(StrEnum):
    """Lifecycle states for payment submissions prior to/after Company Admin verification."""

    SUBMITTED = "SUBMITTED"
    UNDER_VERIFICATION = "UNDER_VERIFICATION"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REVERSED = "REVERSED"


class SubmittedByRole(StrEnum):
    """Actor role that created a payment submission."""

    MEMBER = "MEMBER"
    COLLECTION_AGENT = "COLLECTION_AGENT"


class PaymentDecisionType(StrEnum):
    """Audited Company Admin decision actions on payment entries."""

    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REVERSE = "REVERSE"


class ReceiptStatus(StrEnum):
    """Lifecycle states of an officially issued receipt."""

    ISSUED = "ISSUED"
    CANCELLED_ON_REVERSAL = "CANCELLED_ON_REVERSAL"


class CashHandoverStatus(StrEnum):
    """Lifecycle states for an agent physical/deposit cash handover batch."""

    SUBMITTED = "SUBMITTED"
    VERIFIED = "VERIFIED"
    DISCREPANCY = "DISCREPANCY"
    REJECTED = "REJECTED"


class HandoverMode(StrEnum):
    """Channel used by an agent to hand over collected cash to the company."""

    OFFICE_CASH = "OFFICE_CASH"
    BANK_DEPOSIT = "BANK_DEPOSIT"


class DiscrepancyType(StrEnum):
    """Classification of physical cash variance found during handover verification."""

    SHORTAGE = "SHORTAGE"
    EXCESS = "EXCESS"
    MISMATCH = "MISMATCH"


class DiscrepancyStatus(StrEnum):
    """Resolution lifecycle for a recorded cash handover discrepancy."""

    OPEN = "OPEN"
    ADJUSTED = "ADJUSTED"
    RESOLVED = "RESOLVED"


class SettlementStatus(StrEnum):
    """Bank statement settlement matching status (separate from payment approval)."""

    SETTLED = "SETTLED"
    DISPUTED = "DISPUTED"


class AuctionMode(StrEnum):
    """How a chit scheme cycle winner is determined."""

    COMPETITIVE_BID = "COMPETITIVE_BID"
    LOTTERY_DRAW = "LOTTERY_DRAW"


class AuctionStatus(StrEnum):
    """Lifecycle states of a monthly chit scheme auction event."""

    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class PayoutStatus(StrEnum):
    """Lifecycle states of a prize payout obligation vs bank disbursement."""

    RECORDED = "RECORDED"
    APPROVED_FOR_PAYOUT = "APPROVED_FOR_PAYOUT"
    BANK_PAID = "BANK_PAID"
    REVERSED = "REVERSED"
