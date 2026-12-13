"""Role-Based Access Control (RBAC) permission definitions and role mappings."""

from enum import StrEnum

from app.models.enums import OrganisationRole


class Permission(StrEnum):
    """Granular permissions across tenant and future domain operations."""

    # Tenant administrative permissions (Phase 1 & Phase 2)
    VIEW_COMPANY_DASHBOARD = "company:dashboard:view"
    MANAGE_ORGANISATION_SETTINGS = "company:settings:manage"
    MANAGE_BRANCHES = "company:branches:manage"
    MANAGE_INVITATIONS = "company:invitations:manage"
    MANAGE_MEMBERSHIPS = "company:memberships:manage"
    MANAGE_MEMBERS = "company:members:manage"
    MANAGE_AGENTS = "company:agents:manage"
    ASSIGN_MEMBERS_TO_AGENTS = "company:assignments:manage"
    VIEW_COMPANY_AUDIT_LOGS = "company:audit_logs:view"

    # Phase 2 Agent & Member self-scoped permissions
    VIEW_ASSIGNED_MEMBERS = "members:assigned:view"
    VIEW_OWN_MEMBER_PROFILE = "members:self:profile:view"

    # Phase 3 Chit Scheme Management permissions
    MANAGE_SCHEMES = "company:schemes:manage"
    MANAGE_SCHEME_SUBSCRIPTIONS = "company:scheme_subscriptions:manage"
    VIEW_ASSIGNED_MEMBER_SCHEMES = "members:assigned:schemes:view"
    VIEW_OWN_SCHEMES = "members:self:schemes:view"

    # Phase 4 Payment Submission & Evidence permissions
    VIEW_SUBMISSIONS_QUEUE = "payments:submissions:view"
    VIEW_ASSIGNED_SUBMISSIONS = "payments:assigned:submissions:view"
    VIEW_OWN_SUBMISSIONS = "payments:self:submissions:view"

    # Phase 5 & 6 payment approval, receipts, reversals, and member self-service
    APPROVE_PAYMENTS = "payments:approve"
    VIEW_RECEIPTS = "payments:receipts:view"
    REVERSE_PAYMENTS = "payments:reverse"
    RECORD_CASH_COLLECTION = "payments:cash:collect"
    SUBMIT_PAYMENT_EVIDENCE = "payments:evidence:submit"
    VIEW_OWN_FINANCIALS = "members:self:financials:view"
    UPDATE_OWN_MEMBER_PROFILE = "members:self:profile:update"
    VIEW_OWN_RECEIPTS = "members:self:receipts:view"
    VIEW_OWN_NOTIFICATIONS = "members:self:notifications:view"

    # Phase 7 cash reconciliation, bank settlement, and reporting
    SUBMIT_CASH_HANDOVER = "reconciliation:handovers:submit"
    VIEW_RECONCILIATION = "reconciliation:view"
    MANAGE_RECONCILIATION = "reconciliation:manage"
    VIEW_COMPANY_REPORTS = "reports:company:view"
    EXPORT_COMPANY_REPORTS = "reports:company:export"

    # Phase 8 auction and prize payout management
    VIEW_AUCTIONS = "auctions:view"
    MANAGE_AUCTIONS = "auctions:manage"
    MANAGE_PAYOUTS = "payouts:manage"
    VIEW_OWN_AUCTIONS = "members:self:auctions:view"


ROLE_PERMISSIONS: dict[OrganisationRole, frozenset[Permission]] = {
    OrganisationRole.COMPANY_ADMIN: frozenset(
        {
            Permission.VIEW_COMPANY_DASHBOARD,
            Permission.MANAGE_ORGANISATION_SETTINGS,
            Permission.MANAGE_BRANCHES,
            Permission.MANAGE_INVITATIONS,
            Permission.MANAGE_MEMBERSHIPS,
            Permission.MANAGE_MEMBERS,
            Permission.MANAGE_AGENTS,
            Permission.ASSIGN_MEMBERS_TO_AGENTS,
            Permission.VIEW_COMPANY_AUDIT_LOGS,
            Permission.MANAGE_SCHEMES,
            Permission.MANAGE_SCHEME_SUBSCRIPTIONS,
            Permission.VIEW_SUBMISSIONS_QUEUE,
            Permission.APPROVE_PAYMENTS,
            Permission.VIEW_RECEIPTS,
            Permission.REVERSE_PAYMENTS,
            Permission.SUBMIT_CASH_HANDOVER,
            Permission.VIEW_RECONCILIATION,
            Permission.MANAGE_RECONCILIATION,
            Permission.VIEW_COMPANY_REPORTS,
            Permission.EXPORT_COMPANY_REPORTS,
            Permission.VIEW_AUCTIONS,
            Permission.MANAGE_AUCTIONS,
            Permission.MANAGE_PAYOUTS,
        }
    ),
    OrganisationRole.COLLECTION_AGENT: frozenset(
        {
            Permission.RECORD_CASH_COLLECTION,
            Permission.VIEW_ASSIGNED_MEMBERS,
            Permission.VIEW_ASSIGNED_MEMBER_SCHEMES,
            Permission.VIEW_ASSIGNED_SUBMISSIONS,
            Permission.SUBMIT_CASH_HANDOVER,
        }
    ),
    OrganisationRole.MEMBER: frozenset(
        {
            Permission.VIEW_OWN_MEMBER_PROFILE,
            Permission.UPDATE_OWN_MEMBER_PROFILE,
            Permission.VIEW_OWN_SCHEMES,
            Permission.SUBMIT_PAYMENT_EVIDENCE,
            Permission.VIEW_OWN_SUBMISSIONS,
            Permission.VIEW_OWN_FINANCIALS,
            Permission.VIEW_OWN_RECEIPTS,
            Permission.VIEW_OWN_NOTIFICATIONS,
            Permission.VIEW_OWN_AUCTIONS,
        }
    ),
}


def has_permission(role: OrganisationRole, permission: Permission) -> bool:
    """Return True if the given organisation role grants the requested permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
