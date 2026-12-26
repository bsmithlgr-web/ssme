import AppKit
import ApplicationServices

@MainActor
enum Borrow {
    typealias Trouble = AppHand.Trouble

    static let key = "borrowsTheMouse"
    static var allowed: Bool { UserDefaults.standard.object(forKey: key) as? Bool ?? true }

    private static let guards: Set<String> = [
        "com.apple.securityagent", "com.apple.usernotificationcenter", "com.apple.localauthentication.uiagent", "com.apple.coreauthui", "com.apple.accessibility.universalaccessauthwarn",
        "com.apple.corelocationagent", "com.apple.systempreferences", "com.apple.keychainaccess", "com.apple.passwords", "com.apple.loginwindow", "com.apple.installer", "com.apple.coreservices.uiagent",
        "com.apple.authkitui.authkituiservice", "com.apple.passkitcore", "com.apple.terminal", "com.googlecode.iterm2", "com.1password.1password", "com.bitwarden.desktop"
    ]
    private static let names = ["securityagent", "coreautha", "usernotificationcenter", "universalaccessauthwarn", "corelocationagent", "loginwindow", "coreservicesuiagent", "tccd", "authkit"]

    static func guardsTheMac(_ id: String?, _ name: String?) -> Bool {
        let id = (id ?? "").lowercased(), name = (name ?? "").lowercased().replacingOccurrences(of: " ", with: "")
        return guards.contains(id) || names.contains { name.contains($0) || id.contains($0) }
    }

    static func owner(at point: CGPoint) -> (pid: pid_t, name: String)? {
        for info in CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? [] {
            guard let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds), place.contains(point),
                  (info[kCGWindowAlpha as String] as? Double ?? 1) > 0.01, let pid = info[kCGWindowOwnerPID as String] as? pid_t, pid != getpid() else { continue }
            return (pid, info[kCGWindowOwnerName as String] as? String ?? "")
        }
        return nil
    }

    static func touched(_ point: CGPoint) -> pid_t? {
        var found: AXUIElement?, pid: pid_t = 0
        guard AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(point.x), Float(point.y), &found) == .success, let found, AXUIElementGetPid(found, &pid) == .success else { return owner(at: point)?.pid }
        return pid
    }

    static func guardOnScreen() -> String? {
        (CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []).compactMap { info in
            guard let pid = info[kCGWindowOwnerPID as String] as? pid_t, let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds), place.width > 80, place.height > 60 else { return nil }
            let id = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier, name = info[kCGWindowOwnerName as String] as? String
            guard guardsTheMac(id, name), !["com.apple.systempreferences", "com.apple.terminal", "com.googlecode.iterm2", "com.apple.loginwindow"].contains((id ?? "").lowercased()), (info[kCGWindowLayer as String] as? Int ?? 0) >= 0 else { return nil }
            return name
        }.first
    }

    private static func resting() -> Bool {
        let any = CGEventType(rawValue: ~0)!
        return CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: any) > 0.6 && !CGEventSource.buttonState(.hidSystemState, button: .left) && !CGEventSource.buttonState(.hidSystemState, button: .right)
    }

    static func click(_ point: CGPoint, in running: NSRunningApplication, count: Int = 1) async throws -> Int {
        guard allowed else { throw Trouble(say: "the person turned off the borrowing of their mouse; do the work another way") }
        var waited = 0
        while !resting() {
            guard waited < 40 else { throw Trouble(say: "the person is using their mouse and keyboard; try once more later") }
            try await Task.sleep(nanoseconds: 200_000_000)
            waited += 1
        }
        if let watcher = guardOnScreen() { throw Trouble(say: "\(watcher) asks the person something on their screen; only they answer it") }
        let former = NSWorkspace.shared.frontmostApplication, began = DispatchTime.now().uptimeNanoseconds
        if former?.processIdentifier != running.processIdentifier {
            running.activate()
            for _ in 0..<30 where NSWorkspace.shared.frontmostApplication?.processIdentifier != running.processIdentifier { try await Task.sleep(nanoseconds: 8_000_000) }
        }
        defer { if let former, former.processIdentifier != running.processIdentifier, !former.isTerminated { former.activate() } }
        guard touched(point) == running.processIdentifier else { throw Trouble(say: "this control is covered by \(owner(at: point)?.name ?? "something else"), so the click was not made; tell the person, and leave what covers it alone") }
        guard let home = CGEvent(source: nil)?.location, resting() || former?.processIdentifier == running.processIdentifier else { throw Trouble(say: "the person took their mouse back; try once more later") }
        CGAssociateMouseAndMouseCursorPosition(0)
        defer {
            CGWarpMouseCursorPosition(home)
            CGAssociateMouseAndMouseCursorPosition(1)
        }
        CGWarpMouseCursorPosition(point)
        for press in 1...max(1, min(count, 3)) {
            for kind in [CGEventType.leftMouseDown, .leftMouseUp] {
                guard let event = CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: point, mouseButton: .left) else { throw Trouble(say: "the click failed") }
                event.setIntegerValueField(.mouseEventClickState, value: Int64(press))
                event.post(tap: .cghidEventTap)
                usleep(12_000)
            }
        }
        return Int((DispatchTime.now().uptimeNanoseconds - began) / 1_000_000)
    }
}
