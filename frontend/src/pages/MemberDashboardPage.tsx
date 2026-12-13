import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import {
  IconBell,
  IconCheckShield,
  IconGavel,
  IconReceipt,
  IconSchemes,
  IconSupport,
} from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchAuthorizedBlob } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type { MemberDashboardOut } from "../types/api";

export function MemberDashboardPage() {
  const { token, activeOrganisationId } = useAuth();
  const [data, setData] = useState<MemberDashboardOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    void apiRequest<MemberDashboardOut>("/member/dashboard", {
      token,
      companyId: activeOrganisationId,
    })
      .then(setData)
      .catch((err) => {
        setError(
          err instanceof ApiError
            ? { code: err.code, message: err.message }
            : { message: "Unable to load your member dashboard." },
        );
      })
      .finally(() => setLoading(false));
  }, [token, activeOrganisationId]);

  const handleDownloadPdf = async (pdfPath: string, receiptNo: string) => {
    if (!token || !activeOrganisationId) return;
    try {
      const blob = await fetchAuthorizedBlob(pdfPath, {
        token,
        companyId: activeOrganisationId,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${receiptNo}.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to download receipt PDF." },
      );
    }
  };

  return (
    <MobilePortalShell
      portalLabel={data?.organisation_name ?? "Member Portal"}
      title={data ? `Welcome, ${data.full_name}` : "Member Dashboard"}
      subtitle={data ? `Member ID: ${data.member_code} · ${data.mobile_number}` : "Your personal chit fund overview"}
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}

      {loading ? (
        <LoadingState label="Loading your chit dashboard..." />
      ) : !data ? (
        <EmptyState
          title="Member dashboard unavailable"
          description="Verify your active membership in Company Selector."
        />
      ) : (
        <div className="flex flex-col gap-4">
          {data.unread_notifications_count > 0 && (
            <Link
              to="/member/notifications"
              className="p-3 rounded-xl bg-secondary-container/40 border border-secondary/40 flex items-center justify-between gap-2 text-on-secondary-container"
            >
              <div className="flex items-center gap-2 text-body-sm font-semibold">
                <IconBell className="w-4 h-4 shrink-0" />
                <span>
                  You have {data.unread_notifications_count} unread payment{" "}
                  {data.unread_notifications_count === 1 ? "alert" : "alerts"}
                </span>
              </div>
              <span className="text-label-md font-semibold underline">
                View Alerts
              </span>
            </Link>
          )}

          {/* Hero Dark Navy Card matching Stitch member_dashboard/code.html */}
          <section className="rounded-2xl bg-primary text-on-primary p-5 shadow-md flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-label-md uppercase tracking-wider text-inverse-primary">
                Next Instalment Due
              </span>
              {data.upcoming_due && (
                <span className="px-2.5 py-0.5 rounded-full bg-secondary text-on-secondary text-label-sm font-semibold">
                  {data.upcoming_due.scheme_code} · #{data.upcoming_due.instalment_number}
                </span>
              )}
            </div>

            {data.upcoming_due ? (
              <>
                <div>
                  <strong className="font-headline text-display-sm tabular-nums block">
                    {formatInr(data.upcoming_due.remaining_submittable_inr)}
                  </strong>
                  <span className="text-body-sm text-inverse-primary block mt-0.5">
                    {data.upcoming_due.scheme_name} · Ticket #{data.upcoming_due.ticket_number} ·
                    Due {formatDateShort(data.upcoming_due.due_date)}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2.5 pt-1">
                  <Link
                    to="/member/payment-options"
                    className="py-2.5 px-3 rounded-lg bg-secondary text-on-secondary text-center text-label-md font-semibold hover:opacity-95"
                  >
                    Payment Options
                  </Link>
                  <Link
                    to="/member/payments/submit"
                    className="py-2.5 px-3 rounded-lg bg-on-primary/15 border border-on-primary/25 text-on-primary text-center text-label-md font-semibold hover:bg-on-primary/25"
                  >
                    Upload Proof
                  </Link>
                </div>
              </>
            ) : (
              <div>
                <strong className="font-headline text-headline-md block">
                  No Unpaid Dues Pending
                </strong>
                <span className="text-body-sm text-inverse-primary block mt-1">
                  All active instalments are settled or pending company admin review.
                </span>
              </div>
            )}
          </section>

          {/* Approved Paid vs Outstanding Balance */}
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 shadow-sm">
              <span className="text-label-sm text-on-surface-variant block">
                Approved Paid
              </span>
              <strong className="font-headline text-headline-md tabular-nums text-success block mt-1">
                {formatInr(data.total_approved_paid_inr)}
              </strong>
              <span className="text-body-sm text-on-surface-variant block mt-0.5">
                {data.active_schemes_count} active{" "}
                {data.active_schemes_count === 1 ? "scheme" : "schemes"}
              </span>
            </div>

            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 shadow-sm">
              <span className="text-label-sm text-on-surface-variant block">
                Outstanding Balance
              </span>
              <strong className="font-headline text-headline-md tabular-nums text-on-surface block mt-1">
                {formatInr(data.total_outstanding_balance_inr)}
              </strong>
              <span className="text-body-sm text-warning block mt-0.5">
                Pending review: {formatInr(data.total_pending_submitted_inr)}
              </span>
            </div>
          </div>

          {/* Clear Submitted vs Approved disclaimer */}
          <div className="p-3 rounded-xl bg-surface-container-low border border-outline-variant/50 text-body-sm text-on-surface-variant flex items-start gap-2">
            <IconCheckShield className="w-4 h-4 text-secondary shrink-0 mt-0.5" />
            <span>
              Only <strong>Company Admin Approved</strong> payments reduce your
              outstanding balance and issue official PDF receipts.
            </span>
          </div>

          {/* 4-Button Quick Actions */}
          <section className="flex flex-col gap-2">
            <h2 className="font-headline text-headline-sm text-on-surface">
              Quick Actions
            </h2>
            <div className="grid grid-cols-2 gap-2.5">
              <Link
                to="/member/schemes"
                className="p-3 rounded-xl bg-surface-container-lowest border border-outline-variant/50 flex items-center gap-2.5 text-primary font-semibold text-label-md hover:bg-surface-container-low"
              >
                <IconSchemes className="w-4 h-4 text-secondary" />
                My Chit Schemes
              </Link>
              <Link
                to="/member/payments"
                className="p-3 rounded-xl bg-surface-container-lowest border border-outline-variant/50 flex items-center gap-2.5 text-primary font-semibold text-label-md hover:bg-surface-container-low"
              >
                <IconCheckShield className="w-4 h-4 text-secondary" />
                Payment Status
              </Link>
              <Link
                to="/member/receipts"
                className="p-3 rounded-xl bg-surface-container-lowest border border-outline-variant/50 flex items-center gap-2.5 text-primary font-semibold text-label-md hover:bg-surface-container-low"
              >
                <IconReceipt className="w-4 h-4 text-secondary" />
                My Receipts
              </Link>
              <Link
                to="/member/support"
                className="p-3 rounded-xl bg-surface-container-lowest border border-outline-variant/50 flex items-center gap-2.5 text-primary font-semibold text-label-md hover:bg-surface-container-low"
              >
                <IconSupport className="w-4 h-4 text-secondary" />
                Help &amp; Support
              </Link>
              <Link
                to="/member/auctions"
                className="col-span-2 p-3 rounded-xl bg-surface-container-lowest border border-outline-variant/50 flex items-center gap-2.5 text-primary font-semibold text-label-md hover:bg-surface-container-low"
              >
                <IconGavel className="w-4 h-4 text-secondary" />
                My Auctions &amp; Dividends
              </Link>
            </div>
          </section>

          {/* Recent Official Receipts */}
          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-sm text-on-surface">
                Recent Official Receipts
              </h2>
              <Link
                to="/member/receipts"
                className="text-label-md font-semibold text-secondary underline"
              >
                View All
              </Link>
            </div>
            {data.recent_receipts.length === 0 ? (
              <p className="text-body-sm text-on-surface-variant">
                No verified receipts issued yet. Receipts appear here once your
                submissions are approved by {data.organisation_name}.
              </p>
            ) : (
              data.recent_receipts.map((rcpt) => (
                <div
                  key={rcpt.id}
                  className="p-3 rounded-lg bg-surface-container-low/70 border border-outline-variant/40 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <span className="font-mono text-mono-sm font-semibold text-primary block truncate">
                      {rcpt.receipt_number}
                    </span>
                    <span className="text-body-sm text-on-surface-variant block">
                      {formatInr(rcpt.amount_inr)} · {formatDateShort(rcpt.transaction_date)}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <StatusBadge status={rcpt.status} />
                    <button
                      type="button"
                      onClick={() =>
                        void handleDownloadPdf(rcpt.pdf_download_path, rcpt.receipt_number)
                      }
                      className="px-2.5 py-1 rounded bg-primary text-on-primary text-label-sm font-semibold cursor-pointer"
                    >
                      PDF
                    </button>
                  </div>
                </div>
              ))
            )}
          </section>
        </div>
      )}
    </MobilePortalShell>
  );
}
