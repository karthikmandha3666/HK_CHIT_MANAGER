"""Tenant-scoped Company Admin workspace endpoints."""

import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.models.auction import ChitAuction, PrizePayout
from app.models.directory import AgentProfile, MemberProfile
from app.models.ledger import ApprovedPayment, PaymentReceipt
from app.models.organisation import CompanyProfile, OrganisationBranch
from app.models.reconciliation import AgentCashHandover, BankReconciliation
from app.models.scheme import ChitScheme, SchemeSubscription
from app.models.security import AuditLog
from app.schemas.directory import InvitationResendIn
from app.schemas.organisation import (
    AdminSubscriptionSummaryOut,
    AuditLogOut,
    BranchCreateIn,
    BranchOut,
    CompanyBrandingOut,
    CompanyBrandingUpdateIn,
    CompanyDashboardOut,
    InvitationCreateIn,
    InvitationOut,
    OrganisationMemberOut,
)
from app.services.audit_service import record_audit_event
from app.services.directory_service import cancel_invitation, resend_invitation
from app.services.organisation_service import (
    create_branch,
    create_invitation,
    get_company_dashboard,
    list_branches,
    list_invitations,
    list_memberships,
    remove_membership,
)

router = APIRouter(prefix="/company", tags=["company-workspace"])


@router.get("/dashboard", response_model=CompanyDashboardOut)
def company_dashboard(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_DASHBOARD)),
    db: Session = Depends(get_db),
) -> CompanyDashboardOut:
    """Welcome dashboard summary for an active Company Admin."""
    return get_company_dashboard(db, ctx=ctx)


@router.get("/branches", response_model=list[BranchOut])
def get_branches(
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_BRANCHES)),
    db: Session = Depends(get_db),
) -> list[BranchOut]:
    """List branches belonging to the active tenant organisation."""
    return [BranchOut.model_validate(b) for b in list_branches(db, ctx=ctx)]


@router.post("/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def add_branch(
    payload: BranchCreateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_BRANCHES)),
    db: Session = Depends(get_db),
) -> BranchOut:
    """Create a branch inside the active tenant organisation."""
    return BranchOut.model_validate(create_branch(db, ctx=ctx, payload=payload))


@router.get("/invitations", response_model=list[InvitationOut])
def get_invitations(
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_INVITATIONS)),
    db: Session = Depends(get_db),
) -> list[InvitationOut]:
    """List invitations created by the active tenant organisation."""
    return [InvitationOut.model_validate(inv) for inv in list_invitations(db, ctx=ctx)]


@router.post("/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
def invite_user(
    payload: InvitationCreateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_INVITATIONS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvitationOut:
    """Create a time-bound role invitation inside the active tenant organisation."""
    return InvitationOut.model_validate(
        create_invitation(db, ctx=ctx, payload=payload, settings=settings)
    )


@router.post("/invitations/{invitation_id}/resend", response_model=InvitationOut)
def resend_company_invitation(
    invitation_id: uuid.UUID,
    payload: InvitationResendIn | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_INVITATIONS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvitationOut:
    """Extend expiry and resend a pending or expired invitation."""
    hours = payload.expires_in_hours if payload else 72
    return InvitationOut.model_validate(
        resend_invitation(
            db,
            ctx=ctx,
            invitation_id=invitation_id,
            expires_in_hours=hours,
            settings=settings,
        )
    )


@router.post("/invitations/{invitation_id}/cancel", response_model=InvitationOut)
def cancel_company_invitation(
    invitation_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_INVITATIONS)),
    db: Session = Depends(get_db),
) -> InvitationOut:
    """Cancel (revoke) a pending or expired invitation."""
    return InvitationOut.model_validate(cancel_invitation(db, ctx=ctx, invitation_id=invitation_id))


@router.get("/memberships", response_model=list[OrganisationMemberOut])
def get_memberships(
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERSHIPS)),
    db: Session = Depends(get_db),
) -> list[OrganisationMemberOut]:
    """List memberships for the active tenant organisation."""
    return list_memberships(db, ctx=ctx)


@router.delete("/memberships/{membership_id}", response_model=OrganisationMemberOut)
def revoke_membership(
    membership_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERSHIPS)),
    db: Session = Depends(get_db),
) -> OrganisationMemberOut:
    """Revoke (mark REMOVED) a membership inside the active tenant organisation."""
    return remove_membership(db, ctx=ctx, membership_id=membership_id)


@router.get("/audit-logs", response_model=list[AuditLogOut])
def get_company_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_AUDIT_LOGS)),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    """List audit log events scoped strictly to the active tenant organisation."""
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.organisation_id == ctx.organisation.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()
    return [AuditLogOut.model_validate(row) for row in rows]


def _serialize_branding(ctx: TenantContext, profile: CompanyProfile) -> CompanyBrandingOut:
    return CompanyBrandingOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        legal_name=profile.legal_name,
        brand_display_name=profile.brand_display_name,
        brand_tagline=profile.brand_tagline,
        primary_color_hex=profile.primary_color_hex,
        secondary_color_hex=profile.secondary_color_hex,
        logo_url=profile.logo_url,
        subscription_plan=profile.subscription_plan,
        pilot_max_members=profile.pilot_max_members,
        pilot_max_schemes=profile.pilot_max_schemes,
        data_export_enabled=profile.data_export_enabled,
        subscription=AdminSubscriptionSummaryOut(plan_code=profile.subscription_plan),
    )


@router.get("/branding", response_model=CompanyBrandingOut)
def get_company_branding(
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_ORGANISATION_SETTINGS)),
    db: Session = Depends(get_db),
) -> CompanyBrandingOut:
    """Return tenant white-label branding and pilot subscription configuration."""
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.organisation_id == ctx.organisation.id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Company profile not found."
        )
    return _serialize_branding(ctx, profile)


@router.patch("/branding", response_model=CompanyBrandingOut)
def update_company_branding(
    payload: CompanyBrandingUpdateIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_ORGANISATION_SETTINGS)),
    db: Session = Depends(get_db),
) -> CompanyBrandingOut:
    """Update white-label branding fields inside the active Company Admin workspace."""
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.organisation_id == ctx.organisation.id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Company profile not found."
        )
    if "brand_display_name" in payload.model_fields_set:
        profile.brand_display_name = (
            payload.brand_display_name.strip() if payload.brand_display_name else None
        )
    if "brand_tagline" in payload.model_fields_set:
        profile.brand_tagline = payload.brand_tagline.strip() if payload.brand_tagline else None
    if payload.primary_color_hex is not None:
        profile.primary_color_hex = payload.primary_color_hex.upper()
    if payload.secondary_color_hex is not None:
        profile.secondary_color_hex = payload.secondary_color_hex.upper()
    if "logo_url" in payload.model_fields_set:
        profile.logo_url = payload.logo_url

    record_audit_event(
        db,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="COMPANY_BRANDING_UPDATED",
        resource_type="company_profile",
        resource_id=str(profile.id),
        ip_address=request.client.host if request.client else None,
        details={"brand_display_name": profile.brand_display_name},
    )
    db.flush()
    out = _serialize_branding(ctx, profile)
    db.commit()
    return out


@router.get("/data-export")
def export_company_data(
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.EXPORT_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> Response:
    """Export a tenant-scoped JSON backup bundle of this company's operational records."""
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.organisation_id == ctx.organisation.id)
    )
    if profile is None or not profile.data_export_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company data export is disabled for this organisation.",
        )

    org_id = ctx.organisation.id
    branches = list(
        db.scalars(select(OrganisationBranch).where(OrganisationBranch.organisation_id == org_id))
    )
    members = list(db.scalars(select(MemberProfile).where(MemberProfile.organisation_id == org_id)))
    agents = list(db.scalars(select(AgentProfile).where(AgentProfile.organisation_id == org_id)))
    schemes = list(db.scalars(select(ChitScheme).where(ChitScheme.organisation_id == org_id)))
    subs = list(
        db.scalars(select(SchemeSubscription).where(SchemeSubscription.organisation_id == org_id))
    )
    approved = list(
        db.scalars(select(ApprovedPayment).where(ApprovedPayment.organisation_id == org_id))
    )
    receipts = list(
        db.scalars(select(PaymentReceipt).where(PaymentReceipt.organisation_id == org_id))
    )
    handovers = list(
        db.scalars(select(AgentCashHandover).where(AgentCashHandover.organisation_id == org_id))
    )
    bank_recons = list(
        db.scalars(select(BankReconciliation).where(BankReconciliation.organisation_id == org_id))
    )
    auctions = list(db.scalars(select(ChitAuction).where(ChitAuction.organisation_id == org_id)))
    payouts = list(db.scalars(select(PrizePayout).where(PrizePayout.organisation_id == org_id)))

    bundle = {
        "exported_at": datetime.now(UTC).isoformat(),
        "organisation": {
            "id": str(ctx.organisation.id),
            "name": ctx.organisation.name,
            "slug": ctx.organisation.slug,
            "subscription_plan": profile.subscription_plan,
        },
        "branches": [{"id": str(b.id), "code": b.code, "name": b.name} for b in branches],
        "members": [
            {
                "id": str(m.id),
                "member_code": m.member_code,
                "full_name": m.full_name,
                "status": m.status.value,
            }
            for m in members
        ],
        "agents": [
            {
                "id": str(a.id),
                "agent_code": a.agent_code,
                "full_name": a.full_name,
                "status": a.status.value,
            }
            for a in agents
        ],
        "schemes": [
            {
                "id": str(s.id),
                "scheme_code": s.scheme_code,
                "name": s.name,
                "status": s.status.value,
            }
            for s in schemes
        ],
        "subscriptions_count": len(subs),
        "approved_payments": [
            {
                "id": str(p.id),
                "amount_inr": str(p.amount_inr),
                "mode": p.payment_mode.value,
                "is_reversed": p.is_reversed,
            }
            for p in approved
        ],
        "receipts": [
            {
                "id": str(r.id),
                "receipt_number": r.receipt_number,
                "amount_inr": str(r.amount_inr),
                "status": r.status.value,
            }
            for r in receipts
        ],
        "cash_handovers": [
            {"id": str(h.id), "handover_reference": h.handover_reference, "status": h.status.value}
            for h in handovers
        ],
        "bank_reconciliations": [
            {
                "id": str(r.id),
                "reconciliation_reference": r.reconciliation_reference,
                "settled_amount_inr": str(r.settled_amount_inr),
            }
            for r in bank_recons
        ],
        "auctions": [
            {
                "id": str(a.id),
                "auction_reference": a.auction_reference,
                "instalment_number": a.instalment_number,
                "net_payout_inr": str(a.net_payout_inr),
                "status": a.status.value,
            }
            for a in auctions
        ],
        "payouts": [
            {
                "id": str(p.id),
                "payout_reference": p.payout_reference,
                "net_payout_inr": str(p.net_payout_inr),
                "status": p.status.value,
            }
            for p in payouts
        ],
    }

    record_audit_event(
        db,
        organisation_id=org_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        event_type="COMPANY_DATA_EXPORTED",
        resource_type="organisation",
        resource_id=str(org_id),
        ip_address=request.client.host if request.client else None,
        details={
            "members_count": len(members),
            "receipts_count": len(receipts),
            "auctions_count": len(auctions),
        },
    )
    db.commit()

    payload_bytes = json.dumps(bundle, indent=2).encode("utf-8")
    filename = f"hk-chit-export-{ctx.organisation.slug}.json"
    return Response(
        content=payload_bytes,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
