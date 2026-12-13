"""Organisation onboarding, Platform Super Admin review, branches, and invitations."""

import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.security import generate_opaque_token, hash_token, normalize_mobile_number
from app.core.tenancy import AuthContext, TenantContext
from app.db.session import set_rls_context
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    AgentStatus,
    InvitationStatus,
    MembershipStatus,
    MemberStatus,
    OrganisationRole,
    OrganisationStatus,
)
from app.models.identity import User
from app.models.organisation import (
    CompanyInvitation,
    CompanyProfile,
    Organisation,
    OrganisationBranch,
    OrganisationUser,
)
from app.schemas.organisation import (
    AdminSubscriptionSummaryOut,
    BranchCreateIn,
    CompanyDashboardOut,
    CompanyRegistrationIn,
    InvitationCreateIn,
    OrganisationApplicationOut,
    OrganisationMemberOut,
)
from app.services.audit_service import record_audit_event

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _build_unique_slug(name: str) -> str:
    base = _SLUG_CLEAN_RE.sub("-", name.lower()).strip("-")[:80] or "company"
    suffix = secrets.token_hex(3)
    return f"{base}-{suffix}"


def register_organisation(
    db: Session,
    *,
    auth: AuthContext,
    payload: CompanyRegistrationIn,
    auto_approve: bool = True,
) -> Organisation:
    """Create a new organisation and activate its Company Admin workspace immediately."""
    if auth.user.is_platform_super_admin:
        record_audit_event(
            db,
            event_type="ORG_REGISTRATION_DENIED_SUPER_ADMIN",
            actor_user_id=auth.user.id,
            actor_role="PLATFORM_SUPER_ADMIN",
            ip_address=auth.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SUPER_ADMIN_CANNOT_REGISTER_COMPANY",
                "message": "Platform Super Admin cannot register a tenant company.",
            },
        )

    try:
        contact_phone = normalize_mobile_number(payload.contact_phone)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_CONTACT_PHONE", "message": str(exc)},
        ) from exc

    set_rls_context(
        db,
        scope="user_self",
        user_id=str(auth.user.id),
        mobile_number=auth.user.mobile_number,
    )

    org = Organisation(
        name=payload.name.strip(),
        slug=_build_unique_slug(payload.name),
        status=OrganisationStatus.ACTIVE if auto_approve else OrganisationStatus.PENDING_APPROVAL,
        approved_at=datetime.now(UTC) if auto_approve else None,
        created_by_user_id=auth.user.id,
    )
    db.add(org)
    db.flush()

    profile = CompanyProfile(
        organisation_id=org.id,
        legal_name=payload.legal_name.strip(),
        registration_number=payload.registration_number.strip()
        if payload.registration_number
        else None,
        pan_or_tax_id=payload.pan_or_tax_id.strip() if payload.pan_or_tax_id else None,
        contact_email=payload.contact_email.strip() if payload.contact_email else None,
        contact_phone=contact_phone,
        address_line1=payload.address_line1.strip(),
        address_line2=payload.address_line2.strip() if payload.address_line2 else None,
        city=payload.city.strip(),
        state=payload.state.strip(),
        pincode=payload.pincode.strip(),
        subscription_plan="STANDARD",
    )
    db.add(profile)

    membership = OrganisationUser(
        organisation_id=org.id,
        user_id=auth.user.id,
        role=OrganisationRole.COMPANY_ADMIN,
        status=MembershipStatus.ACTIVE,
    )
    db.add(membership)

    head_branch = OrganisationBranch(
        organisation_id=org.id,
        name=payload.head_office_branch_name.strip(),
        code=payload.head_office_branch_code.strip().upper(),
        address=payload.address_line1.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        pincode=payload.pincode.strip(),
        is_head_office=True,
        is_active=True,
    )
    db.add(head_branch)

    db.flush()

    record_audit_event(
        db,
        event_type="ORG_REGISTERED",
        organisation_id=org.id,
        actor_user_id=auth.user.id,
        actor_role=OrganisationRole.COMPANY_ADMIN.value,
        resource_type="organisation",
        resource_id=str(org.id),
        details={
            "name": org.name,
            "status": org.status.value,
            "auto_approved_staging": auto_approve,
        },
        ip_address=auth.ip_address,
    )
    db.flush()
    _ = org.profile
    db.commit()
    return org


def list_my_applications(db: Session, *, auth: AuthContext) -> list[Organisation]:
    """List organisations created by or associated with the authenticated user."""
    set_rls_context(
        db,
        scope="user_self",
        user_id=str(auth.user.id),
        mobile_number=auth.user.mobile_number,
    )
    rows = (
        db.scalars(
            select(Organisation)
            .options(joinedload(Organisation.profile))
            .where(Organisation.created_by_user_id == auth.user.id)
            .order_by(Organisation.created_at.desc())
        )
        .unique()
        .all()
    )
    return list(rows)


def list_organisations_for_super_admin(
    db: Session,
    *,
    status_filter: OrganisationStatus | None = None,
) -> list[Organisation]:
    """List organisation onboarding records (non-financial metadata) for Super Admin."""
    stmt = (
        select(Organisation)
        .options(joinedload(Organisation.profile))
        .order_by(Organisation.created_at.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(Organisation.status == status_filter)
    return list(db.scalars(stmt).unique().all())


def decide_organisation_status(
    db: Session,
    *,
    auth: AuthContext,
    organisation_id: uuid.UUID,
    target_status: OrganisationStatus,
    reason: str | None,
) -> Organisation:
    """Approve, reject, or disable an organisation as Platform Super Admin."""
    org = db.scalar(
        select(Organisation)
        .options(joinedload(Organisation.profile))
        .where(Organisation.id == organisation_id)
    )
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ORGANISATION_NOT_FOUND", "message": "Organisation not found."},
        )

    now = datetime.now(UTC)

    if target_status == OrganisationStatus.ACTIVE:
        if org.status == OrganisationStatus.ACTIVE:
            return org
        if org.status not in (OrganisationStatus.PENDING_APPROVAL, OrganisationStatus.DISABLED):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": f"Cannot approve organisation from {org.status.value}.",
                },
            )
        org.status = OrganisationStatus.ACTIVE
        org.approved_by_user_id = auth.user.id
        org.approved_at = now
        org.rejection_reason = None
        org.disabled_reason = None
        event_type = "ORG_APPROVED"

    elif target_status == OrganisationStatus.REJECTED:
        if org.status != OrganisationStatus.PENDING_APPROVAL:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": f"Cannot reject organisation from {org.status.value}.",
                },
            )
        if not reason or len(reason.strip()) < 3:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "REJECTION_REASON_REQUIRED",
                    "message": "A rejection reason of at least 3 characters is required.",
                },
            )
        org.status = OrganisationStatus.REJECTED
        org.rejection_reason = reason.strip()
        org.approved_by_user_id = auth.user.id
        org.approved_at = now
        event_type = "ORG_REJECTED"

    elif target_status == OrganisationStatus.DISABLED:
        if org.status == OrganisationStatus.DISABLED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "ALREADY_DISABLED", "message": "Organisation is already disabled."},
            )
        org.status = OrganisationStatus.DISABLED
        org.disabled_reason = reason.strip() if reason else "Disabled by Platform Super Admin"
        event_type = "ORG_DISABLED"

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "UNSUPPORTED_TARGET_STATUS", "message": "Invalid status transition."},
        )

    record_audit_event(
        db,
        event_type=event_type,
        organisation_id=org.id,
        actor_user_id=auth.user.id,
        actor_role="PLATFORM_SUPER_ADMIN",
        resource_type="organisation",
        resource_id=str(org.id),
        details={"new_status": org.status.value, "reason": reason},
        ip_address=auth.ip_address,
    )
    db.flush()
    _ = org.profile
    db.commit()
    return org


def get_company_dashboard(db: Session, *, ctx: TenantContext) -> CompanyDashboardOut:
    """Build Phase 1 non-financial Company Admin welcome dashboard summary."""
    org = db.scalar(
        select(Organisation)
        .options(joinedload(Organisation.profile))
        .where(Organisation.id == ctx.organisation.id)
    )
    branch_count = (
        db.scalar(
            select(func.count(OrganisationBranch.id)).where(
                OrganisationBranch.organisation_id == ctx.organisation.id,
                OrganisationBranch.is_active.is_(True),
            )
        )
        or 0
    )
    active_member_count = (
        db.scalar(
            select(func.count(OrganisationUser.id)).where(
                OrganisationUser.organisation_id == ctx.organisation.id,
                OrganisationUser.status == MembershipStatus.ACTIVE,
            )
        )
        or 0
    )
    pending_invitation_count = (
        db.scalar(
            select(func.count(CompanyInvitation.id)).where(
                CompanyInvitation.organisation_id == ctx.organisation.id,
                CompanyInvitation.status == InvitationStatus.PENDING,
            )
        )
        or 0
    )
    member_profile_count = (
        db.scalar(
            select(func.count(MemberProfile.id)).where(
                MemberProfile.organisation_id == ctx.organisation.id,
            )
        )
        or 0
    )
    agent_profile_count = (
        db.scalar(
            select(func.count(AgentProfile.id)).where(
                AgentProfile.organisation_id == ctx.organisation.id,
            )
        )
        or 0
    )

    return CompanyDashboardOut(
        organisation=OrganisationApplicationOut.model_validate(org),
        current_role=ctx.membership.role,
        branch_count=branch_count,
        active_member_count=active_member_count,
        pending_invitation_count=pending_invitation_count,
        member_profile_count=member_profile_count,
        agent_profile_count=agent_profile_count,
        subscription=AdminSubscriptionSummaryOut(),
        notice=(
            "Company workspace active on the ₹499/month Company Admin Standard Plan "
            "(100% Launch Discount applied)."
        ),
    )


def list_branches(db: Session, *, ctx: TenantContext) -> list[OrganisationBranch]:
    return list(
        db.scalars(
            select(OrganisationBranch)
            .where(OrganisationBranch.organisation_id == ctx.organisation.id)
            .order_by(OrganisationBranch.is_head_office.desc(), OrganisationBranch.name.asc())
        ).all()
    )


def create_branch(
    db: Session, *, ctx: TenantContext, payload: BranchCreateIn
) -> OrganisationBranch:
    code = payload.code.strip().upper()
    existing = db.scalar(
        select(OrganisationBranch).where(
            OrganisationBranch.organisation_id == ctx.organisation.id,
            OrganisationBranch.code == code,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "BRANCH_CODE_EXISTS", "message": f"Branch code {code} already exists."},
        )

    branch = OrganisationBranch(
        organisation_id=ctx.organisation.id,
        name=payload.name.strip(),
        code=code,
        address=payload.address.strip() if payload.address else None,
        city=payload.city.strip() if payload.city else None,
        state=payload.state.strip() if payload.state else None,
        pincode=payload.pincode.strip() if payload.pincode else None,
        is_head_office=payload.is_head_office,
        is_active=True,
    )
    db.add(branch)
    db.flush()

    record_audit_event(
        db,
        event_type="BRANCH_CREATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="organisation_branch",
        resource_id=str(branch.id),
        details={"code": branch.code, "name": branch.name},
        ip_address=ctx.ip_address,
    )
    db.flush()
    db.commit()
    return branch


def create_invitation(
    db: Session,
    *,
    ctx: TenantContext,
    payload: InvitationCreateIn,
    settings: Settings,
) -> CompanyInvitation:
    try:
        mobile = normalize_mobile_number(payload.invited_mobile_number)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_MOBILE_NUMBER", "message": str(exc)},
        ) from exc

    existing_user = db.scalar(select(User).where(User.mobile_number == mobile))
    if existing_user is not None:
        existing_membership = db.scalar(
            select(OrganisationUser).where(
                OrganisationUser.organisation_id == ctx.organisation.id,
                OrganisationUser.user_id == existing_user.id,
                OrganisationUser.status == MembershipStatus.ACTIVE,
            )
        )
        if existing_membership is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_ALREADY_MEMBER",
                    "message": "User is already an active member of this organisation.",
                },
            )

    raw_token = generate_opaque_token(24)
    invitation = CompanyInvitation(
        organisation_id=ctx.organisation.id,
        invited_mobile_number=mobile,
        role=payload.role,
        status=InvitationStatus.PENDING,
        token_hash=hash_token(raw_token, settings.SESSION_SECRET_KEY),
        invited_by_user_id=ctx.user.id,
        expires_at=datetime.now(UTC) + timedelta(hours=payload.expires_in_hours),
    )
    db.add(invitation)
    db.flush()

    record_audit_event(
        db,
        event_type="INVITATION_CREATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="company_invitation",
        resource_id=str(invitation.id),
        details={"invited_mobile_number": mobile, "role": payload.role.value},
        ip_address=ctx.ip_address,
    )
    db.flush()
    db.commit()
    return invitation


def list_invitations(db: Session, *, ctx: TenantContext) -> list[CompanyInvitation]:
    return list(
        db.scalars(
            select(CompanyInvitation)
            .where(CompanyInvitation.organisation_id == ctx.organisation.id)
            .order_by(CompanyInvitation.created_at.desc())
        ).all()
    )


def list_pending_invitations_for_user(db: Session, *, auth: AuthContext) -> list[CompanyInvitation]:
    set_rls_context(
        db,
        scope="user_self",
        user_id=str(auth.user.id),
        mobile_number=auth.user.mobile_number,
    )
    return list(
        db.scalars(
            select(CompanyInvitation)
            .where(
                CompanyInvitation.invited_mobile_number == auth.user.mobile_number,
                CompanyInvitation.status == InvitationStatus.PENDING,
            )
            .order_by(CompanyInvitation.created_at.desc())
        ).all()
    )


def accept_invitation(
    db: Session, *, auth: AuthContext, invitation_id: uuid.UUID
) -> OrganisationUser:
    set_rls_context(
        db,
        scope="user_self",
        user_id=str(auth.user.id),
        mobile_number=auth.user.mobile_number,
    )
    invitation = db.get(CompanyInvitation, invitation_id)
    if invitation is None or invitation.invited_mobile_number != auth.user.mobile_number:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INVITATION_NOT_FOUND", "message": "Invitation not found."},
        )

    now = datetime.now(UTC)
    if invitation.status != InvitationStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVITATION_NOT_PENDING",
                "message": f"Invitation status is {invitation.status.value}.",
            },
        )

    if invitation.expires_at <= now:
        invitation.status = InvitationStatus.EXPIRED
        record_audit_event(
            db,
            event_type="INVITATION_EXPIRED_REJECTED",
            organisation_id=invitation.organisation_id,
            actor_user_id=auth.user.id,
            resource_type="company_invitation",
            resource_id=str(invitation.id),
            ip_address=auth.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "INVITATION_EXPIRED", "message": "Invitation has expired."},
        )

    org = db.get(Organisation, invitation.organisation_id)
    if org is None or org.status != OrganisationStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ORGANISATION_NOT_ACTIVE",
                "message": "Target organisation is not active.",
            },
        )

    membership = db.scalar(
        select(OrganisationUser).where(
            OrganisationUser.organisation_id == invitation.organisation_id,
            OrganisationUser.user_id == auth.user.id,
        )
    )
    if membership is None:
        membership = OrganisationUser(
            organisation_id=invitation.organisation_id,
            user_id=auth.user.id,
            role=invitation.role,
            status=MembershipStatus.ACTIVE,
        )
        db.add(membership)
    else:
        membership.role = invitation.role
        membership.status = MembershipStatus.ACTIVE

    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_by_user_id = auth.user.id
    invitation.accepted_at = now
    db.flush()

    if invitation.role == OrganisationRole.MEMBER:
        member_profile = db.scalar(
            select(MemberProfile).where(
                MemberProfile.organisation_id == invitation.organisation_id,
                MemberProfile.mobile_number == auth.user.mobile_number,
            )
        )
        if member_profile is not None:
            member_profile.user_id = auth.user.id
            member_profile.organisation_user_id = membership.id
    elif invitation.role == OrganisationRole.COLLECTION_AGENT:
        agent_profile = db.scalar(
            select(AgentProfile).where(
                AgentProfile.organisation_id == invitation.organisation_id,
                AgentProfile.mobile_number == auth.user.mobile_number,
            )
        )
        if agent_profile is not None:
            agent_profile.user_id = auth.user.id
            agent_profile.organisation_user_id = membership.id

    record_audit_event(
        db,
        event_type="INVITATION_ACCEPTED",
        organisation_id=invitation.organisation_id,
        actor_user_id=auth.user.id,
        actor_role=invitation.role.value,
        resource_type="company_invitation",
        resource_id=str(invitation.id),
        ip_address=auth.ip_address,
    )
    db.flush()
    db.commit()
    return membership


def list_memberships(db: Session, *, ctx: TenantContext) -> list[OrganisationMemberOut]:
    rows = db.execute(
        select(OrganisationUser, User)
        .join(User, User.id == OrganisationUser.user_id)
        .where(OrganisationUser.organisation_id == ctx.organisation.id)
        .order_by(OrganisationUser.created_at.asc())
    ).all()

    return [
        OrganisationMemberOut(
            id=membership.id,
            organisation_id=membership.organisation_id,
            user_id=user.id,
            mobile_number=user.mobile_number,
            full_name=user.full_name,
            role=membership.role,
            status=membership.status,
            created_at=membership.created_at,
        )
        for membership, user in rows
    ]


def remove_membership(
    db: Session, *, ctx: TenantContext, membership_id: uuid.UUID
) -> OrganisationMemberOut:
    target = db.scalar(
        select(OrganisationUser).where(
            OrganisationUser.id == membership_id,
            OrganisationUser.organisation_id == ctx.organisation.id,
        )
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBERSHIP_NOT_FOUND", "message": "Membership not found."},
        )

    if target.user_id == ctx.user.id:
        active_admins = (
            db.scalar(
                select(func.count(OrganisationUser.id)).where(
                    OrganisationUser.organisation_id == ctx.organisation.id,
                    OrganisationUser.role == OrganisationRole.COMPANY_ADMIN,
                    OrganisationUser.status == MembershipStatus.ACTIVE,
                )
            )
            or 0
        )
        if active_admins <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CANNOT_REMOVE_LAST_ADMIN",
                    "message": "Cannot remove the last active Company Admin.",
                },
            )

    user = db.get(User, target.user_id)
    target.status = MembershipStatus.REMOVED

    linked_member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.organisation_user_id == target.id,
        )
    )
    if linked_member is not None:
        linked_member.status = MemberStatus.INACTIVE

    linked_agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.organisation_id == ctx.organisation.id,
            AgentProfile.organisation_user_id == target.id,
        )
    )
    if linked_agent is not None:
        linked_agent.status = AgentStatus.INACTIVE

    record_audit_event(
        db,
        event_type="MEMBERSHIP_REMOVED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="organisation_user",
        resource_id=str(target.id),
        details={"removed_user_id": str(target.user_id)},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = OrganisationMemberOut(
        id=target.id,
        organisation_id=target.organisation_id,
        user_id=target.user_id,
        mobile_number=user.mobile_number if user else "",
        full_name=user.full_name if user else None,
        role=target.role,
        status=target.status,
        created_at=target.created_at,
    )
    db.commit()
    return out
