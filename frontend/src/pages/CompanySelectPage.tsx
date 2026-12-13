import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  OnboardingLayout,
  StatusBadge,
} from "../components/common/AppUI";
import { IconAddBusiness } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { InvitationOut } from "../types/api";

export function CompanySelectPage() {
  const {
    token,
    memberships,
    activeOrganisationId,
    switchOrganisation,
    refreshSession,
  } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const [invitations, setInvitations] = useState<InvitationOut[]>([]);
  const [acceptingId, setAcceptingId] = useState<string | null>(null);

  const loadInvitations = useCallback(async () => {
    if (!token) return;
    try {
      const pending = await apiRequest<InvitationOut[]>("/invitations/pending", {
        token,
      });
      setInvitations(pending);
    } catch {
      // Ignore transient invitation fetch errors so existing workspaces still render
    }
  }, [token]);

  useEffect(() => {
    void loadInvitations();
  }, [loadInvitations]);

  function routeForRole(role: string): string {
    if (role === "COMPANY_ADMIN") return "/company/dashboard";
    if (role === "COLLECTION_AGENT") return "/agent/members";
    return "/member/dashboard";
  }

  async function handleSelect(organisationId: string, role: string) {
    setError(null);
    setSwitchingId(organisationId);
    try {
      await switchOrganisation(organisationId);
      navigate(routeForRole(role));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to switch company.",
      );
    } finally {
      setSwitchingId(null);
    }
  }

  async function handleAcceptInvitation(inv: InvitationOut) {
    if (!token) return;
    setError(null);
    setAcceptingId(inv.id);
    try {
      await apiRequest(`/invitations/${inv.id}/accept`, {
        method: "POST",
        token,
      });
      await refreshSession();
      await switchOrganisation(inv.organisation_id);
      navigate(routeForRole(inv.role));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to accept invitation.",
      );
    } finally {
      setAcceptingId(null);
    }
  }

  return (
    <OnboardingLayout
      title="Select Company Workspace"
      subtitle="Open an existing company workspace, accept a team/member invitation, or register a new company as Company Admin."
      headerSubtitle="Workspace & Onboarding"
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              void refreshSession();
              void loadInvitations();
            }}
            className="px-3.5 py-2 rounded-lg border border-outline-variant bg-surface-container-lowest text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer transition-colors"
          >
            Refresh Workspaces
          </button>
          <Link
            to="/register-company"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold transition-colors"
          >
            <IconAddBusiness className="w-5 h-5" />
            Register New Company
          </Link>
        </div>
      }
    >
      {error && <ErrorBanner message={error} />}

      {invitations.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="font-headline text-headline-sm text-on-surface">
            Pending Team &amp; Member Invitations (Free Access)
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {invitations.map((inv) => (
              <div
                key={inv.id}
                className="bg-surface-container-lowest rounded-xl border border-secondary/40 p-5 shadow-sm flex flex-col justify-between gap-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <strong className="text-title-md text-on-surface block">
                      Invited Role: {inv.role}
                    </strong>
                    <span className="text-body-sm text-on-surface-variant">
                      Members and Collection Agents join free — no subscription charge.
                    </span>
                  </div>
                  <StatusBadge status={inv.status} />
                </div>
                <button
                  type="button"
                  disabled={acceptingId === inv.id}
                  onClick={() => void handleAcceptInvitation(inv)}
                  className="w-full py-2.5 px-4 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container disabled:opacity-60 text-label-lg font-semibold cursor-pointer transition-colors"
                >
                  {acceptingId === inv.id
                    ? "Joining Workspace..."
                    : "Accept & Join Workspace"}
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="bg-surface-container-lowest rounded-xl border border-secondary/35 p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <strong className="font-headline text-headline-sm text-on-surface">
              Launch Your Chit Fund Company (Company Admin Only)
            </strong>
            <span className="px-2.5 py-0.5 rounded-full bg-secondary-container text-on-secondary-container text-label-md font-semibold">
              100% Launch Discount
            </span>
          </div>
          <p className="text-body-md text-on-surface-variant">
            Company Admin Standard Plan:{" "}
            <span className="line-through text-on-surface-variant/70">₹499/month</span>{" "}
            <strong className="text-secondary">₹0/month today</strong> (instant activation, no approval wait). Members &amp; Agents are never charged.
          </p>
        </div>
        <Link
          to="/register-company"
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold shrink-0 transition-colors"
        >
          <IconAddBusiness className="w-5 h-5" />
          Create Company (₹0 Today)
        </Link>
      </section>

      {memberships.length === 0 ? (
        <EmptyState
          title="No Active Company Workspaces Yet"
          description="If you are a Member or Agent, ask your Company Admin to invite your mobile number above. If you manage a chit fund company, register as Company Admin."
          action={
            <Link
              to="/register-company"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary text-on-primary text-label-lg font-semibold"
            >
              Register as Company Admin
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {memberships.map((m) => {
            const isActive =
              m.organisation_status === "ACTIVE" &&
              m.membership_status === "ACTIVE";
            const isSelected = m.organisation_id === activeOrganisationId;
            return (
              <div
                key={m.membership_id}
                className={`bg-surface-container-lowest rounded-xl border p-5 shadow-sm flex flex-col justify-between gap-4 ${
                  isSelected
                    ? "border-secondary ring-1 ring-secondary/30"
                    : "border-outline-variant/50"
                }`}
              >
                <div className="flex flex-col gap-2">
                  <div className="flex items-start justify-between gap-3">
                    <strong className="font-headline text-headline-sm text-on-surface">
                      {m.organisation_name}
                    </strong>
                    <StatusBadge status={m.organisation_status} />
                  </div>
                  <p className="text-body-md text-on-surface-variant">
                    Role: <strong className="text-on-surface">{m.role}</strong>{" "}
                    | Membership: {m.membership_status}
                  </p>
                  {m.organisation_status !== "ACTIVE" && (
                    <p className="text-body-sm text-error">
                      Workspace locked ({m.organisation_status}).{" "}
                      {m.rejection_reason || m.disabled_reason || ""}
                    </p>
                  )}
                </div>

                <div>
                  {isActive && (
                    <button
                      type="button"
                      disabled={switchingId === m.organisation_id}
                      onClick={() => void handleSelect(m.organisation_id, m.role)}
                      className="w-full py-2.5 px-4 rounded-lg bg-primary text-on-primary hover:bg-primary-container disabled:opacity-60 text-label-lg font-semibold cursor-pointer transition-colors"
                    >
                      {isSelected
                        ? "Enter Workspace (Current)"
                        : switchingId === m.organisation_id
                          ? "Switching..."
                          : m.role === "COMPANY_ADMIN"
                            ? "Enter Admin Workspace"
                            : m.role === "COLLECTION_AGENT"
                              ? "Open Agent Portal"
                              : "Open Member Dashboard"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </OnboardingLayout>
  );
}
