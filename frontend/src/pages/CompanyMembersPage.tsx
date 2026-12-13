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
import { IconMembers, IconSearch } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type {
  AgentListOut,
  AgentProfileOut,
  MemberListOut,
  MemberProfileOut,
} from "../types/api";

export function CompanyMembersPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [members, setMembers] = useState<MemberProfileOut[]>([]);
  const [agents, setAgents] = useState<AgentProfileOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [agentFilter, setAgentFilter] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadData = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      });
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      if (agentFilter === "UNASSIGNED") {
        params.set("unassigned_only", "true");
      } else if (agentFilter) {
        params.set("assigned_agent_id", agentFilter);
      }

      const opts = { token, companyId: activeOrganisationId };
      const [mRes, aRes] = await Promise.all([
        apiRequest<MemberListOut>(`/company/members?${params.toString()}`, opts),
        apiRequest<AgentListOut>("/company/agents?page_size=100", opts),
      ]);
      setMembers(mRes.items);
      setTotal(mRes.total);
      setAgents(aRes.items);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load members directory." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, page, search, statusFilter, agentFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAssign(memberId: string, agentId: string) {
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      await apiRequest(`/company/members/${memberId}/assign-agent`, {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: { agent_id: agentId || null },
      });
      await loadData();
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Members Directory"
      subtitle="Manage enrolled company members, OTP onboarding status, and agent assignments."
      actions={
        <Link
          to="/company/members/new"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold transition-colors"
        >
          <IconMembers className="w-4 h-4" />
          <span>Add New Member</span>
        </Link>
      }
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}

      {/* Search & Filters */}
      <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm grid grid-cols-1 md:grid-cols-4 gap-3">
        <label className="relative md:col-span-2 block">
          <span className="absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant">
            <IconSearch className="w-4 h-4" />
          </span>
          <input
            type="search"
            placeholder="Search by name, code, mobile, or city..."
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-outline-variant text-body-md focus:border-secondary focus:outline-none"
          />
        </label>

        <select
          aria-label="Filter by member status"
          value={statusFilter}
          onChange={(e) => {
            setPage(1);
            setStatusFilter(e.target.value);
          }}
          className="px-3 py-2 rounded-lg border border-outline-variant text-body-md focus:border-secondary focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="ACTIVE">ACTIVE</option>
          <option value="INACTIVE">INACTIVE</option>
          <option value="SUSPENDED">SUSPENDED</option>
        </select>

        <select
          aria-label="Filter by assigned agent"
          value={agentFilter}
          onChange={(e) => {
            setPage(1);
            setAgentFilter(e.target.value);
          }}
          className="px-3 py-2 rounded-lg border border-outline-variant text-body-md focus:border-secondary focus:outline-none"
        >
          <option value="">All Agents</option>
          <option value="UNASSIGNED">Unassigned Only</option>
          {agents.map((ag) => (
            <option key={ag.id} value={ag.id}>
              {ag.full_name} ({ag.agent_code})
            </option>
          ))}
        </select>
      </section>

      {loading ? (
        <LoadingState label="Loading members..." />
      ) : members.length === 0 ? (
        <EmptyState
          title="No Members Found"
          description="Add a member profile or adjust your search and filter criteria."
          action={
            <Link
              to="/company/members/new"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold"
            >
              Add New Member
            </Link>
          }
        />
      ) : (
        <ResponsiveListView
          items={members}
          renderMobileCard={(m) => (
            <div key={m.id} className="p-4 flex flex-col gap-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <span className="font-mono text-body-sm text-secondary block">
                    {m.member_code}
                  </span>
                  <Link
                    to={`/company/members/${m.id}`}
                    className="text-title-md font-semibold text-on-surface hover:text-secondary block truncate"
                  >
                    {m.full_name}
                  </Link>
                  <span className="font-mono text-mono-md text-on-surface-variant block">
                    {m.mobile_number}
                    {m.city ? ` • ${m.city}` : ""}
                  </span>
                </div>
                <StatusBadge status={m.status} />
              </div>
              <div className="flex flex-col gap-2 pt-2 border-t border-outline-variant/30">
                <label className="flex flex-col gap-1">
                  <span className="text-label-sm text-on-surface-variant">
                    Assigned Agent
                  </span>
                  <select
                    aria-label={`Assign agent for ${m.full_name}`}
                    value={m.assigned_agent_id ?? ""}
                    onChange={(e) => void handleAssign(m.id, e.target.value)}
                    className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-outline-variant text-body-sm bg-surface-container-lowest focus:border-secondary focus:outline-none"
                  >
                    <option value="">Unassigned</option>
                    {agents
                      .filter((a) => a.status === "ACTIVE")
                      .map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.full_name} ({a.agent_code})
                        </option>
                      ))}
                  </select>
                </label>
                <Link
                  to={`/company/members/${m.id}`}
                  className="w-full min-h-[40px] inline-flex items-center justify-center rounded-lg border border-outline-variant text-secondary text-label-md font-semibold hover:bg-surface-container-low"
                >
                  View Details
                </Link>
              </div>
            </div>
          )}
          renderDesktopTable={() => (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-surface-container-low/60 border-b border-outline-variant/50">
                  <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                    Member Code
                  </th>
                  <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                    Name &amp; Mobile
                  </th>
                  <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                    Assigned Agent
                  </th>
                  <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                    Status
                  </th>
                  <th className="px-4 py-3 text-right text-label-md font-semibold text-on-surface-variant">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/30">
                {members.map((m) => (
                  <tr key={m.id} className="hover:bg-surface-container-low/40">
                    <td className="px-4 py-3.5 font-mono text-mono-md text-on-surface-variant">
                      {m.member_code}
                    </td>
                    <td className="px-4 py-3.5">
                      <Link
                        to={`/company/members/${m.id}`}
                        className="text-title-md font-semibold text-on-surface hover:text-secondary block"
                      >
                        {m.full_name}
                      </Link>
                      <span className="font-mono text-mono-md text-on-surface-variant block">
                        {m.mobile_number}
                        {m.city ? ` • ${m.city}` : ""}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <select
                        aria-label={`Assign agent for ${m.full_name}`}
                        value={m.assigned_agent_id ?? ""}
                        onChange={(e) => void handleAssign(m.id, e.target.value)}
                        className="px-2.5 py-1.5 rounded-lg border border-outline-variant text-body-sm bg-surface-container-lowest focus:border-secondary focus:outline-none"
                      >
                        <option value="">Unassigned</option>
                        {agents
                          .filter((a) => a.status === "ACTIVE")
                          .map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.full_name} ({a.agent_code})
                            </option>
                          ))}
                      </select>
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge status={m.status} />
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <Link
                        to={`/company/members/${m.id}`}
                        className="text-label-md font-semibold text-secondary hover:underline"
                      >
                        View Details
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          footer={
            <div className="px-4 py-3 border-t border-outline-variant/40 flex flex-wrap items-center justify-between gap-2 text-body-sm text-on-surface-variant">
              <span>
                Showing {members.length} of {total} members (Page {page} of{" "}
                {totalPages})
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="px-3 py-1.5 min-h-[36px] rounded border border-outline-variant disabled:opacity-50 cursor-pointer"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="px-3 py-1.5 min-h-[36px] rounded border border-outline-variant disabled:opacity-50 cursor-pointer"
                >
                  Next
                </button>
              </div>
            </div>
          }
        />
      )}
    </CompanyWorkspaceShell>
  );
}
