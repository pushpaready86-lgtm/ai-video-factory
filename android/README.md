# AI Video Factory: Android app (Milestone 3)

Kotlin, Jetpack Compose, Material 3. Talks to the backend in `../backend`. Min Android 8 (API 26), targets Android 15.

**Status: written but not yet compiled by anyone.** The sandbox that wrote it had no Kotlin compiler or Android SDK.
The first real compile is the GitHub Actions run (`.github/workflows/android-debug.yml`). Expect it may need a fix round.

## Get the APK (GitHub Actions)
1. Push this repository to GitHub (the `.github` folder must be at the repository root).
2. Open the repository > Actions > android-debug > latest run. If it is green, open Artifacts and download `ai-video-factory-debug-apk`.
3. Unzip it. It contains `app-debug.apk` and `app-debug.apk.sha256`. Compare the checksum (`sha256sum app-debug.apk`).
4. Copy the APK to the phone, open it, and allow "Install unknown apps" for the app you opened it from.
If the run is red, open the failed step, copy the first lines of the error (or download `android-build-reports`) and send them to me.

## What the app does today
- Splash, intro, backend connection (address + API key, tested before saving; key encrypted with the Android Keystore).
- Dashboard with real backend numbers, honest agent status.
- Trend explorer, Video Style Studio (18 styles, details, format and language), script generator with cancel, script library and editor.
- Jobs and logs (cancel, retry, pause or resume the queue), publishing calendar (read only), API settings (read only), storage, theme.

## What it does not do yet
Video creation, voice, editing, preview, social accounts, publishing history (screens explain what is missing), character editing,
notifications, entering AI keys in the app (they live in the backend `.env`), light/dark follow of status bar icons.
Scripts are stored on the backend, not in a phone database.

## Connection rules
HTTPS is required for every address except `localhost` / `127.0.0.1` (a backend on this phone). This is enforced in the app and by the Android network security config.

## Tests
`gradle -p android testDebugUnitTest` runs JVM tests for URL rules, JSON parsing and the backend client (against a local mock server).
There are no UI or on-device tests yet. No Gradle wrapper is committed; CI installs Gradle 8.10.2. In Android Studio use "Open" and let it sync.
