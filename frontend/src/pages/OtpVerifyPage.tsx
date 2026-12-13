import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AuthCardLayout,
  ErrorBanner,
  InfoBanner,
} from "../components/common/AppUI";
import { StagingTestOtpNotice } from "../components/auth/StagingTestOtpNotice";
import { IconLockOpen } from "../components/common/Icons";
import { ENV } from "../config/env";
import { useAuth } from "../contexts/AuthContext";
import { ApiError } from "../lib/apiClient";

export function OtpVerifyPage() {
  const { pendingMobile, pendingStagingOtp, verifyOtp, requestOtp } = useAuth();
  const navigate = useNavigate();
  const [mobile, setMobile] = useState(pendingMobile ?? "");
  const [otpCode, setOtpCode] = useState("");
  const [fullName, setFullName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );
  const [info, setInfo] = useState<string | null>(null);

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const session = await verifyOtp(mobile, otpCode, fullName);
      if (session.user.is_platform_super_admin) {
        navigate("/admin/organisations");
        return;
      }
      const activeCompanies = session.memberships.filter(
        (m) =>
          m.membership_status === "ACTIVE" && m.organisation_status === "ACTIVE",
      );
      if (activeCompanies.length === 1) {
        const role = activeCompanies[0].role;
        if (role === "COMPANY_ADMIN") {
          navigate("/company/dashboard");
        } else if (role === "COLLECTION_AGENT") {
          navigate("/agent/members");
        } else {
          navigate("/member/profile");
        }
      } else if (session.memberships.length > 0) {
        navigate("/select-company");
      } else {
        navigate("/company-status");
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "OTP verification failed." });
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleResend() {
    setError(null);
    setInfo(null);
    try {
      const res = await requestOtp(mobile);
      setInfo(`New OTP dispatched to ${res.mobile_number}.`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to resend OTP." });
      }
    }
  }

  return (
    <AuthCardLayout
      title="OTP Verification"
      subtitle="Enter the 6-digit verification code sent to your mobile number."
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {info && <InfoBanner tone="success" message={info} />}
      {ENV.IS_STAGING_OTP_UI_ENABLED && (
        <StagingTestOtpNotice otp={pendingStagingOtp} />
      )}

      <form onSubmit={handleVerify} className="flex flex-col gap-4">
        <label htmlFor="verify-mobile" className="flex flex-col gap-1.5">
          <span className="text-label-md font-semibold text-on-surface">
            Mobile Number
          </span>
          <input
            id="verify-mobile"
            type="tel"
            required
            value={mobile}
            onChange={(e) => setMobile(e.target.value)}
            className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest font-mono text-mono-md text-on-surface focus:border-secondary focus:outline-none"
          />
        </label>

        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <label
              htmlFor="otp-input"
              className="text-label-md font-semibold text-on-surface"
            >
              6-Digit OTP
            </label>
            <button
              type="button"
              onClick={() => void handleResend()}
              className="text-secondary hover:underline text-label-sm font-semibold cursor-pointer"
            >
              Resend OTP
            </button>
          </div>
          <input
            id="otp-input"
            type="text"
            inputMode="numeric"
            pattern="\d{6}"
            maxLength={6}
            required
            placeholder="000000"
            value={otpCode}
            onChange={(e) => setOtpCode(e.target.value)}
            className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest font-mono text-title-md tracking-[0.35em] text-center text-on-surface focus:border-secondary focus:outline-none"
          />
        </div>

        <label htmlFor="full-name-input" className="flex flex-col gap-1.5">
          <span className="text-label-md font-semibold text-on-surface">
            Full Name (for first-time registration)
          </span>
          <input
            id="full-name-input"
            type="text"
            placeholder="e.g., Arvind Subramanian"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest text-body-md text-on-surface focus:border-secondary focus:outline-none"
          />
        </label>

        <button
          type="submit"
          disabled={loading}
          className="w-full inline-flex items-center justify-center gap-2 py-3 px-4 rounded-lg bg-primary text-on-primary hover:bg-primary-container disabled:opacity-60 cursor-pointer transition-colors"
        >
          <IconLockOpen className="w-5 h-5" />
          <span className="text-label-lg font-semibold">
            {loading ? "Verifying..." : "Verify & Sign In"}
          </span>
        </button>

        <div className="text-center">
          <Link
            to="/login"
            className="text-label-md text-secondary hover:underline font-semibold"
          >
            Change Mobile Number
          </Link>
        </div>
      </form>
    </AuthCardLayout>
  );
}
