"""Shared pytest fixtures running against real PostgreSQL with non-superuser RLS enforcement."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Ensure test environment variables are configured BEFORE importing app.core.config
os.environ["APP_ENV"] = "test"
os.environ["SMS_PROVIDER"] = "dev_local"
os.environ["DEV_OTP_CAPTURE_FILE"] = ""
os.environ["SESSION_SECRET_KEY"] = "test-only-secret-key-at-least-32-chars-long"
os.environ["OTP_TTL_SECONDS"] = "300"
os.environ["OTP_MAX_ATTEMPTS"] = "3"
os.environ["OTP_RATE_LIMIT_REQUESTS"] = "3"
os.environ["OTP_RATE_LIMIT_WINDOW_SECONDS"] = "300"

TEST_MIGRATION_URL = os.environ.get(
    "TEST_DATABASE_MIGRATION_URL",
    "postgresql+psycopg://hk_migrator:hk_dev_migrator_pw@127.0.0.1:5432/hk_chit_manager_test",
)
TEST_APP_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hk_app:hk_dev_app_pw@127.0.0.1:5432/hk_chit_manager_test",
)
os.environ["DATABASE_MIGRATION_URL"] = TEST_MIGRATION_URL
os.environ["DATABASE_URL"] = TEST_APP_URL

from alembic.config import Config  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app, reset_ip_rate_limiter  # noqa: E402
from app.services.sms_provider import (  # noqa: E402
    DevLocalSMSProvider,
    get_sms_provider,
    reset_dev_sms_provider,
)

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations() -> Generator[None, None, None]:
    """Run Alembic migrations cleanly on the PostgreSQL test database."""
    migration_engine = create_engine(TEST_MIGRATION_URL, future=True)
    with migration_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    migration_engine.dispose()

    alembic_cfg = Config("alembic.ini")
    command.upgrade(alembic_cfg, "head")
    yield


@pytest.fixture(autouse=True)
def reset_database() -> Generator[None, None, None]:
    """Truncate all tables between tests using the migration owner connection."""
    reset_dev_sms_provider()
    reset_ip_rate_limiter()
    migration_engine = create_engine(TEST_MIGRATION_URL, future=True)
    with migration_engine.begin() as conn:
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    payout_histories,
                    prize_payouts,
                    auction_dividend_allocations,
                    auction_bids,
                    chit_auctions,
                    bank_reconciliations,
                    cash_discrepancy_history,
                    cash_discrepancies,
                    cash_handover_items,
                    agent_cash_handovers,
                    member_notifications,
                    payment_reversals,
                    payment_receipts,
                    payment_decisions,
                    approved_payment_allocations,
                    approved_payments,
                    organisation_receipt_counters,
                    payment_proof_files,
                    payment_submission_allocations,
                    payment_submissions,
                    subscription_dues,
                    scheme_instalments,
                    scheme_subscriptions,
                    chit_scheme_versions,
                    chit_schemes,
                    audit_logs,
                    user_sessions,
                    otp_challenges,
                    member_profiles,
                    agent_profiles,
                    company_invitations,
                    organisation_branches,
                    company_profiles,
                    organisation_users,
                    organisations,
                    users
                RESTART IDENTITY CASCADE;
                """
            )
        )
    migration_engine.dispose()
    yield
    reset_dev_sms_provider()
    reset_ip_rate_limiter()


@pytest.fixture()
def app_engine():
    engine = create_engine(TEST_APP_URL, pool_pre_ping=True, future=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def migration_engine():
    engine = create_engine(TEST_MIGRATION_URL, pool_pre_ping=True, future=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(app_engine) -> Generator[Session, None, None]:
    TestingSessionLocal = sessionmaker(
        bind=app_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(app_engine, tmp_path) -> Generator[TestClient, None, None]:
    TestingSessionLocal = sessionmaker(
        bind=app_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    os.environ["PAYMENT_PROOF_STORAGE_DIR"] = str(tmp_path / "payment_proofs")
    get_settings.cache_clear()
    settings = get_settings()
    app = create_app(settings)
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


@pytest.fixture()
def sms_spy() -> DevLocalSMSProvider:
    provider = get_sms_provider(get_settings())
    assert isinstance(provider, DevLocalSMSProvider)
    return provider


def login_via_otp(
    client: TestClient,
    sms_spy: DevLocalSMSProvider,
    mobile_number: str,
    full_name: str | None = None,
) -> dict:
    """Helper performing full OTP request + verify flow using synthetic test mobile."""
    req_resp = client.post("/api/v1/auth/otp/request", json={"mobile_number": mobile_number})
    assert req_resp.status_code == 200, req_resp.text
    normalized = req_resp.json()["mobile_number"]
    otp_code = sms_spy.get_last_otp(normalized)
    assert otp_code is not None and len(otp_code) == 6

    verify_resp = client.post(
        "/api/v1/auth/otp/verify",
        json={
            "mobile_number": mobile_number,
            "otp_code": otp_code,
            "full_name": full_name,
        },
    )
    assert verify_resp.status_code == 200, verify_resp.text
    return verify_resp.json()


def create_super_admin_session(
    client: TestClient,
    sms_spy: DevLocalSMSProvider,
    migration_engine,
    mobile_number: str = "9999900001",
    full_name: str = "Platform Admin",
) -> dict:
    """Create a synthetic Platform Super Admin via OTP login + privileged test promotion."""
    session_data = login_via_otp(client, sms_spy, mobile_number, full_name=full_name)
    user_id = session_data["user"]["id"]
    with migration_engine.begin() as conn:
        conn.execute(
            text("UPDATE users SET is_platform_super_admin = true WHERE id = :uid"),
            {"uid": user_id},
        )
    # Verify /me reflects super admin flag
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {session_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["is_platform_super_admin"] is True
    return session_data


def sample_company_payload(name: str = "Lakshmi Chit Funds") -> dict:
    return {
        "name": name,
        "legal_name": f"{name} Pvt Ltd",
        "registration_number": "CIN-U65999TN2026PTC000001",
        "pan_or_tax_id": "AAACL0001A",
        "contact_email": "ops@example.test",
        "contact_phone": "9876543210",
        "address_line1": "12 Anna Salai",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "pincode": "600002",
        "head_office_branch_name": "Main Branch",
        "head_office_branch_code": "MAIN",
    }
