"""Database engine, session factory, and PostgreSQL RLS context helpers."""

from collections.abc import Generator
from typing import Literal

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

RlsScope = Literal[
    "auth",
    "user_self",
    "tenant",
    "platform_onboarding",
]


def _create_engine():
    settings = get_settings()
    return create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        future=True,
    )


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_rls_context(
    db: Session,
    *,
    scope: RlsScope,
    user_id: str | None = None,
    organisation_id: str | None = None,
    role: str | None = None,
    mobile_number: str | None = None,
) -> None:
    """Bind transaction-scoped PostgreSQL RLS session variables via SET LOCAL.

    Using SET LOCAL ensures settings clear automatically when the transaction commits
    or rolls back, preventing context leakage across pooled connections.
    """
    db.execute(
        text(
            "SELECT "
            "set_config('app.current_scope', :scope, true), "
            "set_config('app.current_user_id', :user_id, true), "
            "set_config('app.current_organisation_id', :org_id, true), "
            "set_config('app.current_role', :role, true), "
            "set_config('app.current_user_mobile', :mobile, true)"
        ),
        {
            "scope": scope,
            "user_id": user_id or "",
            "org_id": organisation_id or "",
            "role": role or "",
            "mobile": mobile_number or "",
        },
    )


def get_db() -> Generator[Session, None, None]:
    """Yield a database session with default 'auth' scope."""
    db = SessionLocal()
    try:
        set_rls_context(db, scope="auth")
        yield db
    finally:
        db.close()
