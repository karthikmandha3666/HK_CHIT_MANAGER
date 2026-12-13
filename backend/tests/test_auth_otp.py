"""Authentication, OTP security, rate limiting, and session lifecycle tests."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app.core.config import Settings
from tests.conftest import login_via_otp


def test_first_admin_registration_and_existing_user_login(client, sms_spy):
    # First-time mobile login creates the global user
    first = login_via_otp(client, sms_spy, "9876500001", full_name="Asha Rao")
    assert first["user"]["mobile_number"] == "+919876500001"
    assert first["user"]["full_name"] == "Asha Rao"
    assert first["user"]["is_platform_super_admin"] is False
    assert first["memberships"] == []
    token1 = first["access_token"]

    # Logout revokes session
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert logout_resp.status_code == 204

    me_after_logout = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert me_after_logout.status_code == 401

    # Existing user logs in again using +91 format -> same user ID
    second = login_via_otp(client, sms_spy, "+919876500001")
    assert second["user"]["id"] == first["user"]["id"]
    assert second["access_token"] != token1


def test_invalid_otp_and_attempt_lockout(client, sms_spy):
    req = client.post("/api/v1/auth/otp/request", json={"mobile_number": "9876500002"})
    assert req.status_code == 200
    real_otp = sms_spy.get_last_otp("+919876500002")
    wrong_otp = "000000" if real_otp != "000000" else "111111"

    # OTP_MAX_ATTEMPTS is configured to 3 in conftest
    for _ in range(3):
        bad = client.post(
            "/api/v1/auth/otp/verify",
            json={"mobile_number": "9876500002", "otp_code": wrong_otp},
        )
        assert bad.status_code == 401
        assert bad.json()["detail"]["code"] == "INVALID_OTP"

    # 4th attempt even with real OTP is locked out
    locked = client.post(
        "/api/v1/auth/otp/verify",
        json={"mobile_number": "9876500002", "otp_code": real_otp},
    )
    assert locked.status_code == 429
    assert locked.json()["detail"]["code"] == "OTP_MAX_ATTEMPTS_EXCEEDED"


def test_expired_otp_rejected(client, sms_spy, migration_engine):
    req = client.post("/api/v1/auth/otp/request", json={"mobile_number": "9876500003"})
    assert req.status_code == 200
    challenge_id = req.json()["challenge_id"]
    real_otp = sms_spy.get_last_otp("+919876500003")

    past = datetime.now(UTC) - timedelta(minutes=10)
    with migration_engine.begin() as conn:
        conn.execute(
            text("UPDATE otp_challenges SET expires_at = :exp WHERE id = :cid"),
            {"exp": past, "cid": challenge_id},
        )

    resp = client.post(
        "/api/v1/auth/otp/verify",
        json={"mobile_number": "9876500003", "otp_code": real_otp},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "OTP_EXPIRED"


def test_otp_rate_limiting(client):
    mobile = "9876500004"
    for _ in range(3):
        resp = client.post("/api/v1/auth/otp/request", json={"mobile_number": mobile})
        assert resp.status_code == 200

    blocked = client.post("/api/v1/auth/otp/request", json={"mobile_number": mobile})
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "OTP_RATE_LIMITED"


def test_expired_session_rejected(client, sms_spy, migration_engine):
    session_data = login_via_otp(client, sms_spy, "9876500005")
    token = session_data["access_token"]
    user_id = session_data["user"]["id"]

    past = datetime.now(UTC) - timedelta(minutes=1)
    with migration_engine.begin() as conn:
        conn.execute(
            text("UPDATE user_sessions SET expires_at = :exp WHERE user_id = :uid"),
            {"exp": past, "uid": user_id},
        )

    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "SESSION_INVALID_OR_EXPIRED"


def test_production_forbids_dev_otp_provider():
    with pytest.raises(ValidationError, match="dev_local"):
        Settings(
            APP_ENV="production",
            SMS_PROVIDER="dev_local",
            SESSION_SECRET_KEY="A" * 40,
        )
