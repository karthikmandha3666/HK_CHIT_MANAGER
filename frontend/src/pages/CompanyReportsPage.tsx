import { useCallback, useEffect, useState } from "react";
import {
  CompanyWorkspaceShell,
  EmptyState,
  ErrorBanner,
  LoadingState,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconReceipt, IconReports } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchAuthorizedBlob } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type {
  AgentCollectionReportOut,
  BranchOut,
  DailyCollectionReportOut,
  MemberOutstandingDuesReportOut,
  MonthlyCollectionReportOut,
  ReceiptRegisterReportOut,
  RejectedReversedReportOut,
  SchemeCollectionReportOut,
} from "../types/api";

type ReportType =
  | "daily_collections"
  | "monthly_collections"
  | "outstanding_dues"
  | "scheme_collections"
  | "agent_collections"
  | "rejected_reversed"
  | "receipt_register";

const REPORT_TABS: { id: ReportType; label: string }[] = [
  { id: "daily_collections", label: "Daily Collections" },
  { id: "monthly_collections", label: "Monthly Collections" },
  { id: "outstanding_dues", label: "Outstanding Dues" },
  { id: "scheme_collections", label: "Scheme-Wise" },
  { id: "agent_collections", label: "Agent-Wise" },
  { id: "rejected_reversed", label: "Rejected & Reversed" },
  { id: "receipt_register", label: "Receipt Register" },
];

export function CompanyReportsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const todayIso = new Date().toISOString().slice(0, 10);
  const nowDate = new Date();

  const [reportType, setReportType] = useState<ReportType>("daily_collections");
  const [branches, setBranches] = useState<BranchOut[]>([]);
  const [branchId, setBranchId] = useState<string>("");
  const [reportDate, setReportDate] = useState<string>(todayIso);
  const [year, setYear] = useState<number>(nowDate.getFullYear());
  const [month, setMonth] = useState<number>(nowDate.getMonth() + 1);
  const [asOfDate, setAsOfDate] = useState<string>(todayIso);
  const [fromDate, setFromDate] = useState<string>("");
  const [toDate, setToDate] = useState<string>("");

  const [daily, setDaily] = useState<DailyCollectionReportOut | null>(null);
  const [monthly, setMonthly] = useState<MonthlyCollectionReportOut | null>(null);
  const [outstanding, setOutstanding] = useState<MemberOutstandingDuesReportOut | null>(null);
  const [schemeRep, setSchemeRep] = useState<SchemeCollectionReportOut | null>(null);
  const [agentRep, setAgentRep] = useState<AgentCollectionReportOut | null>(null);
  const [rejRevRep, setRejRevRep] = useState<RejectedReversedReportOut | null>(null);
  const [register, setRegister] = useState<ReceiptRegisterReportOut | null>(null);

  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState<"csv" | "pdf" | null>(null);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    void apiRequest<BranchOut[]>("/company/branches", {
      token,
      companyId: activeOrganisationId,
    })
      .then(setBranches)
      .catch(() => setBranches([]));
  }, [token, activeOrganisationId]);

  const loadActiveReport = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams();
    if (branchId) qs.set("branch_id", branchId);

    try {
      if (reportType === "daily_collections") {
        qs.set("report_date", reportDate);
        setDaily(
          await apiRequest<DailyCollectionReportOut>(
            `/company/reports/daily-collections?${qs.toString()}`,
            { token, companyId: activeOrganisationId },
          ),
        );
      } else if (reportType === "monthly_collections") {
        qs.set("year", String(year));
        qs.set("month", String(month));
        setMonthly(
          await apiRequest<MonthlyCollectionReportOut>(
            `/company/reports/monthly-collections?${qs.toString()}`,
            { token, companyId: activeOrganisationId },
          ),
        );
      } else if (reportType === "outstanding_dues") {
        qs.set("as_of_date", asOfDate);
        setOutstanding(
          await apiRequest<MemberOutstandingDuesReportOut>(
            `/company/reports/outstanding-dues?${qs.toString()}`,
            { token, companyId: activeOrganisationId },
          ),
        );
      } else {
        if (fromDate) qs.set("from_date", fromDate);
        if (toDate) qs.set("to_date", toDate);
        if (reportType === "scheme_collections") {
          setSchemeRep(
            await apiRequest<SchemeCollectionReportOut>(
              `/company/reports/scheme-collections?${qs.toString()}`,
              { token, companyId: activeOrganisationId },
            ),
          );
        } else if (reportType === "agent_collections") {
          setAgentRep(
            await apiRequest<AgentCollectionReportOut>(
              `/company/reports/agent-collections?${qs.toString()}`,
              { token, companyId: activeOrganisationId },
            ),
          );
        } else if (reportType === "rejected_reversed") {
          setRejRevRep(
            await apiRequest<RejectedReversedReportOut>(
              `/company/reports/rejected-reversed?${qs.toString()}`,
              { token, companyId: activeOrganisationId },
            ),
          );
        } else {
          setRegister(
            await apiRequest<ReceiptRegisterReportOut>(
              `/company/reports/receipt-register?${qs.toString()}`,
              { token, companyId: activeOrganisationId },
            ),
          );
        }
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to generate financial report." },
      );
    } finally {
      setLoading(false);
    }
  }, [
    token,
    activeOrganisationId,
    reportType,
    branchId,
    reportDate,
    year,
    month,
    asOfDate,
    fromDate,
    toDate,
  ]);

  useEffect(() => {
    void loadActiveReport();
  }, [loadActiveReport]);

  const handleExport = async (fmt: "csv" | "pdf") => {
    if (!token || !activeOrganisationId) return;
    setExporting(fmt);
    setError(null);
    const qs = new URLSearchParams({ report_type: reportType, format: fmt });
    if (branchId) qs.set("branch_id", branchId);
    if (reportType === "daily_collections") qs.set("report_date", reportDate);
    else if (reportType === "monthly_collections") {
      qs.set("year", String(year));
      qs.set("month", String(month));
    } else if (reportType === "outstanding_dues") {
      qs.set("as_of_date", asOfDate);
    } else {
      if (fromDate) qs.set("from_date", fromDate);
      if (toDate) qs.set("to_date", toDate);
    }

    try {
      const blob = await fetchAuthorizedBlob(`/company/reports/export?${qs.toString()}`, {
        token,
        companyId: activeOrganisationId,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${reportType}.${fmt}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: `Unable to export ${fmt.toUpperCase()} report.` },
      );
    } finally {
      setExporting(null);
    }
  };

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Financial & Compliance Reports"
      subtitle="Source-of-truth backend financial aggregation with branch/date filters and CSV & PDF exports."
      actions={
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={exporting !== null}
            onClick={() => void handleExport("csv")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-outline-variant bg-surface-container-lowest text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer disabled:opacity-60"
          >
            <IconReports className="w-4 h-4" />
            {exporting === "csv" ? "Exporting..." : "Export CSV"}
          </button>
          <button
            type="button"
            disabled={exporting !== null}
            onClick={() => void handleExport("pdf")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-primary text-on-primary text-label-md font-semibold hover:bg-primary-container cursor-pointer disabled:opacity-60"
          >
            <IconReceipt className="w-4 h-4" />
            {exporting === "pdf" ? "Generating..." : "Download PDF"}
          </button>
        </div>
      }
    >
      {/* Report Type Switcher */}
      <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          {REPORT_TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setReportType(t.id)}
              className={`px-3 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
                reportType === t.id
                  ? "bg-primary text-on-primary"
                  : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-end gap-3 pt-1">
          <label className="flex flex-col gap-1">
            <span className="text-label-sm font-semibold text-on-surface-variant">
              Branch Filter
            </span>
            <select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
            >
              <option value="">All Branches</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </label>

          {reportType === "daily_collections" && (
            <label className="flex flex-col gap-1">
              <span className="text-label-sm font-semibold text-on-surface-variant">
                Report Date
              </span>
              <input
                type="date"
                value={reportDate}
                onChange={(e) => setReportDate(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
              />
            </label>
          )}

          {reportType === "monthly_collections" && (
            <>
              <label className="flex flex-col gap-1">
                <span className="text-label-sm font-semibold text-on-surface-variant">
                  Year
                </span>
                <input
                  type="number"
                  min={2020}
                  max={2100}
                  value={year}
                  onChange={(e) => setYear(Number(e.target.value))}
                  className="w-24 px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-label-sm font-semibold text-on-surface-variant">
                  Month
                </span>
                <select
                  value={month}
                  onChange={(e) => setMonth(Number(e.target.value))}
                  className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
                >
                  {Array.from({ length: 12 }, (_, idx) => idx + 1).map((m) => (
                    <option key={m} value={m}>
                      {m.toString().padStart(2, "0")}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}

          {reportType === "outstanding_dues" && (
            <label className="flex flex-col gap-1">
              <span className="text-label-sm font-semibold text-on-surface-variant">
                As Of Date
              </span>
              <input
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
              />
            </label>
          )}

          {(reportType === "scheme_collections" ||
            reportType === "agent_collections" ||
            reportType === "rejected_reversed" ||
            reportType === "receipt_register") && (
            <>
              <label className="flex flex-col gap-1">
                <span className="text-label-sm font-semibold text-on-surface-variant">
                  From Date
                </span>
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-label-sm font-semibold text-on-surface-variant">
                  To Date
                </span>
                <input
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="px-3 py-1.5 rounded-lg border border-outline-variant bg-surface text-body-sm"
                />
              </label>
            </>
          )}
        </div>
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {loading ? (
        <LoadingState label="Computing source-of-truth report..." />
      ) : reportType === "daily_collections" && daily ? (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Total Collected</span>
              <strong className="font-headline text-display-sm tabular-nums text-success">
                {formatInr(daily.total_collected_inr)}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Transactions</span>
              <strong className="font-headline text-display-sm tabular-nums text-on-surface">
                {daily.total_transactions}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Mode Mix</span>
              <span className="text-body-sm text-on-surface block mt-1">
                {daily.mode_breakdown.length === 0
                  ? "No collections"
                  : daily.mode_breakdown
                      .map((m) => `${m.payment_mode}: ${formatInr(m.total_inr)}`)
                      .join(" · ")}
              </span>
            </div>
          </div>

          {daily.rows.length === 0 ? (
            <EmptyState
              title="No approved collections on this date"
              description="Try another date or remove branch filter."
            />
          ) : (
            <ResponsiveListView
              items={daily.rows}
              renderMobileCard={(r) => (
                <div
                  key={r.approved_payment_id}
                  className="p-4 flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <span className="font-mono text-body-sm font-semibold text-primary block">
                      {r.receipt_number ?? "—"}
                    </span>
                    <span className="font-semibold text-on-surface block truncate">
                      {r.member_name} ({r.member_code})
                    </span>
                    <span className="text-body-sm text-on-surface-variant">
                      {r.payment_mode}
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="font-semibold tabular-nums block">
                      {formatInr(r.amount_inr)}
                    </span>
                    <div className="mt-1">
                      <StatusBadge status={r.settlement_status} />
                    </div>
                  </div>
                </div>
              )}
              renderDesktopTable={() => (
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                      <th className="py-3 px-4 text-label-md">Receipt</th>
                      <th className="py-3 px-4 text-label-md">Member</th>
                      <th className="py-3 px-4 text-label-md">Mode</th>
                      <th className="py-3 px-4 text-right text-label-md">Amount</th>
                      <th className="py-3 px-4 text-label-md">Settlement</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-variant/40">
                    {daily.rows.map((r) => (
                      <tr key={r.approved_payment_id}>
                        <td className="py-3 px-4 font-mono text-primary">
                          {r.receipt_number ?? "—"}
                        </td>
                        <td className="py-3 px-4">
                          {r.member_name} ({r.member_code})
                        </td>
                        <td className="py-3 px-4">{r.payment_mode}</td>
                        <td className="py-3 px-4 text-right tabular-nums font-semibold">
                          {formatInr(r.amount_inr)}
                        </td>
                        <td className="py-3 px-4">
                          <StatusBadge status={r.settlement_status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            />
          )}
        </div>
      ) : reportType === "monthly_collections" && monthly ? (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Monthly Collected</span>
              <strong className="font-headline text-display-sm tabular-nums text-success">
                {formatInr(monthly.total_collected_inr)}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Approved Count</span>
              <strong className="font-headline text-display-sm tabular-nums">
                {monthly.total_transactions}
              </strong>
            </div>
          </div>
          {monthly.daily_breakdown.length === 0 ? (
            <EmptyState title="No collections in this month" description="Change month or branch filter." />
          ) : (
            <ResponsiveListView
              items={monthly.daily_breakdown}
              renderMobileCard={(d) => (
                <div
                  key={d.collection_date}
                  className="p-4 flex items-center justify-between gap-2"
                >
                  <div>
                    <span className="font-semibold text-on-surface block">
                      {formatDateShort(d.collection_date)}
                    </span>
                    <span className="text-body-sm text-on-surface-variant">
                      {d.transaction_count} transactions
                    </span>
                  </div>
                  <span className="font-semibold tabular-nums text-on-surface">
                    {formatInr(d.total_inr)}
                  </span>
                </div>
              )}
              renderDesktopTable={() => (
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                      <th className="py-3 px-4 text-label-md">Date</th>
                      <th className="py-3 px-4 text-right text-label-md">Transactions</th>
                      <th className="py-3 px-4 text-right text-label-md">Total Collected</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-variant/40">
                    {monthly.daily_breakdown.map((d) => (
                      <tr key={d.collection_date}>
                        <td className="py-3 px-4">{formatDateShort(d.collection_date)}</td>
                        <td className="py-3 px-4 text-right tabular-nums">{d.transaction_count}</td>
                        <td className="py-3 px-4 text-right tabular-nums font-semibold">
                          {formatInr(d.total_inr)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            />
          )}
        </div>
      ) : reportType === "outstanding_dues" && outstanding ? (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Total Outstanding Balance</span>
              <strong className="font-headline text-display-sm tabular-nums text-warning">
                {formatInr(outstanding.total_outstanding_inr)}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm">
              <span className="text-label-md text-on-surface-variant block">Members With Dues</span>
              <strong className="font-headline text-display-sm tabular-nums">
                {outstanding.total_members_with_dues}
              </strong>
            </div>
          </div>
          {outstanding.rows.length === 0 ? (
            <EmptyState title="Zero outstanding dues" description="All dues up to the selected date are settled." />
          ) : (
            <ResponsiveListView
              items={outstanding.rows}
              renderMobileCard={(r) => (
                <div
                  key={r.member_id}
                  className="p-4 flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <strong className="block truncate text-on-surface">
                      {r.member_name}
                    </strong>
                    <span className="font-mono text-body-sm text-on-surface-variant block">
                      {r.member_code} · {r.mobile_number}
                    </span>
                    <span className="text-body-sm text-on-surface-variant">
                      {r.branch_name ?? "Main"} · {r.assigned_agent_name ?? "Unassigned"}
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="font-semibold tabular-nums text-warning block">
                      {formatInr(r.outstanding_inr)}
                    </span>
                    <span className="text-body-sm text-on-surface-variant">
                      {r.unpaid_dues_count} unpaid
                    </span>
                  </div>
                </div>
              )}
              renderDesktopTable={() => (
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                      <th className="py-3 px-4 text-label-md">Member</th>
                      <th className="py-3 px-4 text-label-md">Branch / Agent</th>
                      <th className="py-3 px-4 text-right text-label-md">Unpaid Cycles</th>
                      <th className="py-3 px-4 text-right text-label-md">Outstanding</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-variant/40">
                    {outstanding.rows.map((r) => (
                      <tr key={r.member_id}>
                        <td className="py-3 px-4">
                          <strong className="block">{r.member_name}</strong>
                          <span className="font-mono text-body-sm text-on-surface-variant">
                            {r.member_code} · {r.mobile_number}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-body-sm">
                          {r.branch_name ?? "Main"} · {r.assigned_agent_name ?? "Unassigned"}
                        </td>
                        <td className="py-3 px-4 text-right tabular-nums">{r.unpaid_dues_count}</td>
                        <td className="py-3 px-4 text-right tabular-nums font-semibold text-warning">
                          {formatInr(r.outstanding_inr)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            />
          )}
        </div>
      ) : reportType === "scheme_collections" && schemeRep ? (
        schemeRep.rows.length === 0 ? (
          <EmptyState title="No schemes match filter" description="Adjust branch or date range." />
        ) : (
          <ResponsiveListView
            items={schemeRep.rows}
            renderMobileCard={(r) => (
              <div key={r.scheme_id} className="p-4 flex flex-col gap-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <strong className="block truncate text-on-surface">
                      {r.scheme_name}
                    </strong>
                    <span className="font-mono text-body-sm text-on-surface-variant">
                      {r.scheme_code} · {r.active_subscriptions} tickets
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="font-semibold tabular-nums text-success block">
                      {formatInr(r.collected_inr)}
                    </span>
                    <span className="text-body-sm tabular-nums text-error">
                      Rev: {formatInr(r.reversed_inr)}
                    </span>
                  </div>
                </div>
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                    <th className="py-3 px-4 text-label-md">Scheme</th>
                    <th className="py-3 px-4 text-right text-label-md">Tickets</th>
                    <th className="py-3 px-4 text-right text-label-md">Net Collected</th>
                    <th className="py-3 px-4 text-right text-label-md">Reversed</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/40">
                  {schemeRep.rows.map((r) => (
                    <tr key={r.scheme_id}>
                      <td className="py-3 px-4">
                        <strong>{r.scheme_name}</strong> ({r.scheme_code})
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums">{r.active_subscriptions}</td>
                      <td className="py-3 px-4 text-right tabular-nums font-semibold text-success">
                        {formatInr(r.collected_inr)}
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums text-error">
                        {formatInr(r.reversed_inr)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )
      ) : reportType === "agent_collections" && agentRep ? (
        agentRep.rows.length === 0 ? (
          <EmptyState title="No agents match filter" description="Add agents or clear branch filter." />
        ) : (
          <ResponsiveListView
            items={agentRep.rows}
            renderMobileCard={(r) => (
              <div key={r.agent_id} className="p-4 flex flex-col gap-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <strong className="text-on-surface block">{r.agent_name}</strong>
                    <span className="font-mono text-body-sm text-on-surface-variant">
                      {r.agent_code} · Open Disc: {r.open_discrepancy_count}
                    </span>
                  </div>
                  <span className="font-semibold tabular-nums text-on-surface">
                    {formatInr(r.approved_collected_inr)}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2 pt-1 text-body-sm">
                  <div>
                    <span className="text-on-surface-variant block">Pending Cash</span>
                    <span className="tabular-nums text-warning font-semibold">
                      {formatInr(r.pending_cash_slips_inr)}
                    </span>
                  </div>
                  <div className="text-right">
                    <span className="text-on-surface-variant block">Verified Handovers</span>
                    <span className="tabular-nums text-secondary font-semibold">
                      {formatInr(r.verified_handover_inr)}
                    </span>
                  </div>
                </div>
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                    <th className="py-3 px-4 text-label-md">Agent</th>
                    <th className="py-3 px-4 text-right text-label-md">Approved Collected</th>
                    <th className="py-3 px-4 text-right text-label-md">Pending Cash</th>
                    <th className="py-3 px-4 text-right text-label-md">Verified Handovers</th>
                    <th className="py-3 px-4 text-right text-label-md">Open Disc.</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/40">
                  {agentRep.rows.map((r) => (
                    <tr key={r.agent_id}>
                      <td className="py-3 px-4">
                        <strong>{r.agent_name}</strong> ({r.agent_code})
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums font-semibold">
                        {formatInr(r.approved_collected_inr)}
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums text-warning">
                        {formatInr(r.pending_cash_slips_inr)}
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums text-secondary">
                        {formatInr(r.verified_handover_inr)}
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums">{r.open_discrepancy_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )
      ) : reportType === "rejected_reversed" && rejRevRep ? (
        rejRevRep.rows.length === 0 ? (
          <EmptyState title="No rejected or reversed payments" description="No exceptions found in range." />
        ) : (
          <ResponsiveListView
            items={rejRevRep.rows}
            renderMobileCard={(r, idx) => (
              <div key={`${r.reference_number}-${idx}`} className="p-4 flex flex-col gap-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="font-mono text-body-sm font-semibold block">
                      {r.reference_number}
                    </span>
                    <span className="text-title-md font-semibold text-on-surface">
                      {r.member_name} ({r.member_code})
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="font-semibold tabular-nums block">
                      {formatInr(r.amount_inr)}
                    </span>
                    <StatusBadge
                      status={r.event_kind === "REVERSED_PAYMENT" ? "REVERSED" : "REJECTED"}
                    />
                  </div>
                </div>
                {r.reason && (
                  <span className="text-body-sm text-on-surface-variant">{r.reason}</span>
                )}
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                    <th className="py-3 px-4 text-label-md">Type</th>
                    <th className="py-3 px-4 text-label-md">Reference</th>
                    <th className="py-3 px-4 text-label-md">Member</th>
                    <th className="py-3 px-4 text-right text-label-md">Amount</th>
                    <th className="py-3 px-4 text-label-md">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/40">
                  {rejRevRep.rows.map((r, idx) => (
                    <tr key={`${r.reference_number}-${idx}`}>
                      <td className="py-3 px-4">
                        <StatusBadge status={r.event_kind === "REVERSED_PAYMENT" ? "REVERSED" : "REJECTED"} />
                      </td>
                      <td className="py-3 px-4 font-mono">{r.reference_number}</td>
                      <td className="py-3 px-4">
                        {r.member_name} ({r.member_code})
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums font-semibold">
                        {formatInr(r.amount_inr)}
                      </td>
                      <td className="py-3 px-4 text-body-sm">{r.reason ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )
      ) : reportType === "receipt_register" && register ? (
        register.rows.length === 0 ? (
          <EmptyState title="Receipt register empty" description="Approved payments generate official receipts." />
        ) : (
          <ResponsiveListView
            items={register.rows}
            renderMobileCard={(r) => (
              <div
                key={r.receipt_id}
                className="p-4 flex items-start justify-between gap-2"
              >
                <div className="min-w-0">
                  <span className="font-mono text-primary font-semibold block">
                    {r.receipt_number}
                  </span>
                  <span className="font-semibold text-on-surface block truncate">
                    {r.member_name} ({r.member_code})
                  </span>
                  <span className="text-body-sm text-on-surface-variant">
                    {r.payment_mode} · {formatDateShort(r.issued_date)}
                  </span>
                </div>
                <div className="text-right shrink-0">
                  <span className="font-semibold tabular-nums block">
                    {formatInr(r.amount_inr)}
                  </span>
                  <div className="mt-1">
                    <StatusBadge status={r.status} />
                  </div>
                </div>
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                    <th className="py-3 px-4 text-label-md">Receipt No.</th>
                    <th className="py-3 px-4 text-label-md">Member</th>
                    <th className="py-3 px-4 text-label-md">Mode &amp; Date</th>
                    <th className="py-3 px-4 text-right text-label-md">Amount</th>
                    <th className="py-3 px-4 text-label-md">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/40">
                  {register.rows.map((r) => (
                    <tr key={r.receipt_id}>
                      <td className="py-3 px-4 font-mono text-primary font-semibold">
                        {r.receipt_number}
                      </td>
                      <td className="py-3 px-4">
                        {r.member_name} ({r.member_code})
                      </td>
                      <td className="py-3 px-4 text-body-sm">
                        {r.payment_mode} · {formatDateShort(r.issued_date)}
                      </td>
                      <td className="py-3 px-4 text-right tabular-nums font-semibold">
                        {formatInr(r.amount_inr)}
                      </td>
                      <td className="py-3 px-4">
                        <StatusBadge status={r.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )
      ) : null}
    </CompanyWorkspaceShell>
  );
}
