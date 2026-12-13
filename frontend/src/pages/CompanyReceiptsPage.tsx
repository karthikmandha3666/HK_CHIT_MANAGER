import { useCallback, useEffect, useState } from "react";
import {
  CompanyWorkspaceShell,
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconCheckShield, IconReceipt, IconSearch } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchAuthorizedBlob } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type {
  ApprovedPaymentListOut,
  ApprovedPaymentOut,
  PaymentReceiptListOut,
  ReceiptStatus,
  ReceiptVerificationOut,
} from "../types/api";

export function CompanyReceiptsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [tab, setTab] = useState<"RECEIPTS" | "LEDGER">("RECEIPTS");
  const [receiptsData, setReceiptsData] = useState<PaymentReceiptListOut | null>(null);
  const [ledgerData, setLedgerData] = useState<ApprovedPaymentListOut | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<ReceiptStatus | "ALL">("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [verifyCode, setVerifyCode] = useState("");
  const [verifyLoading, setVerifyLoading] = useState(false);
  const [verifyResult, setVerifyResult] = useState<ReceiptVerificationOut | null>(null);

  const [reverseTarget, setReverseTarget] = useState<ApprovedPaymentOut | null>(null);
  const [reverseReason, setReverseReason] = useState("");
  const [reverseNotes, setReverseNotes] = useState("");
  const [reversing, setReversing] = useState(false);

  const loadData = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ page: "1", page_size: "30" });
    if (search.trim()) qs.set("search", search.trim());
    if (statusFilter !== "ALL") qs.set("status", statusFilter);

    try {
      const [rcpts, ledger] = await Promise.all([
        apiRequest<PaymentReceiptListOut>(`/company/receipts?${qs.toString()}`, {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<ApprovedPaymentListOut>("/company/approved-payments?page=1&page_size=30", {
          token,
          companyId: activeOrganisationId,
        }),
      ]);
      setReceiptsData(rcpts);
      setLedgerData(ledger);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to load digital receipts and approved ledger." },
      );
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, search, statusFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleDownloadPdf = async (pdfPath: string, receiptNumber: string) => {
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      const blob = await fetchAuthorizedBlob(pdfPath, {
        token,
        companyId: activeOrganisationId,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${receiptNumber}.pdf`;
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

  const handleVerifyReceipt = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !verifyCode.trim()) return;
    setVerifyLoading(true);
    setError(null);
    setVerifyResult(null);
    try {
      const res = await apiRequest<ReceiptVerificationOut>(
        `/company/receipts/verify?code=${encodeURIComponent(verifyCode.trim())}`,
        { token, companyId: activeOrganisationId },
      );
      setVerifyResult(res);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to verify receipt code." },
      );
    } finally {
      setVerifyLoading(false);
    }
  };

  const handleReverseSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !reverseTarget) return;
    setReversing(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<ApprovedPaymentOut>(
        `/company/approved-payments/${reverseTarget.id}/reverse`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: {
            reason: reverseReason.trim(),
            adjustment_notes: reverseNotes.trim() || null,
          },
        },
      );
      setNotice(
        `Reversed payment ${updated.submission_reference} (${updated.reversal?.reversal_reference ?? ""}). Original ledger entry preserved and receipt marked CANCELLED_ON_REVERSAL.`,
      );
      setReverseTarget(null);
      setReverseReason("");
      setReverseNotes("");
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to reverse approved payment." },
      );
    } finally {
      setReversing(false);
    }
  };

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Digital Receipts & Approved Ledger"
      subtitle="Official sequential company receipts, QR/code authenticity verification, and controlled reversal workflows."
    >
      {/* Top KPI Cards matching Stitch receipts/code.html */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Receipts Issued
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-on-surface mt-1 block">
            {receiptsData?.total ?? 0}
          </strong>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Total Issued Receipt Value
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-success mt-1 block">
            {formatInr(receiptsData?.total_issued_inr ?? "0.00")}
          </strong>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Net Active Approved Ledger
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-primary mt-1 block">
            {formatInr(ledgerData?.total_active_inr ?? "0.00")}
          </strong>
        </div>
      </div>

      {/* Verification Tool */}
      <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3">
        <div className="flex items-center gap-2">
          <IconCheckShield className="w-5 h-5 text-secondary shrink-0" />
          <h2 className="font-headline text-headline-sm text-on-surface">
            Verify Receipt by Code or Receipt Number
          </h2>
        </div>
        <form onSubmit={handleVerifyReceipt} className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            value={verifyCode}
            onChange={(e) => setVerifyCode(e.target.value)}
            placeholder="Enter HK-2026-00001-... or RCPT-2026-00001"
            className="flex-1 px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-mono-md text-on-surface focus:border-secondary focus:outline-none"
          />
          <button
            type="submit"
            disabled={verifyLoading || !verifyCode.trim()}
            className="px-4 py-2 rounded-lg bg-primary text-on-primary text-label-md font-semibold hover:bg-primary-container disabled:opacity-60 cursor-pointer"
          >
            {verifyLoading ? "Verifying..." : "Verify Authenticity"}
          </button>
        </form>
        {verifyResult && (
          <div
            className={`p-3.5 rounded-lg border text-body-sm flex flex-col gap-1 ${
              verifyResult.valid
                ? "bg-success-container/40 border-success/40 text-on-success-container"
                : "bg-error-container/50 border-error/40 text-on-error-container"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <strong className="font-mono">
                {verifyResult.receipt_number} ({verifyResult.verification_code})
              </strong>
              <StatusBadge status={verifyResult.status} />
            </div>
            <span>
              Member: {verifyResult.member_name} ({verifyResult.member_code}) · Amount:{" "}
              <strong className="tabular-nums">{formatInr(verifyResult.amount_inr)}</strong> · Mode:{" "}
              {verifyResult.payment_mode}
            </span>
            {verifyResult.cancellation_reason && (
              <span className="font-semibold">
                Reversal Reason: {verifyResult.cancellation_reason}
              </span>
            )}
          </div>
        )}
      </section>

      {/* Controls & Tabs */}
      <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab("RECEIPTS")}
            className={`px-3.5 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              tab === "RECEIPTS"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
            }`}
          >
            Official Receipts ({receiptsData?.total ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setTab("LEDGER")}
            className={`px-3.5 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              tab === "LEDGER"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
            }`}
          >
            Approved Ledger &amp; Reversals ({ledgerData?.total ?? 0})
          </button>
        </div>

        {tab === "RECEIPTS" && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <IconSearch className="w-4 h-4 text-on-surface-variant absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search receipt # or member..."
                className="pl-9 pr-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as ReceiptStatus | "ALL")}
              className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
            >
              <option value="ALL">All Statuses</option>
              <option value="ISSUED">ISSUED</option>
              <option value="CANCELLED_ON_REVERSAL">CANCELLED_ON_REVERSAL</option>
            </select>
          </div>
        )}
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {reverseTarget && (
        <form
          onSubmit={handleReverseSubmit}
          className="bg-surface-container-lowest rounded-xl border-2 border-error/40 p-5 shadow-md flex flex-col gap-3"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="font-headline text-headline-sm text-error">
                Reverse Approved Payment ({reverseTarget.receipt?.receipt_number ?? reverseTarget.submission_reference})
              </h3>
              <p className="text-body-sm text-on-surface-variant">
                Original approved amount ({formatInr(reverseTarget.amount_inr)}) will be preserved
                immutably for audit history. Associated dues will reopen for collection and the
                receipt will be marked CANCELLED_ON_REVERSAL.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setReverseTarget(null)}
              className="text-label-md text-on-surface-variant hover:text-on-surface cursor-pointer"
            >
              Cancel
            </button>
          </div>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold text-on-surface">
              Mandatory Reversal Reason
            </span>
            <input
              type="text"
              required
              minLength={3}
              value={reverseReason}
              onChange={(e) => setReverseReason(e.target.value)}
              placeholder="e.g., Bank bounce / duplicate UTR reconciliation error"
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold text-on-surface">
              Adjustment Notes (Optional)
            </span>
            <input
              type="text"
              value={reverseNotes}
              onChange={(e) => setReverseNotes(e.target.value)}
              placeholder="Reconciliation reference or voucher note"
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setReverseTarget(null)}
              className="px-3.5 py-2 rounded-lg border border-outline-variant text-label-md font-semibold cursor-pointer"
            >
              Keep Entry
            </button>
            <button
              type="submit"
              disabled={reversing}
              className="px-4 py-2 rounded-lg bg-error text-on-error text-label-md font-semibold hover:opacity-90 disabled:opacity-60 cursor-pointer"
            >
              {reversing ? "Reversing..." : "Confirm Payment Reversal"}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <LoadingState label="Loading verified receipts and ledger..." />
      ) : tab === "RECEIPTS" ? (
        (receiptsData?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No receipts generated yet"
            description="Official numbered receipts appear here automatically once a Company Admin approves submitted payments."
          />
        ) : (
          <ResponsiveListView
            items={receiptsData?.items ?? []}
            renderMobileCard={(rcpt) => (
              <div key={rcpt.id} className="p-4 flex flex-col gap-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <span className="font-mono text-mono-md font-semibold text-primary block">
                      {rcpt.receipt_number}
                    </span>
                    <span className="font-semibold text-on-surface block truncate">
                      {rcpt.member_name} ({rcpt.member_code})
                    </span>
                    <span className="text-body-sm text-on-surface-variant block">
                      {rcpt.payment_mode} • {formatDateShort(rcpt.transaction_date)}
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="font-headline text-title-md font-semibold text-on-surface tabular-nums block">
                      {formatInr(rcpt.amount_inr)}
                    </span>
                    <div className="mt-1">
                      <StatusBadge status={rcpt.status} />
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    void handleDownloadPdf(rcpt.pdf_download_path, rcpt.receipt_number)
                  }
                  className="w-full min-h-[40px] inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                >
                  <IconReceipt className="w-4 h-4" />
                  Download PDF
                </button>
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Receipt No.
                    </th>
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Member
                    </th>
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Mode &amp; Issued
                    </th>
                    <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                      Amount
                    </th>
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Status
                    </th>
                    <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                      PDF
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/40">
                  {receiptsData?.items.map((rcpt) => (
                    <tr key={rcpt.id}>
                      <td className="py-3.5 px-4">
                        <span className="font-mono text-mono-md font-semibold text-primary block">
                          {rcpt.receipt_number}
                        </span>
                        <span className="font-mono text-body-sm text-on-surface-variant">
                          {rcpt.verification_code}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-semibold text-on-surface block">
                          {rcpt.member_name}
                        </span>
                        <span className="font-mono text-body-sm text-on-surface-variant">
                          {rcpt.member_code}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-body-sm">
                        <span className="font-semibold text-on-surface block">
                          {rcpt.payment_mode}
                        </span>
                        <span className="text-on-surface-variant">
                          {formatDateShort(rcpt.transaction_date)}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right font-semibold tabular-nums text-on-surface whitespace-nowrap">
                        {formatInr(rcpt.amount_inr)}
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <StatusBadge status={rcpt.status} />
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() =>
                            void handleDownloadPdf(rcpt.pdf_download_path, rcpt.receipt_number)
                          }
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                        >
                          <IconReceipt className="w-4 h-4" />
                          Download PDF
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )
      ) : (ledgerData?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="Approved ledger is empty"
          description="Only Company Admin verified payments appear in the immutable financial ledger."
        />
      ) : (
        <ResponsiveListView
          items={ledgerData?.items ?? []}
          renderMobileCard={(ap) => (
            <div key={ap.id} className="p-4 flex flex-col gap-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <span className="font-mono text-mono-md font-semibold text-primary block">
                    {ap.receipt?.receipt_number ?? ap.submission_reference}
                  </span>
                  <span className="font-semibold text-on-surface block truncate">
                    {ap.member_name} ({ap.member_code})
                  </span>
                  <span className="text-body-sm text-on-surface-variant block">
                    {ap.payment_mode} • {formatDateShort(ap.transaction_date)}
                  </span>
                </div>
                <div className="text-right shrink-0">
                  <span className="font-headline text-title-md font-semibold text-on-surface tabular-nums block">
                    {formatInr(ap.amount_inr)}
                  </span>
                  <div className="mt-1">
                    <StatusBadge status={ap.is_reversed ? "REVERSED" : "APPROVED"} />
                  </div>
                </div>
              </div>
              {ap.is_reversed ? (
                <span className="text-body-sm text-error">
                  {ap.reversal?.reversal_reference} • {ap.reversal?.reason}
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => setReverseTarget(ap)}
                  className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-error/50 text-error text-label-md font-semibold hover:bg-error-container/40 cursor-pointer"
                >
                  Reverse Entry
                </button>
              )}
            </div>
          )}
          renderDesktopTable={() => (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Submission / Receipt
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Member
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Mode
                  </th>
                  <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                    Amount
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Ledger Status
                  </th>
                  <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/40">
                {ledgerData?.items.map((ap) => (
                  <tr key={ap.id}>
                    <td className="py-3.5 px-4">
                      <span className="font-mono text-mono-md font-semibold text-primary block">
                        {ap.receipt?.receipt_number ?? ap.submission_reference}
                      </span>
                      <span className="font-mono text-body-sm text-on-surface-variant">
                        {ap.submission_reference}
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="font-semibold text-on-surface block">
                        {ap.member_name}
                      </span>
                      <span className="font-mono text-body-sm text-on-surface-variant">
                        {ap.member_code}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-body-sm">
                      <span className="font-semibold text-on-surface block">
                        {ap.payment_mode}
                      </span>
                      <span className="text-on-surface-variant">
                        {formatDateShort(ap.transaction_date)}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right font-semibold tabular-nums text-on-surface whitespace-nowrap">
                      {formatInr(ap.amount_inr)}
                    </td>
                    <td className="py-3.5 px-4">
                      {ap.is_reversed ? (
                        <div>
                          <StatusBadge status="REVERSED" />
                          <span className="text-body-sm text-error block mt-1">
                            {ap.reversal?.reason}
                          </span>
                        </div>
                      ) : (
                        <StatusBadge status="APPROVED" />
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-right whitespace-nowrap">
                      {!ap.is_reversed ? (
                        <button
                          type="button"
                          onClick={() => setReverseTarget(ap)}
                          className="px-3 py-1.5 rounded-lg border border-error/50 text-error text-label-md font-semibold hover:bg-error-container/40 cursor-pointer"
                        >
                          Reverse Entry
                        </button>
                      ) : (
                        <span className="font-mono text-body-sm text-on-surface-variant">
                          {ap.reversal?.reversal_reference}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        />
      )}
    </CompanyWorkspaceShell>
  );
}
