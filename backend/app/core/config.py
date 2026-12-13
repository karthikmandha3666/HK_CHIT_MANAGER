"""Environment-based application settings with production safety checks."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.security import normalize_mobile_number

_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_ENV: Literal["development", "staging", "test", "production"] = "development"
    APP_NAME: str = "HK Chit Manager"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = (
        "postgresql+psycopg://hk_app:change-me-local-dev@127.0.0.1:5432/hk_chit_manager"
    )
    DATABASE_MIGRATION_URL: str | None = None

    SESSION_SECRET_KEY: str = "dev-only-insecure-secret-key-replace-in-env-32bytes"
    SESSION_TTL_MINUTES: int = 720
    OTP_TTL_SECONDS: int = 300
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RATE_LIMIT_REQUESTS: int = 3
    OTP_RATE_LIMIT_WINDOW_SECONDS: int = 300
    OTP_RESEND_COOLDOWN_SECONDS: int = 0

    SMS_PROVIDER: str = "dev_local"
    OTP_PROVIDER: str | None = None
    DEV_OTP_CAPTURE_FILE: str | None = ".dev_otp_outbox.json"
    STAGING_TEST_OTP_ENABLED: bool = False
    STAGING_TEST_OTP: str | None = None
    STAGING_TEST_ALLOWED_MOBILES: str = ""
    STAGING_TEST_RANDOM_OTP: bool | None = None
    STAGING_TEST_ALLOW_ANY_MOBILE: bool | None = None
    AUTO_APPROVE_ORGS_IN_STAGING: bool = False
    SMS_WEBHOOK_URL: str | None = None
    SMS_WEBHOOK_AUTH_TOKEN: str | None = None
    SMS_WEBHOOK_TIMEOUT_SECONDS: float = 10.0
    SMS_WEBHOOK_SENDER_ID: str = "HKCHIT"
    SMS_DLT_TEMPLATE_ID: str | None = None

    AUTH_IP_RATE_LIMIT_REQUESTS: int = 30
    AUTH_IP_RATE_LIMIT_WINDOW_SECONDS: int = 60
    EXPOSE_API_DOCS_IN_PROD: bool = False
    SLOW_REQUEST_WARN_MS: float = 1500.0
    SENTRY_DSN: str | None = None

    PAYMENT_PROOF_STORAGE_DIR: str = ".storage/payment_proofs"
    MAX_PROOF_UPLOAD_BYTES: int = 5 * 1024 * 1024

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @field_validator("DATABASE_URL", "DATABASE_MIGRATION_URL", mode="before")
    @classmethod
    def normalize_postgres_driver(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            trimmed = v.strip()
            if trimmed.startswith("postgres://"):
                return "postgresql+psycopg://" + trimmed[len("postgres://") :]
            if trimmed.startswith("postgresql://"):
                return "postgresql+psycopg://" + trimmed[len("postgresql://") :]
        return v

    @field_validator("SESSION_SECRET_KEY")
    @classmethod
    def validate_secret_length(cls, v: str) -> str:
        if len(v.strip()) < 32:
            raise ValueError("SESSION_SECRET_KEY must be at least 32 characters.")
        return v

    @model_validator(mode="after")
    def enforce_production_guards(self) -> "Settings":
        provider = self.effective_otp_provider

        if self.APP_ENV == "production":
            if (
                self.STAGING_TEST_OTP_ENABLED
                or self.STAGING_TEST_RANDOM_OTP
                or self.STAGING_TEST_ALLOW_ANY_MOBILE
            ):
                raise ValueError(
                    "STAGING_TEST_OTP_ENABLED and staging test OTP flags must be false "
                    "in production."
                )
            if self.AUTO_APPROVE_ORGS_IN_STAGING:
                raise ValueError("AUTO_APPROVE_ORGS_IN_STAGING must be false in production.")
            if provider in ("dev_local", "static_test") or self.SMS_PROVIDER in (
                "dev_local",
                "static_test",
            ):
                raise ValueError(
                    "Test OTP providers ('dev_local', 'static_test') are strictly forbidden "
                    "in production."
                )
            if provider == "webhook":
                if not self.SMS_WEBHOOK_URL or not self.SMS_WEBHOOK_URL.startswith("https://"):
                    raise ValueError(
                        "SMS_WEBHOOK_URL must use https:// for webhook provider in production."
                    )
                if not self.SMS_WEBHOOK_AUTH_TOKEN or len(self.SMS_WEBHOOK_AUTH_TOKEN.strip()) < 8:
                    raise ValueError(
                        "SMS_WEBHOOK_AUTH_TOKEN is required for webhook provider in production."
                    )
            lowered_key = self.SESSION_SECRET_KEY.lower()
            if (
                "dev-only" in lowered_key
                or "replace-with" in lowered_key
                or "test-only" in lowered_key
            ):
                raise ValueError(
                    "Default placeholder SESSION_SECRET_KEY is forbidden in production."
                )
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origin '*' is forbidden in production.")
            # Never write OTP capture files or keep static OTPs active in production.
            self.DEV_OTP_CAPTURE_FILE = None
            return self

        if (
            provider == "static_test"
            or self.STAGING_TEST_OTP_ENABLED
            or self.STAGING_TEST_RANDOM_OTP is True
            or self.STAGING_TEST_ALLOW_ANY_MOBILE is True
            or self.AUTO_APPROVE_ORGS_IN_STAGING
        ):
            if self.APP_ENV != "staging":
                raise ValueError(
                    "Staging test OTP and staging auto-approve flags are permitted "
                    "only when APP_ENV='staging'."
                )
            if (
                provider == "static_test"
                or self.STAGING_TEST_OTP_ENABLED
                or self.STAGING_TEST_RANDOM_OTP is True
                or self.STAGING_TEST_ALLOW_ANY_MOBILE is True
            ) and not (provider == "static_test" and self.STAGING_TEST_OTP_ENABLED):
                raise ValueError(
                    "Staging test OTP requires both OTP_PROVIDER='static_test' and "
                    "STAGING_TEST_OTP_ENABLED=true."
                )
            if (
                provider == "static_test"
                and not self.is_staging_random_otp_enabled
                and (not self.STAGING_TEST_OTP or not re.fullmatch(r"\d{6}", self.STAGING_TEST_OTP))
            ):
                raise ValueError(
                    "STAGING_TEST_OTP must be configured as an exact 6-digit numeric code "
                    "unless STAGING_TEST_RANDOM_OTP=true."
                )
            # Validate all allowlisted numbers cleanly at startup
            _ = self.staging_allowed_mobile_set
            self.DEV_OTP_CAPTURE_FILE = None

        return self

    @property
    def effective_otp_provider(self) -> str:
        return (self.OTP_PROVIDER or self.SMS_PROVIDER).strip().lower()

    @property
    def is_staging_random_otp_enabled(self) -> bool:
        if self.APP_ENV != "staging":
            return False
        if self.STAGING_TEST_RANDOM_OTP is not None:
            return self.STAGING_TEST_RANDOM_OTP
        return self.STAGING_TEST_OTP_ENABLED and self.effective_otp_provider == "static_test"

    @property
    def is_staging_allow_any_mobile_enabled(self) -> bool:
        if self.APP_ENV != "staging":
            return False
        if self.STAGING_TEST_ALLOW_ANY_MOBILE is not None:
            return self.STAGING_TEST_ALLOW_ANY_MOBILE
        return self.STAGING_TEST_OTP_ENABLED and self.effective_otp_provider == "static_test"

    @property
    def is_staging_static_otp_active(self) -> bool:
        return (
            self.APP_ENV == "staging"
            and self.STAGING_TEST_OTP_ENABLED
            and self.effective_otp_provider == "static_test"
            and (self.is_staging_random_otp_enabled or bool(self.STAGING_TEST_OTP))
        )

    @property
    def staging_allowed_mobile_set(self) -> set[str]:
        allowed: set[str] = set()
        for raw in self.STAGING_TEST_ALLOWED_MOBILES.split(","):
            item = raw.strip()
            if item:
                allowed.add(normalize_mobile_number(item))
        return allowed

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
