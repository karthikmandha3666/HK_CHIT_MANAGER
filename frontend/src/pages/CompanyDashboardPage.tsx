import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CompanyWorkspaceShell,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  ResponsiveListView,
  StatusBadge,
} from "../components/common/AppUI";
import { IconAgent, IconMembers } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type {
  BranchOut,
  CompanyDashboardOut,
  InvitationOut,
  OrganisationMemberOut,
  OrganisationRole,
} from "../types/api";

export function CompanyDashboardPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [dashboard, setDashboard] = useState<CompanyDashboardOut | null>(null);
  const [branches, setBranches] = useState<BranchOut[]>([]);
  const [invitations, setInvitations] = useState<InvitationOut[]>([]);
  const [members, setMembers] = useState<OrganisationMemberOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const [branchName, setBranchName] = useState("");
  const [branchCode, setBranchCode] = useState("");
  const [inviteMobile, setInviteMobile] = useState("");
  const [inviteRole, setInviteRole] =
    useState<OrganisationRole>("COLLECTION_AGENT");

  const loadWorkspace = useCallback(
    async (showSpinner = true) => {
      if (!token || !activeOrganisationId) return;
      if (showSpinner) setLoading(true);
      setError(null);
      try {
        const opts = { token, companyId: activeOrganisationId };
        const [dash, br, inv, mem] = await Promise.all([
          apiRequest<CompanyDashboardOut>("/company/dashboard", opts),
          apiRequest<BranchOut[]>("/company/branches", opts),
          apiRequest<InvitationOut[]>("/company/invitations", opts),
          apiRequest<OrganisationMemberOut[]>("/company/memberships", opts),
        ]);
        setDashboard(dash);
        setBranches(br);
        setInvitations(inv);
        setMembers(mem);
      } catch (err) {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({ message: "Unable to load company workspace." });
        }
      } finally {
        setLoading(false);
      }
    },
    [token, activeOrganisationId],
  );

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  async function handleAddBranch(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      await apiRequest<BranchOut>("/company/branches", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: { name: branchName, code: branchCode },
      });
      setBranchName("");
      setBranchCode("");
      await loadWorkspace(false);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      await apiRequest<InvitationOut>("/company/invitations", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: { invited_mobile_number: inviteMobile, role: inviteRole },
      });
      setInviteMobile("");
      await loadWorkspace(false);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  async function handleInvitationAction(
    invitationId: string,
    action: "resend" | "cancel",
  ) {
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      await apiRequest(`/company/invitations/${invitationId}/${action}`, {
        method: "POST",
        token,
        companyId: activeOrganisationId,
      });
      await loadWorkspace(false);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  async function handleRevokeMembership(membershipId: string) {
    if (!token || !activeOrganisationId) return;
    setError(null);
    try {
      await apiRequest(`/company/memberships/${membershipId}`, {
        method: "DELETE",
        token,
        companyId: activeOrganisationId,
      });
      await loadWorkspace(false);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  const companyName =
    dashboard?.organisation.name ??
    activeMembership?.organisation_name ??
    "Company Workspace";

  return (
    <CompanyWorkspaceShell
      companyName={companyName}
      registrationNumber={dashboard?.organisation.profile?.registration_number}
      title={
        dashboard
          ? `${dashboard.organisation.name} — Welcome Dashboard`
          : "Company Admin Workspace"
      }
      subtitle="Tenant-isolated Company Admin workspace for branches, members, agents, and invitations."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/company/members/new"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold transition-colors"
          >
            <IconMembers className="w-4 h-4" />
            <span>Add Member</span>
          </Link>
          <Link
            to="/company/agents"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold transition-colors"
          >
            <IconAgent className="w-4 h-4" />
            <span>Manage Agents</span>
          </Link>
        </div>
      }
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {loading || !dashboard ? (
        <LoadingState label="Loading tenant workspace..." />
      ) : (
        <>
          <InfoBanner tone="info" message={dashboard.notice} />

          {/* KPI Summary Cards */}
          <section className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4 items-stretch">
            <article className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-label-md font-semibold text-on-surface-variant">
                  Enrolled Members
                </span>
                <span className="inline-flex items-center justify-center w-8 h-8 sm:w-9 sm:h-9 rounded-lg bg-surface-container-low text-primary-container shrink-0">
                  <IconMembers className="w-4 h-4 sm:w-5 sm:h-5" />
                </span>
              </div>
              <span className="font-headline text-headline-lg sm:text-display-lg text-on-surface tabular-nums">
                {dashboard.member_profile_count}
              </span>
              <Link
                to="/company/members"
                className="text-body-sm text-secondary font-semibold hover:underline"
              >
                Open Members Directory
              </Link>
            </article>

            <article className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-label-md font-semibold text-on-surface-variant">
                  Collection Agents
                </span>
                <span className="inline-flex items-center justify-center w-8 h-8 sm:w-9 sm:h-9 rounded-lg bg-secondary-container/60 text-on-secondary-container shrink-0">
                  <IconAgent className="w-4 h-4 sm:w-5 sm:h-5" />
                </span>
              </div>
              <span className="font-headline text-headline-lg sm:text-display-lg text-on-surface tabular-nums">
                {dashboard.agent_profile_count}
              </span>
              <Link
                to="/company/agents"
                className="text-body-sm text-secondary font-semibold hover:underline"
              >
                Open Agent Roster
              </Link>
            </article>

            <article className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col justify-between gap-2">
              <span className="text-label-md font-semibold text-on-surface-variant">
                Active Branches
              </span>
              <span className="font-headline text-headline-lg sm:text-display-lg text-on-surface tabular-nums">
                {dashboard.branch_count}
              </span>
              <span className="text-body-sm text-on-surface-variant">
                {dashboard.organisation.profile?.city},{" "}
                {dashboard.organisation.profile?.state}
              </span>
            </article>

            <article className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3.5 sm:p-5 shadow-sm flex flex-col justify-between gap-2">
              <span className="text-label-md font-semibold text-on-surface-variant">
                Pending Invitations
              </span>
              <span className="font-headline text-headline-lg sm:text-display-lg text-secondary tabular-nums">
                {dashboard.pending_invitation_count}
              </span>
              <div>
                <StatusBadge status={dashboard.organisation.status} />
              </div>
            </article>
          </section>

          {/* Branches & Invitations Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-4">
              <h2 className="font-headline text-headline-sm text-on-surface border-b border-outline-variant/40 pb-2.5">
                Branches
              </h2>
              <form
                onSubmit={handleAddBranch}
                className="flex flex-col sm:flex-row gap-2"
              >
                <input
                  required
                  placeholder="Branch Name"
                  value={branchName}
                  onChange={(e) => setBranchName(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-lg border border-outline-variant text-body-md focus:border-secondary focus:outline-none"
                />
                <input
                  required
                  placeholder="Code (e.g. BR01)"
                  value={branchCode}
                  onChange={(e) => setBranchCode(e.target.value)}
                  className="sm:w-36 px-3 py-2 rounded-lg border border-outline-variant font-mono text-mono-md focus:border-secondary focus:outline-none"
                />
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold cursor-pointer shrink-0 transition-colors"
                >
                  Add Branch
                </button>
              </form>
              <ul className="divide-y divide-outline-variant/30">
                {branches.map((b) => (
                  <li
                    key={b.id}
                    className="py-2.5 flex items-center justify-between gap-2 text-body-md"
                  >
                    <span>
                      {b.name} ({b.code})
                    </span>
                    {b.is_head_office ? (
                      <span className="px-2 py-0.5 rounded-full bg-secondary-container/60 text-on-secondary-container text-label-sm font-semibold">
                        Head Office
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>

            <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-4">
              <h2 className="font-headline text-headline-sm text-on-surface border-b border-outline-variant/40 pb-2.5">
                Invite Staff or Member
              </h2>
              <form
                onSubmit={handleInvite}
                className="flex flex-col sm:flex-row gap-2"
              >
                <input
                  required
                  placeholder="Mobile (e.g. 9876543210)"
                  value={inviteMobile}
                  onChange={(e) => setInviteMobile(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-lg border border-outline-variant font-mono text-mono-md focus:border-secondary focus:outline-none"
                />
                <select
                  value={inviteRole}
                  onChange={(e) =>
                    setInviteRole(e.target.value as OrganisationRole)
                  }
                  className="px-3 py-2 rounded-lg border border-outline-variant text-body-md focus:border-secondary focus:outline-none"
                >
                  <option value="COMPANY_ADMIN">COMPANY_ADMIN</option>
                  <option value="COLLECTION_AGENT">COLLECTION_AGENT</option>
                  <option value="MEMBER">MEMBER</option>
                </select>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold cursor-pointer shrink-0 transition-colors"
                >
                  Send Invitation
                </button>
              </form>
              {invitations.length === 0 ? (
                <p className="text-body-sm text-on-surface-variant">
                  No invitations issued yet.
                </p>
              ) : (
                <ul className="divide-y divide-outline-variant/30">
                  {invitations.map((inv) => (
                    <li
                      key={inv.id}
                      className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-body-md"
                    >
                      <span className="font-mono text-mono-md">
                        {inv.invited_mobile_number} — {inv.role}
                      </span>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={inv.status} />
                        {(inv.status === "PENDING" || inv.status === "EXPIRED") && (
                          <button
                            type="button"
                            onClick={() =>
                              void handleInvitationAction(inv.id, "resend")
                            }
                            className="px-2 py-1 rounded border border-outline-variant text-label-sm font-semibold text-primary hover:bg-surface-container-low cursor-pointer"
                          >
                            Resend
                          </button>
                        )}
                        {inv.status === "PENDING" && (
                          <button
                            type="button"
                            onClick={() =>
                              void handleInvitationAction(inv.id, "cancel")
                            }
                            className="px-2 py-1 rounded border border-error/40 text-label-sm font-semibold text-error hover:bg-error-container/40 cursor-pointer"
                          >
                            Cancel
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {/* Memberships Table */}
          <section className="flex flex-col gap-3">
            <h2 className="font-headline text-headline-sm text-on-surface px-1">
              Organisation Memberships
            </h2>
            <ResponsiveListView
              items={members}
              renderMobileCard={(m) => (
                <div key={m.id} className="p-4 flex flex-col gap-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <span className="text-title-md font-semibold text-on-surface block truncate">
                        {m.full_name ?? "Unnamed User"}
                      </span>
                      <span className="font-mono text-mono-md text-on-surface-variant block">
                        {m.mobile_number} • {m.role}
                      </span>
                    </div>
                    <StatusBadge status={m.status} />
                  </div>
                  {m.status === "ACTIVE" && (
                    <button
                      type="button"
                      onClick={() => void handleRevokeMembership(m.id)}
                      className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-error/40 text-error hover:bg-error-container/40 text-label-md font-semibold cursor-pointer transition-colors"
                    >
                      Remove
                    </button>
                  )}
                </div>
              )}
              renderDesktopTable={() => (
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-surface-container-low/60 border-b border-outline-variant/50">
                      <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                        User / Mobile
                      </th>
                      <th className="px-4 py-3 text-label-md font-semibold text-on-surface-variant">
                        Role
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
                        <td className="px-4 py-3">
                          <span className="text-title-md font-semibold text-on-surface block">
                            {m.full_name ?? "Unnamed User"}
                          </span>
                          <span className="font-mono text-mono-md text-on-surface-variant">
                            {m.mobile_number}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-body-md">{m.role}</td>
                        <td className="px-4 py-3">
                          <StatusBadge status={m.status} />
                        </td>
                        <td className="px-4 py-3 text-right">
                          {m.status === "ACTIVE" && (
                            <button
                              type="button"
                              onClick={() => void handleRevokeMembership(m.id)}
                              className="px-3 py-1 rounded-lg border border-error/40 text-error hover:bg-error-container/40 text-label-md font-semibold cursor-pointer transition-colors"
                            >
                              Remove
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            />
          </section>
        </>
      )}
    </CompanyWorkspaceShell>
  );
}
