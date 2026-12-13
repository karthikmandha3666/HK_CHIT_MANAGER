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
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatDateTime, formatInr } from "../lib/formatters";
import type {
  BankReconciliationOut,
  BranchOut,
  CashDiscrepancyListOut,
  CashDiscrepancyOut,
  CashHandoverListOut,
  CashHandoverOut,
  DiscrepancyStatus,
  PaymentMode,
  SettlementStatus,
  SettlementTrackingListOut,
  SettlementTrackingRowOut,
} from "../types/api";

export function CompanyReconciliationPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [tab, setTab] = useState<"HANDOVERS" | "DISCREPANCIES" | "BANK">("HANDOVERS");
  const [branches, setBranches] = useState<BranchOut[]>([]);
  const [branchFilter, setBranchFilter] = useState<string>("");
  const [modeFilter, setModeFilter] = useState<PaymentMode | "">("");

  const [handovers, setHandovers] = useState<CashHandoverListOut | null>(null);
  const [discrepancies, setDiscrepancies] = useState<CashDiscrepancyListOut | null>(null);
  const [tracking, setTracking] = useState<SettlementTrackingListOut | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Handover verification modal/inline state
  const [verifyTarget, setVerifyTarget] = useState<CashHandoverOut | null>(null);
  const [verifyAction, setVerifyAction] = useState<"VERIFY" | "DISCREPANCY" | "REJECT">("VERIFY");
  const [verifiedCashInr, setVerifiedCashInr] = useState("");
  const [discrepancyReason, setDiscrepancyReason] = useState("");
  const [verifyRemarks, setVerifyRemarks] = useState("");
  const [busy, setBusy] = useState(false);

  // Discrepancy update state
  const [discTarget, setDiscTarget] = useState<CashDiscrepancyOut | null>(null);
  const [discStatus, setDiscStatus] = useState<DiscrepancyStatus>("RESOLVED");
  const [discNotes, setDiscNotes] = useState("");

  // Bank reconcile state
  const [bankTarget, setBankTarget] = useState<SettlementTrackingRowOut | null>(null);
  const [bankStmtRef, setBankStmtRef] = useState("");
  const [bankLabel, setBankLabel] = useState("");
  const [bankSettledAmt, setBankSettledAmt] = useState("");
  const [bankSettledDate, setBankSettledDate] = useState(
    new Date().toISOString().slice(0, 10),
  );
  const [bankStatus, setBankStatus] = useState<SettlementStatus>("SETTLED");
  const [bankRemarks, setBankRemarks] = useState("");

  const loadAll = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const hoQs = new URLSearchParams();
    const trQs = new URLSearchParams();
    if (branchFilter) {
      hoQs.set("branch_id", branchFilter);
      trQs.set("branch_id", branchFilter);
    }
    if (modeFilter) {
      trQs.set("payment_mode", modeFilter);
    }
    try {
      const [brList, hoRes, discRes, trRes] = await Promise.all([
        apiRequest<BranchOut[]>("/company/branches", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<CashHandoverListOut>(
          `/company/cash-handovers${hoQs.toString() ? `?${hoQs.toString()}` : ""}`,
          { token, companyId: activeOrganisationId },
        ),
        apiRequest<CashDiscrepancyListOut>("/company/cash-discrepancies", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<SettlementTrackingListOut>(
          `/company/settlement-tracking${trQs.toString() ? `?${trQs.toString()}` : ""}`,
          { token, companyId: activeOrganisationId },
        ),
      ]);
      setBranches(brList);
      setHandovers(hoRes);
      setDiscrepancies(discRes);
      setTracking(trRes);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to load reconciliation data." },
      );
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, branchFilter, modeFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleVerifySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !verifyTarget) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<CashHandoverOut>(
        `/company/cash-handovers/${verifyTarget.id}/verify`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: {
            action: verifyAction,
            verified_total_inr:
              verifyAction === "REJECT" ? null : verifiedCashInr || verifyTarget.expected_total_inr,
            discrepancy_reason: discrepancyReason.trim() || null,
            verification_remarks: verifyRemarks.trim() || null,
          },
        },
      );
      setNotice(
        `Handover ${res.handover_reference} updated to ${res.status}.`,
      );
      setVerifyTarget(null);
      setDiscrepancyReason("");
      setVerifyRemarks("");
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to verify handover batch." },
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDiscrepancySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !discTarget) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<CashDiscrepancyOut>(
        `/company/cash-discrepancies/${discTarget.id}`,
        {
          method: "PATCH",
          token,
          companyId: activeOrganisationId,
          body: {
            status: discStatus,
            resolution_notes: discNotes.trim(),
          },
        },
      );
      setNotice(
        `Discrepancy ${updated.discrepancy_reference} transitioned to ${updated.status}.`,
      );
      setDiscTarget(null);
      setDiscNotes("");
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to update cash discrepancy." },
      );
    } finally {
      setBusy(false);
    }
  };

  const handleBankReconcileSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !bankTarget) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const br = await apiRequest<BankReconciliationOut>(
        "/company/bank-reconciliations",
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: {
            approved_payment_id: bankTarget.approved_payment_id,
            bank_statement_ref: bankStmtRef.trim(),
            bank_account_label: bankLabel.trim() || null,
            settled_amount_inr: bankSettledAmt,
            settled_date: bankSettledDate,
            settlement_status: bankStatus,
            remarks: bankRemarks.trim() || null,
          },
        },
      );
      setNotice(
        `Matched payment ${bankTarget.submission_reference} to statement ${br.bank_statement_ref} (${br.reconciliation_reference}).`,
      );
      setBankTarget(null);
      setBankStmtRef("");
      setBankLabel("");
      setBankRemarks("");
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to reconcile bank settlement." },
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Collections & Cash Reconciliation"
      subtitle="Verify physical agent cash handovers, track discrepancies, and match bank statements separately from payment approval."
    >
      {/* Top 4 KPI Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Pending Cash Handovers
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-warning mt-1 block">
            {formatInr(handovers?.pending_total_inr ?? "0.00")}
          </strong>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Verified Handover Cash
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-secondary mt-1 block">
            {formatInr(handovers?.verified_total_inr ?? "0.00")}
          </strong>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Bank Statement Settled
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-success mt-1 block">
            {formatInr(tracking?.total_bank_settled_inr ?? "0.00")}
          </strong>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
          <span className="text-label-md text-on-surface-variant block">
            Unreconciled Payments / Open Disc.
          </span>
          <strong className="font-headline text-display-sm tabular-nums text-on-surface mt-1 block">
            {tracking?.unreconciled_count ?? 0} / {discrepancies?.open_count ?? 0}
          </strong>
        </div>
      </div>

      {/* Tabs + Branch/Mode Filters */}
      <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setTab("HANDOVERS")}
            className={`px-3.5 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              tab === "HANDOVERS"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
            }`}
          >
            Cash Handovers ({handovers?.total ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setTab("DISCREPANCIES")}
            className={`px-3.5 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              tab === "DISCREPANCIES"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
            }`}
          >
            Discrepancies ({discrepancies?.total ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setTab("BANK")}
            className={`px-3.5 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              tab === "BANK"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
            }`}
          >
            Bank Settlement Tracking ({tracking?.total ?? 0})
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Filter by Branch"
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
          >
            <option value="">All Branches</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
          {tab === "BANK" && (
            <select
              aria-label="Filter by Mode"
              value={modeFilter}
              onChange={(e) => setModeFilter(e.target.value as PaymentMode | "")}
              className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
            >
              <option value="">All Modes</option>
              <option value="UPI">UPI</option>
              <option value="BANK_TRANSFER">BANK_TRANSFER</option>
              <option value="CASH">CASH</option>
            </select>
          )}
        </div>
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {/* Handover Verification Form */}
      {verifyTarget && (
        <form
          onSubmit={handleVerifySubmit}
          className="bg-surface-container-lowest rounded-xl border-2 border-secondary/50 p-5 shadow-md flex flex-col gap-3"
        >
          <div className="flex items-start justify-between">
            <div>
              <h2 className="font-headline text-headline-sm text-on-surface">
                {verifyAction === "REJECT"
                  ? `Reject Handover Batch — ${verifyTarget.handover_reference}`
                  : `Verify Agent Cash Handover — ${verifyTarget.handover_reference}`}
              </h2>
              <p className="text-body-sm text-on-surface-variant">
                Agent: <strong>{verifyTarget.agent_name}</strong> · Expected Slip Total:{" "}
                <strong className="tabular-nums">
                  {formatInr(verifyTarget.expected_total_inr)}
                </strong>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setVerifyTarget(null)}
              className="text-label-md text-on-surface-variant cursor-pointer"
            >
              Close
            </button>
          </div>
          {verifyAction !== "REJECT" && (
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">
                Actual Physical Cash Received (₹)
              </span>
              <input
                type="number"
                step="0.01"
                min="0"
                required
                value={verifiedCashInr}
                onChange={(e) => setVerifiedCashInr(e.target.value)}
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
          )}
          {(verifyAction === "DISCREPANCY" ||
            (verifyAction === "VERIFY" &&
              verifiedCashInr &&
              Number(verifiedCashInr) !== Number(verifyTarget.expected_total_inr))) && (
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold text-error">
                Mandatory Discrepancy Reason
              </span>
              <input
                type="text"
                required
                minLength={3}
                value={discrepancyReason}
                onChange={(e) => setDiscrepancyReason(e.target.value)}
                placeholder="Explain cash shortage, excess, or slip mismatch"
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
          )}
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">
              Verification Remarks (Optional)
            </span>
            <input
              type="text"
              value={verifyRemarks}
              onChange={(e) => setVerifyRemarks(e.target.value)}
              placeholder="Counter receipt or cashier notes"
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="submit"
              disabled={busy}
              className={`px-4 py-2 rounded-lg text-white text-label-md font-semibold cursor-pointer ${
                verifyAction === "REJECT" ? "bg-error" : "bg-secondary"
              }`}
            >
              {busy ? "Saving..." : `Confirm ${verifyAction}`}
            </button>
          </div>
        </form>
      )}

      {/* Discrepancy Update Form */}
      {discTarget && (
        <form
          onSubmit={handleDiscrepancySubmit}
          className="bg-surface-container-lowest rounded-xl border-2 border-primary/40 p-5 shadow-md flex flex-col gap-3"
        >
          <div className="flex justify-between items-center">
            <h2 className="font-headline text-headline-sm text-on-surface">
              Adjust / Resolve Discrepancy — {discTarget.discrepancy_reference}
            </h2>
            <button
              type="button"
              onClick={() => setDiscTarget(null)}
              className="text-label-md text-on-surface-variant cursor-pointer"
            >
              Cancel
            </button>
          </div>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">New Status</span>
            <select
              value={discStatus}
              onChange={(e) => setDiscStatus(e.target.value as DiscrepancyStatus)}
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            >
              <option value="ADJUSTED">ADJUSTED</option>
              <option value="RESOLVED">RESOLVED</option>
              <option value="OPEN">OPEN</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">
              Adjustment / Resolution Notes
            </span>
            <input
              type="text"
              required
              minLength={3}
              value={discNotes}
              onChange={(e) => setDiscNotes(e.target.value)}
              placeholder="e.g., Agent deposited missing INR 500 at HQ"
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-primary text-on-primary text-label-md font-semibold cursor-pointer"
            >
              {busy ? "Recording..." : "Save Discrepancy Adjustment"}
            </button>
          </div>
        </form>
      )}

      {/* Bank Settlement Match Form */}
      {bankTarget && (
        <form
          onSubmit={handleBankReconcileSubmit}
          className="bg-surface-container-lowest rounded-xl border-2 border-success/50 p-5 shadow-md flex flex-col gap-3"
        >
          <div className="flex justify-between items-start">
            <div>
              <h2 className="font-headline text-headline-sm text-on-surface">
                Reconcile Bank Settlement — {bankTarget.submission_reference}
              </h2>
              <p className="text-body-sm text-on-surface-variant">
                Member: <strong>{bankTarget.member_name}</strong> · Approved Amount:{" "}
                <strong className="tabular-nums">{formatInr(bankTarget.amount_inr)}</strong>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setBankTarget(null)}
              className="text-label-md text-on-surface-variant cursor-pointer"
            >
              Cancel
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">
                Bank Statement Reference / UTR
              </span>
              <input
                type="text"
                required
                minLength={3}
                value={bankStmtRef}
                onChange={(e) => setBankStmtRef(e.target.value)}
                placeholder="e.g., STMT-HDFC-20261212-01"
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">
                Bank Account Label (Optional)
              </span>
              <input
                type="text"
                value={bankLabel}
                onChange={(e) => setBankLabel(e.target.value)}
                placeholder="e.g., HDFC Current *4421"
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">Settled Amount (₹)</span>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={bankSettledAmt}
                onChange={(e) => setBankSettledAmt(e.target.value)}
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">Settled Date</span>
              <input
                type="date"
                required
                value={bankSettledDate}
                onChange={(e) => setBankSettledDate(e.target.value)}
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">Settlement Status</span>
              <select
                value={bankStatus}
                onChange={(e) => setBankStatus(e.target.value as SettlementStatus)}
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
              >
                <option value="SETTLED">SETTLED (Bank Credit Confirmed)</option>
                <option value="DISPUTED">DISPUTED (Short Credit / Bank Hold)</option>
              </select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-label-md font-semibold">Remarks (Optional)</span>
              <input
                type="text"
                value={bankRemarks}
                onChange={(e) => setBankRemarks(e.target.value)}
                className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-primary text-on-primary text-label-md font-semibold cursor-pointer"
            >
              {busy ? "Matching..." : "Confirm Bank Settlement Match"}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <LoadingState label="Loading reconciliation workspace..." />
      ) : tab === "HANDOVERS" ? (
        (handovers?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No cash handover batches yet"
            description="Collection agents submit physical cash handover batches from their portal."
          />
        ) : (
          <ResponsiveListView
            items={handovers?.items ?? []}
            renderMobileCard={(h) => (
              <div key={h.id} className="p-4 flex flex-col gap-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <span className="font-mono text-mono-md font-semibold text-secondary block">
                      {h.handover_reference}
                    </span>
                    <span className="font-semibold text-on-surface block truncate">
                      {h.agent_name} ({h.agent_code})
                    </span>
                    <span className="text-body-sm text-on-surface-variant block">
                      {h.items.length} slips · {formatDateShort(h.handover_date)} ·{" "}
                      {h.handover_mode}
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <strong className="font-headline text-title-md text-on-surface tabular-nums block">
                      {formatInr(h.expected_total_inr)}
                    </strong>
                    <div className="mt-1">
                      <StatusBadge status={h.status} />
                    </div>
                  </div>
                </div>
                {h.verified_total_inr && (
                  <span className="text-body-sm text-on-surface-variant">
                    Verified Total: {formatInr(h.verified_total_inr)}
                  </span>
                )}
                {h.status === "SUBMITTED" ? (
                  <div className="grid grid-cols-2 gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        setVerifyTarget(h);
                        setVerifyAction("REJECT");
                        setVerifiedCashInr("");
                      }}
                      className="min-h-[44px] px-3 py-2 rounded-lg border border-error/50 text-error text-label-md font-semibold cursor-pointer"
                    >
                      Reject
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setVerifyTarget(h);
                        setVerifyAction("VERIFY");
                        setVerifiedCashInr(h.expected_total_inr);
                        setDiscrepancyReason("");
                      }}
                      className="min-h-[44px] px-3 py-2 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold cursor-pointer"
                    >
                      Verify Cash
                    </button>
                  </div>
                ) : (
                  <span className="text-body-sm text-on-surface-variant">
                    {h.verification_remarks ?? h.status}
                  </span>
                )}
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Batch ID
                    </th>
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Agent
                    </th>
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Slips
                    </th>
                    <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                      Expected / Verified
                    </th>
                    <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                      Status
                    </th>
                    <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/40">
                  {handovers?.items.map((h) => (
                    <tr key={h.id}>
                      <td className="py-3.5 px-4">
                        <span className="font-mono text-mono-md font-semibold text-primary block">
                          {h.handover_reference}
                        </span>
                        <span className="text-body-sm text-on-surface-variant">
                          {formatDateShort(h.handover_date)} · {h.handover_mode}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-semibold text-on-surface block">
                          {h.agent_name}
                        </span>
                        <span className="font-mono text-body-sm text-on-surface-variant">
                          {h.agent_code} {h.branch_name ? `· ${h.branch_name}` : ""}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 tabular-nums text-body-sm">
                        {h.items.length} slips
                      </td>
                      <td className="py-3.5 px-4 text-right tabular-nums">
                        <strong className="text-on-surface block">
                          {formatInr(h.expected_total_inr)}
                        </strong>
                        {h.verified_total_inr && (
                          <span className="text-body-sm text-on-surface-variant">
                            Verified: {formatInr(h.verified_total_inr)}
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <StatusBadge status={h.status} />
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        {h.status === "SUBMITTED" ? (
                          <div className="inline-flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setVerifyTarget(h);
                                setVerifyAction("VERIFY");
                                setVerifiedCashInr(h.expected_total_inr);
                                setDiscrepancyReason("");
                              }}
                              className="px-3 py-1.5 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold cursor-pointer"
                            >
                              Verify Cash
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setVerifyTarget(h);
                                setVerifyAction("REJECT");
                                setVerifiedCashInr("");
                              }}
                              className="px-3 py-1.5 rounded-lg border border-error/50 text-error text-label-md font-semibold cursor-pointer"
                            >
                              Reject
                            </button>
                          </div>
                        ) : (
                          <span className="text-body-sm text-on-surface-variant">
                            {h.verification_remarks ?? h.status}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )
      ) : tab === "DISCREPANCIES" ? (
        (discrepancies?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No cash discrepancies recorded"
            description="Cash shortages or excesses detected during handover verification appear here with full audit history."
          />
        ) : (
          <div className="flex flex-col gap-3">
            {discrepancies?.items.map((d) => (
              <article
                key={d.id}
                className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-mono-md font-semibold text-primary">
                        {d.discrepancy_reference}
                      </span>
                      <StatusBadge status={d.status} />
                      <StatusBadge status={d.discrepancy_type} />
                    </div>
                    <p className="text-body-sm text-on-surface-variant mt-1">
                      Handover <strong>{d.handover_reference}</strong> · Agent{" "}
                      <strong>{d.agent_name}</strong> ({d.agent_code}) · Variance:{" "}
                      <strong className="text-error tabular-nums">
                        {formatInr(d.variance_amount_inr)}
                      </strong>{" "}
                      (Expected {formatInr(d.expected_amount_inr)}, Actual{" "}
                      {formatInr(d.actual_amount_inr)})
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setDiscTarget(d);
                      setDiscStatus(
                        d.status === "OPEN" ? "ADJUSTED" : "RESOLVED",
                      );
                      setDiscNotes("");
                    }}
                    className="px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold cursor-pointer"
                  >
                    Adjust / Resolve
                  </button>
                </div>
                <p className="text-body-sm text-on-surface">
                  <strong>Reason:</strong> {d.reason}
                </p>
                <div className="p-3 rounded-lg bg-surface-container-low/70 border border-outline-variant/40 flex flex-col gap-1">
                  <span className="text-label-sm font-semibold text-on-surface-variant">
                    Discrepancy History ({d.history.length})
                  </span>
                  {d.history.map((h) => (
                    <span key={h.id} className="text-body-sm text-on-surface">
                      <strong>{h.action}</strong> ({formatDateTime(h.acted_at)}):{" "}
                      {h.notes}
                    </span>
                  ))}
                </div>
              </article>
            ))}
          </div>
        )
      ) : (tracking?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="No approved payments found"
          description="Approved payments appear here for separate bank statement settlement matching."
        />
      ) : (
        <ResponsiveListView
          items={tracking?.items ?? []}
          renderMobileCard={(row) => (
            <div key={row.approved_payment_id} className="p-4 flex flex-col gap-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <span className="font-mono text-mono-md font-semibold text-primary block">
                    {row.receipt_number ?? row.submission_reference}
                  </span>
                  <span className="font-semibold text-on-surface block truncate">
                    {row.member_name} ({row.member_code})
                  </span>
                  <span className="text-body-sm text-on-surface-variant block">
                    {row.payment_mode} · {formatDateShort(row.transaction_date)}
                    {row.branch_name ? ` · ${row.branch_name}` : ""}
                  </span>
                </div>
                <div className="text-right shrink-0">
                  <strong className="font-headline text-title-md text-on-surface tabular-nums block">
                    {formatInr(row.amount_inr)}
                  </strong>
                  <div className="mt-1">
                    <StatusBadge status={row.settlement_tracking_status} />
                  </div>
                </div>
              </div>
              {row.bank_reconciliation && (
                <span className="font-mono text-body-sm text-on-surface-variant">
                  Bank Ref: {row.bank_reconciliation.bank_statement_ref}
                </span>
              )}
              {!row.is_reversed && !row.bank_reconciliation ? (
                <button
                  type="button"
                  onClick={() => {
                    setBankTarget(row);
                    setBankSettledAmt(row.amount_inr);
                    setBankStmtRef("");
                    setBankStatus("SETTLED");
                  }}
                  className="w-full min-h-[40px] px-3 py-1.5 rounded-lg bg-primary text-on-primary text-label-md font-semibold cursor-pointer"
                >
                  Match Bank Statement
                </button>
              ) : (
                <span className="font-mono text-body-sm text-on-surface-variant">
                  {row.bank_reconciliation?.reconciliation_reference ??
                    row.handover_reference ??
                    "—"}
                </span>
              )}
            </div>
          )}
          renderDesktopTable={() => (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Payment / Receipt
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Member
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Mode
                  </th>
                  <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                    Approved INR
                  </th>
                  <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                    Settlement Status
                  </th>
                  <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                    Reconcile
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/40">
                {tracking?.items.map((row) => (
                  <tr key={row.approved_payment_id}>
                    <td className="py-3.5 px-4">
                      <span className="font-mono text-mono-md font-semibold text-primary block">
                        {row.receipt_number ?? row.submission_reference}
                      </span>
                      <span className="text-body-sm text-on-surface-variant">
                        {formatDateShort(row.transaction_date)}
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="font-semibold text-on-surface block">
                        {row.member_name}
                      </span>
                      <span className="font-mono text-body-sm text-on-surface-variant">
                        {row.member_code} {row.branch_name ? `· ${row.branch_name}` : ""}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-body-sm">{row.payment_mode}</td>
                    <td className="py-3.5 px-4 text-right tabular-nums font-semibold">
                      {formatInr(row.amount_inr)}
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge status={row.settlement_tracking_status} />
                      {row.bank_reconciliation && (
                        <span className="font-mono text-body-sm text-on-surface-variant block mt-1">
                          {row.bank_reconciliation.bank_statement_ref}
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-right whitespace-nowrap">
                      {!row.is_reversed && !row.bank_reconciliation ? (
                        <button
                          type="button"
                          onClick={() => {
                            setBankTarget(row);
                            setBankSettledAmt(row.amount_inr);
                            setBankStmtRef("");
                            setBankStatus("SETTLED");
                          }}
                          className="px-3 py-1.5 rounded-lg bg-primary text-on-primary text-label-md font-semibold cursor-pointer"
                        >
                          Match Bank Statement
                        </button>
                      ) : (
                        <span className="font-mono text-body-sm text-on-surface-variant">
                          {row.bank_reconciliation?.reconciliation_reference ??
                            row.handover_reference ??
                            "—"}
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
