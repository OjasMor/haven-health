import Foundation

/// Only the authenticated local service supplies the authorization URL. Neither
/// the sign-in URL nor the callback (which can contain a code) goes to page JS.
struct PortalReturn: Decodable, Sendable {
    let url: URL
    let redirect: URL

    func destination(associatedDomains: [String]) -> (host: String, path: String)? {
        guard let source = URLComponents(url: url, resolvingAgainstBaseURL: false),
              source.scheme == "https", source.host != nil, source.user == nil,
              source.password == nil, source.fragment == nil,
              let target = URLComponents(url: redirect, resolvingAgainstBaseURL: false),
              let host = target.host, associatedDomains.contains("webcredentials:" + host),
              target.percentEncodedPath.range(of: #"^/callback/[a-z][a-z0-9-]{1,40}$"#,
                                              options: .regularExpression) != nil,
              redirect.absoluteString == "https://" + host + target.percentEncodedPath
        else { return nil }
        let items = source.queryItems ?? []
        func matches(_ key: String, _ value: String) -> Bool {
            let fields = items.filter { $0.name == key }
            return fields.count == 1 && fields[0].value == value
        }
        guard matches("redirect_uri", redirect.absoluteString),
              matches("response_type", "code"), matches("code_challenge_method", "S256")
        else { return nil }
        return (host, target.percentEncodedPath)
    }

    // Safari can complete on an XPC queue. Do not infer main-actor isolation on
    // the framework callback. Only the UI handoff runs on the main actor.
    func completion(_ finish: @escaping @MainActor @Sendable (URL?) -> Void)
        -> @Sendable (URL?, Error?) -> Void {
        { result, error in
            let verified = error == nil ? result.flatMap { accepts($0) ? $0 : nil } : nil
            Task { @MainActor in finish(verified) }
        }
    }

    func accepts(_ result: URL) -> Bool {
        result.absoluteString.hasPrefix(redirect.absoluteString + "?") && result.fragment == nil
    }
}
