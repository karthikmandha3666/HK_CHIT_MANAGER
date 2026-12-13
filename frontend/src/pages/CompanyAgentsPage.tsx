import React, { useCallback, useEffect, useState } from "react";
import {
  CompanyWorkspaceShell,
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconAgent, IconSearch } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { AgentListOut, AgentProfileOut, AgentStatus } from "../types/api";

export function CompanyAgentsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [agents, setAgents] = useState<AgentProfileOut[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [notice, setNotice] = useState<string | null>(null);

  const [agentCode, setAgentCode] = useState("");
  const [fullName, setFullName] = useState("");
  const [mobileNumber, setMobileNumber] = useState("");
  const [zone, setZone] = useState("");
  const [sendInvitation, setSendInvitation] = useState(true);

  const loadAgents = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ page: "1", page_size: "50" });
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      const res = await apiRequest<AgentListOut>(
        `/company/agents?${params.toString()}`,
        { token, companyId: activeOrganisationId },
      );
      setAgents(res.items);
      setTotal(res.total);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load collection agents." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, search, statusFilter]);

  useEffect(() => {
    void loadAgents();
  }, [loadAgents]);

  async function handleCreateAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setError(null);
    setNotice(null);
    try {
      await apiRequest<AgentProfileOut>("/company/agents", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: {
          agent_code: agentCode,
          full_name: fullName,
          mobile_number: mobileNumber,
          zone: zone || null,
          send_invitation: sendInvitation,
        },
      });
      setAgentCode("");
      setFullName("");
      setMobileNumber("");
      setZone("");
      setNotice("Collection agent added.");
      await loadAgents();
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  async function handleStatusChange(agentId: string, nextStatus: AgentStatus) {
    if (!token || !activeOrganisationId) return;
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/company/agents/${agentId}/status`, {
        method: "PATCH",
        token,
        companyId: activeOrganisationId,
        body: { status: nextStatus },
      });
      setNotice(`Agent status updated to ${nextStatus}.`);
      await loadAgents();
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  const activeCount = agents.filter((a) => a.status === "ACTIVE").length;
  const totalAssigned = agents.reduce(
    (sum, a) => sum + a.assigned_member_count,
    0,
  );

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Agent Management"
      subtitle="Onboard collection agents, assign zones, and manage member portfolio coverage."
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {/* KPI Cards */}
      <section className="grid grid-cols-2 sm:grid-cols-3 gap-3 sm:gap-4">
        <article className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col gap-1">
          <span className="text-label-md font-semibold text-on-surface-variant">
            Total Agents
          </span>
          <span className="font-headline text-headline-lg sm:text-display-lg text-on-surface tabular-nums">
            {total}
          </span>
          <span className="text-body-sm text-success">
            {activeCount} active agents
          </span>
        </article>
        <article className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col gap-1">
          <span className="text-label-md font-semibold text-on-surface-variant">
            Assigned Members
          </span>
          <span className="font-headline text-headline-lg sm:text-display-lg text-secondary tabular-nums">
            {totalAssigned}
          </span>
          <span className="text-body-sm text-on-surface-variant">
            Covered across active zones
          </span>
        </article>
        <article className="col-span-2 sm:col-span-1 bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col gap-1">
          <span className="text-label-md font-semibold text-on-surface-variant">
            Access Scope
          </span>
          <span className="font-headline text-headline-md text-primary">
            Assigned Members Only
          </span>
          <span className="text-body-sm text-on-surface-variant">
            Enforced by RBAC &amp; PostgreSQL RLS
          </span>
        </article>
      </section>

      {/* Create Agent Form */}
      <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-4">
        <div className="flex items-center gap-2 border-b border-outline-variant/40 pb-2.5">
          <IconAgent className="w-5 h-5 text-secondary" />
          <h2 className="font-headline text-headline-sm text-on-surface">
            Add &amp; Invite Collection Agent
          </h2>
        </div>
        <form
          onSubmit={handleCreateAgent}
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end"
        >
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">Agent Code *</span>
            <input
              required
              placeholder="AGT-101"
              value={agentCode}
              onChange={(e) => setAgentCode(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant font-mono text-mono-md"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">Full Name *</span>
            <input
              required
              placeholder="Suresh Babu"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">Mobile Number *</span>
            <input
              required
              type="tel"
              placeholder="9876543210"
              value={mobileNumber}
              onChange={(e) => setMobileNumber(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant font-mono text-mono-md"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-label-md font-semibold">Zone</span>
            <input
              placeholder="Anna Nagar"
              value={zone}
              onChange={(e) => setZone(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
            />
          </label>
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold cursor-pointer"
          >
            Add Agent
          </button>
          <label className="sm:col-span-2 lg:col-span-5 flex items-center gap-2 text-body-sm text-on-surface-variant">
            <input
              type="checkbox"
              checked={sendInvitation}
              onChange={(e) => setSendInvitation(e.target.checked)}
              className="w-4 h-4 rounded border-outline-variant text-secondary"
            />
            <span>Send OTP invitation to onboard agent into company workspace</span>
          </label>
        </form>
      </section>

      {/* Roster Table */}
      <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 shadow-sm overflow-hidden">
        <div className="p-4 border-b border-outline-variant/40 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-headline text-headline-sm text-on-surface">
            Collection Agents Roster
          </h2>
          <div className="grid grid-cols-1 sm:flex sm:flex-wrap items-center gap-2 w-full sm:w-auto">
            <label className="relative block">
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant">
                <IconSearch className="w-4 h-4" />
              </span>
              <input
                type="search"
                placeholder="Search agent or zone..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-9 pr-3 py-2 rounded-lg border border-outline-variant text-body-md w-full sm:w-56"
              />
            </label>
            <select
              aria-label="Filter agent status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-2 rounded-lg border border-outline-variant text-body-md w-full sm:w-auto"
            >
              <option value="">All Statuses</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="INACTIVE">INACTIVE</option>
              <option value="SUSPENDED">SUSPENDED</option>
            </select>
          </div>
        </div>

        {loading ? (
          <div className="p-6">
            <LoadingState label="Loading agents..." />
          </div>
        ) : agents.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No Collection Agents Yet"
              description="Add your first collection agent above to begin assigning members."
            />
          </div>
        ) : (
          <ResponsiveListView
            items={agents}
            renderMobileCard={(ag) => (
              <div key={ag.id} className="p-4 flex flex-col gap-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <span className="text-title-md font-semibold text-on-surface block truncate">
                      {ag.full_name}
                    </span>
                    <span className="font-mono text-mono-md text-on-surface-variant block">
                      {ag.agent_code} • {ag.zone ? `${ag.zone} • ` : ""}
                      {ag.mobile_number}
                    </span>
                  </div>
                  <StatusBadge status={ag.status} />
                </div>
                <div className="grid grid-cols-2 gap-2 pt-2 border-t border-outline-variant/30 text-body-sm">
                  <div>
                    <span className="text-label-sm text-on-surface-variant block">
                      Assigned Members
                    </span>
                    <span className="font-semibold tabular-nums">
                      {ag.assigned_member_count}
                    </span>
                  </div>
                  <div>
                    <span className="text-label-sm text-on-surface-variant block">
                      Portal Link
                    </span>
                    <span>
                      {ag.user_id
                        ? `Linked (${ag.membership_status ?? "ACTIVE"})`
                        : "Pending OTP"}
                    </span>
                  </div>
                </div>
                <select
                  aria-label={`Status for ${ag.full_name}`}
                  value={ag.status}
                  onChange={(e) =>
                    void handleStatusChange(
                      ag.id,
                      e.target.value as AgentStatus,
                    )
                  }
                  className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-outline-variant text-body-sm bg-surface-container-lowest"
                >
                  <option value="ACTIVE">ACTIVE</option>
                  <option value="INACTIVE">INACTIVE</option>
                  <option value="SUSPENDED">SUSPENDED</option>
                </select>
              </div>
            )}
            renderDesktopTable={() => (
              <table className="w-full text-left border-collapse">
                <thead className="bg-surface-container-low/60 border-b border-outline-variant/50">
                  <tr>
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Agent ID
                    </th>
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Agent &amp; Zone
                    </th>
                    <th className="px-4 py-3 text-right text-label-md font-semibold text-on-surface-variant">
                      Assigned Members
                    </th>
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Portal Link
                    </th>
                    <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                      Status
                    </th>
                    <th className="px-4 py-3 text-right text-label-md font-semibold text-on-surface-variant">
                      Control
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {agents.map((ag) => (
                    <tr key={ag.id} className="hover:bg-surface-container-low/40">
                      <td className="px-4 py-3.5 font-mono text-mono-md text-on-surface-variant">
                        {ag.agent_code}
                      </td>
                      <td className="px-4 py-3.5">
                        <span className="text-title-md font-semibold text-on-surface block">
                          {ag.full_name}
                        </span>
                        <span className="text-body-sm text-on-surface-variant font-mono">
                          {ag.zone ? `${ag.zone} • ` : ""}
                          {ag.mobile_number}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 text-right tabular-nums text-body-md font-semibold">
                        {ag.assigned_member_count}
                      </td>
                      <td className="px-4 py-3.5 text-body-sm text-on-surface-variant">
                        {ag.user_id
                          ? `Linked (${ag.membership_status ?? "ACTIVE"})`
                          : "Pending OTP"}
                      </td>
                      <td className="px-4 py-3.5">
                        <StatusBadge status={ag.status} />
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        <select
                          aria-label={`Status for ${ag.full_name}`}
                          value={ag.status}
                          onChange={(e) =>
                            void handleStatusChange(
                              ag.id,
                              e.target.value as AgentStatus,
                            )
                          }
                          className="px-2.5 py-1 rounded-lg border border-outline-variant text-body-sm bg-surface-container-lowest"
                        >
                          <option value="ACTIVE">ACTIVE</option>
                          <option value="INACTIVE">INACTIVE</option>
                          <option value="SUSPENDED">SUSPENDED</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          />
        )}
      </section>
    </CompanyWorkspaceShell>
  );
}
