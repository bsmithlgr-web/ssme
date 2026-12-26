import AppKit
import SwiftUI

struct DeskPart: Equatable {
    enum Kind { case button, field, text, row, tick, picture, menu }
    let kind: Kind
    let words: String
    let place: CGRect
    var on = false
    var dim = false
    var writes = false
}

struct DeskWindow: Identifiable, Equatable {
    let id: CGWindowID
    let app: String
    let title: String
    let place: CGRect
    var parts: [DeskPart] = []
    var picture: NSImage?
    var theirs = false

    static func == (a: DeskWindow, b: DeskWindow) -> Bool {
        a.id == b.id && a.title == b.title && a.place == b.place && a.parts == b.parts && a.picture === b.picture && a.theirs == b.theirs
    }
}

struct DeskTap: Identifiable, Equatable {
    let id = UUID()
    let at: CGPoint
    let when: Date
    let borrowed: Bool
}

@MainActor
final class MirrorWorld: ObservableObject {
    static let shared = MirrorWorld()
    static let size = CGSize(width: 1440, height: 900)

    @Published private(set) var windows: [DeskWindow] = []
    @Published private(set) var theirs: DeskWindow?
    @Published private(set) var pointer = CGPoint(x: 720, y: 450)
    @Published private(set) var taps: [DeskTap] = []
    @Published private(set) var typing = ""
    @Published private(set) var shelf: [(name: String, icon: NSImage)] = []
    @Published private(set) var doing = ""
    @Published private(set) var watched = false { didSet { if watched != oldValue { watched ? start() : stop() } } }
    private var eyes: Set<String> = []

    func watch(_ who: String, _ looks: Bool) {
        if looks { eyes.insert(who) } else { eyes.remove(who) }
        watched = !eyes.isEmpty
    }

    var look: (() -> [DeskWindow])?
    var picture: ((CGWindowID) async -> NSImage?)?
    var show: ((Bool) -> Void)?
    private var beat: Timer?
    private var painting = false
    private var typed = Date.distantPast
    private var lent = Date.distantPast
    let paper: NSImage? = MirrorWorld.wallpaper()

    private static func wallpaper() -> NSImage? {
        guard let screen = NSScreen.screens.first, let file = NSWorkspace.shared.desktopImageURL(for: screen) else { return nil }
        guard ["/System/", "/Library/"].contains(where: file.path.hasPrefix), let image = NSImage(contentsOf: file) else { return nil }
        return image
    }

    private func start() {
        refresh()
        let timer = Timer(timeInterval: 0.45, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.refresh() } }
        RunLoop.main.add(timer, forMode: .common)
        beat = timer
    }

    private func stop() {
        beat?.invalidate()
        beat = nil
        windows = []
        theirs = nil
        taps = []
    }

    func pretend(_ window: DeskWindow) {
        look = { [window] }
        picture = nil
        refresh()
    }

    func refresh() {
        guard watched else { return }
        let held = Dictionary(windows.map { ($0.id, $0.picture) }) { first, _ in first }
        var now = look?() ?? []
        for index in now.indices { now[index].picture = held[now[index].id] ?? nil }
        if now != windows { windows = now }
        taps.removeAll { Date().timeIntervalSince($0.when) > 1.4 }
        if !typing.isEmpty, Date().timeIntervalSince(typed) > 2.2 { typing = "" }
        if theirs != nil, Date().timeIntervalSince(lent) > 7 { theirs = nil }
        paint()
    }

    private func paint() {
        guard !painting, let picture, !windows.isEmpty else { return }
        painting = true
        Task { @MainActor in
            for window in windows {
                guard let image = await picture(window.id), let index = windows.firstIndex(where: { $0.id == window.id }) else { continue }
                windows[index].picture = image
            }
            painting = false
        }
    }

    func opened(_ names: [(String, NSImage)]) {
        let next = names.map { (name: $0.0, icon: $0.1) }
        if next.map(\.name) != shelf.map(\.name) { shelf = next }
    }

    func moved(to point: CGPoint, tapped: Bool, borrowed: Bool = false) {
        guard point.x.isFinite, point.y.isFinite else { return }
        pointer = CGPoint(x: min(max(point.x, 0), Self.size.width), y: min(max(point.y, 0), Self.size.height))
        if tapped { taps.append(DeskTap(at: pointer, when: Date(), borrowed: borrowed)) }
    }

    func says(_ what: String, writes text: String = "") {
        doing = what
        guard !text.isEmpty else { return }
        typing = String(text.replacingOccurrences(of: "\n", with: " ⏎ ").suffix(64))
        typed = Date()
    }

    func reflect(_ window: DeskWindow, on screen: CGRect, tapped point: CGPoint?) {
        let share = min(Self.size.width / screen.width, Self.size.height / screen.height)
        func here(_ place: CGRect) -> CGRect { CGRect(x: (place.minX - screen.minX) * share, y: (place.minY - screen.minY) * share, width: place.width * share, height: place.height * share) }
        theirs = DeskWindow(id: window.id, app: window.app, title: window.title, place: here(window.place), parts: window.parts.map { DeskPart(kind: $0.kind, words: $0.words, place: here($0.place), on: $0.on, dim: $0.dim, writes: $0.writes) }, theirs: true)
        lent = Date()
        if let point { moved(to: CGPoint(x: (point.x - screen.minX) * share, y: (point.y - screen.minY) * share), tapped: true, borrowed: true) }
    }
}
