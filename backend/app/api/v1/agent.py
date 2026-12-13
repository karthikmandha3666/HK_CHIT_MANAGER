"""Collection Agent portal endpoints (strictly scoped to assigned members)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.schemas.directory import AgentSelfProfileOut, MemberListOut, MemberProfileOut
from app.schemas.scheme import MemberSchemeCardOut
from app.services.directory_service import (
    get_agent_assigned_member_detail,
    get_agent_self_profile,
    list_agent_assigned_members,
)
from app.services.scheme_service import list_agent_assigned_member_schemes

router = APIRouter(prefix="/agent", tags=["agent-portal"])


@router.get("/profile", response_model=AgentSelfProfileOut)
def get_my_agent_profile(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_MEMBERS)),
    db: Session = Depends(get_db),
) -> AgentSelfProfileOut:
    """Return the authenticated agent's profile in the active company."""
    return get_agent_self_profile(db, ctx=ctx)


@router.get("/members", response_model=MemberListOut)
def get_my_assigned_members(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_MEMBERS)),
    db: Session = Depends(get_db),
) -> MemberListOut:
    """List only members assigned to the authenticated agent."""
    return list_agent_assigned_members(db, ctx=ctx, search=search, page=page, page_size=page_size)


@router.get("/members/{member_id}", response_model=MemberProfileOut)
def get_my_assigned_member_detail(
    member_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_MEMBERS)),
    db: Session = Depends(get_db),
) -> MemberProfileOut:
    """View details for an assigned member; rejects unassigned members with 403."""
    return get_agent_assigned_member_detail(db, ctx=ctx, member_id=member_id)


@router.get("/members/{member_id}/schemes", response_model=list[MemberSchemeCardOut])
def get_my_assigned_member_schemes(
    member_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_MEMBER_SCHEMES)),
    db: Session = Depends(get_db),
) -> list[MemberSchemeCardOut]:
    """List read-only chit schemes for an assigned member; rejects unassigned members."""
    return list_agent_assigned_member_schemes(db, ctx=ctx, member_id=member_id)
