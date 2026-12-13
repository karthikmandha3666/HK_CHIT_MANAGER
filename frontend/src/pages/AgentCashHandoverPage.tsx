import { useCallback, useEffect, useMemo, useState } from "react";
import {
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type {
  CashHandoverListOut,
  CashHandoverOut,
  EligibleCashSlipOut,
  HandoverMode,
} from "../types/api";

export function AgentCashHandoverPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [eligible, setEligible] = useState<EligibleCashSlipOut[]>([]);
  const [handovers, setHandovers] = useState<CashHandoverListOut | null>(null);
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({});
  const [handoverMode, setHandoverMode] = useState<HandoverMode>("OFFICE_CASH");
  const [handoverDate, setHandoverDate] = useState(
    new Date().toISOString().slice(0, 10),
  );
  const [reportedTotal, setReportedTotal] = useState("");
  const [agentNotes, setAgentNotes] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const [slips, list] = await Promise.all([
        apiRequest<EligibleCashSlipOut[]>("/agent/cash-handovers/eligible-slips", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<CashHandoverListOut>("/agent/cash-handovers", {
          token,
          companyId: activeOrganisationId,
        }),
      ]);
      setEligible(slips);
      setHandovers(list);
      const initialSel: Record<string, boolean> = {};
      let sumPaise = 0n;
      for (const s of slips) {
        initialSel[s.payment_submission_id] = true;
        const [i = "0", d = "00"] = s.amount_inr.split(".");
        sumPaise += BigInt(i) * 100n + BigInt(d.padEnd(2, "0").slice(0, 2));
      }
      setSelectedIds(initialSel);
      setReportedTotal(
        slips.length > 0
          ? `${sumPaise / 100n}.${(sumPaise % 100n).toString().padStart(2, "0")}`
          : "",
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to load eligible cash collections." },
      );
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const selectedExpectedStr = useMemo(() => {
    let sum = 0n;
    for (const s of eligible) {
      if (!selectedIds[s.payment_submission_id]) continue;
      const [i = "0", d = "00"] = s.amount_inr.split(".");
      sum += BigInt(i) * 100n + BigInt(d.padEnd(2, "0").slice(0, 2));
    }
    return `${sum / 100n}.${(sum % 100n).toString().padStart(2, "0")}`;
  }, [eligible, selectedIds]);

  const toggleSlip = (id: string) => {
    setSelectedIds((prev) => {
      const next = { ...prev, [id]: !prev[id] };
      let sum = 0n;
      for (const s of eligible) {
        if (!next[s.payment_submission_id]) continue;
        const [i = "0", d = "00"] = s.amount_inr.split(".");
        sum += BigInt(i) * 100n + BigInt(d.padEnd(2, "0").slice(0, 2));
      }
      setReportedTotal(
        sum > 0n ? `${sum / 100n}.${(sum % 100n).toString().padStart(2, "0")}` : "",
      );
      return next;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    const ids = eligible
      .filter((s) => selectedIds[s.payment_submission_id])
      .map((s) => s.payment_submission_id);
    if (ids.length === 0) {
      setError({ message: "Select at least one collected cash slip to hand over." });
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiRequest<CashHandoverOut>("/agent/cash-handovers", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: {
          handover_mode: handoverMode,
          handover_date: handoverDate,
          submission_ids: ids,
          reported_total_inr: reportedTotal,
          agent_notes: agentNotes.trim() || null,
        },
      });
      setNotice(
        `Batch ${created.handover_reference} (${formatInr(created.expected_total_inr)}) sent to Company Admin for cash verification.`,
      );
      setAgentNotes("");
      await loadData();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to create cash handover batch." },
      );
    } finally {
      setSubmitting(false);
    }
  };

  const checkedCount = eligible.filter((s) => selectedIds[s.payment_submission_id]).length;

  return (
    <MobilePortalShell
      portalLabel={activeMembership?.organisation_name ?? "Agent Portal"}
      title="Cash Handover to Admin"
      subtitle="Bundle un-handed provisional cash collections for physical verification."
      backTo="/agent/members"
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {loading ? (
        <LoadingState label="Loading collected cash slips..." />
      ) : (
        <div className="flex flex-col gap-4">
          <section className="rounded-xl bg-primary text-on-primary p-4 flex items-center justify-between gap-3 shadow-sm">
            <div>
              <span className="text-body-sm text-inverse-primary block">
                Selected Cash to Hand Over
              </span>
              <strong className="font-headline text-display-sm tabular-nums">
                {formatInr(selectedExpectedStr)}
              </strong>
            </div>
            <span className="text-label-md text-inverse-primary shrink-0">
              {checkedCount} {checkedCount === 1 ? "Slip" : "Slips"}
            </span>
          </section>

          {eligible.length === 0 ? (
            <EmptyState
              title="No un-handed cash slips"
              description="All provisional cash collections you recorded are already submitted in a handover batch."
            />
          ) : (
            <form
              onSubmit={handleSubmit}
              className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3"
            >
              <h2 className="font-headline text-headline-sm text-on-surface">
                Collections in This Batch
              </h2>
              <div className="divide-y divide-outline-variant/40">
                {eligible.map((slip) => (
                  <label
                    key={slip.payment_submission_id}
                    className="py-2.5 flex items-center justify-between gap-2 cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <input
                        type="checkbox"
                        checked={Boolean(selectedIds[slip.payment_submission_id])}
                        onChange={() => toggleSlip(slip.payment_submission_id)}
                        className="w-4 h-4 accent-secondary"
                      />
                      <div className="min-w-0">
                        <span className="text-body-md font-semibold text-on-surface block truncate">
                          {slip.member_name} ({slip.member_code})
                        </span>
                        <span className="font-mono text-body-sm text-on-surface-variant block">
                          {slip.provisional_ack_number ?? slip.submission_reference} ·{" "}
                          {formatDateShort(slip.transaction_date)}
                        </span>
                      </div>
                    </div>
                    <strong className="tabular-nums text-body-md text-on-surface shrink-0">
                      {formatInr(slip.amount_inr)}
                    </strong>
                  </label>
                ))}
              </div>

              <label className="flex flex-col gap-1 pt-2">
                <span className="text-label-md font-semibold text-on-surface">
                  Handover Mode
                </span>
                <select
                  value={handoverMode}
                  onChange={(e) => setHandoverMode(e.target.value as HandoverMode)}
                  className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
                >
                  <option value="OFFICE_CASH">OFFICE_CASH (Company Counter)</option>
                  <option value="BANK_DEPOSIT">BANK_DEPOSIT (Branch Cash Deposit)</option>
                </select>
              </label>

              <div className="grid grid-cols-2 gap-2.5">
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Handover Date
                  </span>
                  <input
                    type="date"
                    required
                    value={handoverDate}
                    onChange={(e) => setHandoverDate(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Reported Cash (₹)
                  </span>
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    required
                    value={reportedTotal}
                    onChange={(e) => setReportedTotal(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-sm"
                  />
                </label>
              </div>

              <label className="flex flex-col gap-1">
                <span className="text-label-md font-semibold text-on-surface">
                  Denomination / Notes for Admin
                </span>
                <input
                  type="text"
                  value={agentNotes}
                  onChange={(e) => setAgentNotes(e.target.value)}
                  placeholder="e.g., 12 x ₹500 notes"
                  className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                />
              </label>

              <button
                type="submit"
                disabled={submitting || checkedCount === 0}
                className="w-full py-3 px-4 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold disabled:opacity-60 cursor-pointer"
              >
                {submitting
                  ? "Submitting Handover..."
                  : `Submit ${formatInr(selectedExpectedStr)} Handover`}
              </button>
            </form>
          )}

          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3">
            <h2 className="font-headline text-headline-sm text-on-surface">
              My Recent Handovers ({handovers?.total ?? 0})
            </h2>
            {(handovers?.items.length ?? 0) === 0 ? (
              <p className="text-body-sm text-on-surface-variant">
                No handover batches submitted yet.
              </p>
            ) : (
              handovers?.items.map((h) => (
                <div
                  key={h.id}
                  className="p-3 rounded-lg bg-surface-container-low/60 border border-outline-variant/40 flex flex-col gap-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-mono-sm font-semibold text-primary">
                      {h.handover_reference}
                    </span>
                    <StatusBadge status={h.status} />
                  </div>
                  <div className="flex justify-between text-body-sm">
                    <span>
                      {h.handover_mode} · {formatDateShort(h.handover_date)} ({h.items.length} slips)
                    </span>
                    <strong className="tabular-nums">{formatInr(h.expected_total_inr)}</strong>
                  </div>
                  {h.verification_remarks && (
                    <span className="text-body-sm text-on-surface-variant">
                      Admin Note: {h.verification_remarks}
                    </span>
                  )}
                </div>
              ))
            )}
          </section>
        </div>
      )}
    </MobilePortalShell>
  );
}
