import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  CompanyWorkspaceShell,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type {
  AgentListOut,
  AgentProfileOut,
  MemberProfileOut,
  MemberStatus,
} from "../types/api";

export function CompanyMemberDetailPage() {
  const { memberId } = useParams<{ memberId: string }>();
  const { token, activeOrganisationId, activeMembership } = useAuth();

  const [member, setMember] = useState<MemberProfileOut | null>(null);
  const [agents, setAgents] = useState<AgentProfileOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("");
  const [nomineeName, setNomineeName] = useState("");

  const loadDetail = useCallback(async () => {
    if (!token || !activeOrganisationId || !memberId) return;
    setLoading(true);
    setError(null);
    try {
      const opts = { token, companyId: activeOrganisationId };
      const [m, ag] = await Promise.all([
        apiRequest<MemberProfileOut>(`/company/members/${memberId}`, opts),
        apiRequest<AgentListOut>("/company/agents?page_size=100", opts),
      ]);
      setMember(m);
      setAgents(ag.items);
      setFullName(m.full_name);
      setEmail(m.email ?? "");
      setAddress(m.address ?? "");
      setCity(m.city ?? "");
      setNomineeName(m.nominee_name ?? "");
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load member details." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, memberId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId || !memberId) return;
    setError(null);
    setSavedNotice(null);
    try {
      const updated = await apiRequest<MemberProfileOut>(
        `/company/members/${memberId}`,
        {
          method: "PATCH",
          token,
          companyId: activeOrganisationId,
          body: {
            full_name: fullName,
            email: email || "",
            address: address || "",
            city: city || "",
            nominee_name: nomineeName || "",
          },
        },
      );
      setMember(updated);
      setSavedNotice("Member profile updated.");
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  async function handleStatusChange(nextStatus: MemberStatus) {
    if (!token || !activeOrganisationId || !memberId) return;
    setError(null);
    setSavedNotice(null);
    try {
      const updated = await apiRequest<MemberProfileOut>(
        `/company/members/${memberId}/status`,
        {
          method: "PATCH",
          token,
          companyId: activeOrganisationId,
          body: { status: nextStatus },
        },
      );
      setMember(updated);
      setSavedNotice(`Member status updated to ${nextStatus}.`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  async function handleAssignAgent(agentId: string) {
    if (!token || !activeOrganisationId || !memberId) return;
    setError(null);
    setSavedNotice(null);
    try {
      const updated = await apiRequest<MemberProfileOut>(
        `/company/members/${memberId}/assign-agent`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
          body: { agent_id: agentId || null },
        },
      );
      setMember(updated);
      setSavedNotice(
        agentId
          ? "Collection agent assigned."
          : "Collection agent unassigned.",
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      }
    }
  }

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title={member ? `${member.full_name} (${member.member_code})` : "Member Details"}
      subtitle="View and manage member profile, status, OTP portal link, and agent assignment."
      actions={
        <Link
          to="/company/members"
          className="px-3.5 py-2 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low"
        >
          Back to Members
        </Link>
      }
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {savedNotice && <InfoBanner tone="success" message={savedNotice} />}

      {loading || !member ? (
        <LoadingState label="Loading member details..." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form
            onSubmit={handleSaveProfile}
            className="lg:col-span-2 bg-surface-container-lowest rounded-md border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-4"
          >
            <div className="flex items-center justify-between border-b border-outline-variant/40 pb-3">
              <h2 className="font-headline text-headline-sm text-on-surface">
                Member Profile
              </h2>
              <StatusBadge status={member.status} />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md font-semibold">Full Name</span>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md font-semibold">Mobile Number</span>
                <input
                  disabled
                  value={member.mobile_number}
                  className="px-3 py-2 rounded-lg border border-outline-variant bg-surface-container-low font-mono text-mono-md text-on-surface-variant"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md font-semibold">Email</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md font-semibold">City</span>
                <input
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
                />
              </label>
              <label className="sm:col-span-2 flex flex-col gap-1.5">
                <span className="text-label-md font-semibold">Address</span>
                <input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
                />
              </label>
              <label className="sm:col-span-2 flex flex-col gap-1.5">
                <span className="text-label-md font-semibold">Nominee Name</span>
                <input
                  value={nomineeName}
                  onChange={(e) => setNomineeName(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-outline-variant text-body-md"
                />
              </label>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="submit"
                className="px-5 py-2.5 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold cursor-pointer"
              >
                Save Changes
              </button>
            </div>
          </form>

          <div className="flex flex-col gap-6">
            <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-3">
              <h2 className="font-headline text-headline-sm text-on-surface">
                Agent Assignment
              </h2>
              <select
                aria-label="Assigned Collection Agent"
                value={member.assigned_agent_id ?? ""}
                onChange={(e) => void handleAssignAgent(e.target.value)}
                className="px-3 py-2 rounded-lg border border-outline-variant text-body-md bg-surface-container-lowest"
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
              {member.assigned_agent && (
                <p className="text-body-sm text-on-surface-variant">
                  Current: {member.assigned_agent.full_name} (
                  {member.assigned_agent.mobile_number})
                </p>
              )}
            </section>

            <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-3">
              <h2 className="font-headline text-headline-sm text-on-surface">
                Account &amp; Status
              </h2>
              <p className="text-body-sm text-on-surface-variant">
                Portal Onboarding:{" "}
                <strong className="text-on-surface">
                  {member.user_id
                    ? `Linked (${member.membership_status ?? "ACTIVE"})`
                    : "Pending OTP Acceptance"}
                </strong>
              </p>
              <div className="flex flex-wrap gap-2">
                {(["ACTIVE", "INACTIVE", "SUSPENDED"] as MemberStatus[]).map(
                  (st) => (
                    <button
                      key={st}
                      type="button"
                      disabled={member.status === st}
                      onClick={() => void handleStatusChange(st)}
                      className={`px-3 py-1.5 rounded-lg border text-label-md font-semibold cursor-pointer ${
                        member.status === st
                          ? "bg-secondary text-on-secondary border-secondary"
                          : "border-outline-variant text-on-surface hover:bg-surface-container-low"
                      }`}
                    >
                      {st}
                    </button>
                  ),
                )}
              </div>
            </section>
          </div>
        </div>
      )}
    </CompanyWorkspaceShell>
  );
}
