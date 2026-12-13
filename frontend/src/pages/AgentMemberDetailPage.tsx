import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { MemberProfileOut } from "../types/api";

export function AgentMemberDetailPage() {
  const { memberId } = useParams<{ memberId: string }>();
  const { token, activeOrganisationId } = useAuth();
  const [member, setMember] = useState<MemberProfileOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  useEffect(() => {
    if (!token || !activeOrganisationId || !memberId) return;
    setLoading(true);
    setError(null);
    void apiRequest<MemberProfileOut>(`/agent/members/${memberId}`, {
      token,
      companyId: activeOrganisationId,
    })
      .then(setMember)
      .catch((err) => {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({ message: "Unable to load member details." });
        }
      })
      .finally(() => setLoading(false));
  }, [token, activeOrganisationId, memberId]);

  return (
    <MobilePortalShell
      portalLabel="Assigned Member Details"
      title={member ? member.full_name : "Member Details"}
      subtitle={member ? member.member_code : undefined}
      backTo="/agent/members"
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {loading ? (
        <LoadingState label="Loading member details..." />
      ) : member ? (
        <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <span className="font-mono text-mono-md text-on-surface-variant">
              {member.member_code}
            </span>
            <StatusBadge status={member.status} />
          </div>
          <div className="border-t border-outline-variant/30 pt-2.5 flex justify-between gap-2">
            <div>
              <span className="text-body-sm text-on-surface-variant block">
                Mobile Number
              </span>
              <span className="font-mono text-mono-md text-on-surface">
                {member.mobile_number}
              </span>
            </div>
            <a
              href={`tel:${member.mobile_number}`}
              className="px-3.5 py-2 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low"
            >
              Call Member
            </a>
          </div>
          {member.address && (
            <div className="border-t border-outline-variant/30 pt-2.5">
              <span className="text-body-sm text-on-surface-variant block">
                Address
              </span>
              <span className="text-body-md text-on-surface">
                {member.address}
                {member.city ? `, ${member.city}` : ""}
                {member.pincode ? ` - ${member.pincode}` : ""}
              </span>
            </div>
          )}
          {member.nominee_name && (
            <div className="border-t border-outline-variant/30 pt-2.5">
              <span className="text-body-sm text-on-surface-variant block">
                Nominee
              </span>
              <span className="text-body-md text-on-surface">
                {member.nominee_name}
                {member.nominee_relationship
                  ? ` (${member.nominee_relationship})`
                  : ""}
              </span>
            </div>
          )}
        </section>
      ) : null}
    </MobilePortalShell>
  );
}
