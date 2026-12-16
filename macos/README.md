# Haven for Mac: the native shell

A small AppKit app with one WKWebView. It starts the local server (`haven serve`) as a
child, shows the interface the server serves, and adds what a web page can't: native
window and menus, file panels, printing, Touch ID, and opening files from Finder.

## Build

```sh
macos/build.sh [--out DIR] [--launcher PATH] [--debug]   # Haven.app, ad-hoc signed
macos/make-fallback-app.sh [--out DIR] [--launcher PATH] # browser edition, no Swift needed
```

You need only the Command Line Tools (`swiftc`, `codesign`, `iconutil`, `plutil`), with no
Xcode project. `--server` is the same as `--launcher`. The older `--app-src` and `--uv` flags
are accepted and ignored. The launcher is written to
`Haven.app/Contents/Resources/haven.conf` (`launcher=/abs/path`) before signing; if you edit
that file afterwards the signature breaks, so rebuild instead.

## Signed provider development build

For [HTTPS portal testing](../docs/provider-access.md) use Xcode with the macOS 26 SDK, XcodeGen, Python 3 and a development team authorized to provision `org.haven.mac` with Associated Domains. Sign in to the team in Xcode. Register the test Mac with that team [in Apple Developer](https://developer.apple.com/help/account/devices/register-a-single-device/) before requesting the profile. The build script does not register hardware. From the repo root, set `DEVELOPMENT_TEAM` to the team ID and run `macos/build-portal.sh --provision`. The flag allows Xcode to update signing resources. Omit it for an existing profile. The generated Xcode project and signed app stay local.

The script verifies the signature, embedded profile presence, signed domain entitlement and identifier against the association file. Test with an isolated server and fictional patient before any rollout. Keep development copies outside the source installer's destination. For distribution outside the App Store, use a separate signed and notarized build with a [Developer ID profile](https://developer.apple.com/help/account/certificates/create-developer-id-certificates/).

## Updating a Developer ID build

The notarized Mac bundle contains the shell and document reader. It starts the local service from `~/Library/Application Support/Haven/bin/haven`. A matching runtime supplies the service and web interface. Keep a backup of the vault and quit Haven before updating.

From a matching source checkout that includes this option, run `bash install.sh --runtime-only --no-models`. This leaves all app bundles untouched. Open the signed app after setup. Update the app itself with a newer verified bundle when one is available.

The ordinary installer also preserves a matching Haven Developer ID signature at its destination. Other builds, including Apple Development test builds, still follow the source installation path. Check for duplicate copies if macOS opens a different build. A valid signature alone does not enable a live health system.

### Duplicate copies of Haven

If sign-in closes before the browser opens, check the last lines of the signed build output. The source installer and the signed development build share `org.haven.mac`. When macOS prefers the local copy without Associated Domains, it can skip registering the callback host even if you open the signed app by its full path.

Quit Haven and rerun `macos/build-portal.sh` with your development team set. Each run increments the local development build number so Xcode registers a fresh product. The release version stays the same. If the script still reports another copy, check that path before testing. A separate Mac with only the signed build also avoids this conflict. Leave the vault in place.

To inspect the Mac’s cached association, run `sudo swcutil show | grep -B 2 -A 6 'haven-health-connect.vercel.app'` in Terminal. Check for the expected team and app ID, the `webcredentials` service and site approval. A matching website file alone does not confirm registration on the Mac. Verify the complete return using an Epic test patient.

## How the app starts its server

1. `HAVEN_DEV_SERVER_CMD`, run by `/bin/sh -c` (development and tests). In this repo use
   `--all-extras`, for example
   `cd ~/Desktop/haven/server && exec uv run --all-extras haven serve`.
2. Otherwise the installer's launcher: `launcher=` in `haven.conf`, else
   `~/Library/Application Support/Haven/bin/haven`. The app runs
   `<launcher> serve --parent-pid <app pid>`; the launcher sets `HAVEN_HOME` and uses the
   installed environment. There is no uv and no network at launch.

`Contents/Helpers/haven-docread` (source `Sources/DocRead/`, from specialists) reads a page's
tables, paragraphs and lists with Apple Vision's RecognizeDocumentsRequest, which needs macOS 26
and exits 3 on older systems. The app passes its path to the server as `HAVEN_DOCREAD`; an
explicit `HAVEN_DOCREAD` in the environment wins. `macos/build-docread.sh OUTFILE` builds it
alone, for installs without the app. It needs the macOS 26 SDK to compile; where that is missing,
`build.sh` warns and builds the app without it. Lookup order for the server: `HAVEN_DOCREAD`
(set by the app, by the installer's launcher, or by tests), then
`$HAVEN_HOME/bin/haven-docread`, then none (the plain Vision reader). It makes no network calls:
`selftest.sh` reads a page with all network denied by `sandbox-exec` and checks it links no
network symbols.

The server runs in its own process group under a small `/bin/sh` watchdog, which holds a pipe
from the app. Quit sends SIGTERM to the group, then SIGKILL after 6 s. If the app crashes,
even with SIGKILL, the pipe closes and the watchdog stops the group. `--parent-pid` is a
second guard. The per-launch shell secret reaches the server in `HAVEN_SHELL_SECRET` (D29).
The token and the secret are never logged, and "Copy Details" hides both.

## The page bridge

`window.webkit.messageHandlers.haven.postMessage({type, ...})` returns a promise. Calls are
accepted only from the main frame on the server's origin.

| type | arguments | resolves |
|---|---|---|
| `openFiles` | `member_id?` | `{paths, imported}`. The shell sends each chosen file or folder to `POST /api/imports/path` itself; progress arrives on the imports event stream |
| `print` | `url?` (same origin, relative or absolute, e.g. `/api/visits/ID/brief.html`) | `true` / `false` |
| `authenticate` | `reason` ("reset the passcode for Mom's profile") | `true` / `false` |
| `resetPasscode` | `member_id`, `reason?` | `true` when the passcode is gone. After Touch ID or the password, the shell gets the one-time nonce (with the launch secret) and sends `DELETE /api/members/{id}/lock {reset_nonce}` itself; neither the secret nor the nonce reaches the page |
| `revealInFinder` | `path` (absolute, must exist) | `true` / `false` |
| `openExternal` | `url`: https only. Exact pages (licences, the repository) or any page on `medlineplus.gov` and `dailymed.nlm.nih.gov` (exact hosts). List in `Sources/Core/Policy.swift` | `true` / `false` (refused) |
| `takeOpenedFiles` | | `{paths}`, then the queue is cleared |

`memberId` is accepted as well as `member_id`.


Files opened with Haven wait in a queue for the page. That covers Open With, a drop on the
Dock icon, any drop on the window that contains a folder (taken natively even over the
page's drop zone, since a folder arrives in the page as an unusable File), and a `file:`
navigation. The shell fires the cancelable `haven:files-waiting` on `window`. If the page
doesn't call `preventDefault()`, the shell opens `#/add` itself. The page calls
`takeOpenedFiles` (on mount of Add a record and on the event) and imports the paths with
`POST /api/imports/path` for the person it chooses. Drops of plain files reach the
page's HTML drop zone as usual.

`haven:command` is a cancelable `window` event. `detail.command` is `settings` (⌘,),
`add-record` (⌘N: opens the add menu) or `ask` (⌘K). If the page doesn't call
`preventDefault()`, the shell sets `location.hash` to `#/settings`, `#/add` or `#/ask`.

At document start the shell defines `window.havenShell = {version, platform: "macos"}` and
sets `<html data-shell="macos">`, plus `data-fullscreen="true"` in full screen. The top 28 px
of the window is a native drag strip that sits over the page, so put nothing clickable there.
The traffic lights sit over the top-left of the sidebar.

## Rules the shell enforces

- The web view loads only `http://127.0.0.1:<port>` of its own server. It refuses other
  hosts and ports, `data:`, `javascript:` and `file:`, and opens no new windows. Links on the
  allow-list open in the browser.
- No disk cache and no persistent web storage (a non-persistent data store). Safe Browsing
  look-ups are off. Context-menu items that search the web, translate, share or open
  windows are removed (all items stay in debug builds).
- App Transport Security stays strict, with `NSAllowsLocalNetworking` only. The app is not
  sandboxed.
- Downloads, such as the vault export, always go through a save panel.
- Document types (PDF, images, zip, XML, JSON, DICOM, folders) are declared with rank
  Alternate, so Haven never becomes the default app for them.

## Tests

```sh
macos/tests/run-tests.sh   # unit tests of the pure rules + nonce request against the stub
macos/tests/selftest.sh    # the real app against tests/stub_server.py: bridge, navigation,
                           # print to PDF, download, quit, crash, single instance
macos/tests/tour.sh DIR    # pictures of every main screen, light and dark, on a demo vault
macos/tests/flows.sh DIR   # every bridge flow the interface uses, in the real app (see the script)
```

`HAVEN_DEBUG=1` turns on the web inspector, Reload and the full context menu; a
`--debug` build shows Reload only. The self-test hooks
(`HAVEN_SELFTEST_*`, `HAVEN_PRINT_TO_PDF`, and `HAVEN_SNAPSHOT_DIR` with SIGUSR1 or the
`debug*` bridge calls: snapshot, command, key, resize, appearance, gesture click, drop, note)
work only when `HAVEN_DEBUG=1` is set. In the self-test, open panels answer with
`HAVEN_SELFTEST_PICK`, and outside links and Show in Finder are recorded, not opened. Debug
builds use the bundle id `org.haven.mac.debug`, so they never collide with an installed Haven.

## Icon

`icon/make-icon.sh` draws `Haven.icns` with CoreGraphics from `icon/make-icon.swift`: a
forest tile with an ivory Fraunces "h" and a clay full stop, echoing the `haven.` wordmark.
The output is committed, so builds and the fallback app need no rendering step.
