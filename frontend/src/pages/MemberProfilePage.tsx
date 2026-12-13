import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { MemberSelfProfileOut } from "../types/api";

export function MemberProfilePage() {
  const { token, activeOrganisationId, memberships } = useAuth();
  const [data, setData] = useState<MemberSelfProfileOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const [email, setEmail] = useState("");
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [pincode, setPincode] = useState("");
  const [nomineeName, setNomineeName] = useState("");
  const [nomineeRelationship, setNomineeRelationship] = useState("");

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    void apiRequest<MemberSelfProfileOut>("/member/profile", {
      token,
      companyId: activeOrganisationId,
    })
      .then((res) => {
        setData(res);
        setEmail(res.profile.email ?? "");
        setAddress(res.profile.address ?? "");
        setCity(res.profile.city ?? "");
        setStateName(res.profile.state ?? "");
        setPincode(res.profile.pincode ?? "");
        setNomineeName(res.profile.nominee_name ?? "");
        setNomineeRelationship(res.profile.nominee_relationship ?? "");
      })
      .catch((err) => {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({ message: "Unable to load your member profile." });
        }
      })
      .finally(() => setLoading(false));
  }, [token, activeOrganisationId]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<MemberSelfProfileOut>("/member/profile", {
        method: "PATCH",
        token,
        companyId: activeOrganisationId,
        body: {
          email: email.trim() || null,
          address: address.trim() || null,
          city: city.trim() || null,
          state: stateName.trim() || null,
          pincode: pincode.trim() || null,
          nominee_name: nomineeName.trim() || null,
          nominee_relationship: nomineeRelationship.trim() || null,
        },
      });
      setData(updated);
      setEditing(false);
      setNotice("Profile details updated successfully.");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to save profile updates." },
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <MobilePortalShell
      portalLabel={data?.organisation_name ?? "Member Portal"}
      title="My Profile"
      subtitle="Self-service member profile, nominee details, and company relationships."
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {loading ? (
        <LoadingState label="Loading your profile..." />
      ) : data ? (
        <div className="flex flex-col gap-4">
          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex items-center justify-between gap-3">
            <div>
              <h2 className="font-headline text-headline-md text-on-surface">
                {data.profile.full_name}
              </h2>
              <span className="font-mono text-mono-md text-on-surface-variant block">
                {data.profile.member_code}
              </span>
            </div>
            <StatusBadge status={data.profile.status} />
          </section>

          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2.5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-headline text-headline-sm text-on-surface">
                Personal &amp; Nominee Details
              </h3>
              <button
                type="button"
                onClick={() => setEditing((v) => !v)}
                className="text-label-md font-semibold text-secondary underline cursor-pointer"
              >
                {editing ? "Cancel Edit" : "Edit Contact & Nominee"}
              </button>
            </div>

            {editing ? (
              <form onSubmit={handleSaveProfile} className="flex flex-col gap-3 pt-1">
                <label className="flex flex-col gap-1">
                  <span className="text-label-sm font-semibold">Email</span>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="member@example.com"
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-label-sm font-semibold">Address</span>
                  <input
                    type="text"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                  />
                </label>
                <div className="grid grid-cols-3 gap-2">
                  <label className="flex flex-col gap-1">
                    <span className="text-label-sm font-semibold">City</span>
                    <input
                      type="text"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="px-2.5 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-label-sm font-semibold">State</span>
                    <input
                      type="text"
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                      className="px-2.5 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-label-sm font-semibold">Pincode</span>
                    <input
                      type="text"
                      value={pincode}
                      onChange={(e) => setPincode(e.target.value)}
                      className="px-2.5 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                    />
                  </label>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <label className="flex flex-col gap-1">
                    <span className="text-label-sm font-semibold">Nominee Name</span>
                    <input
                      type="text"
                      value={nomineeName}
                      onChange={(e) => setNomineeName(e.target.value)}
                      className="px-2.5 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-label-sm font-semibold">Relationship</span>
                    <input
                      type="text"
                      value={nomineeRelationship}
                      onChange={(e) => setNomineeRelationship(e.target.value)}
                      className="px-2.5 py-2 rounded-lg border border-outline-variant bg-surface text-body-sm"
                    />
                  </label>
                </div>
                <button
                  type="submit"
                  disabled={saving}
                  className="py-2.5 px-4 rounded-lg bg-primary text-on-primary text-label-md font-semibold disabled:opacity-60 cursor-pointer"
                >
                  {saving ? "Saving..." : "Save Profile Changes"}
                </button>
              </form>
            ) : (
              <>
                <div className="flex justify-between border-b border-outline-variant/30 pb-2 text-body-md">
                  <span className="text-on-surface-variant">Mobile</span>
                  <span className="font-mono text-mono-md">
                    {data.profile.mobile_number}
                  </span>
                </div>
                <div className="flex justify-between border-b border-outline-variant/30 pb-2 text-body-md">
                  <span className="text-on-surface-variant">Email</span>
                  <span>{data.profile.email ?? "—"}</span>
                </div>
                <div className="flex justify-between border-b border-outline-variant/30 pb-2 text-body-md">
                  <span className="text-on-surface-variant">Branch</span>
                  <span>{data.profile.branch_name ?? "Main"}</span>
                </div>
                <div className="flex justify-between border-b border-outline-variant/30 pb-2 text-body-md">
                  <span className="text-on-surface-variant">Nominee</span>
                  <span>
                    {data.profile.nominee_name
                      ? `${data.profile.nominee_name}${data.profile.nominee_relationship ? ` (${data.profile.nominee_relationship})` : ""}`
                      : "—"}
                  </span>
                </div>
                <div className="text-body-md">
                  <span className="text-body-sm text-on-surface-variant block">
                    Address
                  </span>
                  <span>
                    {[data.profile.address, data.profile.city, data.profile.state, data.profile.pincode]
                      .filter(Boolean)
                      .join(", ") || "—"}
                  </span>
                </div>
              </>
            )}
          </section>

          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <h3 className="font-headline text-headline-sm text-on-surface">
              Assigned Collection Agent
            </h3>
            {data.profile.assigned_agent ? (
              <div className="flex items-center justify-between gap-2">
                <div>
                  <span className="text-title-md font-semibold text-on-surface block">
                    {data.profile.assigned_agent.full_name}
                  </span>
                  <span className="font-mono text-mono-md text-on-surface-variant">
                    {data.profile.assigned_agent.mobile_number}
                    {data.profile.assigned_agent.zone
                      ? ` • ${data.profile.assigned_agent.zone}`
                      : ""}
                  </span>
                </div>
                <a
                  href={`tel:${data.profile.assigned_agent.mobile_number}`}
                  className="px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold"
                >
                  Call
                </a>
              </div>
            ) : (
              <p className="text-body-sm text-on-surface-variant">
                No collection agent assigned yet.
              </p>
            )}
          </section>

          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex items-center justify-between gap-3">
            <div>
              <h3 className="font-headline text-headline-sm text-on-surface">
                My Chit Schemes
              </h3>
              <p className="text-body-sm text-on-surface-variant">
                View enrolled tickets, scheme terms, and monthly dues schedule.
              </p>
            </div>
            <Link
              to="/member/schemes"
              className="px-3.5 py-2 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold shrink-0"
            >
              View Schemes
            </Link>
          </section>

          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex items-center justify-between gap-3">
            <div>
              <h3 className="font-headline text-headline-sm text-on-surface">
                Payment Submissions
              </h3>
              <p className="text-body-sm text-on-surface-variant">
                Submit UPI/bank proofs or track verification status.
              </p>
            </div>
            <div className="flex flex-col gap-1.5 shrink-0">
              <Link
                to="/member/payments/submit"
                className="px-3 py-1.5 rounded-lg bg-secondary text-on-secondary text-label-md font-semibold text-center"
              >
                Submit Proof
              </Link>
              <Link
                to="/member/payments"
                className="px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold text-center"
              >
                Payment History
              </Link>
            </div>
          </section>

          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex items-center justify-between gap-3">
            <div>
              <h3 className="font-headline text-headline-sm text-on-surface">
                Portal Home, Receipts &amp; Support
              </h3>
              <p className="text-body-sm text-on-surface-variant">
                Overview balance, official PDF receipts, alerts, and office contacts.
              </p>
            </div>
            <div className="flex flex-col gap-1.5 shrink-0">
              <Link
                to="/member/dashboard"
                className="px-3 py-1.5 rounded-lg bg-primary text-on-primary text-label-md font-semibold text-center"
              >
                Member Dashboard
              </Link>
              <Link
                to="/member/receipts"
                className="px-3 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md font-semibold text-center"
              >
                Official Receipts
              </Link>
            </div>
          </section>

          <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2">
            <h3 className="font-headline text-headline-sm text-on-surface">
              My Company Relationships ({memberships.length})
            </h3>
            <ul className="divide-y divide-outline-variant/30">
              {memberships.map((m) => (
                <li
                  key={m.membership_id}
                  className="py-2 flex items-center justify-between text-body-sm"
                >
                  <span className="font-semibold text-on-surface">
                    {m.organisation_name} ({m.role})
                  </span>
                  <StatusBadge status={m.membership_status} />
                </li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}
    </MobilePortalShell>
  );
}
