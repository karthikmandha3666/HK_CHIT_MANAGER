import { useEffect, useState, type FormEvent } from "react";
import {
  CompanyWorkspaceShell,
  ErrorBanner,
  InfoBanner,
  LoadingState,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest, fetchAuthorizedBlob } from "../lib/apiClient";
import type { CompanyBrandingOut } from "../types/api";

export function CompanySettingsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [branding, setBranding] = useState<CompanyBrandingOut | null>(null);
  const [brandDisplayName, setBrandDisplayName] = useState("");
  const [brandTagline, setBrandTagline] = useState("");
  const [primaryColorHex, setPrimaryColorHex] = useState("#001428");
  const [secondaryColorHex, setSecondaryColorHex] = useState("#006965");
  const [logoUrl, setLogoUrl] = useState("");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      if (!token || !activeOrganisationId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await apiRequest<CompanyBrandingOut>("/company/branding", {
          token,
          companyId: activeOrganisationId,
        });
        setBranding(res);
        setBrandDisplayName(res.brand_display_name || "");
        setBrandTagline(res.brand_tagline || "");
        setPrimaryColorHex(res.primary_color_hex);
        setSecondaryColorHex(res.secondary_color_hex);
        setLogoUrl(res.logo_url || "");
      } catch (err) {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({ message: "Unable to load company branding settings." });
        }
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, [token, activeOrganisationId]);

  async function handleSaveBranding(e: FormEvent) {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<CompanyBrandingOut>("/company/branding", {
        method: "PATCH",
        token,
        companyId: activeOrganisationId,
        body: {
          brand_display_name: brandDisplayName || null,
          brand_tagline: brandTagline || null,
          primary_color_hex: primaryColorHex,
          secondary_color_hex: secondaryColorHex,
          logo_url: logoUrl || null,
        },
      });
      setBranding(updated);
      setNotice("White-label company branding saved.");
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to save branding settings." });
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleExportData() {
    if (!token || !activeOrganisationId) return;
    setExporting(true);
    setError(null);
    setNotice(null);
    try {
      const blob = await fetchAuthorizedBlob("/company/data-export", {
        token,
        companyId: activeOrganisationId,
      });
      const filename = `hk-chit-export-${branding?.organisation_name.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "company"}.json`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setNotice(`Tenant data export downloaded (${filename}).`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to export company data." });
      }
    } finally {
      setExporting(false);
    }
  }

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name || "Active Company"}
      title="Company Settings, Branding & Data Export"
      subtitle="Manage white-label identity, view Free Pilot plan quotas, and download your tenant-isolated JSON data export."
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {notice && <InfoBanner tone="success" message={notice} />}

      {loading ? (
        <LoadingState label="Loading settings..." />
      ) : !branding ? null : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <form
            onSubmit={handleSaveBranding}
            className="lg:col-span-7 bg-surface-container-lowest rounded-md border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-4"
          >
            <h2 className="font-headline text-headline-md text-on-surface border-b border-outline-variant/40 pb-3">
              White-Label Branding Configuration
            </h2>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md text-on-surface-variant">
                White-Label Brand Display Name
              </span>
              <input
                type="text"
                placeholder={branding.organisation_name}
                value={brandDisplayName}
                onChange={(e) => setBrandDisplayName(e.target.value)}
                className="px-3 py-2 rounded border border-outline-variant text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md text-on-surface-variant">Brand Tagline</span>
              <input
                type="text"
                placeholder="e.g., Trusted Chit Fund Operations since 2018"
                value={brandTagline}
                onChange={(e) => setBrandTagline(e.target.value)}
                className="px-3 py-2 rounded border border-outline-variant text-body-md"
              />
            </label>
            <div className="grid grid-cols-2 gap-4">
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md text-on-surface-variant">Primary Color Hex</span>
                <input
                  type="text"
                  pattern="^#[0-9A-Fa-f]{6}$"
                  value={primaryColorHex}
                  onChange={(e) => setPrimaryColorHex(e.target.value)}
                  className="px-3 py-2 rounded border border-outline-variant font-mono text-body-md"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md text-on-surface-variant">Secondary Color Hex</span>
                <input
                  type="text"
                  pattern="^#[0-9A-Fa-f]{6}$"
                  value={secondaryColorHex}
                  onChange={(e) => setSecondaryColorHex(e.target.value)}
                  className="px-3 py-2 rounded border border-outline-variant font-mono text-body-md"
                />
              </label>
            </div>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md text-on-surface-variant">
                HTTPS Logo URL (Optional)
              </span>
              <input
                type="text"
                placeholder="https://example.in/logo.png"
                value={logoUrl}
                onChange={(e) => setLogoUrl(e.target.value)}
                className="px-3 py-2 rounded border border-outline-variant text-body-md"
              />
            </label>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2.5 rounded bg-primary text-on-primary hover:bg-primary-container font-semibold cursor-pointer"
            >
              {saving ? "Saving Branding..." : "Save White-Label Branding"}
            </button>
          </form>

          <div className="lg:col-span-5 flex flex-col gap-6">
            <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-3">
              <h2 className="font-headline text-headline-md text-on-surface border-b border-outline-variant/40 pb-3">
                Company Admin Subscription Plan
              </h2>
              <div className="flex justify-between text-body-md">
                <span className="text-on-surface-variant">Active Plan Tier</span>
                <strong className="text-secondary">{branding.subscription_plan}</strong>
              </div>
              <div className="flex justify-between text-body-md">
                <span className="text-on-surface-variant">Monthly Fee (Admin Only)</span>
                <strong className="tabular-nums">
                  <span className="line-through text-on-surface-variant font-normal mr-1.5">
                    ₹{branding.subscription?.monthly_price_inr ?? "499.00"}
                  </span>
                  <span className="text-secondary">
                    ₹{branding.subscription?.payable_today_inr ?? "0.00"}
                  </span>
                </strong>
              </div>
              <div className="flex justify-between text-body-md">
                <span className="text-on-surface-variant">Launch Discount</span>
                <strong className="text-secondary tabular-nums">
                  {branding.subscription?.discount_percent ?? 100}% OFF
                </strong>
              </div>
              <div className="flex justify-between text-body-md">
                <span className="text-on-surface-variant">Members &amp; Agents Fee</span>
                <strong className="tabular-nums">₹0.00 (Free)</strong>
              </div>
              <div className="flex justify-between text-body-md">
                <span className="text-on-surface-variant">Pilot Member Limit</span>
                <strong className="tabular-nums">{branding.pilot_max_members}</strong>
              </div>
              <div className="flex justify-between text-body-md">
                <span className="text-on-surface-variant">Pilot Active Schemes Limit</span>
                <strong className="tabular-nums">{branding.pilot_max_schemes}</strong>
              </div>
            </section>

            <section className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-3">
              <h2 className="font-headline text-headline-md text-on-surface border-b border-outline-variant/40 pb-3">
                Company Data Export
              </h2>
              <p className="text-body-sm text-on-surface-variant">
                Export an isolated JSON backup of this company&apos;s branches, members, schemes, approved payments, receipts, auctions, and payouts. Audited automatically.
              </p>
              <button
                type="button"
                disabled={exporting || !branding.data_export_enabled}
                onClick={() => void handleExportData()}
                className="px-4 py-2.5 rounded border border-secondary text-secondary hover:bg-secondary/10 font-semibold cursor-pointer"
              >
                {exporting ? "Generating Export..." : "Export Company Data (JSON)"}
              </button>
            </section>
          </div>
        </div>
      )}
    </CompanyWorkspaceShell>
  );
}
