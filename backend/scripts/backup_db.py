"""Automated PostgreSQL logical backup verification utility (Phase 9 Reliability)."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def _redacted_target(db_url: str) -> str:
    parsed = urlparse(db_url)
    return f"{parsed.hostname}{parsed.path}"


def run_backup(output_dir: Path, prefer_pg_dump: bool = True) -> dict[str, object]:
    """Export a PostgreSQL backup using pg_dump (if installed) or JSON schema snapshot."""
    settings = get_settings()
    db_url = settings.DATABASE_MIGRATION_URL or settings.DATABASE_URL
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_target = _redacted_target(db_url)

    pg_dump_bin = shutil.which("pg_dump")
    if prefer_pg_dump and pg_dump_bin:
        clean_url = db_url.replace("postgresql+psycopg://", "postgresql://")
        out_path = output_dir / f"hk_chit_backup_{stamp}.dump"
        res = subprocess.run(
            [pg_dump_bin, "--format=custom", "--no-owner", "--file", str(out_path), clean_url],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and out_path.exists():
            digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
            return {
                "method": "pg_dump",
                "target": safe_target,
                "artifact": str(out_path),
                "bytes": out_path.stat().st_size,
                "sha256": digest,
            }

    # Portable SQLAlchemy metadata + row-count verification snapshot (never leaks credentials)
    engine = create_engine(db_url, future=True)
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        rev = conn.execute(
            text("SELECT version_num FROM alembic_version LIMIT 1")
        ).scalar_one_or_none()
        tables = (
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
                )
            )
            .scalars()
            .all()
        )
        for tbl in tables:
            cnt = conn.execute(text(f'SELECT COUNT(*) FROM "{tbl}"')).scalar_one()
            counts[tbl] = int(cnt)
    engine.dispose()

    snapshot = {
        "captured_at_utc": stamp,
        "target": safe_target,
        "alembic_revision": rev,
        "table_counts": counts,
    }
    out_path = output_dir / f"hk_chit_snapshot_{stamp}.json"
    raw = json.dumps(snapshot, indent=2).encode("utf-8")
    out_path.write_bytes(raw)
    return {
        "method": "metadata_snapshot",
        "target": safe_target,
        "artifact": str(out_path),
        "alembic_revision": rev,
        "table_count": len(tables),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="HK Chit Manager Backup Utility")
    parser.add_argument("--out", default="../backups", help="Directory to store backup artifact")
    args = parser.parse_args()
    summary = run_backup(Path(args.out))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    sys.exit(main() or 0)
