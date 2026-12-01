# Build the Android debug APK with GitHub Actions

The project already contains `.github/workflows/android-debug.yml`.

1. Create a new GitHub repository named `ai-video-factory`.
2. Extract this ZIP and upload the contents of `ai-video-factory/` to the repository root.
3. Confirm that `.github/workflows/android-debug.yml` exists in the repository (enable viewing hidden files if needed).
4. Open the repository's **Actions** tab.
5. Select **android-debug** and choose **Run workflow** (or push a commit to trigger it).
6. After the run succeeds, open the run and download **ai-video-factory-debug-apk** under Artifacts.
7. Extract the artifact; it contains `app-debug.apk` and its SHA-256 checksum.

If the workflow fails, download **android-build-reports** and share the first actual error from the failed Gradle step. Do not share API keys, keystore passwords, or other secrets.
