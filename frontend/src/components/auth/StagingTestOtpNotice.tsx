import { ENV } from "../../config/env";

export function StagingTestOtpNotice({ otp }: { otp: string | null }) {
  if (!ENV.IS_STAGING_OTP_UI_ENABLED || !otp) {
    return null;
  }

  return (
    <div
      role="status"
      data-testid="staging-test-otp-banner"
      className="p-4 rounded-lg bg-warning-container/75 border border-warning/50 text-on-warning-container flex flex-col gap-1"
    >
      <strong className="text-label-md font-semibold">
        STAGING TEST MODE — SMS delivery is disabled.
      </strong>
      <span className="text-body-md font-mono font-bold tracking-wider">
        Your test OTP is: {otp}
      </span>
      <span className="text-body-sm">
        Generated uniquely for this request. Single-use, expires in 5 minutes.
      </span>
    </div>
  );
}
