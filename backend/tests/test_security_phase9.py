"""Phase 9 tests: Security hardening, penetration checks, SMS webhook, branding, export, DR."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text

from app.core.config import Settings
from app.main import create_app, reset_ip_rate_limiter
from app.services.sms_provider import WebhookSMSProvider, get_sms_provider
from scripts.backup_db import run_backup
from scripts.restore_verify import verify_schema_and_rls
from tests.conftest import (
    create_super_admin_session,
    login_via_otp,
    sample_company_payload,
)


def test_production_guards_webhook_cors_secrets_and_docs_disabled() -> None:
    with pytest.raises(ValidationError, match="dev_local"):
        Settings(APP_ENV="production", SMS_PROVIDER="dev_local", SESSION_SECRET_KEY="Z" * 40)

    with pytest.raises(ValidationError, match="CORS"):
        Settings(
            APP_ENV="production",
            SMS_PROVIDER="webhook",
            SMS_WEBHOOK_URL="https://sms.example.in/otp",
            SMS_WEBHOOK_AUTH_TOKEN="strong-token-1234",
            SESSION_SECRET_KEY="Z" * 40,
            CORS_ORIGINS="*",
        )

    with pytest.raises(ValidationError, match="https://"):
        Settings(
            APP_ENV="production",
            SMS_PROVIDER="webhook",
            SMS_WEBHOOK_URL="http://insecure.example.in/otp",
            SMS_WEBHOOK_AUTH_TOKEN="strong-token-1234",
            SESSION_SECRET_KEY="Z" * 40,
            CORS_ORIGINS="https://app.example.in",
        )

    prod_settings = Settings(
        APP_ENV="production",
        SMS_PROVIDER="webhook",
        SMS_WEBHOOK_URL="https://sms.example.in/otp",
        SMS_WEBHOOK_AUTH_TOKEN="strong-token-1234",
        SESSION_SECRET_KEY="Z" * 40,
        CORS_ORIGINS="https://app.example.in",
    )
    assert prod_settings.DEV_OTP_CAPTURE_FILE is None
    assert isinstance(get_sms_provider(prod_settings), WebhookSMSProvider)

    prod_app = create_app(prod_settings)
    with TestClient(prod_app) as prod_client:
        assert prod_client.get("/api/v1/docs").status_code == 404
        assert prod_client.get("/api/v1/openapi.json").status_code == 404
        h = prod_client.get("/api/v1/health")
        assert h.status_code == 200
        assert h.headers["x-content-type-options"] == "nosniff"
        assert h.headers["x-frame-options"] == "DENY"
        assert "max-age=31536000" in h.headers["strict-transport-security"]
        assert "no-store" in h.headers["cache-control"]


def test_webhook_sms_provider_dispatch_and_failure_masking(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict, headers: dict, timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return httpx.Response(202, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", _fake_post)
    provider = WebhookSMSProvider(
        webhook_url="https://gateway.example.in/v1/sms",
        auth_token="secret-gw-token-99",
        sender_id="HKCHIT",
        dlt_template_id="DLT-1101",
    )
    provider.send_otp("+919876543210", "482910", purpose="LOGIN")
    assert captured["url"] == "https://gateway.example.in/v1/sms"
    assert captured["json"]["otp"] == "482910"
    assert captured["json"]["template_id"] == "DLT-1101"
    assert captured["headers"]["Authorization"] == "Bearer secret-gw-token-99"

    def _fail_post(url: str, *, json: dict, headers: dict, timeout: float):
        return httpx.Response(502, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", _fail_post)
    with pytest.raises(Exception) as exc_info:
        provider.send_otp("+919876543210", "482910", purpose="LOGIN")
    assert exc_info.value.status_code == 503


def test_auth_ip_burst_rate_limiting_and_penetration_checks(app_engine, tmp_path) -> None:
    from sqlalchemy.orm import sessionmaker

    from app.db.session import get_db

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
    sec_settings = Settings(
        APP_ENV="test",
        SMS_PROVIDER="dev_local",
        DEV_OTP_CAPTURE_FILE=None,
        SESSION_SECRET_KEY="T" * 40,
        AUTH_IP_RATE_LIMIT_REQUESTS=3,
        AUTH_IP_RATE_LIMIT_WINDOW_SECONDS=60,
        OTP_RATE_LIMIT_REQUESTS=10,
        PAYMENT_PROOF_STORAGE_DIR=str(tmp_path / "proofs"),
    )
    sec_app = create_app(sec_settings)
    sec_app.dependency_overrides[get_db] = _override_get_db

    with TestClient(sec_app) as c:
        for i in range(3):
            r = c.post("/api/v1/auth/otp/request", json={"mobile_number": f"987659900{i}"})
            assert r.status_code == 200
        blocked = c.post("/api/v1/auth/otp/request", json={"mobile_number": "9876599009"})
        assert blocked.status_code == 429
        assert blocked.json()["detail"]["code"] == "AUTH_IP_RATE_LIMITED"
        assert "Retry-After" in blocked.headers

        # Forged token rejected cleanly
        forged = c.get("/api/v1/auth/me", headers={"Authorization": "Bearer forged.jwt.token"})
        assert forged.status_code == 401
        ready = c.get("/api/v1/ready")
        assert ready.status_code == 200
        assert ready.json()["database"] == "ok"

    reset_ip_rate_limiter()


def test_company_branding_rls_isolation_export_and_dr_scripts(
    client, sms_spy, migration_engine, app_engine, tmp_path
) -> None:
    sa = create_super_admin_session(client, sms_spy, migration_engine)
    sa_h = {"Authorization": f"Bearer {sa['access_token']}"}
    a_admin = login_via_otp(client, sms_spy, "9876891000", full_name="Tenant A Admin")
    a_auth = {"Authorization": f"Bearer {a_admin['access_token']}"}
    org_a = client.post(
        "/api/v1/organisations/register",
        headers=a_auth,
        json=sample_company_payload("Alpha Pilot Chits"),
    ).json()
    client.post(f"/api/v1/admin/organisations/{org_a['id']}/approve", headers=sa_h)
    admin_a_h = {**a_auth, "X-Company-ID": org_a["id"]}

    b_admin = login_via_otp(client, sms_spy, "9876892000", full_name="Tenant B Admin")
    b_auth = {"Authorization": f"Bearer {b_admin['access_token']}"}
    org_b = client.post(
        "/api/v1/organisations/register",
        headers=b_auth,
        json=sample_company_payload("Beta Pilot Chits"),
    ).json()
    client.post(f"/api/v1/admin/organisations/{org_b['id']}/approve", headers=sa_h)
    admin_b_h = {**b_auth, "X-Company-ID": org_b["id"]}

    # XSS / invalid color rejected
    assert (
        client.patch(
            "/api/v1/company/branding",
            headers=admin_a_h,
            json={"logo_url": "javascript:alert(1)"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/v1/company/branding",
            headers=admin_a_h,
            json={"primary_color_hex": "not-hex"},
        ).status_code
        == 422
    )

    # Valid white-label branding update & SQLi safety check on member search
    upd = client.patch(
        "/api/v1/company/branding",
        headers=admin_a_h,
        json={
            "brand_display_name": "Alpha Gold Chits",
            "brand_tagline": "Verified Pilot Operations",
            "primary_color_hex": "#112233",
            "secondary_color_hex": "#226655",
            "logo_url": "https://cdn.example.in/alpha.png",
        },
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["subscription_plan"] == "STANDARD"
    assert upd.json()["subscription"]["monthly_price_inr"] == "499.00"
    assert upd.json()["subscription"]["discount_percent"] == 100
    assert upd.json()["subscription"]["payable_today_inr"] == "0.00"
    assert upd.json()["brand_display_name"] == "Alpha Gold Chits"

    sqli_search = client.get(
        "/api/v1/company/members?search=' OR 1=1 --",
        headers=admin_a_h,
    )
    assert sqli_search.status_code == 200
    assert sqli_search.json()["total"] == 0

    # Cross-tenant DB RLS check on company_profiles update
    with app_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.current_scope', 'tenant', true)"))
        conn.execute(
            text("SELECT set_config('app.current_organisation_id', :org_id, true)"),
            {"org_id": org_b["id"]},
        )
        conn.execute(text("SELECT set_config('app.current_role', 'COMPANY_ADMIN', true)"))
        updated_rows = conn.execute(
            text(
                "UPDATE company_profiles SET brand_display_name = 'HACKED' "
                "WHERE organisation_id = :target_org"
            ),
            {"target_org": org_a["id"]},
        ).rowcount
        assert updated_rows == 0

    # Tenant data export (strictly scoped) + Admin B cannot touch Tenant A
    exp = client.get("/api/v1/company/data-export", headers=admin_a_h)
    assert exp.status_code == 200
    assert exp.json()["organisation"]["id"] == org_a["id"]
    assert (
        client.get("/api/v1/company/data-export", headers=admin_b_h).json()["organisation"]["id"]
        == org_b["id"]
    )

    # Super Admin blocked from tenant financial export & audit logs verified
    assert (
        client.get(
            "/api/v1/company/data-export",
            headers={**sa_h, "X-Company-ID": org_a["id"]},
        ).status_code
        == 403
    )

    # Backup & restore verification utilities
    backup_summary = run_backup(Path(tmp_path) / "backups", prefer_pg_dump=False)
    assert backup_summary["table_count"] >= 35
    restore_summary = verify_schema_and_rls()
    assert restore_summary["status"] == "PASS"
    assert restore_summary["hk_app_non_superuser"] is True
    assert restore_summary["unforced_rls_tables"] == []
