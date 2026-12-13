import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CompanyWorkspaceShell,
  EmptyState,
  ErrorBanner,
  LoadingState,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconSearch } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type { ChitSchemeListOut, SchemeStatus } from "../types/api";

export function CompanySchemesPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [data, setData] = useState<ChitSchemeListOut | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<SchemeStatus | "ALL">("ALL");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadSchemes = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({
      page: String(page),
      page_size: "10",
    });
    if (search.trim()) params.set("search", search.trim());
    if (statusFilter !== "ALL") params.set("status", statusFilter);

    try {
      const res = await apiRequest<ChitSchemeListOut>(
        `/company/schemes?${params.toString()}`,
        {
          token,
          companyId: activeOrganisationId,
        },
      );
      setData(res);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to load chit schemes." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, page, search, statusFilter]);

  useEffect(() => {
    void loadSchemes();
  }, [loadSchemes]);

  const items = data?.items ?? [];
  const activeCount = items.filter((s) => s.status === "ACTIVE").length;
  const draftCount = items.filter((s) => s.status === "DRAFT").length;

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Chit Schemes"
      subtitle="Configure chit groups, statutory rules, subscriber tickets, and monthly instalment schedules."
      actions={
        <Link
          to="/company/schemes/new"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold hover:bg-on-secondary-container transition-colors"
        >
          + Create New Scheme
        </Link>
      }
    >
      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 sm:gap-4">
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 sm:p-4 shadow-sm">
          <span className="text-body-sm text-on-surface-variant block">
            Matching Schemes
          </span>
          <span className="font-headline text-headline-md sm:text-headline-lg text-on-surface tabular-nums">
            {data?.total ?? 0}
          </span>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 sm:p-4 shadow-sm">
          <span className="text-body-sm text-on-surface-variant block">
            Active (Current Page)
          </span>
          <span className="font-headline text-headline-md sm:text-headline-lg text-secondary tabular-nums">
            {activeCount}
          </span>
        </div>
        <div className="col-span-2 sm:col-span-1 bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 sm:p-4 shadow-sm flex sm:block items-center justify-between">
          <span className="text-body-sm text-on-surface-variant block">
            Drafts (Current Page)
          </span>
          <span className="font-headline text-headline-md sm:text-headline-lg text-on-surface tabular-nums">
            {draftCount}
          </span>
        </div>
      </div>

      {/* Filters & Search */}
      <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <IconSearch className="w-4 h-4 text-on-surface-variant absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search by scheme name or code..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-md text-on-surface focus:outline-none focus:border-primary"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {(["ALL", "DRAFT", "ACTIVE", "CLOSED"] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => {
                setPage(1);
                setStatusFilter(st);
              }}
              className={`px-3 py-1.5 rounded-full text-label-md font-semibold cursor-pointer transition-colors ${
                statusFilter === st
                  ? "bg-primary text-on-primary"
                  : "bg-surface-container-low text-on-surface-variant border border-outline-variant/60 hover:bg-surface-container-high"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {loading ? (
        <LoadingState label="Loading chit schemes..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No chit schemes found"
          description="Create your first draft chit scheme with Chit Funds Act compliance rules and subscriber allocation."
          action={
            <Link
              to="/company/schemes/new"
              className="inline-flex px-4 py-2 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold"
            >
              Create First Scheme
            </Link>
          }
        />
      ) : (
        <ResponsiveListView
          items={items}
          renderMobileCard={(scheme) => (
            <div key={scheme.id} className="p-4 flex flex-col gap-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <span className="font-mono text-body-sm text-secondary block">
                    {scheme.scheme_code}
                  </span>
                  <span className="text-title-md font-semibold text-on-surface block truncate">
                    {scheme.name}
                  </span>
                  <span className="text-body-sm text-on-surface-variant">
                    {scheme.duration_months} Months • Comm:{" "}
                    {scheme.foreman_commission_percent}%
                  </span>
                </div>
                <StatusBadge status={scheme.status} />
              </div>
              <div className="grid grid-cols-2 gap-2 p-2.5 rounded-lg bg-surface-container-low/60">
                <div>
                  <span className="text-body-sm text-on-surface-variant block">
                    Chit Value
                  </span>
                  <span className="font-headline text-title-md font-semibold text-on-surface tabular-nums">
                    {formatInr(scheme.chit_value_inr)}
                  </span>
                </div>
                <div>
                  <span className="text-body-sm text-on-surface-variant block">
                    Instalment
                  </span>
                  <span className="font-headline text-title-md font-semibold text-on-surface tabular-nums">
                    {formatInr(scheme.monthly_instalment_inr)}/mo
                  </span>
                </div>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-body-sm text-on-surface-variant">
                  {scheme.enrolled_count}/{scheme.subscriber_count} Enrolled • v
                  {scheme.current_version_number} •{" "}
                  {formatDateShort(scheme.start_date)}
                </span>
                <Link
                  to={`/company/schemes/${scheme.id}`}
                  className="inline-flex items-center justify-center px-3.5 py-2 min-h-[40px] rounded-lg bg-primary text-on-primary text-label-md font-semibold hover:bg-primary-container shrink-0"
                >
                  Manage
                </Link>
              </div>
            </div>
          )}
          renderDesktopTable={() => (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-outline-variant/50 bg-surface-container-low/60">
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Scheme Code
                  </th>
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Scheme Name
                  </th>
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Chit Value
                  </th>
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Instalment
                  </th>
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Occupancy
                  </th>
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Version & Start
                  </th>
                  <th className="py-3 px-4 text-label-md text-on-surface-variant font-semibold">
                    Status
                  </th>
                  <th className="py-3 px-4 text-right text-label-md text-on-surface-variant font-semibold">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/40">
                {items.map((scheme) => (
                  <tr
                    key={scheme.id}
                    className="hover:bg-surface-container-low/40 transition-colors"
                  >
                    <td className="py-3.5 px-4 font-mono text-mono-md text-primary font-semibold whitespace-nowrap">
                      {scheme.scheme_code}
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="text-title-md font-semibold text-on-surface block">
                        {scheme.name}
                      </span>
                      <span className="text-body-sm text-on-surface-variant">
                        {scheme.duration_months} Months • Comm:{" "}
                        {scheme.foreman_commission_percent}%
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-title-md font-semibold text-on-surface tabular-nums whitespace-nowrap">
                      {formatInr(scheme.chit_value_inr)}
                    </td>
                    <td className="py-3.5 px-4 text-body-md text-on-surface tabular-nums whitespace-nowrap">
                      {formatInr(scheme.monthly_instalment_inr)}/mo
                    </td>
                    <td className="py-3.5 px-4 text-body-md text-on-surface tabular-nums whitespace-nowrap">
                      {scheme.enrolled_count} / {scheme.subscriber_count}
                    </td>
                    <td className="py-3.5 px-4 text-body-sm text-on-surface-variant whitespace-nowrap">
                      <span className="font-mono text-on-surface block">
                        v{scheme.current_version_number}
                      </span>
                      <span>{formatDateShort(scheme.start_date)}</span>
                    </td>
                    <td className="py-3.5 px-4 whitespace-nowrap">
                      <StatusBadge status={scheme.status} />
                    </td>
                    <td className="py-3.5 px-4 text-right whitespace-nowrap">
                      <Link
                        to={`/company/schemes/${scheme.id}`}
                        className="inline-flex px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low"
                      >
                        Manage
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          footer={
            data && data.total > data.page_size ? (
              <div className="px-4 py-3 border-t border-outline-variant/40 flex flex-wrap items-center justify-between gap-2">
                <span className="text-body-sm text-on-surface-variant">
                  Page {data.page} • Total {data.total} schemes
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-3 py-1.5 min-h-[36px] rounded border border-outline-variant text-label-md disabled:opacity-40 cursor-pointer"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={page * data.page_size >= data.total}
                    onClick={() => setPage((p) => p + 1)}
                    className="px-3 py-1.5 min-h-[36px] rounded border border-outline-variant text-label-md disabled:opacity-40 cursor-pointer"
                  >
                    Next
                  </button>
                </div>
              </div>
            ) : undefined
          }
        />
      )}
    </CompanyWorkspaceShell>
  );
}
