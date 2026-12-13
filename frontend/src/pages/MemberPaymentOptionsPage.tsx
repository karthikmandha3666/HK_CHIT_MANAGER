import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type { MemberDashboardOut, MemberSupportOut } from "../types/api";

export function MemberPaymentOptionsPage() {
  const { token, activeOrganisationId } = useAuth();
  const [dashboard, setDashboard] = useState<MemberDashboardOut | null>(null);
  const [support, setSupport] = useState<MemberSupportOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    void Promise.all([
      apiRequest<MemberDashboardOut>("/member/dashboard", {
        token,
        companyId: activeOrganisationId,
      }),
      apiRequest<MemberSupportOut>("/member/support", {
        token,
        companyId: activeOrganisationId,
      }),
    ])
      .then(([dash, sup]) => {
        setDashboard(dash);
        setSupport(sup);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Unable to load payment instructions.");
      })
      .finally(() => setLoading(false));
  }, [token, activeOrganisationId]);

  return (
    <MobilePortalShell
      portalLabel={support?.organisation_name ?? "Member Portal"}
      title="Payment Options"
      subtitle="Pay your chit company directly and submit your transaction proof for verification."
      backTo="/member/dashboard"
    >
      {error && <ErrorBanner message={error} />}
      <InfoBanner
        tone="info"
        message="HK Chit Manager does not hold funds or process online gateways. Always pay directly to your chit company and submit proof for an official receipt."
      />

      {loading ? (
        <LoadingState label="Loading payment instructions..." />
      ) : (
        <div className="flex flex-col gap-4">
          {dashboard?.upcoming_due && (
            <section className="rounded-xl bg-primary text-on-primary p-4 shadow-sm flex items-center justify-between gap-3">
              <div>
                <span className="text-label-sm uppercase tracking-wider text-inverse-primary block">
                  Recommended Due Amount
                </span>
                <strong className="font-headline text-headline-lg tabular-nums">
                  {formatInr(dashboard.upcoming_due.remaining_submittable_inr)}
                </strong>
                <span className="text-body-sm text-inverse-primary block">
                  {dashboard.upcoming_due.scheme_code} · Inst #
                  {dashboard.upcoming_due.instalment_number} (Due{" "}
                  {formatDateShort(dashboard.upcoming_due.due_date)})
                </span>
              </div>
              <Link
                to="/member/payments/submit"
                className="px-3.5 py-2 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold shrink-0"
              >
                Submit Proof
              </Link>
            </section>
          )}

          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <h2 className="font-headline text-headline-sm text-on-surface">
              1. UPI App Transfer
            </h2>
            <p className="text-body-sm text-on-surface-variant">
              Transfer directly to {support?.organisation_name ?? "your company"}&apos;s
              official UPI handle using GPay, PhonePe, Paytm, or BHIM, note the
              12-digit UTR / Ref ID, and upload the screenshot.
            </p>
            <Link
              to="/member/payments/submit"
              className="mt-1 inline-flex justify-center py-2.5 px-4 rounded-lg bg-primary text-on-primary text-label-md font-semibold"
            >
              Submit UPI UTR &amp; Proof
            </Link>
          </section>

          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <h2 className="font-headline text-headline-sm text-on-surface">
              2. Bank Transfer (NEFT / IMPS / RTGS)
            </h2>
            <p className="text-body-sm text-on-surface-variant">
              Send funds to the company&apos;s designated bank account (confirm
              account details via company office phone:{" "}
              <strong className="font-mono text-on-surface">
                {support?.contact_phone ?? "Registered office"}
              </strong>
              ) and upload your bank reference receipt.
            </p>
            <Link
              to="/member/payments/submit"
              className="mt-1 inline-flex justify-center py-2.5 px-4 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low"
            >
              Submit Bank Transfer Proof
            </Link>
          </section>

          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <h2 className="font-headline text-headline-sm text-on-surface">
              3. Cash via Assigned Collection Agent
            </h2>
            <p className="text-body-sm text-on-surface-variant">
              {support?.assigned_agent
                ? `Your assigned collection agent is ${support.assigned_agent.full_name} (${support.assigned_agent.mobile_number}). Collect a provisional cash slip reference and verify final receipt here after Company Admin approval.`
                : "If you pay cash at the branch or via a collection agent, ensure a provisional cash acknowledgement is logged and await Company Admin approval."}
            </p>
          </section>
        </div>
      )}
    </MobilePortalShell>
  );
}
