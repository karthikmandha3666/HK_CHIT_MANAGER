"""Audit logging service for security, onboarding, and access-control events."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.models.security import AuditLog

_FORBIDDEN_DETAIL_KEYS = {"otp", "otp_code", "token", "secret", "password"}


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    sanitized: dict[str, Any] = {}
    for k, v in details.items():
        if k.lower() in _FORBIDDEN_DETAIL_KEYS:
            sanitized[k] = "[REDACTED]"
        else:
            sanitized[k] = v
    return sanitized


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    organisation_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Append an immutable audit log entry to the current database transaction."""
    entry = AuditLog(
        organisation_id=organisation_id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        details=_sanitize_details(details),
        ip_address=ip_address,
        request_id=request_id_ctx.get(),
    )
    db.add(entry)
    return entry
