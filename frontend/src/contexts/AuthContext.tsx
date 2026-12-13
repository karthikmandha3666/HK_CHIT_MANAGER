import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { Capacitor } from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";
import { ENV } from "../config/env";
import { ApiError, apiRequest } from "../lib/apiClient";
import type {
  AuthSessionOut,
  MembershipSummaryOut,
  OtpRequestOut,
  UserOut,
} from "../types/api";

const TOKEN_STORAGE_KEY = "hk_chit_access_token";
const ORG_STORAGE_KEY = "hk_chit_active_org_id";

async function writeSecureItem(key: string, value: string): Promise<void> {
  sessionStorage.setItem(key, value);
  if (Capacitor.isNativePlatform()) {
    await Preferences.set({ key, value });
  }
}

async function removeSecureItem(key: string): Promise<void> {
  sessionStorage.removeItem(key);
  if (Capacitor.isNativePlatform()) {
    await Preferences.remove({ key });
  }
}

interface AuthContextValue {
  token: string | null;
  user: UserOut | null;
  memberships: MembershipSummaryOut[];
  activeOrganisationId: string | null;
  activeMembership: MembershipSummaryOut | null;
  isInitializing: boolean;
  pendingMobile: string | null;
  pendingStagingOtp: string | null;
  sessionExpiredNotice: string | null;
  clearSessionExpiredNotice: () => void;
  requestOtp: (mobileNumber: string) => Promise<OtpRequestOut>;
  verifyOtp: (
    mobileNumber: string,
    otpCode: string,
    fullName?: string,
  ) => Promise<AuthSessionOut>;
  refreshSession: () => Promise<AuthSessionOut | null>;
  switchOrganisation: (organisationId: string) => Promise<AuthSessionOut>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() =>
    sessionStorage.getItem(TOKEN_STORAGE_KEY),
  );
  const [user, setUser] = useState<UserOut | null>(null);
  const [memberships, setMemberships] = useState<MembershipSummaryOut[]>([]);
  const [activeOrganisationId, setActiveOrganisationId] = useState<string | null>(
    () => sessionStorage.getItem(ORG_STORAGE_KEY),
  );
  const [pendingMobile, setPendingMobile] = useState<string | null>(null);
  const [pendingStagingOtp, setPendingStagingOtp] = useState<string | null>(null);
  const [sessionExpiredNotice, setSessionExpiredNotice] = useState<string | null>(null);
  const [isInitializing, setIsInitializing] = useState<boolean>(
    Boolean(sessionStorage.getItem(TOKEN_STORAGE_KEY)) || Capacitor.isNativePlatform(),
  );

  const clearSessionExpiredNotice = useCallback(() => {
    setSessionExpiredNotice(null);
  }, []);

  const clearAuth = useCallback(() => {
    void removeSecureItem(TOKEN_STORAGE_KEY);
    void removeSecureItem(ORG_STORAGE_KEY);
    setToken(null);
    setUser(null);
    setMemberships([]);
    setActiveOrganisationId(null);
    setPendingMobile(null);
    setPendingStagingOtp(null);
  }, []);

  const applySession = useCallback(
    (session: AuthSessionOut, nextToken?: string | null) => {
      if (nextToken) {
        void writeSecureItem(TOKEN_STORAGE_KEY, nextToken);
        setToken(nextToken);
      }
      setUser(session.user);
      setMemberships(session.memberships);

      const resolvedOrg = session.active_organisation_id ?? null;
      if (resolvedOrg) {
        void writeSecureItem(ORG_STORAGE_KEY, resolvedOrg);
      } else {
        void removeSecureItem(ORG_STORAGE_KEY);
      }
      setActiveOrganisationId(resolvedOrg);
      setSessionExpiredNotice(null);
    },
    [],
  );

  const refreshSession = useCallback(async (): Promise<AuthSessionOut | null> => {
    let currentToken = sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (!currentToken && Capacitor.isNativePlatform()) {
      const storedToken = await Preferences.get({ key: TOKEN_STORAGE_KEY });
      currentToken = storedToken.value;
      if (currentToken) {
        sessionStorage.setItem(TOKEN_STORAGE_KEY, currentToken);
        setToken(currentToken);
      }
      const storedOrg = await Preferences.get({ key: ORG_STORAGE_KEY });
      if (storedOrg.value) {
        sessionStorage.setItem(ORG_STORAGE_KEY, storedOrg.value);
        setActiveOrganisationId(storedOrg.value);
      }
    }
    if (!currentToken) {
      setIsInitializing(false);
      return null;
    }
    try {
      const me = await apiRequest<AuthSessionOut>("/auth/me", {
        token: currentToken,
      });
      applySession(me, currentToken);
      return me;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuth();
        setSessionExpiredNotice("Your session has expired. Please sign in again.");
      }
      return null;
    } finally {
      setIsInitializing(false);
    }
  }, [applySession, clearAuth]);

  useEffect(() => {
    const onExpired = () => {
      clearAuth();
      setSessionExpiredNotice("Your session has expired. Please sign in again.");
    };
    window.addEventListener("hk-auth-expired", onExpired);
    return () => window.removeEventListener("hk-auth-expired", onExpired);
  }, [clearAuth]);

  useEffect(() => {
    if ((token && !user) || (!token && Capacitor.isNativePlatform())) {
      void refreshSession();
    } else {
      setIsInitializing(false);
    }
  }, [token, user, refreshSession]);

  const requestOtp = useCallback(async (mobileNumber: string) => {
    setPendingStagingOtp(null);
    const resp = await apiRequest<OtpRequestOut>("/auth/otp/request", {
      method: "POST",
      body: { mobile_number: mobileNumber },
    });
    setPendingMobile(resp.mobile_number);
    if (
      ENV.IS_STAGING_OTP_UI_ENABLED &&
      resp.staging_test_mode &&
      resp.staging_test_otp
    ) {
      setPendingStagingOtp(resp.staging_test_otp);
    } else {
      setPendingStagingOtp(null);
    }
    return resp;
  }, []);

  const verifyOtp = useCallback(
    async (mobileNumber: string, otpCode: string, fullName?: string) => {
      const resp = await apiRequest<AuthSessionOut>("/auth/otp/verify", {
        method: "POST",
        body: {
          mobile_number: mobileNumber,
          otp_code: otpCode,
          full_name: fullName || undefined,
        },
      });
      applySession(resp, resp.access_token);
      setPendingMobile(null);
      setPendingStagingOtp(null);
      return resp;
    },
    [applySession],
  );

  const switchOrganisation = useCallback(
    async (organisationId: string) => {
      if (!token) {
        throw new Error("Not authenticated");
      }
      const resp = await apiRequest<AuthSessionOut>("/auth/switch-organisation", {
        method: "POST",
        token,
        body: { organisation_id: organisationId },
      });
      applySession(resp);
      return resp;
    },
    [token, applySession],
  );

  const logout = useCallback(async () => {
    const currentToken = token;
    clearAuth();
    if (currentToken) {
      try {
        await apiRequest<void>("/auth/logout", {
          method: "POST",
          token: currentToken,
        });
      } catch {
        // Ignore errors when session is already expired
      }
    }
  }, [token, clearAuth]);

  const activeMembership = useMemo(
    () =>
      memberships.find((m) => m.organisation_id === activeOrganisationId) ?? null,
    [memberships, activeOrganisationId],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      memberships,
      activeOrganisationId,
      activeMembership,
      isInitializing,
      pendingMobile,
      pendingStagingOtp,
      sessionExpiredNotice,
      clearSessionExpiredNotice,
      requestOtp,
      verifyOtp,
      refreshSession,
      switchOrganisation,
      logout,
    }),
    [
      token,
      user,
      memberships,
      activeOrganisationId,
      activeMembership,
      isInitializing,
      pendingMobile,
      pendingStagingOtp,
      sessionExpiredNotice,
      clearSessionExpiredNotice,
      requestOtp,
      verifyOtp,
      refreshSession,
      switchOrganisation,
      logout,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
