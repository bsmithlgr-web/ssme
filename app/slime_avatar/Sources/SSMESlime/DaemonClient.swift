import AppKit
import Foundation

@MainActor
public final class DaemonClient {
    public let baseURL: URL
    public let webSocketURL: URL

    private weak var stateModel: SlimeStateModel?
    private let session: URLSession
    private let liveSession: URLSession
    private var webSocketTask: URLSessionWebSocketTask?
    private var receiveTask: Task<Void, Never>?
    private var reconnectTask: Task<Void, Never>?
    private var pingTask: Task<Void, Never>?
    private var isStopped: Bool = false
    public var onLiveView: ((LiveViewPayload) -> Void)?
    public var onDraw: ((DrawPayload) -> Void)?
    private lazy var hand = AppHand()

    func rehearse(orders list: URL) {
        guard let raw = try? Data(contentsOf: list), let orders = try? JSONSerialization.jsonObject(with: raw) as? [[String: Any]] else { return }
        let out = list.appendingPathExtension("txt")
        Task { @MainActor in
            var told = "", seen: [String] = []
            for order in orders {
                if let rest = order["wait"] as? Double { try? await Task.sleep(nanoseconds: UInt64(rest * 1_000_000_000)); continue }
                var order = order
                if let named = order["named"] as? String, let line = seen.first(where: { $0.contains(named.contains("«") ? named : "«\(named)") }) { order["ref"] = String(line.split(separator: " ")[0]) }
                let began = Date(), answer = await hand.run(order)
                seen = answer["lines"] as? [String] ?? seen
                let lines = (answer["lines"] as? [String] ?? []).prefix(order["show"] as? Int ?? 8).joined(separator: "\n      ")
                told += "\(order["do"] ?? "") \(order["text"] ?? "") \(String(format: "%.1f", Date().timeIntervalSince(began))) s ok \(answer["ok"] ?? "") \(answer["why"] ?? "") \(answer["file"] ?? "")\n      \(lines)\n"
                try? Data(told.utf8).write(to: out)
            }
            try? Data((told + "fini\n").utf8).write(to: out)
        }
    }

    func whenShown(_ act: @escaping (MirrorCall) -> Void) { hand.onShow = act }

    func touchTheGuest(_ order: [String: Any]) {
        Task { @MainActor in
            _ = await hand.run(order)
            MirrorWorld.shared.refresh()
        }
    }

    func sweepTheMirror() {
        hand.meetTheMirror()
        hand.sweep()
    }

    func putHandsDown() { hand.tidy() }
    func restHands() async { await hand.rest() }

    static func localToken() -> String {
        let environment = ProcessInfo.processInfo.environment
        let home = environment["SSME_HOME"].map { URL(fileURLWithPath: $0) }
            ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".ssme")
        let raw = try? String(contentsOf: home.appendingPathComponent("token"), encoding: .utf8)
        return raw?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    }

    private func authorized(_ url: URL) -> URLRequest {
        var request = URLRequest(url: url)
        request.setValue(Self.localToken(), forHTTPHeaderField: "X-SSME-Token")
        return request
    }

    public static func makeWebSocketURL(from baseURL: URL) -> URL {
        var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) ?? URLComponents()
        let scheme = (components.scheme ?? "http").lowercased()
        components.scheme = (scheme == "https" || scheme == "wss") ? "wss" : "ws"
        let trimmedPath = components.path.hasSuffix("/")
            ? String(components.path.dropLast())
            : components.path
        components.path = trimmedPath + "/ws"
        components.queryItems = [URLQueryItem(name: "device", value: "slime_macos")]
        return components.url ?? URL(string: "ws://127.0.0.1:8765/ws?device=slime_macos")!
    }

    public init(baseURLString: String, stateModel: SlimeStateModel? = nil) {
        let cleaned = baseURLString.trimmingCharacters(in: .whitespacesAndNewlines)
        let normalized = cleaned.hasSuffix("/") ? String(cleaned.dropLast()) : cleaned
        let parsed = URL(string: normalized) ?? URL(string: "http://127.0.0.1:8765")!
        self.baseURL = parsed
        self.webSocketURL = Self.makeWebSocketURL(from: parsed)
        self.stateModel = stateModel

        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 10
        config.timeoutIntervalForResource = 30
        config.waitsForConnectivity = false
        self.session = URLSession(configuration: config)
        let live = URLSessionConfiguration.default
        live.timeoutIntervalForRequest = 7 * 86_400
        live.timeoutIntervalForResource = 7 * 86_400
        self.liveSession = URLSession(configuration: live)
    }

    public func start() {
        isStopped = false
        connectWebSocket()
    }

    public func stop() {
        isStopped = true
        reconnectTask?.cancel()
        reconnectTask = nil
        pingTask?.cancel()
        pingTask = nil
        receiveTask?.cancel()
        receiveTask = nil
        webSocketTask?.cancel(with: .normalClosure, reason: nil)
        webSocketTask = nil
        stateModel?.isConnected = false
    }

    private func connectWebSocket() {
        guard !isStopped else { return }
        reconnectTask?.cancel()
        reconnectTask = nil
        pingTask?.cancel()
        receiveTask?.cancel()
        webSocketTask?.cancel(with: .goingAway, reason: nil)

        let request = authorized(webSocketURL)
        let task = liveSession.webSocketTask(with: request)
        task.maximumMessageSize = 8 * 1024 * 1024
        self.webSocketTask = task
        task.resume()

        sendWebSocketJSON(["type": "status"])
        sendWebSocketJSON(["type": "hand_ready", "pointer": true, "types": true])

        receiveTask = Task { [weak self, weak task] in
            guard let self, let task else { return }
            await self.receiveLoop(for: task)
        }

        pingTask = Task { [weak self, weak task] in
            guard let self, let task else { return }
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 15_000_000_000)
                guard !Task.isCancelled, self.webSocketTask === task else { break }
                task.sendPing { [weak self, weak task] error in
                    guard error != nil else { return }
                    Task { @MainActor [weak self, weak task] in
                        guard let self, let task else { return }
                        self.handleDisconnect(for: task)
                    }
                }
            }
        }
    }

    private func receiveLoop(for task: URLSessionWebSocketTask) async {
        while !Task.isCancelled && !isStopped && self.webSocketTask === task {
            do {
                let wsMessage = try await task.receive()
                if stateModel?.isConnected == false {
                    stateModel?.isConnected = true
                }
                switch wsMessage {
                case .string(let text):
                    handleIncomingText(text)
                case .data(let data):
                    handleIncomingData(data)
                @unknown default:
                    break
                }
            } catch {
                handleDisconnect(for: task)
                break
            }
        }
    }

    private func handleIncomingText(_ text: String) {
        guard let data = text.data(using: .utf8) else { return }
        handleIncomingData(data)
    }

    private func handleIncomingData(_ data: Data) {
        if let raw = try? JSONSerialization.jsonObject(with: data) as? [String: Any], raw["type"] as? String == "hand" {
            let order = raw["data"] as? [String: Any] ?? [:], id = raw["id"] as? String ?? ""
            Task { @MainActor [weak self] in
                guard let self else { return }
                self.sendWebSocketJSON(["type": "hand_done", "id": id, "data": await self.hand.run(order)])
            }
            return
        }
        do {
            let message = try DaemonMessageDecoder.decode(from: data)
            switch message {
            case .liveView(let payload):
                onLiveView?(payload)
            case .draw(let payload):
                onDraw?(payload)
            default:
                stateModel?.apply(message)
            }
        } catch {
        }
    }

    private func handleDisconnect(for task: URLSessionWebSocketTask) {
        guard self.webSocketTask === task else { return }
        self.webSocketTask = nil
        pingTask?.cancel()
        pingTask = nil
        stateModel?.isConnected = false
        scheduleReconnect()
    }

    private func scheduleReconnect() {
        guard !isStopped else { return }
        reconnectTask?.cancel()
        reconnectTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 2_000_000_000)
            guard !Task.isCancelled else { return }
            self?.connectWebSocket()
        }
    }

    public func sendWebSocketJSON(_ payload: [String: Any]) {
        guard let task = webSocketTask else { return }
        guard let data = try? JSONSerialization.data(withJSONObject: payload),
              let text = String(data: data, encoding: .utf8) else { return }
        task.send(.string(text)) { _ in }
    }

    public func submitIntent(text: String, source: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }

        stateModel?.isSubmittingIntent = true
        defer { stateModel?.isSubmittingIntent = false }

        let body: [String: Any] = [
            "text": trimmed,
            "source": source,
            "wait": false
        ]

        let result = await postJSON(path: "/api/intent", body: body)
        if result.ok {
            stateModel?.triggerBounce()
            return
        }

        if result.statusCode == 404 || result.statusCode == 405 {
            sendWebSocketJSON([
                "type": "intent",
                "text": trimmed,
                "source": source,
                "wait": false
            ])
            let legacy = await postJSON(
                path: "/api/missions",
                body: ["command": trimmed, "wait": false]
            )
            if legacy.ok {
                stateModel?.triggerBounce()
                return
            }
        }

        if !result.ok {
            stateModel?.pushLocalToast(
                level: "error",
                title: tr("SSME is offline"),
                body: result.errorMessage ?? "\(tr("Cannot reach")) \(baseURL.absoluteString)",
                status: "FAILED"
            )
        }
    }

    public func approveMission(missionId: String, opKind: String, approvalId: String?) async {
        let encodedId = encodePathSegment(missionId)
        let res = await postJSON(
            path: "/api/missions/\(encodedId)/approve",
            body: ["op_kind": opKind, "approval_id": approvalId ?? ""]
        )
        if res.ok {
            stateModel?.removePendingApproval(missionId: missionId, opKind: opKind)
            stateModel?.triggerBounce()
        } else {
            stateModel?.pushLocalToast(
                level: "error",
                title: tr("Your OK did not go through"),
                body: res.errorMessage ?? tr("The connection failed. Try again."),
                status: "FAILED"
            )
        }
    }

    public func rejectMission(missionId: String, opKind: String, approvalId: String?) async {
        let encodedId = encodePathSegment(missionId)
        let res = await postJSON(
            path: "/api/missions/\(encodedId)/reject",
            body: ["op_kind": opKind, "approval_id": approvalId ?? ""]
        )
        if res.ok {
            stateModel?.removePendingApproval(missionId: missionId, opKind: opKind)
        } else {
            stateModel?.pushLocalToast(
                level: "error",
                title: tr("Your refusal did not go through"),
                body: res.errorMessage ?? tr("The connection failed. Try again."),
                status: "FAILED"
            )
        }
    }

    public func cancelMission(missionId: String) async {
        let encodedId = encodePathSegment(missionId)
        let res = await postJSON(path: "/api/missions/\(encodedId)/cancel", body: nil)
        if !res.ok {
            stateModel?.pushLocalToast(
                level: "error",
                title: tr("It could not be stopped"),
                body: res.errorMessage ?? tr("It could not be stopped"),
                status: "FAILED"
            )
        }
    }

    public func reconcileMission(missionId: String) async {
        let encodedId = encodePathSegment(missionId)
        let res = await postJSON(path: "/api/missions/\(encodedId)/reconcile", body: nil)
        if res.ok {
            stateModel?.triggerBounce()
        } else {
            stateModel?.pushLocalToast(
                level: "error",
                title: tr("It could not be checked"),
                body: res.errorMessage ?? tr("It could not be checked"),
                status: "FAILED"
            )
        }
    }

    func openRight(_ right: String) async { _ = await postJSON(path: "/api/rights/\(right)", body: nil) }

    func choose(language: String) async {
        Tongue.choose(language)
        stateModel?.needsLanguage = false
        _ = await postJSON(path: "/api/language", body: ["language": language])
    }

    public func act(_ verb: String, on missionId: String) async {
        let res = await postJSON(path: "/api/missions/\(encodePathSegment(missionId))/\(verb)", body: nil)
        if !res.ok {
            stateModel?.pushLocalToast(level: "error", title: tr("Not possible right now"), body: res.errorMessage ?? verb, status: "FAILED")
        }
    }

    func speech(_ text: String) -> AsyncThrowingStream<Data, Error> {
        AsyncThrowingStream { stream in
            let task = Task { [weak self] in
                guard let self, let url = self.makeURL(path: "/api/voice/speak") else { return stream.finish() }
                var request = self.authorized(url)
                request.httpMethod = "POST"
                request.timeoutInterval = 6
                request.setValue("application/json", forHTTPHeaderField: "Content-Type")
                request.httpBody = try? JSONSerialization.data(withJSONObject: ["text": text])
                do {
                    let (bytes, response) = try await self.session.bytes(for: request)
                    guard (response as? HTTPURLResponse)?.statusCode == 200 else { return stream.finish() }
                    var part = Data()
                    for try await byte in bytes {
                        part.append(byte)
                        if part.count >= 4800 { stream.yield(part); part = Data() }
                    }
                    if part.count > 1 { stream.yield(part) }
                    stream.finish()
                } catch { stream.finish(throwing: error) }
            }
            stream.onTermination = { _ in task.cancel() }
        }
    }

    func hearing() async -> URLSessionWebSocketTask? {
        guard let url = makeURL(path: "/api/voice"), let (data, _) = try? await session.data(for: authorized(url)),
              let told = try? JSONSerialization.jsonObject(with: data) as? [String: Any], told["hears"] as? String != "mac",
              var parts = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else { return nil }
        parts.scheme = "ws"
        parts.path = "/voice"
        guard let address = parts.url else { return nil }
        let line = liveSession.webSocketTask(with: authorized(address))
        line.resume()
        return line
    }

    public func hideLiveView() async {
        _ = await postJSON(path: "/api/hide", body: nil)
    }

    public func sendInput(missionId: String, event: [String: Any]) {
        sendWebSocketJSON(["type": "user_input", "mission_id": missionId, "event": event])
    }

    public func triggerBargeIn(transcript: String) {
        let cleaned = transcript.trimmingCharacters(in: .whitespacesAndNewlines)
        let effectiveTranscript = cleaned.isEmpty ? "slime_barge_in" : cleaned

        sendWebSocketJSON([
            "type": "barge_in",
            "transcript": effectiveTranscript
        ])

        Task { [weak self] in
            guard let self else { return }
            _ = await self.postJSON(
                path: "/api/barge-in",
                body: ["transcript": effectiveTranscript]
            )
        }
    }

    public func emergencyStop() async {
        let res = await postJSON(
            path: "/api/emergency-stop",
            body: ["reason": "slime_avatar_emergency_stop"]
        )
        if res.ok {
            stateModel?.engine.emergencyStopped = true
            stateModel?.engine.state = "EMERGENCY_STOP"
        }
    }

    public func resume() async {
        let res = await postJSON(path: "/api/resume", body: nil)
        if res.ok {
            stateModel?.engine.emergencyStopped = false
            sendWebSocketJSON(["type": "status"])
        }
    }

    public func setDryRun(enabled: Bool) async {
        let res = await postJSON(
            path: "/api/dry-run",
            body: ["enabled": enabled]
        )
        if res.ok {
            stateModel?.engine.dryRun = enabled
        }
    }

    public func requestOvalMode(_ mode: OvalMode) {
        sendWebSocketJSON([
            "type": "oval_mode",
            "mode": mode.rawValue
        ])
        Task { [weak self] in
            guard let self else { return }
            _ = await self.postJSON(
                path: "/api/oval/mode",
                body: ["mode": mode.rawValue]
            )
        }
    }

    public func requestInspection() {
        stateModel?.enterInspectionMode()
        sendWebSocketJSON([
            "type": "oval_mode",
            "mode": OvalMode.inspection.rawValue
        ])
        Task { [weak self] in
            guard let self else { return }
            _ = await self.postJSON(
                path: "/api/oval/mode",
                body: ["mode": OvalMode.inspection.rawValue]
            )
        }
    }

    public func requestDiscretion() {
        stateModel?.enterDiscretionMode()
        sendWebSocketJSON([
            "type": "oval_mode",
            "mode": OvalMode.discretion.rawValue
        ])
        Task { [weak self] in
            guard let self else { return }
            _ = await self.postJSON(
                path: "/api/oval/mode",
                body: ["mode": OvalMode.discretion.rawValue]
            )
        }
    }

    public func notifyAvatarVisibility(visible: Bool) {
        sendWebSocketJSON([
            "type": "avatar_visibility",
            "visible": visible
        ])
    }

    public func setOvalMode(_ mode: String) async {
        let normalized = mode.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard !normalized.isEmpty else { return }
        sendWebSocketJSON([
            "type": "oval_mode",
            "mode": normalized
        ])
        _ = await postJSON(
            path: "/api/oval/mode",
            body: ["mode": normalized]
        )
    }

    public func fetchPeekImage() async -> NSImage? {
        guard let url = makeURL(path: "/api/peek") else { return nil }
        var request = authorized(url)
        request.httpMethod = "GET"
        request.cachePolicy = .reloadIgnoringLocalCacheData
        request.setValue("image/png, image/*;q=0.8", forHTTPHeaderField: "Accept")

        do {
            let (data, response) = try await session.data(for: request)
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard (200..<300).contains(code), !data.isEmpty else { return nil }
            return NSImage(data: data)
        } catch {
            return nil
        }
    }

    public func fetchArtifactPreview(path: String) async -> NSImage? {
        let cleaned = path.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else { return nil }

        if let url = makeURL(
            path: "/api/artifacts/preview",
            queryItems: [URLQueryItem(name: "path", value: cleaned)]
        ) {
            var request = authorized(url)
            request.httpMethod = "GET"
            request.cachePolicy = .reloadIgnoringLocalCacheData
            request.setValue("image/png, image/*;q=0.8", forHTTPHeaderField: "Accept")
            if let (data, response) = try? await session.data(for: request) {
                let code = (response as? HTTPURLResponse)?.statusCode ?? 0
                if (200..<300).contains(code), !data.isEmpty, let img = NSImage(data: data) {
                    return img
                }
            }
        }

        let fileURL = URL(fileURLWithPath: cleaned).standardizedFileURL
        let allowedExt: Set<String> = ["png", "jpg", "jpeg", "webp", "gif", "tiff", "heic"]
        if allowedExt.contains(fileURL.pathExtension.lowercased()),
           FileManager.default.isReadableFile(atPath: fileURL.path),
           let data = try? Data(contentsOf: fileURL),
           !data.isEmpty,
           let img = NSImage(data: data)
        {
            return img
        }

        return nil
    }

    private func makeURL(path: String, queryItems: [URLQueryItem]? = nil) -> URL? {
        let normalizedBase = baseURL.absoluteString.hasSuffix("/")
            ? String(baseURL.absoluteString.dropLast())
            : baseURL.absoluteString
        guard var components = URLComponents(string: normalizedBase + path) else {
            return nil
        }
        if let queryItems, !queryItems.isEmpty {
            components.queryItems = queryItems
        }
        return components.url
    }

    private struct HTTPResult {
        let ok: Bool
        let statusCode: Int
        let errorMessage: String?
    }

    private func encodePathSegment(_ raw: String) -> String {
        var allowed = CharacterSet.urlPathAllowed
        allowed.remove(charactersIn: "/")
        return raw.addingPercentEncoding(withAllowedCharacters: allowed) ?? raw
    }

    private func postJSON(path: String, body: [String: Any]?) async -> HTTPResult {
        let normalizedBase = baseURL.absoluteString.hasSuffix("/")
            ? String(baseURL.absoluteString.dropLast())
            : baseURL.absoluteString
        guard let url = URL(string: normalizedBase + path) else {
            return HTTPResult(ok: false, statusCode: 0, errorMessage: tr("This address is not valid"))
        }

        var request = authorized(url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        }

        do {
            let (data, response) = try await session.data(for: request)
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            if (200..<300).contains(code) {
                return HTTPResult(ok: true, statusCode: code, errorMessage: nil)
            }
            let told = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            let detail = (told?["detail"] as? String ?? (told == nil ? String(data: data, encoding: .utf8) : nil))?
                .trimmingCharacters(in: .whitespacesAndNewlines)
            return HTTPResult(
                ok: false,
                statusCode: code,
                errorMessage: (detail?.isEmpty == false) ? detail : "HTTP \(code)"
            )
        } catch {
            return HTTPResult(ok: false, statusCode: 0, errorMessage: error.localizedDescription)
        }
    }
}
