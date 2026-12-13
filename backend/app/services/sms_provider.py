"""SMS provider abstraction: development sink and production HTTPS webhook adapter."""

import json
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def _mask_mobile(mobile_number: str) -> str:
    if len(mobile_number) <= 4:
        return "****"
    stars = "*" * max(0, len(mobile_number) - 7)
    return f"{mobile_number[:3]}{stars}{mobile_number[-4:]}"


class SMSProvider(ABC):
    """Abstract interface for outbound SMS / OTP delivery."""

    @abstractmethod
    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> None:
        """Deliver an OTP to the given normalized mobile number."""


class DevLocalSMSProvider(SMSProvider):
    """Test/development-only local OTP sink.

    Never permitted in production. Captures randomly generated OTPs in memory
    (and optionally a gitignored local capture file) without fixed codes or auth bypasses.
    """

    def __init__(self, capture_file: str | None = None) -> None:
        self._lock = Lock()
        self._outbox: dict[str, str] = {}
        self._capture_path = Path(capture_file) if capture_file else None

    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> None:
        with self._lock:
            self._outbox[mobile_number] = otp_code
            if self._capture_path is not None:
                existing: dict[str, dict[str, str]] = {}
                if self._capture_path.exists():
                    try:
                        existing = json.loads(self._capture_path.read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, OSError):
                        existing = {}
                existing[mobile_number] = {
                    "otp": otp_code,
                    "purpose": purpose,
                    "sent_at": datetime.now(UTC).isoformat(),
                }
                self._capture_path.write_text(
                    json.dumps(existing, indent=2),
                    encoding="utf-8",
                )
        logger.info("otp_dispatched_dev_local", mobile_number=mobile_number, purpose=purpose)

    def get_last_otp(self, mobile_number: str) -> str | None:
        """Return the last OTP generated for a mobile number (tests only)."""
        with self._lock:
            return self._outbox.get(mobile_number)

    def clear(self) -> None:
        """Clear captured OTPs (tests only)."""
        with self._lock:
            self._outbox.clear()
            if self._capture_path is not None and self._capture_path.exists():
                self._capture_path.unlink(missing_ok=True)


class WebhookSMSProvider(SMSProvider):
    """Configurable HTTPS JSON webhook SMS provider for staging and production DLT gateways."""

    def __init__(
        self,
        *,
        webhook_url: str,
        auth_token: str,
        sender_id: str = "HKCHIT",
        dlt_template_id: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self.webhook_url = webhook_url
        self.auth_token = auth_token
        self.sender_id = sender_id
        self.dlt_template_id = dlt_template_id
        self.timeout_seconds = timeout_seconds

    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> None:
        payload = {
            "mobile_number": mobile_number,
            "purpose": purpose,
            "sender_id": self.sender_id,
            "template_id": self.dlt_template_id,
            "otp": otp_code,
            "message": (
                f"Your HK Chit Manager OTP for {purpose} is {otp_code}. Do not share this code."
            ),
        }
        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "Content-Type": "application/json",
        }
        try:
            resp = httpx.post(
                self.webhook_url,
                json=payload,
                headers=headers,
                timeout=self.timeout_seconds,
            )
            if resp.status_code >= 400:
                logger.error(
                    "otp_dispatch_webhook_failed",
                    mobile_masked=_mask_mobile(mobile_number),
                    purpose=purpose,
                    gateway_status=resp.status_code,
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "SMS_GATEWAY_ERROR",
                        "message": "Unable to dispatch OTP via SMS gateway.",
                    },
                )
            logger.info(
                "otp_dispatched_webhook",
                mobile_masked=_mask_mobile(mobile_number),
                purpose=purpose,
                gateway_status=resp.status_code,
            )
        except httpx.HTTPError as exc:
            logger.error(
                "otp_dispatch_webhook_exception",
                mobile_masked=_mask_mobile(mobile_number),
                purpose=purpose,
                error=type(exc).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "code": "SMS_GATEWAY_UNAVAILABLE",
                    "message": "SMS gateway unreachable. Please try again shortly.",
                },
            ) from exc


class StaticTestSMSProvider(SMSProvider):
    """Staging-only test OTP provider for allowlisted pilot testers.

    Does not transmit real SMS messages and never logs or persists plaintext OTPs.
    Strictly blocked in production at Settings validation and factory level.
    """

    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> None:
        logger.info(
            "otp_dispatched_staging_static_test",
            mobile_masked=_mask_mobile(mobile_number),
            purpose=purpose,
        )


class ProductionSMSProviderNotConfigured(SMSProvider):
    """Fail-closed placeholder when production runs without an external SMS gateway."""

    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> None:
        raise RuntimeError(
            "No production SMS provider configured. Configure SMS_PROVIDER=webhook or DLT gateway."
        )


_dev_provider_singleton: DevLocalSMSProvider | None = None


def get_sms_provider(settings: Settings) -> SMSProvider:
    """Resolve the configured SMS provider with strict production guardrails."""
    global _dev_provider_singleton
    provider = settings.effective_otp_provider

    if settings.APP_ENV == "production":
        if provider in ("dev_local", "static_test") or settings.STAGING_TEST_OTP_ENABLED:
            raise RuntimeError(
                "Development/Staging test OTP providers cannot be used in production."
            )
        if provider == "webhook":
            if not settings.SMS_WEBHOOK_URL or not settings.SMS_WEBHOOK_AUTH_TOKEN:
                raise RuntimeError(
                    "WebhookSMSProvider requires SMS_WEBHOOK_URL and SMS_WEBHOOK_AUTH_TOKEN."
                )
            return WebhookSMSProvider(
                webhook_url=settings.SMS_WEBHOOK_URL,
                auth_token=settings.SMS_WEBHOOK_AUTH_TOKEN,
                sender_id=settings.SMS_WEBHOOK_SENDER_ID,
                dlt_template_id=settings.SMS_DLT_TEMPLATE_ID,
                timeout_seconds=settings.SMS_WEBHOOK_TIMEOUT_SECONDS,
            )
        return ProductionSMSProviderNotConfigured()

    if provider == "static_test":
        if not settings.is_staging_static_otp_active:
            raise RuntimeError(
                "StaticTestSMSProvider is allowed only when APP_ENV='staging' and "
                "STAGING_TEST_OTP_ENABLED=true."
            )
        return StaticTestSMSProvider()

    if provider == "webhook":
        if not settings.SMS_WEBHOOK_URL or not settings.SMS_WEBHOOK_AUTH_TOKEN:
            raise RuntimeError(
                "WebhookSMSProvider requires SMS_WEBHOOK_URL and SMS_WEBHOOK_AUTH_TOKEN."
            )
        return WebhookSMSProvider(
            webhook_url=settings.SMS_WEBHOOK_URL,
            auth_token=settings.SMS_WEBHOOK_AUTH_TOKEN,
            sender_id=settings.SMS_WEBHOOK_SENDER_ID,
            dlt_template_id=settings.SMS_DLT_TEMPLATE_ID,
            timeout_seconds=settings.SMS_WEBHOOK_TIMEOUT_SECONDS,
        )

    if provider == "dev_local":
        if _dev_provider_singleton is None:
            _dev_provider_singleton = DevLocalSMSProvider(
                capture_file=settings.DEV_OTP_CAPTURE_FILE
            )
        return _dev_provider_singleton

    raise ValueError(f"Unsupported OTP/SMS provider: {provider}")


def reset_dev_sms_provider() -> None:
    """Reset the singleton dev SMS provider (used in test fixtures)."""
    global _dev_provider_singleton
    if _dev_provider_singleton is not None:
        _dev_provider_singleton.clear()
