#!/bin/zsh
# Build "Roblox Wrapped.app" and a release zip. Run from anywhere: ./scripts/build_mac.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
VERSION=$($PY -c "import wrapped; print(wrapped.__version__)")

rm -rf build dist
$PY -m PyInstaller --noconfirm --windowed \
  --name "Roblox Wrapped" \
  --icon assets/icon.icns \
  --osx-bundle-identifier com.robloxwrapped.app \
  --add-data "assets/fonts:assets/fonts" \
  --collect-data customtkinter \
  --exclude-module pytest \
  main.py

APP="dist/Roblox Wrapped.app"
PLIST="$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" "$PLIST" 2>/dev/null || /usr/libexec/PlistBuddy -c "Add :CFBundleVersion string $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :NSHumanReadableCopyright string 'Free and open source. Reads local Roblox logs only.'" "$PLIST" 2>/dev/null || true

# Ad-hoc sign so macOS treats the bundle as one consistent unit (not a paid Developer ID).
codesign --force --deep --sign - "$APP"

cd dist
ditto -c -k --keepParent "Roblox Wrapped.app" RobloxWrapped-mac.zip
shasum -a 256 RobloxWrapped-mac.zip | tee RobloxWrapped-mac.zip.sha256
echo "Built version $VERSION: dist/RobloxWrapped-mac.zip"
