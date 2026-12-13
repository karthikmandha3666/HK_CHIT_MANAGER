"""Cryptographic helpers, mobile number normalization, OTP and token hashing."""

import hashlib
import hmac
import re
import secrets

_INDIAN_MOBILE_10_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_mobile_number(raw: str) -> str:
    """Normalize Indian mobile input to canonical E.164 (+91XXXXXXXXXX)."""
    cleaned = re.sub(r"[\s\-()]+", "", raw.strip())
    if cleaned.startswith("+91"):
        digits = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        digits = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        digits = cleaned[1:]
    else:
        digits = cleaned

    if not _INDIAN_MOBILE_10_RE.match(digits):
        raise ValueError("Invalid Indian mobile number. Expected 10 digits starting with 6-9.")
    return f"+91{digits}"


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(mobile_number: str, challenge_id: str, otp_code: str, secret_key: str) -> str:
    """Compute keyed HMAC-SHA256 digest of an OTP scoped to mobile and challenge ID."""
    payload = f"{mobile_number}:{challenge_id}:{otp_code}".encode()
    return hmac.new(secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_otp_hash(
    mobile_number: str,
    challenge_id: str,
    otp_code: str,
    expected_hash: str,
    secret_key: str,
) -> bool:
    """Constant-time verification of an OTP code against its stored hash."""
    candidate = hash_otp(mobile_number, challenge_id, otp_code, secret_key)
    return hmac.compare_digest(candidate, expected_hash)


def generate_opaque_token(nbytes: int = 36) -> str:
    """Generate a high-entropy URL-safe opaque token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str, secret_key: str) -> str:
    """Compute keyed HMAC-SHA256 hash of a session or invitation token."""
    return hmac.new(
        secret_key.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
