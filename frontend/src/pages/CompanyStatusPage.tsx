import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  OnboardingLayout,
  StatusBadge,
} from "../components/common/AppUI";
import { IconAddBusiness } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { InvitationOut, OrganisationApplicationOut } from "../types/api";

export function CompanyStatusPage() {
  const { token, refreshSession, switchOrganisation } = useAuth();
  const navigate = useNavigate();

  const [applications, setApplications] = useState<OrganisationApplicationOut[]>(
    [],
  );
  const [invitations, setInvitations] = useState<InvitationOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [apps, invs] = await Promise.all([
        apiRequest<OrganisationApplicationOut[]>(
          "/organisations/my-applications",
          { token },
        ),
        apiRequest<InvitationOut[]>("/invitations/pending", { token }),
      ]);
      setApplications(apps);
      setInvitations(invs);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to load status.",
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAcceptInvitation(invitationId: string) {
    if (!token) return;
    setError(null);
    try {
      await apiRequest(`/invitations/${invitationId}/accept`, {
        method: "POST",
        token,
      });
      await refreshSession();
      navigate("/select-company");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to accept invitation.",
      );
    }
  }

  async function handleOpenWorkspace(orgId: string) {
    try {
      await switchOrganisation(orgId);
      navigate("/company/dashboard");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to switch workspace.",
      );
    }
  }

  return (
    <OnboardingLayout
      title="Company Registration Status"
      subtitle="Track your submitted company onboarding applications and pending team invitations."
      headerSubtitle="Application & Invitation Status"
      actions={
        <Link
          to="/register-company"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold transition-colors"
        >
          <IconAddBusiness className="w-5 h-5" />
          Register a Company
        </Link>
      }
    >
      {error && <ErrorBanner message={error} />}
      {loading ? (
        <LoadingState label="Loading registration status..." />
      ) : (
        <div className="flex flex-col gap-8">
          <section className="flex flex-col gap-4">
            <h2 className="font-headline text-headline-md text-on-surface">
              My Company Applications
            </h2>
            {applications.length === 0 ? (
              <EmptyState
                title="No Company Applications Yet"
                description="Register your chit fund company to request platform onboarding."
                action={
                  <Link
                    to="/register-company"
                    className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold"
                  >
                    Register a Company
                  </Link>
                }
              />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {applications.map((app) => (
                  <div
                    key={app.id}
                    className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-3"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <strong className="font-headline text-headline-sm text-on-surface block">
                          {app.name}
                        </strong>
                        <span className="text-body-sm text-on-surface-variant">
                          Legal Name: {app.profile?.legal_name ?? "—"}
                        </span>
                      </div>
                      <StatusBadge status={app.status} />
                    </div>

                    {app.profile?.registration_number && (
                      <span className="font-mono text-mono-md text-on-surface-variant">
                        Reg: {app.profile.registration_number}
                      </span>
                    )}

                    {app.status === "PENDING_APPROVAL" && (
                      <InfoBanner
                        tone="warning"
                        message="Legacy pending company record. Workspace activates automatically for new company registrations."
                      />
                    )}
                    {app.status === "REJECTED" && (
                      <ErrorBanner
                        code="REJECTED"
                        message={`Rejection Reason: ${app.rejection_reason ?? "Not specified"}`}
                      />
                    )}
                    {app.status === "DISABLED" && (
                      <ErrorBanner
                        code="DISABLED"
                        message={`Disabled Reason: ${app.disabled_reason ?? "Disabled by platform"}`}
                      />
                    )}
                    {app.status === "ACTIVE" && (
                      <div className="pt-1">
                        <button
                          type="button"
                          onClick={() => void handleOpenWorkspace(app.id)}
                          className="px-4 py-2 rounded-lg bg-primary text-on-primary hover:bg-primary-container text-label-lg font-semibold cursor-pointer transition-colors"
                        >
                          Open Company Workspace
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="flex flex-col gap-4">
            <h2 className="font-headline text-headline-md text-on-surface">
              Pending Invitations
            </h2>
            {invitations.length === 0 ? (
              <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 text-body-md text-on-surface-variant">
                No pending invitations for your mobile number.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {invitations.map((inv) => (
                  <div
                    key={inv.id}
                    className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-5 shadow-sm flex flex-col gap-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-title-md font-semibold text-on-surface">
                        Role: {inv.role}
                      </span>
                      <StatusBadge status={inv.status} />
                    </div>
                    <p className="text-body-sm text-on-surface-variant">
                      Expires: {new Date(inv.expires_at).toLocaleString()}
                    </p>
                    <div>
                      <button
                        type="button"
                        onClick={() => void handleAcceptInvitation(inv.id)}
                        className="px-4 py-2 rounded-lg bg-secondary text-on-secondary hover:bg-on-secondary-container text-label-lg font-semibold cursor-pointer transition-colors"
                      >
                        Accept Invitation
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </OnboardingLayout>
  );
}
