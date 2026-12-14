import AppKit
import AuthenticationServices
import Security

/// Own the system authentication window for just one pending portal sign-in.
@MainActor
final class PortalSession: NSObject, ASWebAuthenticationPresentationContextProviding {
    private var session: ASWebAuthenticationSession?
    private var timeout: Task<Void, Never>?
    private weak var window: NSWindow?
    private var active: String?
    private var onEnd: ((String, URL?) -> Void)?

    static var domains: [String] {
        guard #available(macOS 14.4, *), let task = SecTaskCreateFromSelf(nil),
              let domains = SecTaskCopyValueForEntitlement(
                task, "com.apple.developer.associated-domains" as CFString, nil) as? [String]
        else { return [] }
        return domains.filter { $0.hasPrefix("webcredentials:") }
    }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        window ?? ASPresentationAnchor()
    }

    func cancel(_ nonce: String? = nil) {
        guard let active, nonce == nil || nonce == active else { return }
        finish(active, action: "cancel", callback: nil)
    }

    private func finish(_ nonce: String, action: String, callback: URL?) {
        guard active == nonce else { return }
        active = nil
        timeout?.cancel()
        timeout = nil
        let current = session
        session = nil
        if action == "cancel" { current?.cancel() }
        let end = onEnd
        onEnd = nil
        end?(action, callback)
    }

    func launch(nonce: String, ready: ReadyInfo, secret: String, window: NSWindow) async -> Bool {
        guard #available(macOS 14.4, *), !Self.domains.isEmpty, active == nil,
              let request = NonceClient.portal("launch", nonce: nonce, ready: ready, shellSecret: secret)
        else { return false }

        active = nonce
        onEnd = { action, callback in
            Task {
                if let request = NonceClient.portal(action, nonce: nonce, ready: ready,
                                                    shellSecret: secret, callback: callback),
                   let (status, _) = await NonceClient.send(request), status == 200 { return }
                if action == "complete",
                   let closed = NonceClient.portal("closed", nonce: nonce, ready: ready, shellSecret: secret) {
                    _ = await NonceClient.send(closed)
                }
            }
        }
        guard let (code, body) = await NonceClient.send(request), code == 200, active == nonce,
              let signIn = try? JSONDecoder().decode(PortalReturn.self, from: body),
              let target = signIn.destination(associatedDomains: Self.domains) else {
            cancel(nonce)
            return false
        }
        self.window = window
        let auth = ASWebAuthenticationSession(url: signIn.url,
            callback: .https(host: target.host, path: target.path),
            completionHandler: signIn.completion { [weak self] callback in
                self?.finish(nonce, action: callback == nil ? "closed" : "complete", callback: callback)
            })
        auth.presentationContextProvider = self
        auth.prefersEphemeralWebBrowserSession = true
        session = auth
        guard auth.start() else {
            cancel(nonce)
            return false
        }
        timeout = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(300)) } catch { return }
            self?.cancel(nonce)
        }
        return true
    }
}
