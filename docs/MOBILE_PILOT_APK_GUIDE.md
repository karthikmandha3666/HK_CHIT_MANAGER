# Stage F/G — Android Pilot APK & Private Testing Guide (`MOBILE_PILOT_APK_GUIDE.md`)

**Application ID:** `in.hkchit.manager`  
**App Name:** `HK Chit Manager`  
**Build Architecture:** React + TypeScript + Vite wrapped via Capacitor 9 (`frontend/capacitor.config.ts`)  
**Distribution Scope:** Private staging release APK for 2–5 trusted testers (never published to Google Play)

---

## 1. Security & Secrets Rules
- **Zero Backend Secrets Inside APK:** `DATABASE_URL`, `SESSION_SECRET_KEY`, `STAGING_TEST_OTP`, and SMS API keys never leave the staging API server.
- **HTTPS-Only WebView & Transport:** `AndroidManifest.xml` enforces `android:usesCleartextTraffic="false"` and `android:allowBackup="false"`.
- **No `localhost` / `127.0.0.1`:** `frontend/scripts/verify-staging-apk-env.mjs` fails the staging APK build unless `VITE_APP_ENV=staging` and `VITE_API_BASE_URL` is an `https://` non-local domain.
- **Persistent Staging Indicator:** `StagingBuildBadge` renders `"STAGING / TEST BUILD — For pilot testing only"` across auth, onboarding, company, agent, and member screens whenever built with `VITE_APP_ENV=staging`.
- **Android Hardware Back & Session Expiry:** `CapacitorBridge` handles native Android back navigation and network state changes; `401 Unauthorized` responses clear stored session state via `@capacitor/preferences` and return to `/login` with a session-expired notice.

---

## 2. Dedicated Android Signing Keystore Setup (Outside Git)
Never reuse a debug key for distributed pilot APKs and never commit `.jks` or `keystore.properties` files to Git.

1. Generate a dedicated signing keystore in a private folder outside the repo (e.g., `E:\Keys\hk-chit-staging-release.jks`):
   ```powershell
   keytool -genkey -v -keystore E:\Keys\hk-chit-staging-release.jks `
     -alias hk-chit-staging -keyalg RSA -keysize 2048 -validity 10000
   ```
2. Back up `hk-chit-staging-release.jks` and its passwords in a password manager + encrypted offline backup (changing keys later breaks seamless in-place APK upgrades on testers' phones).
3. Create untracked `frontend/android/keystore.properties` (ignored by `.gitignore`):
   ```properties
   storeFile=E:/Keys/hk-chit-staging-release.jks
   storePassword=<your-keystore-password>
   keyAlias=hk-chit-staging
   keyPassword=<your-key-password>
   ```
   *(Alternatively pass env vars `HK_KEYSTORE_PATH`, `HK_KEYSTORE_PASSWORD`, `HK_KEY_ALIAS`, `HK_KEY_PASSWORD`.)*

---

## 3. Reproducible Signed Staging APK Build Commands
Run once your live Stage C HTTPS backend URL is verified:

```powershell
Set-Location E:\Projects\HK-Chit-Manager\frontend
$env:VITE_APP_ENV = "staging"
$env:VITE_API_BASE_URL = "https://<your-verified-staging-api>.onrender.com/api/v1"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"

npm.cmd run build:staging-apk-web
npx.cmd cap sync android
Set-Location android
.\gradlew.bat assembleRelease
```

Signed release APK output path:
`E:\Projects\HK-Chit-Manager\frontend\android\app\build\outputs\apk\release\app-release.apk`

---

## 4. Private Distribution & Safe Tester Updates

### Recommended Method: Private File Sharing (Google Drive)
- Upload the signed `app-release.apk` (renamed clearly, e.g. `hk-chit-manager-staging-v0.1.0-rc1.apk`) to a private Google Drive folder shared with **Restricted access** (exact emails of the 2–5 pilot testers).
- **Tester First-Time Install Steps on Android:**
  1. Download the `.apk` from Google Drive.
  2. Open it and tap **Settings** when Android prompts about unknown apps → enable **"Allow from this source"** for Drive/Files.
  3. Confirm installation shows **HK Chit Manager** and launch it; verify the top **`STAGING / TEST BUILD`** banner appears.
- **Updating Future Staging Builds:** Increment `versionCode` and `versionName` in `frontend/android/app/build.gradle`, sign with the **same** `hk-chit-staging-release.jks` keystore, and testers can install the new `.apk` directly over the existing app without losing app compatibility.

### Optional Alternative: Firebase App Distribution
- **Evaluation:** Free tier (`Spark`) supports inviting testers by email with release notes and in-app update prompts, **without** Docker Hub or Google Play. However, it requires creating a Firebase project, registering `in.hkchit.manager`, adding `google-services.json`, and authenticating `firebase-tools` CLI. For 2–5 trusted testers, direct restricted Google Drive sharing is simpler with zero extra vendor setup.

---

## 5. Multi-Device Pilot Test Matrix (Separate Accounts Only)

Use **distinct** synthetic accounts on different phones (never share one login across all devices):

| Device | Role | Synthetic Test Account | Company | Expected Checks |
| :--- | :--- | :--- | :--- | :--- |
| **Phone 1 (Your Device)** | Company Admin | `+919876501001` (`Admin A`) | Lakshmi Chit Funds (Test) | Approve submissions, manage schemes/members, verify receipts & cash handovers. |
| **Phone 2 (Tester 1)** | Collection Agent | `+919876501002` (`Agent A`) | Lakshmi Chit Funds (Test) | Views **only** assigned members; records provisional cash collection; blocked (`403`) from payment approval. |
| **Phone 3 (Tester 2)** | Member | `+919876501003` (`Member A1`) | Lakshmi Chit Funds (Test) | Views own dues/schemes, submits UPI proof, downloads receipt after Phone 1 approves. |
| **Phone 4 (Tester 3)** | Member | `+919876501004` (`Member A2`) | Lakshmi Chit Funds (Test) | Cannot view `Member A1` records; sees only own dues/receipts. |
| **Phone 5 (Tester 4)** | Company Admin B | `+919876502001` (`Admin B`) | Sri Sai Chit Funds (Test) | Isolated second company; sees zero records from Lakshmi Chit Funds. |

**Mandatory Device Checks:**
- Staging Test OTP banner (`STAGING TEST MODE — SMS delivery is disabled.`) appears **only** for numbers in backend `STAGING_TEST_ALLOWED_MOBILES`.
- Shared online sync: Phone 3 submits proof → Phone 1 approves immediately on cellular network → Phone 3 refreshes receipts & downloads PDF.
- Android hardware Back button navigates cleanly without exiting mid-form; offline banner triggers when Airplane Mode toggles on; killing app preserves token cleanly until explicit Logout or session expiry.
