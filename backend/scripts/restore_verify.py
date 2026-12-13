"""Automated disaster-recovery & RLS verification check against test/staging schema."""

import json
import sys

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def verify_schema_and_rls() -> dict[str, object]:
    """Verify Alembic head, non-superuser hk_app role, and forced RLS tables."""
    settings = get_settings()
    db_url = settings.DATABASE_MIGRATION_URL or settings.DATABASE_URL
    engine = create_engine(db_url, future=True)

    with engine.connect() as conn:
        rev = conn.execute(
            text("SELECT version_num FROM alembic_version LIMIT 1")
        ).scalar_one_or_none()
        role_row = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'hk_app'")
        ).first()
        rls_tables = conn.execute(
            text(
                """
                SELECT relname, relrowsecurity, relforcerowsecurity
                FROM pg_class
                JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
                WHERE pg_namespace.nspname = 'public'
                  AND relkind = 'r'
                  AND relrowsecurity = true
                ORDER BY relname
                """
            )
        ).all()
    engine.dispose()

    non_forced = [name for name, rls, forced in rls_tables if rls and not forced]
    return {
        "alembic_revision": rev,
        "hk_app_present": role_row is not None,
        "hk_app_non_superuser": bool(role_row and not role_row[0] and not role_row[1]),
        "rls_table_count": len(rls_tables),
        "unforced_rls_tables": non_forced,
        "status": "PASS" if (rev and role_row and not role_row[0] and not non_forced) else "FAIL",
    }


if __name__ == "__main__":
    result = verify_schema_and_rls()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["status"] == "PASS" else 1)
