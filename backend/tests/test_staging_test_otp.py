"""Tests for Staging Test OTP configuration, allowlist, security controls, and prod guards."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app, reset_ip_rate_limiter


def _build_staging_client(
    app_engine,
    tmp_path,
    *,
    allowed_mobiles: str = "9876501001,9876501002",
    test_otp: str = "482916",
    cooldown_seconds: int = 0,
    rate_limit_requests: int = 3,
    random_otp: bool | None = False,
    allow_any_mobile: bool | None = False,
):
    TestingSessionLocal = sessionmaker(
        bind=app_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    reset_ip_rate_limiter()
    stg_settings = Settings(
        APP_ENV="staging",
        OTP_PROVIDER="static_test",
        STAGING_TEST_OTP_ENABLED=True,
        STAGING_TEST_OTP=test_otp,
        STAGING_TEST_ALLOWED_MOBILES=allowed_mobiles,
        STAGING_TEST_RANDOM_OTP=random_otp,
        STAGING_TEST_ALLOW_ANY_MOBILE=allow_any_mobile,
        OTP_TTL_SECONDS=300,
        OTP_MAX_ATTEMPTS=3,
        OTP_RATE_LIMIT_REQUESTS=rate_limit_requests,
        OTP_RATE_LIMIT_WINDOW_SECONDS=300,
        OTP_RESEND_COOLDOWN_SECONDS=cooldown_seconds,
        SESSION_SECRET_KEY="S" * 40,
        DEV_OTP_CAPTURE_FILE=None,
        PAYMENT_PROOF_STORAGE_DIR=str(tmp_path / "proofs"),
        CORS_ORIGINS="https://staging.example.in",
    )
    app = create_app(stg_settings)
    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app)


def test_approved_staging_tester_otp_flow_hashes_otp_and_prevents_reuse(
    app_engine, migration_engine, tmp_path, capsys
) -> None:
    with _build_staging_client(app_engine, tmp_path) as c:
        # 1. Approved tester requests OTP
        req = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501001"})
        assert req.status_code == 200, req.text
        body = req.json()
        assert body["mobile_number"] == "+919876501001"
        assert body["expires_in_seconds"] == 300
        assert body["staging_test_mode"] is True
        assert body["staging_test_otp"] == "482916"
        assert body["message"] == "STAGING TEST MODE — SMS delivery is disabled."

        # Must never log raw OTP or persist plaintext OTP in DB
        captured = capsys.readouterr()
        assert "482916" not in captured.out
        assert "482916" not in captured.err

        with migration_engine.begin() as conn:
            stored_hash = conn.execute(
                text("SELECT otp_hash FROM otp_challenges WHERE id = :cid"),
                {"cid": body["challenge_id"]},
            ).scalar_one()
        assert stored_hash != "482916"
        assert len(stored_hash) == 64

        # 2. Correct test OTP authenticates cleanly
        ver = c.post(
            "/api/v1/auth/otp/verify",
            json={
                "mobile_number": "9876501001",
                "otp_code": "482916",
                "full_name": "Staging Pilot Admin",
            },
        )
        assert ver.status_code == 200, ver.text
        assert ver.json()["access_token"]
        assert ver.json()["user"]["mobile_number"] == "+919876501001"

        # 5. Reused OTP is rejected (single-use)
        reused = c.post(
            "/api/v1/auth/otp/verify",
            json={"mobile_number": "9876501001", "otp_code": "482916"},
        )
        assert reused.status_code == 401
        assert reused.json()["detail"]["code"] == "INVALID_OR_EXPIRED_OTP"


def test_staging_otp_incorrect_expired_rate_limit_and_unapproved_number(
    app_engine, migration_engine, tmp_path
) -> None:
    with _build_staging_client(app_engine, tmp_path, cooldown_seconds=0) as c:
        # 7. Unapproved number cannot request or display staging test OTP
        unapproved = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876599999"})
        assert unapproved.status_code == 403
        assert unapproved.json()["detail"]["code"] == "STAGING_MOBILE_NOT_ALLOWLISTED"
        assert "482916" not in unapproved.text

        # 3. Incorrect OTP rejected and locked out after max attempts
        req = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501001"})
        assert req.status_code == 200
        for _ in range(3):
            bad = c.post(
                "/api/v1/auth/otp/verify",
                json={"mobile_number": "9876501001", "otp_code": "111111"},
            )
            assert bad.status_code == 401
            assert bad.json()["detail"]["code"] == "INVALID_OTP"
        locked = c.post(
            "/api/v1/auth/otp/verify",
            json={"mobile_number": "9876501001", "otp_code": "482916"},
        )
        assert locked.status_code == 429
        assert locked.json()["detail"]["code"] == "OTP_MAX_ATTEMPTS_EXCEEDED"

        # 4. Expired OTP rejected
        req2 = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501002"})
        assert req2.status_code == 200
        cid2 = req2.json()["challenge_id"]
        with migration_engine.begin() as conn:
            conn.execute(
                text("UPDATE otp_challenges SET expires_at = :exp WHERE id = :cid"),
                {"exp": datetime.now(UTC) - timedelta(minutes=6), "cid": cid2},
            )
        expired = c.post(
            "/api/v1/auth/otp/verify",
            json={"mobile_number": "9876501002", "otp_code": "482916"},
        )
        assert expired.status_code == 401
        assert expired.json()["detail"]["code"] == "OTP_EXPIRED"

        # 6. Rate limiting triggers 429 after max requests
        assert (
            c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501002"}).status_code
            == 200
        )
        assert (
            c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501002"}).status_code
            == 200
        )
        blocked = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501002"})
        assert blocked.status_code == 429
        assert blocked.json()["detail"]["code"] == "OTP_RATE_LIMITED"


def test_staging_resend_cooldown_enforced(app_engine, tmp_path) -> None:
    with _build_staging_client(app_engine, tmp_path, cooldown_seconds=30) as c:
        first = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501001"})
        assert first.status_code == 200
        second = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501001"})
        assert second.status_code == 429
        assert second.json()["detail"]["code"] == "OTP_RESEND_COOLDOWN"


def test_production_forbids_static_test_and_never_returns_test_otp(
    app_engine, tmp_path, monkeypatch
) -> None:
    # 8. Production startup validation rejects static_test, STAGING_TEST_OTP_ENABLED, and dev_local
    with pytest.raises(ValidationError, match="static_test"):
        Settings(
            APP_ENV="production",
            OTP_PROVIDER="static_test",
            STAGING_TEST_OTP_ENABLED=False,
            STAGING_TEST_OTP="482916",
            SESSION_SECRET_KEY="P" * 40,
            CORS_ORIGINS="https://app.example.in",
        )

    with pytest.raises(ValidationError, match="STAGING_TEST_OTP_ENABLED"):
        Settings(
            APP_ENV="production",
            SMS_PROVIDER="webhook",
            SMS_WEBHOOK_URL="https://sms.example.in/otp",
            SMS_WEBHOOK_AUTH_TOKEN="prod-token-1234",
            STAGING_TEST_OTP_ENABLED=True,
            SESSION_SECRET_KEY="P" * 40,
            CORS_ORIGINS="https://app.example.in",
        )

    # Non-staging environments reject static_test too
    with pytest.raises(ValidationError, match="staging"):
        Settings(
            APP_ENV="development",
            OTP_PROVIDER="static_test",
            STAGING_TEST_OTP_ENABLED=True,
            STAGING_TEST_OTP="482916",
        )

    # Backend application startup rejects production + static_test via get_settings()
    from app.core.config import get_settings

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("OTP_PROVIDER", "static_test")
    monkeypatch.setenv("STAGING_TEST_OTP_ENABLED", "true")
    monkeypatch.setenv("STAGING_TEST_OTP", "482916")
    monkeypatch.setenv("SESSION_SECRET_KEY", "P" * 40)
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.in")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValidationError):
            create_app()
    finally:
        monkeypatch.delenv("APP_ENV", raising=False)
        monkeypatch.delenv("OTP_PROVIDER", raising=False)
        monkeypatch.delenv("STAGING_TEST_OTP_ENABLED", raising=False)
        monkeypatch.delenv("STAGING_TEST_OTP", raising=False)
        monkeypatch.delenv("SESSION_SECRET_KEY", raising=False)
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
        get_settings.cache_clear()

    # 9. Production app never exposes staging_test_otp in API response
    TestingSessionLocal = sessionmaker(
        bind=app_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, *, json, headers, timeout: httpx.Response(
            202, request=httpx.Request("POST", url)
        ),
    )
    prod_settings = Settings(
        APP_ENV="production",
        SMS_PROVIDER="webhook",
        OTP_PROVIDER="webhook",
        SMS_WEBHOOK_URL="https://sms.example.in/otp",
        SMS_WEBHOOK_AUTH_TOKEN="prod-token-1234",
        STAGING_TEST_OTP_ENABLED=False,
        STAGING_TEST_OTP="482916",
        STAGING_TEST_ALLOWED_MOBILES="9876501001",
        SESSION_SECRET_KEY="P" * 40,
        CORS_ORIGINS="https://app.example.in",
        PAYMENT_PROOF_STORAGE_DIR=str(tmp_path / "proofs"),
    )
    prod_app = create_app(prod_settings)
    prod_app.dependency_overrides[get_db] = _override_get_db
    reset_ip_rate_limiter()
    with TestClient(prod_app) as prod_client:
        resp = prod_client.post("/api/v1/auth/otp/request", json={"mobile_number": "9876501001"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["staging_test_mode"] is False
        assert body["staging_test_otp"] is None
        assert "482916" not in resp.text


def test_neon_postgres_url_driver_normalization() -> None:
    s = Settings(
        DATABASE_URL="postgresql://user:pass@ep-test.ap-southeast-1.aws.neon.tech/db?sslmode=require",
        DATABASE_MIGRATION_URL="postgres://owner:pass@ep-test.aws.neon.tech/db?sslmode=require",
    )
    assert s.DATABASE_URL.startswith("postgresql+psycopg://")
    assert s.DATABASE_MIGRATION_URL is not None
    assert s.DATABASE_MIGRATION_URL.startswith("postgresql+psycopg://")


def test_restore_verify_validates_hk_staging_runtime_strictly(migration_engine) -> None:
    from scripts.restore_verify import _inspect_role

    with migration_engine.connect() as conn:
        # Non-existent hk_staging_runtime in test DB reports invalid/absent cleanly
        absent = _inspect_role(conn, "hk_staging_runtime", require_noinherit=True)
        assert absent["present"] is False
        assert absent["least_privilege_valid"] is False

        # Test migration owner (neondb_owner) must be rejected by strict least-privilege check
        owner = _inspect_role(conn, "neondb_owner", require_noinherit=True)
        assert owner["present"] is True
        assert owner["least_privilege_valid"] is False

        # Legacy test hk_app without neon_superuser passes when require_noinherit=False,
        # while strict NOINHERIT catches rolinherit=True
        hk_app_legacy = _inspect_role(conn, "hk_app", require_noinherit=False)
        assert hk_app_legacy["present"] is True
        assert hk_app_legacy["least_privilege_valid"] is True
        hk_app_strict = _inspect_role(conn, "hk_app", require_noinherit=True)
        assert hk_app_strict["least_privilege_valid"] is False


def test_staging_random_otp_any_mobile_and_auto_approve_in_staging(app_engine, tmp_path) -> None:
    TestingSessionLocal = sessionmaker(
        bind=app_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    reset_ip_rate_limiter()
    stg_settings = Settings(
        APP_ENV="staging",
        OTP_PROVIDER="static_test",
        STAGING_TEST_OTP_ENABLED=True,
        STAGING_TEST_OTP=None,
        STAGING_TEST_ALLOWED_MOBILES="",
        STAGING_TEST_RANDOM_OTP=True,
        STAGING_TEST_ALLOW_ANY_MOBILE=True,
        AUTO_APPROVE_ORGS_IN_STAGING=True,
        OTP_TTL_SECONDS=300,
        OTP_MAX_ATTEMPTS=3,
        OTP_RATE_LIMIT_REQUESTS=5,
        OTP_RATE_LIMIT_WINDOW_SECONDS=300,
        OTP_RESEND_COOLDOWN_SECONDS=0,
        SESSION_SECRET_KEY="R" * 40,
        DEV_OTP_CAPTURE_FILE=None,
        PAYMENT_PROOF_STORAGE_DIR=str(tmp_path / "proofs"),
        CORS_ORIGINS="https://staging.example.in",
    )
    app = create_app(stg_settings)
    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as c:
        req1 = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876543210"})
        assert req1.status_code == 200, req1.text
        otp1 = req1.json()["staging_test_otp"]
        assert req1.json()["staging_test_mode"] is True
        assert otp1 and len(otp1) == 6 and otp1.isdigit()

        req2 = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876543210"})
        assert req2.status_code == 200, req2.text
        otp2 = req2.json()["staging_test_otp"]
        assert otp2 and len(otp2) == 6 and otp2.isdigit()

        # Wrong code fails; latest generated random code authenticates cleanly
        wrong_otp = "000000" if otp2 != "000000" else "111111"
        bad_ver = c.post(
            "/api/v1/auth/otp/verify",
            json={"mobile_number": "9876543210", "otp_code": wrong_otp},
        )
        assert bad_ver.status_code == 401

        ver = c.post(
            "/api/v1/auth/otp/verify",
            json={
                "mobile_number": "9876543210",
                "otp_code": otp2,
                "full_name": "Open Pilot Admin",
            },
        )
        assert ver.status_code == 200, ver.text
        token = ver.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Register company -> ACTIVE immediately without Super Admin approval
        reg = c.post(
            "/api/v1/organisations/register",
            headers=headers,
            json={
                "name": "Instant Staging Chits",
                "legal_name": "Instant Staging Chits Pvt Ltd",
                "registration_number": "REG-STG-AUTO-1",
                "pan_or_tax_id": "AABCI1234K",
                "contact_email": "pilot@example.in",
                "contact_phone": "9876543210",
                "address_line1": "101 Pilot Road",
                "city": "Hyderabad",
                "state": "Telangana",
                "pincode": "500001",
                "head_office_branch_name": "Main Branch",
                "head_office_branch_code": "HO",
            },
        )
        assert reg.status_code == 201, reg.text
        org = reg.json()
        assert org["status"] == "ACTIVE"

        dash = c.get(
            "/api/v1/company/dashboard",
            headers={**headers, "X-Company-ID": org["id"]},
        )
        assert dash.status_code == 200, dash.text


def test_production_and_non_staging_reject_random_otp_and_auto_approve_flags() -> None:
    base_prod = {
        "APP_ENV": "production",
        "SMS_PROVIDER": "webhook",
        "SMS_WEBHOOK_URL": "https://sms.example.in/otp",
        "SMS_WEBHOOK_AUTH_TOKEN": "prod-token-1234",
        "SESSION_SECRET_KEY": "P" * 40,
        "CORS_ORIGINS": "https://app.example.in",
    }
    for bad_flag in (
        {"STAGING_TEST_RANDOM_OTP": True},
        {"STAGING_TEST_ALLOW_ANY_MOBILE": True},
        {"AUTO_APPROVE_ORGS_IN_STAGING": True},
    ):
        with pytest.raises(ValidationError):
            Settings(**base_prod, **bad_flag)

    with pytest.raises(ValidationError):
        Settings(APP_ENV="development", AUTO_APPROVE_ORGS_IN_STAGING=True)


def test_staging_defaults_enable_random_otp_and_any_mobile_automatically(
    app_engine, tmp_path
) -> None:
    TestingSessionLocal = sessionmaker(
        bind=app_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    reset_ip_rate_limiter()
    default_stg = Settings(
        APP_ENV="staging",
        OTP_PROVIDER="static_test",
        STAGING_TEST_OTP_ENABLED=True,
        OTP_RESEND_COOLDOWN_SECONDS=0,
        SESSION_SECRET_KEY="D" * 40,
        PAYMENT_PROOF_STORAGE_DIR=str(tmp_path / "proofs"),
        CORS_ORIGINS="https://staging.example.in",
    )
    assert default_stg.is_staging_random_otp_enabled is True
    assert default_stg.is_staging_allow_any_mobile_enabled is True
    assert default_stg.is_staging_static_otp_active is True

    app = create_app(default_stg)
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        req = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9123456789"})
        assert req.status_code == 200, req.text
        body = req.json()
        assert body["staging_test_mode"] is True
        assert body["staging_test_otp"] and len(body["staging_test_otp"]) == 6

        ver = c.post(
            "/api/v1/auth/otp/verify",
            json={"mobile_number": "9123456789", "otp_code": body["staging_test_otp"]},
        )
        assert ver.status_code == 200, ver.text
