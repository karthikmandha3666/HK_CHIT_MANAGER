"""Automated disaster-recovery & RLS verification check against test/staging schema."""

import json
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings


def _inspect_role(
    conn,
    role_name: str,
    *,
    require_noinherit: bool = True,
) -> dict[str, object]:
    row = (
        conn.execute(
            text(
                """
                SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb,
                       rolcanlogin, rolreplication, rolbypassrls
                FROM pg_roles
                WHERE rolname = :role_name
                """
            ),
            {"role_name": role_name},
        )
        .mappings()
        .first()
    )
    if row is None:
        return {
            "present": False,
            "attributes": None,
            "memberships": [],
            "least_privilege_valid": False,
        }

    memberships = list(
        conn.execute(
            text(
                """
                SELECT r.rolname
                FROM pg_auth_members m
                JOIN pg_roles r ON r.oid = m.roleid
                JOIN pg_roles u ON u.oid = m.member
                WHERE u.rolname = :role_name
                ORDER BY r.rolname
                """
            ),
            {"role_name": role_name},
        )
        .scalars()
        .all()
    )

    attrs = dict(row)
    inherit_ok = (not bool(attrs["rolinherit"])) if require_noinherit else True
    is_restricted = (
        bool(attrs["rolcanlogin"])
        and not bool(attrs["rolsuper"])
        and not bool(attrs["rolbypassrls"])
        and not bool(attrs["rolcreatedb"])
        and not bool(attrs["rolcreaterole"])
        and not bool(attrs["rolreplication"])
        and inherit_ok
        and "neon_superuser" not in memberships
        and len(memberships) == 0
    )
    return {
        "present": True,
        "attributes": attrs,
        "memberships": memberships,
        "least_privilege_valid": is_restricted,
    }


def verify_schema_and_rls() -> dict[str, object]:
    """Verify Alembic head, least-privilege runtime role, and forced RLS tables."""
    settings = get_settings()
    db_url = settings.DATABASE_MIGRATION_URL or settings.DATABASE_URL
    runtime_role = make_url(settings.DATABASE_URL).username or "hk_app"
    engine = create_engine(db_url, future=True)

    with engine.connect() as conn:
        rev = conn.execute(
            text("SELECT version_num FROM alembic_version LIMIT 1")
        ).scalar_one_or_none()
        require_noinherit = runtime_role == "hk_staging_runtime" or settings.APP_ENV in (
            "staging",
            "production",
        )
        runtime_info = _inspect_role(conn, runtime_role, require_noinherit=require_noinherit)
        staging_info = (
            runtime_info
            if runtime_role == "hk_staging_runtime"
            else _inspect_role(conn, "hk_staging_runtime", require_noinherit=True)
        )
        hk_app_info = (
            runtime_info
            if runtime_role == "hk_app"
            else _inspect_role(conn, "hk_app", require_noinherit=False)
        )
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

    runtime_attrs = runtime_info["attributes"] or {}
    runtime_non_superuser = bool(
        runtime_info["present"]
        and not runtime_attrs.get("rolsuper")
        and not runtime_attrs.get("rolbypassrls")
    )

    if settings.APP_ENV == "staging" or runtime_role == "hk_staging_runtime":
        role_ok = bool(staging_info["present"] and staging_info["least_privilege_valid"])
    else:
        role_ok = bool(runtime_info["present"] and runtime_info["least_privilege_valid"])

    hk_app_attrs = hk_app_info["attributes"] or {}
    hk_app_non_superuser = bool(
        hk_app_info["present"]
        and not hk_app_attrs.get("rolsuper")
        and not hk_app_attrs.get("rolbypassrls")
    )

    return {
        "alembic_revision": rev,
        "runtime_role": runtime_role,
        "runtime_role_present": runtime_info["present"],
        "runtime_role_least_privilege": runtime_info["least_privilege_valid"],
        "runtime_role_attributes": runtime_info["attributes"],
        "runtime_role_memberships": runtime_info["memberships"],
        "hk_staging_runtime_present": staging_info["present"],
        "hk_staging_runtime_valid": staging_info["least_privilege_valid"],
        "hk_app_present": hk_app_info["present"],
        "hk_app_non_superuser": hk_app_non_superuser
        if hk_app_info["present"]
        else runtime_non_superuser,
        "rls_table_count": len(rls_tables),
        "unforced_rls_tables": non_forced,
        "status": "PASS" if (rev and role_ok and not non_forced) else "FAIL",
    }


if __name__ == "__main__":
    result = verify_schema_and_rls()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["status"] == "PASS" else 1)
