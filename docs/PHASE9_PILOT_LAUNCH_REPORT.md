# Phase 9 — Controlled Pilot Readiness & Launch Recommendation

## 1. Controlled Pilot Scope
- **Pilot Target:** 1 authorised pilot chit fund company operating on dedicated staging/pilot infrastructure with synthetic pilot verification completed prior to importing any real member records (explicit customer permission required before importing real records).
- **Pilot Quotas (`PILOT_FREE`):** Up to 50 members and 5 active chit schemes, full audit logging (`audit_logs`), receipt verification, bank reconciliation, and chit auction/payout tracking.

## 2. Pilot Pre-Launch Validation Checklist
- [x] OTP authentication, session revocation, IP burst & mobile rate limiting verified.
- [x] HTTPS JSON Webhook SMS adapter (`WebhookSMSProvider`) implemented & unit/mock tested; `dev_local` blocked in `production`.
- [x] Tenant isolation & RBAC across Admin / Agent / Member / Super Admin verified at both API and PostgreSQL `FORCE RLS` layers.
- [x] Automated backup/snapshot & RLS restore-verification CLI scripts verified.
- [x] White-label branding settings (`/company/settings`) and tenant JSON data export verified.
- [ ] Configure external staging HTTPS DLT SMS webhook credentials (`SMS_WEBHOOK_URL`, `SMS_WEBHOOK_AUTH_TOKEN`, `SMS_DLT_TEMPLATE_ID`) during Stage C staging deployment.
- [ ] Run Stage B–G (Docker, CI/CD, live staging host, Capacitor signed APK) for remote 2–5 tester device validation.

## 3. Known Limitations & Regulatory Notice
- **Legal/Regulatory Certification:** Automated security/RLS tests validate technical controls implemented in code; formal external VAPT or legal certification under the Chit Funds Act is not claimed.
- **External Dependencies:** Real SMS delivery on external tester phones requires configuring a live DLT SMS webhook provider in staging/production environment secrets.

## 4. Launch Recommendation
**READY FOR CONTROLLED PRIVATE STAGING & PILOT DEPLOYMENT** (pending external DLT SMS credentials and Stage B–K staging/Docker/Capacitor APK rollout). **Do not deploy directly to public production** without explicit approval and live staging pilot sign-off.
