import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiFormRequest, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type { PaymentSubmissionOut, SubmittableDueOut } from "../types/api";

export function MemberSubmitPaymentPage() {
  const { token, activeOrganisationId } = useAuth();
  const [dues, setDues] = useState<SubmittableDueOut[]>([]);
  const [selectedDueId, setSelectedDueId] = useState("");
  const [paymentMode, setPaymentMode] = useState<"UPI" | "BANK_TRANSFER">("UPI");
  const [amountInr, setAmountInr] = useState("");
  const [transactionDate, setTransactionDate] = useState(
    () => new Date().toISOString().split("T")[0],
  );
  const [externalRef, setExternalRef] = useState("");
  const [bankName, setBankName] = useState("");
  const [notes, setNotes] = useState("");
  const [proofFile, setProofFile] = useState<File | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState(() =>
    crypto.randomUUID(),
  );

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [submitted, setSubmitted] = useState<PaymentSubmissionOut | null>(null);

  const loadDues = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const list = await apiRequest<SubmittableDueOut[]>(
        "/member/payment-dues",
        { token, companyId: activeOrganisationId },
      );
      const open = list.filter(
        (d) => Number.parseFloat(d.remaining_submittable_inr) > 0,
      );
      setDues(open);
      if (open.length > 0) {
        setSelectedDueId((prev) => {
          const stillExists = open.some((d) => d.subscription_due_id === prev);
          const nextDue = stillExists
            ? open.find((d) => d.subscription_due_id === prev)!
            : open[0];
          setAmountInr((amt) => amt || nextDue.remaining_submittable_inr);
          return nextDue.subscription_due_id;
        });
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load payable instalment dues." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId]);

  useEffect(() => {
    void loadDues();
  }, [loadDues]);

  const selectedDue = dues.find((d) => d.subscription_due_id === selectedDueId);

  const handleDueChange = (dueId: string) => {
    setSelectedDueId(dueId);
    const match = dues.find((d) => d.subscription_due_id === dueId);
    if (match) {
      setAmountInr(match.remaining_submittable_inr);
    }
    setIdempotencyKey(crypto.randomUUID());
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !selectedDueId) return;
    setSubmitting(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("idempotency_key", idempotencyKey);
      fd.append("payment_mode", paymentMode);
      fd.append("amount_inr", amountInr.trim());
      fd.append("transaction_date", transactionDate);
      fd.append("external_transaction_ref", externalRef.trim());
      if (bankName.trim()) fd.append("bank_name", bankName.trim());
      if (notes.trim()) fd.append("notes", notes.trim());
      fd.append(
        "allocations_json",
        JSON.stringify([
          {
            subscription_due_id: selectedDueId,
            allocated_amount_inr: amountInr.trim(),
          },
        ]),
      );
      if (proofFile) {
        fd.append("proof_file", proofFile);
      }

      const result = await apiFormRequest<PaymentSubmissionOut>(
        "/member/payment-submissions",
        fd,
        { token, companyId: activeOrganisationId },
      );
      setSubmitted(result);
      setExternalRef("");
      setNotes("");
      setProofFile(null);
      setAmountInr("");
      setIdempotencyKey(crypto.randomUUID());
      await loadDues();
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Payment submission failed." });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <MobilePortalShell
      portalLabel="Member Portal"
      title="Submit Payment Proof"
      subtitle="Upload UPI or bank transfer details for Company Admin verification."
      backTo="/member/payments"
    >
      <InfoBanner
        tone="info"
        message="A submitted payment is NOT an approved financial transaction. Screenshots are reviewed independently by your Company Admin before final receipts are issued."
      />

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {submitted && (
        <section className="p-4 rounded-md bg-success-container/60 border border-success/40 text-on-success-container flex flex-col gap-2">
          <span className="font-headline text-headline-sm">
            Payment Submission Recorded!
          </span>
          <p className="text-body-sm">
            Reference{" "}
            <strong className="font-mono">{submitted.submission_reference}</strong>{" "}
            for <strong>{formatInr(submitted.amount_inr)}</strong> is now{" "}
            <strong>{submitted.status}</strong>.
          </p>
          <Link
            to="/member/payments"
            className="text-label-md font-semibold underline w-fit"
          >
            Track Submission Status
          </Link>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading submittable instalment dues..." />
      ) : dues.length === 0 ? (
        <EmptyState
          title="No pending submittable dues"
          description="You have no unpaid or unsubmitted instalment dues remaining at this time."
          action={
            <Link
              to="/member/payments"
              className="px-4 py-2 rounded-lg bg-primary text-on-primary text-label-md font-semibold"
            >
              View Payment History
            </Link>
          }
        />
      ) : (
        <form
          onSubmit={handleSubmit}
          className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-4"
        >
          <label className="flex flex-col gap-1.5">
            <span className="text-label-md font-semibold text-on-surface">
              Select Chit Scheme &amp; Instalment *
            </span>
            <select
              value={selectedDueId}
              onChange={(e) => handleDueChange(e.target.value)}
              className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
            >
              {dues.map((d) => (
                <option key={d.subscription_due_id} value={d.subscription_due_id}>
                  {d.scheme_name} (#{d.instalment_number}, Ticket #
                  {String(d.ticket_number).padStart(2, "0")}) — Rem:{" "}
                  {formatInr(d.remaining_submittable_inr)}
                </option>
              ))}
            </select>
          </label>

          {selectedDue && (
            <div className="grid grid-cols-3 gap-2 rounded-lg bg-surface-container-low/60 p-3 text-body-sm">
              <div>
                <span className="text-on-surface-variant block">Due Date</span>
                <strong className="text-on-surface">
                  {formatDateShort(selectedDue.due_date)}
                </strong>
              </div>
              <div>
                <span className="text-on-surface-variant block">
                  Pending Review
                </span>
                <strong className="text-on-surface tabular-nums">
                  {formatInr(selectedDue.submitted_pending_inr)}
                </strong>
              </div>
              <div>
                <span className="text-on-surface-variant block">
                  Remaining
                </span>
                <strong className="text-secondary tabular-nums">
                  {formatInr(selectedDue.remaining_submittable_inr)}
                </strong>
              </div>
            </div>
          )}

          <div className="flex flex-col gap-1.5">
            <span className="text-label-md font-semibold text-on-surface">
              Payment Method
            </span>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setPaymentMode("UPI")}
                className={`py-2 px-3 rounded-lg border text-label-md font-semibold cursor-pointer ${
                  paymentMode === "UPI"
                    ? "border-secondary bg-secondary-container/50 text-on-secondary-container"
                    : "border-outline-variant bg-surface text-on-surface-variant"
                }`}
              >
                UPI App
              </button>
              <button
                type="button"
                onClick={() => setPaymentMode("BANK_TRANSFER")}
                className={`py-2 px-3 rounded-lg border text-label-md font-semibold cursor-pointer ${
                  paymentMode === "BANK_TRANSFER"
                    ? "border-secondary bg-secondary-container/50 text-on-secondary-container"
                    : "border-outline-variant bg-surface text-on-surface-variant"
                }`}
              >
                NEFT / IMPS
              </button>
            </div>
            <span className="text-body-sm text-on-surface-variant">
              For Cash handovers, your assigned Collection Agent issues a provisional slip.
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Amount Paid (₹) *
              </span>
              <input
                type="text"
                required
                value={amountInr}
                onChange={(e) => setAmountInr(e.target.value)}
                placeholder="e.g. 5000.00"
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md tabular-nums"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Payment Date *
              </span>
              <input
                type="date"
                required
                value={transactionDate}
                onChange={(e) => setTransactionDate(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
          </div>

          <label className="flex flex-col gap-1.5">
            <span className="text-label-md font-semibold text-on-surface">
              UTR / Transaction Reference No. *
            </span>
            <input
              type="text"
              required
              minLength={4}
              value={externalRef}
              onChange={(e) => setExternalRef(e.target.value)}
              placeholder="e.g. 434619283710"
              className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
            />
          </label>

          {paymentMode === "BANK_TRANSFER" && (
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Remitter Bank Name (Optional)
              </span>
              <input
                type="text"
                value={bankName}
                onChange={(e) => setBankName(e.target.value)}
                placeholder="e.g. HDFC Bank"
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
          )}

          <label className="flex flex-col gap-1.5">
            <span className="text-label-md font-semibold text-on-surface">
              Payment Proof ({paymentMode === "UPI" ? "Required *" : "Optional"})
            </span>
            <input
              type="file"
              required={paymentMode === "UPI"}
              accept=".png,.jpg,.jpeg,.webp,.pdf"
              onChange={(e) => setProofFile(e.target.files?.[0] ?? null)}
              className="px-3 py-2 rounded-lg border border-dashed border-secondary/60 bg-surface-container-low/40 text-body-sm"
            />
            <span className="text-body-sm text-on-surface-variant">
              Private upload only (PNG, JPEG, WEBP, PDF up to 5 MB).
            </span>
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-label-md font-semibold text-on-surface">
              Remarks (Optional)
            </span>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional note for verification team"
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-3 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold hover:bg-on-secondary-container disabled:opacity-50 cursor-pointer"
          >
            {submitting ? "Submitting Payment..." : "Submit Payment for Verification"}
          </button>
        </form>
      )}
    </MobilePortalShell>
  );
}
