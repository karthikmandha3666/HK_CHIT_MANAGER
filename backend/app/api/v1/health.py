"""Health and database readiness probes with latency telemetry."""

import time

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Liveness probe."""
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
    }


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)) -> dict[str, object]:
    """Readiness probe verifying PostgreSQL connectivity and schema revision."""
    start = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        rev = db.execute(
            text("SELECT version_num FROM alembic_version LIMIT 1")
        ).scalar_one_or_none()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "DATABASE_UNAVAILABLE", "message": "Database readiness check failed."},
        ) from exc
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "status": "ready",
        "database": "ok",
        "alembic_revision": rev,
        "db_latency_ms": latency_ms,
    }
