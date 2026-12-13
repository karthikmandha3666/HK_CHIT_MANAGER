"""Member, collection agent, assignment, and invitation lifecycle services (Phase 2)."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.security import generate_opaque_token, hash_token, normalize_mobile_number
from app.core.tenancy import TenantContext
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    AgentStatus,
    InvitationStatus,
    MembershipStatus,
    MemberStatus,
    OrganisationRole,
)
from app.models.identity import User
from app.models.organisation import (
    CompanyInvitation,
    OrganisationBranch,
    OrganisationUser,
)
from app.schemas.directory import (
    AgentCreateIn,
    AgentListOut,
    AgentProfileOut,
    AgentSelfProfileOut,
    AgentStatusUpdateIn,
    AgentSummaryOut,
    AgentUpdateIn,
    MemberCreateIn,
    MemberListOut,
    MemberProfileOut,
    MemberSelfProfileOut,
    MemberStatusUpdateIn,
    MemberUpdateIn,
)
from app.services.audit_service import record_audit_event


def _validate_branch_in_org(
    db: Session, organisation_id: uuid.UUID, branch_id: uuid.UUID | None
) -> OrganisationBranch | None:
    if branch_id is None:
        return None
    branch = db.scalar(
        select(OrganisationBranch).where(
            OrganisationBranch.id == branch_id,
            OrganisationBranch.organisation_id == organisation_id,
        )
    )
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BRANCH_NOT_FOUND", "message": "Branch not found in organisation."},
        )
    return branch


def _maybe_create_invitation_for_profile(
    db: Session,
    *,
    ctx: TenantContext,
    mobile: str,
    role: OrganisationRole,
    expires_in_hours: int,
    settings: Settings,
) -> tuple[User | None, OrganisationUser | None]:
    """Link existing active membership if present, or issue a pending OTP invitation."""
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
            return existing_user, existing_membership

    existing_pending = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.organisation_id == ctx.organisation.id,
            CompanyInvitation.invited_mobile_number == mobile,
            CompanyInvitation.status == InvitationStatus.PENDING,
        )
    )
    if existing_pending is None:
        raw_token = generate_opaque_token(24)
        inv = CompanyInvitation(
            organisation_id=ctx.organisation.id,
            invited_mobile_number=mobile,
            role=role,
            status=InvitationStatus.PENDING,
            token_hash=hash_token(raw_token, settings.SESSION_SECRET_KEY),
            invited_by_user_id=ctx.user.id,
            expires_at=datetime.now(UTC) + timedelta(hours=expires_in_hours),
        )
        db.add(inv)
        db.flush()
        record_audit_event(
            db,
            event_type="INVITATION_CREATED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="company_invitation",
            resource_id=str(inv.id),
            details={"invited_mobile_number": mobile, "role": role.value},
            ip_address=ctx.ip_address,
        )
    return existing_user, None


def _sync_membership_status(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    organisation_user_id: uuid.UUID | None,
    target_active: bool,
) -> MembershipStatus | None:
    if organisation_user_id is None:
        return None
    membership = db.scalar(
        select(OrganisationUser).where(
            OrganisationUser.id == organisation_user_id,
            OrganisationUser.organisation_id == organisation_id,
        )
    )
    if membership is None:
        return None
    if membership.status != MembershipStatus.REMOVED:
        membership.status = MembershipStatus.ACTIVE if target_active else MembershipStatus.SUSPENDED
    return membership.status


def _to_agent_out(
    db: Session, agent: AgentProfile, assigned_count: int | None = None
) -> AgentProfileOut:
    if assigned_count is None:
        assigned_count = (
            db.scalar(
                select(func.count(MemberProfile.id)).where(
                    MemberProfile.organisation_id == agent.organisation_id,
                    MemberProfile.assigned_agent_id == agent.id,
                )
            )
            or 0
        )
    membership_status: MembershipStatus | None = None
    if agent.organisation_user_id is not None:
        mem = db.scalar(
            select(OrganisationUser).where(
                OrganisationUser.id == agent.organisation_user_id,
                OrganisationUser.organisation_id == agent.organisation_id,
            )
        )
        membership_status = mem.status if mem else None
    return AgentProfileOut(
        id=agent.id,
        organisation_id=agent.organisation_id,
        branch_id=agent.branch_id,
        user_id=agent.user_id,
        organisation_user_id=agent.organisation_user_id,
        agent_code=agent.agent_code,
        full_name=agent.full_name,
        mobile_number=agent.mobile_number,
        email=agent.email,
        zone=agent.zone,
        status=agent.status,
        assigned_member_count=assigned_count,
        membership_status=membership_status,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


def _to_member_out(db: Session, member: MemberProfile) -> MemberProfileOut:
    branch_name: str | None = None
    if member.branch_id is not None:
        br = db.scalar(
            select(OrganisationBranch).where(
                OrganisationBranch.id == member.branch_id,
                OrganisationBranch.organisation_id == member.organisation_id,
            )
        )
        branch_name = br.name if br else None

    agent_summary: AgentSummaryOut | None = None
    if member.assigned_agent is not None:
        agent_summary = AgentSummaryOut.model_validate(member.assigned_agent)

    membership_status: MembershipStatus | None = None
    if member.organisation_user_id is not None:
        mem = db.scalar(
            select(OrganisationUser).where(
                OrganisationUser.id == member.organisation_user_id,
                OrganisationUser.organisation_id == member.organisation_id,
            )
        )
        membership_status = mem.status if mem else None

    return MemberProfileOut(
        id=member.id,
        organisation_id=member.organisation_id,
        branch_id=member.branch_id,
        branch_name=branch_name,
        user_id=member.user_id,
        organisation_user_id=member.organisation_user_id,
        assigned_agent_id=member.assigned_agent_id,
        assigned_agent=agent_summary,
        member_code=member.member_code,
        full_name=member.full_name,
        mobile_number=member.mobile_number,
        email=member.email,
        address=member.address,
        city=member.city,
        state=member.state,
        pincode=member.pincode,
        nominee_name=member.nominee_name,
        nominee_relationship=member.nominee_relationship,
        notes=member.notes,
        status=member.status,
        membership_status=membership_status,
        created_at=member.created_at,
        updated_at=member.updated_at,
    )


# ---------------------------------------------------------------------------
# Invitation Resend & Cancellation
# ---------------------------------------------------------------------------


def resend_invitation(
    db: Session,
    *,
    ctx: TenantContext,
    invitation_id: uuid.UUID,
    expires_in_hours: int,
    settings: Settings,
) -> CompanyInvitation:
    inv = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.id == invitation_id,
            CompanyInvitation.organisation_id == ctx.organisation.id,
        )
    )
    if inv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INVITATION_NOT_FOUND", "message": "Invitation not found."},
        )
    if inv.status in (InvitationStatus.ACCEPTED, InvitationStatus.REVOKED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVITATION_CANNOT_BE_RESENT",
                "message": f"Cannot resend invitation with status {inv.status.value}.",
            },
        )

    raw_token = generate_opaque_token(24)
    inv.token_hash = hash_token(raw_token, settings.SESSION_SECRET_KEY)
    inv.status = InvitationStatus.PENDING
    inv.expires_at = datetime.now(UTC) + timedelta(hours=expires_in_hours)

    record_audit_event(
        db,
        event_type="INVITATION_RESENT",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="company_invitation",
        resource_id=str(inv.id),
        details={
            "invited_mobile_number": inv.invited_mobile_number,
            "expires_in_hours": expires_in_hours,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    db.commit()
    return inv


def cancel_invitation(
    db: Session,
    *,
    ctx: TenantContext,
    invitation_id: uuid.UUID,
) -> CompanyInvitation:
    inv = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.id == invitation_id,
            CompanyInvitation.organisation_id == ctx.organisation.id,
        )
    )
    if inv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INVITATION_NOT_FOUND", "message": "Invitation not found."},
        )
    if inv.status == InvitationStatus.ACCEPTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVITATION_ALREADY_ACCEPTED",
                "message": "Accepted invitations cannot be cancelled.",
            },
        )
    if inv.status == InvitationStatus.REVOKED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVITATION_ALREADY_CANCELLED",
                "message": "Invitation is already cancelled.",
            },
        )

    inv.status = InvitationStatus.REVOKED
    record_audit_event(
        db,
        event_type="INVITATION_CANCELLED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="company_invitation",
        resource_id=str(inv.id),
        details={"invited_mobile_number": inv.invited_mobile_number},
        ip_address=ctx.ip_address,
    )
    db.flush()
    db.commit()
    return inv


# ---------------------------------------------------------------------------
# Collection Agent Management (Company Admin)
# ---------------------------------------------------------------------------


def create_agent(
    db: Session,
    *,
    ctx: TenantContext,
    payload: AgentCreateIn,
    settings: Settings,
) -> AgentProfileOut:
    try:
        mobile = normalize_mobile_number(payload.mobile_number)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_MOBILE_NUMBER", "message": str(exc)},
        ) from exc

    code = payload.agent_code.strip().upper()
    dup_code = db.scalar(
        select(AgentProfile).where(
            AgentProfile.organisation_id == ctx.organisation.id,
            AgentProfile.agent_code == code,
        )
    )
    if dup_code is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "AGENT_CODE_EXISTS", "message": f"Agent code {code} already exists."},
        )

    dup_mobile = db.scalar(
        select(AgentProfile).where(
            AgentProfile.organisation_id == ctx.organisation.id,
            AgentProfile.mobile_number == mobile,
        )
    )
    if dup_mobile is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "AGENT_MOBILE_EXISTS",
                "message": f"An agent with mobile {mobile} already exists in this organisation.",
            },
        )

    _validate_branch_in_org(db, ctx.organisation.id, payload.branch_id)

    linked_user: User | None = None
    linked_membership: OrganisationUser | None = None
    if payload.send_invitation:
        linked_user, linked_membership = _maybe_create_invitation_for_profile(
            db,
            ctx=ctx,
            mobile=mobile,
            role=OrganisationRole.COLLECTION_AGENT,
            expires_in_hours=payload.invitation_expires_in_hours,
            settings=settings,
        )

    agent = AgentProfile(
        organisation_id=ctx.organisation.id,
        branch_id=payload.branch_id,
        user_id=linked_user.id if linked_membership else None,
        organisation_user_id=linked_membership.id if linked_membership else None,
        agent_code=code,
        full_name=payload.full_name.strip(),
        mobile_number=mobile,
        email=payload.email.strip() if payload.email else None,
        zone=payload.zone.strip() if payload.zone else None,
        status=AgentStatus.ACTIVE,
    )
    db.add(agent)
    db.flush()

    record_audit_event(
        db,
        event_type="AGENT_CREATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="agent_profile",
        resource_id=str(agent.id),
        details={"agent_code": agent.agent_code, "mobile_number": agent.mobile_number},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_agent_out(db, agent, assigned_count=0)
    db.commit()
    return out


def list_agents(
    db: Session,
    *,
    ctx: TenantContext,
    search: str | None = None,
    status_filter: AgentStatus | None = None,
    branch_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> AgentListOut:
    filters = [AgentProfile.organisation_id == ctx.organisation.id]
    if status_filter is not None:
        filters.append(AgentProfile.status == status_filter)
    if branch_id is not None:
        filters.append(AgentProfile.branch_id == branch_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                AgentProfile.full_name.ilike(pattern),
                AgentProfile.agent_code.ilike(pattern),
                AgentProfile.mobile_number.ilike(pattern),
                AgentProfile.zone.ilike(pattern),
            )
        )

    total = db.scalar(select(func.count(AgentProfile.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(AgentProfile)
            .where(*filters)
            .order_by(AgentProfile.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )

    items = [_to_agent_out(db, ag) for ag in rows]
    return AgentListOut(items=items, total=total, page=page, page_size=page_size)


def get_agent_detail(db: Session, *, ctx: TenantContext, agent_id: uuid.UUID) -> AgentProfileOut:
    agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.id == agent_id,
            AgentProfile.organisation_id == ctx.organisation.id,
        )
    )
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found."},
        )
    return _to_agent_out(db, agent)


def update_agent(
    db: Session,
    *,
    ctx: TenantContext,
    agent_id: uuid.UUID,
    payload: AgentUpdateIn,
) -> AgentProfileOut:
    agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.id == agent_id,
            AgentProfile.organisation_id == ctx.organisation.id,
        )
    )
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found."},
        )

    if payload.agent_code is not None:
        new_code = payload.agent_code.strip().upper()
        if new_code != agent.agent_code:
            dup = db.scalar(
                select(AgentProfile).where(
                    AgentProfile.organisation_id == ctx.organisation.id,
                    AgentProfile.agent_code == new_code,
                    AgentProfile.id != agent.id,
                )
            )
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "AGENT_CODE_EXISTS",
                        "message": f"Agent code {new_code} already exists.",
                    },
                )
            agent.agent_code = new_code

    if payload.branch_id is not None:
        _validate_branch_in_org(db, ctx.organisation.id, payload.branch_id)
        agent.branch_id = payload.branch_id
    if payload.full_name is not None:
        agent.full_name = payload.full_name.strip()
    if payload.email is not None:
        agent.email = payload.email.strip() or None
    if payload.zone is not None:
        agent.zone = payload.zone.strip() or None

    db.flush()
    record_audit_event(
        db,
        event_type="AGENT_UPDATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="agent_profile",
        resource_id=str(agent.id),
        details={"agent_code": agent.agent_code},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_agent_out(db, agent)
    db.commit()
    return out


def update_agent_status(
    db: Session,
    *,
    ctx: TenantContext,
    agent_id: uuid.UUID,
    payload: AgentStatusUpdateIn,
) -> AgentProfileOut:
    agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.id == agent_id,
            AgentProfile.organisation_id == ctx.organisation.id,
        )
    )
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found."},
        )

    prev_status = agent.status
    agent.status = payload.status
    _sync_membership_status(
        db,
        organisation_id=ctx.organisation.id,
        organisation_user_id=agent.organisation_user_id,
        target_active=(payload.status == AgentStatus.ACTIVE),
    )

    record_audit_event(
        db,
        event_type="AGENT_STATUS_CHANGED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="agent_profile",
        resource_id=str(agent.id),
        details={"from": prev_status.value, "to": payload.status.value},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_agent_out(db, agent)
    db.commit()
    return out


# ---------------------------------------------------------------------------
# Member Management & Assignments (Company Admin)
# ---------------------------------------------------------------------------


def create_member(
    db: Session,
    *,
    ctx: TenantContext,
    payload: MemberCreateIn,
    settings: Settings,
) -> MemberProfileOut:
    try:
        mobile = normalize_mobile_number(payload.mobile_number)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_MOBILE_NUMBER", "message": str(exc)},
        ) from exc

    code = payload.member_code.strip().upper()
    dup_code = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.member_code == code,
        )
    )
    if dup_code is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "MEMBER_CODE_EXISTS", "message": f"Member code {code} already exists."},
        )

    dup_mobile = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.mobile_number == mobile,
        )
    )
    if dup_mobile is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MEMBER_MOBILE_EXISTS",
                "message": f"A member with mobile {mobile} already exists in this organisation.",
            },
        )

    _validate_branch_in_org(db, ctx.organisation.id, payload.branch_id)

    assigned_agent: AgentProfile | None = None
    if payload.assigned_agent_id is not None:
        assigned_agent = db.scalar(
            select(AgentProfile).where(
                AgentProfile.id == payload.assigned_agent_id,
                AgentProfile.organisation_id == ctx.organisation.id,
            )
        )
        if assigned_agent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "AGENT_NOT_FOUND", "message": "Assigned agent not found."},
            )
        if assigned_agent.status != AgentStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "AGENT_NOT_ACTIVE",
                    "message": "Cannot assign member to an inactive or suspended agent.",
                },
            )

    linked_user: User | None = None
    linked_membership: OrganisationUser | None = None
    if payload.send_invitation:
        linked_user, linked_membership = _maybe_create_invitation_for_profile(
            db,
            ctx=ctx,
            mobile=mobile,
            role=OrganisationRole.MEMBER,
            expires_in_hours=payload.invitation_expires_in_hours,
            settings=settings,
        )

    member = MemberProfile(
        organisation_id=ctx.organisation.id,
        branch_id=payload.branch_id,
        user_id=linked_user.id if linked_membership else None,
        organisation_user_id=linked_membership.id if linked_membership else None,
        assigned_agent_id=assigned_agent.id if assigned_agent else None,
        member_code=code,
        full_name=payload.full_name.strip(),
        mobile_number=mobile,
        email=payload.email.strip() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        city=payload.city.strip() if payload.city else None,
        state=payload.state.strip() if payload.state else None,
        pincode=payload.pincode.strip() if payload.pincode else None,
        nominee_name=payload.nominee_name.strip() if payload.nominee_name else None,
        nominee_relationship=(
            payload.nominee_relationship.strip() if payload.nominee_relationship else None
        ),
        notes=payload.notes.strip() if payload.notes else None,
        status=MemberStatus.ACTIVE,
    )
    if assigned_agent is not None:
        member.assigned_agent = assigned_agent
    db.add(member)
    db.flush()

    record_audit_event(
        db,
        event_type="MEMBER_CREATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="member_profile",
        resource_id=str(member.id),
        details={
            "member_code": member.member_code,
            "mobile_number": member.mobile_number,
            "assigned_agent_id": str(assigned_agent.id) if assigned_agent else None,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_member_out(db, member)
    db.commit()
    return out


def list_members(
    db: Session,
    *,
    ctx: TenantContext,
    search: str | None = None,
    status_filter: MemberStatus | None = None,
    assigned_agent_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    unassigned_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> MemberListOut:
    filters = [MemberProfile.organisation_id == ctx.organisation.id]
    if status_filter is not None:
        filters.append(MemberProfile.status == status_filter)
    if unassigned_only:
        filters.append(MemberProfile.assigned_agent_id.is_(None))
    elif assigned_agent_id is not None:
        filters.append(MemberProfile.assigned_agent_id == assigned_agent_id)
    if branch_id is not None:
        filters.append(MemberProfile.branch_id == branch_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                MemberProfile.full_name.ilike(pattern),
                MemberProfile.member_code.ilike(pattern),
                MemberProfile.mobile_number.ilike(pattern),
                MemberProfile.city.ilike(pattern),
            )
        )

    total = db.scalar(select(func.count(MemberProfile.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(MemberProfile)
            .options(joinedload(MemberProfile.assigned_agent))
            .where(*filters)
            .order_by(MemberProfile.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return MemberListOut(
        items=[_to_member_out(db, m) for m in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_member_detail(db: Session, *, ctx: TenantContext, member_id: uuid.UUID) -> MemberProfileOut:
    member = db.scalar(
        select(MemberProfile)
        .options(joinedload(MemberProfile.assigned_agent))
        .where(
            MemberProfile.id == member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Member not found."},
        )
    return _to_member_out(db, member)


def update_member(
    db: Session,
    *,
    ctx: TenantContext,
    member_id: uuid.UUID,
    payload: MemberUpdateIn,
) -> MemberProfileOut:
    member = db.scalar(
        select(MemberProfile)
        .options(joinedload(MemberProfile.assigned_agent))
        .where(
            MemberProfile.id == member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Member not found."},
        )

    if payload.member_code is not None:
        new_code = payload.member_code.strip().upper()
        if new_code != member.member_code:
            dup = db.scalar(
                select(MemberProfile).where(
                    MemberProfile.organisation_id == ctx.organisation.id,
                    MemberProfile.member_code == new_code,
                    MemberProfile.id != member.id,
                )
            )
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "MEMBER_CODE_EXISTS",
                        "message": f"Member code {new_code} already exists.",
                    },
                )
            member.member_code = new_code

    if payload.branch_id is not None:
        _validate_branch_in_org(db, ctx.organisation.id, payload.branch_id)
        member.branch_id = payload.branch_id

    for field in (
        "full_name",
        "email",
        "address",
        "city",
        "state",
        "pincode",
        "nominee_name",
        "nominee_relationship",
        "notes",
    ):
        val = getattr(payload, field)
        if val is not None:
            cleaned = val.strip()
            setattr(member, field, cleaned if cleaned or field == "full_name" else None)

    db.flush()
    record_audit_event(
        db,
        event_type="MEMBER_UPDATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="member_profile",
        resource_id=str(member.id),
        details={"member_code": member.member_code},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_member_out(db, member)
    db.commit()
    return out


def update_member_status(
    db: Session,
    *,
    ctx: TenantContext,
    member_id: uuid.UUID,
    payload: MemberStatusUpdateIn,
) -> MemberProfileOut:
    member = db.scalar(
        select(MemberProfile)
        .options(joinedload(MemberProfile.assigned_agent))
        .where(
            MemberProfile.id == member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Member not found."},
        )

    prev_status = member.status
    member.status = payload.status
    _sync_membership_status(
        db,
        organisation_id=ctx.organisation.id,
        organisation_user_id=member.organisation_user_id,
        target_active=(payload.status == MemberStatus.ACTIVE),
    )

    record_audit_event(
        db,
        event_type="MEMBER_STATUS_CHANGED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="member_profile",
        resource_id=str(member.id),
        details={"from": prev_status.value, "to": payload.status.value},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_member_out(db, member)
    db.commit()
    return out


def assign_agent_to_member(
    db: Session,
    *,
    ctx: TenantContext,
    member_id: uuid.UUID,
    agent_id: uuid.UUID | None,
) -> MemberProfileOut:
    member = db.scalar(
        select(MemberProfile)
        .options(joinedload(MemberProfile.assigned_agent))
        .where(
            MemberProfile.id == member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Member not found."},
        )

    prev_agent_id = member.assigned_agent_id
    if agent_id is None:
        member.assigned_agent_id = None
        member.assigned_agent = None
        event_type = "MEMBER_UNASSIGNED_FROM_AGENT"
    else:
        agent = db.scalar(
            select(AgentProfile).where(
                AgentProfile.id == agent_id,
                AgentProfile.organisation_id == ctx.organisation.id,
            )
        )
        if agent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found in organisation."},
            )
        if agent.status != AgentStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "AGENT_NOT_ACTIVE",
                    "message": "Cannot assign member to an inactive or suspended agent.",
                },
            )
        member.assigned_agent_id = agent.id
        member.assigned_agent = agent
        event_type = "MEMBER_ASSIGNED_TO_AGENT"

    record_audit_event(
        db,
        event_type=event_type,
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="member_profile",
        resource_id=str(member.id),
        details={
            "previous_agent_id": str(prev_agent_id) if prev_agent_id else None,
            "new_agent_id": str(agent_id) if agent_id else None,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _to_member_out(db, member)
    db.commit()
    return out


# ---------------------------------------------------------------------------
# Collection Agent Self & Assigned Members Portal
# ---------------------------------------------------------------------------


def _resolve_active_agent_for_user(db: Session, *, ctx: TenantContext) -> AgentProfile:
    agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.organisation_id == ctx.organisation.id,
            AgentProfile.user_id == ctx.user.id,
        )
    )
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "AGENT_PROFILE_NOT_LINKED", "message": "No agent profile linked."},
        )
    if agent.status != AgentStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "AGENT_INACTIVE", "message": f"Agent status is {agent.status.value}."},
        )
    return agent


def get_agent_self_profile(db: Session, *, ctx: TenantContext) -> AgentSelfProfileOut:
    agent = _resolve_active_agent_for_user(db, ctx=ctx)
    return AgentSelfProfileOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        profile=_to_agent_out(db, agent),
    )


def list_agent_assigned_members(
    db: Session,
    *,
    ctx: TenantContext,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> MemberListOut:
    agent = _resolve_active_agent_for_user(db, ctx=ctx)
    filters = [
        MemberProfile.organisation_id == ctx.organisation.id,
        MemberProfile.assigned_agent_id == agent.id,
    ]
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                MemberProfile.full_name.ilike(pattern),
                MemberProfile.member_code.ilike(pattern),
                MemberProfile.mobile_number.ilike(pattern),
            )
        )

    total = db.scalar(select(func.count(MemberProfile.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(MemberProfile)
            .options(joinedload(MemberProfile.assigned_agent))
            .where(*filters)
            .order_by(MemberProfile.full_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return MemberListOut(
        items=[_to_member_out(db, m) for m in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_agent_assigned_member_detail(
    db: Session, *, ctx: TenantContext, member_id: uuid.UUID
) -> MemberProfileOut:
    agent = _resolve_active_agent_for_user(db, ctx=ctx)
    member = db.scalar(
        select(MemberProfile)
        .options(joinedload(MemberProfile.assigned_agent))
        .where(
            MemberProfile.id == member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.assigned_agent_id == agent.id,
        )
    )
    if member is None:
        record_audit_event(
            db,
            event_type="AGENT_UNASSIGNED_MEMBER_DENIED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="member_profile",
            resource_id=str(member_id),
            ip_address=ctx.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "UNASSIGNED_MEMBER_ACCESS_DENIED",
                "message": "Agents can access only assigned members.",
            },
        )
    return _to_member_out(db, member)


# ---------------------------------------------------------------------------
# Member Self-Profile Portal
# ---------------------------------------------------------------------------


def _resolve_active_member_for_user(db: Session, *, ctx: TenantContext) -> MemberProfile:
    member = db.scalar(
        select(MemberProfile)
        .options(joinedload(MemberProfile.assigned_agent))
        .where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.user_id == ctx.user.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "MEMBER_PROFILE_NOT_LINKED", "message": "No member profile linked."},
        )
    if member.status != MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "MEMBER_INACTIVE",
                "message": f"Member status is {member.status.value}.",
            },
        )
    return member


def get_member_self_profile(db: Session, *, ctx: TenantContext) -> MemberSelfProfileOut:
    member = _resolve_active_member_for_user(db, ctx=ctx)
    return MemberSelfProfileOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        profile=_to_member_out(db, member),
    )


def get_member_profile_by_id_for_member(
    db: Session, *, ctx: TenantContext, member_id: uuid.UUID
) -> MemberSelfProfileOut:
    own_member = _resolve_active_member_for_user(db, ctx=ctx)
    if own_member.id != member_id:
        record_audit_event(
            db,
            event_type="MEMBER_CROSS_PROFILE_DENIED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="member_profile",
            resource_id=str(member_id),
            ip_address=ctx.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "MEMBER_SELF_ACCESS_ONLY",
                "message": "Members can access only their own profile.",
            },
        )
    return MemberSelfProfileOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        profile=_to_member_out(db, own_member),
    )
