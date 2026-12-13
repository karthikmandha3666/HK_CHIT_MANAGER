"""Company onboarding and user invitation endpoints."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.tenancy import AuthContext, get_current_auth
from app.db.session import get_db
from app.schemas.auth import MembershipSummaryOut
from app.schemas.organisation import (
    CompanyRegistrationIn,
    InvitationOut,
    OrganisationApplicationOut,
)
from app.services.auth_service import get_user_memberships
from app.services.organisation_service import (
    accept_invitation,
    list_my_applications,
    list_pending_invitations_for_user,
    register_organisation,
)

router = APIRouter(tags=["onboarding"])


@router.post(
    "/organisations/register",
    response_model=OrganisationApplicationOut,
    status_code=status.HTTP_201_CREATED,
)
def register_company(
    payload: CompanyRegistrationIn,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrganisationApplicationOut:
    """Register a new chit fund company (PENDING_APPROVAL unless staging auto-approve)."""
    auto_approve = settings.APP_ENV == "staging" and settings.AUTO_APPROVE_ORGS_IN_STAGING
    org = register_organisation(db, auth=auth, payload=payload, auto_approve=auto_approve)
    return OrganisationApplicationOut.model_validate(org)


@router.get("/organisations/my-applications", response_model=list[OrganisationApplicationOut])
def my_applications(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[OrganisationApplicationOut]:
    """List company registration applications submitted by the current user."""
    orgs = list_my_applications(db, auth=auth)
    return [OrganisationApplicationOut.model_validate(org) for org in orgs]


@router.get("/invitations/pending", response_model=list[InvitationOut])
def my_pending_invitations(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[InvitationOut]:
    """List pending invitations matching the authenticated user's mobile number."""
    invitations = list_pending_invitations_for_user(db, auth=auth)
    return [InvitationOut.model_validate(inv) for inv in invitations]


@router.post("/invitations/{invitation_id}/accept", response_model=list[MembershipSummaryOut])
def accept_my_invitation(
    invitation_id: uuid.UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[MembershipSummaryOut]:
    """Accept an invitation belonging to the authenticated user's mobile number."""
    accept_invitation(db, auth=auth, invitation_id=invitation_id)
    return get_user_memberships(db, auth.user.id)
