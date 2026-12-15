#!/bin/bash
# Signed development builds only. Changing the Apple account requires --provision.
set -euo pipefail
cd "$(dirname "$0")"
: "${DEVELOPMENT_TEAM:?Specify the Apple development team matching the hosted association file}"
args=()
case "${1:-}" in
  --provision) args+=(-allowProvisioningUpdates) ;;
  "") ;;
  *) echo "Usage: DEVELOPMENT_TEAM=... macos/build-portal.sh [--provision]" >&2; exit 2 ;;
esac

mkdir -p build
app="$PWD/build/Portal/Build/Products/Release/Haven.app"
version="$(cut -d'"' -f2 < <(grep '^__version__' ../server/haven/__init__.py))"
./info-plist.sh Haven org.haven.mac "$version" 14.0 > build/Portal-Info.plist
# Give Xcode a new signed product to register, even when rebuilding the same
# release. Otherwise Launch Services can keep selecting an ad-hoc install with
# the same bundle ID and swcd never requests the callback domain.
previous="$(plutil -extract CFBundleVersion raw "$app/Contents/Info.plist" 2>/dev/null || true)"
if [[ ! "$previous" =~ ^[1-9][0-9]{0,3}$ ]]; then previous=0; fi
plutil -replace CFBundleVersion -string "$((previous + 1))" build/Portal-Info.plist
xcodegen generate --spec portal.yml
xcodebuild -project HavenPortal.xcodeproj -scheme Haven -configuration Release \
  -destination 'platform=macOS' -derivedDataPath build/Portal \
  DEVELOPMENT_TEAM="$DEVELOPMENT_TEAM" CODE_SIGN_IDENTITY="Apple Development" \
  ${args[@]+"${args[@]}"} build

codesign --verify --strict --deep "$app"
test -f "$app/Contents/embedded.provisionprofile"
codesign -d --entitlements - --xml "$app" > build/Portal-signed.plist
python3 - <<'PY'
import json, plistlib
from pathlib import Path
def plist(path):
    return plistlib.loads(Path(path).read_bytes())
ent = plist('build/Portal-signed.plist')
domain_key = 'com.apple.developer.associated-domains'
aasa = Path('../deploy/epic-return/.well-known/apple-app-site-association')
if (ent.get('com.apple.application-identifier') not in json.loads(aasa.read_text())['webcredentials']['apps']
        or ent.get(domain_key) != plist('Portal.entitlements')[domain_key]):
    raise SystemExit("The signed app does not match the domain association.")
PY
# A valid signature alone doesn't establish which copy macOS will use.
selected="$(/usr/bin/swift -e 'import AppKit
  print(NSWorkspace.shared.urlForApplication(withBundleIdentifier: "org.haven.mac")?.path ?? "")')"
if [[ -z "$selected" || ! "$selected" -ef "$app" ]]; then
  echo "macOS selected ${selected:-no app} for org.haven.mac. HTTPS sign-in may fail." >&2
  echo "See Duplicate copies of Haven in macos/README.md before testing." >&2
fi
echo "$app"
