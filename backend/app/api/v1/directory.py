"""Company Admin endpoints for Member, Collection Agent, and Assignment management."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.models.enums import AgentStatus, MemberStatus
from app.schemas.directory import (
    AgentCreateIn,
    AgentListOut,
    AgentProfileOut,
    AgentStatusUpdateIn,
    AgentUpdateIn,
    MemberAssignAgentIn,
    MemberCreateIn,
    MemberListOut,
    MemberProfileOut,
    MemberStatusUpdateIn,
    MemberUpdateIn,
)
from app.services.directory_service import (
    assign_agent_to_member,
    create_agent,
    create_member,
    get_agent_detail,
    get_member_detail,
    list_agents,
    list_members,
    update_agent,
    update_agent_status,
    update_member,
    update_member_status,
)

router = APIRouter(prefix="/company", tags=["company-directory"])


# ---------------------------------------------------------------------------
# Collection Agents
# ---------------------------------------------------------------------------


@router.get("/agents", response_model=AgentListOut)
def get_company_agents(
    search: str | None = Query(default=None, max_length=100),
    status_filter: AgentStatus | None = Query(default=None, alias="status"),
    branch_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AGENTS)),
    db: Session = Depends(get_db),
) -> AgentListOut:
    """List, search, filter, and paginate collection agents in the active company."""
    return list_agents(
        db,
        ctx=ctx,
        search=search,
        status_filter=status_filter,
        branch_id=branch_id,
        page=page,
        page_size=page_size,
    )


@router.post("/agents", response_model=AgentProfileOut, status_code=status.HTTP_201_CREATED)
def add_company_agent(
    payload: AgentCreateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AGENTS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AgentProfileOut:
    """Create a collection agent profile and optionally send an OTP invitation."""
    return create_agent(db, ctx=ctx, payload=payload, settings=settings)


@router.get("/agents/{agent_id}", response_model=AgentProfileOut)
def get_company_agent_detail(
    agent_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AGENTS)),
    db: Session = Depends(get_db),
) -> AgentProfileOut:
    """Get details for a collection agent in the active company."""
    return get_agent_detail(db, ctx=ctx, agent_id=agent_id)


@router.patch("/agents/{agent_id}", response_model=AgentProfileOut)
def patch_company_agent(
    agent_id: uuid.UUID,
    payload: AgentUpdateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AGENTS)),
    db: Session = Depends(get_db),
) -> AgentProfileOut:
    """Update a collection agent profile."""
    return update_agent(db, ctx=ctx, agent_id=agent_id, payload=payload)


@router.patch("/agents/{agent_id}/status", response_model=AgentProfileOut)
def patch_company_agent_status(
    agent_id: uuid.UUID,
    payload: AgentStatusUpdateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_AGENTS)),
    db: Session = Depends(get_db),
) -> AgentProfileOut:
    """Change operational status of a collection agent."""
    return update_agent_status(db, ctx=ctx, agent_id=agent_id, payload=payload)


# ---------------------------------------------------------------------------
# Members & Agent Assignments
# ---------------------------------------------------------------------------


@router.get("/members", response_model=MemberListOut)
def get_company_members(
    search: str | None = Query(default=None, max_length=100),
    status_filter: MemberStatus | None = Query(default=None, alias="status"),
    assigned_agent_id: uuid.UUID | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    unassigned_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
) -> MemberListOut:
    """List, search, filter, and paginate members in the active company."""
    return list_members(
        db,
        ctx=ctx,
        search=search,
        status_filter=status_filter,
        assigned_agent_id=assigned_agent_id,
        branch_id=branch_id,
        unassigned_only=unassigned_only,
        page=page,
        page_size=page_size,
    )


@router.post("/members", response_model=MemberProfileOut, status_code=status.HTTP_201_CREATED)
def add_company_member(
    payload: MemberCreateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MemberProfileOut:
    """Create a member profile and optionally send an OTP onboarding invitation."""
    return create_member(db, ctx=ctx, payload=payload, settings=settings)


@router.get("/members/{member_id}", response_model=MemberProfileOut)
def get_company_member_detail(
    member_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
) -> MemberProfileOut:
    """Get full details for a member in the active company."""
    return get_member_detail(db, ctx=ctx, member_id=member_id)


@router.patch("/members/{member_id}", response_model=MemberProfileOut)
def patch_company_member(
    member_id: uuid.UUID,
    payload: MemberUpdateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
) -> MemberProfileOut:
    """Update a member profile."""
    return update_member(db, ctx=ctx, member_id=member_id, payload=payload)


@router.patch("/members/{member_id}/status", response_model=MemberProfileOut)
def patch_company_member_status(
    member_id: uuid.UUID,
    payload: MemberStatusUpdateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
) -> MemberProfileOut:
    """Change operational status of a member."""
    return update_member_status(db, ctx=ctx, member_id=member_id, payload=payload)


@router.post("/members/{member_id}/assign-agent", response_model=MemberProfileOut)
def assign_member_agent(
    member_id: uuid.UUID,
    payload: MemberAssignAgentIn,
    ctx: TenantContext = Depends(require_permission(Permission.ASSIGN_MEMBERS_TO_AGENTS)),
    db: Session = Depends(get_db),
) -> MemberProfileOut:
    """Assign or unassign a collection agent for a member."""
    return assign_agent_to_member(
        db,
        ctx=ctx,
        member_id=member_id,
        agent_id=payload.agent_id,
    )
