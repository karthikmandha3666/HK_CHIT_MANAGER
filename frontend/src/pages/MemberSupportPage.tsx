import { useEffect, useState } from "react";
import {
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
} from "../components/common/AppUI";
import { IconCheckShield, IconSupport } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { MemberSupportOut } from "../types/api";

export function MemberSupportPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [support, setSupport] = useState<MemberSupportOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    void apiRequest<MemberSupportOut>("/member/support", {
      token,
      companyId: activeOrganisationId,
    })
      .then(setSupport)
      .catch((err) => {
        setError(
          err instanceof ApiError
            ? err.message
            : "Unable to load company support information.",
        );
      })
      .finally(() => setLoading(false));
  }, [token, activeOrganisationId]);

  return (
    <MobilePortalShell
      portalLabel={activeMembership?.organisation_name ?? "Member Portal"}
      title="Help & Support"
      subtitle="Contact your chit fund company office, assigned agent, or review payment rules."
      backTo="/member/dashboard"
    >
      {error && <ErrorBanner message={error} />}

      {loading ? (
        <LoadingState label="Loading company support contacts..." />
      ) : support ? (
        <div className="flex flex-col gap-4">
          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <div className="flex items-center gap-2">
              <IconSupport className="w-5 h-5 text-secondary" />
              <h2 className="font-headline text-headline-sm text-on-surface">
                {support.legal_name}
              </h2>
            </div>
            {support.registration_number && (
              <span className="font-mono text-body-sm text-on-surface-variant">
                Registration: {support.registration_number}
              </span>
            )}
            <div className="border-t border-outline-variant/40 pt-2 text-body-sm flex flex-col gap-1">
              <span>
                <strong>Office Phone:</strong>{" "}
                <span className="font-mono">{support.contact_phone ?? "—"}</span>
              </span>
              <span>
                <strong>Office Email:</strong> {support.contact_email ?? "—"}
              </span>
              <span>
                <strong>Head Office:</strong>{" "}
                {[
                  support.address_line1,
                  support.address_line2,
                  support.city,
                  support.state,
                  support.pincode,
                ]
                  .filter(Boolean)
                  .join(", ") || "—"}
              </span>
            </div>
          </section>

          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-1.5">
            <h2 className="font-headline text-headline-sm text-on-surface">
              Assigned Collection Agent
            </h2>
            {support.assigned_agent ? (
              <div className="text-body-sm flex flex-col gap-1">
                <strong className="text-on-surface">
                  {support.assigned_agent.full_name} ({support.assigned_agent.agent_code})
                </strong>
                <span className="font-mono text-on-surface-variant">
                  Mobile: {support.assigned_agent.mobile_number}
                </span>
                {support.assigned_agent.zone && (
                  <span className="text-on-surface-variant">
                    Zone: {support.assigned_agent.zone}
                  </span>
                )}
              </div>
            ) : (
              <p className="text-body-sm text-on-surface-variant">
                No specific collection agent assigned. Please contact the company office above.
              </p>
            )}
          </section>

          <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <h2 className="font-headline text-headline-sm text-on-surface">
              Submission vs. Official Receipt Rules
            </h2>
            <ul className="list-disc pl-5 text-body-sm text-on-surface-variant flex flex-col gap-1.5">
              <li>
                Uploading a UPI/Bank screenshot creates a <strong>Submitted</strong> record only —
                it does not reduce dues until approved by a Company Admin.
              </li>
              <li>
                Cash handed to an agent generates a <strong>Provisional Acknowledgement</strong>,
                never a final receipt.
              </li>
              <li>
                Final <strong>RCPT-... PDF receipts</strong> with verification codes appear under{" "}
                <em>Receipts</em> strictly after verification.
              </li>
            </ul>
          </section>

          <div className="p-3.5 rounded-xl bg-surface-container-low border border-outline-variant/50 text-body-sm text-on-surface-variant flex items-start gap-2">
            <IconCheckShield className="w-4 h-4 text-primary shrink-0 mt-0.5" />
            <span>{support.platform_disclaimer}</span>
          </div>
        </div>
      ) : null}
    </MobilePortalShell>
  );
}
