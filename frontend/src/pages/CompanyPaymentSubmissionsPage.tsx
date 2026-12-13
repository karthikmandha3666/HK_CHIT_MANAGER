import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CompanyWorkspaceShell,
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconCheckShield, IconReceipt } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchAuthorizedBlob, fetchPrivateProofBlob } from "../lib/apiClient";
import { formatDateShort, formatDateTime, formatInr } from "../lib/formatters";
import type {
  ApprovalActionResultOut,
  PaymentMode,
  PaymentSubmissionListOut,
  PaymentSubmissionOut,
  PaymentSubmissionReviewOut,
  SubmissionStatus,
} from "../types/api";

export function CompanyPaymentSubmissionsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [data, setData] = useState<PaymentSubmissionListOut | null>(null);
  const [statusFilter, setStatusFilter] = useState<SubmissionStatus | "ALL">(
    "ALL",
  );
  const [modeFilter, setModeFilter] = useState<PaymentMode | "ALL">("ALL");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [notice, setNotice] = useState<string | null>(null);

  const [reviewDetail, setReviewDetail] = useState<PaymentSubmissionReviewOut | null>(null);
  const [reviewLoading, setReviewLoading] = useState(false);

  const [actionMode, setActionMode] = useState<"APPROVE" | "REJECT" | null>(null);
  const [actionTarget, setActionTarget] = useState<PaymentSubmissionOut | null>(null);
  const [remarksOrReason, setRemarksOrReason] = useState("");

  const loadSubmissions = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ page: "1", page_size: "30" });
    if (statusFilter !== "ALL") qs.set("status", statusFilter);
    if (modeFilter !== "ALL") qs.set("payment_mode", modeFilter);
    try {
      const res = await apiRequest<PaymentSubmissionListOut>(
        `/company/payment-submissions?${qs.toString()}`,
        { token, companyId: activeOrganisationId },
      );
      setData(res);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load payment submissions." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, statusFilter, modeFilter]);

  useEffect(() => {
    void loadSubmissions();
  }, [loadSubmissions]);

  const loadReviewDetail = async (submissionId: string) => {
    if (!token || !activeOrganisationId) return;
    setReviewLoading(true);
    setError(null);
    try {
      const detail = await apiRequest<PaymentSubmissionReviewOut>(
        `/company/payment-submissions/${submissionId}/review`,
        { token, companyId: activeOrganisationId },
      );
      setReviewDetail(detail);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to load submission verification detail." },
      );
    } finally {
      setReviewLoading(false);
    }
  };

  const handleStartVerification = async (submissionId: string) => {
    if (!token || !activeOrganisationId) return;
    setBusyId(submissionId);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<PaymentSubmissionOut>(
        `/company/payment-submissions/${submissionId}/start-verification`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
        },
      );
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.id === updated.id ? updated : item,
              ),
            }
          : prev,
      );
      setNotice(
        `${updated.submission_reference} moved to UNDER_VERIFICATION.`,
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to update submission status." });
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleConfirmDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !actionTarget || !actionMode) return;
    setBusyId(actionTarget.id);
    setError(null);
    setNotice(null);
    try {
      const endpoint =
        actionMode === "APPROVE"
          ? `/company/payment-submissions/${actionTarget.id}/approve`
          : `/company/payment-submissions/${actionTarget.id}/reject`;
      const body =
        actionMode === "APPROVE"
          ? { approval_remarks: remarksOrReason.trim() || null }
          : { rejection_reason: remarksOrReason.trim() };

      const res = await apiRequest<ApprovalActionResultOut>(endpoint, {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body,
      });

      if (actionMode === "APPROVE") {
        setNotice(
          `Approved ${actionTarget.submission_reference}. Official receipt ${res.approved_payment?.receipt?.receipt_number ?? ""} issued.`,
        );
      } else {
        setNotice(
          `Rejected ${actionTarget.submission_reference}. No receipt or ledger transaction was created.`,
        );
      }

      const targetId = actionTarget.id;
      setActionMode(null);
      setActionTarget(null);
      setRemarksOrReason("");
      await loadSubmissions();
      if (reviewDetail?.submission.id === targetId) {
        await loadReviewDetail(targetId);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: `Unable to ${actionMode.toLowerCase()} submission.` },
      );
    } finally {
      setBusyId(null);
    }
  };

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
        setError({ message: "Unable to download private proof file." });
      }
    }
  };

  const downloadReceiptPdf = async (pdfPath: string, receiptNo: string) => {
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

  const items = data?.items ?? [];

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Payment Verification Queue"
      subtitle="Independently verify member payment proofs and agent cash handovers before issuing final company receipts."
      actions={
        <Link
          to="/company/receipts"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-outline-variant bg-surface-container-lowest text-primary text-label-md font-semibold hover:bg-surface-container-low"
        >
          <IconReceipt className="w-4 h-4" />
          Official Receipts &amp; Ledger
        </Link>
      }
    >
      <InfoBanner
        tone="info"
        message="Company Admin Verification: Only approved submissions enter the financial ledger and generate sequential official receipts. Rejected submissions create zero ledger entries."
      />

      <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {(
            ["ALL", "SUBMITTED", "UNDER_VERIFICATION", "APPROVED", "REJECTED", "REVERSED"] as const
          ).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
                statusFilter === st
                  ? "bg-primary text-on-primary"
                  : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
        <select
          value={modeFilter}
          onChange={(e) => setModeFilter(e.target.value as PaymentMode | "ALL")}
          className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
        >
          <option value="ALL">All Methods</option>
          <option value="UPI">UPI</option>
          <option value="BANK_TRANSFER">BANK_TRANSFER</option>
          <option value="CASH">CASH (Agent)</option>
        </select>
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {actionTarget && actionMode && (
        <form
          onSubmit={handleConfirmDecision}
          className={`bg-surface-container-lowest rounded-xl border-2 p-5 shadow-md flex flex-col gap-3 ${
            actionMode === "APPROVE" ? "border-success/50" : "border-error/50"
          }`}
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-headline text-headline-sm text-on-surface">
                {actionMode === "APPROVE"
                  ? `Approve Payment & Issue Official Receipt — ${actionTarget.submission_reference}`
                  : `Reject Payment Submission — ${actionTarget.submission_reference}`}
              </h2>
              <p className="text-body-sm text-on-surface-variant mt-0.5">
                Member: <strong>{actionTarget.member_name}</strong> ({actionTarget.member_code}) ·{" "}
                <strong className="tabular-nums">{formatInr(actionTarget.amount_inr)}</strong> via{" "}
                {actionTarget.payment_mode}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setActionMode(null);
                setActionTarget(null);
                setRemarksOrReason("");
              }}
              className="text-label-md text-on-surface-variant hover:text-on-surface cursor-pointer"
            >
              Cancel
            </button>
          </div>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold text-on-surface">
              {actionMode === "APPROVE"
                ? "Verification Remarks (Optional)"
                : "Mandatory Rejection Reason"}
            </span>
            <input
              type="text"
              required={actionMode === "REJECT"}
              minLength={actionMode === "REJECT" ? 3 : undefined}
              value={remarksOrReason}
              onChange={(e) => setRemarksOrReason(e.target.value)}
              placeholder={
                actionMode === "APPROVE"
                  ? "e.g., UTR verified against bank statement"
                  : "e.g., Screenshot amount mismatch / UTR not found"
              }
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setActionMode(null);
                setActionTarget(null);
                setRemarksOrReason("");
              }}
              className="px-3.5 py-2 rounded-lg border border-outline-variant text-label-md font-semibold cursor-pointer"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={busyId === actionTarget.id}
              className={`px-4 py-2 rounded-lg text-label-md font-semibold text-white disabled:opacity-60 cursor-pointer ${
                actionMode === "APPROVE" ? "bg-success" : "bg-error"
              }`}
            >
              {busyId === actionTarget.id
                ? "Processing..."
                : actionMode === "APPROVE"
                  ? "Confirm Approval & Generate Receipt"
                  : "Confirm Rejection"}
            </button>
          </div>
        </form>
      )}

      {reviewLoading ? (
        <LoadingState label="Loading evidence & decision audit..." />
      ) : reviewDetail ? (
        <section className="bg-surface-container-lowest rounded-xl border border-secondary/50 p-5 shadow-sm flex flex-col gap-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <IconCheckShield className="w-5 h-5 text-secondary" />
                <h2 className="font-headline text-headline-sm text-on-surface">
                  Submission Review: {reviewDetail.submission.submission_reference}
                </h2>
                <StatusBadge status={reviewDetail.submission.status} />
              </div>
              <p className="text-body-sm text-on-surface-variant mt-1">
                {reviewDetail.submission.member_name} ({reviewDetail.submission.member_code}) ·{" "}
                {reviewDetail.submission.payment_mode} ·{" "}
                <strong className="tabular-nums">
                  {formatInr(reviewDetail.submission.amount_inr)}
                </strong>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setReviewDetail(null)}
              className="text-label-md text-primary underline cursor-pointer"
            >
              Close Review
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-3.5 rounded-lg bg-surface-container-low/70 border border-outline-variant/40 flex flex-col gap-1.5">
              <strong className="text-label-md text-on-surface">
                Proposed Due Allocations
              </strong>
              {reviewDetail.submission.allocations.map((a) => (
                <div key={a.id} className="flex justify-between text-body-sm">
                  <span>
                    {a.scheme_code} · Ticket #{a.ticket_number} · Inst #{a.instalment_number} (
                    {formatDateShort(a.due_date)})
                  </span>
                  <strong className="tabular-nums">{formatInr(a.allocated_amount_inr)}</strong>
                </div>
              ))}
            </div>

            <div className="p-3.5 rounded-lg bg-surface-container-low/70 border border-outline-variant/40 flex flex-col gap-1.5">
              <strong className="text-label-md text-on-surface">
                Verification Decision History &amp; Receipt
              </strong>
              {reviewDetail.decisions.length === 0 ? (
                <span className="text-body-sm text-on-surface-variant">
                  No approval or rejection decision recorded yet.
                </span>
              ) : (
                reviewDetail.decisions.map((d) => (
                  <div key={d.id} className="text-body-sm">
                    <strong>{d.decision}</strong> at {formatDateTime(d.decided_at)}
                    {d.reason ? ` — "${d.reason}"` : ""}
                  </div>
                ))
              )}
              {reviewDetail.approved_payment?.receipt && (
                <div className="mt-2 pt-2 border-t border-outline-variant/40 flex items-center justify-between gap-2">
                  <span className="font-mono text-mono-sm text-primary">
                    {reviewDetail.approved_payment.receipt.receipt_number} (
                    {reviewDetail.approved_payment.receipt.status})
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      void downloadReceiptPdf(
                        reviewDetail.approved_payment!.receipt!.pdf_download_path,
                        reviewDetail.approved_payment!.receipt!.receipt_number,
                      )
                    }
                    className="px-2.5 py-1 rounded bg-primary text-on-primary text-label-sm font-semibold cursor-pointer"
                  >
                    Download PDF
                  </button>
                </div>
              )}
            </div>
          </div>
        </section>
      ) : null}

      {loading ? (
        <LoadingState label="Loading submitted payment entries..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No payment submissions match filters"
          description="Member UPI/bank submissions and agent cash collections will appear here."
        />
      ) : (
        <ResponsiveListView
          items={items}
          renderMobileCard={(sub) => {
            const canDecide =
              sub.status === "SUBMITTED" || sub.status === "UNDER_VERIFICATION";
            return (
              <div key={sub.id} className="p-4 flex flex-col gap-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-body-sm font-semibold text-secondary">
                        {sub.submission_reference}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-surface-container-high text-primary text-label-sm font-semibold">
                        {sub.payment_mode}
                      </span>
                    </div>
                    <span className="text-title-md font-semibold text-on-surface block mt-0.5 truncate">
                      {sub.member_name} ({sub.member_code})
                    </span>
                    <span className="font-mono text-body-sm text-on-surface-variant block">
                      {formatDateShort(sub.transaction_date)} ·{" "}
                      {sub.external_transaction_ref ||
                        sub.provisional_acknowledgement
                          .provisional_ack_number ||
                        "—"}
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="font-headline text-title-md font-semibold text-on-surface tabular-nums block">
                      {formatInr(sub.amount_inr)}
                    </span>
                    <div className="mt-1">
                      <StatusBadge status={sub.status} />
                    </div>
                  </div>
                </div>
                {sub.proof_files.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {sub.proof_files.map((pf) => (
                      <button
                        key={pf.id}
                        type="button"
                        onClick={() =>
                          void openProof(pf.download_path, pf.original_filename)
                        }
                        className="text-left text-label-md text-secondary underline cursor-pointer"
                      >
                        Proof: {pf.original_filename}
                      </button>
                    ))}
                  </div>
                )}
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => void loadReviewDetail(sub.id)}
                    className="min-h-[40px] px-3 py-2 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                  >
                    Inspect
                  </button>
                  {sub.status === "SUBMITTED" && (
                    <button
                      type="button"
                      disabled={busyId === sub.id}
                      onClick={() => void handleStartVerification(sub.id)}
                      className="min-h-[40px] px-3 py-2 rounded-lg border border-outline-variant text-on-surface text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                    >
                      Mark Under Verification
                    </button>
                  )}
                  {canDecide && (
                    <>
                      <button
                        type="button"
                        disabled={busyId === sub.id}
                        onClick={() => {
                          setActionTarget(sub);
                          setActionMode("APPROVE");
                          setRemarksOrReason("");
                        }}
                        className="min-h-[44px] px-3 py-2 rounded-lg bg-success text-white text-label-md font-semibold hover:opacity-90 cursor-pointer"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={busyId === sub.id}
                        onClick={() => {
                          setActionTarget(sub);
                          setActionMode("REJECT");
                          setRemarksOrReason("");
                        }}
                        className="min-h-[44px] px-3 py-2 rounded-lg border border-error/50 text-error text-label-md font-semibold hover:bg-error-container/40 cursor-pointer"
                      >
                        Reject
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          }}
          renderDesktopTable={() => (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Reference
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Member
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Method &amp; UTR / Slip
                  </th>
                  <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                    Amount
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Proof
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Status
                  </th>
                  <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                    Verification Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/40">
                {items.map((sub) => {
                  const canDecide =
                    sub.status === "SUBMITTED" || sub.status === "UNDER_VERIFICATION";
                  return (
                    <tr key={sub.id}>
                      <td className="py-3.5 px-4 font-mono text-mono-md font-semibold text-primary whitespace-nowrap">
                        {sub.submission_reference}
                        <span className="block font-sans text-body-sm font-normal text-on-surface-variant">
                          {formatDateShort(sub.transaction_date)}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-semibold text-on-surface block">
                          {sub.member_name}
                        </span>
                        <span className="font-mono text-body-sm text-on-surface-variant">
                          {sub.member_code}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-body-sm">
                        <span className="font-semibold text-on-surface block">
                          {sub.payment_mode}
                        </span>
                        <span className="font-mono text-on-surface-variant">
                          {sub.external_transaction_ref ||
                            sub.provisional_acknowledgement
                              .provisional_ack_number ||
                            "—"}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right font-semibold tabular-nums text-on-surface whitespace-nowrap">
                        {formatInr(sub.amount_inr)}
                      </td>
                      <td className="py-3.5 px-4">
                        {sub.proof_files.length === 0 ? (
                          <span className="text-body-sm text-on-surface-variant">
                            None
                          </span>
                        ) : (
                          <div className="flex flex-col gap-1">
                            {sub.proof_files.map((pf) => (
                              <button
                                key={pf.id}
                                type="button"
                                onClick={() =>
                                  void openProof(
                                    pf.download_path,
                                    pf.original_filename,
                                  )
                                }
                                className="text-left text-label-md text-secondary underline cursor-pointer"
                              >
                                {pf.original_filename}
                              </button>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <StatusBadge status={sub.status} />
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => void loadReviewDetail(sub.id)}
                            className="px-2.5 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                          >
                            Inspect
                          </button>
                          {sub.status === "SUBMITTED" && (
                            <button
                              type="button"
                              disabled={busyId === sub.id}
                              onClick={() => void handleStartVerification(sub.id)}
                              className="px-2.5 py-1.5 rounded-lg border border-outline-variant text-on-surface text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                            >
                              Mark Under Verification
                            </button>
                          )}
                          {canDecide && (
                            <>
                              <button
                                type="button"
                                disabled={busyId === sub.id}
                                onClick={() => {
                                  setActionTarget(sub);
                                  setActionMode("APPROVE");
                                  setRemarksOrReason("");
                                }}
                                className="px-3 py-1.5 rounded-lg bg-success text-white text-label-md font-semibold hover:opacity-90 cursor-pointer"
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                disabled={busyId === sub.id}
                                onClick={() => {
                                  setActionTarget(sub);
                                  setActionMode("REJECT");
                                  setRemarksOrReason("");
                                }}
                                className="px-3 py-1.5 rounded-lg border border-error/50 text-error text-label-md font-semibold hover:bg-error-container/40 cursor-pointer"
                              >
                                Reject
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        />
      )}
    </CompanyWorkspaceShell>
  );
}
