import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ErrorBanner, OnboardingLayout } from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import type { OrganisationApplicationOut } from "../types/api";

export function CompanyRegisterPage() {
  const { token, user, refreshSession } = useAuth();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    name: "",
    legal_name: "",
    registration_number: "",
    pan_or_tax_id: "",
    contact_email: "",
    contact_phone: user?.mobile_number ?? "",
    address_line1: "",
    address_line2: "",
    city: "",
    state: "",
    pincode: "",
    head_office_branch_name: "Head Office",
    head_office_branch_code: "HO",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  function updateField(field: keyof typeof form, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setError(null);
    setSubmitting(true);
    try {
      await apiRequest<OrganisationApplicationOut>("/organisations/register", {
        method: "POST",
        token,
        body: {
          ...form,
          registration_number: form.registration_number || null,
          pan_or_tax_id: form.pan_or_tax_id || null,
          contact_email: form.contact_email || null,
          address_line2: form.address_line2 || null,
        },
      });
      await refreshSession();
      navigate("/company-status");
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Company registration failed." });
      }
    } finally {
      setSubmitting(false);
    }
  }

  const inputCls =
    "px-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest text-body-md text-on-surface focus:border-secondary focus:outline-none";
  const monoInputCls =
    "px-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest font-mono text-mono-md text-on-surface focus:border-secondary focus:outline-none";

  return (
    <OnboardingLayout
      title="Register Your Chit Fund Company"
      subtitle="Submit your statutory registration details and head-office branch for Platform Super Admin approval."
      headerSubtitle="Company Onboarding"
      maxWidth="max-w-4xl"
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}

      <form onSubmit={handleSubmit} className="flex flex-col gap-6">
        <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-4">
          <h2 className="font-headline text-headline-sm text-on-surface border-b border-outline-variant/40 pb-2.5">
            1. Company &amp; Regulatory Details
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Organisation Display Name
              </span>
              <input
                required
                placeholder="e.g., Kaveri Chits"
                value={form.name}
                onChange={(e) => updateField("name", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Registered Legal Name
              </span>
              <input
                required
                placeholder="e.g., Kaveri Chits & Finance Pvt. Ltd."
                value={form.legal_name}
                onChange={(e) => updateField("legal_name", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Registration / CIN Number (Optional)
              </span>
              <input
                placeholder="e.g., TN-CHIT-2026-0914"
                value={form.registration_number}
                onChange={(e) =>
                  updateField("registration_number", e.target.value)
                }
                className={monoInputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                PAN / Tax ID (Optional)
              </span>
              <input
                placeholder="e.g., 33AABCK4821L1Z9"
                value={form.pan_or_tax_id}
                onChange={(e) => updateField("pan_or_tax_id", e.target.value)}
                className={monoInputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Contact Email (Optional)
              </span>
              <input
                type="email"
                placeholder="admin@company.in"
                value={form.contact_email}
                onChange={(e) => updateField("contact_email", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Contact Phone
              </span>
              <input
                required
                value={form.contact_phone}
                onChange={(e) => updateField("contact_phone", e.target.value)}
                className={monoInputCls}
              />
            </label>
          </div>
        </section>

        <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-4">
          <h2 className="font-headline text-headline-sm text-on-surface border-b border-outline-variant/40 pb-2.5">
            2. Registered Address &amp; Head Office Branch
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="flex flex-col gap-1.5 sm:col-span-2">
              <span className="text-label-md font-semibold text-on-surface">
                Address Line 1
              </span>
              <input
                required
                placeholder="Street / Building"
                value={form.address_line1}
                onChange={(e) => updateField("address_line1", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5 sm:col-span-2">
              <span className="text-label-md font-semibold text-on-surface">
                Address Line 2 (Optional)
              </span>
              <input
                placeholder="Area / Landmark"
                value={form.address_line2}
                onChange={(e) => updateField("address_line2", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                City
              </span>
              <input
                required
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
                required
                value={form.state}
                onChange={(e) => updateField("state", e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Pincode (6 digits)
              </span>
              <input
                required
                pattern="\d{6}"
                value={form.pincode}
                onChange={(e) => updateField("pincode", e.target.value)}
                className={monoInputCls}
              />
            </label>
            <div />
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Head Office Branch Name
              </span>
              <input
                required
                value={form.head_office_branch_name}
                onChange={(e) =>
                  updateField("head_office_branch_name", e.target.value)
                }
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Head Office Branch Code
              </span>
              <input
                required
                value={form.head_office_branch_code}
                onChange={(e) =>
                  updateField("head_office_branch_code", e.target.value)
                }
                className={monoInputCls}
              />
            </label>
          </div>

          <div className="flex justify-end pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="px-6 py-3 rounded-lg bg-primary text-on-primary hover:bg-primary-container disabled:opacity-60 cursor-pointer transition-colors"
            >
              <span className="text-label-lg font-semibold">
                {submitting
                  ? "Submitting Application..."
                  : "Submit Company Application"}
              </span>
            </button>
          </div>
        </section>
      </form>
    </OnboardingLayout>
  );
}
