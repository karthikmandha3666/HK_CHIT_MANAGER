export type OrganisationStatus =
  | "PENDING_APPROVAL"
  | "ACTIVE"
  | "REJECTED"
  | "DISABLED";

export type OrganisationRole =
  | "COMPANY_ADMIN"
  | "COLLECTION_AGENT"
  | "MEMBER";

export type MembershipStatus =
  | "ACTIVE"
  | "INVITED"
  | "SUSPENDED"
  | "REMOVED";

export type InvitationStatus =
  | "PENDING"
  | "ACCEPTED"
  | "EXPIRED"
  | "REVOKED";

export type MemberStatus = "ACTIVE" | "INACTIVE" | "SUSPENDED";
export type AgentStatus = "ACTIVE" | "INACTIVE" | "SUSPENDED";

export interface UserOut {
  id: string;
  mobile_number: string;
  full_name: string | null;
  is_platform_super_admin: boolean;
  is_active: boolean;
}

export interface MembershipSummaryOut {
  membership_id: string;
  organisation_id: string;
  organisation_name: string;
  organisation_slug: string;
  organisation_status: OrganisationStatus;
  rejection_reason: string | null;
  disabled_reason: string | null;
  role: OrganisationRole;
  membership_status: MembershipStatus;
}

export interface AuthSessionOut {
  access_token: string | null;
  token_type: string;
  expires_at: string;
  user: UserOut;
  active_organisation_id: string | null;
  memberships: MembershipSummaryOut[];
}

export interface OtpRequestOut {
  challenge_id: string;
  mobile_number: string;
  expires_in_seconds: number;
  message: string;
  staging_test_mode?: boolean;
  staging_test_otp?: string | null;
}

export interface AdminSubscriptionSummaryOut {
  plan_code: string;
  plan_name: string;
  applicable_role: string;
  billing_cycle: string;
  monthly_price_inr: string;
  discount_percent: number;
  discount_amount_inr: string;
  payable_today_inr: string;
  currency: string;
  member_and_agent_fee_inr: string;
  payment_gateway_required: boolean;
  discount_label: string;
}

export interface CompanyProfileOut {
  id: string;
  organisation_id: string;
  legal_name: string;
  registration_number: string | null;
  pan_or_tax_id: string | null;
  contact_email: string | null;
  contact_phone: string;
  address_line1: string;
  address_line2: string | null;
  city: string;
  state: string;
  pincode: string;
}

export interface OrganisationApplicationOut {
  id: string;
  name: string;
  slug: string;
  status: OrganisationStatus;
  rejection_reason: string | null;
  disabled_reason: string | null;
  created_by_user_id: string;
  approved_by_user_id: string | null;
  approved_at: string | null;
  created_at: string;
  profile: CompanyProfileOut | null;
  subscription?: AdminSubscriptionSummaryOut;
}

export interface BranchOut {
  id: string;
  organisation_id: string;
  name: string;
  code: string;
  address: string | null;
  city: string | null;
  state: string | null;
  pincode: string | null;
  is_head_office: boolean;
  is_active: boolean;
}

export interface InvitationOut {
  id: string;
  organisation_id: string;
  invited_mobile_number: string;
  role: OrganisationRole;
  status: InvitationStatus;
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
}

export interface OrganisationMemberOut {
  id: string;
  organisation_id: string;
  user_id: string;
  mobile_number: string;
  full_name: string | null;
  role: OrganisationRole;
  status: MembershipStatus;
  created_at: string;
}

export interface CompanyDashboardOut {
  organisation: OrganisationApplicationOut;
  current_role: OrganisationRole;
  branch_count: number;
  active_member_count: number;
  pending_invitation_count: number;
  member_profile_count: number;
  agent_profile_count: number;
  subscription?: AdminSubscriptionSummaryOut;
  notice: string;
}

export interface AgentSummaryOut {
  id: string;
  agent_code: string;
  full_name: string;
  mobile_number: string;
  zone: string | null;
  status: AgentStatus;
}

export interface AgentProfileOut {
  id: string;
  organisation_id: string;
  branch_id: string | null;
  user_id: string | null;
  organisation_user_id: string | null;
  agent_code: string;
  full_name: string;
  mobile_number: string;
  email: string | null;
  zone: string | null;
  status: AgentStatus;
  assigned_member_count: number;
  membership_status: MembershipStatus | null;
  created_at: string;
  updated_at: string;
}

export interface AgentListOut {
  items: AgentProfileOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface MemberProfileOut {
  id: string;
  organisation_id: string;
  branch_id: string | null;
  branch_name: string | null;
  user_id: string | null;
  organisation_user_id: string | null;
  assigned_agent_id: string | null;
  assigned_agent: AgentSummaryOut | null;
  member_code: string;
  full_name: string;
  mobile_number: string;
  email: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  pincode: string | null;
  nominee_name: string | null;
  nominee_relationship: string | null;
  notes: string | null;
  status: MemberStatus;
  membership_status: MembershipStatus | null;
  created_at: string;
  updated_at: string;
}

export interface MemberListOut {
  items: MemberProfileOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface MemberSelfProfileOut {
  organisation_id: string;
  organisation_name: string;
  profile: MemberProfileOut;
}

export interface AgentSelfProfileOut {
  organisation_id: string;
  organisation_name: string;
  profile: AgentProfileOut;
}

export type SchemeStatus = "DRAFT" | "ACTIVE" | "CLOSED";
export type SubscriptionStatus = "ACTIVE" | "WITHDRAWN" | "COMPLETED";
export type InstalmentStatus = "UPCOMING" | "DUE" | "COMPLETED";
export type DueStatus = "PENDING" | "WAIVED" | "CANCELLED";

export interface ChitSchemeVersionOut {
  id: string;
  organisation_id: string;
  scheme_id: string;
  version_number: number;
  effective_from: string;
  change_reason: string | null;
  chit_value_inr: string;
  monthly_instalment_inr: string;
  duration_months: number;
  subscriber_count: number;
  start_date: string;
  due_day_of_month: number;
  auction_day_of_month: number | null;
  foreman_commission_percent: string;
  admission_fee_inr: string;
  late_fee_percent: string;
  min_bid_discount_percent: string;
  max_bid_discount_percent: string;
  pso_or_sanction_number: string | null;
  allow_multiple_tickets_per_member: boolean;
  is_locked: boolean;
  created_at: string;
  updated_at: string;
}

export interface SchemeSubscriptionOut {
  id: string;
  organisation_id: string;
  scheme_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  member_mobile: string;
  ticket_number: number;
  status: SubscriptionStatus;
  enrolled_at: string;
  notes: string | null;
}

export interface SchemeInstalmentOut {
  id: string;
  organisation_id: string;
  scheme_id: string;
  scheme_version_id: string;
  instalment_number: number;
  due_date: string;
  scheduled_amount_inr: string;
  status: InstalmentStatus;
}

export interface SubscriptionDueOut {
  id: string;
  organisation_id: string;
  scheme_id: string;
  subscription_id: string;
  instalment_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  ticket_number: number;
  scheme_version_id: string;
  instalment_number: number;
  due_date: string;
  amount_due_inr: string;
  status: DueStatus;
}

export interface ChitSchemeSummaryOut {
  id: string;
  organisation_id: string;
  branch_id: string | null;
  scheme_code: string;
  name: string;
  status: SchemeStatus;
  current_version_number: number;
  chit_value_inr: string;
  monthly_instalment_inr: string;
  duration_months: number;
  subscriber_count: number;
  enrolled_count: number;
  start_date: string;
  due_day_of_month: number;
  foreman_commission_percent: string;
  activated_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChitSchemeListOut {
  items: ChitSchemeSummaryOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface ChitSchemeDetailOut {
  id: string;
  organisation_id: string;
  branch_id: string | null;
  scheme_code: string;
  name: string;
  status: SchemeStatus;
  current_version_number: number;
  activated_at: string | null;
  closed_at: string | null;
  closure_reason: string | null;
  created_at: string;
  updated_at: string;
  current_version: ChitSchemeVersionOut;
  versions: ChitSchemeVersionOut[];
  enrolled_count: number;
  subscriptions: SchemeSubscriptionOut[];
  instalments: SchemeInstalmentOut[];
  dues_count: number;
}

export interface MemberSchemeCardOut {
  subscription_id: string;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  scheme_status: SchemeStatus;
  subscription_status: SubscriptionStatus;
  ticket_number: number;
  chit_value_inr: string;
  monthly_instalment_inr: string;
  duration_months: number;
  start_date: string;
  due_day_of_month: number;
  next_due_date: string | null;
  next_due_amount_inr: string | null;
  pending_dues_count: number;
  total_dues_count: number;
}

export interface MemberSchemeDetailOut {
  card: MemberSchemeCardOut;
  current_version: ChitSchemeVersionOut;
  dues: SubscriptionDueOut[];
}

export type PaymentMode = "UPI" | "BANK_TRANSFER" | "CASH";
export type SubmissionStatus =
  | "SUBMITTED"
  | "UNDER_VERIFICATION"
  | "APPROVED"
  | "REJECTED"
  | "REVERSED";
export type SubmittedByRole = "MEMBER" | "COLLECTION_AGENT";

export interface SubmittableDueOut {
  subscription_due_id: string;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  subscription_id: string;
  ticket_number: number;
  instalment_number: number;
  due_date: string;
  amount_due_inr: string;
  due_status: string;
  submitted_pending_inr: string;
  approved_paid_inr: string;
  remaining_submittable_inr: string;
}

export interface PaymentAllocationOut {
  id: string;
  subscription_due_id: string;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  ticket_number: number;
  instalment_number: number;
  due_date: string;
  allocated_amount_inr: string;
}

export interface PaymentProofFileOut {
  id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_hex: string;
  download_path: string;
  created_at: string;
}

export interface ProvisionalAckOut {
  issued: boolean;
  provisional_ack_number: string | null;
  disclaimer: string | null;
}

export interface PaymentSubmissionOut {
  id: string;
  organisation_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  collected_by_agent_id: string | null;
  collected_by_agent_name: string | null;
  submitted_by_user_id: string;
  submitted_by_role: SubmittedByRole;
  idempotency_key: string;
  submission_reference: string;
  payment_mode: PaymentMode;
  amount_inr: string;
  transaction_date: string;
  external_transaction_ref: string | null;
  bank_name: string | null;
  notes: string | null;
  status: SubmissionStatus;
  provisional_acknowledgement: ProvisionalAckOut;
  is_proof_required: boolean;
  verification_started_at: string | null;
  rejection_reason: string | null;
  allocations: PaymentAllocationOut[];
  proof_files: PaymentProofFileOut[];
  created_at: string;
  updated_at: string;
}

export interface PaymentSubmissionListOut {
  items: PaymentSubmissionOut[];
  total: number;
  page: number;
  page_size: number;
}

export type PaymentDecisionType = "APPROVE" | "REJECT" | "REVERSE";
export type ReceiptStatus = "ISSUED" | "CANCELLED_ON_REVERSAL";

export interface PaymentDecisionOut {
  id: string;
  payment_submission_id: string;
  decided_by_user_id: string;
  decision: PaymentDecisionType;
  reason: string | null;
  decided_at: string;
}

export interface ApprovedAllocationOut {
  id: string;
  subscription_due_id: string;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  ticket_number: number;
  instalment_number: number;
  due_date: string;
  allocated_amount_inr: string;
  is_reversed: boolean;
}

export interface PaymentReceiptOut {
  id: string;
  organisation_id: string;
  approved_payment_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  receipt_number: string;
  verification_code: string;
  amount_inr: string;
  payment_mode: PaymentMode;
  transaction_date: string;
  issued_at: string;
  status: ReceiptStatus;
  cancellation_reason: string | null;
  pdf_download_path: string;
  allocations: ApprovedAllocationOut[];
}

export interface PaymentReceiptListOut {
  items: PaymentReceiptOut[];
  total: number;
  total_issued_inr: string;
  page: number;
  page_size: number;
}

export interface PaymentReversalOut {
  id: string;
  approved_payment_id: string;
  reversal_reference: string;
  reversal_amount_inr: string;
  reason: string;
  adjustment_notes: string | null;
  reversed_by_user_id: string;
  reversed_at: string;
}

export interface ApprovedPaymentOut {
  id: string;
  organisation_id: string;
  payment_submission_id: string;
  submission_reference: string;
  member_id: string;
  member_code: string;
  member_name: string;
  collected_by_agent_id: string | null;
  collected_by_agent_name: string | null;
  approved_by_user_id: string;
  approved_at: string;
  payment_mode: PaymentMode;
  amount_inr: string;
  transaction_date: string;
  external_transaction_ref: string | null;
  provisional_ack_number: string | null;
  approval_remarks: string | null;
  is_reversed: boolean;
  reversed_at: string | null;
  receipt: PaymentReceiptOut | null;
  reversal: PaymentReversalOut | null;
  allocations: ApprovedAllocationOut[];
}

export interface ApprovedPaymentListOut {
  items: ApprovedPaymentOut[];
  total: number;
  total_active_inr: string;
  page: number;
  page_size: number;
}

export interface PaymentSubmissionReviewOut {
  submission: PaymentSubmissionOut;
  decisions: PaymentDecisionOut[];
  approved_payment: ApprovedPaymentOut | null;
}

export interface ApprovalActionResultOut {
  submission_status: SubmissionStatus;
  decision: PaymentDecisionOut;
  approved_payment: ApprovedPaymentOut | null;
}

export interface ReceiptVerificationOut {
  valid: boolean;
  receipt_number: string;
  verification_code: string;
  organisation_name: string;
  member_code: string;
  member_name: string;
  amount_inr: string;
  payment_mode: PaymentMode;
  transaction_date: string;
  issued_at: string;
  status: ReceiptStatus;
  cancellation_reason: string | null;
  allocations: ApprovedAllocationOut[];
}

export interface MemberNotificationOut {
  id: string;
  organisation_id: string;
  member_id: string;
  category: string;
  title: string;
  body: string;
  related_resource_type: string | null;
  related_resource_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface MemberNotificationListOut {
  items: MemberNotificationOut[];
  total: number;
  unread_count: number;
}

export interface MemberDashboardOut {
  organisation_id: string;
  organisation_name: string;
  member_id: string;
  member_code: string;
  full_name: string;
  mobile_number: string;
  assigned_agent: AgentSummaryOut | null;
  total_approved_paid_inr: string;
  total_pending_submitted_inr: string;
  total_outstanding_balance_inr: string;
  active_schemes_count: number;
  unread_notifications_count: number;
  upcoming_due: SubmittableDueOut | null;
  recent_receipts: PaymentReceiptOut[];
  recent_submissions: PaymentSubmissionOut[];
}

export interface MemberSupportOut {
  organisation_id: string;
  organisation_name: string;
  legal_name: string;
  registration_number: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  pincode: string | null;
  assigned_agent: AgentSummaryOut | null;
  platform_disclaimer: string;
}

export type CashHandoverStatus = "SUBMITTED" | "VERIFIED" | "DISCREPANCY" | "REJECTED";
export type HandoverMode = "OFFICE_CASH" | "BANK_DEPOSIT";
export type DiscrepancyType = "SHORTAGE" | "EXCESS" | "MISMATCH";
export type DiscrepancyStatus = "OPEN" | "ADJUSTED" | "RESOLVED";
export type SettlementStatus = "SETTLED" | "DISPUTED";

export interface EligibleCashSlipOut {
  payment_submission_id: string;
  submission_reference: string;
  provisional_ack_number: string | null;
  member_id: string;
  member_code: string;
  member_name: string;
  branch_id: string | null;
  branch_name: string | null;
  collected_by_agent_id: string;
  collected_by_agent_name: string;
  amount_inr: string;
  transaction_date: string;
  status: SubmissionStatus;
}

export interface CashHandoverItemOut {
  id: string;
  payment_submission_id: string;
  submission_reference: string;
  provisional_ack_number: string | null;
  member_code: string;
  member_name: string;
  amount_inr: string;
  transaction_date: string;
  submission_status: SubmissionStatus;
  is_active: boolean;
}

export interface CashHandoverOut {
  id: string;
  organisation_id: string;
  agent_id: string;
  agent_code: string;
  agent_name: string;
  branch_id: string | null;
  branch_name: string | null;
  handover_reference: string;
  handover_mode: HandoverMode;
  handover_date: string;
  expected_total_inr: string;
  reported_total_inr: string;
  verified_total_inr: string | null;
  status: CashHandoverStatus;
  agent_notes: string | null;
  verification_remarks: string | null;
  verified_by_user_id: string | null;
  verified_at: string | null;
  items: CashHandoverItemOut[];
  created_at: string;
}

export interface CashHandoverListOut {
  items: CashHandoverOut[];
  total: number;
  pending_total_inr: string;
  verified_total_inr: string;
}

export interface CashDiscrepancyHistoryOut {
  id: string;
  action: string;
  previous_status: DiscrepancyStatus | null;
  new_status: DiscrepancyStatus;
  notes: string;
  acted_by_user_id: string;
  acted_at: string;
}

export interface CashDiscrepancyOut {
  id: string;
  organisation_id: string;
  cash_handover_id: string;
  handover_reference: string;
  agent_id: string;
  agent_code: string;
  agent_name: string;
  discrepancy_reference: string;
  expected_amount_inr: string;
  actual_amount_inr: string;
  variance_amount_inr: string;
  discrepancy_type: DiscrepancyType;
  status: DiscrepancyStatus;
  reason: string;
  resolution_notes: string | null;
  resolved_by_user_id: string | null;
  resolved_at: string | null;
  history: CashDiscrepancyHistoryOut[];
  created_at: string;
}

export interface CashDiscrepancyListOut {
  items: CashDiscrepancyOut[];
  total: number;
  open_count: number;
}

export interface BankReconciliationOut {
  id: string;
  organisation_id: string;
  approved_payment_id: string;
  branch_id: string | null;
  reconciliation_reference: string;
  bank_statement_ref: string;
  bank_account_label: string | null;
  settled_amount_inr: string;
  settled_date: string;
  settlement_status: SettlementStatus;
  remarks: string | null;
  reconciled_by_user_id: string;
  reconciled_at: string;
}

export interface SettlementTrackingRowOut {
  approved_payment_id: string;
  submission_reference: string;
  receipt_number: string | null;
  member_code: string;
  member_name: string;
  branch_id: string | null;
  branch_name: string | null;
  payment_mode: PaymentMode;
  amount_inr: string;
  transaction_date: string;
  approved_at: string;
  is_reversed: boolean;
  settlement_tracking_status: string;
  bank_reconciliation: BankReconciliationOut | null;
  handover_reference: string | null;
}

export interface SettlementTrackingListOut {
  items: SettlementTrackingRowOut[];
  total: number;
  total_approved_inr: string;
  total_bank_settled_inr: string;
  unreconciled_count: number;
}

export interface ModeBreakdownOut {
  payment_mode: PaymentMode;
  transaction_count: number;
  total_inr: string;
}

export interface DailyCollectionRowOut {
  approved_payment_id: string;
  receipt_number: string | null;
  member_code: string;
  member_name: string;
  branch_name: string | null;
  agent_name: string | null;
  payment_mode: PaymentMode;
  amount_inr: string;
  transaction_date: string;
  settlement_status: string;
}

export interface DailyCollectionReportOut {
  report_date: string;
  branch_id: string | null;
  branch_name: string | null;
  total_transactions: number;
  total_collected_inr: string;
  mode_breakdown: ModeBreakdownOut[];
  rows: DailyCollectionRowOut[];
}

export interface MonthlyDayTrendOut {
  collection_date: string;
  transaction_count: number;
  total_inr: string;
}

export interface MonthlyCollectionReportOut {
  year: number;
  month: number;
  branch_id: string | null;
  branch_name: string | null;
  total_transactions: number;
  total_collected_inr: string;
  mode_breakdown: ModeBreakdownOut[];
  daily_breakdown: MonthlyDayTrendOut[];
}

export interface MemberOutstandingDueRowOut {
  member_id: string;
  member_code: string;
  member_name: string;
  mobile_number: string;
  branch_name: string | null;
  assigned_agent_name: string | null;
  unpaid_dues_count: number;
  total_due_inr: string;
  total_approved_paid_inr: string;
  outstanding_inr: string;
}

export interface MemberOutstandingDuesReportOut {
  as_of_date: string;
  branch_id: string | null;
  branch_name: string | null;
  total_members_with_dues: number;
  total_outstanding_inr: string;
  rows: MemberOutstandingDueRowOut[];
}

export interface SchemeCollectionRowOut {
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  branch_name: string | null;
  active_subscriptions: number;
  approved_transactions: number;
  collected_inr: string;
  reversed_inr: string;
}

export interface SchemeCollectionReportOut {
  from_date: string | null;
  to_date: string | null;
  branch_id: string | null;
  branch_name: string | null;
  total_collected_inr: string;
  rows: SchemeCollectionRowOut[];
}

export interface AgentCollectionRowOut {
  agent_id: string;
  agent_code: string;
  agent_name: string;
  branch_name: string | null;
  approved_collections_count: number;
  approved_collected_inr: string;
  pending_cash_slips_inr: string;
  verified_handover_inr: string;
  open_discrepancy_count: number;
}

export interface AgentCollectionReportOut {
  from_date: string | null;
  to_date: string | null;
  branch_id: string | null;
  branch_name: string | null;
  total_approved_inr: string;
  rows: AgentCollectionRowOut[];
}

export interface RejectedReversedRowOut {
  event_kind: "REJECTED_SUBMISSION" | "REVERSED_PAYMENT";
  reference_number: string;
  member_code: string;
  member_name: string;
  branch_name: string | null;
  payment_mode: PaymentMode;
  amount_inr: string;
  event_date: string;
  reason: string | null;
}

export interface RejectedReversedReportOut {
  from_date: string | null;
  to_date: string | null;
  branch_id: string | null;
  branch_name: string | null;
  rejected_count: number;
  rejected_total_inr: string;
  reversed_count: number;
  reversed_total_inr: string;
  rows: RejectedReversedRowOut[];
}

export interface ReceiptRegisterRowOut {
  receipt_id: string;
  receipt_number: string;
  verification_code: string;
  member_code: string;
  member_name: string;
  branch_name: string | null;
  payment_mode: PaymentMode;
  amount_inr: string;
  issued_date: string;
  status: ReceiptStatus;
  cancellation_reason: string | null;
}

export interface ReceiptRegisterReportOut {
  from_date: string | null;
  to_date: string | null;
  branch_id: string | null;
  branch_name: string | null;
  total_issued_count: number;
  total_issued_inr: string;
  total_cancelled_count: number;
  rows: ReceiptRegisterRowOut[];
}

export type AuctionMode = "COMPETITIVE_BID" | "LOTTERY_DRAW";
export type AuctionStatus = "SCHEDULED" | "COMPLETED" | "CANCELLED";
export type PayoutStatus =
  | "RECORDED"
  | "APPROVED_FOR_PAYOUT"
  | "BANK_PAID"
  | "REVERSED";

export interface EligibleSubscriberOut {
  subscription_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  ticket_number: number;
  is_prized: boolean;
  overdue_dues_count: number;
  overdue_amount_inr: string;
  is_eligible_strict: boolean;
}

export interface EligibleSubscribersResponseOut {
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  instalment_id: string;
  instalment_number: number;
  due_date: string;
  scheme_version_number: number;
  chit_value_inr: string;
  subscriber_count: number;
  foreman_commission_percent: string;
  min_bid_discount_percent: string;
  max_bid_discount_percent: string;
  min_bid_discount_inr: string;
  max_bid_discount_inr: string;
  already_auctioned: boolean;
  eligible_subscribers: EligibleSubscriberOut[];
}

export interface AuctionScheduleCycleOut {
  instalment_id: string;
  instalment_number: number;
  due_date: string;
  scheduled_amount_inr: string;
  auction_id: string | null;
  auction_reference: string | null;
  auction_status: AuctionStatus | null;
  winning_ticket_number: number | null;
  winning_member_name: string | null;
  net_payout_inr: string | null;
  per_ticket_dividend_inr: string | null;
}

export interface AuctionBidOut {
  id: string;
  subscription_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  ticket_number: number;
  bid_discount_percent: string;
  bid_discount_inr: string;
  is_winning_bid: boolean;
  remarks: string | null;
  entered_at: string;
}

export interface AuctionDividendAllocationOut {
  id: string;
  subscription_id: string;
  member_id: string;
  member_code: string;
  member_name: string;
  ticket_number: number;
  target_due_id: string | null;
  dividend_amount_inr: string;
  applied_to_next_due: boolean;
  reversed: boolean;
}

export interface PayoutHistoryOut {
  id: string;
  action: string;
  previous_status: PayoutStatus | null;
  new_status: PayoutStatus;
  notes: string;
  acted_by_user_id: string;
  acted_at: string;
}

export interface PrizePayoutOut {
  id: string;
  organisation_id: string;
  branch_id: string | null;
  branch_name: string | null;
  auction_id: string;
  auction_reference: string;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  instalment_number: number;
  winning_subscription_id: string;
  winning_ticket_number: number;
  winning_member_id: string;
  winning_member_code: string;
  winning_member_name: string;
  payout_reference: string;
  gross_chit_value_inr: string;
  bid_discount_inr: string;
  foreman_commission_inr: string;
  other_deductions_inr: string;
  net_payout_inr: string;
  status: PayoutStatus;
  surety_verified: boolean;
  surety_notes: string | null;
  surety_verified_at: string | null;
  approved_at: string | null;
  approval_notes: string | null;
  bank_transfer_ref: string | null;
  bank_transfer_mode: string | null;
  bank_paid_date: string | null;
  bank_paid_at: string | null;
  reversal_reason: string | null;
  reversed_at: string | null;
  history: PayoutHistoryOut[];
  created_at: string;
}

export interface PrizePayoutListOut {
  items: PrizePayoutOut[];
  total: number;
  pending_surety_count: number;
  approved_awaiting_bank_count: number;
  bank_paid_total_inr: string;
}

export interface ChitAuctionOut {
  id: string;
  organisation_id: string;
  branch_id: string | null;
  branch_name: string | null;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  scheme_version_id: string;
  instalment_id: string;
  instalment_number: number;
  auction_reference: string;
  auction_date: string;
  auction_mode: AuctionMode;
  status: AuctionStatus;
  winning_subscription_id: string;
  winning_member_id: string;
  winning_member_code: string;
  winning_member_name: string;
  winning_ticket_number: number;
  chit_value_inr: string;
  bid_discount_percent: string;
  bid_discount_inr: string;
  foreman_commission_percent: string;
  foreman_commission_inr: string;
  net_payout_inr: string;
  dividend_pool_inr: string;
  per_ticket_dividend_inr: string;
  dividend_remainder_inr: string;
  subscriber_count_snapshot: number;
  dividend_target_instalment_number: number | null;
  require_zero_overdue_applied: boolean;
  eligibility_waiver_reason: string | null;
  notes: string | null;
  recorded_at: string;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  latest_payout: PrizePayoutOut | null;
  bids: AuctionBidOut[];
  dividends: AuctionDividendAllocationOut[];
}

export interface ChitAuctionListOut {
  items: ChitAuctionOut[];
  total: number;
}

export interface MemberOwnAuctionItemOut {
  auction_id: string;
  auction_reference: string;
  scheme_id: string;
  scheme_code: string;
  scheme_name: string;
  instalment_number: number;
  auction_date: string;
  auction_mode: AuctionMode;
  auction_status: AuctionStatus;
  ticket_number: number;
  is_my_winning_ticket: boolean;
  per_ticket_dividend_inr: string;
  applied_to_next_due: boolean;
  my_payout_reference: string | null;
  my_payout_status: PayoutStatus | null;
  my_net_payout_inr: string | null;
  my_bank_transfer_ref: string | null;
}

export interface MemberOwnAuctionSummaryOut {
  total_dividends_credited_inr: string;
  won_auctions_count: number;
  items: MemberOwnAuctionItemOut[];
}

export interface SchemeAuctionReportRowOut {
  auction_id: string;
  auction_reference: string;
  scheme_code: string;
  scheme_name: string;
  instalment_number: number;
  auction_date: string;
  auction_mode: AuctionMode;
  status: AuctionStatus;
  winning_member_code: string;
  winning_member_name: string;
  winning_ticket_number: number;
  bid_discount_inr: string;
  foreman_commission_inr: string;
  per_ticket_dividend_inr: string;
  net_payout_inr: string;
  payout_status: PayoutStatus | null;
}

export interface SchemeAuctionReportOut {
  scheme_id: string | null;
  branch_id: string | null;
  total_auctions: number;
  total_net_payouts_inr: string;
  total_foreman_commission_inr: string;
  total_dividends_distributed_inr: string;
  rows: SchemeAuctionReportRowOut[];
}

export interface CompanyBrandingOut {
  organisation_id: string;
  organisation_name: string;
  legal_name: string;
  brand_display_name: string | null;
  brand_tagline: string | null;
  primary_color_hex: string;
  secondary_color_hex: string;
  logo_url: string | null;
  subscription_plan: string;
  pilot_max_members: number;
  pilot_max_schemes: number;
  data_export_enabled: boolean;
  subscription?: AdminSubscriptionSummaryOut;
}
