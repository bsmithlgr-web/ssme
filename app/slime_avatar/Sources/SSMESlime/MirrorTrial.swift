import AppKit
import MirrorDisplay

@MainActor
final class MirrorTrial: NSObject {
    private var presses = 0
    @objc private func press() { presses += 1 }

    private final class Pad: NSView {
        var path: [NSPoint] = [], turned: CGFloat = 0, pairs = 0, rights = 0
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override func mouseDown(with event: NSEvent) {
            path = [convert(event.locationInWindow, from: nil)]
            if event.clickCount == 2 { pairs += 1 }
        }
        override func mouseDragged(with event: NSEvent) { path.append(convert(event.locationInWindow, from: nil)) }
        override func rightMouseDown(with event: NSEvent) { rights += 1 }
        override func scrollWheel(with event: NSEvent) { turned += event.scrollingDeltaY }
        override func draw(_ dirtyRect: NSRect) {
            NSColor.systemBlue.setFill()
            bounds.fill()
        }
    }

    func run(folder: String) async -> Int32 {
        var failures = 0
        func check(_ name: String, _ good: Bool, _ detail: String = "") {
            print(good ? "ok  " : "NON ", name, detail)
            failures += good ? 0 : 1
        }
        func rest(_ seconds: Double) async { try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000)) }
        let mouse = CGEvent(source: nil)?.location ?? .zero, front = NSWorkspace.shared.frontmostApplication?.processIdentifier
        let real = MirrorScreen.others(than: 0), stage = MirrorScreen(), clock = Date()
        guard let room = await stage.open() else {
            print("NON  écran miroir")
            return 1
        }
        check("écran miroir ouvert", room.size == MirrorScreen.size, String(format: "en %.1f s à %.0f,%.0f", Date().timeIntervalSince(clock), room.minX, room.minY))
        check("écrans de la personne intacts", MirrorScreen.others(than: 0).filter { $0 != room } == real)
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 600, height: 400), styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.title = "SSME"
        window.animationBehavior = .none
        let button = NSButton(title: "Create", target: self, action: #selector(press)), field = NSTextField(frame: NSRect(x: 30, y: 280, width: 300, height: 28))
        button.frame = NSRect(x: 30, y: 330, width: 140, height: 40)
        let pad = Pad(frame: NSRect(x: 30, y: 30, width: 400, height: 200))
        [button, field, pad].forEach { window.contentView?.addSubview($0) }
        let top = NSScreen.screens[0].frame.maxY
        window.orderFrontRegardless()
        for _ in 0..<20 {
            window.setFrameTopLeftPoint(NSPoint(x: room.minX + 40, y: top - room.minY - 40))
            await rest(0.1)
            if MirrorScreen.bounds(of: CGWindowID(window.windowNumber)).map({ room.contains($0) }) ?? false { break }
        }
        let id = CGWindowID(window.windowNumber), pid = getpid()
        guard let frame = MirrorScreen.bounds(of: id) else { return 1 }
        check("fenêtre dans le miroir", room.contains(frame), "\(frame)")
        func share(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x / frame.width * 1000, y: (frame.height - y) / frame.height * 1000) }
        do {
            try await MirrorScreen.tap(pid, id, at: share(100, 350), count: 1, right: false)
            await rest(0.2)
            check("clic", presses == 1, "\(presses)")
            try await MirrorScreen.tap(pid, id, at: share(200, 100), count: 2, right: false)
            await rest(0.2)
            check("double clic", pad.pairs == 1, "\(pad.pairs)")
            try await MirrorScreen.tap(pid, id, at: share(200, 100), count: 1, right: true)
            await rest(0.2)
            check("clic droit", pad.rights == 1, "\(pad.rights)")
            try await MirrorScreen.drag(pid, id, from: share(80, 80), to: share(380, 180))
            await rest(0.2)
            let first = pad.path.first ?? .zero, last = pad.path.last ?? .zero
            check("glisser", pad.path.count > 10 && abs(first.x - 50) < 3 && abs(first.y - 50) < 3 && abs(last.x - 350) < 3 && abs(last.y - 150) < 3, "\(pad.path.count) points, de \(first) à \(last)")
            try MirrorScreen.scroll(pid, id, at: share(200, 100), lines: 10, across: false)
            await rest(0.2)
            check("défiler", pad.turned < 0, "\(pad.turned)")
            let slept = NSApp.isActive
            check("réveil discret", MirrorAwake(pid, id, true))
            await rest(0.15)
            print("     active avant \(slept), pendant \(NSApp.isActive), fenêtre clé \(window.isKeyWindow), devant inchangé \(NSWorkspace.shared.frontmostApplication?.processIdentifier == front)")
            window.makeFirstResponder(field)
            for letter in "Loyer 150000 é" {
                let units = Array(String(letter).utf16)
                for down in [true, false] {
                    let key = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: down)
                    key?.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
                    key?.postToPid(pid)
                }
            }
            await rest(0.3)
            _ = MirrorAwake(pid, id, false)
            await rest(0.1)
            let written = field.currentEditor()?.string ?? field.stringValue
            check("écrire", written == "Loyer 150000 é", written)
            if CGPreflightScreenCaptureAccess() {
                let start = Date(), view = try await MirrorScreen.picture(of: id)
                check("photo de la fenêtre", view.jpeg.count > 4000, String(format: "%.0f ms, %d octets", Date().timeIntervalSince(start) * 1000, view.jpeg.count))
                if !folder.isEmpty { try view.jpeg.write(to: URL(fileURLWithPath: folder).appendingPathComponent("miroir.jpg")) }
            } else {
                print("--   photo : l'accord Enregistrement de l'écran manque")
            }
        } catch {
            check("gestes", false, "\((error as? AppHand.Trouble)?.say ?? error.localizedDescription)")
        }
        let now = CGEvent(source: nil)?.location ?? .zero
        check("devant : la même application", NSWorkspace.shared.frontmostApplication?.processIdentifier == front)
        print("     souris avant \(mouse), après \(now)")
        window.close()
        stage.close()
        await rest(0.5)
        check("écran miroir refermé", MirrorScreen.others(than: 0) == real)
        return failures == 0 ? 0 : 1
    }
}
