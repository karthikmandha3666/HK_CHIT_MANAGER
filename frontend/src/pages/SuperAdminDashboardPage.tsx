import { useCallback, useEffect, useState } from "react";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  OnboardingLayout,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconRefresh } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { OrganisationApplicationOut } from "../types/api";

export function SuperAdminDashboardPage() {
  const { token } = useAuth();
  const [orgs, setOrgs] = useState<OrganisationApplicationOut[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("PENDING_APPROVAL");
  const [searchQuery, setSearchQuery] = useState("");
  const [reasonByOrg, setReasonByOrg] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadOrganisations = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const query = statusFilter ? `?status=${statusFilter}` : "";
      const list = await apiRequest<OrganisationApplicationOut[]>(
        `/admin/organisations${query}`,
        { token },
      );
      setOrgs(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to load organisations." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, statusFilter]);

  useEffect(() => {
    void loadOrganisations();
  }, [loadOrganisations]);

  async function handleAction(
    orgId: string,
    action: "approve" | "reject" | "disable",
  ) {
    if (!token) return;
    setError(null);
    try {
      await apiRequest(`/admin/organisations/${orgId}/${action}`, {
        method: "POST",
        token,
        body:
          action === "approve"
            ? undefined
            : { reason: reasonByOrg[orgId] || "" },
      });
      await loadOrganisations();
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  const filteredOrgs = orgs.filter((org) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      org.name.toLowerCase().includes(q) ||
      (org.profile?.legal_name ?? "").toLowerCase().includes(q) ||
      (org.profile?.registration_number ?? "").toLowerCase().includes(q)
    );
  });

  return (
    <OnboardingLayout
      variant="navy"
      maxWidth="max-w-7xl"
      headerSubtitle="Platform Super Admin Console"
      title="Company Onboarding & Approval Queue"
      subtitle="Review and approve independent chit fund company registrations. Tenant financial data is strictly inaccessible from this console."
      actions={
        <button
          type="button"
          onClick={() => void loadOrganisations()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold cursor-pointer transition-colors"
        >
          <IconRefresh className="w-4 h-4" />
          Refresh
        </button>
      }
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}

      {/* Non-financial Platform Onboarding Summary */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-1">
          <span className="text-body-sm text-on-surface-variant">
            Matching Applications
          </span>
          <span className="font-headline text-display-lg text-on-surface tabular-nums">
            {filteredOrgs.length}
          </span>
          <span className="text-body-sm text-on-surface-variant">
            Filter: {statusFilter || "ALL"}
          </span>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-1">
          <span className="text-body-sm text-on-surface-variant">
            Isolation Boundary
          </span>
          <span className="font-headline text-headline-md text-secondary">
            Onboarding Metadata Only
          </span>
          <span className="text-body-sm text-on-surface-variant">
            Tenant ledgers &amp; branches restricted by RLS
          </span>
        </div>
        <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-2 justify-center">
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold text-on-surface">
              Filter Status
            </span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant bg-surface-container-lowest text-body-md focus:border-secondary focus:outline-none"
            >
              <option value="PENDING_APPROVAL">PENDING_APPROVAL</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="REJECTED">REJECTED</option>
              <option value="DISABLED">DISABLED</option>
              <option value="">ALL</option>
            </select>
          </label>
        </div>
      </section>

      {loading ? (
        <LoadingState label="Loading applications..." />
      ) : filteredOrgs.length === 0 ? (
        <EmptyState
          title="No Matching Applications"
          description="No organisations found for the selected status filter."
        />
      ) : (
        <section className="flex flex-col gap-3">
          <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 shadow-sm px-4 sm:px-5 py-3.5 sm:py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <h2 className="font-headline text-headline-md text-on-surface">
              Registered Chit Fund Companies
            </h2>
            <input
              type="search"
              placeholder="Search company or reg no."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant text-body-md w-full sm:w-64 focus:border-secondary focus:outline-none"
            />
          </div>

          <ResponsiveListView
            items={filteredOrgs}
            renderMobileCard={(org) => (
              <div key={org.id} className="p-4 flex flex-col gap-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <strong className="text-title-md font-semibold text-on-surface block truncate">
                      {org.name}
                    </strong>
                    <span className="text-body-sm text-on-surface-variant block">
                      {org.profile?.legal_name ?? "—"}
                    </span>
                    {org.profile?.registration_number && (
                      <span className="font-mono text-body-sm text-on-surface-variant block">
                        {org.profile.registration_number}
                      </span>
                    )}
                    <span className="text-body-sm text-on-surface-variant block mt-0.5">
                      {org.profile?.city}, {org.profile?.state} ·{" "}
                      {org.profile?.contact_phone ?? "—"}
                    </span>
                  </div>
                  <StatusBadge status={org.status} />
                </div>
                <input
                  placeholder="Reason (required for reject/disable)"
                  value={reasonByOrg[org.id] ?? ""}
                  onChange={(e) =>
                    setReasonByOrg((prev) => ({
                      ...prev,
                      [org.id]: e.target.value,
                    }))
                  }
                  className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-outline-variant text-body-sm focus:border-secondary focus:outline-none"
                />
                <div className="flex flex-wrap gap-2">
                  {(org.status === "PENDING_APPROVAL" ||
                    org.status === "DISABLED") && (
                    <button
                      type="button"
                      onClick={() => void handleAction(org.id, "approve")}
                      className="flex-1 min-h-[40px] px-3 py-1.5 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-md font-semibold cursor-pointer transition-colors"
                    >
                      Approve
                    </button>
                  )}
                  {org.status === "PENDING_APPROVAL" && (
                    <button
                      type="button"
                      onClick={() => void handleAction(org.id, "reject")}
                      className="flex-1 min-h-[40px] px-3 py-1.5 rounded-lg border border-error/40 text-error hover:bg-error-container/40 text-label-md font-semibold cursor-pointer transition-colors"
                    >
                      Reject
                    </button>
                  )}
                  {org.status !== "DISABLED" && (
                    <button
                      type="button"
                      onClick={() => void handleAction(org.id, "disable")}
                      className="flex-1 min-h-[40px] px-3 py-1.5 rounded-lg border border-outline-variant text-on-surface hover:bg-surface-container-low text-label-md font-semibold cursor-pointer transition-colors"
                    >
                      Disable
                    </button>
                  )}
                </div>
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-surface-container-low/60 border-b border-outline-variant/50">
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Company Name
                    </th>
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Location &amp; Contact
                    </th>
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Status
                    </th>
                    <th className="px-4 py-3 text-right text-label-md font-semibold text-on-surface-variant">
                      Governance Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {filteredOrgs.map((org) => (
                    <tr
                      key={org.id}
                      className="hover:bg-surface-container-low/40 align-top"
                    >
                      <td className="px-4 py-4">
                        <strong className="text-title-md font-semibold text-on-surface block">
                          {org.name}
                        </strong>
                        <span className="text-body-sm text-on-surface-variant block">
                          {org.profile?.legal_name ?? "—"}
                        </span>
                        {org.profile?.registration_number && (
                          <span className="font-mono text-mono-md text-on-surface-variant block mt-0.5">
                            {org.profile.registration_number}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-4 text-body-md">
                        <div>
                          {org.profile?.city}, {org.profile?.state} -{" "}
                          {org.profile?.pincode}
                        </div>
                        <div className="font-mono text-mono-md text-on-surface-variant">
                          {org.profile?.contact_phone ?? "—"}
                        </div>
                      </td>
                      <td className="px-4 py-4">
                        <StatusBadge status={org.status} />
                      </td>
                      <td className="px-4 py-4 text-right">
                        <div className="flex flex-wrap justify-end items-center gap-2">
                          <input
                            placeholder="Reason (required for reject/disable)"
                            value={reasonByOrg[org.id] ?? ""}
                            onChange={(e) =>
                              setReasonByOrg((prev) => ({
                                ...prev,
                                [org.id]: e.target.value,
                              }))
                            }
                            className="px-2.5 py-1.5 rounded-lg border border-outline-variant text-body-sm w-56 focus:border-secondary focus:outline-none"
                          />
                          {(org.status === "PENDING_APPROVAL" ||
                            org.status === "DISABLED") && (
                            <button
                              type="button"
                              onClick={() => void handleAction(org.id, "approve")}
                              className="px-3 py-1.5 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-md font-semibold cursor-pointer transition-colors"
                            >
                              Approve
                            </button>
                          )}
                          {org.status === "PENDING_APPROVAL" && (
                            <button
                              type="button"
                              onClick={() => void handleAction(org.id, "reject")}
                              className="px-3 py-1.5 rounded-lg border border-error/40 text-error hover:bg-error-container/40 text-label-md font-semibold cursor-pointer transition-colors"
                            >
                              Reject
                            </button>
                          )}
                          {org.status !== "DISABLED" && (
                            <button
                              type="button"
                              onClick={() => void handleAction(org.id, "disable")}
                              className="px-3 py-1.5 rounded-lg border border-outline-variant text-on-surface hover:bg-surface-container-low text-label-md font-semibold cursor-pointer transition-colors"
                            >
                              Disable
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        </section>
      )}
    </OnboardingLayout>
  );
}
