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
version="$(cut -d'"' -f2 < <(grep '^__version__' ../server/haven/__init__.py))"
./info-plist.sh Haven org.haven.mac "$version" 14.0 > build/Portal-Info.plist
xcodegen generate --spec portal.yml
xcodebuild -project HavenPortal.xcodeproj -scheme Haven -configuration Release \
  -destination 'platform=macOS' -derivedDataPath build/Portal \
  DEVELOPMENT_TEAM="$DEVELOPMENT_TEAM" CODE_SIGN_IDENTITY="Apple Development" \
  ${args[@]+"${args[@]}"} build

app="$PWD/build/Portal/Build/Products/Release/Haven.app"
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
echo "$app"
