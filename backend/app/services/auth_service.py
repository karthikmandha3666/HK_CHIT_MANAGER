"""Mobile OTP authentication, rate limiting, and session management service."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    generate_opaque_token,
    generate_otp_code,
    hash_otp,
    hash_token,
    normalize_mobile_number,
    verify_otp_hash,
)
from app.db.session import set_rls_context
from app.models.enums import MembershipStatus, OrganisationStatus
from app.models.identity import User
from app.models.organisation import Organisation, OrganisationUser
from app.models.security import OtpChallenge, UserSession
from app.schemas.auth import AuthSessionOut, MembershipSummaryOut, UserOut
from app.services.audit_service import record_audit_event
from app.services.sms_provider import SMSProvider, StaticTestSMSProvider


def request_login_otp(
    db: Session,
    *,
    raw_mobile: str,
    ip_address: str | None,
    settings: Settings,
    sms_provider: SMSProvider,
) -> tuple[OtpChallenge, str, str | None]:
    """Generate, rate-limit, persist, and dispatch an OTP challenge."""
    try:
        mobile = normalize_mobile_number(raw_mobile)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_MOBILE_NUMBER", "message": str(exc)},
        ) from exc

    set_rls_context(db, scope="auth")
    now = datetime.now(UTC)

    # Enforce staging allowlist before issuing challenges when static_test mode is active.
    if isinstance(sms_provider, StaticTestSMSProvider):
        if not settings.is_staging_static_otp_active:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "code": "STAGING_OTP_MISCONFIGURED",
                    "message": "Staging test OTP mode is not active in this environment.",
                },
            )
        if (
            not settings.is_staging_allow_any_mobile_enabled
            and mobile not in settings.staging_allowed_mobile_set
        ):
            record_audit_event(
                db,
                event_type="AUTH_OTP_DENIED_UNAPPROVED_MOBILE",
                resource_type="otp_challenge",
                details={"mobile_number": mobile, "reason": "not_in_staging_allowlist"},
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "STAGING_MOBILE_NOT_ALLOWLISTED",
                    "message": "This mobile number is not authorized for Staging Test OTP mode.",
                },
            )

    if settings.OTP_RESEND_COOLDOWN_SECONDS > 0:
        cooldown_cutoff = now - timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        latest_recent = db.scalar(
            select(OtpChallenge.created_at)
            .where(
                OtpChallenge.mobile_number == mobile,
                OtpChallenge.created_at > cooldown_cutoff,
            )
            .order_by(OtpChallenge.created_at.desc())
        )
        if latest_recent is not None:
            record_audit_event(
                db,
                event_type="AUTH_OTP_RESEND_COOLDOWN",
                resource_type="otp_challenge",
                details={
                    "mobile_number": mobile,
                    "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
                },
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "OTP_RESEND_COOLDOWN",
                    "message": (
                        f"Please wait {settings.OTP_RESEND_COOLDOWN_SECONDS} seconds "
                        "before requesting another OTP."
                    ),
                },
            )

    window_start = now - timedelta(seconds=settings.OTP_RATE_LIMIT_WINDOW_SECONDS)

    recent_count = (
        db.scalar(
            select(func.count(OtpChallenge.id)).where(
                OtpChallenge.mobile_number == mobile,
                OtpChallenge.created_at >= window_start,
            )
        )
        or 0
    )

    if recent_count >= settings.OTP_RATE_LIMIT_REQUESTS:
        record_audit_event(
            db,
            event_type="AUTH_OTP_RATE_LIMITED",
            resource_type="otp_challenge",
            details={
                "mobile_number": mobile,
                "window_seconds": settings.OTP_RATE_LIMIT_WINDOW_SECONDS,
            },
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "OTP_RATE_LIMITED",
                "message": "Too many OTP requests. Please wait before trying again.",
            },
        )

    challenge_id = uuid.uuid4()
    staging_otp_code: str | None = None
    if isinstance(sms_provider, StaticTestSMSProvider) and settings.is_staging_static_otp_active:
        if settings.is_staging_random_otp_enabled:
            otp_code = generate_otp_code()
        else:
            otp_code = settings.STAGING_TEST_OTP or generate_otp_code()
        staging_otp_code = otp_code
    else:
        otp_code = generate_otp_code()
    otp_hash = hash_otp(mobile, str(challenge_id), otp_code, settings.SESSION_SECRET_KEY)

    challenge = OtpChallenge(
        id=challenge_id,
        mobile_number=mobile,
        otp_hash=otp_hash,
        purpose="LOGIN",
        attempts=0,
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
        request_ip=ip_address,
    )
    db.add(challenge)
    record_audit_event(
        db,
        event_type="AUTH_OTP_REQUESTED",
        resource_type="otp_challenge",
        resource_id=str(challenge_id),
        details={"mobile_number": mobile},
        ip_address=ip_address,
    )
    db.commit()

    sms_provider.send_otp(mobile, otp_code, purpose="LOGIN")
    return challenge, mobile, staging_otp_code


def get_user_memberships(db: Session, user_id: uuid.UUID) -> list[MembershipSummaryOut]:
    """Load all non-removed memberships for a user under user_self RLS scope."""
    set_rls_context(db, scope="user_self", user_id=str(user_id))
    rows = db.execute(
        select(OrganisationUser, Organisation)
        .join(Organisation, Organisation.id == OrganisationUser.organisation_id)
        .where(
            OrganisationUser.user_id == user_id,
            OrganisationUser.status != MembershipStatus.REMOVED,
        )
        .order_by(Organisation.created_at.desc())
    ).all()

    return [
        MembershipSummaryOut(
            membership_id=membership.id,
            organisation_id=org.id,
            organisation_name=org.name,
            organisation_slug=org.slug,
            organisation_status=org.status,
            rejection_reason=org.rejection_reason,
            disabled_reason=org.disabled_reason,
            role=membership.role,
            membership_status=membership.status,
        )
        for membership, org in rows
    ]


def verify_login_otp(
    db: Session,
    *,
    raw_mobile: str,
    otp_code: str,
    full_name: str | None,
    ip_address: str | None,
    user_agent: str | None,
    settings: Settings,
) -> AuthSessionOut:
    """Verify OTP challenge, create/find user, and issue a tracked session token."""
    try:
        mobile = normalize_mobile_number(raw_mobile)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_MOBILE_NUMBER", "message": str(exc)},
        ) from exc

    set_rls_context(db, scope="auth")
    now = datetime.now(UTC)

    challenge = db.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.mobile_number == mobile,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
    )

    if challenge is None:
        record_audit_event(
            db,
            event_type="AUTH_OTP_FAILED",
            details={"mobile_number": mobile, "reason": "no_active_challenge"},
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_OR_EXPIRED_OTP", "message": "Invalid or expired OTP."},
        )

    if challenge.expires_at <= now:
        record_audit_event(
            db,
            event_type="AUTH_OTP_FAILED",
            resource_type="otp_challenge",
            resource_id=str(challenge.id),
            details={"mobile_number": mobile, "reason": "expired"},
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "OTP_EXPIRED", "message": "OTP has expired. Request a new code."},
        )

    if challenge.attempts >= challenge.max_attempts:
        record_audit_event(
            db,
            event_type="AUTH_OTP_FAILED",
            resource_type="otp_challenge",
            resource_id=str(challenge.id),
            details={"mobile_number": mobile, "reason": "max_attempts_exceeded"},
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "OTP_MAX_ATTEMPTS_EXCEEDED",
                "message": "Maximum OTP verification attempts exceeded. Request a new OTP.",
            },
        )

    if not verify_otp_hash(
        mobile, str(challenge.id), otp_code, challenge.otp_hash, settings.SESSION_SECRET_KEY
    ):
        challenge.attempts += 1
        record_audit_event(
            db,
            event_type="AUTH_OTP_FAILED",
            resource_type="otp_challenge",
            resource_id=str(challenge.id),
            details={"mobile_number": mobile, "reason": "mismatch", "attempts": challenge.attempts},
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_OTP", "message": "Invalid OTP code."},
        )

    challenge.consumed_at = now

    user = db.scalar(select(User).where(User.mobile_number == mobile))
    is_new_user = False
    if user is None:
        is_new_user = True
        user = User(
            mobile_number=mobile,
            full_name=full_name.strip() if full_name else None,
            is_platform_super_admin=False,
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        if not user.is_active:
            record_audit_event(
                db,
                event_type="AUTH_DISABLED_USER_DENIED",
                actor_user_id=user.id,
                details={"mobile_number": mobile},
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "USER_DISABLED", "message": "User account is disabled."},
            )
        if full_name and not user.full_name:
            user.full_name = full_name.strip()

    memberships = get_user_memberships(db, user.id)
    active_orgs = [
        m
        for m in memberships
        if m.membership_status == MembershipStatus.ACTIVE
        and m.organisation_status == OrganisationStatus.ACTIVE
    ]
    default_org_id = active_orgs[0].organisation_id if len(active_orgs) == 1 else None

    raw_token = generate_opaque_token()
    session_expires_at = now + timedelta(minutes=settings.SESSION_TTL_MINUTES)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token, settings.SESSION_SECRET_KEY),
        active_organisation_id=default_org_id,
        expires_at=session_expires_at,
        ip_address=ip_address,
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(session)

    record_audit_event(
        db,
        event_type="AUTH_LOGIN_SUCCESS",
        actor_user_id=user.id,
        actor_role="PLATFORM_SUPER_ADMIN" if user.is_platform_super_admin else "USER",
        resource_type="user_session",
        details={"is_new_user": is_new_user},
        ip_address=ip_address,
    )
    db.commit()

    return AuthSessionOut(
        access_token=raw_token,
        token_type="bearer",
        expires_at=session_expires_at,
        user=UserOut.model_validate(user),
        active_organisation_id=default_org_id,
        memberships=memberships,
    )


def revoke_session(
    db: Session,
    *,
    session: UserSession,
    user: User,
    ip_address: str | None,
) -> None:
    """Revoke current user session and record audit event."""
    set_rls_context(db, scope="auth")
    session.revoked_at = datetime.now(UTC)
    record_audit_event(
        db,
        event_type="AUTH_LOGOUT",
        actor_user_id=user.id,
        resource_type="user_session",
        resource_id=str(session.id),
        ip_address=ip_address,
    )
    db.commit()


def switch_active_organisation(
    db: Session,
    *,
    session: UserSession,
    user: User,
    organisation_id: uuid.UUID,
    ip_address: str | None,
) -> AuthSessionOut:
    """Validate active membership + active org status and update session context."""
    set_rls_context(db, scope="user_self", user_id=str(user.id), mobile_number=user.mobile_number)
    membership = db.scalar(
        select(OrganisationUser).where(
            OrganisationUser.organisation_id == organisation_id,
            OrganisationUser.user_id == user.id,
        )
    )
    if membership is None or membership.status != MembershipStatus.ACTIVE:
        record_audit_event(
            db,
            event_type="CROSS_TENANT_SWITCH_DENIED",
            actor_user_id=user.id,
            resource_type="organisation",
            resource_id=str(organisation_id),
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TENANT_ACCESS_DENIED",
                "message": "No active membership in target organisation.",
            },
        )

    org = db.get(Organisation, organisation_id)
    if org is None or org.status != OrganisationStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ORGANISATION_NOT_ACTIVE",
                "message": "Only ACTIVE organisations can be selected as active workspace.",
            },
        )

    session.active_organisation_id = org.id
    record_audit_event(
        db,
        event_type="TENANT_SWITCHED",
        organisation_id=org.id,
        actor_user_id=user.id,
        actor_role=membership.role.value,
        resource_type="organisation",
        resource_id=str(org.id),
        ip_address=ip_address,
    )
    db.commit()

    memberships = get_user_memberships(db, user.id)
    return AuthSessionOut(
        access_token=None,
        expires_at=session.expires_at,
        user=UserOut.model_validate(user),
        active_organisation_id=org.id,
        memberships=memberships,
    )
