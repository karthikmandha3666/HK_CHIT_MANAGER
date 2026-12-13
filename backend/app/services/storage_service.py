"""Private access-controlled file storage for payment proof uploads."""

import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, status

from app.core.config import Settings

ALLOWED_PROOF_TYPES: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def _detect_magic_mime(raw: bytes) -> str | None:
    """Detect actual file content type strictly from magic bytes."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def _resolve_storage_root(settings: Settings) -> Path:
    root = Path(settings.PAYMENT_PROOF_STORAGE_DIR)
    if not root.is_absolute():
        root = Path.cwd() / root
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def validate_proof_upload(
    raw: bytes,
    *,
    declared_content_type: str | None,
    original_filename: str | None,
    max_bytes: int,
) -> tuple[str, str, str]:
    """Validate non-empty size, magic bytes, and filename; return (safe_name, mime, ext)."""
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded payment proof file is empty.",
        )
    if len(raw) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Payment proof file exceeds maximum size limit of {limit_mb} MB.",
        )

    detected_mime = _detect_magic_mime(raw)
    if detected_mime is None or detected_mime not in ALLOWED_PROOF_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported proof file format. Allowed: PNG, JPEG, WEBP, PDF.",
        )

    if declared_content_type:
        norm_declared = declared_content_type.split(";")[0].strip().lower()
        if norm_declared == "image/jpg":
            norm_declared = "image/jpeg"
        if norm_declared not in ALLOWED_PROOF_TYPES or norm_declared != detected_mime:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Uploaded proof content type does not match actual file signature.",
            )

    safe_name = Path(original_filename or f"proof{ALLOWED_PROOF_TYPES[detected_mime]}").name
    if not safe_name:
        safe_name = f"proof{ALLOWED_PROOF_TYPES[detected_mime]}"
    return safe_name[:255], detected_mime, ALLOWED_PROOF_TYPES[detected_mime]


def save_private_proof(
    settings: Settings,
    *,
    organisation_id: uuid.UUID,
    raw: bytes,
    ext: str,
) -> tuple[str, str]:
    """Write validated proof bytes privately; return (storage_key, sha256)."""
    root = _resolve_storage_root(settings)
    org_dir = (root / str(organisation_id)).resolve()
    if root not in org_dir.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid proof storage path.",
        )
    org_dir.mkdir(parents=True, exist_ok=True)
    file_token = f"{uuid.uuid4().hex}{ext}"
    dest = (org_dir / file_token).resolve()
    if org_dir not in dest.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid proof file destination.",
        )
    dest.write_bytes(raw)
    sha256_hex = hashlib.sha256(raw).hexdigest()
    storage_key = f"{organisation_id}/{file_token}"
    return storage_key, sha256_hex


def read_private_proof(settings: Settings, storage_key: str) -> bytes:
    """Safely read private proof bytes by storage_key, blocking any path traversal."""
    root = _resolve_storage_root(settings)
    target = (root / storage_key).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment proof file not found in private storage.",
        )
    return target.read_bytes()


def delete_private_proof(settings: Settings, storage_key: str) -> None:
    """Best-effort cleanup if a transaction rolls back after writing proof bytes."""
    root = _resolve_storage_root(settings)
    target = (root / storage_key).resolve()
    if root in target.parents and target.is_file():
        target.unlink(missing_ok=True)
