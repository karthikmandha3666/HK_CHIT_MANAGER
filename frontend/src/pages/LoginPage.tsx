import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AuthCardLayout,
  ErrorBanner,
  InfoBanner,
} from "../components/common/AppUI";
import { IconSms } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError } from "../lib/apiClient";

export function LoginPage() {
  const { requestOtp, sessionExpiredNotice, clearSessionExpiredNotice } = useAuth();
  const navigate = useNavigate();
  const [mobile, setMobile] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    clearSessionExpiredNotice();
    setLoading(true);
    try {
      await requestOtp(mobile);
      navigate("/verify-otp");
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to send OTP. Check backend connectivity." });
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthCardLayout
      title="HK Chit Manager"
      subtitle="Secure Sign In • Indian Mobile OTP"
    >
      {sessionExpiredNotice && !error && (
        <InfoBanner tone="warning" message={sessionExpiredNotice} />
      )}
      {error && <ErrorBanner code={error.code} message={error.message} />}
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <label htmlFor="mobile-input" className="flex flex-col gap-1.5">
          <span className="text-label-md font-semibold text-on-surface">
            Mobile Number (10 digits or +91)
          </span>
          <input
            id="mobile-input"
            type="tel"
            required
            placeholder="+91 98402 55190"
            value={mobile}
            onChange={(e) => setMobile(e.target.value)}
            className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface-container-lowest font-mono text-mono-md text-on-surface focus:border-secondary focus:outline-none"
          />
        </label>
        <button
          type="submit"
          disabled={loading}
          className="w-full inline-flex items-center justify-center gap-2 py-3 px-4 rounded-lg bg-primary text-on-primary hover:bg-primary-container disabled:opacity-60 cursor-pointer transition-colors"
        >
          <IconSms className="w-5 h-5" />
          <span className="text-label-lg font-semibold">
            {loading ? "Sending OTP..." : "Request OTP"}
          </span>
        </button>
      </form>
    </AuthCardLayout>
  );
}
