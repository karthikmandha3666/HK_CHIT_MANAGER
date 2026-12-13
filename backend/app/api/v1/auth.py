"""Authentication and session endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.tenancy import AuthContext, get_client_ip, get_current_auth
from app.db.session import get_db
from app.schemas.auth import (
    AuthSessionOut,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    SwitchOrganisationIn,
    UserOut,
)
from app.services.auth_service import (
    get_user_memberships,
    request_login_otp,
    revoke_session,
    switch_active_organisation,
    verify_login_otp,
)
from app.services.sms_provider import StaticTestSMSProvider, get_sms_provider

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/otp/request", response_model=OtpRequestOut)
def request_otp(
    payload: OtpRequestIn,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OtpRequestOut:
    """Issue a time-limited, rate-limited OTP for mobile login."""
    sms_provider = get_sms_provider(settings)
    challenge, normalized_mobile, staging_otp = request_login_otp(
        db,
        raw_mobile=payload.mobile_number,
        ip_address=get_client_ip(request),
        settings=settings,
        sms_provider=sms_provider,
    )
    is_staging_otp = (
        settings.is_staging_static_otp_active
        and isinstance(sms_provider, StaticTestSMSProvider)
        and (
            settings.is_staging_allow_any_mobile_enabled
            or normalized_mobile in settings.staging_allowed_mobile_set
        )
        and staging_otp is not None
    )
    return OtpRequestOut(
        challenge_id=challenge.id,
        mobile_number=normalized_mobile,
        expires_in_seconds=settings.OTP_TTL_SECONDS,
        message=(
            "STAGING TEST MODE — SMS delivery is disabled."
            if is_staging_otp
            else "OTP dispatched successfully."
        ),
        staging_test_mode=is_staging_otp,
        staging_test_otp=staging_otp if is_staging_otp else None,
    )


@router.post("/otp/verify", response_model=AuthSessionOut)
def verify_otp(
    payload: OtpVerifyIn,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionOut:
    """Verify an OTP and issue a session token."""
    return verify_login_otp(
        db,
        raw_mobile=payload.mobile_number,
        otp_code=payload.otp_code,
        full_name=payload.full_name,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
        settings=settings,
    )


@router.get("/me", response_model=AuthSessionOut)
def get_me(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AuthSessionOut:
    """Return current authenticated user, active workspace, and memberships."""
    memberships = get_user_memberships(db, auth.user.id)
    return AuthSessionOut(
        access_token=None,
        expires_at=auth.session.expires_at,
        user=UserOut.model_validate(auth.user),
        active_organisation_id=auth.session.active_organisation_id,
        memberships=memberships,
    )


@router.post("/switch-organisation", response_model=AuthSessionOut)
def switch_organisation(
    payload: SwitchOrganisationIn,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AuthSessionOut:
    """Switch active organisation after server-side membership validation."""
    return switch_active_organisation(
        db,
        session=auth.session,
        user=auth.user,
        organisation_id=payload.organisation_id,
        ip_address=auth.ip_address,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Revoke current session token."""
    revoke_session(db, session=auth.session, user=auth.user, ip_address=auth.ip_address)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
