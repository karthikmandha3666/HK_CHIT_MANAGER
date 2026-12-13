# Phase 9 — SaaS Readiness: Onboarding, Branding, Support & Privacy Summary

## 1. Multi-Tenant SaaS Onboarding & White-Label Controls
- **Free Pilot Plan Configuration (`PILOT_FREE`):** New registered companies default to `subscription_plan = "PILOT_FREE"`, `pilot_max_members = 50`, `pilot_max_schemes = 5`, `data_export_enabled = true`.
- **Company White-Label Branding (`/company/settings`):** Company Admins can configure `brand_display_name`, `brand_tagline`, `primary_color_hex`, `secondary_color_hex`, and validated `https://` `logo_url` (`GET/PATCH /api/v1/company/branding`).
- **Tenant Data Portability (`GET /api/v1/company/data-export`):** Company Admins can export an audited, strictly tenant-scoped JSON backup bundle of company branches, members, agents, schemes, receipts, reconciliations, auctions, and payouts.

## 2. Customer Onboarding & Support Process
1. Prospective chit company registers with an OTP-verified admin account and legal/branch metadata (`/register-company`).
2. Platform Super Admin reviews application (`PENDING_APPROVAL` -> `ACTIVE` / `REJECTED`) without receiving access to tenant financial tables.
3. Company Admin configures branding, invites agents & members via time-bound OTP invitations, creates scheme configurations, and monitors collections & auctions.
4. Members view company contact phone/email and assigned agent details via `/member/support`.

## 3. Service Agreement & Privacy Baseline (Technology-Only)
- Platform acts strictly as B2B SaaS record-keeping & workflow software; legal obligations under the **Chit Funds Act, 1982** and applicable state chit rules remain with each registered chit company foreman.
- Proof images, receipts, and financial records are isolated per tenant using PostgreSQL RLS (`hk_app`) and exported without exposing cross-tenant data or secrets.
