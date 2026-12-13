import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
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
  ChitSchemeDetailOut,
  MemberListOut,
  MemberProfileOut,
  SubscriptionDueOut,
} from "../types/api";

type TabKey = "subscriptions" | "schedule" | "dues" | "terms" | "versions";

export function CompanySchemeDetailPage() {
  const { schemeId } = useParams<{ schemeId: string }>();
  const { token, activeOrganisationId, activeMembership } = useAuth();

  const [scheme, setScheme] = useState<ChitSchemeDetailOut | null>(null);
  const [members, setMembers] = useState<MemberProfileOut[]>([]);
  const [dues, setDues] = useState<SubscriptionDueOut[]>([]);
  const [activeTab, setActiveTab] = useState<TabKey>("subscriptions");
  const [instalmentFilter, setInstalmentFilter] = useState<string>("ALL");

  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [notice, setNotice] = useState<string | null>(null);

  // Enrol form
  const [selectedMemberId, setSelectedMemberId] = useState("");
  const [ticketNumber, setTicketNumber] = useState("");
  const [enrolNotes, setEnrolNotes] = useState("");

  // Edit/Amend form state synced from current_version
  const [editName, setEditName] = useState("");
  const [chitValueInr, setChitValueInr] = useState("");
  const [monthlyInstalmentInr, setMonthlyInstalmentInr] = useState("");
  const [durationMonths, setDurationMonths] = useState("");
  const [subscriberCount, setSubscriberCount] = useState("");
  const [startDate, setStartDate] = useState("");
  const [dueDay, setDueDay] = useState("");
  const [auctionDay, setAuctionDay] = useState("");
  const [foremanCommission, setForemanCommission] = useState("");
  const [admissionFeeInr, setAdmissionFeeInr] = useState("");
  const [lateFeePercent, setLateFeePercent] = useState("");
  const [minBidDiscount, setMinBidDiscount] = useState("");
  const [maxBidDiscount, setMaxBidDiscount] = useState("");
  const [psoNumber, setPsoNumber] = useState("");
  const [allowMultipleTickets, setAllowMultipleTickets] = useState(false);
  const [effectiveFrom, setEffectiveFrom] = useState("");
  const [changeReason, setChangeReason] = useState("");

  // Close form
  const [showCloseBox, setShowCloseBox] = useState(false);
  const [closureReason, setClosureReason] = useState("");

  const syncFormFromScheme = (data: ChitSchemeDetailOut) => {
    const v = data.current_version;
    setEditName(data.name);
    setChitValueInr(v.chit_value_inr);
    setMonthlyInstalmentInr(v.monthly_instalment_inr);
    setDurationMonths(String(v.duration_months));
    setSubscriberCount(String(v.subscriber_count));
    setStartDate(v.start_date);
    setDueDay(String(v.due_day_of_month));
    setAuctionDay(v.auction_day_of_month ? String(v.auction_day_of_month) : "");
    setForemanCommission(v.foreman_commission_percent);
    setAdmissionFeeInr(v.admission_fee_inr);
    setLateFeePercent(v.late_fee_percent);
    setMinBidDiscount(v.min_bid_discount_percent);
    setMaxBidDiscount(v.max_bid_discount_percent);
    setPsoNumber(v.pso_or_sanction_number ?? "");
    setAllowMultipleTickets(v.allow_multiple_tickets_per_member);
    setEffectiveFrom(v.start_date);
    setChangeReason("");
  };

  const loadAll = useCallback(async () => {
    if (!token || !activeOrganisationId || !schemeId) return;
    setLoading(true);
    setError(null);
    try {
      const [detailRes, membersRes, duesRes] = await Promise.all([
        apiRequest<ChitSchemeDetailOut>(`/company/schemes/${schemeId}`, {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<MemberListOut>("/company/members?status=ACTIVE&page_size=100", {
          token,
          companyId: activeOrganisationId,
        }),
        apiRequest<SubscriptionDueOut[]>(`/company/schemes/${schemeId}/dues`, {
          token,
          companyId: activeOrganisationId,
        }),
      ]);
      setScheme(detailRes);
      syncFormFromScheme(detailRes);
      setMembers(membersRes.items);
      if (membersRes.items.length > 0) {
        setSelectedMemberId((prev) => prev || membersRes.items[0].id);
      }
      setDues(duesRes);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load chit scheme details." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, schemeId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const runAction = async (fn: () => Promise<void>) => {
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Operation failed." });
      }
    } finally {
      setActionBusy(false);
    }
  };

  const refreshDuesQuietly = async () => {
    if (!token || !activeOrganisationId || !schemeId) return;
    const duesRes = await apiRequest<SubscriptionDueOut[]>(
      `/company/schemes/${schemeId}/dues`,
      { token, companyId: activeOrganisationId },
    );
    setDues(duesRes);
  };

  const applySchemeUpdate = async (updated: ChitSchemeDetailOut) => {
    setScheme(updated);
    syncFormFromScheme(updated);
    if (updated.dues_count > 0 || updated.status !== "DRAFT") {
      await refreshDuesQuietly();
    }
  };

  const handleEnrol = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !schemeId || !selectedMemberId) return;
    await runAction(async () => {
      const updated = await apiRequest<ChitSchemeDetailOut>(
        `/company/schemes/${schemeId}/subscriptions`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: {
            member_id: selectedMemberId,
            ticket_number: ticketNumber.trim()
              ? Number.parseInt(ticketNumber.trim(), 10)
              : null,
            notes: enrolNotes.trim() || null,
          },
        },
      );
      setTicketNumber("");
      setEnrolNotes("");
      await applySchemeUpdate(updated);
      setNotice("Member enrolled and ticket allocated.");
    });
  };

  const handleWithdraw = async (subscriptionId: string) => {
    if (!token || !activeOrganisationId || !schemeId) return;
    await runAction(async () => {
      const updated = await apiRequest<ChitSchemeDetailOut>(
        `/company/schemes/${schemeId}/subscriptions/${subscriptionId}/withdraw`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
        },
      );
      await applySchemeUpdate(updated);
      setNotice("Draft subscription withdrawn.");
    });
  };

  const handleActivate = async () => {
    if (!token || !activeOrganisationId || !schemeId) return;
    await runAction(async () => {
      const updated = await apiRequest<ChitSchemeDetailOut>(
        `/company/schemes/${schemeId}/activate`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
        },
      );
      await applySchemeUpdate(updated);
      setNotice(
        "Scheme activated! Version 1 is now locked and monthly schedules + member dues were generated.",
      );
    });
  };

  const handleGenerateDues = async () => {
    if (!token || !activeOrganisationId || !schemeId) return;
    await runAction(async () => {
      const res = await apiRequest<{
        scheme_id: string;
        created_count: number;
        total_dues_count: number;
      }>(`/company/schemes/${schemeId}/dues/generate`, {
        method: "POST",
        token,
        companyId: activeOrganisationId,
      });
      await refreshDuesQuietly();
      setNotice(
        `Member dues synced: ${res.created_count} created (${res.total_dues_count} total dues).`,
      );
    });
  };

  const handleTermsSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !schemeId || !scheme) return;
    const baseTerms = {
      chit_value_inr: chitValueInr.trim(),
      monthly_instalment_inr: monthlyInstalmentInr.trim(),
      duration_months: Number.parseInt(durationMonths, 10),
      subscriber_count: Number.parseInt(subscriberCount, 10),
      start_date: startDate,
      due_day_of_month: Number.parseInt(dueDay, 10),
      auction_day_of_month: auctionDay ? Number.parseInt(auctionDay, 10) : null,
      foreman_commission_percent: foremanCommission.trim(),
      admission_fee_inr: admissionFeeInr.trim() || "0.00",
      late_fee_percent: lateFeePercent.trim() || "0.00",
      min_bid_discount_percent: minBidDiscount.trim(),
      max_bid_discount_percent: maxBidDiscount.trim(),
      pso_or_sanction_number: psoNumber.trim() || null,
      allow_multiple_tickets_per_member: allowMultipleTickets,
    };

    await runAction(async () => {
      if (scheme.status === "DRAFT") {
        const updated = await apiRequest<ChitSchemeDetailOut>(
          `/company/schemes/${schemeId}`,
          {
            method: "PATCH",
            token,
            companyId: activeOrganisationId,
            body: {
              ...baseTerms,
              name: editName.trim(),
            },
          },
        );
        await applySchemeUpdate(updated);
        setNotice("Draft scheme terms updated.");
      } else {
        const updated = await apiRequest<ChitSchemeDetailOut>(
          `/company/schemes/${schemeId}/amendments`,
          {
            method: "POST",
            token,
            companyId: activeOrganisationId,
            body: {
              ...baseTerms,
              effective_from: effectiveFrom,
              change_reason: changeReason.trim(),
            },
          },
        );
        await applySchemeUpdate(updated);
        setNotice(
          "Versioned amendment created. Historical versions and past cycles remain preserved.",
        );
      }
    });
  };

  const handleCloseScheme = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !schemeId) return;
    await runAction(async () => {
      const updated = await apiRequest<ChitSchemeDetailOut>(
        `/company/schemes/${schemeId}/close`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: { closure_reason: closureReason.trim() },
        },
      );
      setShowCloseBox(false);
      setClosureReason("");
      await applySchemeUpdate(updated);
      setNotice("Scheme closed cleanly.");
    });
  };

  const filteredDues =
    instalmentFilter === "ALL"
      ? dues
      : dues.filter((d) => String(d.instalment_number) === instalmentFilter);

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title={scheme ? `${scheme.name} (${scheme.scheme_code})` : "Scheme Details"}
      subtitle={
        scheme
          ? `Version v${scheme.current_version_number} • ${scheme.status} • Due on day ${scheme.current_version.due_day_of_month}`
          : "Loading chit scheme configuration and schedules..."
      }
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/company/schemes"
            className="px-3 py-2 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low"
          >
            All Schemes
          </Link>
          {scheme?.status === "DRAFT" && (
            <button
              type="button"
              disabled={actionBusy}
              onClick={() => void handleActivate()}
              className="px-4 py-2 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold hover:bg-on-secondary-container disabled:opacity-50 cursor-pointer"
            >
              Activate Scheme &amp; Generate Schedule
            </button>
          )}
          {scheme?.status === "ACTIVE" && (
            <button
              type="button"
              disabled={actionBusy}
              onClick={() => setShowCloseBox((v) => !v)}
              className="px-3 py-2 rounded-lg border border-error text-error text-label-md font-semibold hover:bg-error-container/30 cursor-pointer"
            >
              Close Scheme
            </button>
          )}
        </div>
      }
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {showCloseBox && scheme?.status === "ACTIVE" && (
        <form
          onSubmit={handleCloseScheme}
          className="bg-error-container/30 border border-error/40 rounded-xl p-4 flex flex-col sm:flex-row items-stretch sm:items-end gap-3"
        >
          <label className="flex-1 flex flex-col gap-1">
            <span className="text-label-md font-semibold text-on-surface">
              Closure Reason (Audited) *
            </span>
            <input
              type="text"
              required
              minLength={5}
              value={closureReason}
              onChange={(e) => setClosureReason(e.target.value)}
              placeholder="e.g. Completed tenure or discontinued by board resolution"
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
            />
          </label>
          <button
            type="submit"
            disabled={actionBusy}
            className="px-4 py-2 rounded-lg bg-error text-on-error text-label-md font-semibold cursor-pointer"
          >
            Confirm Close
          </button>
        </form>
      )}

      {loading ? (
        <LoadingState label="Loading chit scheme details..." />
      ) : scheme ? (
        <>
          {/* Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4">
              <span className="text-body-sm text-on-surface-variant block">
                Status
              </span>
              <div className="mt-1">
                <StatusBadge status={scheme.status} />
              </div>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4">
              <span className="text-body-sm text-on-surface-variant block">
                Chit Pool Value
              </span>
              <span className="font-headline text-headline-md text-on-surface tabular-nums">
                {formatInr(scheme.current_version.chit_value_inr)}
              </span>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4">
              <span className="text-body-sm text-on-surface-variant block">
                Monthly Instalment
              </span>
              <span className="font-headline text-headline-md text-secondary tabular-nums">
                {formatInr(scheme.current_version.monthly_instalment_inr)}
              </span>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4">
              <span className="text-body-sm text-on-surface-variant block">
                Tickets Allocated
              </span>
              <span className="font-headline text-headline-md text-on-surface tabular-nums">
                {scheme.enrolled_count} / {scheme.current_version.subscriber_count}
              </span>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4">
              <span className="text-body-sm text-on-surface-variant block">
                Cycles &amp; Member Dues
              </span>
              <span className="font-headline text-headline-md text-on-surface tabular-nums">
                {scheme.instalments.length} / {scheme.dues_count}
              </span>
            </div>
          </div>

          {scheme.closure_reason && (
            <InfoBanner
              tone="warning"
              message={`Scheme Closed (${formatDateShort(scheme.closed_at)}): ${scheme.closure_reason}`}
            />
          )}

          {/* Navigation Tabs */}
          <div
            role="tablist"
            className="flex flex-wrap gap-2 border-b border-outline-variant/50 pb-3"
          >
            {(
              [
                ["subscriptions", `Subscriptions (${scheme.enrolled_count})`],
                ["schedule", `Instalment Schedule (${scheme.instalments.length})`],
                ["dues", `Member-Wise Dues (${dues.length})`],
                [
                  "terms",
                  scheme.status === "DRAFT"
                    ? "Edit Draft Terms"
                    : "Terms & Amend",
                ],
                ["versions", `Version History (${scheme.versions.length})`],
              ] as [TabKey, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={activeTab === key}
                onClick={() => setActiveTab(key)}
                className={`px-3.5 py-2 rounded-lg text-label-md font-semibold cursor-pointer transition-colors ${
                  activeTab === key
                    ? "bg-primary text-on-primary"
                    : "bg-surface-container-lowest border border-outline-variant/60 text-on-surface-variant hover:bg-surface-container-low"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* TAB 1: Subscriptions & Enrolment */}
          {activeTab === "subscriptions" && (
            <div className="flex flex-col gap-6">
              {scheme.status !== "CLOSED" && (
                <form
                  onSubmit={handleEnrol}
                  className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm grid grid-cols-1 md:grid-cols-4 gap-3 items-end"
                >
                  <label className="flex flex-col gap-1 md:col-span-2">
                    <span className="text-label-md font-semibold text-on-surface">
                      Enrol Active Member
                    </span>
                    <select
                      value={selectedMemberId}
                      onChange={(e) => setSelectedMemberId(e.target.value)}
                      className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
                    >
                      {members.length === 0 ? (
                        <option value="">No active members available</option>
                      ) : (
                        members.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.member_code} — {m.full_name} ({m.mobile_number})
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-label-md font-semibold text-on-surface">
                      Ticket # (Optional)
                    </span>
                    <input
                      type="number"
                      min={1}
                      max={scheme.current_version.subscriber_count}
                      value={ticketNumber}
                      onChange={(e) => setTicketNumber(e.target.value)}
                      placeholder="Auto next"
                      className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={actionBusy || members.length === 0}
                    className="px-4 py-2.5 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold hover:bg-on-secondary-container disabled:opacity-50 cursor-pointer"
                  >
                    Enrol Member
                  </button>
                </form>
              )}

              {scheme.subscriptions.length === 0 ? (
                <EmptyState
                  title="No members enrolled yet"
                  description="Enrol active company members and allocate ticket numbers above."
                />
              ) : (
                <ResponsiveListView
                  items={scheme.subscriptions}
                  renderMobileCard={(sub) => (
                    <div key={sub.id} className="p-4 flex flex-col gap-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="font-mono text-body-sm font-semibold text-primary block">
                            Ticket #{String(sub.ticket_number).padStart(2, "0")}
                          </span>
                          <span className="font-semibold text-on-surface block truncate">
                            {sub.member_name} ({sub.member_code})
                          </span>
                          <span className="font-mono text-body-sm text-on-surface-variant block">
                            {sub.member_mobile}
                          </span>
                        </div>
                        <StatusBadge status={sub.status} />
                      </div>
                      {scheme.status === "DRAFT" && sub.status === "ACTIVE" ? (
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => void handleWithdraw(sub.id)}
                          className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-error text-error text-label-md font-semibold cursor-pointer"
                        >
                          Withdraw
                        </button>
                      ) : (
                        <span className="text-body-sm text-on-surface-variant">
                          Locked
                        </span>
                      )}
                    </div>
                  )}
                  renderDesktopTable={() => (
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Ticket #
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Member
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Mobile
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Status
                          </th>
                          <th className="py-3 px-4 text-right text-label-md font-semibold text-on-surface-variant">
                            Action
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-outline-variant/40">
                        {scheme.subscriptions.map((sub) => (
                          <tr key={sub.id}>
                            <td className="py-3 px-4 font-mono font-semibold text-primary">
                              #{String(sub.ticket_number).padStart(2, "0")}
                            </td>
                            <td className="py-3 px-4">
                              <span className="font-semibold text-on-surface block">
                                {sub.member_name}
                              </span>
                              <span className="font-mono text-body-sm text-on-surface-variant">
                                {sub.member_code}
                              </span>
                            </td>
                            <td className="py-3 px-4 font-mono text-body-sm text-on-surface-variant">
                              {sub.member_mobile}
                            </td>
                            <td className="py-3 px-4">
                              <StatusBadge status={sub.status} />
                            </td>
                            <td className="py-3 px-4 text-right">
                              {scheme.status === "DRAFT" &&
                              sub.status === "ACTIVE" ? (
                                <button
                                  type="button"
                                  disabled={actionBusy}
                                  onClick={() => void handleWithdraw(sub.id)}
                                  className="px-2.5 py-1 rounded border border-error text-error text-label-md cursor-pointer"
                                >
                                  Withdraw
                                </button>
                              ) : (
                                <span className="text-body-sm text-on-surface-variant">
                                  Locked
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
            </div>
          )}

          {/* TAB 2: Instalment Schedule */}
          {activeTab === "schedule" &&
            (scheme.instalments.length === 0 ? (
              <EmptyState
                title="Instalment schedule not generated yet"
                description="Activate the draft scheme to lock version 1 and generate all monthly instalment cycles."
              />
            ) : (
              <ResponsiveListView
                items={scheme.instalments}
                renderMobileCard={(inst) => {
                  const ver = scheme.versions.find(
                    (v) => v.id === inst.scheme_version_id,
                  );
                  return (
                    <div
                      key={inst.id}
                      className="p-4 flex items-center justify-between gap-2"
                    >
                      <div>
                        <span className="font-mono font-semibold text-primary block">
                          Cycle #{inst.instalment_number} · v{ver?.version_number ?? "?"}
                        </span>
                        <span className="text-body-sm text-on-surface-variant">
                          Due {formatDateShort(inst.due_date)}
                        </span>
                      </div>
                      <div className="text-right shrink-0">
                        <span className="font-semibold tabular-nums text-on-surface block">
                          {formatInr(inst.scheduled_amount_inr)}
                        </span>
                        <div className="mt-1">
                          <StatusBadge status={inst.status} />
                        </div>
                      </div>
                    </div>
                  );
                }}
                renderDesktopTable={() => (
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                        <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                          Cycle #
                        </th>
                        <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                          Due Date
                        </th>
                        <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                          Scheduled Amount
                        </th>
                        <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                          Version
                        </th>
                        <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                          Status
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-outline-variant/40">
                      {scheme.instalments.map((inst) => {
                        const ver = scheme.versions.find(
                          (v) => v.id === inst.scheme_version_id,
                        );
                        return (
                          <tr key={inst.id}>
                            <td className="py-3 px-4 font-mono font-semibold text-primary">
                              #{inst.instalment_number}
                            </td>
                            <td className="py-3 px-4 text-body-md text-on-surface">
                              {formatDateShort(inst.due_date)}
                            </td>
                            <td className="py-3 px-4 font-semibold tabular-nums text-on-surface">
                              {formatInr(inst.scheduled_amount_inr)}
                            </td>
                            <td className="py-3 px-4 font-mono text-body-sm text-on-surface-variant">
                              v{ver?.version_number ?? "?"}
                            </td>
                            <td className="py-3 px-4">
                              <StatusBadge status={inst.status} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              />
            ))}

          {/* TAB 3: Member-Wise Dues */}
          {activeTab === "dues" && (
            <div className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-label-md text-on-surface-variant">
                    Filter by Cycle:
                  </span>
                  <select
                    value={instalmentFilter}
                    onChange={(e) => setInstalmentFilter(e.target.value)}
                    className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
                  >
                    <option value="ALL">All Cycles ({dues.length})</option>
                    {scheme.instalments.map((inst) => (
                      <option
                        key={inst.id}
                        value={String(inst.instalment_number)}
                      >
                        Instalment #{inst.instalment_number} (
                        {formatDateShort(inst.due_date)})
                      </option>
                    ))}
                  </select>
                </div>
                {scheme.status === "ACTIVE" && (
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void handleGenerateDues()}
                    className="px-3.5 py-2 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer"
                  >
                    Sync / Generate Member Dues
                  </button>
                )}
              </div>

              {filteredDues.length === 0 ? (
                <EmptyState
                  title="No member dues generated yet"
                  description="Activate the scheme and enrol members to generate member-wise instalment dues."
                />
              ) : (
                <ResponsiveListView
                  items={filteredDues}
                  renderMobileCard={(due) => (
                    <div
                      key={due.id}
                      className="p-4 flex items-start justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <span className="font-mono text-body-sm font-semibold text-primary block">
                          Cycle #{due.instalment_number} • Ticket #
                          {String(due.ticket_number).padStart(2, "0")}
                        </span>
                        <span className="font-semibold text-on-surface block truncate">
                          {due.member_name} ({due.member_code})
                        </span>
                        <span className="text-body-sm text-on-surface-variant">
                          Due {formatDateShort(due.due_date)}
                        </span>
                      </div>
                      <div className="text-right shrink-0">
                        <span className="font-semibold tabular-nums text-on-surface block">
                          {formatInr(due.amount_due_inr)}
                        </span>
                        <div className="mt-1">
                          <StatusBadge status={due.status} />
                        </div>
                      </div>
                    </div>
                  )}
                  renderDesktopTable={() => (
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Cycle
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Ticket #
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Member
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Due Date
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Amount Due
                          </th>
                          <th className="py-3 px-4 text-label-md font-semibold text-on-surface-variant">
                            Due Status
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-outline-variant/40">
                        {filteredDues.map((due) => (
                          <tr key={due.id}>
                            <td className="py-3 px-4 font-mono text-primary font-semibold">
                              #{due.instalment_number}
                            </td>
                            <td className="py-3 px-4 font-mono text-on-surface">
                              #{String(due.ticket_number).padStart(2, "0")}
                            </td>
                            <td className="py-3 px-4">
                              <span className="font-semibold text-on-surface block">
                                {due.member_name}
                              </span>
                              <span className="font-mono text-body-sm text-on-surface-variant">
                                {due.member_code}
                              </span>
                            </td>
                            <td className="py-3 px-4 text-body-md text-on-surface">
                              {formatDateShort(due.due_date)}
                            </td>
                            <td className="py-3 px-4 font-semibold tabular-nums text-on-surface">
                              {formatInr(due.amount_due_inr)}
                            </td>
                            <td className="py-3 px-4">
                              <StatusBadge status={due.status} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                />
              )}
            </div>
          )}

          {/* TAB 4: Terms / Edit Draft / Create Versioned Amendment */}
          {activeTab === "terms" && (
            <form
              onSubmit={handleTermsSubmit}
              className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-5"
            >
              <div className="flex items-center justify-between gap-3 border-b border-outline-variant/40 pb-3">
                <h2 className="font-headline text-headline-sm text-on-surface">
                  {scheme.status === "DRAFT"
                    ? "Edit Draft Scheme Terms (v1 Unlocked)"
                    : scheme.status === "ACTIVE"
                      ? `Create Versioned Amendment (v${scheme.current_version_number} -> v${scheme.current_version_number + 1})`
                      : "Scheme Terms (Closed & Immutable)"}
                </h2>
                <StatusBadge status={scheme.status} />
              </div>

              {scheme.status === "ACTIVE" && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-warning-container/30 border border-warning/30 rounded-lg p-4">
                  <label className="flex flex-col gap-1">
                    <span className="text-label-md font-semibold text-on-surface">
                      Amendment Effective From *
                    </span>
                    <input
                      type="date"
                      required
                      value={effectiveFrom}
                      onChange={(e) => setEffectiveFrom(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-label-md font-semibold text-on-surface">
                      Audit Change Reason *
                    </span>
                    <input
                      type="text"
                      required
                      minLength={5}
                      value={changeReason}
                      onChange={(e) => setChangeReason(e.target.value)}
                      placeholder="e.g. Board resolution adjusting upcoming instalment terms"
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
                    />
                  </label>
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {scheme.status === "DRAFT" && (
                  <label className="flex flex-col gap-1 md:col-span-3">
                    <span className="text-label-md font-semibold text-on-surface">
                      Scheme Name
                    </span>
                    <input
                      type="text"
                      required
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
                    />
                  </label>
                )}
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Chit Value (₹)
                  </span>
                  <input
                    type="text"
                    disabled={scheme.status === "CLOSED"}
                    value={chitValueInr}
                    onChange={(e) => setChitValueInr(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Monthly Instalment (₹)
                  </span>
                  <input
                    type="text"
                    disabled={scheme.status === "CLOSED"}
                    value={monthlyInstalmentInr}
                    onChange={(e) => setMonthlyInstalmentInr(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Duration / Subscribers
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      disabled={scheme.status === "CLOSED"}
                      value={durationMonths}
                      onChange={(e) => setDurationMonths(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                    <input
                      type="number"
                      disabled={scheme.status === "CLOSED"}
                      value={subscriberCount}
                      onChange={(e) => setSubscriberCount(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                  </div>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Start Date
                  </span>
                  <input
                    type="date"
                    disabled={scheme.status === "CLOSED"}
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Due Day / Auction Day
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      disabled={scheme.status === "CLOSED"}
                      value={dueDay}
                      onChange={(e) => setDueDay(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                    <input
                      type="number"
                      disabled={scheme.status === "CLOSED"}
                      value={auctionDay}
                      onChange={(e) => setAuctionDay(e.target.value)}
                      placeholder="Auction"
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                  </div>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Foreman Commission %
                  </span>
                  <input
                    type="text"
                    disabled={scheme.status === "CLOSED"}
                    value={foremanCommission}
                    onChange={(e) => setForemanCommission(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Min / Max Discount %
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      disabled={scheme.status === "CLOSED"}
                      value={minBidDiscount}
                      onChange={(e) => setMinBidDiscount(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                    <input
                      type="text"
                      disabled={scheme.status === "CLOSED"}
                      value={maxBidDiscount}
                      onChange={(e) => setMaxBidDiscount(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                  </div>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    Admission Fee (₹) / Late Fee %
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      disabled={scheme.status === "CLOSED"}
                      value={admissionFeeInr}
                      onChange={(e) => setAdmissionFeeInr(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                    <input
                      type="text"
                      disabled={scheme.status === "CLOSED"}
                      value={lateFeePercent}
                      onChange={(e) => setLateFeePercent(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                    />
                  </div>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-md font-semibold text-on-surface">
                    PSO / Sanction No.
                  </span>
                  <input
                    type="text"
                    disabled={scheme.status === "CLOSED"}
                    value={psoNumber}
                    onChange={(e) => setPsoNumber(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
                  />
                </label>
              </div>

              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  disabled={scheme.status === "CLOSED"}
                  checked={allowMultipleTickets}
                  onChange={(e) => setAllowMultipleTickets(e.target.checked)}
                  className="w-4 h-4 accent-secondary"
                />
                <span className="text-body-md text-on-surface">
                  Allow multiple tickets per member
                </span>
              </label>

              {scheme.status !== "CLOSED" && (
                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={actionBusy}
                    className="px-5 py-2.5 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold hover:bg-on-secondary-container disabled:opacity-50 cursor-pointer"
                  >
                    {scheme.status === "DRAFT"
                      ? "Save Draft Changes"
                      : "Create Versioned Amendment"}
                  </button>
                </div>
              )}
            </form>
          )}

          {/* TAB 5: Version History */}
          {activeTab === "versions" && (
            <div className="flex flex-col gap-4">
              {scheme.versions
                .slice()
                .reverse()
                .map((ver) => (
                  <article
                    key={ver.id}
                    className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-outline-variant/40 pb-2.5">
                      <div>
                        <span className="font-headline text-headline-sm text-primary">
                          Version v{ver.version_number}
                        </span>
                        <span className="text-body-sm text-on-surface-variant ml-3">
                          Effective From: {formatDateShort(ver.effective_from)}
                        </span>
                      </div>
                      <StatusBadge
                        status={ver.is_locked ? "LOCKED" : "DRAFT"}
                      />
                    </div>
                    {ver.change_reason && (
                      <p className="text-body-md text-on-surface">
                        <strong>Reason:</strong> {ver.change_reason}
                      </p>
                    )}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-body-sm">
                      <div>
                        <span className="text-on-surface-variant block">
                          Chit Value
                        </span>
                        <span className="font-semibold tabular-nums text-on-surface">
                          {formatInr(ver.chit_value_inr)}
                        </span>
                      </div>
                      <div>
                        <span className="text-on-surface-variant block">
                          Monthly Instalment
                        </span>
                        <span className="font-semibold tabular-nums text-on-surface">
                          {formatInr(ver.monthly_instalment_inr)}
                        </span>
                      </div>
                      <div>
                        <span className="text-on-surface-variant block">
                          Tenure &amp; Slots
                        </span>
                        <span className="font-semibold text-on-surface">
                          {ver.duration_months} Months / {ver.subscriber_count}{" "}
                          Tickets
                        </span>
                      </div>
                      <div>
                        <span className="text-on-surface-variant block">
                          Commission &amp; Bid Range
                        </span>
                        <span className="font-semibold text-on-surface">
                          {ver.foreman_commission_percent}% |{" "}
                          {ver.min_bid_discount_percent}%–
                          {ver.max_bid_discount_percent}%
                        </span>
                      </div>
                    </div>
                  </article>
                ))}
            </div>
          )}
        </>
      ) : null}
    </CompanyWorkspaceShell>
  );
}
