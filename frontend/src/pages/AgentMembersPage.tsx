import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { IconSearch } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type {
  AgentSelfProfileOut,
  MemberListOut,
  MemberProfileOut,
} from "../types/api";

export function AgentMembersPage() {
  const { token, activeOrganisationId } = useAuth();
  const [agentInfo, setAgentInfo] = useState<AgentSelfProfileOut | null>(null);
  const [members, setMembers] = useState<MemberProfileOut[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadAssigned = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const opts = { token, companyId: activeOrganisationId };
      const params = new URLSearchParams({ page: "1", page_size: "50" });
      if (search.trim()) params.set("search", search.trim());
      const [prof, mems] = await Promise.all([
        apiRequest<AgentSelfProfileOut>("/agent/profile", opts),
        apiRequest<MemberListOut>(`/agent/members?${params.toString()}`, opts),
      ]);
      setAgentInfo(prof);
      setMembers(mems.items);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load assigned members." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, search]);

  useEffect(() => {
    void loadAssigned();
  }, [loadAssigned]);

  return (
    <MobilePortalShell
      portalLabel={
        agentInfo
          ? `Field Agent • ${agentInfo.organisation_name}`
          : "Collection Agent Portal"
      }
      title="Assigned Members"
      subtitle={
        agentInfo
          ? `${agentInfo.profile.assigned_member_count} members assigned • ${agentInfo.profile.zone ?? "All Zones"}`
          : undefined
      }
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}

      <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 shadow-sm flex items-center justify-between gap-3">
        <div>
          <span className="text-label-md font-semibold text-on-surface block">
            Cash Handovers &amp; Reconciliation
          </span>
          <span className="text-body-sm text-on-surface-variant block">
            Bundle provisional cash slips for Company Admin verification.
          </span>
        </div>
        <Link
          to="/agent/handovers"
          className="px-3.5 py-2 rounded-lg bg-primary text-on-primary text-label-md font-semibold shrink-0"
        >
          Cash Handovers
        </Link>
      </div>

      <label className="relative block">
        <span className="absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant">
          <IconSearch className="w-4 h-4" />
        </span>
        <input
          type="search"
          placeholder="Search assigned member name, code, or phone"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest text-body-md focus:border-secondary focus:outline-none"
        />
      </label>

      {loading ? (
        <LoadingState label="Loading assigned members..." />
      ) : members.length === 0 ? (
        <EmptyState
          title="No Assigned Members"
          description="Only members explicitly assigned to you by your Company Admin appear here."
        />
      ) : (
        <section className="flex flex-col gap-2.5">
          {members.map((m) => (
            <article
              key={m.id}
              className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-title-md font-semibold text-on-surface">
                    {m.full_name}
                  </h2>
                  <span className="font-mono text-mono-md text-on-surface-variant block">
                    {m.member_code} • {m.mobile_number}
                  </span>
                </div>
                <StatusBadge status={m.status} />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <Link
                  to={`/agent/members/${m.id}`}
                  className="inline-flex items-center justify-center min-h-[44px] py-2.5 px-3 rounded-lg border border-outline-variant text-primary hover:bg-surface-container-low text-label-md font-semibold"
                >
                  View Details
                </Link>
                <Link
                  to={`/agent/collect?memberId=${m.id}`}
                  className="inline-flex items-center justify-center min-h-[44px] py-2.5 px-3 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-md font-semibold"
                >
                  Record Cash
                </Link>
              </div>
            </article>
          ))}
        </section>
      )}
    </MobilePortalShell>
  );
}
