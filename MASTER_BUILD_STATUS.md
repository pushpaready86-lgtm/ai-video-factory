# AI Video Factory — M1 + M2 + M3 Master Project

## Included source

This master project is based on the uploaded Milestone 3 archive. It contains the complete M1 Style Studio, M2 backend, and M3 Android application source plus GitHub Actions workflows.

## Verification performed in this environment

- M1 file coverage: all 15 files from the M1 archive are present in M3.
- M2 file coverage: all 32 files from the M2 archive are present in M3.
- Backend test suite: **54 tests passed, 0 failed, 0 skipped** when run here with the real installed FastAPI dependencies.
- Android project source: present under `android/`.
- Android CI workflow: present at `.github/workflows/android-debug.yml`.

## Not yet verified

The Android APK has **not** been compiled or installed. This environment has Java 21 but no Android SDK and no installed Gradle executable, so a real Android build cannot be claimed here. The GitHub Actions workflow is configured to install Java 17, Android SDK 35, and Gradle 8.10.2, then run unit tests and assemble the debug APK.

## Build the first APK

1. Create a new GitHub repository.
2. Upload the *contents* of this project folder to the repository root (the `.github` directory must remain at the root).
3. Open **Actions** and run the `android-debug` workflow.
4. If it succeeds, download the `ai-video-factory-debug-apk` artifact.
5. If it fails, download the `android-build-reports` artifact and inspect the first Kotlin/Gradle error.

## Important feature limitations

M2 currently has the provider scaffolding and Agent 1, but video creation and publishing handlers are not implemented. M3 marks missing UI features honestly. Do not treat scheduled publishing or end-to-end AI video generation as operational yet; those are later milestones.
