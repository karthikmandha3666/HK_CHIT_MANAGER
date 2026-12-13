import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { StagingBuildBadge } from "./StagingBuildBadge";
import {
  IconAddBusiness,
  IconAgent,
  IconArrowBack,
  IconBell,
  IconBuilding,
  IconCheckShield,
  IconClose,
  IconDashboard,
  IconGavel,
  IconHome,
  IconMembers,
  IconMenu,
  IconReceipt,
  IconReconcile,
  IconReports,
  IconSchemes,
  IconSettings,
  IconStatus,
  IconSupport,
  IconUnfold,
} from "./Icons";

export function useIsCompactViewport(maxWidthPx = 639): boolean {
  const [isCompact, setIsCompact] = useState(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return false;
    }
    return window.matchMedia(`(max-width: ${maxWidthPx}px)`).matches;
  });

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mq = window.matchMedia(`(max-width: ${maxWidthPx}px)`);
    const update = () => setIsCompact(mq.matches);
    update();
    if (typeof mq.addEventListener === "function") {
      mq.addEventListener("change", update);
      return () => mq.removeEventListener("change", update);
    }
    mq.addListener(update);
    return () => mq.removeListener(update);
  }, [maxWidthPx]);

  return isCompact;
}

export function ResponsiveListView<T>({
  items,
  renderMobileCard,
  renderDesktopTable,
  breakpointPx = 639,
  footer,
}: {
  items: readonly T[];
  renderMobileCard: (item: T, index: number) => React.ReactNode;
  renderDesktopTable: () => React.ReactNode;
  breakpointPx?: number;
  footer?: React.ReactNode;
}) {
  const isCompact = useIsCompactViewport(breakpointPx);

  return (
    <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 shadow-sm overflow-hidden">
      {isCompact ? (
        <div className="divide-y divide-outline-variant/40">
          {items.map((item, index) => renderMobileCard(item, index))}
        </div>
      ) : (
        <div className="overflow-x-auto">{renderDesktopTable()}</div>
      )}
      {footer}
    </div>
  );
}

interface BottomTabItem {
  to: string;
  label: string;
  active: boolean;
  icon: React.ReactNode;
}

function MobileBottomTabBar({
  ariaLabel,
  tabs,
  className = "",
}: {
  ariaLabel: string;
  tabs: BottomTabItem[];
  className?: string;
}) {
  const colsCls =
    tabs.length === 5
      ? "grid-cols-5"
      : tabs.length === 4
        ? "grid-cols-4"
        : "grid-cols-3";

  return (
    <nav
      aria-label={ariaLabel}
      className={`fixed bottom-0 inset-x-0 z-30 bg-surface-container-lowest/95 backdrop-blur border-t border-outline-variant/60 safe-bottom shadow-lg ${className}`}
    >
      <div className={`grid ${colsCls} h-16 max-w-md lg:max-w-none mx-auto px-1.5 gap-1`}>
        {tabs.map((tab) => (
          <Link
            key={tab.to}
            to={tab.to}
            aria-current={tab.active ? "page" : undefined}
            className={`flex flex-col items-center justify-center gap-0.5 rounded-lg text-[11px] font-semibold transition-colors ${
              tab.active
                ? "text-secondary bg-secondary-container/25"
                : "text-on-surface-variant hover:text-on-surface"
            }`}
          >
            {tab.icon}
            <span>{tab.label}</span>
          </Link>
        ))}
      </div>
    </nav>
  );
}

export function BrandMark({
  variant = "primary",
  size = "md",
}: {
  variant?: "primary" | "secondary";
  size?: "sm" | "md" | "lg";
}) {
  const dims =
    size === "lg" ? "w-11 h-11" : size === "sm" ? "w-8 h-8" : "w-9 h-9";
  const bg =
    variant === "secondary"
      ? "bg-secondary text-on-secondary"
      : "bg-primary text-on-primary";

  return (
    <div
      className={`${dims} ${bg} rounded-lg flex items-center justify-center shrink-0 font-headline font-bold text-headline-sm`}
    >
      HK
    </div>
  );
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-6 shadow-sm flex items-center gap-3 text-body-md text-on-surface-variant"
    >
      <span
        className="w-4 h-4 rounded-full border-2 border-secondary border-t-transparent animate-spin shrink-0"
        aria-hidden="true"
      />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({
  message,
  code,
}: {
  message: string;
  code?: string;
}) {
  return (
    <div
      role="alert"
      className="p-4 rounded-md bg-error-container/50 border border-error/40 text-on-error-container flex items-start gap-2.5 text-body-md"
    >
      <span className="font-mono text-mono-md font-bold text-error shrink-0">
        !
      </span>
      <div>
        {code ? (
          <span className="font-mono text-mono-md font-semibold mr-1.5">
            [{code}]
          </span>
        ) : null}
        <span>{message}</span>
      </div>
    </div>
  );
}

export function InfoBanner({
  message,
  tone = "info",
}: {
  message: string;
  tone?: "info" | "success" | "warning";
}) {
  const styles =
    tone === "success"
      ? "bg-success-container/60 border-success/40 text-on-success-container"
      : tone === "warning"
        ? "bg-warning-container/60 border-warning/40 text-on-warning-container"
        : "bg-surface-container-low border-outline-variant/60 text-on-surface";

  return (
    <div
      className={`p-4 rounded-md border flex items-center gap-2.5 text-body-md ${styles}`}
    >
      <IconCheckShield className="w-5 h-5 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-8 shadow-sm text-center flex flex-col items-center gap-3">
      <div className="w-11 h-11 rounded-full bg-surface-container-low text-primary-container flex items-center justify-center">
        <IconBuilding className="w-5 h-5" />
      </div>
      <h3 className="font-headline text-headline-sm text-on-surface">{title}</h3>
      <p className="text-body-md text-on-surface-variant max-w-md">
        {description}
      </p>
      {action ? <div className="pt-1">{action}</div> : null}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toUpperCase();
  let cls = "bg-surface-variant text-on-surface-variant";
  let dot = "bg-outline";
  if (
    normalized === "ACTIVE" ||
    normalized === "ACCEPTED" ||
    normalized === "COMPLETED" ||
    normalized === "APPROVED" ||
    normalized === "ISSUED" ||
    normalized === "VERIFIED" ||
    normalized === "SETTLED" ||
    normalized === "RESOLVED" ||
    normalized === "BANK_SETTLED" ||
    normalized === "BANK_PAID" ||
    normalized === "CASH_HANDOVER_VERIFIED"
  ) {
    cls = "bg-success-container/60 text-on-success-container";
    dot = "bg-success";
  } else if (
    normalized === "PENDING_APPROVAL" ||
    normalized === "PENDING" ||
    normalized === "INVITED" ||
    normalized === "DRAFT" ||
    normalized === "DUE" ||
    normalized === "SUBMITTED" ||
    normalized === "UNDER_VERIFICATION" ||
    normalized === "PARTIALLY_PAID" ||
    normalized === "UNRECONCILED" ||
    normalized === "CASH_HANDOVER_PENDING" ||
    normalized === "OPEN" ||
    normalized === "ADJUSTED" ||
    normalized === "RECORDED" ||
    normalized === "APPROVED_FOR_PAYOUT"
  ) {
    cls = "bg-warning-container/70 text-on-warning-container";
    dot = "bg-warning";
  } else if (
    normalized === "REJECTED" ||
    normalized === "DISABLED" ||
    normalized === "REMOVED" ||
    normalized === "EXPIRED" ||
    normalized === "REVOKED" ||
    normalized === "SUSPENDED" ||
    normalized === "INACTIVE" ||
    normalized === "WITHDRAWN" ||
    normalized === "REVERSED" ||
    normalized === "CANCELLED" ||
    normalized === "CANCELLED_ON_REVERSAL" ||
    normalized === "DISCREPANCY" ||
    normalized === "DISPUTED" ||
    normalized === "BANK_DISPUTED" ||
    normalized === "CASH_HANDOVER_DISCREPANCY"
  ) {
    cls = "bg-error-container/70 text-on-error-container";
    dot = "bg-error";
  } else if (normalized === "CLOSED" || normalized === "UPCOMING") {
    cls = "bg-surface-container-low text-on-surface-variant border border-outline-variant/60";
    dot = "bg-outline";
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-label-md font-semibold ${cls}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${dot}`} />
      <span>{status}</span>
    </span>
  );
}

export function AuthCardLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen bg-surface flex flex-col justify-center p-4 max-w-md mx-auto gap-3">
      <StagingBuildBadge />
      <main className="bg-surface-container-lowest rounded-md border border-outline-variant/60 p-6 shadow-sm flex flex-col gap-6">
        <div className="flex items-center gap-3">
          <BrandMark variant="primary" size="lg" />
          <div>
            <h1 className="font-headline text-headline-md text-on-surface">
              {title}
            </h1>
            <p className="text-body-sm text-on-surface-variant">{subtitle}</p>
          </div>
        </div>

        {children}

        <div className="border-t border-outline-variant/40 pt-3 flex items-center justify-center gap-2 text-on-surface-variant">
          <IconCheckShield className="w-4 h-4 text-secondary shrink-0" />
          <span className="text-body-sm">
            Multi-tenant verified session security
          </span>
        </div>
      </main>
    </div>
  );
}

export function OnboardingLayout({
  title,
  subtitle,
  headerSubtitle = "Multi-Tenant Onboarding",
  variant = "light",
  maxWidth = "max-w-5xl",
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  headerSubtitle?: string;
  variant?: "light" | "navy";
  maxWidth?: "max-w-4xl" | "max-w-5xl" | "max-w-7xl";
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { user, activeMembership, logout } = useAuth();
  const isNavy = variant === "navy";

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      <StagingBuildBadge compact />
      <header
        className={
          isNavy
            ? "sticky top-0 z-30 bg-primary text-on-primary px-4 lg:px-8 py-3.5 flex flex-wrap items-center justify-between gap-4"
            : "sticky top-0 z-30 bg-surface-container-lowest border-b border-outline-variant/60 px-4 lg:px-8 py-3.5 flex flex-wrap items-center justify-between gap-4"
        }
      >
        <div className="flex items-center gap-3">
          <BrandMark variant={isNavy ? "secondary" : "primary"} size="md" />
          <div>
            <span
              className={`font-headline text-headline-sm block leading-tight ${
                isNavy ? "text-on-primary" : "text-on-surface"
              }`}
            >
              HK Chit Manager
            </span>
            <span
              className={`text-body-sm block ${
                isNavy ? "text-inverse-primary" : "text-on-surface-variant"
              }`}
            >
              {headerSubtitle}
            </span>
          </div>
        </div>

        {user && (
          <nav className="flex flex-wrap items-center gap-2 sm:gap-3">
            {!user.is_platform_super_admin && (
              <>
                <Link
                  to="/select-company"
                  className="px-3 py-1.5 rounded-lg text-label-md text-on-surface hover:bg-surface-container-low transition-colors"
                >
                  Companies
                </Link>
                <Link
                  to="/company-status"
                  className="px-3 py-1.5 rounded-lg text-label-md text-on-surface hover:bg-surface-container-low transition-colors"
                >
                  Invitations &amp; Status
                </Link>
                <Link
                  to="/register-company"
                  className="px-3 py-1.5 rounded-lg text-label-md text-secondary hover:bg-secondary-container/30 transition-colors"
                >
                  Register Company
                </Link>
                {activeMembership?.organisation_status === "ACTIVE" &&
                  activeMembership.role === "COMPANY_ADMIN" && (
                    <Link
                      to="/company/dashboard"
                      className="px-3 py-1.5 rounded-lg bg-primary text-on-primary text-label-md hover:bg-primary-container transition-colors"
                    >
                      Workspace
                    </Link>
                  )}
                {activeMembership?.organisation_status === "ACTIVE" &&
                  activeMembership.role === "COLLECTION_AGENT" && (
                    <Link
                      to="/agent/members"
                      className="px-3 py-1.5 rounded-lg bg-secondary text-on-secondary text-label-md hover:bg-on-secondary-container transition-colors"
                    >
                      Agent Portal
                    </Link>
                  )}
                {activeMembership?.organisation_status === "ACTIVE" &&
                  activeMembership.role === "MEMBER" && (
                    <Link
                      to="/member/profile"
                      className="px-3 py-1.5 rounded-lg bg-secondary text-on-secondary text-label-md hover:bg-on-secondary-container transition-colors"
                    >
                      My Profile
                    </Link>
                  )}
              </>
            )}
            <button
              type="button"
              onClick={() => void logout()}
              className={
                isNavy
                  ? "px-3.5 py-2 rounded-lg bg-primary-container border border-on-primary/20 text-on-primary text-label-md hover:bg-secondary cursor-pointer transition-colors"
                  : "px-3.5 py-1.5 rounded-lg border border-outline-variant text-primary text-label-md hover:bg-surface-container-low cursor-pointer transition-colors"
              }
            >
              Logout ({user.mobile_number})
            </button>
          </nav>
        )}
      </header>

      <main
        className={`flex-1 p-4 lg:p-8 ${maxWidth} w-full mx-auto flex flex-col gap-6`}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="font-headline text-headline-lg text-on-surface">
              {title}
            </h1>
            {subtitle && (
              <p className="text-body-md text-on-surface-variant mt-1">
                {subtitle}
              </p>
            )}
          </div>
          {actions ? <div className="shrink-0">{actions}</div> : null}
        </div>
        {children}
      </main>
    </div>
  );
}

export function CompanyWorkspaceShell({
  companyName,
  registrationNumber,
  title,
  subtitle,
  actions,
  children,
}: {
  companyName: string;
  registrationNumber?: string | null;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const navLinkCls = (active: boolean) =>
    active
      ? "flex items-center gap-3 px-3 py-2.5 rounded-lg bg-secondary text-on-secondary shadow-sm font-semibold transition-colors"
      : "flex items-center gap-3 px-3 py-2 rounded-lg text-inverse-on-surface/85 hover:bg-on-primary/10 hover:text-on-primary transition-colors";

  return (
    <div className="min-h-screen bg-surface flex flex-col lg:flex-row">
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-40 bg-primary/40 lg:hidden"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 bg-primary-container text-on-primary-container transform transition-transform duration-200 overflow-y-auto lg:overflow-visible lg:translate-x-0 lg:static lg:shrink-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="lg:sticky lg:top-0 flex flex-col justify-between min-h-screen">
          <div className="flex flex-col">
            <div className="px-4 py-4 flex items-center justify-between border-b border-on-primary/10">
              <div className="flex items-center gap-3">
                <BrandMark variant="secondary" size="md" />
                <div>
                  <span className="font-headline text-headline-sm text-on-primary-container block leading-tight">
                    HK Chit Manager
                  </span>
                  <span className="text-label-md text-inverse-primary block">
                    Enterprise SaaS
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSidebarOpen(false)}
                aria-label="Close navigation menu"
                className="lg:hidden p-1.5 rounded-lg text-inverse-primary hover:text-on-primary cursor-pointer"
              >
                <IconClose className="w-5 h-5" />
              </button>
            </div>

            <div className="px-4 pt-4 pb-2">
              <Link
                to="/select-company"
                className="px-3 py-2.5 rounded-lg bg-primary/50 border border-on-primary/15 flex items-center justify-between gap-2 hover:bg-primary/70 transition-colors"
              >
                <div className="min-w-0">
                  <span className="text-label-md text-inverse-primary block">
                    Active Company
                  </span>
                  <span className="text-label-lg text-on-primary truncate block">
                    {companyName}
                  </span>
                </div>
                <IconUnfold className="w-4 h-4 text-inverse-primary shrink-0" />
              </Link>
            </div>

            <nav aria-label="Main navigation" className="px-3 py-3 flex flex-col gap-1">
              <span className="px-3 pb-1 pt-1 text-label-md text-inverse-primary/70 uppercase tracking-wider">
                Overview
              </span>
              <Link
                to="/company/dashboard"
                className={navLinkCls(location.pathname === "/company/dashboard")}
              >
                <IconDashboard className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Dashboard</span>
              </Link>
              <Link
                to="/company/schemes"
                className={navLinkCls(location.pathname.startsWith("/company/schemes"))}
              >
                <IconSchemes className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Chit Schemes</span>
              </Link>
              <Link
                to="/company/auctions"
                className={navLinkCls(location.pathname.startsWith("/company/auctions"))}
              >
                <IconGavel className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Auctions &amp; Payouts</span>
              </Link>
              <Link
                to="/company/payment-submissions"
                className={navLinkCls(
                  location.pathname.startsWith("/company/payment-submissions"),
                )}
              >
                <IconStatus className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Verification Queue</span>
              </Link>
              <Link
                to="/company/receipts"
                className={navLinkCls(
                  location.pathname.startsWith("/company/receipts"),
                )}
              >
                <IconReceipt className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Receipts &amp; Ledger</span>
              </Link>
              <Link
                to="/company/reconciliation"
                className={navLinkCls(
                  location.pathname.startsWith("/company/reconciliation"),
                )}
              >
                <IconReconcile className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Reconciliation</span>
              </Link>
              <Link
                to="/company/reports"
                className={navLinkCls(
                  location.pathname.startsWith("/company/reports"),
                )}
              >
                <IconReports className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Reports &amp; Exports</span>
              </Link>

              <span className="px-3 pb-1 pt-4 text-label-md text-inverse-primary/70 uppercase tracking-wider">
                Directory
              </span>
              <Link
                to="/company/members"
                className={navLinkCls(location.pathname.startsWith("/company/members"))}
              >
                <IconMembers className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Members</span>
              </Link>
              <Link
                to="/company/agents"
                className={navLinkCls(location.pathname.startsWith("/company/agents"))}
              >
                <IconAgent className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Agents</span>
              </Link>

              <span className="px-3 pb-1 pt-4 text-label-md text-inverse-primary/70 uppercase tracking-wider">
                Organisation
              </span>
              <Link
                to="/select-company"
                className={navLinkCls(location.pathname === "/select-company")}
              >
                <IconBuilding className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Companies</span>
              </Link>
              <Link
                to="/company-status"
                className={navLinkCls(location.pathname === "/company-status")}
              >
                <IconStatus className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Invitations &amp; Status</span>
              </Link>
              <Link
                to="/register-company"
                className={navLinkCls(location.pathname === "/register-company")}
              >
                <IconAddBusiness className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Register Company</span>
              </Link>
              <Link
                to="/company/settings"
                className={navLinkCls(location.pathname.startsWith("/company/settings"))}
              >
                <IconSettings className="w-5 h-5 shrink-0" />
                <span className="text-body-md">Settings &amp; Export</span>
              </Link>
            </nav>
          </div>

          <div className="p-4 border-t border-on-primary/10">
            <div className="px-3 py-2 rounded-lg bg-primary/40 flex items-center gap-2.5">
              <IconCheckShield className="w-5 h-5 text-secondary-container shrink-0" />
              <div>
                <span className="text-label-md text-on-primary block">
                  RLS Tenant Isolated
                </span>
                <span className="text-body-sm text-inverse-primary block">
                  Verified Ledger &amp; Receipts
                </span>
              </div>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <StagingBuildBadge compact />
        <header className="sticky top-0 z-30 bg-surface-container-lowest border-b border-outline-variant/60 px-4 lg:px-6 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden inline-flex items-center justify-center w-10 h-10 rounded-lg border border-outline-variant/60 text-on-surface hover:bg-surface-container-low cursor-pointer"
            >
              <IconMenu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-9 h-9 rounded-lg bg-surface-container-low border border-outline-variant/50 flex items-center justify-center shrink-0 text-primary-container">
                <IconBuilding className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-title-md font-semibold text-on-surface truncate">
                    {companyName}
                  </span>
                  <span className="hidden sm:inline-flex px-2 py-0.5 rounded-full bg-secondary-container/60 text-on-secondary-container text-label-md font-semibold">
                    Company Admin
                  </span>
                </div>
                <span className="text-body-sm text-on-surface-variant block truncate font-mono">
                  {registrationNumber
                    ? `Reg: ${registrationNumber}`
                    : "Tenant-isolated workspace"}
                </span>
              </div>
            </div>
          </div>

          {user && (
            <div className="flex items-center gap-3 shrink-0">
              <div className="hidden md:block text-right">
                <span className="text-label-lg text-on-surface block leading-tight">
                  {user.full_name || "Company Admin"}
                </span>
                <span className="text-body-sm font-mono text-on-surface-variant block">
                  {user.mobile_number}
                </span>
              </div>
              <button
                type="button"
                onClick={() => void logout()}
                className="px-3 py-1.5 min-h-[40px] rounded-lg border border-outline-variant text-primary text-label-md hover:bg-surface-container-low cursor-pointer transition-colors"
              >
                Logout ({user.mobile_number})
              </button>
            </div>
          )}
        </header>

        <main className="flex-1 p-4 lg:p-6 pb-24 lg:pb-6 max-w-7xl w-full mx-auto flex flex-col gap-5 sm:gap-6">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 sm:gap-4">
            <div className="min-w-0">
              <h1 className="font-headline text-headline-lg text-on-surface">
                {title}
              </h1>
              {subtitle && (
                <p className="text-body-md text-on-surface-variant mt-1">
                  {subtitle}
                </p>
              )}
            </div>
            {actions ? <div className="w-full sm:w-auto shrink-0">{actions}</div> : null}
          </div>
          {children}
        </main>
      </div>

      <MobileBottomTabBar
        ariaLabel="Admin mobile navigation"
        className="lg:hidden"
        tabs={[
          {
            to: "/company/dashboard",
            label: "Home",
            active: location.pathname === "/company/dashboard",
            icon: <IconDashboard className="w-5 h-5" />,
          },
          {
            to: "/company/members",
            label: "Members",
            active: location.pathname.startsWith("/company/members"),
            icon: <IconMembers className="w-5 h-5" />,
          },
          {
            to: "/company/payment-submissions",
            label: "Verify",
            active: location.pathname.startsWith("/company/payment-submissions"),
            icon: <IconStatus className="w-5 h-5" />,
          },
          {
            to: "/company/schemes",
            label: "Schemes",
            active: location.pathname.startsWith("/company/schemes"),
            icon: <IconSchemes className="w-5 h-5" />,
          },
        ]}
      />
    </div>
  );
}

/**
 * Mobile-first portal shell matching Stitch `assigned_members/code.html` & `my_profile/code.html`
 */
export function MobilePortalShell({
  portalLabel,
  title,
  subtitle,
  backTo,
  children,
}: {
  portalLabel: string;
  title: string;
  subtitle?: string;
  backTo?: string;
  children: React.ReactNode;
}) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const isMemberPortal = location.pathname.startsWith("/member/");
  const isAgentPortal = location.pathname.startsWith("/agent/");
  const hasBottomNav = isMemberPortal || isAgentPortal;
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true,
  );

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  return (
    <div className="min-h-screen bg-surface flex flex-col max-w-md mx-auto">
      <StagingBuildBadge compact />
      <header className="sticky top-0 z-30 bg-surface-container-lowest border-b border-outline-variant/60 px-4 py-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          {backTo ? (
            <Link
              to={backTo}
              aria-label="Back"
              className="inline-flex items-center justify-center w-9 h-9 rounded-lg border border-outline-variant/60 text-on-surface hover:bg-surface-container-low shrink-0"
            >
              <IconArrowBack className="w-5 h-5" />
            </Link>
          ) : (
            <BrandMark variant="primary" size="md" />
          )}
          <div className="min-w-0">
            <span className="font-headline text-headline-sm text-on-surface block truncate">
              HK Chit Manager
            </span>
            <span className="text-body-sm text-on-surface-variant block truncate">
              {portalLabel}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {isMemberPortal && (
            <>
              <Link
                to="/member/notifications"
                aria-label="Notifications"
                className="inline-flex items-center justify-center w-9 h-9 rounded-lg border border-outline-variant/60 text-primary hover:bg-surface-container-low"
              >
                <IconBell className="w-4 h-4" />
              </Link>
              <Link
                to="/member/support"
                aria-label="Help & Support"
                className="inline-flex items-center justify-center w-9 h-9 rounded-lg border border-outline-variant/60 text-primary hover:bg-surface-container-low"
              >
                <IconSupport className="w-4 h-4" />
              </Link>
            </>
          )}
          <Link
            to="/select-company"
            className="px-2.5 py-1.5 min-h-[36px] inline-flex items-center rounded-lg border border-outline-variant text-label-md text-primary hover:bg-surface-container-low"
          >
            Companies
          </Link>
          {user && (
            <button
              type="button"
              onClick={() => void logout()}
              className="px-2.5 py-1.5 min-h-[36px] inline-flex items-center rounded-lg border border-outline-variant text-label-md text-primary hover:bg-surface-container-low cursor-pointer"
            >
              Logout
            </button>
          )}
        </div>
      </header>

      <main className={`flex-1 p-4 flex flex-col gap-4 ${hasBottomNav ? "pb-24" : ""}`}>
        {!isOnline && (
          <div
            role="status"
            className="p-3 rounded-lg bg-warning-container/80 border border-warning/40 text-on-warning-container text-body-sm font-semibold"
          >
            Offline Mode: Viewing cached layout only. Reconnect to sync chit dues, submit proof, or download receipts.
          </div>
        )}
        <div>
          <h1 className="font-headline text-headline-lg text-on-surface">
            {title}
          </h1>
          {subtitle && (
            <p className="text-body-sm text-on-surface-variant mt-0.5">
              {subtitle}
            </p>
          )}
        </div>
        {children}
      </main>

      {isMemberPortal && (
        <MobileBottomTabBar
          ariaLabel="Member portal navigation"
          tabs={[
            {
              to: "/member/dashboard",
              label: "Home",
              active: location.pathname === "/member/dashboard",
              icon: <IconHome className="w-4 h-4" />,
            },
            {
              to: "/member/schemes",
              label: "Schemes",
              active: location.pathname.startsWith("/member/schemes"),
              icon: <IconSchemes className="w-4 h-4" />,
            },
            {
              to: "/member/payments",
              label: "Payments",
              active: location.pathname.startsWith("/member/payments"),
              icon: <IconStatus className="w-4 h-4" />,
            },
            {
              to: "/member/receipts",
              label: "Receipts",
              active: location.pathname.startsWith("/member/receipts"),
              icon: <IconReceipt className="w-4 h-4" />,
            },
            {
              to: "/member/profile",
              label: "Profile",
              active:
                location.pathname.startsWith("/member/profile") ||
                location.pathname.startsWith("/member/support"),
              icon: <IconMembers className="w-4 h-4" />,
            },
          ]}
        />
      )}

      {isAgentPortal && (
        <MobileBottomTabBar
          ariaLabel="Agent portal navigation"
          tabs={[
            {
              to: "/agent/members",
              label: "Members",
              active: location.pathname.startsWith("/agent/members"),
              icon: <IconMembers className="w-4 h-4" />,
            },
            {
              to: "/agent/collect",
              label: "Collect",
              active: location.pathname.startsWith("/agent/collect"),
              icon: <IconStatus className="w-4 h-4" />,
            },
            {
              to: "/agent/handovers",
              label: "Handovers",
              active: location.pathname.startsWith("/agent/handovers"),
              icon: <IconReconcile className="w-4 h-4" />,
            },
          ]}
        />
      )}
    </div>
  );
}
