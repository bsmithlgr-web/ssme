import AppKit
import ApplicationServices
import MirrorDisplay
import ScreenCaptureKit

@MainActor
final class AppHand {
    struct Trouble: Error { let say: String }

    private var opened: [String: NSRunningApplication] = [:]
    private var refs: [String: [String: AXUIElement]] = [:]
    private let ledger = Ledger()
    private let world = MirrorWorld.shared
    private var readings: [CGWindowID: Reading] = [:]
    private var ending: Set<pid_t> = []
    private var awakened: Set<CGWindowID> = []
    private var leaving = 0
    var onShow: ((MirrorCall) -> Void)?
    private static let sealed: Set<String> = ["com.apple.TV", "com.netflix.Netflix", "com.amazon.aiv.AIVApp", "com.disney.disneyplus"]
    private var slips: [CGWindowID: (by: CGFloat, when: Date)] = [:]
    private var lastUse: [String: Date] = [:]
    private var touched: Set<String> = []
    private var lastSeen: [String: CGWindowID] = [:]
    private var reaper: Timer?
    private var theirs: [String: [AXUIElement]] = [:]
    private var borrowed: Set<String> = []
    private var given: Set<String> = []
    private var acting: Set<String> = []
    private var lastOrder: [String: Date] = [:]
    private var pictured: [String: CGWindowID] = [:]
    private var watchers: [String: AXObserver] = [:]
    private var pages: [String: (name: String, title: String)] = [:]
    private var lent: [String: [(window: AXUIElement, home: CGPoint)]] = [:]
    private var shared: Set<String> = []
    private var lastPoint: CGPoint?
    private var grids: [String: [String: AXUIElement]] = [:]
    private var fronts: NSObjectProtocol?
    private var watchman: Timer?
    private var theirFrontApp: NSRunningApplication?
    private(set) var escapes = 0
    private var beats = 0
    private var alertUntil = Date.distantPast
    private let stage = MirrorScreen()
    private lazy var system = MacSystem(locate: { [unowned self] in place($0) }, guarded: Self.never.union([Self.settings]), shelf: homes[0])
    private static let settings = "com.apple.systempreferences"
    private static let never: Set<String> = [
        "com.apple.keychainaccess", "com.apple.Passwords", "com.apple.Terminal", "com.googlecode.iterm2",
        "com.1password.1password", "com.bitwarden.desktop", "com.apple.ScriptEditor2", "com.apple.Automator", "com.apple.finder",
        "com.apple.screenshot.launcher", "com.apple.screencaptureui", "com.apple.siri.launcher", "com.apple.launchpad.launcher", "com.apple.exposelauncher", "com.apple.backup.launcher", "com.apple.ScreenSaver.Engine",
        "com.apple.MigrateAssistant", "com.apple.bootcampassistant", "com.apple.DiskUtility", "com.apple.SystemProfiler", "com.apple.ScreenSharing", "com.apple.apps.launcher"
    ]
    private static let shown: Set<String> = [
        "AXButton", "AXTextField", "AXTextArea", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXLink", "AXSlider",
        "AXComboBox", "AXStaticText", "AXCell", "AXRow", "AXTabGroup", "AXIncrementor", "AXDisclosureTriangle", "AXImage", "AXHeading",
        "AXMenuItem", "AXSwitch", "AXSearchField", "AXColorWell", "AXDateField", "AXTimeField", "AXDateTimeArea", "AXTab"
    ]
    private static let held = [
        kAXRoleAttribute, kAXTitleAttribute, kAXDescriptionAttribute, kAXHelpAttribute, kAXIdentifierAttribute, kAXValueAttribute, kAXEnabledAttribute,
        kAXChildrenAttribute, kAXSelectedAttribute, kAXPlaceholderValueAttribute
    ] as CFArray

    private struct Seen {
        var role = "", title = "", detail = "", help = "", mark = "", value = "", hint = ""
        var enabled = true, selected = false
        var children: [AXUIElement] = []
    }

    private static let corners = ["AXCloseButton": "close window", "AXMinimizeButton": "minimise window", "AXZoomButton": "zoom window", "AXFullScreenButton": "zoom window"]
    private static let gestures: Set<String> = ["press", "press_all", "select", "tap", "drag", "scroll", "key", "type", "fill", "menu", "write", "act"]
    private static let pressed: Set<String> = [
        "AXButton", "AXMenuButton", "AXMenuItem", "AXCheckBox", "AXRadioButton", "AXLink", "AXTab", "AXSwitch", "AXPopUpButton", "AXDisclosureTriangle"
    ]

    private static let silent: Set<String> = ["AXScrollBar", "AXSplitter", "AXValueIndicator", "AXBusyIndicator", "AXProgressIndicator", "AXScrollArea", "AXMenuBar", "AXRuler", "AXRulerMarker"]

    static var allowed: Bool { AXIsProcessTrusted() }

    static func ask() -> Bool {
        AXIsProcessTrustedWithOptions(["AXTrustedCheckOptionPrompt": true] as CFDictionary)
    }

    func run(_ order: [String: Any]) async -> [String: Any] {
        let text = { (key: String) in order[key] as? String ?? "" }
        if !text("app").isEmpty {
            lastUse[text("app")] = Date()
            if ["type", "write", "fill", "drag", "save", "act", "tap", "key", "menu", "press_all"].contains(text("do")) { touched.insert(text("app")) }
        }
        do {
            switch text("do") {
            case "allowed": return ["ok": true, "allowed": order["ask"] as? Bool == true ? Self.ask() : Self.allowed]
            case "find":
                var found = try find(text("app"))
                if Self.isLocked { found["locked"] = true }
                return found
            case "list": return ["ok": true, "lines": installed()]
            case "theirs": return ["ok": true, "windows": theirWindows()]
            case "their_window":
                guard Self.allowed else { throw Trouble(say: "accessibility") }
                return try theirText(text("app"))
            case "their_click":
                guard Self.allowed else { throw Trouble(say: "accessibility") }
                return try await clickTheirs(text("app"), text("text"), count: Int(text("count")) ?? 1)
            case "their_picture":
                guard let window = theirWindows().first(where: { $0["app"] as? String == text("app") })?["window"] as? Int else { throw Trouble(say: "this application shows no window now") }
                return ["ok": true, "image": try await MirrorScreen.picture(of: CGWindowID(window)).jpeg.base64EncodedString()]
            case "sketch":
                guard let image = Data(base64Encoded: text("image")) else { throw Trouble(say: "no image") }
                let made = await Task.detached(priority: .userInitiated) { Sketcher.sketch(image).flatMap { try? JSONEncoder().encode($0) } }.value
                guard let made, var told = try JSONSerialization.jsonObject(with: made) as? [String: Any] else { throw Trouble(say: "no subject in this picture") }
                told["ok"] = true
                return told
            case "screen":
                guard CGPreflightScreenCaptureAccess() else {
                    if order["ask"] as? Bool == true { CGRequestScreenCaptureAccess() }
                    throw Trouble(say: "screen")
                }
                return ["ok": true, "image": try await Self.screen().base64EncodedString()]
            case "settings":
                let pane = text("pane").isEmpty ? "Privacy_Accessibility" : text("pane")
                guard let page = URL(string: "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?\(pane)") else {
                    throw Trouble(say: "no settings page")
                }
                let shown = NSWorkspace.shared.open(page)
                Task { @MainActor in
                    for _ in 0..<40 {
                        askersComeHome(settings: true)
                        try? await Task.sleep(nanoseconds: 150_000_000)
                    }
                }
                return ["ok": shown, "lines": [String]()]
            case let known where MacSystem.orders.contains(known): return try await system.run(order)
            default: break
            }
            guard Self.allowed else { throw Trouble(say: "accessibility") }
            if text("do") == "locked" { return ["ok": true, "locked": Self.isLocked] }
            if text("do") == "folder" { return try await folder(text("text"), theirs: order["share"] as? Bool == true) }
            if text("do") == "paper" {
                let file = URL(fileURLWithPath: (text("text") as NSString).expandingTildeInPath)
                var folder = ObjCBool(false)
                guard FileManager.default.fileExists(atPath: file.path, isDirectory: &folder), !folder.boolValue || !file.pathExtension.isEmpty, let onShow else { return ["ok": false, "why": "nothing to show there"] }
                onShow(.paper(file))
                return ["ok": true, "where": "in the mirror"]
            }
            if Self.isLocked, !["quit", "hide", "allowed", "find", "list"].contains(text("do")) { return ["ok": false, "locked": true, "why": "the Mac is locked"] }
            if text("do") == "code" { return ["ok": true, "code": try await codeOf(text("site"), order["names"] as? [String] ?? [])] }
            let name = text("app")
            if isSettings(name), ["key", "type", "menu", "press_all"].contains(text("do")) { throw Trouble(say: "in the settings, use press, select, write or tap only") }
            if let running = opened[name], running.bundleIdentifier == OwnOffice.identity, ledger.owns(running.processIdentifier) {
                if text("do") == "show" { return ["ok": false, "later": true, "why": "it comes to their screen once it is saved"] }
                let words = ["press", "tap", "act"].contains(text("do")) ? (refs[name]?[text("ref")]).map { called(look($0)) } ?? "" : text("text")
                if ["key", "menu", "press", "tap", "act"].contains(text("do")), OwnOffice.leaves(text("do"), words) { throw Trouble(say: "save the document, then close this application with the action quit") }
            }
            acting.insert(name)
            defer {
                acting.remove(name)
                lastOrder[name] = Date()
            }
            if Self.gestures.contains(text("do")), order["awake"] as? Bool != false, let running = opened[name], !running.isActive, let window = try? front(name) {
                _ = MirrorAwake(running.processIdentifier, window, true)
                try await Task.sleep(nanoseconds: 40_000_000)
            }
            if ["tap", "drag"].contains(text("do")), text("ref").isEmpty, text("by") != "person", let last = lastSeen[name], let now = try? front(name), now != last {
                lastSeen[name] = now
                return ["ok": false, "why": "another window came in front since your last look, so this gesture was not made. The window now: " + (try see(name)).prefix(40).joined(separator: " / ")]
            }
            if text("do") == "show", text("face") != "theirs", let running = opened[name], let window = mine(name).first, let place = area(window), let onShow,
               !given.contains(name), !shared.contains(name), !borrowed.contains(name), stage.frame != nil, CGPreflightScreenCaptureAccess(), !Self.sealed.contains(running.bundleIdentifier ?? "") {
                onShow(.guest(name, running.icon, place.width / max(place.height, 1)))
                return ["ok": true, "where": "in the mirror", "lines": try see(name)]
            }
            switch text("do") {
            case "open": try await open(name, share: order["share"] as? Bool == true, page: text("text"))
            case "look":
                let view = try await MirrorScreen.picture(of: try front(name))
                pictured[name] = view.window
                return ["ok": true, "fits": true, "image": view.jpeg.base64EncodedString()]
            case "tap":
                let (window, at) = try aimed(name, order)
                try outOfTheSidebar(name, at)
                lastPoint = at
                let count = Int(text("count")) ?? 1, right = text("button") == "right", target = refs[name]?[text("ref")] ?? grids[name]?[text("ref")]
                if !right, count == 1, mayMakeAWindow(name, ["do": "press", "ref": text("ref")]) {
                    try await behindTheCurtain(name, after: { try await self.strikeBehind(name, window, at, target) }) {}
                } else {
                    try await strike(name, window, at, target, count: count, right: right)
                }
            case "drag":
                let start = Self.share(order, "x", "y"), end = Self.share(order, "x2", "y2")
                try outOfTheSidebar(name, start)
                try await MirrorScreen.drag(try app(name).processIdentifier, try front(name, pictured: true), from: start, to: end)
            case "scroll":
                let asked = Self.share(order, "x", "y"), at = (1...1000).contains(asked.x) && (1...1000).contains(asked.y) ? asked : CGPoint(x: 500, y: 500)
                try MirrorScreen.scroll(try app(name).processIdentifier, try front(name, pictured: true), at: at, lines: Int(text("lines")) ?? 5, across: false)
            case "see": break
            case "press", "select":
                let target = entrance(name, try element(name, text("ref")))
                guard let (window, at) = try await reach(name, target) else {
                    guard [kAXMenuItemRole, kAXMenuBarItemRole].contains(role(target)) else { throw Trouble(say: "this control is outside of what the window shows; scroll to it first") }
                    try press(target)
                    break
                }
                if window == (try? front(name)) { lastPoint = at }
                if mayMakeAWindow(name, order) {
                    try await behindTheCurtain(name, after: { try await self.strikeBehind(name, window, at, target) }) {}
                } else {
                    try await strike(name, window, at, target)
                }
            case "press_all":
                let wanted = try (order["refs"] as? [String] ?? []).map { try element(name, $0) }, labels = wanted.map { called(look($0)) }
                for (index, target) in wanted.enumerated() {
                    do {
                        guard called(look(target)) == labels[index] else { throw Trouble(say: "this control changed after the first presses") }
                        guard let (window, at) = try await reach(name, target) else { throw Trouble(say: "this control is outside of what the window shows") }
                        lastPoint = at
                        if index == 0 { try await strike(name, window, at, target) } else { try await MirrorScreen.tap(try app(name).processIdentifier, window, at: at, count: 1, right: false) }
                    } catch let trouble as Trouble {
                        guard index > 0 else { throw trouble }
                        try await Task.sleep(nanoseconds: 200_000_000)
                        return ["ok": true, "pressed": index, "why": trouble.say, "lines": try see(name)]
                    }
                    try await Task.sleep(nanoseconds: 45_000_000)
                }
            case "act":
                guard AXUIElementPerformAction(try element(name, text("ref")), text("action") as CFString) == .success else { throw Trouble(say: "this control does not do \(text("action")); it does \(actions(try element(name, text("ref"))).joined(separator: ", "))") }
            case "set":
                guard AXUIElementSetAttributeValue(try element(name, text("ref")), text("attribute") as CFString, text("text") as CFString) == .success else { throw Trouble(say: "this control does not take \(text("attribute"))") }
            case "save":
                if question(name) == nil { try await takeTheLead(name) }
                return ["ok": true, "file": try await save(name, as: text("text")), "lines": try see(name)]
            case "awake", "asleep":
                guard MirrorAwake(try app(name).processIdentifier, try front(name), text("do") == "awake") else { throw Trouble(say: "not possible on this macOS") }
            case "write": try await write(name, text("ref"), text("text"))
            case "fill":
                let start = firstCell(name, text("ref"))
                guard let cell = grids[name]?[start] else { throw Trouble(say: "no table with a cell \(start) in this window; look again") }
                let window = MirrorWindowOf(cell)
                try await asMine(name) { try key(try app(name).processIdentifier, "escape") }
                try await Task.sleep(nanoseconds: 90_000_000)
                if let place = area(cell), let frame = MirrorScreen.bounds(of: window), frame.contains(CGPoint(x: place.midX, y: place.midY)) {
                    let at = CGPoint(x: (place.midX - frame.minX) / frame.width * 1000, y: (place.midY - frame.minY) / frame.height * 1000)
                    lastPoint = at
                    try await MirrorScreen.tap(try app(name).processIdentifier, window, at: at, count: 1, right: false)
                }
                try await Task.sleep(nanoseconds: 180_000_000)
                try await asMine(name) { try fill(try app(name).processIdentifier, Figures.inTheirPoint((order["text"] as? String ?? "").trimmingCharacters(in: .newlines)) + "\n") }
                try await Task.sleep(nanoseconds: 300_000_000)
            case "type":
                let page = try await pageWithoutKeyboard(name), before = page.flatMap { value($0, kAXValueAttribute) as? String }, words = order["text"] as? String ?? ""
                try await asMine(name) { try fill(try app(name).processIdentifier, words) }
                if let page, !words.isEmpty {
                    for _ in 0..<10 where (value(page, kAXValueAttribute) as? String) == before { try await Task.sleep(nanoseconds: 90_000_000) }
                    if (value(page, kAXValueAttribute) as? String) == before { throw Trouble(say: "nothing was written: the page did not take the text; click in it, look, then type") }
                }
            case "key" where !mayMakeAWindow(name, order): try await asMine(name) { try key(try app(name).processIdentifier, text("text")) }
            case "key": try await behindTheCurtain(name) { try await asMine(name) { try key(try app(name).processIdentifier, text("text")) } }
            case "menu":
                if question(name) == nil { try await takeTheLead(name) }
                try await behindTheCurtain(name) { try await self.choose(menu: text("text"), of: name) }
            case "show", "hide":
                let running = try app(name)
                let guest = borrowed.contains(name)
                if text("do") == "show" {
                    running.unhide()
                    given.insert(name)
                    ledger.drop(running.processIdentifier)
                    giveBack(name, hide: false)
                    if !shared.contains(name), guest || stage.frame != nil { mine(name).forEach { bringBack($0) } }
                    try await putInFront(name, running)
                    let place = mine(name).first.flatMap(area).map { "\(Int($0.minX)),\(Int($0.minY)) \(Int($0.width))x\(Int($0.height))" } ?? "no window"
                    return ["ok": true, "where": "\(place), in front: \(running.isActive), hidden: \(running.isHidden)", "lines": try see(name)]
                } else {
                    given.remove(name)
                    if shared.contains(name) { return ["ok": true, "lines": [String]()] }
                    if guest || stage.frame != nil { mine(name).forEach(putAside) } else { running.hide() }
                }
                return ["ok": true, "lines": [String]()]
            case "quit":
                if let running = opened[name], ledger.owns(running.processIdentifier), !borrowed.contains(name), touched.contains(name), unsaved(running, of: name) { _ = try? await save(name, as: draft(running)) }
                let stuck = opened[name].map { ledger.owns($0.processIdentifier) && !borrowed.contains(name) && touched.contains(name) && unsaved($0, of: name) ? $0 : nil } ?? nil
                try leave(name)
                if let stuck { end(stuck, force: true) }
                return ["ok": true, "lines": [String]()]
            default: throw Trouble(say: "unknown order")
            }
            standGuard()
            if text("do") != "see" { try await Task.sleep(nanoseconds: 160_000_000) }
            if !given.contains(name), !shared.contains(name), borrowed.contains(name) || stage.frame != nil { mine(name).filter { !isAside($0) }.forEach(putAside) }
            if let running = opened[name], running.isHidden, !borrowed.contains(name), !given.contains(name), !shared.contains(name), stage.frame != nil, !windows(running).isEmpty, windows(running).allSatisfy(isAside) {
                await reveal(running)
                try await Task.sleep(nanoseconds: 60_000_000)
            }
            try await stayOnThePage(name)
            var lines = try see(name)
            for _ in 0..<(["open", "menu", "key", "press", "tap"].contains(text("do")) ? 14 : 0) where lines.count < 3 {
                try await Task.sleep(nanoseconds: 220_000_000)
                lines = try see(name)
            }
            lastSeen[name] = try? front(name)
            let at = lastPoint
            lastPoint = nil
            mirror(name, text("do"), at: at, writes: text("text"))
            return ["ok": true, "lines": lines, "at": at.map { [Double($0.x), Double($0.y)] } ?? [], "unsaved": opened[name].map { unsaved($0, of: name) } ?? false, "edited": mine(name).contains(where: edited)]
        } catch let trouble as Codes.Trouble {
            return ["ok": false, "why": trouble.rawValue]
        } catch let trouble as Trouble {
            return ["ok": false, "why": trouble.say]
        } catch {
            return ["ok": false, "why": error.localizedDescription]
        }
    }

    private static func screen() async throws -> Data {
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first(where: { $0.displayID == CGMainDisplayID() }) ?? content.displays.first else { throw Trouble(say: "no screen") }
        let own = content.applications.filter { $0.processID == ProcessInfo.processInfo.processIdentifier }
        let filter = SCContentFilter(display: display, excludingApplications: own, exceptingWindows: [])
        let how = SCStreamConfiguration()
        how.width = 1280
        how.height = 1280 * display.height / max(display.width, 1)
        how.showsCursor = true
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: how)
        guard let data = NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.8]) else { throw Trouble(say: "no picture") }
        return data
    }

    private let homes: [String]

    init(shelf: String? = nil) {
        homes = shelf.map { [$0] } ?? Self.usual
        AXUIElementSetMessagingTimeout(AXUIElementCreateSystemWide(), 1.5)
    }

    private static let usual = [
        "/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities", NSHomeDirectory() + "/Applications"
    ]

    private func installed() -> [String] {
        var names: Set<String> = []
        for home in homes {
            for item in (try? FileManager.default.contentsOfDirectory(atPath: home)) ?? [] {
                let url = URL(fileURLWithPath: home).appendingPathComponent(item)
                let inside = item.hasSuffix(".app") ? [url] : ((try? FileManager.default.contentsOfDirectory(at: url, includingPropertiesForKeys: nil)) ?? []).filter { $0.pathExtension == "app" }
                for app in inside { names.insert(FileManager.default.displayName(atPath: app.path).replacingOccurrences(of: ".app", with: "")) }
            }
        }
        return names.sorted { $0.localizedCaseInsensitiveCompare($1) == .orderedAscending }
    }

    private func inside(_ home: String) -> [URL] {
        let first = (try? FileManager.default.contentsOfDirectory(at: URL(fileURLWithPath: home), includingPropertiesForKeys: nil)) ?? []
        let deeper = first.filter { $0.pathExtension.isEmpty && $0.hasDirectoryPath }.flatMap { (try? FileManager.default.contentsOfDirectory(at: $0, includingPropertiesForKeys: nil)) ?? [] }
        return (first + deeper).filter { $0.pathExtension == "app" }
    }

    private func place(_ name: String) -> URL? {
        if name.contains("."), homes == Self.usual, let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: name) { return url }
        let wanted = name.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).replacingOccurrences(of: ".app", with: "")
        for home in homes {
            for url in inside(home) {
                let names = [url.deletingPathExtension().lastPathComponent, FileManager.default.displayName(atPath: url.path)] + spoken(url)
                if names.contains(where: { $0.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).replacingOccurrences(of: ".app", with: "") == wanted }) {
                    return url
                }
            }
        }
        return nearest(wanted)
    }

    private func nearest(_ wanted: String) -> URL? {
        guard wanted.count > 2 else { return nil }
        let words = Set(wanted.split(separator: " "))
        let near = homes.flatMap { inside($0) }.compactMap { url -> (URL, Int)? in
            let name = url.deletingPathExtension().lastPathComponent.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil), own = Set(name.split(separator: " "))
            guard name.count > 3 else { return nil }
            if wanted.hasPrefix(name + " ") { return (url, 100 + name.count) }
            return !words.isEmpty && words.isSubset(of: own) ? (url, 50 - own.count) : nil
        }.sorted { $0.1 > $1.1 }
        guard let best = near.first, near.count == 1 || near[1].1 < best.1 else { return nil }
        return best.0
    }

    private func spoken(_ url: URL) -> [String] {
        let folder = url.appendingPathComponent("Contents/Resources"), keys = ["CFBundleDisplayName", "CFBundleName"]
        var names: [String] = []
        if let table = NSDictionary(contentsOf: folder.appendingPathComponent("InfoPlist.loctable")) as? [String: Any] {
            for tongue in ["fr", "fr_FR", "en", "es", "pt", "pt_BR"] {
                let words = table[tongue] as? [String: Any] ?? [:]
                names += keys.compactMap { words[$0] as? String }
            }
        }
        for tongue in ["fr", "fr_FR", "French", "en", "es", "pt"] {
            let file = folder.appendingPathComponent("\(tongue).lproj/InfoPlist.strings")
            if let words = NSDictionary(contentsOf: file) as? [String: Any] { names += keys.compactMap { words[$0] as? String } }
        }
        return names
    }

    private func find(_ name: String) throws -> [String: Any] {
        guard let url = place(name), let id = Bundle(url: url)?.bundleIdentifier else { throw Trouble(say: "this application is not installed") }
        if Self.never.contains(id) { throw Trouble(say: "this application guards the system or secrets; SSME never drives it") }
        return ["ok": true, "id": id, "name": FileManager.default.displayName(atPath: url.path).replacingOccurrences(of: ".app", with: ""), "icon": Self.icon(of: url)]
    }

    private static func icon(of url: URL) -> String {
        let side = 96
        guard let sheet = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: side, pixelsHigh: side, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { return "" }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: sheet)
        NSWorkspace.shared.icon(forFile: url.path).draw(in: NSRect(x: 0, y: 0, width: side, height: side))
        NSGraphicsContext.restoreGraphicsState()
        return sheet.representation(using: .png, properties: [:])?.base64EncodedString() ?? ""
    }

    private func open(_ name: String, share: Bool, page: String) async throws {
        _ = try find(name)
        noticeTheFront()
        if theirFrontApp == nil { theirFrontApp = NSWorkspace.shared.frontmostApplication }
        if isSettings(name) { return try await openSettings(name, page) }
        let file = page.isEmpty ? nil : URL(fileURLWithPath: (page as NSString).expandingTildeInPath)
        if let file, !FileManager.default.fileExists(atPath: file.path) { throw Trouble(say: "no such file: \(page)") }
        if let known = opened[name], !known.isTerminated {
            guard let url = place(name) else { return }
            guard let file else { return try await wakeWindow(name, known, url) }
            _ = try await NSWorkspace.shared.open([file], withApplicationAt: url, configuration: Self.quietly(hidden: false))
            try await Task.sleep(nanoseconds: 900_000_000)
            return
        }
        guard let url = place(name) else { throw Trouble(say: "this application is not installed") }
        borrowed.remove(name)
        theirs[name] = []
        for _ in 0..<60 where NSRunningApplication.runningApplications(withBundleIdentifier: Bundle(url: url)?.bundleIdentifier ?? "").contains(where: { ending.contains($0.processIdentifier) && !$0.isTerminated }) { try await Task.sleep(nanoseconds: 100_000_000) }
        if let log = ProcessInfo.processInfo.environment["SSME_REHEARSE"] {
            let all = NSRunningApplication.runningApplications(withBundleIdentifier: Bundle(url: url)?.bundleIdentifier ?? "")
            note(log, "open", "\(name) fichier \(file?.lastPathComponent ?? "-") déjà \(all.map { "\($0.processIdentifier) fini \($0.isTerminated) à nous \(ledger.owns($0.processIdentifier)) actif \($0.isActive)" })")
        }
        if file == nil { await clearTheOldSheet(url) }
        if let id = Bundle(url: url)?.bundleIdentifier, let running = NSRunningApplication.runningApplications(withBundleIdentifier: id).first(where: { !$0.isTerminated && (id != OwnOffice.identity || ledger.owns($0.processIdentifier)) }) {
            if !ledger.owns(running.processIdentifier), Ledger.bears(running.processIdentifier), !isTaken(running) { ledger.add(running.processIdentifier) }
            if ledger.owns(running.processIdentifier), !isTaken(running) { return try await comeBack(name, running, url, file) }
            ledger.drop(running.processIdentifier)
            return try await join(name, running, share: share, file: file)
        }
        given.remove(name)
        _ = await stage.open()
        let before = NSWorkspace.shared.frontmostApplication
        let running = try await launch(url, file)
        if file == nil { try await firstWindow(running, url) }
        try await settle(name, running, before)
        let now = try await withTheFile(name, running, url, file)
        try await sayItAll(now)
    }

    private func launch(_ url: URL, _ file: URL?) async throws -> NSRunningApplication {
        final class Answer { var said: Result<NSRunningApplication, Error>? }
        let answer = Answer(), id = Bundle(url: url)?.bundleIdentifier ?? "", apart = id == OwnOffice.identity
        let already = Set(NSRunningApplication.runningApplications(withBundleIdentifier: id).map(\.processIdentifier))
        Task { @MainActor in
            do {
                if apart {
                    answer.said = .success(try await NSWorkspace.shared.openApplication(at: url, configuration: OwnOffice.configuration(for: url, opening: file)))
                    return
                }
                answer.said = .success(file == nil ? try await NSWorkspace.shared.openApplication(at: url, configuration: Self.windowless()) : try await NSWorkspace.shared.open([file!], withApplicationAt: url, configuration: Self.fresh()))
            } catch { answer.said = .failure(error) }
        }
        var noticed: Date?
        for _ in 0..<1200 {
            if case .failure(let error)? = answer.said { throw error }
            if let running = NSRunningApplication.runningApplications(withBundleIdentifier: id).first(where: { !$0.isTerminated && !already.contains($0.processIdentifier) }) {
                if noticed == nil {
                    noticed = Date()
                    ledger.add(running.processIdentifier)
                }
                if !running.isHidden { running.hide() }
                if answer.said != nil || running.isFinishedLaunching || Date().timeIntervalSince(noticed!) > 5 { return running }
            }
            try await Task.sleep(nanoseconds: 15_000_000)
        }
        throw Trouble(say: "this application did not start")
    }

    private func clearTheOldSheet(_ url: URL) async {
        guard let id = Bundle(url: url)?.bundleIdentifier, id != OwnOffice.identity else { return }
        for running in NSRunningApplication.runningApplications(withBundleIdentifier: id) where !running.isTerminated && ledger.owns(running.processIdentifier) && Self.writes(running) && !isTaken(running) {
            guard windows(running).contains(where: { value($0, kAXDocumentAttribute) != nil }) || unsaved(running) else { continue }
            end(running, force: true)
            for _ in 0..<300 where !running.isTerminated { try? await Task.sleep(nanoseconds: 15_000_000) }
        }
    }

    private func comeBack(_ name: String, _ running: NSRunningApplication, _ url: URL, _ file: URL?) async throws {
        _ = await stage.open()
        opened[name] = running
        given.remove(name)
        let before = NSWorkspace.shared.frontmostApplication
        windows(running).forEach(putAside)
        if let file {
            _ = try await NSWorkspace.shared.open([file], withApplicationAt: url, configuration: Self.quietly(hidden: true))
        } else if windows(running).isEmpty {
            try await stayHidden(running)
            try await askForAWindow(running, url)
        }
        try await settle(name, running, before)
        let now = try await withTheFile(name, running, url, file)
        try await sayItAll(now)
    }

    func meetTheMirror() {
        world.look = { [weak self] in self?.desk() ?? [] }
        world.picture = { id in
            guard CGPreflightScreenCaptureAccess(), let view = try? await MirrorScreen.picture(of: id) else { return nil }
            return NSImage(data: view.jpeg)
        }
    }

    private func desk() -> [DeskWindow] {
        let names = opened.keys.filter { !given.contains($0) && !shared.contains($0) }.sorted { (lastUse[$0] ?? .distantPast) < (lastUse[$1] ?? .distantPast) }
        world.opened(names.compactMap { name in opened[name]?.icon.map { (name, $0) } })
        guard let room = stage.frame else {
            readings = [:]
            return []
        }
        let draws = !CGPreflightScreenCaptureAccess()
        let shown = names.flatMap { name in
            mine(name).reversed().suffix(3).compactMap { window -> DeskWindow? in
                guard let place = area(window), room.contains(place.origin), place.width > 40, place.height > 30 else { return nil }
                return drawn(window, name, place, less: room.origin, parts: draws)
            }
        }
        readings = readings.filter { held in shown.contains { $0.id == held.key } }
        return shown
    }

    private final class Reading {
        var left: [(AXUIElement, Int)] = []
        var parts: [DeskPart] = []
        var whole: [DeskPart]?
    }

    private func drawn(_ window: AXUIElement, _ name: String, _ place: CGRect, less origin: CGPoint, parts wanted: Bool, kept: Bool = true) -> DeskWindow {
        let title = value(window, kAXTitleAttribute) as? String ?? "", id = MirrorWindowOf(window)
        var made = DeskWindow(id: id, app: name, title: title, place: place.offsetBy(dx: -origin.x, dy: -origin.y))
        guard wanted else { return made }
        let limit = Date().addingTimeInterval(0.14), pid = opened[name]?.processIdentifier, reading = kept ? readings[id] ?? Reading() : Reading()
        if kept { readings[id] = reading }
        if reading.left.isEmpty { reading.left = [(window, 0)] }
        let focus = pid.flatMap { value(AXUIElementCreateApplication($0), kAXFocusedUIElementAttribute) }.map { $0 as! AXUIElement }
        while Date() < limit, reading.parts.count < 320, let (element, depth) = reading.left.popLast() {
            let seen = look(element), secret = (value(element, kAXSubroleAttribute) as? String) == "AXSecureTextField"
            let kind: DeskPart.Kind? = switch seen.role {
            case "AXButton", "AXPopUpButton", "AXTab", "AXLink": .button
            case "AXMenuButton", "AXMenuItem": .menu
            case "AXTextField", "AXTextArea", "AXComboBox", "AXSearchField", "AXDateTimeArea", "AXDateField", "AXTimeField": .field
            case "AXStaticText", "AXHeading": .text
            case "AXRow", "AXCell": .row
            case "AXCheckBox", "AXRadioButton", "AXSwitch": .tick
            case "AXImage": .picture
            default: nil
            }
            var words = secret ? "" : kind == .field ? seen.value : called(seen)
            if kind == .row, !seen.children.isEmpty { words = "" }
            if kind == .button, words.count > 34 { words = "" }
            if let kind, let spot = area(element), place.intersects(spot) {
                reading.parts.append(DeskPart(kind: kind, words: String(words.prefix(400)), place: spot.offsetBy(dx: -place.minX, dy: -place.minY), on: seen.selected || kind == .tick && seen.value == "1", dim: !seen.enabled, writes: focus.map { CFEqual($0, element) } ?? false))
            }
            if depth < 26 { reading.left.append(contentsOf: seen.children.reversed().map { ($0, depth + 1) }) }
        }
        if reading.left.isEmpty || reading.parts.count >= 320 {
            reading.whole = reading.parts
            reading.parts = []
            reading.left = []
        }
        made.parts = (reading.whole ?? reading.parts).map { DeskPart(kind: $0.kind, words: $0.words, place: $0.place.offsetBy(dx: made.place.minX, dy: made.place.minY), on: $0.on, dim: $0.dim, writes: $0.writes) }
        return made
    }

    private func mirror(_ name: String, _ what: String, at share: CGPoint?, writes text: String) {
        world.says("\(name): \(what)", writes: ["type", "write", "fill"].contains(what) ? text : "")
        guard let share, let room = stage.frame, let window = try? front(name), let place = MirrorScreen.bounds(of: window) else { return }
        let point = CGPoint(x: place.minX - room.minX + place.width * share.x / 1000, y: place.minY - room.minY + place.height * share.y / 1000)
        world.moved(to: point, tapped: ["tap", "press", "select", "press_all", "fill"].contains(what))
    }

    private func reflectTheirs(_ window: AXUIElement, _ name: String, tapped point: CGPoint?) {
        guard world.watched, let place = area(window), let screen = MirrorScreen.others(than: 0).first(where: { $0.contains(CGPoint(x: place.midX, y: place.midY)) }) else { return }
        world.reflect(drawn(window, name, place, less: .zero, parts: true, kept: false), on: screen, tapped: point)
    }

    func sweep() {
        reaper?.invalidate()
        let timer = Timer(timeInterval: 20, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.closeTheIdle() } }
        RunLoop.main.add(timer, forMode: .common)
        reaper = timer
        let usher = Timer(timeInterval: 0.6, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self, Self.allowed else { return }
                self.askersComeHome(settings: !self.opened.keys.contains { self.isSettings($0) })
            }
        }
        RunLoop.main.add(usher, forMode: .common)
        guard Self.allowed else { return }
        for app in NSWorkspace.shared.runningApplications where app.activationPolicy == .regular && !ledger.owns(app.processIdentifier) && Ledger.bears(app.processIdentifier) { ledger.add(app.processIdentifier) }
        for pid in ledger.made.keys {
            guard let running = NSRunningApplication(processIdentifier: pid), !running.isTerminated, !opened.values.contains(where: { $0.processIdentifier == pid }) else { continue }
            if isTaken(running) { ledger.drop(pid) } else { end(running, force: true) }
        }
    }

    private func isTaken(_ running: NSRunningApplication) -> Bool {
        let theirs = MirrorScreen.theirs()
        let shown = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        return shown.contains { info in
            guard info[kCGWindowOwnerPID as String] as? pid_t == running.processIdentifier, info[kCGWindowLayer as String] as? Int == 0, let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds) else { return false }
            return place.width > 80 && place.height > 60 && theirs.contains { $0.insetBy(dx: 4, dy: 4).intersects(place) }
        }
    }

    private func closeTheIdle() {
        for (name, used) in lastUse where Date().timeIntervalSince(used) > 420 {
            lastUse[name] = nil
            if name == Self.folders, borrowed.contains(name), !acting.contains(name) { try? leave(name) }
            guard let running = opened[name], ledger.owns(running.processIdentifier), !given.contains(name), !borrowed.contains(name), !shared.contains(name), !acting.contains(name) else { continue }
            try? leave(name)
        }
        guard acting.isEmpty else { return }
        for pid in ledger.made.keys where !opened.values.contains(where: { $0.processIdentifier == pid }) {
            guard let running = NSRunningApplication(processIdentifier: pid), !running.isTerminated else {
                ledger.drop(pid)
                continue
            }
            if isTaken(running) { ledger.drop(pid) } else { end(running, force: true) }
        }
    }

    private static func fresh() -> NSWorkspace.OpenConfiguration {
        let how = quietly(hidden: true), desk = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme/desk")
        try? FileManager.default.createDirectory(at: desk, withIntermediateDirectories: true)
        how.arguments = ["-NSShowAppCentricOpenPanelInsteadOfUntitledFile", "NO", "-ApplePersistenceIgnoreState", "YES", "-NSNavLastRootDirectory", desk.path]
        return how
    }

    private func withTheFile(_ name: String, _ first: NSRunningApplication, _ url: URL, _ file: URL?) async throws -> NSRunningApplication {
        guard let file, first.bundleIdentifier != OwnOffice.identity else { return first }
        var running = first
        for _ in 0..<2 where windows(running).isEmpty {
            let before = NSWorkspace.shared.frontmostApplication
            if running.isTerminated {
                ledger.drop(running.processIdentifier)
                running = try await launch(url, file)
            } else {
                _ = try? await NSWorkspace.shared.open([file], withApplicationAt: url, configuration: Self.quietly(hidden: true))
            }
            try await settle(name, running, before)
        }
        try await bringTheFile(running, file)
        return running
    }

    private func bringTheFile(_ running: NSRunningApplication, _ file: URL) async throws {
        let stem = plain(file.deletingPathExtension().lastPathComponent), top = AXUIElementCreateApplication(running.processIdentifier)
        for _ in 0..<40 {
            if let window = windows(running).first(where: { ((value($0, kAXDocumentAttribute) as? String).flatMap { URL(string: $0)?.standardizedFileURL.path } == file.standardizedFileURL.path) || plain(value($0, kAXTitleAttribute) as? String ?? "").hasPrefix(stem) }) {
                if stage.frame != nil, !isAside(window) { putAside(window) }
                guard windows(running).count > 1 else { return }
                AXUIElementPerformAction(window, kAXRaiseAction as CFString)
                AXUIElementSetAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue)
                AXUIElementSetAttributeValue(top, kAXFocusedWindowAttribute as CFString, window)
                return
            }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
    }

    private static func windowless() -> NSWorkspace.OpenConfiguration {
        let how = fresh()
        how.appleEvent = NSAppleEventDescriptor(eventClass: AEEventClass(kCoreEventClass), eventID: AEEventID(0x6E6F6F70), targetDescriptor: nil, returnID: AEReturnID(kAutoGenerateReturnID), transactionID: AETransactionID(kAnyTransactionID))
        return how
    }

    private func firstWindow(_ running: NSRunningApplication, _ url: URL) async throws {
        for _ in 0..<250 where !running.isFinishedLaunching {
            if !running.isHidden { running.hide() }
            try await Task.sleep(nanoseconds: 20_000_000)
        }
        try await stayHidden(running)
        for _ in 0..<30 where windows(running).isEmpty { try await heldHidden(running, 20) }
        guard windows(running).isEmpty else { return }
        try await askForAWindow(running, url)
    }

    private func askForAWindow(_ running: NSRunningApplication, _ url: URL) async throws {
        if Self.makesDocuments(url), (try? newWindow(running)) != nil {
            for _ in 0..<60 where windows(running).isEmpty { try await heldHidden(running, 25) }
            if !windows(running).isEmpty { return }
        }
        _ = try await NSWorkspace.shared.openApplication(at: url, configuration: Self.quietly(hidden: true))
        for _ in 0..<20 where windows(running).isEmpty { try await heldHidden(running, 25) }
    }

    private static func makesDocuments(_ url: URL) -> Bool {
        let kinds = Bundle(url: url)?.object(forInfoDictionaryKey: "CFBundleDocumentTypes") as? [[String: Any]] ?? []
        return kinds.contains { $0["NSDocumentClass"] != nil && ($0["CFBundleTypeRole"] as? String) == "Editor" }
    }

    private func heldHidden(_ running: NSRunningApplication, _ milliseconds: Int) async throws {
        for _ in 0..<max(milliseconds / 5, 1) {
            if !running.isHidden { running.hide() }
            try await Task.sleep(nanoseconds: 5_000_000)
        }
    }

    private func heldDown(_ running: NSRunningApplication, _ milliseconds: Int) async throws {
        for _ in 0..<max(milliseconds / 5, 1) {
            running.hide()
            try await Task.sleep(nanoseconds: 5_000_000)
        }
    }

    private func stayHidden(_ running: NSRunningApplication) async throws {
        for _ in 0..<60 where !running.isHidden { try await heldHidden(running, 5) }
    }

    private static let births: Set<String> = [
        "create", "creer", "crear", "criar", "new document", "nouveau document", "open", "ouvrir", "abrir", "new", "nouveau", "choose", "choisir", "ok", "save", "enregistrer", "export", "exporter", "print", "imprimer", "duplicate", "dupliquer"
    ]

    private func mayMakeAWindow(_ name: String, _ order: [String: Any]) -> Bool {
        let text = { (key: String) in order[key] as? String ?? "" }
        switch text("do") {
        case "menu": return true
        case "key": return text("text").lowercased().contains("cmd+") && !["cmd+a", "cmd+c", "cmd+v", "cmd+x", "cmd+z", "cmd+b", "cmd+i", "cmd+u"].contains(text("text").lowercased())
        case "press", "act":
            guard let target = refs[name]?[text("ref")] else { return false }
            let seen = look(target)
            return seen.role == "AXMenuItem" || Self.births.contains(plain(called(seen)))
        default: return false
        }
    }

    private static let folders = "Finder"

    private func onTheirScreen(_ window: AXUIElement) -> Bool {
        guard let place = toldArea(window) else { return false }
        return MirrorScreen.theirs().contains { $0.intersects(place.insetBy(dx: 40, dy: 20)) }
    }

    private func sendHome(_ window: AXUIElement) {
        guard let home = MirrorScreen.theirs().first, let size = toldArea(window)?.size else { return }
        move(window, to: CGPoint(x: home.midX - min(size.width, home.width) / 2, y: home.minY + max(60, (home.height - size.height) / 3)))
    }

    private static let askers: Set<String> = ["universalAccessAuthWarn", "UserNotificationCenter", "SecurityAgent", "coreautha", "CoreServicesUIAgent", "LocalAuthenticationRemoteService"]

    private func askersComeHome(settings: Bool) {
        let shown = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        let screens = MirrorScreen.theirs()
        var done = Set<pid_t>()
        for info in shown {
            guard let owner = info[kCGWindowOwnerName as String] as? String, Self.askers.contains(owner) || settings && owner == "System Settings",
                  let pid = info[kCGWindowOwnerPID as String] as? pid_t, !done.contains(pid),
                  let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds),
                  place.width > 80, place.height > 60, !screens.contains(where: { $0.intersects(place) }) else { continue }
            done.insert(pid)
            guard let windows = value(AXUIElementCreateApplication(pid), kAXWindowsAttribute) as? [AXUIElement] else { continue }
            for window in windows where !onTheirScreen(window) {
                sendHome(window)
                AXUIElementPerformAction(window, kAXRaiseAction as CFString)
            }
        }
    }

    private func folderAtTheirs(_ place: URL, _ finder: NSRunningApplication) async throws -> [String: Any] {
        let kept = opened[Self.folders] == nil ? [] : mine(Self.folders)
        let before = windows(finder)
        guard let app = finder.bundleURL else { throw Trouble(say: "the Finder is not running") }
        let ask = NSWorkspace.OpenConfiguration()
        ask.activates = true
        _ = try await NSWorkspace.shared.open([place], withApplicationAt: app, configuration: ask)
        for beat in 0..<80 {
            let front = value(AXUIElementCreateApplication(finder.processIdentifier), kAXFocusedWindowAttribute).map { $0 as! AXUIElement }
            let fresh = windows(finder).first { one in !before.contains { CFEqual($0, one) } } ?? (beat > 6 ? front : nil)
            if let window = fresh {
                if !onTheirScreen(window) { sendHome(window) }
                if onTheirScreen(window) {
                    if kept.contains(where: { CFEqual($0, window) }) { theirs[Self.folders, default: []].append(window) }
                    AXUIElementPerformAction(window, kAXRaiseAction as CFString)
                    return ["ok": true, "where": "on their screen"]
                }
            }
            try await Task.sleep(nanoseconds: 40_000_000)
        }
        throw Trouble(say: "the window did not reach their screen")
    }

    private func folder(_ path: String, theirs atTheirs: Bool) async throws -> [String: Any] {
        let place = URL(fileURLWithPath: (path as NSString).expandingTildeInPath)
        var isFolder = ObjCBool(false)
        guard FileManager.default.fileExists(atPath: place.path, isDirectory: &isFolder), isFolder.boolValue else { throw Trouble(say: "no such folder") }
        guard !Self.isLocked else { throw Trouble(say: "locked") }
        guard let finder = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.finder").first else { throw Trouble(say: "the Finder is not running") }
        if atTheirs { return try await folderAtTheirs(place, finder) }
        if opened[Self.folders] != nil { try? leave(Self.folders) }
        acting.insert(Self.folders)
        defer { acting.remove(Self.folders) }
        try await join(Self.folders, finder, share: false, file: place)
        for _ in 0..<20 where !mine(Self.folders).allSatisfy(isAside) {
            mine(Self.folders).forEach(putAside)
            try await Task.sleep(nanoseconds: 15_000_000)
        }
        lastUse[Self.folders] = Date()
        return ["ok": true, "where": "in the mirror", "lines": (try? see(Self.folders)) ?? []]
    }

    private func writeInCell(_ name: String, _ cell: AXUIElement, _ text: String) async throws {
        guard let (window, at) = try await reach(name, cell) else { throw Trouble(say: "this cell is outside of what the window shows; scroll to it first") }
        let pid = try app(name).processIdentifier
        lastPoint = at
        try await asMine(name) { try key(pid, "escape") }
        try await Task.sleep(nanoseconds: 90_000_000)
        try await MirrorScreen.tap(pid, window, at: at, count: 1, right: false)
        try await Task.sleep(nanoseconds: 180_000_000)
        guard !text.isEmpty else { return try await asMine(name) { try key(pid, "delete") } }
        try await asMine(name) { try fill(pid, text.trimmingCharacters(in: .newlines) + "\n") }
        try await Task.sleep(nanoseconds: 260_000_000)
    }

    private func entrance(_ name: String, _ target: AXUIElement) -> AXUIElement {
        role(target) == kAXTableRole ? grids[name]?["A1"] ?? target : target
    }

    private func firstCell(_ name: String, _ ref: String) -> String {
        guard !ref.isEmpty else { return "A1" }
        guard ref == ref.lowercased(), let one = refs[name]?[ref] else { return ref.uppercased() }
        if role(one) == kAXTableRole { return "A1" }
        return grids[name]?.first { CFEqual($0.value, one) }?.key ?? ref.uppercased()
    }

    private func behindTheCurtain(_ name: String, after click: (() async throws -> Void)? = nil, _ work: () async throws -> Void) async throws {
        guard let running = opened[name], !borrowed.contains(name), !given.contains(name), !shared.contains(name), stage.frame != nil, !running.isHidden else {
            try await click?()
            return try await work()
        }
        let before = windows(running)
        try await click?()
        try await stayHidden(running)
        do { try await work() } catch {
            await reveal(running)
            throw error
        }
        for beat in 0..<120 {
            try await heldDown(running, 25)
            let now = windows(running)
            if beat > 5, now.contains(where: { one in !before.contains { CFEqual($0, one) } }) { break }
            let still = now.count == before.count && now.allSatisfy { one in before.contains { CFEqual($0, one) } }
            if beat > (click == nil ? 24 : 48), still { break }
        }
        var calm = 0
        for _ in 0..<100 where calm < 20 {
            let out = windows(running).filter { !isAside($0) } + strays(running)
            calm = out.isEmpty ? calm + 1 : 0
            out.forEach(putAside)
            Self.trace("rideau calme \(calm) AX \(windows(running).map { toldArea($0) ?? .zero })")
            try await heldDown(running, 25)
        }
        guard windows(running).allSatisfy(isAside) else { return }
        await reveal(running)
        try await Task.sleep(nanoseconds: 60_000_000)
    }

    private static func quietly(hidden: Bool) -> NSWorkspace.OpenConfiguration {
        let how = NSWorkspace.OpenConfiguration()
        how.activates = false
        how.hides = hidden
        how.addsToRecentItems = false
        return how
    }

    private func wakeWindow(_ name: String, _ running: NSRunningApplication, _ url: URL) async throws {
        guard windows(running).isEmpty else { return }
        let before = NSWorkspace.shared.frontmostApplication
        guard before?.processIdentifier != running.processIdentifier else { return }
        _ = await stage.open()
        if ledger.owns(running.processIdentifier) {
            try await stayHidden(running)
            try await askForAWindow(running, url)
        } else {
            _ = try await NSWorkspace.shared.openApplication(at: url, configuration: Self.quietly(hidden: true))
        }
        try await settle(name, running, before)
    }

    private func note(_ log: String, _ what: String, _ words: String) {
        let file = URL(fileURLWithPath: log).appendingPathComponent("notes.txt"), line = Data("\(Self.clock.string(from: Date())) \(what): \(words)\n".utf8)
        if let hand = try? FileHandle(forWritingTo: file) { hand.seekToEndOfFile(); hand.write(line); try? hand.close() } else { try? line.write(to: file) }
    }

    private func settle(_ name: String, _ running: NSRunningApplication, _ before: NSRunningApplication?) async throws {
        opened[name] = running
        watch(name, running)
        for beat in 0..<200 {
            try await heldHidden(running, 20)
            guard beat % 5 == 4 else { continue }
            if running.isFinishedLaunching {
                speakUp(running)
                if !windows(running).isEmpty { break }
            }
        }
        guard stage.frame != nil else { return }
        windows(running).forEach(putAside)
        try await Task.sleep(nanoseconds: 80_000_000)
        guard !windows(running).isEmpty, windows(running).allSatisfy(isAside) else { return }
        await reveal(running)
        try await Task.sleep(nanoseconds: 120_000_000)
        windows(running).filter { !isAside($0) }.forEach(putAside)
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == running.processIdentifier { before?.activate() }
    }

    private func isSettings(_ name: String) -> Bool {
        place(name).flatMap { Bundle(url: $0)?.bundleIdentifier } == Self.settings
    }

    private func openSettings(_ name: String, _ page: String) async throws {
        guard let url = MacSystem.page(page) else { throw Trouble(say: "give the page in text; there is \(MacSystem.pageNames)") }
        let running = NSRunningApplication.runningApplications(withBundleIdentifier: Self.settings).first { !$0.isTerminated }
        if let running, opened[name]?.processIdentifier != running.processIdentifier { throw Trouble(say: "the person has the settings open themselves now; leave them alone and say so") }
        given.remove(name)
        guard await stage.open() != nil else { throw Trouble(say: "the mirror screen is not available here, so the settings would show on the person's screen") }
        let before = NSWorkspace.shared.frontmostApplication
        let made = try await NSWorkspace.shared.open(url, configuration: Self.quietly(hidden: true))
        borrowed.remove(name)
        theirs[name] = []
        try await settle(name, made, before)
        try await Task.sleep(nanoseconds: 500_000_000)
        pages[name] = (page, title(name))
    }

    private func title(_ name: String) -> String {
        mine(name).first.flatMap { value($0, kAXTitleAttribute) as? String } ?? ""
    }

    private func stayOnThePage(_ name: String) async throws {
        guard let page = pages[name], opened[name] != nil, title(name) != page.title, !page.title.isEmpty else { return }
        try await openSettings(name, page.name)
        throw Trouble(say: "that led to another page of the settings, so I came back to \(page.name)")
    }

    private func sidebars(_ element: AXUIElement, _ depth: Int = 0) -> [AXUIElement] {
        let role = value(element, kAXRoleAttribute) as? String
        if role == "AXOutline" || (value(element, kAXSubroleAttribute) as? String) == "AXSearchField" { return [element] }
        return depth > 12 ? [] : (value(element, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap { sidebars($0, depth + 1) }
    }

    private func outOfTheSidebar(_ name: String, _ share: CGPoint) throws {
        guard pages[name] != nil, let frame = MirrorScreen.bounds(of: try front(name, pictured: true)) else { return }
        let at = CGPoint(x: frame.minX + frame.width * share.x / 1000, y: frame.minY + frame.height * share.y / 1000)
        let edge = mine(name).flatMap { sidebars($0) }.compactMap(area).map(\.maxX).max() ?? frame.maxX
        if at.x <= edge { throw Trouble(say: "only the page asked for may be used, not the list of pages") }
    }

    private static func share(_ order: [String: Any], _ x: String, _ y: String) -> CGPoint {
        func number(_ key: String) -> CGFloat { (order[key] as? NSNumber).map { CGFloat(truncating: $0) } ?? CGFloat(Double(order[key] as? String ?? "") ?? -1) }
        return CGPoint(x: number(x), y: number(y))
    }

    private func aimed(_ name: String, _ order: [String: Any]) throws -> (CGWindowID, CGPoint) {
        guard let ref = order["ref"] as? String, !ref.isEmpty else { return (try front(name, pictured: true), Self.share(order, "x", "y")) }
        let target = try element(name, ref), window = MirrorWindowOf(target)
        guard let place = area(target), let frame = MirrorScreen.bounds(of: window), place.width > 0, frame.width > 0 else { throw Trouble(say: "this control has no place on the screen") }
        let part = place.intersection(frame), spot = !frame.contains(CGPoint(x: place.midX, y: place.midY)) && part.width >= 14 && part.height >= 14 ? part : place
        let at = CGPoint(x: (spot.midX - frame.minX) / frame.width * 1000, y: (spot.midY - frame.minY) / frame.height * 1000)
        guard (0...1000).contains(at.x), (0...1000).contains(at.y) else { throw Trouble(say: "this control is outside of what the window shows; scroll to it first") }
        return (window, at)
    }

    private func front(_ name: String, pictured last: Bool = false) throws -> CGWindowID {
        let running = try app(name), own = mine(name)
        if last, let window = pictured[name], MirrorScreen.bounds(of: window) != nil { return window }
        let focused = value(AXUIElementCreateApplication(running.processIdentifier), kAXFocusedWindowAttribute)
        let chosen = own.first { window in focused.map { CFEqual($0, window) } ?? false } ?? own.first
        guard let chosen else { throw Trouble(say: "no window yet") }
        let window = MirrorWindowOf(chosen)
        guard window != 0 else { throw Trouble(say: "this window cannot be pictured") }
        return window
    }

    private func watch(_ name: String, _ running: NSRunningApplication) {
        standGuard()
        guard watchers[name] == nil else { return }
        var made: AXObserver?
        let told: AXObserverCallback = { _, element, _, held in
            guard let held else { return }
            let hand = Unmanaged<AppHand>.fromOpaque(held).takeUnretainedValue()
            MainActor.assumeIsolated { hand.arrived(element) }
        }
        guard AXObserverCreate(running.processIdentifier, told, &made) == .success, let made else { return }
        let top = AXUIElementCreateApplication(running.processIdentifier)
        guard AXObserverAddNotification(made, top, kAXWindowCreatedNotification as CFString, Unmanaged.passUnretained(self).toOpaque()) == .success else { return }
        CFRunLoopAddSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(made), .commonModes)
        watchers[name] = made
        speakUp(running)
    }

    private func speakUp(_ running: NSRunningApplication) {
        let top = AXUIElementCreateApplication(running.processIdentifier)
        AXUIElementSetMessagingTimeout(top, 0.25)
        for wish in ["AXManualAccessibility", "AXEnhancedUserInterface"] { AXUIElementSetAttributeValue(top, wish as CFString, kCFBooleanTrue) }
        AXUIElementSetMessagingTimeout(top, 0)
    }

    private func sayItAll(_ running: NSRunningApplication) async throws {
        guard running.bundleIdentifier?.hasPrefix("com.apple.iWork") == true || running.bundleIdentifier?.hasPrefix("com.apple.Keynote") == true else { return }
        func bare() -> Bool {
            windows(running).contains { window in
                let all = parts(window)
                return all.contains { role($0) == kAXScrollAreaRole } && !all.contains { ["AXLayoutArea", "AXLayoutItem", kAXTableRole, "AXTabGroup"].contains(role($0)) }
            }
        }
        let top = AXUIElementCreateApplication(running.processIdentifier)
        for turn in 0..<4 where bare() {
            AXUIElementSetAttributeValue(top, "AXEnhancedUserInterface" as CFString, kCFBooleanFalse)
            try await Task.sleep(nanoseconds: 60_000_000)
            speakUp(running)
            if let window = windows(running).first {
                _ = MirrorAwake(running.processIdentifier, MirrorWindowOf(window), true)
                AXUIElementSetAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue)
            }
            try await Task.sleep(nanoseconds: UInt64(180 + turn * 160) * 1_000_000)
        }
    }

    private func arrived(_ window: AXUIElement) {
        var pid: pid_t = 0
        guard AXUIElementGetPid(window, &pid) == .success else { return }
        if !acting.contains(Self.folders), NSRunningApplication(processIdentifier: pid)?.bundleIdentifier == "com.apple.finder" {
            theirs[Self.folders, default: []].append(window)
            Task { @MainActor in
                for _ in 0..<12 where !onTheirScreen(window) {
                    sendHome(window)
                    try? await Task.sleep(nanoseconds: 40_000_000)
                }
            }
            return
        }
        guard let name = opened.first(where: { $0.value.processIdentifier == pid })?.key else { return }
        if borrowed.contains(name), !acting.contains(name) {
            theirs[name, default: []].append(window)
        } else if !given.contains(name), !shared.contains(name), borrowed.contains(name) || stage.frame != nil {
            putAside(window)
        }
    }

    private func noticeTheFront() {
        guard fronts == nil else { return }
        fronts = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { [weak self] note in
            let pid = (note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication)?.processIdentifier
            MainActor.assumeIsolated { self?.cameForward(pid) }
        }
    }

    private func cameForward(_ pid: pid_t?) {
        guard let name = opened.first(where: { $0.value.processIdentifier == pid })?.key else {
            theirFrontApp = NSWorkspace.shared.frontmostApplication
            return
        }
        guard !given.contains(name), !borrowed.contains(name), !shared.contains(name) else { return }
        guard Self.pickedInTheDock else {
            theirFrontApp?.activate()
            return
        }
        given.insert(name)
        if let pid { ledger.drop(pid) }
        giveBack(name, hide: false)
        mine(name).forEach { bringBack($0) }
    }

    private static var pickedInTheDock: Bool {
        guard CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .leftMouseDown) < 1.2, let screen = NSScreen.screens.first else { return false }
        let at = NSEvent.mouseLocation, free = screen.visibleFrame
        return screen.frame.contains(at) && !free.contains(at) && at.y < free.maxY
    }

    private var kept: [String] { opened.keys.filter { !given.contains($0) && !shared.contains($0) } }

    private func standGuard() {
        stage.hold(kept.filter { !borrowed.contains($0) }.compactMap { opened[$0]?.processIdentifier })
        stage.gave(given.compactMap { opened[$0]?.processIdentifier })
        alertUntil = Date().addingTimeInterval(5)
        guard watchman == nil else { return }
        let timer = Timer(timeInterval: 0.025, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.patrol() } }
        RunLoop.main.add(timer, forMode: .common)
        watchman = timer
    }

    private func patrol() {
        guard !kept.isEmpty else {
            watchman?.invalidate()
            watchman = nil
            return
        }
        beats += 1
        guard let room = stage.frame else { return }
        let names = Dictionary(kept.compactMap { name in opened[name].map { ($0.processIdentifier, name) } }) { first, _ in first }
        for info in CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? [] {
            guard let pid = info[kCGWindowOwnerPID as String] as? pid_t, let name = names[pid], let bounds = info[kCGWindowBounds as String] as? NSDictionary,
                  let place = CGRect(dictionaryRepresentation: bounds), place.width > 30, place.height > 40, !room.contains(place.origin),
                  let id = info[kCGWindowNumber as String] as? CGWindowID else { continue }
            let window = (borrowed.contains(name) ? mine(name) : windows(opened[name]!)).first { MirrorWindowOf($0) == id }
            if borrowed.contains(name), window == nil { continue }
            escapes += 1
            Ledger.leaked(name, place, "while working")
            if !borrowed.contains(name) { opened[name]?.hide() }
            note("\(name) \(Int(place.width))x\(Int(place.height)) \(info[kCGWindowName as String] as? String ?? "")")
            if let window { putAside(window) }
            if window == nil || !isAside(window!) { if !borrowed.contains(name) { opened[name]?.hide() } }
        }
    }

    private func note(_ line: String) {
        let record = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme/escapes.txt"), text = Data("\(ISO8601DateFormatter().string(from: Date())) \(line)\n".utf8)
        if let file = try? FileHandle(forWritingTo: record) {
            _ = try? file.seekToEnd()
            try? file.write(contentsOf: text)
            try? file.close()
        } else {
            try? text.write(to: record)
        }
    }

    private func clear(after running: NSRunningApplication) async {
        for _ in 0..<50 where !running.isTerminated && !running.isHidden && windows(running).contains(where: isAside) { try? await Task.sleep(nanoseconds: 100_000_000) }
        stage.hold(kept.filter { !borrowed.contains($0) }.compactMap { opened[$0]?.processIdentifier })
        stage.gave(given.compactMap { opened[$0]?.processIdentifier })
        guard opened.isEmpty else { return }
        try? await Task.sleep(nanoseconds: 45_000_000_000)
        for _ in 0..<60 where leaving > 0 { try? await Task.sleep(nanoseconds: 100_000_000) }
        if opened.isEmpty { emptyTheRoom() }
    }

    private func emptyTheRoom() {
        guard let room = stage.frame else { return }
        let left = MirrorScreen.inside(room)
        stage.hold(Array(Set(left)))
        stage.close()
    }

    func rest() async {
        for (name, running) in opened where !given.contains(name) && !shared.contains(name) && unsaved(running, of: name) { _ = try? await save(name, as: draft(running)) }
        tidy()
    }

    func tidy() {
        for (name, running) in opened where !given.contains(name) && !shared.contains(name) {
            giveBack(name, hide: true)
            if borrowed.contains(name) {
                closeWhatIsOurs(name, running)
            } else {
                running.hide()
                if ledger.owns(running.processIdentifier) { running.forceTerminate() } else if !unsaved(running) { running.terminate() }
            }
        }
        for _ in 0..<20 where opened.contains(where: { !borrowed.contains($0.key) && !given.contains($0.key) && !$0.value.isTerminated && !$0.value.isHidden }) { usleep(50_000) }
        emptyTheRoom()
    }

    private func join(_ name: String, _ running: NSRunningApplication, share: Bool, file: URL?) async throws {
        opened[name] = running
        borrowed.insert(name)
        if share {
            shared.insert(name)
            return
        }
        _ = await stage.open()
        theirs[name] = windows(running).filter { !isAside($0) }
        if running.isHidden, stage.frame != nil {
            lent[name] = (theirs[name] ?? []).compactMap { window in area(window).map { (window, $0.origin) } }
            windows(running).forEach(putAside)
            await reveal(running)
            try await Task.sleep(nanoseconds: 250_000_000)
        }
        watch(name, running)
        if file == nil, let left = mine(name).first {
            putAside(left)
            return
        }
        if file == nil, let url = running.bundleURL {
            try await wakeWindow(name, running, url)
            if !mine(name).isEmpty { return }
        }
        do {
            try await quiet(running)
            if let file, let url = running.bundleURL {
                _ = try await NSWorkspace.shared.open([file], withApplicationAt: url, configuration: Self.quietly(hidden: false))
            } else {
                try newWindow(running)
            }
            for _ in 0..<(file == nil ? 30 : 100) {
                try await Task.sleep(nanoseconds: 60_000_000)
                let own = mine(name)
                if !own.isEmpty {
                    own.forEach(putAside)
                    return
                }
            }
            throw Trouble(say: "single")
        } catch {
            opened[name] = nil
            borrowed.remove(name)
            if (error as? Trouble)?.say == "busy" { throw error }
            throw Trouble(say: "single")
        }
    }

    private func parts(_ element: AXUIElement, _ depth: Int = 0) -> [AXUIElement] {
        let children = value(element, kAXChildrenAttribute) as? [AXUIElement] ?? []
        return depth > 9 ? children : children.flatMap { [$0] + parts($0, depth + 1) }
    }

    private func role(_ element: AXUIElement) -> String { value(element, kAXRoleAttribute) as? String ?? "" }

    private func edited(_ window: AXUIElement) -> Bool {
        value(window, kAXCloseButtonAttribute).map { value($0 as! AXUIElement, kAXEditedAttribute) as? Bool == true } ?? false
    }

    private func changed(_ window: AXUIElement) -> Bool {
        edited(window) || parts(window).contains { role($0) == kAXMenuButtonRole && ["edited", "modifie", "modificado", "editado", "bearbeitet"].contains(plain(called(look($0)))) }
    }

    private func nameField(_ window: AXUIElement) -> AXUIElement? {
        let fields = parts(window).filter { ["filename:", "nomdefichier:", "nomdufichier:", "nombredelarchivo:", "nomedoarquivo:"].contains(plain(called(look($0))).replacingOccurrences(of: " ", with: "")) && role($0) != kAXStaticTextRole }
        return fields.first { role($0) == kAXTextAreaRole } ?? fields.first
    }

    private func saveInOwnOffice(_ name: String, _ running: NSRunningApplication, _ target: URL, _ landed: (String) -> String?) async throws -> String {
        for _ in 0..<4 {
            guard let window = question(name), let field = nameField(window) else { break }
            AXUIElementPerformAction(window, kAXRaiseAction as CFString)
            AXUIElementSetAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue)
            AXUIElementSetAttributeValue(AXUIElementCreateApplication(running.processIdentifier), kAXFocusedWindowAttribute as CFString, window)
            if !running.isActive { _ = MirrorAwake(running.processIdentifier, MirrorWindowOf(window), true) }
            try await Task.sleep(nanoseconds: 180_000_000)
            for box in parts(window) where role(box) == kAXCheckBoxRole && plain(called(look(box))).contains("extension") && (value(box, kAXValueAttribute) as? NSNumber)?.intValue == 1 {
                AXUIElementPerformAction(box, kAXPressAction as CFString)
                try await Task.sleep(nanoseconds: 150_000_000)
            }
            AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, target.path as CFString)
            try await Task.sleep(nanoseconds: 200_000_000)
            if (value(field, kAXValueAttribute) as? String) != target.path {
                AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue)
                let sheet = MirrorWindowOf(window)
                if let spot = area(field), let frame = MirrorScreen.bounds(of: sheet), frame.contains(CGPoint(x: spot.midX, y: spot.midY)) {
                    let at = CGPoint(x: (spot.midX - frame.minX) / frame.width * 1000, y: (spot.midY - frame.minY) / frame.height * 1000)
                    try await MirrorScreen.tap(running.processIdentifier, sheet, at: at, count: 1, right: false)
                }
                try await Task.sleep(nanoseconds: 220_000_000)
                try await asMine(name) { try key(running.processIdentifier, "cmd+a") }
                try await asMine(name) { try type(running.processIdentifier, target.path) }
                try await Task.sleep(nanoseconds: 350_000_000)
            }
            let buttons = parts(window).filter { role($0) == kAXButtonRole }, right = (value(field, kAXValueAttribute) as? String) == target.path
            let wanted = right ? ["save", "enregistrer", "guardar", "salvar"] : ["cancel", "annuler", "cancelar"]
            guard let button = buttons.first(where: { wanted.contains(plain(called(look($0)))) }) else { break }
            AXUIElementPerformAction(button, kAXPressAction as CFString)
            guard right else { throw Trouble(say: "the name could not be written in the window that saves, so nothing was saved; it was cancelled") }
            for _ in 0..<50 {
                try await Task.sleep(nanoseconds: 130_000_000)
                if let done = landed(target.lastPathComponent) { return done }
                if let yes = formatKept(name, target.pathExtension.lowercased()) {
                    AXUIElementPerformAction(yes, kAXPressAction as CFString)
                    try await Task.sleep(nanoseconds: 400_000_000)
                }
            }
        }
        throw Trouble(say: "the document is still not saved")
    }

    private func question(_ name: String) -> AXUIElement? {
        let own = mine(name)
        let sheet = own.lazy.flatMap { self.value($0, kAXChildrenAttribute) as? [AXUIElement] ?? [] }.first { self.role($0) == kAXSheetRole }
        if let sheet { return sheet }
        if opened[name]?.bundleIdentifier == OwnOffice.identity { return own.first { nameField($0) != nil } }
        return own.first { window in
            value(window, kAXSubroleAttribute) as? String == kAXDialogSubrole && parts(window).contains { role($0) == kAXTextFieldRole }
        }
    }

    private func save(_ name: String, as wanted: String) async throws -> String {
        let running = try app(name), began = Date().addingTimeInterval(-1)
        let target = URL(fileURLWithPath: (wanted as NSString).expandingTildeInPath), folder = wanted.contains("/"), ending = target.pathExtension.lowercased()
        guard question(name) != nil || mine(name).contains(where: { value($0, kAXMinimizeButtonAttribute) != nil }) else { throw Trouble(say: "no document is open") }
        func file() -> String? { mine(name).lazy.compactMap { self.value($0, kAXDocumentAttribute) as? String }.first.flatMap { URL(string: $0)?.path } }
        func landed(_ title: String) -> String? {
            guard folder else { return file() }
            let place = target.deletingLastPathComponent(), stem = (title as NSString).deletingPathExtension
            let found = (try? FileManager.default.contentsOfDirectory(at: place, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
            return found.first { file in
                let fresh = ((try? file.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate ?? .distantPast) >= began
                return fresh && (file.lastPathComponent == title || file.deletingPathExtension().lastPathComponent == stem && (ending.isEmpty || file.pathExtension.lowercased() == ending))
            }?.path
        }
        if question(name) == nil, folder, let export = exporter(running, ending) {
            AXUIElementPerformAction(export, kAXPressAction as CFString)
            var agreed = 0
            let named = { self.question(name).map { self.parts($0).contains { self.role($0) == kAXTextFieldRole } } ?? false }
            for beat in 0..<60 where !named() {
                try await Task.sleep(nanoseconds: 150_000_000)
                guard beat % 8 == 6, agreed < 3, let asks = question(name) else { continue }
                agreed += 1
                try await agree(name, asks)
            }
        } else if question(name) == nil {
            let elsewhere = folder && file() != nil && file() != target.path
            try await asMine(name) { try key(running.processIdentifier, elsewhere ? "cmd+shift+alt+s" : "cmd+s") }
        }
        for _ in 0..<14 where question(name) == nil && (folder || file() == nil) && landed(target.lastPathComponent) == nil { try await Task.sleep(nanoseconds: 100_000_000) }
        if question(name) == nil, let done = landed(target.lastPathComponent) { return done }
        if question(name) == nil, folder, touched.contains(name), running.bundleIdentifier != OwnOffice.identity, let window = mine(name).first, let close = value(window, kAXCloseButtonAttribute) {
            guard changed(window) else { throw Trouble(say: "nothing was changed in this document yet, so it has nothing to save and it stays open; do the work in it first") }
            AXUIElementPerformAction(close as! AXUIElement, kAXPressAction as CFString)
            for _ in 0..<25 where question(name) == nil && landed(target.lastPathComponent) == nil { try await Task.sleep(nanoseconds: 100_000_000) }
        }
        if question(name) == nil, folder, let moved = try await moveThere(name, running, target) { return moved }
        guard let sheet = question(name) else { throw Trouble(say: "no question came to save this document; the menu that holds the file offers now: " + fileCommands(running).joined(separator: ", ")) }
        let own = running.bundleIdentifier == OwnOffice.identity
        if own, folder { return try await saveInOwnOffice(name, running, target, landed) }
        guard let field = parts(sheet).first(where: { (value($0, kAXIdentifierAttribute) as? String) == "saveAsNameTextField" }) ?? parts(sheet).first(where: { role($0) == kAXTextFieldRole || own && role($0) == kAXComboBoxRole }) else { throw Trouble(say: "nowhere to write the name") }
        let title = folder ? target.lastPathComponent : wanted
        if folder, !own {
            if let done = try await throughHome(name, running, sheet, field, target) { return done }
            try await go(name, running, target.deletingLastPathComponent().path)
        }
        if folder, !ending.isEmpty, !own { try await choose(ending, in: sheet) }
        for attempt in 1...6 {
            let stem = (title as NSString).deletingPathExtension, tail = (title as NSString).pathExtension
            let titled = attempt == 1 ? title : "\(stem) \(attempt)" + (tail.isEmpty ? "" : ".\(tail)")
            let written = own && folder ? target.deletingLastPathComponent().appendingPathComponent(titled).path : titled
            if !title.isEmpty { AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, written as CFString) }
            if own, (value(field, kAXValueAttribute) as? String) != written {
                AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue)
                try await asMine(name) {
                    try key(running.processIdentifier, "cmd+a")
                    try type(running.processIdentifier, written)
                }
                try await Task.sleep(nanoseconds: 250_000_000)
            }
            try await agree(name, sheet)
            var taken = false
            for _ in 0..<40 where !taken {
                try await Task.sleep(nanoseconds: 120_000_000)
                if question(name) == nil, let done = landed(titled) { return done }
                if question(name) == nil, let yes = formatKept(name, ending) {
                    AXUIElementPerformAction(yes, kAXPressAction as CFString)
                    try await Task.sleep(nanoseconds: 450_000_000)
                }
                if let doubt = doubt(over: sheet) {
                    let keeps = ending.isEmpty ? nil : parts(doubt).first { role($0) == kAXButtonRole && called(look($0)).lowercased().contains(".\(ending)") }
                    if let keeps {
                        AXUIElementPerformAction(keeps, kAXPressAction as CFString)
                    } else {
                        taken = true
                        let back = value(doubt, kAXCancelButtonAttribute) ?? parts(doubt).first { role($0) == kAXButtonRole }
                        if let back { AXUIElementPerformAction(back as! AXUIElement, kAXPressAction as CFString) }
                    }
                    try await Task.sleep(nanoseconds: 350_000_000)
                }
            }
            if !taken { break }
        }
        throw Trouble(say: "the document is still not saved")
    }

    private func formatKept(_ name: String, _ ending: String) -> AXUIElement? {
        let kinds = ["xlsx": "excel", "xls": "excel", "docx": "word", "doc": "word", "pptx": "powerpoint", "ppt": "powerpoint", "csv": "csv", "txt": "text", "html": "html", "rtf": "rich text"]
        guard !ending.isEmpty else { return nil }
        for window in mine(name) {
            let buttons = parts(window).filter { role($0) == kAXButtonRole && (value($0, kAXEnabledAttribute) as? Bool) != false }
            guard (2...6).contains(buttons.count), !parts(window).contains(where: { [kAXTextFieldRole, kAXTextAreaRole].contains(role($0)) }) else { continue }
            if let fit = buttons.first(where: { button in
                let said = plain(called(look(button)))
                return said.contains(".\(ending)") || (kinds[ending].map(said.contains) ?? false) && (said.contains("use") || said.contains("keep") || said.contains("utiliser") || said.contains("garder") || said.contains("conserver") || said.contains("usar") || said.contains("mant"))
            }) { return fit }
        }
        return nil
    }

    private func draft(_ running: NSRunningApplication) -> String {
        guard let ending = ["com.apple.iWork.Numbers": "numbers", "com.apple.iWork.Keynote": "key", "com.apple.iWork.Pages": "pages"][running.bundleIdentifier ?? ""] else { return "" }
        let shelf = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme/desk/drafts")
        try? FileManager.default.createDirectory(at: shelf, withIntermediateDirectories: true)
        return shelf.appendingPathComponent("draft \(Int(Date().timeIntervalSince1970)).\(ending)").path
    }

    private func takeTheLead(_ name: String) async throws {
        guard let running = opened[name], !borrowed.contains(name), !given.contains(name), !shared.contains(name), !isSettings(name), !running.isActive else { return }
        let top = AXUIElementCreateApplication(running.processIdentifier)
        func leads() -> Bool {
            guard let main = value(top, kAXMainWindowAttribute) else { return false }
            return windows(running).contains { CFEqual($0, main as! AXUIElement) } && (value(main as! AXUIElement, kAXMainAttribute) as? Bool) != false
        }
        for turn in 0..<6 {
            guard let window = mine(name).first else { return }
            if turn > 0, leads() { return }
            if running.isHidden, windows(running).allSatisfy(isAside) { await reveal(running) }
            _ = MirrorAwake(running.processIdentifier, MirrorWindowOf(window), true)
            AXUIElementPerformAction(window, kAXRaiseAction as CFString)
            AXUIElementSetAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue)
            AXUIElementSetAttributeValue(top, kAXFocusedWindowAttribute as CFString, window)
            try await Task.sleep(nanoseconds: 90_000_000)
        }
    }

    private func fileCommands(_ running: NSRunningApplication) -> [String] {
        guard let bar = value(AXUIElementCreateApplication(running.processIdentifier), kAXMenuBarAttribute) else { return [] }
        return items(bar as! AXUIElement).dropFirst(2).prefix(1).flatMap { items($0) }.compactMap { item in
            guard let title = value(item, kAXTitleAttribute) as? String, !title.isEmpty else { return nil }
            return title + ((value(item, kAXEnabledAttribute) as? Bool) == false ? " (disabled)" : "")
        }
    }

    private func fileCommand(_ running: NSRunningApplication, _ mark: String, _ names: [String]) -> AXUIElement? {
        guard let bar = value(AXUIElementCreateApplication(running.processIdentifier), kAXMenuBarAttribute) else { return nil }
        let every = items(bar as! AXUIElement).dropFirst(2).prefix(2).flatMap { items($0) }
        return every.first { (value($0, kAXIdentifierAttribute) as? String) == mark } ?? every.first { item in names.contains { plain(value(item, kAXTitleAttribute) as? String ?? "").hasPrefix($0) } }
    }

    private func moveThere(_ name: String, _ running: NSRunningApplication, _ target: URL) async throws -> String? {
        let place = target.deletingLastPathComponent(), ending = target.pathExtension.lowercased()
        func held() -> Set<String> { Set(((try? FileManager.default.contentsOfDirectory(atPath: place.path)) ?? []).filter { ($0 as NSString).pathExtension.lowercased() == ending }) }
        let before = held()
        guard let command = fileCommand(running, "moveDocument:", ["move to", "deplacer vers", "mover a", "mover para"]) else { return nil }
        let pressed = AXUIElementPerformAction(command, kAXPressAction as CFString)
        for _ in 0..<30 where question(name) == nil { try await Task.sleep(nanoseconds: 100_000_000) }
        let main = value(AXUIElementCreateApplication(running.processIdentifier), kAXMainWindowAttribute) != nil
        guard let asks = question(name) else { throw Trouble(say: "the document already lives elsewhere and « \(value(command, kAXTitleAttribute) as? String ?? "") » did not answer (\(pressed.rawValue), main window \(main), hidden \(running.isHidden), active \(running.isActive), windows \(windows(running).count))") }
        try await go(name, running, place.path)
        try await agree(name, asks)
        for _ in 0..<50 {
            try await Task.sleep(nanoseconds: 120_000_000)
            if question(name) == nil, let came = held().subtracting(before).first {
                return place.appendingPathComponent(came).path
            }
        }
        throw Trouble(say: "the document would not move to the folder asked")
    }

    private func exporter(_ running: NSRunningApplication, _ ending: String) -> AXUIElement? {
        let kinds = ["xlsx": "excel", "docx": "word", "pptx": "powerpoint", "pdf": "pdf", "csv": "csv", "epub": "epub", "rtf": "rich text", "txt": "plain text", "html": "html", "png": "image", "jpg": "image"]
        guard let kind = kinds[ending], let bar = value(AXUIElementCreateApplication(running.processIdentifier), kAXMenuBarAttribute) else { return nil }
        for entry in items(bar as! AXUIElement) {
            for item in items(entry) where plain(value(item, kAXTitleAttribute) as? String ?? "").hasPrefix("export") {
                let offered = items(item).filter { (value($0, kAXEnabledAttribute) as? Bool) != false }
                if let fit = offered.first(where: { plain(value($0, kAXTitleAttribute) as? String ?? "").contains(kind) }) { return fit }
            }
        }
        return nil
    }

    private func choose(_ ending: String, in sheet: AXUIElement, but place: AXUIElement? = nil) async throws {
        guard !["numbers", "pages", "key"].contains(ending) else { return }
        let kinds = ["html": ["web page", "page web", "html"], "htm": ["web page", "html"], "xlsx": ["excel"], "docx": ["word"], "pptx": ["powerpoint"], "txt": ["plain text", "texte"], "rtf": ["rich text", "rtf"], "pdf": ["pdf"], "csv": ["csv"]]
        let wanted = [".\(ending))", ".\(ending)"] + (kinds[ending] ?? [ending])
        for list in parts(sheet) where role(list) == kAXPopUpButtonRole && !(place.map { CFEqual($0, list) } ?? false) {
            let now = ((value(list, kAXValueAttribute) as? String) ?? "").lowercased()
            if wanted.contains(where: now.contains) { return }
            guard AXUIElementPerformAction(list, kAXPressAction as CFString) == .success else { continue }
            try await Task.sleep(nanoseconds: 220_000_000)
            let offered = items(list), fits = wanted.lazy.compactMap { word in offered.first { ((self.value($0, kAXTitleAttribute) as? String) ?? "").lowercased().contains(word) } }.first
            if let fits {
                AXUIElementPerformAction(fits, kAXPressAction as CFString)
                try await Task.sleep(nanoseconds: 260_000_000)
                return
            }
            if let menu = (value(list, kAXChildrenAttribute) as? [AXUIElement])?.first { AXUIElementPerformAction(menu, kAXCancelAction as CFString) }
            try await Task.sleep(nanoseconds: 120_000_000)
        }
    }

    private func doubt(over sheet: AXUIElement) -> AXUIElement? {
        parts(sheet).first { role($0) == kAXSheetRole && !parts($0).contains { self.role($0) == kAXTextFieldRole } }
    }

    private func agree(_ name: String, _ sheet: AXUIElement) async throws {
        let chosen = value(sheet, kAXDefaultButtonAttribute) ?? parts(sheet).last { role($0) == kAXButtonRole && (value($0, kAXEnabledAttribute) as? Bool) != false && (value($0, kAXIdentifierAttribute) as? String) == "OKButton" }
        if let chosen, try await handPress(name, chosen as! AXUIElement) { return }
        try await asMine(name) { try key(try app(name).processIdentifier, "return") }
    }

    private func besideList(_ sheet: AXUIElement, _ folder: String) -> AXUIElement? {
        guard let side = parts(sheet).first(where: { role($0) == "AXOutline" && "\(value($0, kAXIdentifierAttribute) as? String ?? "") \(called(look($0)))".lowercased().contains("sidebar") }) else { return nil }
        return parts(side).first { row in role(row) == kAXRowRole && parts(row).contains { role($0) == kAXStaticTextRole && plain(value($0, kAXValueAttribute) as? String ?? "") == folder } }
    }

    private func throughHome(_ name: String, _ running: NSRunningApplication, _ sheet: AXUIElement, _ field: AXUIElement, _ target: URL) async throws -> String? {
        var home = URL(fileURLWithPath: NSHomeDirectory()), mine = plain(FileManager.default.displayName(atPath: home.path))
        let others = ["Downloads", "Documents", "Desktop"].map { home.appendingPathComponent($0) }
        let lists = parts(sheet).filter { role($0) == kAXPopUpButtonRole }
        func shows(_ list: AXUIElement) -> String { plain((value(list, kAXValueAttribute) as? String ?? "").filter { !["\u{2068}", "\u{2069}"].contains(String($0)) }) }
        if let list = lists.first, shows(list) != mine, let row = besideList(sheet, mine) {
            if AXUIElementSetAttributeValue(row, kAXSelectedAttribute as CFString, kCFBooleanTrue) != .success { _ = try await handPress(name, row) }
            for _ in 0..<20 where shows(list) != mine { try await Task.sleep(nanoseconds: 80_000_000) }
            if shows(list) != mine {
                _ = try await handPress(name, row)
                for _ in 0..<20 where shows(list) != mine { try await Task.sleep(nanoseconds: 80_000_000) }
            }
        }
        Self.trace("\(name): saves in \(lists.first.map(shows) ?? "no list"), wants \(mine), beside \(besideList(sheet, mine) != nil), lists \(lists.count)")
        for list in lists.prefix(3) {
            if shows(list) != mine {
                guard try await handPress(name, list) else { continue }
                var row: AXUIElement?
                for _ in 0..<25 where row == nil {
                    try await Task.sleep(nanoseconds: 100_000_000)
                    let rows = items(list)
                    row = rows.first { plain(value($0, kAXTitleAttribute) as? String ?? "") == mine }
                    guard rows.count > 3, row == nil else { continue }
                    for other in others where row == nil {
                        let called = plain(FileManager.default.displayName(atPath: other.path))
                        row = rows.first { plain(value($0, kAXTitleAttribute) as? String ?? "") == called }
                        if row != nil { (home, mine) = (other, called) }
                    }
                    break
                }
                guard let row else {
                    AXUIElementPerformAction(list, kAXCancelAction as CFString)
                    try await Task.sleep(nanoseconds: 150_000_000)
                    continue
                }
                try await handPress(name, row)
                for _ in 0..<30 where shows(list) != mine { try await Task.sleep(nanoseconds: 80_000_000) }
            }
            guard shows(list) == mine else { continue }
            if !target.pathExtension.isEmpty { try await choose(target.pathExtension.lowercased(), in: sheet, but: list) }
            let mark = "\(target.deletingPathExtension().lastPathComponent) \(UUID().uuidString.prefix(6))"
            AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, "\(mark).\(target.pathExtension)" as CFString)
            try await Task.sleep(nanoseconds: 150_000_000)
            guard shows(list) == mine, (value(field, kAXValueAttribute) as? String)?.hasPrefix(mark) == true else { return nil }
            func held() -> Set<String> { Set((try? FileManager.default.contentsOfDirectory(atPath: home.path)) ?? []) }
            let before = held(), kind = target.pathExtension.lowercased()
            try await agree(name, sheet)
            for beat in 1...80 {
                try await Task.sleep(nanoseconds: 120_000_000)
                if beat % 14 == 0, let asks = question(name), let save = parts(asks).first(where: { (value($0, kAXIdentifierAttribute) as? String) == "OKButton" }), doubt(over: sheet) == nil, held().subtracting(before).isEmpty {
                    if (value(field, kAXValueAttribute) as? String)?.hasPrefix(mark) != true { AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, "\(mark).\(target.pathExtension)" as CFString) }
                    try await handPress(name, save)
                }
                if let yes = formatKept(name, target.pathExtension.lowercased()) { try await handPress(name, yes) }
                if let doubt = doubt(over: sheet), let back = parts(doubt).first(where: { role($0) == kAXButtonRole && ["cancel", "annuler", "cancelar"].contains(plain(called(look($0)))) }) {
                    AXUIElementPerformAction(back, kAXPressAction as CFString)
                    try await Task.sleep(nanoseconds: 300_000_000)
                    AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue)
                    AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, "\(mark).\(target.pathExtension)" as CFString)
                    continue
                }
                guard let came = held().subtracting(before).first(where: { !$0.hasPrefix(".") && (kind.isEmpty || ($0 as NSString).pathExtension.lowercased() == kind) }), question(name) == nil else { continue }
                try await Task.sleep(nanoseconds: 200_000_000)
                let made = home.appendingPathComponent(came), ending = made.pathExtension.isEmpty ? target.pathExtension : made.pathExtension
                let place = target.deletingPathExtension().appendingPathExtension(ending)
                if FileManager.default.fileExists(atPath: place.path) { _ = try FileManager.default.replaceItemAt(place, withItemAt: made) } else { try FileManager.default.moveItem(at: made, to: place) }
                return place.path
            }
            if let asks = question(name), let cancel = parts(asks).first(where: { (value($0, kAXIdentifierAttribute) as? String) == "CancelButton" }) { AXUIElementPerformAction(cancel, kAXPressAction as CFString) }
            throw Trouble(say: "the document is still not saved")
        }
        return nil
    }

    private func go(_ name: String, _ running: NSRunningApplication, _ folder: String) async throws {
        let goal = plain(URL(fileURLWithPath: folder).lastPathComponent), top = AXUIElementCreateApplication(running.processIdentifier)
        func arrived() -> Bool {
            guard let asks = question(name) else { return false }
            return parts(asks).contains { role($0) == kAXPopUpButtonRole && plain((value($0, kAXValueAttribute) as? String ?? "").trimmingCharacters(in: .whitespaces)) == goal }
        }
        func pathField() -> AXUIElement? {
            for window in windows(running) where (value(window, kAXSubroleAttribute) as? String) == kAXUnknownSubrole {
                if let field = parts(window).first(where: { [kAXTextFieldRole, kAXComboBoxRole].contains(role($0)) }) { return field }
            }
            guard let active = value(top, kAXFocusedUIElementAttribute) else { return nil }
            let field = active as! AXUIElement
            guard [kAXTextFieldRole, kAXComboBoxRole].contains(role(field)), (value(field, kAXIdentifierAttribute) as? String) != "saveAsNameTextField" else { return nil }
            return field
        }
        if let asks = question(name), let fold = parts(asks).first(where: { role($0) == kAXDisclosureTriangleRole && (value($0, kAXValueAttribute) as? NSNumber)?.intValue == 0 }) {
            AXUIElementPerformAction(fold, kAXPressAction as CFString)
            try await Task.sleep(nanoseconds: 700_000_000)
        }
        for way in ["cmd+shift+g", "/"] {
            if arrived() { return }
            if let asks = question(name), !running.isActive {
                _ = MirrorAwake(running.processIdentifier, MirrorWindowOf(asks), true)
                AXUIElementSetAttributeValue(top, kAXFocusedWindowAttribute as CFString, asks)
                let sheet = MirrorWindowOf(asks), named = parts(asks).first { (value($0, kAXIdentifierAttribute) as? String) == "saveAsNameTextField" }
                if let named, let spot = area(named), let frame = MirrorScreen.bounds(of: sheet), frame.contains(CGPoint(x: spot.midX, y: spot.midY)) {
                    let at = CGPoint(x: (spot.midX - frame.minX) / frame.width * 1000, y: (spot.midY - frame.minY) / frame.height * 1000)
                    try await MirrorScreen.tap(running.processIdentifier, sheet, at: at, count: 1, right: false)
                }
                try await Task.sleep(nanoseconds: 200_000_000)
            }
            try await asMine(name) { try key(running.processIdentifier, way) }
            for _ in 0..<20 where pathField() == nil { try await Task.sleep(nanoseconds: 90_000_000) }
            guard let field = pathField() else { continue }
            AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue)
            AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, folder as CFString)
            try await Task.sleep(nanoseconds: 450_000_000)
            if AXUIElementPerformAction(field, kAXConfirmAction as CFString) != .success { try await asMine(name) { try key(running.processIdentifier, "return") } }
            for _ in 0..<8 where !arrived() { try await Task.sleep(nanoseconds: 100_000_000) }
            if !arrived(), pathField() != nil { try await asMine(name) { try key(running.processIdentifier, "return") } }
            for _ in 0..<20 where !arrived() { try await Task.sleep(nanoseconds: 100_000_000) }
        }
        if arrived() { return }
        let asks = question(name)
        if let cancel = asks.flatMap({ value($0, kAXCancelButtonAttribute) }) ?? asks.flatMap({ parts($0).first { role($0) == kAXButtonRole && ["cancel", "annuler", "cancelar"].contains(plain(called(look($0)))) } }) {
            AXUIElementPerformAction(cancel as! AXUIElement, kAXPressAction as CFString)
        }
        throw Trouble(say: "the window that saves would not go to the folder asked, so nothing was saved anywhere; it was cancelled")
    }

    private static let players: Set<String> = ["com.apple.Music", "com.apple.TV", "com.apple.podcasts", "com.apple.Photos", "com.apple.iBooksX", "com.apple.AppStore", "com.spotify.client"]

    private static func writes(_ running: NSRunningApplication) -> Bool {
        if players.contains(running.bundleIdentifier ?? "") { return false }
        let kinds = running.bundleURL.flatMap { Bundle(url: $0)?.infoDictionary?["CFBundleDocumentTypes"] } as? [[String: Any]] ?? []
        return kinds.contains { $0["CFBundleTypeRole"] as? String == "Editor" }
    }

    private func unsaved(_ running: NSRunningApplication, of name: String? = nil) -> Bool {
        guard Self.writes(running) else { return false }
        return (name.map(mine) ?? windows(running)).contains { window in
            if let button = value(window, kAXCloseButtonAttribute), (value(button as! AXUIElement, kAXEditedAttribute) as? Bool) == true { return true }
            return value(window, kAXDocumentAttribute) == nil && (value(window, kAXSubroleAttribute) as? String) == kAXStandardWindowSubrole && value(window, kAXMinimizeButtonAttribute) != nil
        }
    }

    private func giveBack(_ name: String, hide: Bool) {
        guard let kept = lent.removeValue(forKey: name) else { return }
        if hide { opened[name]?.hide() }
        kept.forEach { move($0.window, to: $0.home) }
    }

    private func fill(_ pid: pid_t, _ text: String) throws {
        var piece = ""
        for letter in text {
            guard letter == "\t" || letter == "\n" else {
                piece.append(letter)
                continue
            }
            try type(pid, piece)
            piece = ""
            try key(pid, letter == "\t" ? "tab" : "return")
            usleep(30_000)
        }
        try type(pid, piece)
    }

    private func mine(_ name: String) -> [AXUIElement] {
        guard let running = opened[name] else { return [] }
        let kept = theirs[name] ?? [], own = windows(running).filter { window in !kept.contains { CFEqual($0, window) } }
        guard own.count > 1, let focused = value(AXUIElementCreateApplication(running.processIdentifier), kAXFocusedWindowAttribute) else { return own }
        return own.filter { CFEqual($0, focused) } + own.filter { !CFEqual($0, focused) }
    }

    private func actions(_ element: AXUIElement) -> [String] {
        var names: CFArray?
        return AXUIElementCopyActionNames(element, &names) == .success ? names as? [String] ?? [] : []
    }

    private func theirWindows() -> [[String: Any]] {
        let listed = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        let front = NSWorkspace.shared.frontmostApplication?.processIdentifier
        return listed.compactMap { info in
            guard (info[kCGWindowLayer as String] as? Int) == 0, let pid = info[kCGWindowOwnerPID as String] as? pid_t, pid != getpid(),
                  let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds), place.width > 80, place.height > 60,
                  !(stage.frame?.contains(place.origin) ?? false), let running = NSRunningApplication(processIdentifier: pid) else { return nil }
            var told: [String: Any] = [
                "app": running.localizedName ?? "", "id": running.bundleIdentifier ?? "", "window": info[kCGWindowNumber as String] as? Int ?? 0,
                "title": info[kCGWindowName as String] as? String ?? "", "front": pid == front, "place": Self.zone(place)
            ]
            if Self.allowed, pid == front, let window = theirFront(running), let file = value(window, kAXDocumentAttribute) as? String { told["file"] = URL(string: file)?.path ?? file }
            return told
        }
    }

    private static func zone(_ place: CGRect) -> String {
        let screens = MirrorScreen.others(than: 0)
        guard let number = screens.firstIndex(where: { $0.contains(CGPoint(x: place.midX, y: place.midY)) }) else { return "partly outside the screen" }
        let screen = screens[number], wide = place.width / screen.width, high = place.height / screen.height
        let across = (place.midX - screen.minX) / screen.width, down = (place.midY - screen.minY) / screen.height
        let side = wide > 0.8 ? "" : across < 0.38 ? "left" : across > 0.62 ? "right" : "middle", level = high > 0.7 ? "" : down < 0.38 ? "top" : down > 0.62 ? "bottom" : "centre"
        let spot = [level, side].filter { !$0.isEmpty }.joined(separator: " ")
        return "\(spot.isEmpty ? "whole screen" : spot), \(Int((min(wide, 1) * 100).rounded()))% wide by \(Int((min(high, 1) * 100).rounded()))% high" + (screens.count > 1 ? ", screen \(number + 1)" : "")
    }

    private func theirFront(_ running: NSRunningApplication) -> AXUIElement? {
        guard running.bundleIdentifier != OwnOffice.identity else { return nil }
        let own = running.localizedName.map { mine($0) } ?? []
        return windows(running).first { window in !own.contains { CFEqual($0, window) } && !isAside(window) }
    }

    private func theirText(_ name: String) throws -> [String: Any] {
        guard let running = NSWorkspace.shared.runningApplications.first(where: { $0.localizedName == name }), let id = running.bundleIdentifier else { throw Trouble(say: "this application is not running") }
        if Self.never.contains(id) { throw Trouble(say: "this application guards the system or secrets; SSME never reads it") }
        if running.bundleIdentifier == OwnOffice.identity { throw Trouble(say: "LibreOffice breaks when its window is read from outside; use the file of the document instead") }
        guard let window = theirFront(running) else { throw Trouble(say: "this application shows no window now") }
        var lines: [String] = []
        func walk(_ element: AXUIElement, _ depth: Int) {
            guard lines.count < 400, depth < 34 else { return }
            let seen = look(element)
            if (value(element, kAXSubroleAttribute) as? String) == "AXSecureTextField" { return }
            let words = [called(seen), seen.value].filter { !$0.isEmpty }
            if Self.shown.contains(seen.role), let first = words.first { lines.append("\(seen.role.dropFirst(2)) «\(first)»" + (words.count > 1 && words[1] != first ? " = \(words[1])" : "")) }
            seen.children.forEach { walk($0, depth + 1) }
        }
        walk(window, 0)
        reflectTheirs(window, name, tapped: nil)
        return ["ok": true, "title": value(window, kAXTitleAttribute) as? String ?? "", "file": (value(window, kAXDocumentAttribute) as? String).flatMap { URL(string: $0)?.path } ?? "", "lines": lines]
    }

    private func clickTheirs(_ name: String, _ wanted: String, count: Int) async throws -> [String: Any] {
        guard let running = NSWorkspace.shared.runningApplications.first(where: { $0.localizedName == name }) else { throw Trouble(say: "this application is not running") }
        guard !Self.never.contains(running.bundleIdentifier ?? ""), !Borrow.guardsTheMac(running.bundleIdentifier, running.localizedName) else {
            throw Trouble(say: "this window guards the Mac or its secrets; only the person clicks in it")
        }
        if running.bundleIdentifier == OwnOffice.identity { throw Trouble(say: "LibreOffice breaks when its window is read from outside; use the file of the document instead") }
        guard let window = theirFront(running) else { throw Trouble(say: "this application shows no window now") }
        var met: [(element: AXUIElement, exact: Bool)] = [], secret = false
        let sought = plain(wanted)
        func walk(_ element: AXUIElement, _ depth: Int) {
            guard met.count < 40, depth < 34 else { return }
            let seen = look(element)
            if (value(element, kAXSubroleAttribute) as? String) == "AXSecureTextField" { secret = true }
            let title = plain(called(seen))
            if Self.pressed.contains(seen.role) || seen.role == "AXTextField" || seen.role == "AXTextArea" || seen.role == "AXRow" || seen.role == "AXCell", !sought.isEmpty, seen.enabled, title == sought || title.hasPrefix(sought + " ") {
                met.append((element, title == sought))
            }
            seen.children.forEach { walk($0, depth + 1) }
        }
        walk(window, 0)
        if secret { throw Trouble(say: "this window asks for a password; only the person answers it") }
        let exact = met.filter(\.exact), found = exact.isEmpty ? met : exact
        guard let target = found.first?.element else { throw Trouble(say: "no \(wanted) can be clicked in this window; read it again and write the name exactly") }
        guard found.count == 1 else { throw Trouble(say: "\(found.count) controls are named \(wanted) in this window; name one that is alone") }
        guard let place = area(target), place.width > 1, place.height > 1 else { throw Trouble(say: "this control has no place on the screen") }
        reflectTheirs(window, name, tapped: CGPoint(x: place.midX, y: place.midY))
        let spent = try await Borrow.click(CGPoint(x: place.midX, y: place.midY), in: running, count: count)
        try await Task.sleep(nanoseconds: 250_000_000)
        var told = (try? theirText(name)) ?? ["ok": true, "lines": [String]()]
        told["spent"] = spent
        return told
    }

    private func codeOf(_ site: String, _ names: [String]) async throws -> String {
        guard await Codes.agreed(tr("fill the code you received for") + " " + site) else { throw Codes.Trouble.refused }
        for source in Codes.sources {
            guard let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: source) else { continue }
            let name = FileManager.default.displayName(atPath: url.path).replacingOccurrences(of: ".app", with: ""), before = opened[name] != nil
            let theirs = NSRunningApplication.runningApplications(withBundleIdentifier: source).first { !$0.isTerminated && !ledger.owns($0.processIdentifier) }
            if theirs == nil, !before { try await open(name, share: false, page: "") }
            defer { if theirs == nil, !before { try? leave(name) } }
            guard let running = theirs ?? opened[name] else { continue }
            for _ in 0..<10 {
                if let code = try? Codes.pick(from: rows(of: running), names: names) { return code }
                try await Task.sleep(nanoseconds: 700_000_000)
            }
            return try Codes.pick(from: rows(of: running), names: names)
        }
        throw Codes.Trouble.none
    }

    private func rows(of running: NSRunningApplication) -> [String] {
        var said: [String] = []
        let limit = Date().addingTimeInterval(1.2)
        func walk(_ element: AXUIElement, _ depth: Int) {
            guard said.count < 160, depth < 26, Date() < limit else { return }
            let seen = look(element), words = [called(seen), seen.value].filter { !$0.isEmpty }.joined(separator: " ")
            if words.count > 7, words.count < 700 { said.append(words) }
            seen.children.forEach { walk($0, depth + 1) }
        }
        windows(running).forEach { walk($0, 0) }
        return said
    }

    private func quiet(_ running: NSRunningApplication) async throws {
        if given.contains(where: { opened[$0]?.processIdentifier == running.processIdentifier }) { return }
        for _ in 0..<24 {
            if NSWorkspace.shared.frontmostApplication?.processIdentifier != running.processIdentifier { return }
            try await Task.sleep(nanoseconds: 500_000_000)
        }
        throw Trouble(say: "busy")
    }

    private func reveal(_ running: NSRunningApplication, _ line: Int = #line) async {
        if ProcessInfo.processInfo.environment["SSME_ORDERS"] != nil {
            let all = (CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as? [[String: Any]] ?? []).filter { $0[kCGWindowOwnerPID as String] as? pid_t == running.processIdentifier && $0[kCGWindowLayer as String] as? Int == 0 }.compactMap { info in (info[kCGWindowBounds as String] as? NSDictionary).flatMap { CGRect(dictionaryRepresentation: $0) } }.filter { $0.width > 60 && $0.height > 60 }
            Self.trace("montre \(running.localizedName ?? "") ligne \(line) AX \(windows(running).map { toldArea($0) ?? .zero }) serveur \(all)")
        }
        for beat in 0..<60 {
            let abroad = strays(running)
            if abroad.isEmpty { break }
            if beat % 12 == 11 { abroad.forEach(putAside) }
            if beat == 0 { Self.trace("attend l'arrivée, ligne \(line)") }
            if !running.isHidden { running.hide() }
            try? await Task.sleep(nanoseconds: 20_000_000)
        }
        guard strays(running).isEmpty else { return Self.trace("reste cachée, ligne \(line)") }
        running.unhide()
    }

    private static var isLocked: Bool {
        (CGSessionCopyCurrentDictionary() as? [String: Any])?["CGSSessionScreenIsLocked"] as? Bool == true
    }

    private func strays(_ running: NSRunningApplication) -> [AXUIElement] {
        guard let room = stage.frame else { return [] }
        let real = Dictionary((CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as? [[String: Any]] ?? []).compactMap { info -> (CGWindowID, CGRect)? in
            guard info[kCGWindowOwnerPID as String] as? pid_t == running.processIdentifier, let id = info[kCGWindowNumber as String] as? CGWindowID, let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds) else { return nil }
            return (id, place)
        }) { first, _ in first }
        return windows(running).filter { window in real[MirrorWindowOf(window)].map { $0.width > 1 && !room.insetBy(dx: -3, dy: -3).contains($0.origin) } ?? false }
    }

    private func still<T>(_ element: AXUIElement, _ work: () -> T) -> T {
        var pid: pid_t = 0
        AXUIElementGetPid(element, &pid)
        let top = AXUIElementCreateApplication(pid), lively = "AXEnhancedUserInterface" as CFString
        guard (value(top, lively as String) as? Bool) == true else { return work() }
        AXUIElementSetAttributeValue(top, lively, kCFBooleanFalse)
        defer { AXUIElementSetAttributeValue(top, lively, kCFBooleanTrue) }
        return work()
    }

    static func trace(_ words: String) {
        guard let log = ProcessInfo.processInfo.environment["SSME_ORDERS"] else { return }
        let clock = DateFormatter()
        clock.dateFormat = "HH:mm:ss.SSS"
        let file = URL(fileURLWithPath: log + ".trace.txt"), line = Data("\(clock.string(from: Date())) \(words)\n".utf8)
        if let hand = try? FileHandle(forWritingTo: file) { hand.seekToEndOfFile(); hand.write(line); try? hand.close() } else { try? line.write(to: file) }
    }

    private func putAside(_ window: AXUIElement) {
        if let room = stage.frame {
            move(window, to: CGPoint(x: room.minX + 24, y: room.minY + 40))
            guard let size = area(window)?.size, size.width > room.width - 48 || size.height > room.height - 80 else { return }
            var fits = CGSize(width: min(size.width, room.width - 48), height: min(size.height, room.height - 80))
            if let value = AXValueCreate(.cgSize, &fits) { _ = still(window) { AXUIElementSetAttributeValue(window, kAXSizeAttribute as CFString, value) } }
        } else if let screen = NSScreen.screens.first?.frame {
            move(window, to: CGPoint(x: screen.maxX - 1, y: screen.height - 1))
        }
    }

    private func putInFront(_ name: String, _ running: NSRunningApplication) async throws {
        if let url = running.bundleURL {
            let how = Self.quietly(hidden: false)
            how.activates = true
            _ = try? await NSWorkspace.shared.openApplication(at: url, configuration: how)
        }
        guard let screen = MirrorScreen.others(than: 0).first else { return }
        for _ in 0..<12 {
            try await Task.sleep(nanoseconds: 120_000_000)
            running.activate()
            let lost = mine(name).filter { window in area(window).map { !screen.insetBy(dx: -4, dy: -4).contains($0) } ?? false }
            if lost.isEmpty, running.isActive, !mine(name).isEmpty { break }
            lost.forEach { bringBack($0) }
        }
    }

    private func bringBack(_ window: AXUIElement, raise: Bool = true) {
        let screen = MirrorScreen.others(than: 0).first ?? CGRect(x: 0, y: 0, width: 1440, height: 900), size = area(window)?.size ?? CGSize(width: 800, height: 600)
        move(window, to: CGPoint(x: max(screen.minX + 12, screen.midX - size.width / 2), y: max(screen.minY + 40, screen.midY - size.height / 2)))
        if raise { AXUIElementPerformAction(window, kAXRaiseAction as CFString) }
    }

    private func move(_ window: AXUIElement, to point: CGPoint) {
        var place = point
        if let spot = AXValueCreate(.cgPoint, &place) { _ = still(window) { AXUIElementSetAttributeValue(window, kAXPositionAttribute as CFString, spot) } }
    }

    private func area(_ element: AXUIElement) -> CGRect? {
        guard let told = toldArea(element) else { return nil }
        let astray = slip(element)
        return astray == 0 ? told : told.offsetBy(dx: 0, dy: astray)
    }

    private func slip(_ element: AXUIElement) -> CGFloat {
        var pid: pid_t = 0
        guard AXUIElementGetPid(element, &pid) == .success, opened.values.contains(where: { $0.processIdentifier == pid && $0.bundleIdentifier == OwnOffice.identity }) else { return 0 }
        let kind = role(element)
        guard ![kAXWindowRole, kAXSheetRole, kAXApplicationRole, kAXMenuBarRole, kAXMenuBarItemRole, kAXMenuRole, kAXMenuItemRole].contains(kind) else { return 0 }
        if kind != kAXGroupRole, let above = value(element, kAXParentAttribute), role(above as! AXUIElement) == kAXWindowRole { return 0 }
        let id = MirrorWindowOf(element)
        if let known = slips[id], Date().timeIntervalSince(known.when) < 0.6 { return known.by }
        guard let frame = MirrorScreen.bounds(of: id) else { return 0 }
        let by = OwnOffice.astray(frame, on: stage.frame)
        slips[id] = (by, Date())
        return by
    }

    private func toldArea(_ element: AXUIElement) -> CGRect? {
        guard let at = value(element, kAXPositionAttribute), let big = value(element, kAXSizeAttribute) else { return nil }
        var origin = CGPoint.zero, size = CGSize.zero
        guard AXValueGetValue(at as! AXValue, .cgPoint, &origin), AXValueGetValue(big as! AXValue, .cgSize, &size) else { return nil }
        return CGRect(origin: origin, size: size)
    }

    private func isAside(_ window: AXUIElement) -> Bool {
        guard let place = area(window) else { return false }
        if let room = stage.frame, room.contains(place.origin) { return true }
        return NSScreen.screens.first.map { place.minX >= $0.frame.maxX - 2 && place.minY >= $0.frame.height - 3 } ?? false
    }

    private func newWindow(_ running: NSRunningApplication) throws {
        let top = AXUIElementCreateApplication(running.processIdentifier)
        guard let bar = value(top, kAXMenuBarAttribute) else { throw Trouble(say: "single") }
        for entry in items(bar as! AXUIElement).dropFirst(2) {
            for item in items(entry) where (value(item, "AXMenuItemCmdChar") as? String)?.uppercased() == "N" && (value(item, "AXMenuItemCmdModifiers") as? NSNumber)?.intValue == 0 {
                if (value(item, kAXEnabledAttribute) as? Bool) != false, AXUIElementPerformAction(item, kAXPressAction as CFString) == .success { return }
            }
        }
        let files = ["fichier", "file", "archivo", "ficheiro", "ablage"], news = ["nouveau", "nouvelle", "new", "nuevo", "nueva", "novo", "nova", "neu"]
        for entry in items(bar as! AXUIElement) where files.contains(plain(value(entry, kAXTitleAttribute) as? String ?? "")) {
            for item in items(entry) {
                let title = plain(value(item, kAXTitleAttribute) as? String ?? "")
                if news.contains(where: { title == $0 || title.hasPrefix($0 + " ") }), (value(item, kAXEnabledAttribute) as? Bool) != false {
                    if AXUIElementPerformAction(item, kAXPressAction as CFString) == .success { return }
                }
            }
        }
        throw Trouble(say: "single")
    }

    private func asMine<T>(_ name: String, _ work: () throws -> T) async throws -> T {
        let running = try app(name)
        try await quiet(running)
        guard borrowed.contains(name), !(theirs[name] ?? []).isEmpty, let own = mine(name).first else { return try work() }
        let top = AXUIElementCreateApplication(running.processIdentifier), before = value(top, kAXMainWindowAttribute)
        AXUIElementSetAttributeValue(own, kAXMainAttribute as CFString, kCFBooleanTrue)
        AXUIElementSetAttributeValue(top, kAXFocusedWindowAttribute as CFString, own)
        guard let now = value(top, kAXMainWindowAttribute), CFEqual(now, own) else { throw Trouble(say: "this window cannot take the keyboard without disturbing the person; use press and write") }
        defer { if let before, !CFEqual(before, own) { AXUIElementSetAttributeValue(before as! AXUIElement, kAXMainAttribute as CFString, kCFBooleanTrue) } }
        return try work()
    }

    private func closeWhatIsOurs(_ name: String, _ running: NSRunningApplication) {
        let ours = mine(name).filter(isAside)
        for window in ours { if let button = value(window, kAXCloseButtonAttribute) { AXUIElementPerformAction(button as! AXUIElement, kAXPressAction as CFString) } }
        guard !ours.isEmpty else { return }
        leaving += 1
        Task { @MainActor in
            defer { leaving -= 1 }
            for _ in 0..<40 {
                try? await Task.sleep(nanoseconds: 100_000_000)
                if !windows(running).contains(where: { one in ours.contains { CFEqual($0, one) } }) { return }
            }
            if !running.isActive, running.bundleIdentifier != "com.apple.finder" { running.hide() }
        }
    }

    private func leave(_ name: String) throws {
        let running = try app(name), guest = borrowed.contains(name)
        if !running.isActive, let window = try? front(name) { _ = MirrorAwake(running.processIdentifier, window, false) }
        if guest {
            closeWhatIsOurs(name, running)
        } else if running.isHidden || !given.contains(name) {
            if touched.contains(name), unsaved(running) { running.hide() } else { end(running) }
        }
        touched.remove(name)
        if name != Self.folders, let watcher = watchers.removeValue(forKey: name) { CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(watcher), .commonModes) }
        giveBack(name, hide: true)
        shared.remove(name)
        opened[name] = nil
        pages[name] = nil
        pictured[name] = nil
        given.remove(name)
        Task { await clear(after: running) }
        refs[name] = nil
        theirs[name] = nil
        borrowed.remove(name)
    }

    private func end(_ running: NSRunningApplication, force: Bool = false) {
        let asks = running.bundleIdentifier == OwnOffice.identity || Self.writes(running)
        if ledger.owns(running.processIdentifier) { running.hide() }
        if ledger.owns(running.processIdentifier), force || asks { running.forceTerminate() } else { running.terminate() }
        guard ledger.owns(running.processIdentifier) else { return }
        ending.insert(running.processIdentifier)
        Task { @MainActor in
            defer { ending.remove(running.processIdentifier) }
            for turn in 0..<3 {
                for _ in 0..<200 where !running.isTerminated {
                    if let (_, place) = Ledger.abroad([running.processIdentifier]).first {
                        running.hide()
                        running.forceTerminate()
                        Ledger.leaked(running.localizedName ?? "", place, "while closing")
                    }
                    try? await Task.sleep(nanoseconds: 10_000_000)
                }
                if running.isTerminated { break }
                guard !opened.values.contains(where: { $0.processIdentifier == running.processIdentifier }), ledger.owns(running.processIdentifier) else { return }
                if turn == 1, force || !Self.writes(running) { running.forceTerminate() } else { running.terminate() }
            }
            if running.isTerminated { ledger.drop(running.processIdentifier) } else { running.hide() }
        }
    }

    private func app(_ name: String) throws -> NSRunningApplication {
        guard let running = opened[name], !running.isTerminated else { throw Trouble(say: "open this application first") }
        return running
    }

    private func value(_ element: AXUIElement, _ name: String) -> AnyObject? {
        var out: AnyObject?
        return AXUIElementCopyAttributeValue(element, name as CFString, &out) == .success ? out : nil
    }

    private func windows(_ running: NSRunningApplication) -> [AXUIElement] {
        let top = AXUIElementCreateApplication(running.processIdentifier)
        let listed = (value(top, kAXWindowsAttribute) as? [AXUIElement] ?? []).filter { role($0) != kAXApplicationRole }
        guard listed.isEmpty else { return listed }
        var others: [AXUIElement] = []
        for mark in [kAXMainWindowAttribute, kAXFocusedWindowAttribute] {
            guard let one = value(top, mark), CFGetTypeID(one) == AXUIElementGetTypeID(), role(one as! AXUIElement) == kAXWindowRole, MirrorWindowOf(one as! AXUIElement) != 0, !others.contains(where: { CFEqual($0, one) }) else { continue }
            others.append(one as! AXUIElement)
        }
        return others
    }

    private func look(_ element: AXUIElement) -> Seen {
        var out: CFArray?
        guard AXUIElementCopyMultipleAttributeValues(element, Self.held, AXCopyMultipleAttributeOptions(), &out) == .success, let found = out as? [AnyObject], found.count == 10 else { return Seen() }
        func words(_ index: Int) -> String {
            if let text = found[index] as? String { return String(text.prefix(600)) }
            if let number = found[index] as? NSNumber { return number.stringValue }
            if let day = found[index] as? Date { return Self.clock.string(from: day) }
            return ""
        }
        var seen = Seen(role: words(0), title: words(1), detail: words(2), help: words(3), mark: words(4), value: words(5), hint: words(9))
        seen.enabled = (found[6] as? NSNumber)?.boolValue ?? true
        seen.selected = (found[8] as? NSNumber)?.boolValue ?? false
        seen.children = found[7] as? [AXUIElement] ?? []
        return seen
    }

    private func called(_ seen: Seen) -> String {
        let mark = seen.mark.hasPrefix("_NS:") ? "" : seen.mark
        return [seen.title, seen.detail, seen.role == "AXStaticText" ? seen.value : "", seen.hint, seen.help, mark].first { !$0.isEmpty } ?? ""
    }

    private func texts(_ element: AXUIElement, _ depth: Int = 0) -> [String] {
        let seen = look(element)
        if seen.role == "AXStaticText" || seen.role == "AXTextField" || seen.role == "AXImage" { return [called(seen), seen.role == "AXStaticText" ? "" : seen.value].filter { !$0.isEmpty } }
        return depth > 4 ? [] : seen.children.prefix(12).flatMap { texts($0, depth + 1) }
    }

    private func see(_ name: String) throws -> [String] {
        let running = try app(name)
        var lines: [String] = [], found: [String: AXUIElement] = [:], frame = CGRect.zero, popovers: [AXUIElement] = [], written = ("", CGRect.zero)
        grids[name] = [:]
        let asking = question(name)
        var asked = false
        func walk(_ element: AXUIElement, _ depth: Int) {
            guard lines.count < 420, depth < 30 else { return }
            let seen = look(element), enters = asking.map { CFEqual(element, $0) } ?? false
            if enters { asked = true }
            defer { if enters { asked = false } }
            if asked, ["AXSplitGroup", "AXBrowser"].contains(seen.role) { return }
            if seen.role == kAXTableRole, let drawn = grid(name, element, seen, &found) {
                lines += drawn
                return
            }
            if pages[name] != nil, seen.role == "AXSearchField" || seen.role == "AXOutline" && (area(element).map { $0.minX < frame.minX + 60 } ?? true) { return }
            if seen.role == kAXWindowRole || seen.role == kAXSheetRole || seen.role == "AXDialog" || seen.role == "AXPopover" {
                if seen.role == "AXPopover" { popovers.append(element) }
                lines.append("[\(seen.role.dropFirst(2))] \(seen.title)")
            } else if Self.shown.contains(seen.role) || (["AXGroup", "AXList", "AXUnknown", "AXLayoutItem"].contains(seen.role) && !(seen.detail + seen.title).isEmpty) {
                var title = called(seen)
                if seen.role == "AXStaticText", !title.isEmpty, let place = area(element) { written = (title, place) }
                if seen.role == "AXButton", title.isEmpty || title.hasPrefix("this button also has"), let kind = Self.corners[value(element, kAXSubroleAttribute) as? String ?? ""] { title = kind }
                if title.isEmpty, Self.pressed.contains(seen.role) || seen.role == "AXDateTimeArea" {
                    if let place = area(element), abs(place.midY - written.1.midY) < 12, place.minX >= written.1.maxX - 4, !written.0.isEmpty, written.0.count < 50 {
                        title = "beside \(written.0)"
                    } else if Self.pressed.contains(seen.role), let spot = placed(element, in: frame) {
                        title = "no name, at x \(spot.0) y \(spot.1)"
                    }
                }
                let whole = seen.role == "AXRow" || seen.role == "AXCell"
                if whole, title.isEmpty { title = texts(element).prefix(6).joined(separator: " | ") }
                if !(title.isEmpty && seen.value.isEmpty) || seen.role == "AXTextArea" || seen.role == "AXTextField" || seen.role == "AXCell" {
                    let ref = "a\(found.count + 1)"
                    found[ref] = element
                    let held = seen.value.isEmpty || seen.value == title ? "" : " = \(Figures.read(seen.value))"
                    lines.append("\(ref) \(seen.role.dropFirst(2)) «\(title)»\(held)\(seen.selected ? " (selected)" : "")\(seen.enabled ? "" : " (disabled)")")
                }
                if whole, !title.isEmpty, seen.children.allSatisfy({ !["AXButton", "AXCheckBox", "AXPopUpButton", "AXTextField", "AXCell"].contains(value($0, kAXRoleAttribute) as? String ?? "") }) { return }
            } else if !seen.value.isEmpty, !Self.silent.contains(seen.role) {
                let ref = "a\(found.count + 1)"
                found[ref] = element
                lines.append("\(ref) \(seen.role.dropFirst(2)) «\(called(seen))» = \(seen.value)")
            } else if let text = value(element, kAXNumberOfCharactersAttribute) as? Int, text > 0 {
                let ref = "a\(found.count + 1)"
                found[ref] = element
                lines.append("\(ref) \(seen.role.dropFirst(2)) «\(called(seen))» = \(self.written(element, text))")
            }
            for child in seen.children { walk(child, depth + 1) }
        }
        for window in mine(name) {
            frame = area(window) ?? .zero
            walk(window, 0)
        }
        if let active = value(AXUIElementCreateApplication(running.processIdentifier), kAXFocusedUIElementAttribute) {
            let spot = active as! AXUIElement, seen = look(spot)
            var over: AXUIElement? = spot
            while let here = over, !["AXPopover", kAXSheetRole, kAXWindowRole, kAXApplicationRole].contains(role(here)) { over = value(here, kAXParentAttribute).map { $0 as! AXUIElement } }
            if let over, role(over) == "AXPopover", !popovers.contains(where: { CFEqual($0, over) }) { walk(over, 0) }
            if let known = found.first(where: { CFEqual($0.value, spot) })?.key, let index = lines.firstIndex(where: { $0.hasPrefix("\(known) ") }) {
                lines[index] += " (has the keyboard)"
            } else if seen.role != kAXWindowRole, !lines.isEmpty {
                let ref = "a\(found.count + 1)", count = value(spot, kAXNumberOfCharactersAttribute) as? Int ?? 0
                found[ref] = spot
                let text = count > 0 ? self.written(spot, count) : seen.value
                lines.append("\(ref) \(seen.role.dropFirst(2)) «\(called(seen).isEmpty ? "where the keyboard writes" : called(seen))» = \(text) (has the keyboard)")
            }
        }
        refs[name] = found
        return lines.isEmpty ? ["(no window yet; use menu, for example File > New)"] : lines
    }

    private static func column(_ index: Int) -> String {
        index < 26 ? String(UnicodeScalar(65 + UInt8(index))) : column(index / 26 - 1) + column(index % 26)
    }

    private func grid(_ name: String, _ table: AXUIElement, _ seen: Seen, _ found: inout [String: AXUIElement]) -> [String]? {
        var rows = (value(table, kAXRowsAttribute) as? [AXUIElement] ?? []).prefix(400)
        if rows.count < 2 { rows = seen.children.filter { role($0) == kAXRowRole }.prefix(400) }
        guard rows.count > 1 else { return nil }
        let cells = rows.map { (value($0, kAXChildrenAttribute) as? [AXUIElement] ?? []).filter { role($0) == kAXCellRole } }
        let sums = ["com.apple.iWork.Numbers", "com.apple.Numbers", "com.microsoft.Excel", OwnOffice.identity].contains(opened[name]?.bundleIdentifier ?? "")
        guard let wide = cells.map(\.count).max(), wide > (sums ? 0 : 2), wide <= 200 else { return nil }
        var held: [[String]] = [], seenOften: [String: Int] = [:], budget = 1800
        for row in cells {
            guard budget > 0 else { break }
            budget -= row.count
            held.append(row.map { cell in
                let one = look(cell), own = [one.value, one.title, one.detail].first { !$0.isEmpty } ?? texts(cell).joined(separator: " ")
                return own.trimmingCharacters(in: .whitespacesAndNewlines)
            })
        }
        held.joined().forEach { seenOften[$0, default: 0] += 1 }
        let labels = seenOften.filter { $0.value > 2 && $0.key.contains(" ") }.map(\.key)
        var lines = ["[Table] \(called(seen)) \(rows.count) rows, \(wide) columns"], book: [String: AXUIElement] = [:]
        for (r, row) in held.enumerated() {
            for (c, whole) in row.enumerated() {
                let place = "\(Self.column(c))\(r + 1)"
                book[place] = cells[r][c]
                var text = labels.contains(whole) ? "" : whole
                for label in labels where text.hasSuffix(", " + label) { text = String(text.dropLast(label.count + 2)) }
                if labels.contains(where: { text.contains($0) }) && text.components(separatedBy: ", ").allSatisfy({ labels.contains($0) }) { text = "" }
                guard !text.isEmpty, lines.count < 300 else { continue }
                let ref = "a\(found.count + 1)"
                found[ref] = cells[r][c]
                lines.append("\(ref) Cell «\(text)» at \(place)")
            }
        }
        grids[name, default: [:]].merge(book) { first, _ in first }
        lines.append("(every other cell is empty; to write in this table use fill, from a cell such as A1; a tap takes one cell, cmd+a after it takes the whole table)")
        return lines
    }

    private func written(_ element: AXUIElement, _ count: Int) -> String {
        var range = CFRange(location: 0, length: min(count, 3000)), out: AnyObject?
        guard let wanted = AXValueCreate(.cfRange, &range) else { return "" }
        AXUIElementCopyParameterizedAttributeValue(element, kAXStringForRangeParameterizedAttribute as CFString, wanted, &out)
        return out as? String ?? ""
    }

    private func placed(_ element: AXUIElement, in frame: CGRect) -> (Int, Int)? {
        guard let place = area(element), place.width > 3, frame.width > 0, frame.contains(CGPoint(x: place.midX, y: place.midY)) else { return nil }
        return (Int((place.midX - frame.minX) / frame.width * 1000), Int((place.midY - frame.minY) / frame.height * 1000))
    }

    private func element(_ name: String, _ ref: String) throws -> AXUIElement {
        if let cell = grids[name]?[ref] { return cell }
        guard let found = refs[name]?[ref] else { throw Trouble(say: "no such ref; look again") }
        return found
    }

    private func press(_ element: AXUIElement) throws {
        if (value(element, kAXEnabledAttribute) as? Bool) == false { throw Trouble(say: "this control is disabled") }
        for action in [kAXPressAction, "AXOpen", kAXPickAction, kAXConfirmAction] where AXUIElementPerformAction(element, action as CFString) == .success { return }
        do { try select(element) } catch { throw Trouble(say: "this control cannot be pressed") }
    }

    private func select(_ element: AXUIElement) throws {
        var here = element
        for _ in 0..<5 {
            var free = DarwinBoolean(false)
            AXUIElementIsAttributeSettable(here, kAXSelectedAttribute as CFString, &free)
            if free.boolValue, AXUIElementSetAttributeValue(here, kAXSelectedAttribute as CFString, kCFBooleanTrue) == .success { return }
            if AXUIElementPerformAction(here, kAXPressAction as CFString) == .success { return }
            guard let above = value(here, kAXParentAttribute) else { break }
            here = above as! AXUIElement
            if (value(here, kAXRoleAttribute) as? String) == kAXWindowRole { break }
        }
        throw Trouble(say: "this cannot be selected")
    }

    private func write(_ name: String, _ ref: String, _ text: String) async throws {
        let field = try element(name, ref)
        if value(field, kAXValueAttribute) is Date {
            guard let day = Self.moment(text, near: value(field, kAXValueAttribute) as? Date) else { throw Trouble(say: "this field holds a date; write it as 2026-12-26 12:30") }
            AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue)
            return try await turn(name, field, to: day)
        }
        if let grid = grids[name], grid.values.contains(where: { CFEqual($0, field) }) { return try await writeInCell(name, field, text) }
        guard let (window, at) = try await reach(name, field) else { throw Trouble(say: "this field is outside of what the window shows; scroll to it first") }
        let pid = try app(name).processIdentifier, before = value(field, kAXValueAttribute) as? String ?? ""
        lastPoint = at
        for turn in 0..<2 {
            try await MirrorScreen.tap(pid, window, at: at, count: 1, right: false)
            try await Task.sleep(nanoseconds: turn == 0 ? 180_000_000 : 650_000_000)
            if !(value(field, kAXValueAttribute) as? String ?? "").isEmpty, opened[name]?.bundleIdentifier != OwnOffice.identity {
                try await asMine(name) { try key(pid, "cmd+a") }
                try await Task.sleep(nanoseconds: 70_000_000)
                if text.isEmpty { try await asMine(name) { try key(pid, "delete") } }
            }
            try await asMine(name) { try fill(pid, role(field) == kAXTextFieldRole ? text.replacingOccurrences(of: "\n", with: " ") : text) }
            for _ in 0..<10 {
                try await Task.sleep(nanoseconds: 80_000_000)
                let now = value(field, kAXValueAttribute) as? String
                if now == nil || now != before || before == text { return }
            }
        }
        throw Trouble(say: "nothing was written: this place did not take the text; click in it, look, then type")
    }

    private func pageWithoutKeyboard(_ name: String) async throws -> AXUIElement? {
        guard let running = opened[name], running.bundleIdentifier == OwnOffice.identity, let window = mine(name).first else { return nil }
        if let spot = value(AXUIElementCreateApplication(running.processIdentifier), kAXFocusedUIElementAttribute), role(spot as! AXUIElement) != kAXWindowRole { return nil }
        let pages = parts(window).filter { role($0) == kAXTextAreaRole }.compactMap { page in area(page).map { (page, $0) } }.filter { $0.1.width > 300 }
        let id = MirrorWindowOf(window)
        guard let (page, place) = pages.max(by: { $0.1.width * $0.1.height < $1.1.width * $1.1.height }), let frame = MirrorScreen.bounds(of: id) else { return nil }
        let seen = place.intersection(frame)
        guard seen.width > 20, seen.height > 6 else { return nil }
        let at = CGPoint(x: (seen.midX - frame.minX) / frame.width * 1000, y: (seen.midY - frame.minY) / frame.height * 1000)
        try await MirrorScreen.tap(running.processIdentifier, id, at: at, count: 1, right: false)
        try await Task.sleep(nanoseconds: 260_000_000)
        return page
    }

    private static func actsOnce(_ label: String) -> Bool {
        label.range(of: "^(send|envoyer|enviar|buy|rent|acheter|louer|comprar|alquilar|alugar|pay|payer|pagar|delete|supprimer|effacer|eliminar|excluir|remove|play|pause|lire|lecture|reproducir|reproduzir|stop|next|previous|suivant|precedent|submit|confirm|valider|order|commander|call|appeler|post|publish|publier|share|partager|undo|redo|add|ajouter|new|nouveau|create|creer)\\b", options: .regularExpression) != nil
    }

    private func reach(_ name: String, _ target: AXUIElement) async throws -> (CGWindowID, CGPoint)? {
        func spot() -> (CGWindowID, CGPoint)? {
            let window = MirrorWindowOf(target)
            guard let place = area(target), let frame = MirrorScreen.bounds(of: window), place.width > 0, frame.width > 0 else { return nil }
            let part = place.intersection(frame), seen = frame.contains(CGPoint(x: place.midX, y: place.midY)) ? place : part
            guard seen.width >= 4, seen.height >= 4 else { return nil }
            return (window, CGPoint(x: (seen.midX - frame.minX) / frame.width * 1000, y: (seen.midY - frame.minY) / frame.height * 1000))
        }
        if let here = spot() { return here }
        AXUIElementPerformAction(target, "AXScrollToVisible" as CFString)
        try await Task.sleep(nanoseconds: 220_000_000)
        if let here = spot() { return here }
        try await rollTo(name, target)
        return spot()
    }

    private func rollTo(_ name: String, _ target: AXUIElement) async throws {
        guard let running = opened[name], let window = try? front(name), let frame = MirrorScreen.bounds(of: window), let begun = toldArea(target), begun.height > 0 else { return }
        var view = frame, above: AXUIElement? = target
        for _ in 0..<14 {
            guard let one = above, let parent = value(one, kAXParentAttribute) else { break }
            above = (parent as! AXUIElement)
            if let above, role(above) == kAXScrollAreaRole, let place = toldArea(above)?.intersection(frame), place.width > 40, place.height > 40 {
                view = place
                break
            }
        }
        let at = CGPoint(x: (view.midX - frame.minX) / frame.width * 1000, y: (view.midY - frame.minY) / frame.height * 1000)
        var last = begun.midY, stuck = 0
        for _ in 0..<60 {
            guard let now = toldArea(target) else { return }
            if now.midY > view.minY + 24, now.midY < view.maxY - 24 { return }
            let lines = max(-25, min(25, Int((now.midY - view.midY) / 24)))
            try MirrorScreen.scroll(running.processIdentifier, window, at: at, lines: lines == 0 ? (now.midY > view.midY ? 5 : -5) : lines, across: false)
            try await Task.sleep(nanoseconds: 70_000_000)
            let moved = toldArea(target)?.midY ?? last
            stuck = abs(moved - last) < 1 ? stuck + 1 : 0
            last = moved
            if stuck > 5 { return }
        }
    }

    private func strike(_ name: String, _ window: CGWindowID, _ at: CGPoint, _ target: AXUIElement?, count: Int = 1, right: Bool = false, patient: Bool = true) async throws {
        let pid = try app(name).processIdentifier, before = try see(name), label = target.map { plain(called(look($0))) } ?? ""
        try await MirrorScreen.tap(pid, window, at: at, count: count, right: right)
        guard patient, !right, count == 1 else { return }
        for _ in 0..<6 {
            try await Task.sleep(nanoseconds: 120_000_000)
            guard try see(name) != before else { continue }
            awakened.insert(window)
            return
        }
        guard !awakened.contains(window), !Self.actsOnce(label), MirrorScreen.bounds(of: window) != nil else { return }
        awakened.insert(window)
        try await MirrorScreen.tap(pid, window, at: at, count: 1, right: false)
        try await Task.sleep(nanoseconds: 200_000_000)
    }

    private func strikeBehind(_ name: String, _ window: CGWindowID, _ at: CGPoint, _ target: AXUIElement?) async throws {
        let running = try app(name), before = windows(running)
        guard stage.frame != nil, !borrowed.contains(name), !given.contains(name), !shared.contains(name), !running.isHidden else {
            return try await strike(name, window, at, target, patient: false)
        }
        try await MirrorScreen.tapBehind(running.processIdentifier, window, at: at) { try await self.stayHidden(running) }
        for _ in 0..<24 {
            try await heldDown(running, 25)
            let now = windows(running)
            if now.count != before.count || !now.allSatisfy({ one in before.contains { CFEqual($0, one) } }) { return }
        }
        if let target { AXUIElementPerformAction(target, kAXPressAction as CFString) }
    }

    private func hasKeyboard(_ name: String, _ field: AXUIElement) -> Bool {
        guard let running = opened[name], let spot = value(AXUIElementCreateApplication(running.processIdentifier), kAXFocusedUIElementAttribute) else { return false }
        return CFEqual(spot, field)
    }

    private func turn(_ name: String, _ field: AXUIElement, to day: Date) async throws {
        guard hasKeyboard(name, field) else { throw Trouble(say: "click in this date first, then type it") }
        try await lap(name, field, to: day)
        let far = { (place: AXUIElement) in (self.value(place, kAXValueAttribute) as? Date).map { abs($0.timeIntervalSince(day)) >= 60 } ?? false }
        guard far(field), let shown = value(field, kAXValueAttribute) as? Date else { return }
        _ = try see(name)
        let kin = (refs[name] ?? [:]).sorted { $0.key.count == $1.key.count ? $0.key < $1.key : $0.key.count < $1.key.count }.map(\.value).filter {
            role($0) == "AXDateTimeArea" && !CFEqual($0, field) && (value($0, kAXValueAttribute) as? Date) == shown
        }
        for other in kin where far(other) {
            AXUIElementSetAttributeValue(other, kAXFocusedAttribute as CFString, kCFBooleanTrue)
            try await Task.sleep(nanoseconds: 120_000_000)
            guard hasKeyboard(name, other) else { continue }
            try await lap(name, other, to: day)
            if !far(other) { return }
        }
        let left = (value(field, kAXValueAttribute) as? Date).map { Self.clock.string(from: $0) } ?? "another date"
        throw Trouble(say: "this field now holds \(left) and cannot hold the rest; the hour or the day has its own field or its own switch beside it")
    }

    private func lap(_ name: String, _ field: AXUIElement, to day: Date) async throws {
        let calendar = Calendar.current, turns: [Calendar.Component: Int] = [.month: 12, .hour: 24, .minute: 60]
        func now() -> Date? { value(field, kAXValueAttribute) as? Date }
        func press(_ step: String, _ times: Int = 1) async throws {
            for _ in 0..<times {
                try await asMine(name) { try key(try app(name).processIdentifier, step) }
                try await Task.sleep(nanoseconds: 14_000_000)
            }
        }
        func moved(from old: Date) async throws -> Date? {
            for _ in 0..<15 {
                try await Task.sleep(nanoseconds: 20_000_000)
                if let new = now(), new != old { return new }
            }
            return nil
        }
        var done: Set<Calendar.Component> = []
        for _ in 0..<8 {
            guard let before = now(), abs(before.timeIntervalSince(day)) >= 60, hasKeyboard(name, field) else { return }
            try await press("up")
            if let after = try await moved(from: before), let part = [Calendar.Component.minute, .hour, .day, .month, .year].first(where: { calendar.component($0, from: before) != calendar.component($0, from: after) }) {
                let unit = abs(calendar.component(part, from: after) - calendar.component(part, from: before))
                let size = part == .minute && [5, 10, 15, 30].contains(unit) || part == .hour && unit == 12 ? unit : 1
                for _ in 0..<3 {
                    guard let held = now() else { return }
                    let round = part == .day ? calendar.range(of: .day, in: .month, for: held)?.count ?? 31 : turns[part] ?? 0
                    var left = calendar.component(part, from: day) - calendar.component(part, from: held)
                    if round > 0, abs(left) > round / 2 { left -= left > 0 ? round : -round }
                    guard left / size != 0 else { break }
                    try await press(left < 0 ? "down" : "up", min(abs(left / size), 60))
                    _ = try await moved(from: held)
                    try await Task.sleep(nanoseconds: 60_000_000)
                }
                guard done.insert(part).inserted || size == 12 else { return }
            }
            try await press("right")
            try await Task.sleep(nanoseconds: 40_000_000)
        }
    }

    private static let clock: DateFormatter = {
        let made = DateFormatter()
        made.locale = Locale(identifier: "en_US_POSIX")
        made.dateFormat = "yyyy-MM-dd HH:mm"
        return made
    }()

    private static func moment(_ text: String, near: Date?) -> Date? {
        if let exact = clock.date(from: text.trimmingCharacters(in: .whitespaces)) { return exact }
        let finder = try? NSDataDetector(types: NSTextCheckingResult.CheckingType.date.rawValue)
        guard let found = finder?.firstMatch(in: text, range: NSRange(text.startIndex..., in: text))?.date else { return nil }
        guard text.range(of: "[a-zA-Z]{3}|\\d[/.-]\\d", options: .regularExpression) == nil, let near else { return found }
        let calendar = Calendar.current, time = calendar.dateComponents([.hour, .minute], from: found)
        return calendar.date(bySettingHour: time.hour ?? 0, minute: time.minute ?? 0, second: 0, of: near)
    }

    private func type(_ pid: pid_t, _ text: String) throws {
        for piece in text {
            let units = Array(String(piece).utf16)
            for down in [true, false] {
                guard let event = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: down) else { throw Trouble(say: "typing failed") }
                event.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
                event.postToPid(pid)
            }
        }
    }

    private func key(_ pid: pid_t, _ combo: String) throws {
        let codes: [String: CGKeyCode] = [
            "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51, "escape": 53, "left": 123, "right": 124,
            "down": 125, "up": 126, "a": 0, "s": 1, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "n": 45, "o": 31, "p": 35, "f": 3, "w": 13, "i": 34, "u": 32,
            "d": 2, "e": 14, "g": 5, "h": 4, "j": 38, "k": 40, "l": 37, "m": 46, "q": 12, "r": 15, "t": 17, "y": 16, "home": 115, "end": 119, "pageup": 116, "pagedown": 121
        ]
        let parts = combo.lowercased().split(separator: "+").map(String.init)
        guard let last = parts.last else { return }
        guard let code = codes[last] else { return try type(pid, combo) }
        var flags: CGEventFlags = []
        if parts.contains("cmd") { flags.insert(.maskCommand) }
        if parts.contains("shift") { flags.insert(.maskShift) }
        if parts.contains("alt") { flags.insert(.maskAlternate) }
        if parts.contains("ctrl") { flags.insert(.maskControl) }
        for down in [true, false] {
            let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)
            event?.flags = flags
            event?.postToPid(pid)
        }
    }

    private func items(_ element: AXUIElement) -> [AXUIElement] {
        (value(element, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap {
            (value($0, kAXRoleAttribute) as? String) == kAXMenuRole ? items($0) : [$0]
        }
    }

    private func plain(_ text: String) -> String {
        text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).trimmingCharacters(in: CharacterSet(charactersIn: " .…"))
    }

    static func shortcut(letter: String?, modifiers: Int?) -> String? {
        guard let letter = letter?.lowercased(), letter.count == 1, ("a"..."z").contains(letter), let modifiers, modifiers & 8 == 0 else { return nil }
        return [(1, "shift"), (2, "alt"), (4, "ctrl")].filter { modifiers & $0.0 != 0 }.reduce("cmd") { $0 + "+" + $1.1 } + "+" + letter
    }

    private func choose(menu path: String, of name: String) async throws {
        let running = try app(name), item = try await asMine(name) { try menuItem(running, path) }
        guard (value(item, kAXEnabledAttribute) as? Bool) != false else { throw Trouble(say: "this control is disabled") }
        let combo = Self.shortcut(letter: value(item, "AXMenuItemCmdChar") as? String, modifiers: value(item, "AXMenuItemCmdModifiers") as? Int)
        if let combo {
            let before = try see(name), windows = windows(running).count
            try await asMine(name) { try key(running.processIdentifier, combo) }
            for _ in 0..<7 {
                try await Task.sleep(nanoseconds: 120_000_000)
                if try running.isTerminated || see(name) != before || self.windows(running).count != windows { return Self.trace("menu \(path) by \(combo)") }
            }
            if Self.actsOnce(plain(value(item, kAXTitleAttribute) as? String ?? "")) { return }
        }
        Self.trace("menu \(path) without a key")
        try await asMine(name) { try press(item) }
    }

    @discardableResult
    private func handPress(_ name: String, _ button: AXUIElement) async throws -> Bool {
        if let running = opened[name], let (window, at) = try await reach(name, button) {
            let before = try see(name)
            try await MirrorScreen.tap(running.processIdentifier, window, at: at, count: 1, right: false)
            for _ in 0..<7 {
                try await Task.sleep(nanoseconds: 110_000_000)
                if area(button) == nil { return true }
                if try see(name) != before { return true }
            }
        }
        Self.trace("\(name): a button did not feel the click")
        return AXUIElementPerformAction(button, kAXPressAction as CFString) == .success
    }

    private func menuItem(_ running: NSRunningApplication, _ path: String) throws -> AXUIElement {
        let top = AXUIElementCreateApplication(running.processIdentifier)
        guard let found = value(top, kAXMenuBarAttribute) else { throw Trouble(say: "this application has no menu") }
        var here = found as! AXUIElement
        let wanted = path.components(separatedBy: ">").map { $0.trimmingCharacters(in: .whitespaces) }
        for name in wanted {
            let choices = items(here)
            let titles = choices.map { value($0, kAXTitleAttribute) as? String ?? "" }
            guard let index = titles.firstIndex(where: { plain($0) == plain(name) }) else {
                throw Trouble(say: "no «\(name)» here; there is: " + titles.filter { !$0.isEmpty }.prefix(40).joined(separator: ", "))
            }
            let next = choices[index]
            here = next
        }
        return here
    }
}
