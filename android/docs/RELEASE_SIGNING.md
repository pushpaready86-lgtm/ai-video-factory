# Release signing with your own keystore

The debug APK (built automatically) is signed with a throwaway debug key and is fine for installing on your own phone.
For a release APK you need your own keystore. **If you lose it you can never update an installed release build; keep a backup.**

## 1. Create the keystore (once, on a computer or in Ubuntu)
    keytool -genkeypair -v -keystore release.jks -alias avf -keyalg RSA -keysize 2048 -validity 10000
Choose strong passwords and write them down somewhere safe. Never commit `release.jks` or any password (`.gitignore` already blocks them).

## 2A. Build on GitHub (recommended)
In the repository: Settings > Secrets and variables > Actions > New repository secret. Add:
- `ANDROID_KEYSTORE_B64`: output of `base64 -w0 release.jks`
- `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` (avf), `ANDROID_KEY_PASSWORD`
Then Actions > android-release > Run workflow. The signed APK and its SHA-256 appear as an artifact.

## 2B. Build locally
Create `android/keystore.properties` (git-ignored):
    storeFile=../release.jks
    storePassword=...
    keyAlias=avf
    keyPassword=...
Put `release.jks` in `android/`, then run `gradle -p android assembleRelease`.

Future updates must be signed with the same keystore and have a higher `versionCode` in `app/build.gradle.kts`.
The release workflow has not been run yet.
