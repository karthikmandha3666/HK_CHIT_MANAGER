import { useEffect, useMemo, useState, type FormEvent } from "react";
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
import { formatDateShort, formatInr } from "../lib/formatters";
import type {
  AuctionMode,
  AuctionScheduleCycleOut,
  ChitAuctionListOut,
  ChitAuctionOut,
  ChitSchemeListOut,
  EligibleSubscribersResponseOut,
  PrizePayoutListOut,
  PrizePayoutOut,
  SchemeAuctionReportOut,
} from "../types/api";

export function CompanyAuctionsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [schemes, setSchemes] = useState<ChitSchemeListOut | null>(null);
  const [selectedSchemeId, setSelectedSchemeId] = useState<string>("");
  const [schedule, setSchedule] = useState<AuctionScheduleCycleOut[]>([]);
  const [selectedInstalmentId, setSelectedInstalmentId] = useState<string>("");
  const [eligibility, setEligibility] = useState<EligibleSubscribersResponseOut | null>(
    null,
  );
  const [auctions, setAuctions] = useState<ChitAuctionListOut | null>(null);
  const [payouts, setPayouts] = useState<PrizePayoutListOut | null>(null);
  const [report, setReport] = useState<SchemeAuctionReportOut | null>(null);
  const [selectedPayout, setSelectedPayout] = useState<PrizePayoutOut | null>(null);
  const [selectedAuction, setSelectedAuction] = useState<ChitAuctionOut | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Record Auction Form state
  const [auctionDate, setAuctionDate] = useState(
    new Date().toISOString().slice(0, 10),
  );
  const [auctionMode, setAuctionMode] = useState<AuctionMode>("COMPETITIVE_BID");
  const [winningSubId, setWinningSubId] = useState("");
  const [bidDiscountInr, setBidDiscountInr] = useState("25000");
  const [otherDeductionsInr, setOtherDeductionsInr] = useState("0");
  const [requireZeroOverdue, setRequireZeroOverdue] = useState(true);
  const [waiverReason, setWaiverReason] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Payout workflow inputs
  const [suretyNotes, setSuretyNotes] = useState("");
  const [approvalNotes, setApprovalNotes] = useState("");
  const [bankRef, setBankRef] = useState("");
  const [bankMode, setBankMode] = useState("NEFT");
  const [bankPaidDate, setBankPaidDate] = useState(
    new Date().toISOString().slice(0, 10),
  );
  const [actionReason, setActionReason] = useState("");
  const [acting, setActing] = useState(false);

  async function loadAll(schemeIdOverride?: string) {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const [schemeRes, aucRes, payRes, repRes] = await Promise.all([
        apiRequest<ChitSchemeListOut>("/company/schemes?status=ACTIVE&page_size=50", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<ChitAuctionListOut>("/company/auctions", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<PrizePayoutListOut>("/company/payouts", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<SchemeAuctionReportOut>("/company/reports/scheme-auctions", {
          token,
          companyId: activeOrganisationId,
        }),
      ]);
      setSchemes(schemeRes);
      setAuctions(aucRes);
      setPayouts(payRes);
      setReport(repRes);

      const targetSchemeId =
        schemeIdOverride ||
        (selectedSchemeId && schemeRes.items.some((s) => s.id === selectedSchemeId)
          ? selectedSchemeId
          : schemeRes.items[0]?.id || "");
      setSelectedSchemeId(targetSchemeId);

      if (targetSchemeId) {
        const sched = await apiRequest<AuctionScheduleCycleOut[]>(
          `/company/auctions/schedule?scheme_id=${targetSchemeId}`,
          { token, companyId: activeOrganisationId },
        );
        setSchedule(sched);
        const openCycle =
          sched.find((c) => !c.auction_id) || sched[0] || null;
        if (openCycle) {
          setSelectedInstalmentId(openCycle.instalment_id);
        } else {
          setSelectedInstalmentId("");
          setEligibility(null);
        }
      } else {
        setSchedule([]);
        setSelectedInstalmentId("");
        setEligibility(null);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to load auctions and payouts workspace." });
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, activeOrganisationId]);

  useEffect(() => {
    async function loadCycleEligibility() {
      if (!token || !activeOrganisationId || !selectedSchemeId || !selectedInstalmentId) {
        setEligibility(null);
        return;
      }
      try {
        const elig = await apiRequest<EligibleSubscribersResponseOut>(
          `/company/auctions/eligible-subscribers?scheme_id=${selectedSchemeId}&instalment_id=${selectedInstalmentId}`,
          { token, companyId: activeOrganisationId },
        );
        setEligibility(elig);
        const firstStrict = elig.eligible_subscribers.find((s) => s.is_eligible_strict);
        setWinningSubId(
          firstStrict?.subscription_id ||
            elig.eligible_subscribers[0]?.subscription_id ||
            "",
        );
        setBidDiscountInr(elig.min_bid_discount_inr);
      } catch (err) {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        }
      }
    }
    void loadCycleEligibility();
  }, [token, activeOrganisationId, selectedSchemeId, selectedInstalmentId]);

  const previewMath = useMemo(() => {
    if (!eligibility) return null;
    const chitVal = Number(eligibility.chit_value_inr) || 0;
    const commPct = Number(eligibility.foreman_commission_percent) || 0;
    const subCount = Math.max(1, eligibility.subscriber_count || 1);
    const bidAmt =
      auctionMode === "LOTTERY_DRAW"
        ? Number(eligibility.min_bid_discount_inr) || 0
        : Number(bidDiscountInr) || 0;
    const deductions = Number(otherDeductionsInr) || 0;
    const commInr = Math.round(chitVal * commPct) / 100;
    const netPayout = Math.max(0, chitVal - bidAmt - deductions);
    const divPool = Math.max(0, bidAmt - commInr);
    const perTicket = Math.floor((divPool / subCount) * 100) / 100;
    return { commInr, netPayout, divPool, perTicket };
  }, [eligibility, auctionMode, bidDiscountInr, otherDeductionsInr]);

  async function handleRecordAuction(e: FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId || !selectedSchemeId || !selectedInstalmentId) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiRequest<ChitAuctionOut>("/company/auctions", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: {
          scheme_id: selectedSchemeId,
          instalment_id: selectedInstalmentId,
          auction_date: auctionDate,
          auction_mode: auctionMode,
          winning_subscription_id: winningSubId,
          bid_discount_inr:
            auctionMode === "LOTTERY_DRAW"
              ? eligibility?.min_bid_discount_inr || bidDiscountInr
              : bidDiscountInr,
          other_deductions_inr: otherDeductionsInr || "0",
          require_zero_overdue: requireZeroOverdue,
          eligibility_waiver_reason: !requireZeroOverdue ? waiverReason : null,
          notes: notes || null,
        },
      });
      setNotice(
        `Auction ${created.auction_reference} recorded! Dividend ${formatInr(created.per_ticket_dividend_inr)}/ticket applied; Payout ${created.latest_payout?.payout_reference || ""} queued.`,
      );
      setSelectedAuction(created);
      if (created.latest_payout) {
        setSelectedPayout(created.latest_payout);
      }
      await loadAll(selectedSchemeId);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to record auction." });
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleVerifySurety(payoutId: string) {
    if (!token || !activeOrganisationId) return;
    setActing(true);
    setError(null);
    try {
      const updated = await apiRequest<PrizePayoutOut>(
        `/company/payouts/${payoutId}/verify-surety`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: { surety_notes: suretyNotes || "Surety documents verified" },
        },
      );
      setSelectedPayout(updated);
      setNotice(`Surety verified for ${updated.payout_reference}. Ready for approval.`);
      setSuretyNotes("");
      await loadAll(selectedSchemeId);
    } catch (err) {
      if (err instanceof ApiError) setError({ code: err.code, message: err.message });
    } finally {
      setActing(false);
    }
  }

  async function handleApprovePayout(payoutId: string) {
    if (!token || !activeOrganisationId) return;
    setActing(true);
    setError(null);
    try {
      const updated = await apiRequest<PrizePayoutOut>(
        `/company/payouts/${payoutId}/approve`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: { approval_notes: approvalNotes || "Approved by Company Admin" },
        },
      );
      setSelectedPayout(updated);
      setNotice(
        `Payout ${updated.payout_reference} approved (APPROVED_FOR_PAYOUT). Pending external bank transfer ref.`,
      );
      setApprovalNotes("");
      await loadAll(selectedSchemeId);
    } catch (err) {
      if (err instanceof ApiError) setError({ code: err.code, message: err.message });
    } finally {
      setActing(false);
    }
  }

  async function handleMarkBankPaid(payoutId: string) {
    if (!token || !activeOrganisationId) return;
    setActing(true);
    setError(null);
    try {
      const updated = await apiRequest<PrizePayoutOut>(
        `/company/payouts/${payoutId}/mark-bank-paid`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: {
            bank_transfer_ref: bankRef,
            bank_transfer_mode: bankMode,
            bank_paid_date: bankPaidDate,
          },
        },
      );
      setSelectedPayout(updated);
      setNotice(`Payout ${updated.payout_reference} marked BANK_PAID (Ref: ${bankRef}).`);
      setBankRef("");
      await loadAll(selectedSchemeId);
    } catch (err) {
      if (err instanceof ApiError) setError({ code: err.code, message: err.message });
    } finally {
      setActing(false);
    }
  }

  async function handleReversePayout(payoutId: string) {
    if (!token || !activeOrganisationId) return;
    setActing(true);
    setError(null);
    try {
      const updated = await apiRequest<PrizePayoutOut>(
        `/company/payouts/${payoutId}/reverse`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: { reason: actionReason || "Reversed by Company Admin" },
        },
      );
      setSelectedPayout(updated);
      setNotice(`Payout ${updated.payout_reference} reversed cleanly.`);
      setActionReason("");
      await loadAll(selectedSchemeId);
    } catch (err) {
      if (err instanceof ApiError) setError({ code: err.code, message: err.message });
    } finally {
      setActing(false);
    }
  }

  async function handleCancelAuction(auctionId: string) {
    if (!token || !activeOrganisationId) return;
    setActing(true);
    setError(null);
    try {
      const cancelled = await apiRequest<ChitAuctionOut>(
        `/company/auctions/${auctionId}/cancel`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: { reason: actionReason || "Cancelled for re-auction" },
        },
      );
      setSelectedAuction(cancelled);
      setNotice(
        `Auction ${cancelled.auction_reference} cancelled; dividend rebates & ticket win status restored.`,
      );
      setActionReason("");
      await loadAll(selectedSchemeId);
    } catch (err) {
      if (err instanceof ApiError) setError({ code: err.code, message: err.message });
    } finally {
      setActing(false);
    }
  }

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name || "Active Company"}
      title="Chit Auctions & Prize Payouts"
      subtitle="Conduct monthly auctions using versioned scheme bounds, auto-apply member dividends, and separate surety approval from bank disbursement."
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {loading ? (
        <LoadingState label="Loading chit auctions and payout queue..." />
      ) : (
        <div className="flex flex-col gap-6">
          {/* KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">
                Total Auctions Recorded
              </span>
              <strong className="font-headline text-headline-lg text-on-surface tabular-nums mt-1 block">
                {report?.total_auctions ?? 0}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">
                Pending Surety Checks
              </span>
              <strong className="font-headline text-headline-lg text-warning tabular-nums mt-1 block">
                {payouts?.pending_surety_count ?? 0}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">
                Approved Awaiting Bank
              </span>
              <strong className="font-headline text-headline-lg text-secondary tabular-nums mt-1 block">
                {payouts?.approved_awaiting_bank_count ?? 0}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">
                Bank Disbursed Total
              </span>
              <strong className="font-headline text-headline-lg text-success tabular-nums mt-1 block">
                {formatInr(payouts?.bank_paid_total_inr ?? "0")}
              </strong>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Record Monthly Auction Form (Stitch 5 cols) */}
            <section className="lg:col-span-5 bg-surface-container-lowest rounded-md border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-4">
              <h2 className="font-headline text-headline-md text-on-surface">
                Record Monthly Auction
              </h2>
              {!schemes?.items.length ? (
                <EmptyState
                  title="No Active Schemes"
                  description="Activate a chit scheme and enrol all subscribers before conducting an auction."
                />
              ) : (
                <form onSubmit={handleRecordAuction} className="flex flex-col gap-4">
                  <label className="flex flex-col gap-1.5">
                    <span className="text-label-md text-on-surface-variant">
                      Active Chit Scheme
                    </span>
                    <select
                      aria-label="Active Chit Scheme"
                      value={selectedSchemeId}
                      onChange={(e) => {
                        setSelectedSchemeId(e.target.value);
                        void loadAll(e.target.value);
                      }}
                      className="px-3 py-2.5 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                    >
                      {schemes.items.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.scheme_code}) · {formatInr(s.chit_value_inr)}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="flex flex-col gap-1.5">
                    <span className="text-label-md text-on-surface-variant">
                      Instalment Cycle
                    </span>
                    <select
                      aria-label="Instalment Cycle"
                      value={selectedInstalmentId}
                      onChange={(e) => setSelectedInstalmentId(e.target.value)}
                      className="px-3 py-2.5 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                    >
                      {schedule.map((c) => (
                        <option key={c.instalment_id} value={c.instalment_id}>
                          Cycle #{c.instalment_number} ({formatDateShort(c.due_date)})
                          {c.auction_reference ? ` · ${c.auction_reference}` : " · Open"}
                        </option>
                      ))}
                    </select>
                  </label>

                  <div className="grid grid-cols-2 gap-3">
                    <label className="flex flex-col gap-1.5">
                      <span className="text-label-md text-on-surface-variant">
                        Auction Date
                      </span>
                      <input
                        type="date"
                        value={auctionDate}
                        onChange={(e) => setAuctionDate(e.target.value)}
                        required
                        className="px-3 py-2 rounded border border-outline-variant text-body-md"
                      />
                    </label>
                    <label className="flex flex-col gap-1.5">
                      <span className="text-label-md text-on-surface-variant">
                        Auction Mode
                      </span>
                      <select
                        aria-label="Auction Mode"
                        value={auctionMode}
                        onChange={(e) => setAuctionMode(e.target.value as AuctionMode)}
                        className="px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      >
                        <option value="COMPETITIVE_BID">Competitive Bid</option>
                        <option value="LOTTERY_DRAW">Draw by Lot</option>
                      </select>
                    </label>
                  </div>

                  {eligibility && (
                    <>
                      <label className="flex flex-col gap-1.5">
                        <span className="text-label-md text-on-surface-variant">
                          Winning Eligible Subscriber (Non-Prized Tickets:{" "}
                          {eligibility.eligible_subscribers.length})
                        </span>
                        <select
                          aria-label="Winning Eligible Subscriber"
                          value={winningSubId}
                          onChange={(e) => setWinningSubId(e.target.value)}
                          required
                          className="px-3 py-2.5 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                        >
                          {eligibility.eligible_subscribers.map((sub) => (
                            <option key={sub.subscription_id} value={sub.subscription_id}>
                              Ticket #{sub.ticket_number} — {sub.member_name} ({sub.member_code})
                              {sub.overdue_dues_count > 0
                                ? ` · ${sub.overdue_dues_count} overdue`
                                : " · Eligible"}
                            </option>
                          ))}
                        </select>
                      </label>

                      <div className="grid grid-cols-2 gap-3">
                        <label className="flex flex-col gap-1.5">
                          <span className="text-label-md text-on-surface-variant">
                            Bid Discount INR ({eligibility.min_bid_discount_percent}%–
                            {eligibility.max_bid_discount_percent}%)
                          </span>
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            disabled={auctionMode === "LOTTERY_DRAW"}
                            value={
                              auctionMode === "LOTTERY_DRAW"
                                ? eligibility.min_bid_discount_inr
                                : bidDiscountInr
                            }
                            onChange={(e) => setBidDiscountInr(e.target.value)}
                            className="px-3 py-2 rounded border border-outline-variant text-body-md tabular-nums"
                          />
                        </label>
                        <label className="flex flex-col gap-1.5">
                          <span className="text-label-md text-on-surface-variant">
                            Other Deductions (INR)
                          </span>
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            value={otherDeductionsInr}
                            onChange={(e) => setOtherDeductionsInr(e.target.value)}
                            className="px-3 py-2 rounded border border-outline-variant text-body-md tabular-nums"
                          />
                        </label>
                      </div>

                      <label className="flex items-center gap-2 text-body-sm text-on-surface">
                        <input
                          type="checkbox"
                          checked={requireZeroOverdue}
                          onChange={(e) => setRequireZeroOverdue(e.target.checked)}
                        />
                        <span>Require zero overdue unpaid dues for eligibility</span>
                      </label>

                      {!requireZeroOverdue && (
                        <label className="flex flex-col gap-1.5">
                          <span className="text-label-md text-on-surface-variant">
                            Eligibility Waiver Reason
                          </span>
                          <input
                            type="text"
                            required
                            minLength={5}
                            placeholder="Company Admin written approval reason"
                            value={waiverReason}
                            onChange={(e) => setWaiverReason(e.target.value)}
                            className="px-3 py-2 rounded border border-outline-variant text-body-md"
                          />
                        </label>
                      )}

                      <label className="flex flex-col gap-1.5">
                        <span className="text-label-md text-on-surface-variant">
                          Minutes / Remarks
                        </span>
                        <input
                          type="text"
                          placeholder="Optional auction minutes reference"
                          value={notes}
                          onChange={(e) => setNotes(e.target.value)}
                          className="px-3 py-2 rounded border border-outline-variant text-body-md"
                        />
                      </label>

                      {previewMath && (
                        <div className="p-3.5 rounded bg-surface-container-low/70 border border-outline-variant/40 flex flex-col gap-2">
                          <div className="flex justify-between text-body-sm">
                            <span className="text-on-surface-variant">
                              Foreman Commission ({eligibility.foreman_commission_percent}%)
                            </span>
                            <span className="font-semibold tabular-nums">
                              {formatInr(previewMath.commInr.toFixed(2))}
                            </span>
                          </div>
                          <div className="flex justify-between text-title-md">
                            <span className="text-on-surface-variant">Net Prize Payable</span>
                            <span className="font-semibold text-primary tabular-nums">
                              {formatInr(previewMath.netPayout.toFixed(2))}
                            </span>
                          </div>
                          <div className="flex justify-between border-t border-outline-variant/40 pt-2">
                            <span className="text-label-md text-secondary">
                              Dividend per Ticket ({eligibility.subscriber_count})
                            </span>
                            <span className="font-headline text-headline-sm text-secondary tabular-nums">
                              {formatInr(previewMath.perTicket.toFixed(2))}
                            </span>
                          </div>
                        </div>
                      )}

                      <button
                        type="submit"
                        disabled={submitting || eligibility.already_auctioned || !winningSubId}
                        className="w-full py-2.5 px-4 rounded bg-primary text-on-primary hover:bg-primary-container disabled:opacity-50 cursor-pointer font-semibold"
                      >
                        {submitting
                          ? "Recording Auction..."
                          : eligibility.already_auctioned
                            ? "Cycle Already Auctioned"
                            : "Confirm Auction & Post Dividend"}
                      </button>
                    </>
                  )}
                </form>
              )}
            </section>

            {/* Recent Prize Payouts & Workflow Queue (Stitch 7 cols) */}
            <section className="lg:col-span-7 bg-surface-container-lowest rounded-md border border-outline-variant/50 shadow-sm overflow-hidden flex flex-col">
              <div className="px-6 py-4 border-b border-outline-variant/40 flex items-center justify-between">
                <h2 className="font-headline text-headline-md text-on-surface">
                  Prize Payout Workflow &amp; Surety Controls
                </h2>
                <span className="text-label-md text-on-surface-variant">
                  {payouts?.total ?? 0} records
                </span>
              </div>

              {!payouts?.items.length ? (
                <div className="p-6">
                  <EmptyState
                    title="No Prize Payouts Yet"
                    description="Record an auction on the left to generate a winner prize payout and subscriber dividends."
                  />
                </div>
              ) : (
                <ResponsiveListView
                  items={payouts.items}
                  renderMobileCard={(p) => (
                    <div key={p.id} className="p-4 flex flex-col gap-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="text-title-md font-semibold text-on-surface block">
                            {p.scheme_code} · #{p.instalment_number}
                          </span>
                          <span className="text-body-sm text-on-surface-variant block truncate">
                            {p.winning_member_name} • Ticket #{p.winning_ticket_number}
                          </span>
                          <span className="font-mono text-body-sm text-on-surface-variant block">
                            {p.payout_reference} ·{" "}
                            {p.surety_verified ? "Surety Verified" : "Surety Pending"}
                          </span>
                        </div>
                        <div className="text-right shrink-0">
                          <span className="font-headline text-title-md font-semibold text-on-surface tabular-nums block">
                            {formatInr(p.net_payout_inr)}
                          </span>
                          <div className="mt-1">
                            <StatusBadge status={p.status} />
                          </div>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setSelectedPayout(p)}
                        className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-outline-variant text-label-md font-semibold text-primary hover:bg-surface-container-low cursor-pointer"
                      >
                        Manage
                      </button>
                    </div>
                  )}
                  renderDesktopTable={() => (
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="bg-surface-container-low/60 border-b border-outline-variant/50">
                          <th className="px-4 py-3 text-label-md text-on-surface-variant">
                            Scheme / Cycle
                          </th>
                          <th className="px-4 py-3 text-label-md text-on-surface-variant">
                            Winner
                          </th>
                          <th className="px-4 py-3 text-label-md text-on-surface-variant">
                            Net Payout
                          </th>
                          <th className="px-4 py-3 text-label-md text-on-surface-variant">
                            Status
                          </th>
                          <th className="px-4 py-3 text-label-md text-on-surface-variant">
                            Action
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-outline-variant/30">
                        {payouts.items.map((p) => (
                          <tr key={p.id}>
                            <td className="px-4 py-3">
                              <span className="text-title-md text-on-surface block">
                                {p.scheme_code} · #{p.instalment_number}
                              </span>
                              <span className="text-body-sm text-on-surface-variant font-mono">
                                {p.payout_reference}
                              </span>
                            </td>
                            <td className="px-4 py-3">
                              <span className="text-body-md text-on-surface block">
                                {p.winning_member_name}
                              </span>
                              <span className="text-body-sm text-on-surface-variant">
                                Ticket #{p.winning_ticket_number} ·{" "}
                                {p.surety_verified ? "Surety Verified" : "Surety Pending"}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-title-md tabular-nums">
                              {formatInr(p.net_payout_inr)}
                            </td>
                            <td className="px-4 py-3">
                              <StatusBadge status={p.status} />
                            </td>
                            <td className="px-4 py-3">
                              <button
                                type="button"
                                onClick={() => setSelectedPayout(p)}
                                className="px-3 py-1.5 rounded border border-outline-variant text-label-md text-primary hover:bg-surface-container-low cursor-pointer"
                              >
                                Manage
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                />
              )}

              {selectedPayout && (
                <div className="p-6 border-t border-outline-variant/60 bg-surface-container-low/40 flex flex-col gap-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="font-headline text-headline-sm text-on-surface">
                        Manage Payout {selectedPayout.payout_reference}
                      </h3>
                      <p className="text-body-sm text-on-surface-variant">
                        Winner: {selectedPayout.winning_member_name} (Ticket #
                        {selectedPayout.winning_ticket_number}) · Net Payable{" "}
                        {formatInr(selectedPayout.net_payout_inr)} · Bank Ref:{" "}
                        {selectedPayout.bank_transfer_ref || "Not yet transferred"}
                      </p>
                    </div>
                    <StatusBadge status={selectedPayout.status} />
                  </div>

                  {selectedPayout.status === "RECORDED" && !selectedPayout.surety_verified && (
                    <div className="flex flex-col sm:flex-row gap-2">
                      <input
                        type="text"
                        placeholder="Surety & guarantor verification notes (e.g. DPN + 2 sureties checked)"
                        value={suretyNotes}
                        onChange={(e) => setSuretyNotes(e.target.value)}
                        className="flex-1 px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      />
                      <button
                        type="button"
                        disabled={acting}
                        onClick={() => void handleVerifySurety(selectedPayout.id)}
                        className="px-4 py-2 rounded bg-secondary text-on-secondary text-label-md font-semibold cursor-pointer"
                      >
                        Verify Surety
                      </button>
                    </div>
                  )}

                  {selectedPayout.status === "RECORDED" && selectedPayout.surety_verified && (
                    <div className="flex flex-col sm:flex-row gap-2">
                      <input
                        type="text"
                        placeholder="Approval remarks (optional)"
                        value={approvalNotes}
                        onChange={(e) => setApprovalNotes(e.target.value)}
                        className="flex-1 px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      />
                      <button
                        type="button"
                        disabled={acting}
                        onClick={() => void handleApprovePayout(selectedPayout.id)}
                        className="px-4 py-2 rounded bg-primary text-on-primary text-label-md font-semibold cursor-pointer"
                      >
                        Approve Payout
                      </button>
                    </div>
                  )}

                  {selectedPayout.status === "APPROVED_FOR_PAYOUT" && (
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                      <input
                        type="text"
                        placeholder="Bank UTR / NEFT Ref"
                        value={bankRef}
                        onChange={(e) => setBankRef(e.target.value)}
                        className="px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      />
                      <select
                        value={bankMode}
                        onChange={(e) => setBankMode(e.target.value)}
                        className="px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      >
                        <option value="NEFT">NEFT</option>
                        <option value="RTGS">RTGS</option>
                        <option value="IMPS">IMPS</option>
                        <option value="CHEQUE">CHEQUE</option>
                      </select>
                      <input
                        type="date"
                        value={bankPaidDate}
                        onChange={(e) => setBankPaidDate(e.target.value)}
                        className="px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      />
                      <button
                        type="button"
                        disabled={acting || bankRef.trim().length < 3}
                        onClick={() => void handleMarkBankPaid(selectedPayout.id)}
                        className="px-4 py-2 rounded bg-success text-on-success text-label-md font-semibold cursor-pointer"
                      >
                        Record Bank Transfer
                      </button>
                    </div>
                  )}

                  {selectedPayout.status !== "REVERSED" && (
                    <div className="flex flex-col sm:flex-row gap-2 pt-2 border-t border-outline-variant/40">
                      <input
                        type="text"
                        placeholder="Mandatory reason to reverse payout or cancel auction"
                        value={actionReason}
                        onChange={(e) => setActionReason(e.target.value)}
                        className="flex-1 px-3 py-2 rounded border border-outline-variant text-body-md bg-surface-container-lowest"
                      />
                      <button
                        type="button"
                        disabled={acting || actionReason.trim().length < 5}
                        onClick={() => void handleReversePayout(selectedPayout.id)}
                        className="px-3 py-2 rounded border border-error text-error text-label-md font-semibold cursor-pointer"
                      >
                        Reverse Payout
                      </button>
                      {selectedPayout.status !== "BANK_PAID" && (
                        <button
                          type="button"
                          disabled={acting || actionReason.trim().length < 5}
                          onClick={() => void handleCancelAuction(selectedPayout.auction_id)}
                          className="px-3 py-2 rounded bg-error text-on-error text-label-md font-semibold cursor-pointer"
                        >
                          Cancel Auction
                        </button>
                      )}
                    </div>
                  )}

                  {selectedPayout.history.length > 0 && (
                    <div className="text-body-sm text-on-surface-variant">
                      <strong className="text-on-surface block mb-1">
                        Payout Audit Trail
                      </strong>
                      <ul className="space-y-1">
                        {selectedPayout.history.map((h) => (
                          <li key={h.id}>
                            <span className="font-mono font-semibold">{h.action}</span> →{" "}
                            {h.new_status}: {h.notes}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>

          {/* Recorded Auctions History & Scheme Summary */}
          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-outline-variant/40 flex items-center justify-between">
              <h2 className="font-headline text-headline-md text-on-surface">
                Scheme Auction History
              </h2>
              <span className="text-label-md text-on-surface-variant">
                Commission Total: {formatInr(report?.total_foreman_commission_inr ?? "0")} ·
                Dividends Distributed:{" "}
                {formatInr(report?.total_dividends_distributed_inr ?? "0")}
              </span>
            </div>
            {!auctions?.items.length ? (
              <div className="p-6 text-body-md text-on-surface-variant">
                No auctions recorded yet.
              </div>
            ) : (
              <ResponsiveListView
                items={auctions.items}
                renderMobileCard={(a) => (
                  <div
                    key={a.id}
                    className={`p-4 flex flex-col gap-2 ${
                      selectedAuction?.id === a.id ? "bg-surface-container-low/50" : ""
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-mono text-body-sm font-semibold text-secondary block">
                          {a.auction_reference} · {a.auction_mode}
                        </span>
                        <span className="text-title-md font-semibold text-on-surface block">
                          {a.scheme_code} · Cycle #{a.instalment_number}
                        </span>
                        <span className="text-body-sm text-on-surface-variant block truncate">
                          Ticket #{a.winning_ticket_number} · {a.winning_member_name}
                        </span>
                      </div>
                      <StatusBadge status={a.status} />
                    </div>
                    <div className="grid grid-cols-2 gap-2 p-2.5 rounded-lg bg-surface-container-low/60 text-body-sm">
                      <div>
                        <span className="text-on-surface-variant block">Bid Discount</span>
                        <span className="font-semibold tabular-nums">
                          {formatInr(a.bid_discount_inr)} ({a.bid_discount_percent}%)
                        </span>
                      </div>
                      <div className="text-right">
                        <span className="text-on-surface-variant block">Dividend/Ticket</span>
                        <span className="font-semibold text-secondary tabular-nums">
                          {formatInr(a.per_ticket_dividend_inr)}
                        </span>
                      </div>
                    </div>
                  </div>
                )}
                renderDesktopTable={() => (
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="bg-surface-container-low/60 border-b border-outline-variant/50">
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Ref</th>
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Scheme / Cycle</th>
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Mode</th>
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Winner</th>
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Bid Discount</th>
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Dividend/Ticket</th>
                        <th className="px-4 py-3 text-label-md text-on-surface-variant">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-outline-variant/30">
                      {auctions.items.map((a) => (
                        <tr
                          key={a.id}
                          className={selectedAuction?.id === a.id ? "bg-surface-container-low/50" : ""}
                        >
                          <td className="px-4 py-3 font-mono text-body-sm">{a.auction_reference}</td>
                          <td className="px-4 py-3">
                            {a.scheme_code} · Cycle #{a.instalment_number}
                          </td>
                          <td className="px-4 py-3 text-body-sm">{a.auction_mode}</td>
                          <td className="px-4 py-3">
                            Ticket #{a.winning_ticket_number} · {a.winning_member_name}
                          </td>
                          <td className="px-4 py-3 tabular-nums">
                            {formatInr(a.bid_discount_inr)} ({a.bid_discount_percent}%)
                          </td>
                          <td className="px-4 py-3 tabular-nums font-semibold text-secondary">
                            {formatInr(a.per_ticket_dividend_inr)}
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge status={a.status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              />
            )}
          </section>
        </div>
      )}
    </CompanyWorkspaceShell>
  );
}
