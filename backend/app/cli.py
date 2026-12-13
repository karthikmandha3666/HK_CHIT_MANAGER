"""Development/admin CLI utilities (never exposes fixed OTPs or bypasses)."""

import argparse

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import normalize_mobile_number
from app.models.identity import User


def promote_super_admin(raw_mobile: str, full_name: str | None = None) -> None:
    """Create or promote a user as Platform Super Admin using migration/owner DB credentials."""
    settings = get_settings()
    mobile = normalize_mobile_number(raw_mobile)
    db_url = settings.DATABASE_MIGRATION_URL or settings.DATABASE_URL
    engine = create_engine(db_url, future=True)

    with Session(engine) as session:
        user = session.scalar(select(User).where(User.mobile_number == mobile))
        if user is None:
            user = User(
                mobile_number=mobile,
                full_name=full_name or "Platform Super Admin",
                is_platform_super_admin=True,
                is_active=True,
            )
            session.add(user)
        else:
            user.is_platform_super_admin = True
            if full_name and not user.full_name:
                user.full_name = full_name
        session.commit()
    engine.dispose()
    print(f"Platform Super Admin enabled for {mobile}")


def main() -> None:
    parser = argparse.ArgumentParser(description="HK Chit Manager CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    promote = sub.add_parser("promote-super-admin", help="Promote/create a Platform Super Admin")
    promote.add_argument("--mobile", required=True, help="Mobile number (10 digits or +91...)")
    promote.add_argument("--name", default=None, help="Optional display name")

    args = parser.parse_args()
    if args.command == "promote-super-admin":
        promote_super_admin(args.mobile, args.name)


if __name__ == "__main__":
    main()
