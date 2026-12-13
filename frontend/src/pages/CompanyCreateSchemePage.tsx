import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CompanyWorkspaceShell,
  ErrorBanner,
  InfoBanner,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatInr } from "../lib/formatters";
import type { ChitSchemeDetailOut } from "../types/api";

export function CompanyCreateSchemePage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const navigate = useNavigate();

  const [schemeCode, setSchemeCode] = useState("");
  const [name, setName] = useState("");
  const [chitValueInr, setChitValueInr] = useState("500000.00");
  const [monthlyInstalmentInr, setMonthlyInstalmentInr] = useState("25000.00");
  const [durationMonths, setDurationMonths] = useState("20");
  const [subscriberCount, setSubscriberCount] = useState("20");
  const [startDate, setStartDate] = useState("2026-04-01");
  const [dueDay, setDueDay] = useState("10");
  const [auctionDay, setAuctionDay] = useState("15");
  const [foremanCommission, setForemanCommission] = useState("5.00");
  const [admissionFeeInr, setAdmissionFeeInr] = useState("0.00");
  const [lateFeePercent, setLateFeePercent] = useState("0.00");
  const [minBidDiscount, setMinBidDiscount] = useState("5.00");
  const [maxBidDiscount, setMaxBidDiscount] = useState("30.00");
  const [psoNumber, setPsoNumber] = useState("");
  const [allowMultipleTickets, setAllowMultipleTickets] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  // Sync helper: compute exact Chit Value in paise without float math when admin changes instalment/subscribers
  const recalculateTotalFromInputs = (instalmentStr: string, countStr: string) => {
    const count = Number.parseInt(countStr, 10);
    if (!Number.isFinite(count) || count < 2) return;
    const match = /^\s*(\d+)(?:\.(\d{1,2}))?\s*$/.exec(instalmentStr);
    if (!match) return;
    const whole = BigInt(match[1]);
    const paise = BigInt((match[2] ?? "").padEnd(2, "0"));
    const totalPaise = (whole * 100n + paise) * BigInt(count);
    const outWhole = totalPaise / 100n;
    const outPaise = (totalPaise % 100n).toString().padStart(2, "0");
    setChitValueInr(`${outWhole.toString()}.${outPaise}`);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await apiRequest<ChitSchemeDetailOut>("/company/schemes", {
        method: "POST",
        token,
        companyId: activeOrganisationId,
        body: {
          scheme_code: schemeCode.trim().toUpperCase(),
          name: name.trim(),
          chit_value_inr: chitValueInr.trim(),
          monthly_instalment_inr: monthlyInstalmentInr.trim(),
          duration_months: Number.parseInt(durationMonths, 10),
          subscriber_count: Number.parseInt(subscriberCount, 10),
          start_date: startDate,
          due_day_of_month: Number.parseInt(dueDay, 10),
          auction_day_of_month: auctionDay ? Number.parseInt(auctionDay, 10) : null,
          foreman_commission_percent: foremanCommission.trim(),
          admission_fee_inr: admissionFeeInr.trim() || "0.00",
          late_fee_percent: lateFeePercent.trim() || "0.00",
          min_bid_discount_percent: minBidDiscount.trim(),
          max_bid_discount_percent: maxBidDiscount.trim(),
          pso_or_sanction_number: psoNumber.trim() || null,
          allow_multiple_tickets_per_member: allowMultipleTickets,
        },
      });
      navigate(`/company/schemes/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to create draft chit scheme." });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <CompanyWorkspaceShell
      companyName={activeMembership?.organisation_name ?? "Company Workspace"}
      title="Create New Chit Scheme"
      subtitle="Configure a new draft chit group with validated Chit Funds Act limits."
      actions={
        <Link
          to="/company/schemes"
          className="px-3 py-2 rounded-lg border border-outline-variant text-primary text-label-md font-semibold hover:bg-surface-container-low"
        >
          Back to Schemes
        </Link>
      }
    >
      <InfoBanner
        tone="info"
        message="Draft & Immutability Safeguard: New schemes start in DRAFT status so you can edit terms and enrol subscribers. Once activated, terms lock permanently and changes require versioned amendments."
      />

      {error && <ErrorBanner code={error.code} message={error.message} />}

      <form onSubmit={handleSubmit} className="flex flex-col gap-6 max-w-4xl">
        {/* Section 1: Scheme Value & Tenure */}
        <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-5">
          <h2 className="font-headline text-headline-sm text-on-surface border-b border-outline-variant/40 pb-3">
            1. Scheme Value &amp; Tenure
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Scheme Name *
              </span>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Gold ₹5L 20-Month Chit"
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Unique Scheme Code *
              </span>
              <input
                type="text"
                required
                value={schemeCode}
                onChange={(e) => setSchemeCode(e.target.value.toUpperCase())}
                placeholder="SCH-2026-G05"
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Monthly Instalment (₹) *
              </span>
              <input
                type="text"
                required
                value={monthlyInstalmentInr}
                onChange={(e) => {
                  setMonthlyInstalmentInr(e.target.value);
                  recalculateTotalFromInputs(e.target.value, subscriberCount);
                }}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md tabular-nums"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Duration &amp; Subscriber Count *
              </span>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  min={2}
                  max={120}
                  required
                  aria-label="Duration Months"
                  value={durationMonths}
                  onChange={(e) => {
                    setDurationMonths(e.target.value);
                    setSubscriberCount(e.target.value);
                    recalculateTotalFromInputs(monthlyInstalmentInr, e.target.value);
                  }}
                  className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md tabular-nums"
                />
                <input
                  type="number"
                  min={2}
                  max={120}
                  required
                  aria-label="Subscriber Count"
                  value={subscriberCount}
                  onChange={(e) => {
                    setSubscriberCount(e.target.value);
                    setDurationMonths(e.target.value);
                    recalculateTotalFromInputs(monthlyInstalmentInr, e.target.value);
                  }}
                  className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md tabular-nums"
                />
              </div>
            </label>
            <label className="flex flex-col gap-1.5 md:col-span-2">
              <span className="text-label-md font-semibold text-on-surface">
                Total Chit Value (₹) * (Auto-checked: Instalment × Subscribers)
              </span>
              <input
                type="text"
                required
                value={chitValueInr}
                onChange={(e) => setChitValueInr(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md tabular-nums"
              />
              <span className="text-body-sm text-secondary font-semibold">
                Exact Pool Summary: {formatInr(chitValueInr)} ({subscriberCount} subscribers ×{" "}
                {formatInr(monthlyInstalmentInr)}/mo)
              </span>
            </label>
          </div>
        </section>

        {/* Section 2: Auction Rules & Statutory Compliance */}
        <section className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-6 shadow-sm flex flex-col gap-5">
          <h2 className="font-headline text-headline-sm text-on-surface border-b border-outline-variant/40 pb-3">
            2. Schedule, Commission &amp; Auction Rules
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Start Date *
              </span>
              <input
                type="date"
                required
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Instalment Due Day (1-31) *
              </span>
              <input
                type="number"
                min={1}
                max={31}
                required
                value={dueDay}
                onChange={(e) => setDueDay(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Monthly Auction Day (1-31)
              </span>
              <input
                type="number"
                min={1}
                max={31}
                value={auctionDay}
                onChange={(e) => setAuctionDay(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>

            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Foreman Commission % (Max 7%) *
              </span>
              <input
                type="text"
                required
                value={foremanCommission}
                onChange={(e) => setForemanCommission(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Min Bid Discount % *
              </span>
              <input
                type="text"
                required
                value={minBidDiscount}
                onChange={(e) => setMinBidDiscount(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Max Bid Discount % (Max 40%) *
              </span>
              <input
                type="text"
                required
                value={maxBidDiscount}
                onChange={(e) => setMaxBidDiscount(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>

            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Admission Fee (₹)
              </span>
              <input
                type="text"
                value={admissionFeeInr}
                onChange={(e) => setAdmissionFeeInr(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                Late Fee Policy %
              </span>
              <input
                type="text"
                value={lateFeePercent}
                onChange={(e) => setLateFeePercent(e.target.value)}
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-label-md font-semibold text-on-surface">
                PSO / Registrar Sanction No.
              </span>
              <input
                type="text"
                value={psoNumber}
                onChange={(e) => setPsoNumber(e.target.value)}
                placeholder="PSO-KA-2026-001"
                className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md"
              />
            </label>
          </div>

          <label className="flex items-center gap-2.5 pt-1 cursor-pointer">
            <input
              type="checkbox"
              checked={allowMultipleTickets}
              onChange={(e) => setAllowMultipleTickets(e.target.checked)}
              className="w-4 h-4 accent-secondary"
            />
            <span className="text-body-md text-on-surface">
              Allow the same member to hold multiple ticket subscriptions in this scheme
            </span>
          </label>
        </section>

        <div className="flex items-center justify-end gap-3">
          <Link
            to="/company/schemes"
            className="px-4 py-2.5 rounded-lg border border-outline-variant text-primary text-label-lg font-semibold hover:bg-surface-container-low"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={submitting}
            className="px-5 py-2.5 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold hover:bg-on-secondary-container disabled:opacity-50 cursor-pointer"
          >
            {submitting ? "Creating Draft..." : "Create Draft Scheme"}
          </button>
        </div>
      </form>
    </CompanyWorkspaceShell>
  );
}
