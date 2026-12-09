// window.webkit.messageHandlers.haven: the page's way to reach native features (design §13 L7).
// Every call returns a promise. Calls are accepted only from the main frame of the local server.

import AppKit
import LocalAuthentication
import WebKit

@MainActor
final class Bridge: NSObject, WKScriptMessageHandlerWithReply {
    private weak var controller: AppController?

    init(controller: AppController) {
        self.controller = controller
    }

    func userContentController(_ userContentController: WKUserContentController,
                               didReceive message: WKScriptMessage,
                               replyHandler: @escaping @MainActor @Sendable (Any?, String?) -> Void) {
        guard let controller, let origin = controller.ready?.origin else {
            replyHandler(nil, "Haven isn’t ready yet.")
            return
        }
        let frame = message.frameInfo
        let sec = frame.securityOrigin
        guard frame.isMainFrame, sec.protocol == "http", sec.host == origin.host, sec.port == origin.port else {
            controller.noteRefused("bridge call from another origin")
            replyHandler(nil, "Not allowed.")
            return
        }
        guard let body = message.body as? [String: Any], let type = body["type"] as? String else {
            replyHandler(nil, "A request needs a type.")
            return
        }
        switch type {
        case "openFiles":
            openFiles(controller, memberId: Self.memberId(body), reply: replyHandler)
        case "print":
            printPage(controller, origin: origin, url: body["url"] as? String, reply: replyHandler)
        case "authenticate":
            let reason = cleanReason(body["reason"] as? String, fallback: "unlock this profile")
            Task { @MainActor in replyHandler(await Self.authenticate(reason: reason), nil) }
        case "resetPasscode":
            resetPasscode(controller, body: body, reply: replyHandler)
        case "takeOpenedFiles":
            replyHandler(["paths": controller.takeOpenedFiles()], nil)
        case "revealInFinder":
            replyHandler(revealInFinder(body["path"] as? String), nil)
        case "openExternal":
            let raw = body["url"] as? String ?? ""
            if let url = ExternalLinks.check(raw) {
                controller.openExternally(url)
                replyHandler(true, nil)
            } else {
                controller.noteRefused("openExternal: " + redact(raw, secrets: []))
                replyHandler(false, nil)
            }
        case let t where t.hasPrefix("debug") && AppEnvironment.debugBridge:
            controller.debugCall(t, body: body) { replyHandler($0, nil) }
        default:
            replyHandler(nil, "Unknown request.")
        }
    }

    // MARK: - Calls

    /// `member_id` (as the web sends it) or `memberId`.
    private static func memberId(_ body: [String: Any]) -> String? {
        (body["member_id"] as? String) ?? (body["memberId"] as? String)
    }

    /// Native open panel; the shell hands the chosen paths to the importers itself
    /// (POST /api/imports/path, with the member if the page gave one). Resolves
    /// `{paths, imported, refused: [{path, message}]}`, the message in the server's words;
    /// progress reaches the page through the imports event stream.
    private func openFiles(_ controller: AppController, memberId: String?,
                           reply: @escaping @MainActor @Sendable (Any?, String?) -> Void) {
        if let memberId, !isPlausibleId(memberId) { reply(nil, "That profile isn’t known."); return }
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.prompt = "Add"
        panel.message = "Choose the files or folders to add to \(Brand.appName)."
        controller.runPanel(panel) { urls in
            let paths = (urls ?? []).map(\.path)
            guard !paths.isEmpty, let ready = controller.ready else {
                reply(["paths": paths, "imported": 0, "refused": [] as [Any]], nil)
                return
            }
            Task { @MainActor in
                let r = await NonceClient.importPaths(paths, memberId: memberId, origin: ready.origin, token: ready.token)
                reply(["paths": paths, "imported": r.accepted,
                       "refused": r.refused.map { ["path": $0.path, "message": $0.message] }], nil)
            }
        }
    }

    private func printPage(_ controller: AppController, origin: ServerOrigin, url raw: String?,
                           reply: @escaping @MainActor @Sendable (Any?, String?) -> Void) {
        guard let raw, !raw.isEmpty else {
            controller.printer.print(webView: controller.webView, window: controller.window) { reply($0, nil) }
            return
        }
        guard let url = origin.resolveSameOrigin(raw) else {
            controller.noteRefused("print: " + redact(raw, secrets: []))
            reply(false, nil)
            return
        }
        controller.printer.print(url: url, dataStore: controller.dataStore, window: controller.window) { reply($0, nil) }
    }

    /// Touch ID, or the Mac password when Touch ID isn't available.
    static func authenticate(reason: String) async -> Bool {
        let context = LAContext()
        context.localizedCancelTitle = "Cancel"
        var error: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthentication, error: &error) else { return false }
        do {
            return try await context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: reason)
        } catch {
            return false
        }
    }

    /// Forgotten profile passcode: prove it's the Mac's owner, then the shell removes the
    /// passcode itself with a one-time nonce (the launch secret and the nonce never reach the
    /// page). Resolves true when the passcode is gone.
    private func resetPasscode(_ controller: AppController, body: [String: Any],
                               reply: @escaping @MainActor @Sendable (Any?, String?) -> Void) {
        guard let memberId = Self.memberId(body), isPlausibleId(memberId),
              let ready = controller.ready else {
            reply(nil, "That profile isn’t known.")
            return
        }
        let reason = cleanReason(body["reason"] as? String, fallback: "remove the passcode on this profile")
        let secret = controller.shellSecret
        Task { @MainActor in
            guard await Self.authenticate(reason: reason) else { reply(false, nil); return }
            let ok = await NonceClient.resetPasscode(origin: ready.origin, token: ready.token,
                                                     shellSecret: secret, memberId: memberId)
            reply(ok, nil)
        }
    }

    private func revealInFinder(_ raw: String?) -> Bool {
        guard let raw, raw.hasPrefix("/"), raw.count < 4096 else { return false }
        let url = URL(fileURLWithPath: raw).standardizedFileURL
        guard FileManager.default.fileExists(atPath: url.path) else { return false }
        controller?.revealed.append(url.path)
        if SelfTest.current == nil { NSWorkspace.shared.activateFileViewerSelecting([url]) }
        return true
    }
}
