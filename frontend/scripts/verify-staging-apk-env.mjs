const apiBaseUrl = process.env.VITE_API_BASE_URL || "";
const appEnv = process.env.VITE_APP_ENV || "";

if (appEnv !== "staging") {
  console.error("ERROR: Staging APK builds require VITE_APP_ENV=staging.");
  process.exit(1);
}

let parsed;
try {
  parsed = new URL(apiBaseUrl);
} catch {
  console.error(
    `ERROR: VITE_API_BASE_URL must be a valid HTTPS URL (got "${apiBaseUrl}").`,
  );
  process.exit(1);
}

const host = parsed.hostname.toLowerCase();
if (
  parsed.protocol !== "https:" ||
  host === "localhost" ||
  host === "127.0.0.1" ||
  host === "0.0.0.0"
) {
  console.error(
    `ERROR: Staging APK builds must connect over HTTPS to a non-local staging URL (got "${apiBaseUrl}").`,
  );
  process.exit(1);
}

console.log(`Verified staging APK target: ${apiBaseUrl} (VITE_APP_ENV=${appEnv})`);
