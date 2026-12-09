# BusinessOS AI — Apple App Store & Google Play Submission Checklist

This document summarizes all technical, privacy, legal, and build requirements implemented for **Apple App Store** and **Google Play Store** approval, plus how to run on a physical iOS 26+ device.

---

## 1. Running on Physical iOS 26+ Device (Fix for `mprotect failed: 13` / White Screen)

When launching in **Debug** mode (`flutter run`) on physical **iOS 26.6.1** devices with Flutter 3.27.1 (`Dart 3.6.0`), Dart JIT triggers Apple's `mprotect(PROT_EXEC)` restriction (`virtual_memory_posix.cc:428`), crashing before the first frame (showing a white screen).

**Solution:** Run on physical iOS devices in **Profile** or **Release** mode (which compiles **Dart AOT** cleanly with zero JIT `mprotect`), and pass your Mac's LAN IP (`10.128.64.24`) instead of Android emulator loopback (`10.0.2.2`):

```bash
cd mobile
flutter run --release -d 00008110-0002716A26FBA01E --dart-define=API_BASE_URL=http://10.128.64.24:8000
# or for DevTools/testing:
flutter run --profile -d 00008110-0002716A26FBA01E --dart-define=API_BASE_URL=http://10.128.64.24:8000
```

For full App Store builds, pass your production HTTPS domain:
```bash
flutter build ipa --release --dart-define=API_BASE_URL=https://api.yourdomain.com
flutter build appbundle --release --dart-define=API_BASE_URL=https://api.yourdomain.com
```

---

## 2. Apple App Store Requirements Implemented

| Requirement | Implementation |
|---|---|
| **In-App Account Deletion (Guideline 5.1.1(v))** | `POST /v1/auth/delete-account` + **Profile & Settings -> Delete account permanently** with password verification & token revocation |
| **Apple Privacy Manifest (Spring 2024 Mandatory)** | `mobile/ios/Runner/PrivacyInfo.xcprivacy` (registered in `project.pbxproj`): `NSPrivacyTracking=false`, collected data types (`Name`, `EmailAddress`, `PhoneNumber`, `UserID`, `AudioData`), `NSPrivacyAccessedAPICategoryUserDefaults` (`CA92.1`) |
| **Usage Descriptions (`Info.plist`)** | `NSMicrophoneUsageDescription`, `NSSpeechRecognitionUsageDescription`, `NSLocalNetworkUsageDescription` |
| **Export Compliance (`Info.plist`)** | `ITSAppUsesNonExemptEncryption = false` |
| **Native iOS Voice & TTS (`AppDelegate.swift`)** | `MethodChannel("businessos/voice")` backed by `SFSpeechRecognizer` / `AVAudioEngine` + `AVSpeechSynthesizer` |
| **Privacy Policy, Terms & Onboarding Consent** | Accessible before login (`/legal`), in **Create Account**, inside **Profile & Settings**, and at `GET /privacy`, `GET /terms`, `GET /account-deletion` |
| **AI Safety & Human Review Disclosure** | Drafts never auto-commit; users can **Flag** AI replies (`POST /v1/ai/messages/{id}/flag`) |

---

## 3. Google Play Store Requirements Implemented

| Requirement | Implementation |
|---|---|
| **Target API Level** | `compileSdk >= 35`, `targetSdk >= 35`, `minSdk >= 24` in `mobile/android/app/build.gradle` |
| **HTTPS / Network Security (`network_security_config.xml`)** | Cleartext traffic disabled globally in Release; `10.0.2.2` / `localhost` allowed only in local debug/loopback config |
| **Backup & Token Protection** | `android:allowBackup="false"`, `android:fullBackupContent="false"`, tokens stored in Android Keystore via `flutter_secure_storage` |
| **R8 Code Shrinking & Release Signing** | `minifyEnabled true`, `shrinkResources true`, `proguard-rules.pro`, `mobile/android/key.properties.example` |
| **Runtime Microphone Pre-Permission Disclosure** | Friendly dialog explains microphone usage before invoking Android OS permission prompt; `RECORD_AUDIO` never requested on startup |
| **In-App & Web Account Deletion Policy** | In-app delete + public `/account-deletion` URL |

---

## 4. Store Console Metadata Still Needed From Product Owner Before Submitting

1. **Signing & Accounts:**
   - Apple Developer Team selected in `ios/Runner.xcworkspace` Signing & Capabilities.
   - Android upload keystore (`key.properties`) generated locally (never committed to git).
2. **Production Backend Deployment:**
   - HTTPS domain (e.g. `https://api.yourcompany.com`) with `DEV_OTP_ECHO=false`, `APP_ENV=production`, and a strong random `SECRET_KEY`.
3. **Store Listing Assets:**
   - Custom BusinessOS AI app icon (`1024x1024`), phone/tablet screenshots, support email, and a Demo Reviewer Account for Apple/Google App Review testers.
