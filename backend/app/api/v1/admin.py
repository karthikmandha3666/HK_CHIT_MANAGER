"""Platform Super Admin onboarding review endpoints (non-financial metadata only)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.tenancy import AuthContext, get_platform_super_admin
from app.db.session import get_db
from app.models.enums import OrganisationStatus
from app.models.security import AuditLog
from app.schemas.organisation import (
    AdminDecisionIn,
    AuditLogOut,
    OrganisationApplicationOut,
)
from app.services.organisation_service import (
    decide_organisation_status,
    list_organisations_for_super_admin,
)

router = APIRouter(prefix="/admin", tags=["platform-admin"])


@router.get("/organisations", response_model=list[OrganisationApplicationOut])
def list_organisations(
    status_filter: OrganisationStatus | None = Query(default=None, alias="status"),
    _: AuthContext = Depends(get_platform_super_admin),
    db: Session = Depends(get_db),
) -> list[OrganisationApplicationOut]:
    """List company applications for Platform Super Admin review."""
    orgs = list_organisations_for_super_admin(db, status_filter=status_filter)
    return [OrganisationApplicationOut.model_validate(org) for org in orgs]


@router.post("/organisations/{organisation_id}/approve", response_model=OrganisationApplicationOut)
def approve_organisation(
    organisation_id: uuid.UUID,
    auth: AuthContext = Depends(get_platform_super_admin),
    db: Session = Depends(get_db),
) -> OrganisationApplicationOut:
    """Approve a pending or disabled organisation."""
    org = decide_organisation_status(
        db,
        auth=auth,
        organisation_id=organisation_id,
        target_status=OrganisationStatus.ACTIVE,
        reason=None,
    )
    return OrganisationApplicationOut.model_validate(org)


@router.post("/organisations/{organisation_id}/reject", response_model=OrganisationApplicationOut)
def reject_organisation(
    organisation_id: uuid.UUID,
    payload: AdminDecisionIn,
    auth: AuthContext = Depends(get_platform_super_admin),
    db: Session = Depends(get_db),
) -> OrganisationApplicationOut:
    """Reject a pending organisation with an explicit reason."""
    org = decide_organisation_status(
        db,
        auth=auth,
        organisation_id=organisation_id,
        target_status=OrganisationStatus.REJECTED,
        reason=payload.reason,
    )
    return OrganisationApplicationOut.model_validate(org)


@router.post("/organisations/{organisation_id}/disable", response_model=OrganisationApplicationOut)
def disable_organisation(
    organisation_id: uuid.UUID,
    payload: AdminDecisionIn,
    auth: AuthContext = Depends(get_platform_super_admin),
    db: Session = Depends(get_db),
) -> OrganisationApplicationOut:
    """Disable an active or pending organisation."""
    org = decide_organisation_status(
        db,
        auth=auth,
        organisation_id=organisation_id,
        target_status=OrganisationStatus.DISABLED,
        reason=payload.reason,
    )
    return OrganisationApplicationOut.model_validate(org)


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_platform_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _: AuthContext = Depends(get_platform_super_admin),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    """List security and onboarding audit logs."""
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [AuditLogOut.model_validate(row) for row in rows]
