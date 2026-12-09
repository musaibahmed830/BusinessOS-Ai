#!/usr/bin/env bash
# Bootstrap the BusinessOS AI mobile workspace (SRS §8.1: Flutter + Dart).
# Flutter SDK must be installed locally — this creates the platform folders
# that Flutter requires (android/, ios/) and generates the Runner files.
#
# Usage: ./setup_mobile.sh [flutter_bin]
set -euo pipefail

FLUTTER_BIN="${1:-flutter}"

if ! command -v "$FLUTTER_BIN" >/dev/null 2>&1; then
  echo "ERROR: Flutter not found on PATH (looked for '$FLUTTER_BIN')."
  echo "Install Flutter: https://docs.flutter.dev/get-started/install"
  exit 1
fi

cd "$(dirname "$0")"

"$FLUTTER_BIN" pub get

# Generate the android/ios/web platform shells inside the existing project
# (keeps lib/, pubspec.yaml, analysis_options.yaml we authored).
if [ ! -d android ]; then
  "$FLUTTER_BIN" create --platforms=android,ios --org com.businessos --project-name businessos_ai .
fi

echo
echo "BusinessOS AI mobile workspace ready."
echo "  flutter run    — run on a connected device/emulator"
echo "  flutter test   — run widget tests"
echo "  flutter analyze — static analysis"
