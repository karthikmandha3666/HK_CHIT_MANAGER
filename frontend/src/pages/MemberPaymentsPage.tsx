import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchPrivateProofBlob } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type {
  PaymentSubmissionListOut,
  PaymentSubmissionOut,
  SubmissionStatus,
} from "../types/api";

export function MemberPaymentsPage() {
  const { token, activeOrganisationId } = useAuth();
  const [data, setData] = useState<PaymentSubmissionListOut | null>(null);
  const [statusFilter, setStatusFilter] = useState<SubmissionStatus | "ALL">(
    "ALL",
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadHistory = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ page: "1", page_size: "30" });
    if (statusFilter !== "ALL") qs.set("status", statusFilter);
    try {
      const res = await apiRequest<PaymentSubmissionListOut>(
        `/member/payment-submissions?${qs.toString()}`,
        { token, companyId: activeOrganisationId },
      );
      setData(res);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load payment submission history." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, statusFilter]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const openProof = async (downloadPath: string, filename: string) => {
    if (!token || !activeOrganisationId) return;
    try {
      const blob = await fetchPrivateProofBlob(downloadPath, {
        token,
        companyId: activeOrganisationId,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.target = "_blank";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to access payment proof." });
      }
    }
  };

  const items: PaymentSubmissionOut[] = data?.items ?? [];

  return (
    <MobilePortalShell
      portalLabel="Member Portal"
      title="Payment Submissions & Status"
      subtitle="Track your submitted UPI, bank transfer, and provisional cash collections."
      backTo="/member/profile"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-body-sm text-on-surface-variant">
          {data?.total ?? 0} total submissions
        </span>
        <Link
          to="/member/payments/submit"
          className="px-3.5 py-2 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold"
        >
          + Submit Payment
        </Link>
      </div>

      <InfoBanner
        tone="info"
        message="Official receipts are generated only after independent Company Admin verification in Phase 5."
      />

      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {(
          ["ALL", "SUBMITTED", "UNDER_VERIFICATION", "APPROVED", "REJECTED"] as const
        ).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setStatusFilter(tab)}
            className={`px-3 py-1.5 rounded-full text-label-md font-semibold shrink-0 cursor-pointer ${
              statusFilter === tab
                ? "bg-primary text-on-primary"
                : "bg-surface-container-lowest border border-outline-variant text-on-surface-variant"
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {loading ? (
        <LoadingState label="Loading submission history..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No payment submissions yet"
          description="Submit your UPI screenshot or bank transfer reference for verification."
          action={
            <Link
              to="/member/payments/submit"
              className="px-4 py-2 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold"
            >
              Submit Payment Proof
            </Link>
          }
        />
      ) : (
        <div className="flex flex-col gap-3">
          {items.map((sub) => (
            <article
              key={sub.id}
              className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="font-mono text-mono-md font-semibold text-primary block">
                    {sub.submission_reference}
                  </span>
                  <span className="text-body-sm text-on-surface-variant">
                    {formatDateShort(sub.transaction_date)} • {sub.payment_mode}
                    {sub.external_transaction_ref
                      ? ` (${sub.external_transaction_ref})`
                      : ""}
                  </span>
                </div>
                <div className="text-right shrink-0">
                  <span className="text-title-md font-semibold text-on-surface tabular-nums block">
                    {formatInr(sub.amount_inr)}
                  </span>
                  <StatusBadge status={sub.status} />
                </div>
              </div>

              {sub.allocations.length > 0 && (
                <div className="bg-surface-container-low/60 rounded p-2.5 text-body-sm flex flex-col gap-1">
                  {sub.allocations.map((a) => (
                    <div
                      key={a.id}
                      className="flex items-center justify-between gap-2"
                    >
                      <span className="text-on-surface-variant">
                        {a.scheme_name} • #{a.instalment_number}
                      </span>
                      <span className="font-semibold tabular-nums text-on-surface">
                        {formatInr(a.allocated_amount_inr)}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {sub.provisional_acknowledgement.issued && (
                <div className="p-2.5 rounded bg-warning-container/40 border border-warning/30 text-body-sm">
                  <strong className="font-mono">
                    {sub.provisional_acknowledgement.provisional_ack_number}
                  </strong>
                  <span className="block text-on-surface-variant">
                    {sub.provisional_acknowledgement.disclaimer}
                  </span>
                </div>
              )}

              {sub.proof_files.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {sub.proof_files.map((pf) => (
                    <button
                      key={pf.id}
                      type="button"
                      onClick={() =>
                        void openProof(pf.download_path, pf.original_filename)
                      }
                      className="px-2.5 py-1 rounded border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                    >
                      Download Proof ({pf.original_filename})
                    </button>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </MobilePortalShell>
  );
}
