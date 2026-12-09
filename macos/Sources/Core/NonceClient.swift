// Requests the shell makes to the server itself, with the per-launch token:
//  - importing files chosen in the open panel or opened with Haven (POST /api/imports/path);
//  - the passcode reset (design §13 L5, D28/D29/D51). After Touch ID or the Mac password, the
//    shell gets a one-time nonce (only the shell can: the request carries the launch secret)
//    and removes the passcode with it. Neither the secret nor the nonce reaches page JS.

import Foundation

public enum NonceClient {
    public static let shellHeader = "X-Haven-Shell"
    public static let tokenHeader = "X-Haven-Token"

    private static func request(_ method: String, _ path: String, origin: ServerOrigin, token: String,
                                json: [String: Any]?) -> URLRequest? {
        guard let url = URL(string: path, relativeTo: origin.baseURL)?.absoluteURL, origin.contains(url) else {
            return nil
        }
        var req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalAndRemoteCacheData, timeoutInterval: 30)
        req.httpMethod = method
        req.setValue(token, forHTTPHeaderField: tokenHeader)
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if let json {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try? JSONSerialization.data(withJSONObject: json)
        }
        return req
    }

    public static func request(origin: ServerOrigin, token: String, shellSecret: String, memberId: String) -> URLRequest? {
        guard isPlausibleId(memberId),
              var req = request("POST", "api/members/\(memberId)/lock/reset-nonce", origin: origin, token: token, json: [:])
        else { return nil }
        req.setValue(shellSecret, forHTTPHeaderField: shellHeader)
        return req
    }

    public static func removeLockRequest(origin: ServerOrigin, token: String, memberId: String, nonce: String) -> URLRequest? {
        guard isPlausibleId(memberId) else { return nil }
        return request("DELETE", "api/members/\(memberId)/lock", origin: origin, token: token,
                       json: ["reset_nonce": nonce])
    }

    public static func importPathRequest(origin: ServerOrigin, token: String, path: String, memberId: String?) -> URLRequest? {
        guard path.hasPrefix("/") else { return nil }
        var body: [String: Any] = ["path": path]
        if let memberId {
            guard isPlausibleId(memberId) else { return nil }
            body["member_id"] = memberId
        }
        return request("POST", "api/imports/path", origin: origin, token: token, json: body)
    }

    /// Accepts `{"nonce": "..."}` or `{"reset_nonce": "..."}`.
    public static func parse(_ data: Data) -> String? {
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        let value = (obj["nonce"] ?? obj["reset_nonce"]) as? String
        guard let value, !value.isEmpty, value.count < 512 else { return nil }
        return value
    }

    /// Status and body, or nil if the server could not be reached.
    public static func send(_ req: URLRequest) async -> (Int, Data)? {
        let session = URLSession(configuration: .ephemeral)
        defer { session.finishTasksAndInvalidate() }
        guard let (data, response) = try? await session.data(for: req),
              let http = response as? HTTPURLResponse else { return nil }
        return (http.statusCode, data)
    }

    /// nil on any failure.
    public static func fetch(origin: ServerOrigin, token: String, shellSecret: String, memberId: String) async -> String? {
        guard let req = request(origin: origin, token: token, shellSecret: shellSecret, memberId: memberId),
              let (status, data) = await send(req), (200..<300).contains(status) else { return nil }
        return parse(data)
    }

    /// The whole reset after authentication: nonce, then DELETE the lock with it.
    public static func resetPasscode(origin: ServerOrigin, token: String, shellSecret: String, memberId: String) async -> Bool {
        guard let nonce = await fetch(origin: origin, token: token, shellSecret: shellSecret, memberId: memberId),
              let req = removeLockRequest(origin: origin, token: token, memberId: memberId, nonce: nonce),
              let (status, _) = await send(req) else { return false }
        return (200..<300).contains(status)
    }

    /// The server's plain-words reason from `{"error": {"message": ...}}`.
    public static func errorMessage(_ data: Data) -> String? {
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let err = obj["error"] as? [String: Any] else { return nil }
        return err["message"] as? String
    }

    /// Hand each path to the importers. Returns how many the server accepted, and for each
    /// one it refused, the server's reason (shown to the person as is).
    public static func importPaths(_ paths: [String], memberId: String?, origin: ServerOrigin,
                                   token: String) async -> (accepted: Int, refused: [(path: String, message: String)]) {
        var accepted = 0
        var refused: [(path: String, message: String)] = []
        for path in paths {
            guard let req = importPathRequest(origin: origin, token: token, path: path, memberId: memberId) else {
                refused.append((path, "Haven can’t add this file."))
                continue
            }
            guard let (status, data) = await send(req) else {
                refused.append((path, "Haven isn’t answering. Please try again."))
                continue
            }
            if (200..<300).contains(status) {
                accepted += 1
            } else {
                refused.append((path, errorMessage(data) ?? "Haven couldn’t add this file."))
            }
        }
        return (accepted, refused)
    }
}
