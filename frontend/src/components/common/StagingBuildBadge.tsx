import { ENV } from "../../config/env";

export function StagingBuildBadge({ compact = false }: { compact?: boolean }) {
  if (!ENV.IS_STAGING_OTP_UI_ENABLED) {
    return null;
  }

  return (
    <div
      role="status"
      data-testid="staging-build-badge"
      className={
        compact
          ? "px-3 py-1.5 bg-warning-container/85 border-b border-warning/40 text-on-warning-container text-center text-[11px] font-bold tracking-wide uppercase"
          : "px-3 py-2 rounded-lg bg-warning-container/80 border border-warning/40 text-on-warning-container text-center text-label-sm font-bold tracking-wide uppercase"
      }
    >
      STAGING / TEST BUILD — For pilot testing only
    </div>
  );
}
