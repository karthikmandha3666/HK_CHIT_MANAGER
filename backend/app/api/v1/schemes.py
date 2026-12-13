"""Tenant-scoped Company Admin endpoints for Phase 3 chit scheme management."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.models.enums import SchemeStatus
from app.schemas.scheme import (
    ChitSchemeDetailOut,
    ChitSchemeListOut,
    DuesGenerationOut,
    SchemeAmendmentIn,
    SchemeCloseIn,
    SchemeCreateIn,
    SchemeDraftUpdateIn,
    SchemeEnrolIn,
    SubscriptionDueOut,
)
from app.services.scheme_service import (
    activate_scheme,
    amend_active_scheme,
    close_scheme,
    create_scheme,
    enrol_member_in_scheme,
    generate_scheme_member_dues,
    get_scheme_detail,
    list_scheme_dues,
    list_schemes,
    update_draft_scheme,
    withdraw_draft_subscription,
)

router = APIRouter(prefix="/company/schemes", tags=["company-schemes"])


@router.get("", response_model=ChitSchemeListOut)
def get_schemes(
    search: str | None = Query(default=None, max_length=100),
    status_filter: SchemeStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeListOut:
    """List company chit schemes with search, status filtering, and pagination."""
    return list_schemes(
        db,
        ctx=ctx,
        search=search,
        scheme_status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ChitSchemeDetailOut, status_code=status.HTTP_201_CREATED)
def create_chit_scheme(
    payload: SchemeCreateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Create a new DRAFT chit scheme with validated initial financial terms."""
    return create_scheme(db, ctx=ctx, payload=payload)


@router.get("/{scheme_id}", response_model=ChitSchemeDetailOut)
def get_chit_scheme_detail(
    scheme_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Get complete chit scheme details, version history, enrolments, and instalment schedule."""
    return get_scheme_detail(db, ctx=ctx, scheme_id=scheme_id)


@router.patch("/{scheme_id}", response_model=ChitSchemeDetailOut)
def edit_draft_chit_scheme(
    scheme_id: uuid.UUID,
    payload: SchemeDraftUpdateIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Edit an unactivated DRAFT chit scheme in place."""
    return update_draft_scheme(db, ctx=ctx, scheme_id=scheme_id, payload=payload)


@router.post("/{scheme_id}/activate", response_model=ChitSchemeDetailOut)
def activate_chit_scheme(
    scheme_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Activate a DRAFT scheme, lock v1, and generate its instalment schedule and dues."""
    return activate_scheme(db, ctx=ctx, scheme_id=scheme_id)


@router.post("/{scheme_id}/amendments", response_model=ChitSchemeDetailOut)
def amend_chit_scheme(
    scheme_id: uuid.UUID,
    payload: SchemeAmendmentIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Create a versioned amendment on an ACTIVE scheme while preserving historical terms."""
    return amend_active_scheme(db, ctx=ctx, scheme_id=scheme_id, payload=payload)


@router.post("/{scheme_id}/close", response_model=ChitSchemeDetailOut)
def close_chit_scheme(
    scheme_id: uuid.UUID,
    payload: SchemeCloseIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Close an ACTIVE chit scheme with an audited reason."""
    return close_scheme(db, ctx=ctx, scheme_id=scheme_id, payload=payload)


@router.post("/{scheme_id}/subscriptions", response_model=ChitSchemeDetailOut)
def enrol_member(
    scheme_id: uuid.UUID,
    payload: SchemeEnrolIn,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEME_SUBSCRIPTIONS)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Enrol a company member into a chit scheme and allocate a ticket number."""
    return enrol_member_in_scheme(db, ctx=ctx, scheme_id=scheme_id, payload=payload)


@router.post(
    "/{scheme_id}/subscriptions/{subscription_id}/withdraw",
    response_model=ChitSchemeDetailOut,
)
def withdraw_subscription(
    scheme_id: uuid.UUID,
    subscription_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEME_SUBSCRIPTIONS)),
    db: Session = Depends(get_db),
) -> ChitSchemeDetailOut:
    """Withdraw a ticket subscription strictly while the scheme is in DRAFT status."""
    return withdraw_draft_subscription(
        db, ctx=ctx, scheme_id=scheme_id, subscription_id=subscription_id
    )


@router.post("/{scheme_id}/dues/generate", response_model=DuesGenerationOut)
def generate_member_dues(
    scheme_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> DuesGenerationOut:
    """Generate any missing member-wise instalment dues for an active chit scheme."""
    return generate_scheme_member_dues(db, ctx=ctx, scheme_id=scheme_id)


@router.get("/{scheme_id}/dues", response_model=list[SubscriptionDueOut])
def get_scheme_dues(
    scheme_id: uuid.UUID,
    instalment_number: int | None = Query(default=None, ge=1),
    member_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_SCHEMES)),
    db: Session = Depends(get_db),
) -> list[SubscriptionDueOut]:
    """List member-wise instalment dues generated for the scheme."""
    return list_scheme_dues(
        db,
        ctx=ctx,
        scheme_id=scheme_id,
        instalment_number=instalment_number,
        member_id=member_id,
    )
