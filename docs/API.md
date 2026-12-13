# HK Chit Manager — API v1 Reference (Phases 1–9)

**Base Path:** `/api/v1`  
**Interactive OpenAPI Docs (Dev only; disabled in production):** `/api/v1/docs`  
**Authentication:** `Authorization: Bearer <session_token>`  
**Tenant Selection Header:** `X-Company-ID: <organisation_uuid>` (validated server-side against active `organisation_users` + `ACTIVE` organisation status)

---

## 1. Health & Readiness

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Public | Liveness check returning service name and environment. |
| `GET` | `/api/v1/ready` | Public | Readiness check executing `SELECT 1`, returning active `alembic_revision` and DB latency ms. |

---

## 2. Authentication & Sessions

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/otp/request` | Public (Rate-limited) | Normalizes Indian mobile number and dispatches 6-digit OTP via `SMSProvider`. Never returns OTP in response. |
| `POST` | `/api/v1/auth/otp/verify` | Public | Verifies OTP (expiry + max attempts enforced), creates/loads global user, and returns bearer token + memberships. |
| `GET` | `/api/v1/auth/me` | Bearer | Returns current user, active organisation ID, and non-removed memberships. |
| `POST` | `/api/v1/auth/switch-organisation` | Bearer | Validates active membership + `ACTIVE` org status and updates session `active_organisation_id`. |
| `POST` | `/api/v1/auth/logout` | Bearer | Revokes the active server-side session (`204 No Content`). |

---

## 3. Company Onboarding & User Invitations

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/organisations/register` | Bearer (non-Super Admin) | Creates `organisations` (`PENDING_APPROVAL`), `company_profiles`, head-office branch, and `COMPANY_ADMIN` membership. |
| `GET` | `/api/v1/organisations/my-applications` | Bearer | Lists company applications submitted by the authenticated user. |
| `GET` | `/api/v1/invitations/pending` | Bearer | Lists `PENDING` invitations matching the authenticated user's mobile number. |
| `POST` | `/api/v1/invitations/{invitation_id}/accept` | Bearer | Validates expiry & matching mobile number, activates `organisation_users` membership. |

---

## 4. Platform Super Admin Onboarding Console

All endpoints require `is_platform_super_admin = true` and operate under `platform_onboarding` RLS scope. Super Admin cannot access `/api/v1/company/*` tenant endpoints.

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/admin/organisations?status=...` | Lists onboarding applications & profiles (non-financial metadata only). |
| `POST` | `/api/v1/admin/organisations/{id}/approve` | Transitions `PENDING_APPROVAL` or `DISABLED` organisation to `ACTIVE`. |
| `POST` | `/api/v1/admin/organisations/{id}/reject` | Transitions `PENDING_APPROVAL` to `REJECTED` (requires `reason`). |
| `POST` | `/api/v1/admin/organisations/{id}/disable` | Transitions organisation to `DISABLED` (immediately blocks tenant workspace). |
| `GET` | `/api/v1/admin/audit-logs` | Lists platform/onboarding audit trail entries. |

---

## 5. Tenant-Scoped Company Admin Workspace

All endpoints require active `COMPANY_ADMIN` membership AND `organisation.status == ACTIVE`, binding PostgreSQL `SET LOCAL app.current_scope = 'tenant'` and `app.current_organisation_id`.

| Method | Path | Required Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/company/dashboard` | `company:dashboard:view` | Company Admin welcome summary (counts of branches, active members, pending invitations). |
| `GET` | `/api/v1/company/branches` | `company:branches:manage` | Lists branches belonging to the active tenant. |
| `POST` | `/api/v1/company/branches` | `company:branches:manage` | Creates a new branch in the active tenant. |
| `GET` | `/api/v1/company/invitations` | `company:invitations:manage` | Lists invitations issued by the active tenant. |
| `POST` | `/api/v1/company/invitations` | `company:invitations:manage` | Creates a time-bound role invitation (`COMPANY_ADMIN`, `COLLECTION_AGENT`, `MEMBER`). |
| `POST` | `/api/v1/company/invitations/{id}/resend` | `company:invitations:manage` | Regenerates token & extends expiry for a pending or expired invitation. |
| `POST` | `/api/v1/company/invitations/{id}/cancel` | `company:invitations:manage` | Cancels (revokes) a pending or expired invitation. |
| `GET` | `/api/v1/company/memberships` | `company:memberships:manage` | Lists all memberships in the active tenant. |
| `DELETE` | `/api/v1/company/memberships/{id}` | `company:memberships:manage` | Marks membership `REMOVED` (cannot remove the last active `COMPANY_ADMIN`). |
| `GET` | `/api/v1/company/agents` | `company:agents:manage` | Lists, searches, filters, and paginates collection agents. |
| `POST` | `/api/v1/company/agents` | `company:agents:manage` | Creates an agent profile (unique `agent_code` & mobile) and optionally sends OTP invite. |
| `GET` | `/api/v1/company/agents/{agent_id}` | `company:agents:manage` | Returns agent profile details and assigned member count. |
| `PATCH` | `/api/v1/company/agents/{agent_id}` | `company:agents:manage` | Updates agent profile details. |
| `PATCH` | `/api/v1/company/agents/{agent_id}/status` | `company:agents:manage` | Updates agent status (`ACTIVE`, `INACTIVE`, `SUSPENDED`) and syncs membership. |
| `GET` | `/api/v1/company/members` | `company:members:manage` | Lists, searches, filters (`status`, `assigned_agent_id`, `unassigned_only`, `branch_id`), and paginates members. |
| `POST` | `/api/v1/company/members` | `company:members:manage` | Creates a member profile (unique `member_code` & mobile) and optionally sends OTP invite. |
| `GET` | `/api/v1/company/members/{member_id}` | `company:members:manage` | Returns full member details, branch, and assigned agent summary. |
| `PATCH` | `/api/v1/company/members/{member_id}` | `company:members:manage` | Updates member profile fields. |
| `PATCH` | `/api/v1/company/members/{member_id}/status` | `company:members:manage` | Updates member status (`ACTIVE`, `INACTIVE`, `SUSPENDED`) and syncs membership. |
| `POST` | `/api/v1/company/members/{member_id}/assign-agent` | `company:assignments:manage` | Assigns or unassigns an active collection agent within the same organisation. |
| `GET` | `/api/v1/company/schemes` | `company:schemes:manage` | Lists, searches, filters (`status`), and paginates tenant chit schemes. |
| `POST` | `/api/v1/company/schemes` | `company:schemes:manage` | Creates a `DRAFT` chit scheme and unlocked version 1 with statutory validations. |
| `GET` | `/api/v1/company/schemes/{scheme_id}` | `company:schemes:manage` | Returns full scheme details, version history, subscriptions, and instalment schedule. |
| `PATCH` | `/api/v1/company/schemes/{scheme_id}` | `company:schemes:manage` | Edits a `DRAFT` scheme in place (rejects `ACTIVE` / `CLOSED` with `409`). |
| `POST` | `/api/v1/company/schemes/{scheme_id}/activate` | `company:schemes:manage` | Locks v1, transitions to `ACTIVE`, generates `scheme_instalments` and initial `subscription_dues`. |
| `POST` | `/api/v1/company/schemes/{scheme_id}/amendments` | `company:schemes:manage` | Creates a versioned amendment (`vN+1`) preserving historical cycles prior to `effective_from`. |
| `POST` | `/api/v1/company/schemes/{scheme_id}/close` | `company:schemes:manage` | Closes an `ACTIVE` scheme with an audited reason (`status = CLOSED`). |
| `POST` | `/api/v1/company/schemes/{scheme_id}/subscriptions` | `company:scheme_subscriptions:manage` | Enrols an `ACTIVE` company member and allocates a ticket slot (generating dues if active). |
| `POST` | `/api/v1/company/schemes/{scheme_id}/subscriptions/{subscription_id}/withdraw` | `company:scheme_subscriptions:manage` | Withdraws a subscription strictly while the scheme is `DRAFT`. |
| `POST` | `/api/v1/company/schemes/{scheme_id}/dues/generate` | `company:schemes:manage` | Idempotently generates missing `subscription_dues` rows for active tickets/cycles. |
| `GET` | `/api/v1/company/schemes/{scheme_id}/dues` | `company:schemes:manage` | Lists generated member-wise instalment dues (filterable by `instalment_number` or `member_id`). |
| `GET` | `/api/v1/company/payment-submissions` | `payments:submissions:view` | Lists payment submissions and provisional cash collections for intake/verification review. |
| `GET` | `/api/v1/company/payment-submissions/{submission_id}` | `payments:submissions:view` | Returns submission details, allocation proposal, and private proof download paths. |
| `POST` | `/api/v1/company/payment-submissions/{submission_id}/start-verification` | `payments:approve` | Advances a `SUBMITTED` entry to `UNDER_VERIFICATION`. |
| `GET` | `/api/v1/company/payment-submissions/{submission_id}/review` | `payments:submissions:view` | Returns submission details, allocation breakdown, decision timeline, approved entry, and receipt. |
| `POST` | `/api/v1/company/payment-submissions/{submission_id}/approve` | `payments:approve` | Atomically approves a submission, settles dues, inserts `approved_payments`, and issues sequential receipt `RCPT-YYYY-00001`. |
| `POST` | `/api/v1/company/payment-submissions/{submission_id}/reject` | `payments:approve` | Rejects a submission with mandatory `rejection_reason` (creates zero ledger/receipt records). |
| `GET` | `/api/v1/company/approved-payments` | `payments:receipts:view` | Lists immutable approved financial ledger records with net active INR total. |
| `POST` | `/api/v1/company/approved-payments/{approved_payment_id}/reverse` | `payments:reverse` | Records a controlled `PaymentReversal`, marks receipt `CANCELLED_ON_REVERSAL`, and recomputes dues while preserving the original record. |
| `GET` | `/api/v1/company/receipts` | `payments:receipts:view` | Searches and lists official sequential company receipts. |
| `GET` | `/api/v1/company/receipts/verify?code=...` | `payments:receipts:view` | Verifies authenticity of a receipt by `verification_code` or `receipt_number`. |
| `GET` | `/api/v1/company/receipts/{receipt_id}/pdf` | `payments:receipts:view` | Downloads generated `%PDF-1.4` receipt document (`Cache-Control: no-store`). |
| `GET` | `/api/v1/company/cash-handovers/eligible-slips` | `reconciliation:view` | Lists un-handed `CASH` collections eligible for batching. |
| `POST` | `/api/v1/company/cash-handovers` | `reconciliation:manage` | Creates a cash handover batch on behalf of a company collection agent. |
| `GET` | `/api/v1/company/cash-handovers` | `reconciliation:view` | Lists cash handover batches filterable by status, agent, branch, and dates. |
| `POST` | `/api/v1/company/cash-handovers/{handover_id}/verify` | `reconciliation:manage` | Verifies handover cash (`VERIFY`), logs variance (`DISCREPANCY`), or releases slips (`REJECT`). |
| `GET` | `/api/v1/company/cash-discrepancies` | `reconciliation:view` | Lists recorded cash handover discrepancies and full adjustment timelines. |
| `PATCH` | `/api/v1/company/cash-discrepancies/{discrepancy_id}` | `reconciliation:manage` | Transitions discrepancy (`OPEN`/`ADJUSTED`/`RESOLVED`) appending immutable history. |
| `POST` | `/api/v1/company/bank-reconciliations` | `reconciliation:manage` | Matches an approved payment once to a bank statement settlement entry (`409` on duplicate). |
| `GET` | `/api/v1/company/settlement-tracking` | `reconciliation:view` | Tracks approved payments alongside `BANK_SETTLED`, `CASH_HANDOVER_*`, or `UNRECONCILED` state. |
| `GET` | `/api/v1/company/reports/daily-collections` | `reports:company:view` | Daily verified collection report with branch & date filter and mode breakdown. |
| `GET` | `/api/v1/company/reports/monthly-collections` | `reports:company:view` | Monthly verified collections with per-day trend and branch filter. |
| `GET` | `/api/v1/company/reports/outstanding-dues` | `reports:company:view` | Member outstanding dues as of cutoff date and branch filter. |
| `GET` | `/api/v1/company/reports/scheme-collections` | `reports:company:view` | Scheme-wise net collections and reversals within optional date & branch filters. |
| `GET` | `/api/v1/company/reports/agent-collections` | `reports:company:view` | Agent-wise approved collections, pending cash, handovers, and discrepancies. |
| `GET` | `/api/v1/company/reports/rejected-reversed` | `reports:company:view` | Register of rejected submissions and reversed approved payments. |
| `GET` | `/api/v1/company/reports/receipt-register` | `reports:company:view` | Sequential official receipt register with date & branch filters. |
| `GET` | `/api/v1/company/reports/export` | `reports:company:export` | Exports any of the 7 reports as sanitized CSV or `%PDF-1.4` document. |
| `GET` | `/api/v1/company/auctions/schedule` | `auctions:view` | Lists scheme instalment cycles alongside auction winners and dividend status. |
| `GET` | `/api/v1/company/auctions/eligible-subscribers` | `auctions:view` | Lists active non-prized tickets, overdue due counts, and version discount bounds. |
| `POST` | `/api/v1/company/auctions` | `auctions:manage` | Records a cycle auction, computes commission & dividend, credits next due, creates `RECORDED` payout. |
| `GET` | `/api/v1/company/auctions` | `auctions:view` | Lists scheme auctions filterable by `scheme_id` and `status`. |
| `GET` | `/api/v1/company/auctions/{auction_id}` | `auctions:view` | Returns full auction details, bids, dividend allocations, and linked payout timeline. |
| `POST` | `/api/v1/company/auctions/{auction_id}/cancel` | `auctions:manage` | Cancels non-`BANK_PAID` auction, restores due rebates & ticket win flag (`CANCELLED`). |
| `GET` | `/api/v1/company/payouts` | `auctions:view` | Lists prize payouts with surety/approval/bank-paid KPIs and full `PayoutHistory`. |
| `POST` | `/api/v1/company/payouts/{payout_id}/verify-surety` | `payouts:manage` | Marks physical surety documents verified (`surety_verified=true`). |
| `POST` | `/api/v1/company/payouts/{payout_id}/approve` | `payouts:manage` | Approves payout obligation (`APPROVED_FOR_PAYOUT`), requires prior surety verification. |
| `POST` | `/api/v1/company/payouts/{payout_id}/mark-bank-paid` | `payouts:manage` | Records external NEFT/RTGS/IMPS/cheque disbursement reference (`BANK_PAID`). |
| `POST` | `/api/v1/company/payouts/{payout_id}/reverse` | `payouts:manage` | Controlled payout reversal preserving original auction & append-only audit trail (`REVERSED`). |
| `GET` | `/api/v1/company/reports/scheme-auctions` | `reports:company:view` | Summarizes net payouts, foreman commission, and per-ticket dividends by scheme & branch. |
| `GET` | `/api/v1/company/branding` | `company:settings:manage` | Returns white-label branding configuration and Free Pilot subscription quotas. |
| `PATCH` | `/api/v1/company/branding` | `company:settings:manage` | Updates company white-label display name, tagline, hex colors, and safe `https://` logo URL. |
| `GET` | `/api/v1/company/data-export` | `reports:company:export` | Exports an audited, strictly tenant-scoped JSON backup bundle of this company's operational records. |
| `GET` | `/api/v1/company/audit-logs` | `company:audit_logs:view` | Lists audit log entries scoped strictly to the active tenant. |

---

## 6. Collection Agent Portal (`COLLECTION_AGENT` Role)

| Method | Path | Required Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/agent/profile` | `members:assigned:view` | Returns the authenticated agent's own profile in the active company. |
| `GET` | `/api/v1/agent/members` | `members:assigned:view` | Lists and searches **only members assigned to this agent** (enforced by RBAC + RLS). |
| `GET` | `/api/v1/agent/members/{member_id}` | `members:assigned:view` | Returns assigned member details; returns `403` for unassigned members. |
| `GET` | `/api/v1/agent/members/{member_id}/schemes` | `members:assigned:schemes:view` | Lists read-only chit scheme cards for an assigned member; returns `403` for unassigned members. |
| `GET` | `/api/v1/agent/members/{member_id}/payment-dues` | `payments:assigned:submissions:view` | Lists payable dues & remaining submittable INR for an assigned member (`403` for unassigned). |
| `POST` | `/api/v1/agent/payment-submissions` | `payments:cash:collect` | Records cash collection (issues provisional `PROV-...` slip) or proof for an assigned member. |
| `GET` | `/api/v1/agent/payment-submissions` | `payments:assigned:submissions:view` | Lists payment submissions strictly for members assigned to this agent. |
| `GET` | `/api/v1/agent/payment-submissions/{submission_id}` | `payments:assigned:submissions:view` | Inspects a submission belonging to an assigned member. |
| `GET` | `/api/v1/agent/cash-handovers/eligible-slips` | `reconciliation:handovers:submit` | Lists the agent's own un-handed `CASH` provisional slips. |
| `POST` | `/api/v1/agent/cash-handovers` | `reconciliation:handovers:submit` | Submits a physical cash handover batch to Company Admin. |
| `GET` | `/api/v1/agent/cash-handovers` | `reconciliation:handovers:submit` | Lists cash handover batches submitted by the authenticated agent. |

---

## 7. Member Self-Service Portal (`MEMBER` Role)

| Method | Path | Required Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/member/dashboard` | `members:self:financials:view` | Member mobile dashboard KPIs (approved paid, pending submitted, outstanding balance, upcoming due, unread alerts, recent receipts). |
| `GET` | `/api/v1/member/profile` | `members:self:profile:view` | Returns the authenticated member's own profile and assigned agent details. |
| `PATCH` | `/api/v1/member/profile` | `members:self:profile:update` | Updates safe self-service fields (`email`, `address`, `city`, `state`, `pincode`, `nominee_name`, `nominee_relationship`). |
| `GET` | `/api/v1/member/profiles/{member_id}` | `members:self:profile:view` | Returns own profile if matching; explicitly rejects any other `member_id` with `403`. |
| `GET` | `/api/v1/member/companies` | Bearer (self) | Lists all company memberships belonging to the authenticated user. |
| `GET` | `/api/v1/member/schemes` | `members:self:schemes:view` | Lists read-only chit scheme subscriptions belonging strictly to the authenticated member. |
| `GET` | `/api/v1/member/schemes/{subscription_id}` | `members:self:schemes:view` | Returns own ticket terms and generated monthly dues schedule (`403` on other members' tickets). |
| `GET` | `/api/v1/member/payment-dues` | `payments:self:submissions:view` | Lists own instalment dues with pending submitted vs remaining submittable INR. |
| `POST` | `/api/v1/member/payment-submissions` | `payments:evidence:submit` | Submits `UPI` (proof required) or `BANK_TRANSFER` payment evidence (`CASH` rejected with `403`). |
| `GET` | `/api/v1/member/payment-submissions` | `payments:self:submissions:view` | Lists the member's own submission history and status tracking. |
| `GET` | `/api/v1/member/payment-submissions/{submission_id}` | `payments:self:submissions:view` | Returns own submission details and allocation proposal. |
| `POST` | `/api/v1/member/payment-submissions/{submission_id}/proof` | `payments:evidence:submit` | Attaches an additional private proof file (`PNG`/`JPEG`/`WEBP`/`PDF`) to own open submission. |
| `GET` | `/api/v1/payments/proofs/{proof_id}/download` | `payments:self/assigned/company` | Streams private proof file after RBAC + RLS verification (`X-Content-Type-Options: nosniff`). |
| `GET` | `/api/v1/member/approved-payments` | `members:self:financials:view` | Lists verified approved payments & reversal status strictly for the authenticated member. |
| `GET` | `/api/v1/member/receipts` | `members:self:receipts:view` | Lists official receipts issued strictly to the authenticated member. |
| `GET` | `/api/v1/member/receipts/verify?code=...` | `members:self:receipts:view` | Verifies authenticity of the authenticated member's own receipt (`403` on other members' receipts). |
| `GET` | `/api/v1/member/receipts/{receipt_id}/pdf` | `members:self:receipts:view` | Downloads PDF receipt belonging strictly to the authenticated member (`403` on other members). |
| `GET` | `/api/v1/member/notifications` | `members:self:notifications:view` | Lists in-app payment alerts strictly for the authenticated member (`?unread_only=true`). |
| `POST` | `/api/v1/member/notifications/{notification_id}/read` | `members:self:notifications:view` | Marks one own notification as read (`403` on other members' notifications). |
| `POST` | `/api/v1/member/notifications/read-all` | `members:self:notifications:view` | Marks all unread notifications of the authenticated member as read. |
| `GET` | `/api/v1/member/support` | `members:self:profile:view` | Returns active chit company support contacts, assigned agent details, and platform disclaimer. |
| `GET` | `/api/v1/member/auctions` | `members:self:auctions:view` | Returns only the authenticated member's own dividend credits and own prize payout status (zero cross-member exposure). |

---

## 8. Standard Error Payload Format

```json
{
  "detail": {
    "code": "TENANT_ACCESS_DENIED",
    "message": "Active membership in this organisation is required."
  }
}
```
