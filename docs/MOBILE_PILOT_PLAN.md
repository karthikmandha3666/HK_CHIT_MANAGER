# Stage A — Mobile Pilot Plan (`MOBILE_PILOT_PLAN.md`)

## 1. Objective
Enable private Android mobile testing of the existing HK Chit Manager SaaS platform with **2–5 trusted pilot testers** across separate Android devices connected over the internet to an isolated **Staging** environment.

## 2. Pilot Roles & Synthetic Account Plan
No real customer data will be imported or tested during Stage H validation.

| Device / Tester | Assigned Role | Synthetic Tenant | Test Scope |
| :--- | :--- | :--- | :--- |
| **Owner Android Phone** | `COMPANY_ADMIN` | Lakshmi Chit Funds (Staging Test) | Scheme setup, member/agent management, payment approval, cash handover verification, auction & payout workflow, branding & export. |
| **Tester 1 Android** | `COLLECTION_AGENT` | Lakshmi Chit Funds (Staging Test) | View assigned members only, record provisional cash collections, submit cash handover batch. |
| **Tester 2 Android** | `MEMBER` (Member A1) | Lakshmi Chit Funds (Staging Test) | View own dues & schemes, upload UPI payment proof, download QR PDF receipt, view auction dividend. |
| **Tester 3 Android** | `MEMBER` (Member A2) | Lakshmi Chit Funds (Staging Test) | Verify cross-member privacy (`Member A1` data invisible to `Member A2`), own scheme schedules & notifications. |
| **Tester 4 Android** | `COMPANY_ADMIN` | Sri Sai Chit Funds (Staging Test B) | Verify strict cross-tenant isolation (`Lakshmi` vs `Sri Sai`) over real mobile internet connections. |

## 3. Incremental Execution Stages (After Stage A Approval)
1. **Stage B — Docker Foundation:** `backend/Dockerfile`, `.dockerignore`, multi-service `docker-compose.yml`, local Docker health verification.
2. **Stage D — GitHub Actions CI:** `.github/workflows/ci.yml` (frontend typecheck/tests/build, backend ruff/pytest/alembic checks, secret/vulnerability/Docker build checks).
3. **Stage C & E — Staging Environment & CD:** Isolated Neon `staging` branch + Render HTTPS backend + Cloudflare Pages staging frontend + `.github/workflows/staging-deploy.yml`.
4. **Stage F & G — Capacitor Android Wrapper & Signed Staging APK:** Visually badged `STAGING / TEST` Android APK pointing strictly to HTTPS staging API, private release keystore kept outside Git.
5. **Stage H–K — Pilot Device Execution, Smoke Automation & Handover Docs.**
