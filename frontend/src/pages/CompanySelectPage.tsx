import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  OnboardingLayout,
  StatusBadge,
} from "../components/common/AppUI";
import { IconAddBusiness } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError } from "../lib/apiClient";

export function CompanySelectPage() {
  const {
    memberships,
    activeOrganisationId,
    switchOrganisation,
    refreshSession,
  } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [switchingId, setSwitchingId] = useState<string | null>(null);

  async function handleSelect(
    organisationId: string,
    role: string,
  ) {
    setError(null);
    setSwitchingId(organisationId);
    try {
      await switchOrganisation(organisationId);
      if (role === "COMPANY_ADMIN") {
        navigate("/company/dashboard");
      } else if (role === "COLLECTION_AGENT") {
        navigate("/agent/members");
      } else {
        navigate("/member/profile");
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to switch company.",
      );
    } finally {
      setSwitchingId(null);
    }
  }

  return (
    <OnboardingLayout
      title="Select Company Workspace"
      subtitle="Choose an active chit fund company where you hold an active membership."
      headerSubtitle="Multi-Company Switcher"
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void refreshSession()}
            className="px-3.5 py-2 rounded-lg border border-outline-variant bg-surface-container-lowest text-primary text-label-md font-semibold hover:bg-surface-container-low cursor-pointer transition-colors"
          >
            Refresh Memberships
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

      {memberships.length === 0 ? (
        <EmptyState
          title="No Company Memberships"
          description="Register a new chit fund company or accept an invitation."
          action={
            <Link
              to="/company-status"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary text-on-primary text-label-lg font-semibold"
            >
              Check Status / Invitations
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
                            ? "Enter Workspace"
                            : m.role === "COLLECTION_AGENT"
                              ? "Open Agent Portal"
                              : "View My Profile"}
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
