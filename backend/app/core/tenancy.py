"""Server-side authentication, tenant resolution, and RBAC FastAPI dependencies."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import request_id_ctx
from app.core.rbac import Permission, has_permission
from app.core.security import hash_token
from app.db.session import get_db, set_rls_context
from app.models.enums import MembershipStatus, OrganisationStatus
from app.models.identity import User
from app.models.organisation import Organisation, OrganisationUser
from app.models.security import UserSession
from app.services.audit_service import record_audit_event

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated user and active session context."""

    user: User
    session: UserSession
    ip_address: str | None
    request_id: str | None


@dataclass(frozen=True)
class TenantContext:
    """Verified multi-tenant request context resolved strictly server-side."""

    user: User
    session: UserSession
    organisation: Organisation
    membership: OrganisationUser
    ip_address: str | None
    request_id: str | None


def get_client_ip(request: Request) -> str | None:
    """Extract client IP address for rate limiting and audit logging."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_current_auth(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Authenticate bearer session token and bind user_self RLS scope."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED", "message": "Authentication required."},
        )

    token_hash = hash_token(credentials.credentials, settings.SESSION_SECRET_KEY)
    now = datetime.now(UTC)

    set_rls_context(db, scope="auth")
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_INVALID_OR_EXPIRED", "message": "Session invalid or expired."},
        )

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "USER_DISABLED", "message": "User account is disabled."},
        )

    session.last_seen_at = now
    db.flush()

    set_rls_context(
        db,
        scope="user_self",
        user_id=str(user.id),
        mobile_number=user.mobile_number,
    )

    return AuthContext(
        user=user,
        session=session,
        ip_address=get_client_ip(request),
        request_id=request_id_ctx.get(),
    )


def get_platform_super_admin(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Authorize Platform Super Admin and bind platform_onboarding RLS scope.

    Note: This scope only permits onboarding review of non-financial metadata;
    it cannot access tenant operational/financial tables.
    """
    if not auth.user.is_platform_super_admin:
        record_audit_event(
            db,
            event_type="PLATFORM_ADMIN_ACCESS_DENIED",
            actor_user_id=auth.user.id,
            actor_role="USER",
            details={"reason": "not_platform_super_admin"},
            ip_address=auth.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PLATFORM_ADMIN_REQUIRED",
                "message": "Platform Super Admin privileges required.",
            },
        )

    set_rls_context(
        db,
        scope="platform_onboarding",
        user_id=str(auth.user.id),
        role="PLATFORM_SUPER_ADMIN",
        mobile_number=auth.user.mobile_number,
    )
    return auth


def get_tenant_context(
    auth: AuthContext = Depends(get_current_auth),
    x_company_id: str | None = Header(default=None, alias="X-Company-ID"),
    db: Session = Depends(get_db),
) -> TenantContext:
    """Resolve and verify active organisation membership server-side.

    Never trusts client-supplied X-Company-ID without verifying an ACTIVE
    membership in organisation_users and ACTIVE status on the organisation.
    """
    raw_org_id = x_company_id or (
        str(auth.session.active_organisation_id) if auth.session.active_organisation_id else None
    )
    if not raw_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "ORGANISATION_NOT_SELECTED",
                "message": "Select an active organisation via X-Company-ID or switch endpoint.",
            },
        )

    try:
        org_uuid = uuid.UUID(raw_org_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_ORGANISATION_ID", "message": "Invalid organisation ID."},
        ) from exc

    # Verify membership under user_self scope first.
    set_rls_context(
        db,
        scope="user_self",
        user_id=str(auth.user.id),
        mobile_number=auth.user.mobile_number,
    )
    membership = db.scalar(
        select(OrganisationUser).where(
            OrganisationUser.organisation_id == org_uuid,
            OrganisationUser.user_id == auth.user.id,
        )
    )
    if membership is None or membership.status != MembershipStatus.ACTIVE:
        record_audit_event(
            db,
            event_type="CROSS_TENANT_OR_INACTIVE_MEMBERSHIP_DENIED",
            organisation_id=None,
            actor_user_id=auth.user.id,
            actor_role="NONE",
            resource_type="organisation",
            resource_id=str(org_uuid),
            details={
                "reason": (
                    "no_membership"
                    if membership is None
                    else f"membership_status_{membership.status.value}"
                )
            },
            ip_address=auth.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TENANT_ACCESS_DENIED",
                "message": "Active membership in this organisation is required.",
            },
        )

    organisation = db.get(Organisation, org_uuid)
    if organisation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ORGANISATION_NOT_FOUND", "message": "Organisation not found."},
        )

    if organisation.status != OrganisationStatus.ACTIVE:
        status_code_map = {
            OrganisationStatus.PENDING_APPROVAL: "ORGANISATION_PENDING_APPROVAL",
            OrganisationStatus.REJECTED: "ORGANISATION_REJECTED",
            OrganisationStatus.DISABLED: "ORGANISATION_DISABLED",
        }
        record_audit_event(
            db,
            event_type="INACTIVE_ORGANISATION_ACCESS_DENIED",
            organisation_id=organisation.id,
            actor_user_id=auth.user.id,
            actor_role=membership.role.value,
            resource_type="organisation",
            resource_id=str(organisation.id),
            details={"organisation_status": organisation.status.value},
            ip_address=auth.ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": status_code_map.get(organisation.status, "ORGANISATION_INACTIVE"),
                "message": f"Organisation status is {organisation.status.value}.",
            },
        )

    # Bind strict tenant RLS context for the remainder of the transaction.
    set_rls_context(
        db,
        scope="tenant",
        user_id=str(auth.user.id),
        organisation_id=str(organisation.id),
        role=membership.role.value,
        mobile_number=auth.user.mobile_number,
    )

    return TenantContext(
        user=auth.user,
        session=auth.session,
        organisation=organisation,
        membership=membership,
        ip_address=auth.ip_address,
        request_id=auth.request_id,
    )


def require_permission(permission: Permission) -> Callable[..., TenantContext]:
    """Build a FastAPI dependency enforcing a tenant-scoped RBAC permission."""

    def _dependency(
        ctx: TenantContext = Depends(get_tenant_context),
        db: Session = Depends(get_db),
    ) -> TenantContext:
        if not has_permission(ctx.membership.role, permission):
            record_audit_event(
                db,
                event_type="RBAC_PERMISSION_DENIED",
                organisation_id=ctx.organisation.id,
                actor_user_id=ctx.user.id,
                actor_role=ctx.membership.role.value,
                resource_type="permission",
                resource_id=permission.value,
                details={"required_permission": permission.value},
                ip_address=ctx.ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PERMISSION_DENIED",
                    "message": f"Role {ctx.membership.role.value} lacks {permission.value}.",
                },
            )
        return ctx

    return _dependency


def require_any_permission(*permissions: Permission) -> Callable[..., TenantContext]:
    """Build a FastAPI dependency requiring at least one of the listed permissions."""

    def _dependency(
        ctx: TenantContext = Depends(get_tenant_context),
        db: Session = Depends(get_db),
    ) -> TenantContext:
        if not any(has_permission(ctx.membership.role, p) for p in permissions):
            record_audit_event(
                db,
                event_type="RBAC_PERMISSION_DENIED",
                organisation_id=ctx.organisation.id,
                actor_user_id=ctx.user.id,
                actor_role=ctx.membership.role.value,
                resource_type="permission",
                resource_id=",".join(p.value for p in permissions),
                details={"required_any_permission": [p.value for p in permissions]},
                ip_address=ctx.ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PERMISSION_DENIED",
                    "message": "Role lacks permission for this operation.",
                },
            )
        return ctx

    return _dependency
