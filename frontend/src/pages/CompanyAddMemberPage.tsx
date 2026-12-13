import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CompanyWorkspaceShell,
  ErrorBanner,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type {
  AgentListOut,
  AgentProfileOut,
  BranchOut,
  MemberProfileOut,
} from "../types/api";

export function CompanyAddMemberPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const navigate = useNavigate();

  const [branches, setBranches] = useState<BranchOut[]>([]);
  const [agents, setAgents] = useState<AgentProfileOut[]>([]);

  const [form, setForm] = useState({
    member_code: "",
    full_name: "",
    mobile_number: "",
    email: "",
    address: "",
    city: "",
    state: "",
    pincode: "",
    nominee_name: "",
    nominee_relationship: "",
    notes: "",
    branch_id: "",
    assigned_agent_id: "",
    send_invitation: true,
  });

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    const opts = { token, companyId: activeOrganisationId };
    void Promise.all([
      apiRequest<BranchOut[]>("/company/branches", opts),
      apiRequest<AgentListOut>("/company/agents?status=ACTIVE&page_size=100", opts),
    ])
      .then(([br, ag]) => {
        setBranches(br);
        setAgents(ag.items);
      })
      .catch(() => {
        // Non-blocking dropdown load
      });
  }, [token, activeOrganisationId]);

  function updateField(field: keyof typeof form, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setError(null);
    setSubmitting(true);
    try {
      const created = await apiRequest<MemberProfileOut>("/company/members", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: {
          member_code: form.member_code,
          full_name: form.full_name,
          mobile_number: form.mobile_number,
          email: form.email || null,
          address: form.address || null,
          city: form.city || null,
          state: form.state || null,
          pincode: form.pincode || null,
          nominee_name: form.nominee_name || null,
          nominee_relationship: form.nominee_relationship || null,
          notes: form.notes || null,
          branch_id: form.branch_id || null,
          assigned_agent_id: form.assigned_agent_id || null,
          send_invitation: form.send_invitation,
        },
      });
      navigate(`/company/members/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to create member." });
      }
    } finally {
      setSubmitting(false);
    }
  }

  const inputCls =
    "px-3 py-2 rounded-lg border border-outline-variant text-body-md text-on-surface focus:border-secondary focus:outline-none";

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Add New Member"
      subtitle="Register a member profile, assign a collection agent, and optionally send an OTP onboarding invitation."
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

      <form onSubmit={handleSubmit} className="flex flex-col gap-6 max-w-4xl">
        <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 shadow-sm p-6 flex flex-col gap-4">
          <div className="border-b border-outline-variant/40 pb-3">
            <h2 className="font-headline text-headline-sm text-on-surface">
              1. Personal &amp; Contact Information
            </h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Member Code *
              </span>
              <input
                required
                placeholder="e.g., MEM-2026-001"
                value={form.member_code}
                onChange={(e) => updateField("member_code", e.target.value)}
                className={`${inputCls} font-mono`}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Full Legal Name *
              </span>
              <input
                required
                placeholder="e.g., Arjun Subramanian"
                value={form.full_name}
                onChange={(e) => updateField("full_name", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Mobile Number (OTP Login) *
              </span>
              <input
                required
                type="tel"
                placeholder="9876543210"
                value={form.mobile_number}
                onChange={(e) => updateField("mobile_number", e.target.value)}
                className={`${inputCls} font-mono`}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Email Address
              </span>
              <input
                type="email"
                placeholder="member@example.in"
                value={form.email}
                onChange={(e) => updateField("email", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="sm:col-span-2 flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Residential Address
              </span>
              <input
                placeholder="Door No, Street, Area"
                value={form.address}
                onChange={(e) => updateField("address", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                City
              </span>
              <input
                value={form.city}
                onChange={(e) => updateField("city", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                State
              </span>
              <input
                value={form.state}
                onChange={(e) => updateField("state", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Pincode
              </span>
              <input
                pattern="\d{6}"
                placeholder="600001"
                value={form.pincode}
                onChange={(e) => updateField("pincode", e.target.value)}
                className={`${inputCls} font-mono`}
              />
            </label>
          </div>
        </section>

        <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 shadow-sm p-6 flex flex-col gap-4">
          <div className="border-b border-outline-variant/40 pb-3">
            <h2 className="font-headline text-headline-sm text-on-surface">
              2. Nominee, Branch &amp; Agent Assignment
            </h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Nominee Full Name
              </span>
              <input
                value={form.nominee_name}
                onChange={(e) => updateField("nominee_name", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Relationship with Member
              </span>
              <input
                placeholder="Spouse / Parent / Sibling"
                value={form.nominee_relationship}
                onChange={(e) =>
                  updateField("nominee_relationship", e.target.value)
                }
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Home Branch
              </span>
              <select
                value={form.branch_id}
                onChange={(e) => updateField("branch_id", e.target.value)}
                className={inputCls}
              >
                <option value="">No specific branch</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.code})
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Assigned Collection Agent
              </span>
              <select
                value={form.assigned_agent_id}
                onChange={(e) =>
                  updateField("assigned_agent_id", e.target.value)
                }
                className={inputCls}
              >
                <option value="">Unassigned</option>
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.full_name} ({a.agent_code})
                  </option>
                ))}
              </select>
            </label>
            <label className="sm:col-span-2 flex items-center gap-2.5 pt-1">
              <input
                type="checkbox"
                checked={form.send_invitation}
                onChange={(e) =>
                  updateField("send_invitation", e.target.checked)
                }
                className="w-4 h-4 rounded border-outline-variant text-secondary"
              />
              <span className="text-body-md text-on-surface">
                Send OTP onboarding invitation to this mobile number
              </span>
            </label>
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Link
              to="/company/members"
              className="px-4 py-2.5 rounded-lg border border-outline-variant text-primary text-label-lg font-semibold"
            >
              Cancel
            </Link>
            <button
              type="submit"
              disabled={submitting}
              className="px-6 py-2.5 rounded-lg bg-primary text-on-primary hover:bg-primary-container disabled:opacity-60 text-label-lg font-semibold cursor-pointer"
            >
              {submitting ? "Creating Member..." : "Create Member"}
            </button>
          </div>
        </section>
      </form>
    </CompanyWorkspaceShell>
  );
}
