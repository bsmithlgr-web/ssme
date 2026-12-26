import AppKit
import MirrorDisplay
import ScreenCaptureKit

@MainActor
final class MirrorScreen {
    typealias Trouble = AppHand.Trouble

    struct View {
        let window: CGWindowID
        let jpeg: Data
    }

    static let size = CGSize(width: 1440, height: 900)
    private var keeper: Process?
    private var line: FileHandle?
    private var number: CGDirectDisplayID = 0

    var frame: CGRect? {
        guard keeper?.isRunning == true, number != 0 else { return nil }
        let bounds = CGDisplayBounds(number)
        return bounds.width > 0 ? bounds : nil
    }

    private var opening: Task<CGRect?, Never>?

    func open() async -> CGRect? {
        if let frame { return frame }
        if let opening { return await opening.value }
        let task = Task { @MainActor in await self.make() }
        opening = task
        defer { opening = nil }
        return await task.value
    }

    private static func lastKeeperIsGone() async {
        let asks = { () -> Bool in
            let look = Process(), said = Pipe()
            look.executableURL = URL(fileURLWithPath: "/usr/bin/pgrep")
            look.arguments = ["-f", "SSMESlime --keep-mirror"]
            look.standardOutput = said
            guard (try? look.run()) != nil else { return true }
            look.waitUntilExit()
            return look.terminationStatus != 0
        }
        for _ in 0..<60 {
            if await Task.detached(operation: asks).value { return }
            try? await Task.sleep(nanoseconds: 250_000_000)
        }
    }

    private func make() async -> CGRect? {
        if keeper?.isRunning != true { await Self.lastKeeperIsGone() }
        guard let own = Bundle.main.executableURL else { return nil }
        let made = Process(), orders = Pipe(), answers = Pipe()
        made.executableURL = own
        made.arguments = ["--keep-mirror"]
        made.standardInput = orders
        made.standardOutput = answers
        guard (try? made.run()) != nil else { return nil }
        let told = await Task.detached { String(decoding: answers.fileHandleForReading.availableData, as: UTF8.self) }.value
        guard let id = CGDirectDisplayID(told.trimmingCharacters(in: .whitespacesAndNewlines)), id != 0 else {
            made.terminate()
            return nil
        }
        (keeper, line, number) = (made, orders.fileHandleForWriting, id)
        for _ in 0..<60 where CGDisplayBounds(id).width == 0 { try? await Task.sleep(nanoseconds: 50_000_000) }
        return frame
    }

    func hold(_ pids: [pid_t]) {
        try? line?.write(contentsOf: Data((pids.map(String.init).joined(separator: " ") + "\n").utf8))
    }

    func gave(_ pids: [pid_t]) {
        try? line?.write(contentsOf: Data((["given"] + pids.map(String.init)).joined(separator: " ").appending("\n").utf8))
    }

    func push(to spot: CGPoint) -> Bool {
        number != 0 && Self.settle(number, at: spot)
    }

    func close() {
        try? line?.close()
        (keeper, line, number) = (nil, nil, 0)
    }

    @discardableResult
    nonisolated private static func settle(_ id: CGDirectDisplayID, at spot: CGPoint) -> Bool {
        var change: CGDisplayConfigRef?
        guard CGBeginDisplayConfiguration(&change) == .success else { return false }
        CGConfigureDisplayOrigin(change, id, Int32(spot.x), Int32(spot.y))
        return CGCompleteDisplayConfiguration(change, .forAppOnly) == .success
    }

    nonisolated static func wayBack(_ point: CGPoint, mirror: CGRect, theirs: [CGRect], last: CGPoint?) -> CGPoint? {
        guard mirror.contains(point), !theirs.contains(where: { $0.contains(point) }) else { return nil }
        if let last, theirs.contains(where: { $0.contains(last) }) { return last }
        return theirs.map { CGPoint(x: min(max(point.x, $0.minX + 2), $0.maxX - 2), y: min(max(point.y, $0.minY + 2), $0.maxY - 2)) }
            .min { hypot($0.x - point.x, $0.y - point.y) < hypot($1.x - point.x, $1.y - point.y) }
    }

    nonisolated private static func fence(around id: CGDirectDisplayID) async {
        var last: CGPoint?, beat = 0, tries = 0
        while true {
            try? await Task.sleep(nanoseconds: 30_000_000)
            beat += 1
            let mirror = CGDisplayBounds(id)
            guard mirror.width > 0, let here = CGEvent(source: nil)?.location else { continue }
            let around = others(than: id)
            if let home = wayBack(here, mirror: mirror, theirs: around, last: last) {
                CGWarpMouseCursorPosition(home)
                CGAssociateMouseAndMouseCursorPosition(1)
                await Ledger.leaked("the pointer of the person", mirror, "sent back")
            } else if around.contains(where: { $0.contains(here) }) {
                last = here
            }
            guard beat % 20 == 0 else { continue }
            let spot = corner(of: around, for: mirror.size)
            tries = mirror.origin == spot ? 0 : tries + 1
            if tries > 0, tries < 6 || tries % 50 == 0 { settle(id, at: spot) }
        }
    }

    static func keep() async -> Never {
        var id: CGDirectDisplayID = 0
        guard let display = MirrorDisplayMake("SSME", UInt32(size.width), UInt32(size.height), &id) as AnyObject? else { exit(1) }
        for _ in 0..<60 where CGDisplayBounds(id).width == 0 { try? await Task.sleep(nanoseconds: 50_000_000) }
        let spot = corner(of: others(than: id), for: size)
        guard settle(id, at: spot) else { exit(1) }
        for _ in 0..<40 where CGDisplayBounds(id).origin != spot { try? await Task.sleep(nanoseconds: 50_000_000) }
        let screen = id
        Task.detached { await fence(around: screen) }
        FileHandle.standardOutput.write(Data("\(id)\n".utf8))
        signal(SIGPIPE, SIG_IGN)
        signal(SIGTERM, SIG_IGN)
        signal(SIGINT, SIG_IGN)
        let held = Task.detached { () -> ([pid_t], [pid_t]) in
            var last: [pid_t] = [], out: [pid_t] = []
            while let line = readLine() {
                if line.hasPrefix("given") { out = line.split(separator: " ").compactMap { pid_t($0) } } else { last = line.split(separator: " ").compactMap { pid_t($0) } }
            }
            return (last, out)
        }
        let (named, given) = await held.value, room = CGDisplayBounds(id), front = NSWorkspace.shared.frontmostApplication?.processIdentifier
        let guests = Set(named + inside(room).filter { $0 != front }).compactMap(NSRunningApplication.init(processIdentifier:))
        guests.forEach { $0.hide() }
        let ledger = Ledger()
        func mine() -> [NSRunningApplication] {
            NSWorkspace.shared.runningApplications.filter { !$0.isTerminated && $0.activationPolicy != .prohibited && (ledger.owns($0.processIdentifier) || Ledger.bears($0.processIdentifier)) }
        }
        for one in mine() where !given.contains(one.processIdentifier) {
            one.hide()
            one.forceTerminate()
        }
        while true {
            let left = mine().filter { !given.contains($0.processIdentifier) }
            for (pid, place) in Ledger.abroad(Set(left.map(\.processIdentifier))) {
                NSRunningApplication(processIdentifier: pid)?.hide()
                Ledger.leaked(NSRunningApplication(processIdentifier: pid)?.localizedName ?? "\(pid)", place, "while leaving")
            }
            left.forEach { $0.forceTerminate() }
            let shown = Set(inside(room)).filter { $0 != NSWorkspace.shared.frontmostApplication?.processIdentifier || ledger.owns($0) }.compactMap(NSRunningApplication.init(processIdentifier:))
            if shown.isEmpty, left.isEmpty { break }
            shown.forEach { $0.hide() }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        try? await Task.sleep(nanoseconds: 150_000_000)
        withExtendedLifetime(display) {}
        exit(0)
    }

    static func inside(_ room: CGRect) -> [pid_t] {
        let listed = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        return listed.compactMap { info in
            guard (0..<20).contains(info[kCGWindowLayer as String] as? Int ?? 0), let pid = info[kCGWindowOwnerPID as String] as? pid_t, NSRunningApplication(processIdentifier: pid)?.activationPolicy == .regular, let bounds = info[kCGWindowBounds as String] as? NSDictionary,
                  let place = CGRect(dictionaryRepresentation: bounds), place.height > 40, room.intersects(place.insetBy(dx: 4, dy: 4)) else { return nil }
            return pid
        }
    }

    nonisolated static func others(than own: CGDirectDisplayID) -> [CGRect] {
        var ids = [CGDirectDisplayID](repeating: 0, count: 16), count: UInt32 = 0
        CGGetActiveDisplayList(16, &ids, &count)
        return ids.prefix(Int(count)).filter { $0 != own }.map(CGDisplayBounds)
    }

    static func theirs() -> [CGRect] {
        var ids = [CGDirectDisplayID](repeating: 0, count: 16), count: UInt32 = 0
        CGGetActiveDisplayList(16, &ids, &count)
        return ids.prefix(Int(count)).filter { CGDisplayVendorNumber($0) != 0x4D45 || CGDisplayModelNumber($0) != 0x5353 }.map(CGDisplayBounds)
    }

    nonisolated static var livelyCorners: Set<String> {
        Set(["br", "bl", "tr", "tl"].filter { corner in
            let set = CFPreferencesCopyAppValue("wvous-\(corner)-corner" as CFString, "com.apple.dock" as CFString) as? Int
            return set.map { $0 > 1 } ?? (corner == "br")
        })
    }

    nonisolated static func corner(of screens: [CGRect], for size: CGSize, lively: Set<String> = livelyCorners) -> CGPoint {
        let spots = screens.flatMap { [
            ("br", CGPoint(x: $0.maxX, y: $0.maxY)), ("bl", CGPoint(x: $0.minX - size.width, y: $0.maxY)),
            ("tr", CGPoint(x: $0.maxX, y: $0.minY - size.height)), ("tl", CGPoint(x: $0.minX - size.width, y: $0.minY - size.height))
        ] }
        let apart = spots.filter { spot in
            let place = CGRect(origin: spot.1, size: size)
            return !screens.contains { $0.insetBy(dx: -1, dy: -1).intersects(place) && !touchesOnlyByACorner($0, place) }
        }
        return (apart.first { !lively.contains($0.0) } ?? apart.first)?.1 ?? CGPoint(x: (screens.map(\.maxX).max() ?? 0), y: (screens.map(\.maxY).max() ?? 0))
    }

    nonisolated private static func touchesOnlyByACorner(_ a: CGRect, _ b: CGRect) -> Bool {
        (a.maxX == b.minX || b.maxX == a.minX) && (a.maxY == b.minY || b.maxY == a.minY)
    }

    static func bounds(of window: CGWindowID) -> CGRect? {
        guard let info = (CGWindowListCopyWindowInfo([.optionIncludingWindow], window) as? [[String: Any]])?.first,
              let bounds = info[kCGWindowBounds as String] as? NSDictionary else { return nil }
        return CGRect(dictionaryRepresentation: bounds)
    }

    static func picture(of window: CGWindowID) async throws -> View {
        guard CGPreflightScreenCaptureAccess() else { throw Trouble(say: "screen") }
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
        guard let found = content.windows.first(where: { $0.windowID == window }), found.frame.width > 1 else { throw Trouble(say: "this window cannot be pictured") }
        let scale = min(1280 / found.frame.width, 1.6), how = SCStreamConfiguration()
        how.width = Int(found.frame.width * scale)
        how.height = Int(found.frame.height * scale)
        how.showsCursor = false
        how.scalesToFit = true
        how.ignoreShadowsSingleWindow = true
        if #available(macOS 14.2, *) { how.includeChildWindows = true }
        let image = try await SCScreenshotManager.captureImage(contentFilter: SCContentFilter(desktopIndependentWindow: found), configuration: how)
        guard let data = NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.82]) else { throw Trouble(say: "no picture") }
        return View(window: window, jpeg: data)
    }

    static func tap(_ pid: pid_t, _ window: CGWindowID, at share: CGPoint, count: Int, right: Bool) async throws {
        let (at, inside) = try spot(window, share)
        let kinds: [CGEventType] = right ? [.rightMouseDown, .rightMouseUp] : [.leftMouseDown, .leftMouseUp]
        for press in 1...max(count, 1) {
            for kind in kinds {
                try post(kind, pid, window, at, inside, press, right ? .right : .left)
                try await Task.sleep(nanoseconds: 35_000_000)
            }
        }
    }

    static func tapBehind(_ pid: pid_t, _ window: CGWindowID, at share: CGPoint, curtain: () async throws -> Void) async throws {
        let (at, inside) = try spot(window, share)
        try post(.leftMouseDown, pid, window, at, inside, 1, .left)
        try await Task.sleep(nanoseconds: 40_000_000)
        do { try await curtain() } catch {
            try post(.leftMouseUp, pid, window, at, inside, 1, .left)
            throw error
        }
        try post(.leftMouseUp, pid, window, at, inside, 1, .left)
    }

    static func drag(_ pid: pid_t, _ window: CGWindowID, from start: CGPoint, to end: CGPoint) async throws {
        let (a, insideA) = try spot(window, start), (b, insideB) = try spot(window, end), steps = 18
        try post(.leftMouseDown, pid, window, a, insideA, 1, .left)
        for step in 1...steps {
            let part = CGFloat(step) / CGFloat(steps)
            try await Task.sleep(nanoseconds: 14_000_000)
            try post(.leftMouseDragged, pid, window, between(a, b, part), between(insideA, insideB, part), 1, .left)
        }
        try await Task.sleep(nanoseconds: 60_000_000)
        try post(.leftMouseUp, pid, window, b, insideB, 1, .left)
    }

    static func scroll(_ pid: pid_t, _ window: CGWindowID, at share: CGPoint, lines: Int, across: Bool) throws {
        let (at, inside) = try spot(window, share)
        for _ in 0..<max(abs(lines) / 5, 1) {
            let turn = Int32(lines.signum() * min(abs(lines), 5))
            guard let event = CGEvent(scrollWheelEvent2Source: nil, units: .line, wheelCount: 2, wheel1: across ? 0 : -turn, wheel2: across ? -turn : 0, wheel3: 0) else { throw Trouble(say: "the gesture failed") }
            event.location = at
            guard MirrorPlace(event, window, inside) else { throw Trouble(say: "this macOS does not let me point inside a window") }
            event.postToPid(pid)
        }
    }

    private static func between(_ a: CGPoint, _ b: CGPoint, _ part: CGFloat) -> CGPoint {
        CGPoint(x: a.x + (b.x - a.x) * part, y: a.y + (b.y - a.y) * part)
    }

    private static func spot(_ window: CGWindowID, _ share: CGPoint) throws -> (CGPoint, CGPoint) {
        guard let frame = bounds(of: window) else { throw Trouble(say: "this window is gone; look again") }
        guard (0...1000).contains(share.x), (0...1000).contains(share.y) else { throw Trouble(say: "x and y go from 0 to 1000") }
        let inside = CGPoint(x: frame.width * share.x / 1000, y: frame.height * share.y / 1000)
        return (CGPoint(x: frame.minX + inside.x, y: frame.minY + inside.y), inside)
    }

    private static func post(_ kind: CGEventType, _ pid: pid_t, _ window: CGWindowID, _ at: CGPoint, _ inside: CGPoint, _ press: Int, _ button: CGMouseButton) throws {
        guard let event = CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: at, mouseButton: button) else { throw Trouble(say: "the gesture failed") }
        event.setIntegerValueField(.mouseEventClickState, value: Int64(press))
        guard MirrorPlace(event, window, inside) else { throw Trouble(say: "this macOS does not let me point inside a window") }
        event.postToPid(pid)
    }
}
