const viteAppEnv = (import.meta.env.VITE_APP_ENV as string | undefined) || "development";

export const ENV = {
  API_BASE_URL:
    (import.meta.env.VITE_API_BASE_URL as string | undefined) ||
    "http://127.0.0.1:8000/api/v1",
  APP_ENV: viteAppEnv,
  IS_STAGING_OTP_UI_ENABLED: import.meta.env.VITE_APP_ENV === "staging",
} as const;
