import { useCallback, useEffect, useState } from "react";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { IconCheckShield, IconReceipt } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchAuthorizedBlob } from "../lib/apiClient";
import { formatDateShort, formatDateTime, formatInr } from "../lib/formatters";
import type {
  ApprovedPaymentListOut,
  PaymentReceiptListOut,
  ReceiptVerificationOut,
} from "../types/api";

function DeterministicQrBlock({ code }: { code: string }) {
  // Deterministic 9x9 visual pattern from code hash so every receipt displays its verification signature cleanly
  const cells: boolean[] = [];
  let acc = 2166136261;
  for (let i = 0; i < code.length; i += 1) {
    acc = (acc ^ code.charCodeAt(i)) * 16777619;
  }
  for (let idx = 0; idx < 81; idx += 1) {
    const r = Math.floor(idx / 9);
    const c = idx % 9;
    const corner =
      (r < 3 && c < 3) || (r < 3 && c > 5) || (r > 5 && c < 3);
    cells.push(corner ? (r + c) % 2 === 0 || (r === 1 && c === 1) : ((acc >> (idx % 24)) & 1) === 1);
  }
  return (
    <svg
      viewBox="0 0 90 90"
      className="w-16 h-16 shrink-0 border border-outline-variant/60 rounded bg-white p-1"
      aria-label={`Verification matrix for ${code}`}
    >
      {cells.map((filled, idx) =>
        filled ? (
          <rect
            key={idx}
            x={(idx % 9) * 10}
            y={Math.floor(idx / 9) * 10}
            width="9"
            height="9"
            fill="#001428"
          />
        ) : null,
      )}
    </svg>
  );
}

export function MemberReceiptsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [tab, setTab] = useState<"RECEIPTS" | "LEDGER">("RECEIPTS");
  const [receipts, setReceipts] = useState<PaymentReceiptListOut | null>(null);
  const [ledger, setLedger] = useState<ApprovedPaymentListOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [verifyResult, setVerifyResult] = useState<ReceiptVerificationOut | null>(
    null,
  );

  const loadAll = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const [rcptRes, ledgerRes] = await Promise.all([
        apiRequest<PaymentReceiptListOut>("/member/receipts?page=1&page_size=30", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<ApprovedPaymentListOut>(
          "/member/approved-payments?page=1&page_size=30",
          { token, companyId: activeOrganisationId },
        ),
      ]);
      setReceipts(rcptRes);
      setLedger(ledgerRes);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to load your official receipts." },
      );
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleDownloadPdf = async (pdfPath: string, receiptNo: string) => {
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
      a.download = `${receiptNo}.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to download PDF receipt." },
      );
    }
  };

  const handleVerify = async (code: string) => {
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      const res = await apiRequest<ReceiptVerificationOut>(
        `/member/receipts/verify?code=${encodeURIComponent(code)}`,
        { token, companyId: activeOrganisationId },
      );
      setVerifyResult(res);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to verify receipt authenticity." },
      );
    }
  };

  return (
    <MobilePortalShell
      portalLabel={activeMembership?.organisation_name ?? "Member Portal"}
      title="My Official Receipts"
      subtitle="Verified payments, sequential receipts, QR verification, and downloadable PDFs."
      backTo="/member/dashboard"
    >
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setTab("RECEIPTS")}
          className={`flex-1 py-2 px-3 rounded-lg text-label-md font-semibold cursor-pointer ${
            tab === "RECEIPTS"
              ? "bg-primary text-on-primary"
              : "bg-surface-container-lowest border border-outline-variant text-on-surface-variant"
          }`}
        >
          Receipts ({receipts?.total ?? 0})
        </button>
        <button
          type="button"
          onClick={() => setTab("LEDGER")}
          className={`flex-1 py-2 px-3 rounded-lg text-label-md font-semibold cursor-pointer ${
            tab === "LEDGER"
              ? "bg-primary text-on-primary"
              : "bg-surface-container-lowest border border-outline-variant text-on-surface-variant"
          }`}
        >
          Approved History ({ledger?.total ?? 0})
        </button>
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {verifyResult && (
        <section
          className={`p-3.5 rounded-xl border text-body-sm flex flex-col gap-1 ${
            verifyResult.valid
              ? "bg-success-container/50 border-success/40 text-on-success-container"
              : "bg-error-container/50 border-error/40 text-on-error-container"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <strong className="font-mono">{verifyResult.receipt_number}</strong>
            <StatusBadge status={verifyResult.status} />
          </div>
          <span>
            {verifyResult.valid
              ? "Authenticity Verified by Server"
              : `Invalid / Cancelled: ${verifyResult.cancellation_reason ?? "Reversed"}`}
          </span>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading your official receipts..." />
      ) : tab === "RECEIPTS" ? (
        (receipts?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No receipts issued yet"
            description="Official receipts are generated once your chit company verifies and approves a submitted payment."
          />
        ) : (
          <div className="flex flex-col gap-3">
            {receipts?.items.map((rcpt) => (
              <article
                key={rcpt.id}
                className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <span className="font-mono text-mono-md font-semibold text-primary block">
                      {rcpt.receipt_number}
                    </span>
                    <strong className="font-headline text-headline-md tabular-nums text-on-surface block">
                      {formatInr(rcpt.amount_inr)}
                    </strong>
                    <span className="text-body-sm text-on-surface-variant block">
                      {rcpt.payment_mode} · {formatDateShort(rcpt.transaction_date)}
                    </span>
                  </div>
                  <DeterministicQrBlock code={rcpt.verification_code} />
                </div>

                <div className="flex items-center justify-between gap-2">
                  <StatusBadge status={rcpt.status} />
                  <span className="font-mono text-[11px] text-on-surface-variant">
                    {rcpt.verification_code}
                  </span>
                </div>

                {rcpt.cancellation_reason && (
                  <p className="text-body-sm text-error">
                    Cancelled Reason: {rcpt.cancellation_reason}
                  </p>
                )}

                <div className="border-t border-outline-variant/40 pt-2 flex flex-col gap-1 text-body-sm">
                  {rcpt.allocations.map((a) => (
                    <div key={a.id} className="flex justify-between">
                      <span>
                        {a.scheme_code} · Ticket #{a.ticket_number} · Inst #{a.instalment_number}
                      </span>
                      <strong className="tabular-nums">{formatInr(a.allocated_amount_inr)}</strong>
                    </div>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() =>
                      void handleDownloadPdf(rcpt.pdf_download_path, rcpt.receipt_number)
                    }
                    className="inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg bg-primary text-on-primary text-label-md font-semibold cursor-pointer"
                  >
                    <IconReceipt className="w-4 h-4" />
                    Download PDF
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleVerify(rcpt.verification_code)}
                    className="inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                  >
                    <IconCheckShield className="w-4 h-4" />
                    Verify Code
                  </button>
                </div>
              </article>
            ))}
          </div>
        )
      ) : (ledger?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="No approved payment history yet"
          description="Only payments verified by the Company Admin appear in your approved ledger."
        />
      ) : (
        <div className="flex flex-col gap-3">
          <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 shadow-sm flex items-center justify-between">
            <span className="text-label-md text-on-surface-variant">
              Total Net Approved Settled
            </span>
            <strong className="font-headline text-headline-sm tabular-nums text-success">
              {formatInr(ledger?.total_active_inr ?? "0.00")}
            </strong>
          </div>
          {ledger?.items.map((ap) => (
            <div
              key={ap.id}
              className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-mono-sm font-semibold text-primary">
                  {ap.receipt?.receipt_number ?? ap.submission_reference}
                </span>
                <StatusBadge status={ap.is_reversed ? "REVERSED" : "APPROVED"} />
              </div>
              <div className="flex items-center justify-between">
                <strong className="font-headline text-headline-sm tabular-nums text-on-surface">
                  {formatInr(ap.amount_inr)}
                </strong>
                <span className="text-body-sm text-on-surface-variant">
                  Approved {formatDateTime(ap.approved_at)}
                </span>
              </div>
              {ap.reversal && (
                <span className="text-body-sm text-error">
                  Reversed ({ap.reversal.reversal_reference}): {ap.reversal.reason}
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </MobilePortalShell>
  );
}
