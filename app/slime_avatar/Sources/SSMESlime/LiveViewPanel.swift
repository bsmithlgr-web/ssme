import AppKit
import SwiftUI

public struct LiveViewPayload: Decodable, Equatable {
    public let visible: Bool
    public let missionId: String
    public let title: String
    public let appLabel: String
    public let url: String
    public let state: String
    public let inUserHands: Bool
    public let full: Bool
    public let imageB64: String?

    enum CodingKeys: String, CodingKey {
        case visible
        case missionId = "mission_id"
        case title
        case appLabel = "app_label"
        case url
        case state
        case inUserHands = "in_user_hands"
        case full
        case imageB64 = "image_b64"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        visible = (try? c.decode(Bool.self, forKey: .visible)) ?? false
        missionId = (try? c.decode(String.self, forKey: .missionId)) ?? ""
        title = (try? c.decode(String.self, forKey: .title)) ?? ""
        appLabel = (try? c.decode(String.self, forKey: .appLabel)) ?? ""
        url = (try? c.decode(String.self, forKey: .url)) ?? ""
        state = (try? c.decode(String.self, forKey: .state)) ?? ""
        inUserHands = (try? c.decode(Bool.self, forKey: .inUserHands)) ?? false
        full = (try? c.decode(Bool.self, forKey: .full)) ?? false
        imageB64 = try? c.decodeIfPresent(String.self, forKey: .imageB64)
    }

    public var stateLabel: String {
        if inUserHands { return tr("You have control") }
        switch state {
        case "WAITING_PERMISSION": return tr("Waiting for your OK")
        case "WAITING_USER": return tr("Waiting")
        case "PAUSED": return tr("Paused")
        case "VERIFYING": return tr("Checking")
        case "SUCCEEDED": return tr("Done and checked")
        case "UNCERTAIN": return tr("Not proven")
        case "FAILED": return tr("Failed")
        case "CANCELLED": return tr("Stopped")
        default: return tr("Live")
        }
    }

    var stateColor: Color {
        if inUserHands { return GlassTone.voice[0] }
        switch state {
        case "WAITING_PERMISSION", "WAITING_USER", "PAUSED", "UNCERTAIN": return GlassTone.amber[0]
        case "SUCCEEDED": return GlassTone.mint[0]
        case "FAILED", "CANCELLED": return GlassTone.coral[0]
        default: return GlassTone.voice[0]
        }
    }

    var isMoving: Bool {
        !inUserHands && !["PAUSED", "SUCCEEDED", "UNCERTAIN", "FAILED", "CANCELLED", "WAITING_PERMISSION", "WAITING_USER"].contains(state)
    }
}

final class MirrorSurfaceView: NSView, NSTextInputClient {
    static let viewSize = CGSize(width: 1280, height: 800)

    var image: NSImage? { didSet { needsDisplay = true } }
    var acceptsHand = false { didSet { window?.invalidateCursorRects(for: self) } }
    var onInput: (([String: Any]) -> Void)?
    var onEscape: (() -> Void)?
    private var path: [CGPoint] = []

    override var acceptsFirstResponder: Bool { acceptsHand }
    override var mouseDownCanMoveWindow: Bool { !acceptsHand }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func resetCursorRects() {
        addCursorRect(bounds, cursor: acceptsHand ? .pointingHand : .arrow)
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let image else { return }
        NSGraphicsContext.current?.imageInterpolation = .high
        image.draw(in: bounds, from: .zero, operation: .sourceOver, fraction: 1)
    }

    static func pagePoint(_ local: CGPoint, in bounds: CGRect) -> CGPoint {
        let x = local.x / max(bounds.width, 1) * viewSize.width
        let y = (1 - local.y / max(bounds.height, 1)) * viewSize.height
        return CGPoint(x: min(max(x, 0), viewSize.width - 1), y: min(max(y, 0), viewSize.height - 1))
    }

    private func pagePoint(_ event: NSEvent) -> CGPoint {
        Self.pagePoint(convert(event.locationInWindow, from: nil), in: bounds)
    }

    override func mouseDown(with event: NSEvent) {
        guard acceptsHand else { return super.mouseDown(with: event) }
        window?.makeKey()
        window?.makeFirstResponder(self)
        path = [pagePoint(event)]
    }

    override func mouseDragged(with event: NSEvent) {
        guard acceptsHand, !path.isEmpty else { return }
        path.append(pagePoint(event))
    }

    override func mouseUp(with event: NSEvent) {
        guard acceptsHand, let start = path.first else { return }
        let end = pagePoint(event)
        if hypot(end.x - start.x, end.y - start.y) < 6 {
            onInput?(["kind": "click", "x": start.x, "y": start.y])
        } else {
            onInput?(["kind": "drag", "path": (path + [end]).map { [$0.x, $0.y] }])
        }
        path = []
    }

    override func scrollWheel(with event: NSEvent) {
        guard acceptsHand else { return }
        let point = pagePoint(event)
        onInput?([
            "kind": "scroll", "x": point.x, "y": point.y,
            "dx": -event.scrollingDeltaX, "dy": -event.scrollingDeltaY
        ])
    }

    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        guard acceptsHand, window?.firstResponder === self, event.modifierFlags.contains(.command),
              let key = event.charactersIgnoringModifiers?.lowercased() else {
            return super.performKeyEquivalent(with: event)
        }
        if key == "v" {
            if let text = NSPasteboard.general.string(forType: .string) {
                onInput?(["kind": "text", "text": text])
            }
            return true
        }
        guard ["a", "c", "x", "z"].contains(key) else { return super.performKeyEquivalent(with: event) }
        onInput?(["kind": "key", "key": "cmd+\(key)"])
        return true
    }

    override func keyDown(with event: NSEvent) {
        guard acceptsHand else { return super.keyDown(with: event) }
        interpretKeyEvents([event])
    }

    func insertText(_ string: Any, replacementRange: NSRange) {
        let text = (string as? NSAttributedString)?.string ?? (string as? String) ?? ""
        marked = ""
        guard !text.isEmpty else { return }
        onInput?(["kind": "text", "text": text])
    }

    override func doCommand(by selector: Selector) {
        let keys: [Selector: String] = [
            #selector(insertNewline(_:)): "Return",
            #selector(insertTab(_:)): "Tab",
            #selector(insertBacktab(_:)): "shift+Tab",
            #selector(deleteBackward(_:)): "BackSpace",
            #selector(deleteForward(_:)): "Delete",
            #selector(cancelOperation(_:)): "Escape",
            #selector(moveLeft(_:)): "Left",
            #selector(moveRight(_:)): "Right",
            #selector(moveUp(_:)): "Up",
            #selector(moveDown(_:)): "Down"
        ]
        if let key = keys[selector] {
            onInput?(["kind": "key", "key": key])
        }
    }

    private var marked = ""
    func setMarkedText(_ string: Any, selectedRange: NSRange, replacementRange: NSRange) {
        marked = (string as? NSAttributedString)?.string ?? (string as? String) ?? ""
    }
    func unmarkText() { marked = "" }
    func selectedRange() -> NSRange { NSRange(location: 0, length: 0) }
    func markedRange() -> NSRange {
        marked.isEmpty ? NSRange(location: NSNotFound, length: 0) : NSRange(location: 0, length: marked.utf16.count)
    }
    func hasMarkedText() -> Bool { !marked.isEmpty }
    func attributedSubstring(forProposedRange range: NSRange, actualRange: NSRangePointer?) -> NSAttributedString? { nil }
    func validAttributesForMarkedText() -> [NSAttributedString.Key] { [] }
    func firstRect(forCharacterRange range: NSRange, actualRange: NSRangePointer?) -> NSRect {
        window?.convertToScreen(convert(bounds, to: nil)) ?? .zero
    }
    func characterIndex(for point: NSPoint) -> Int { 0 }
}

@MainActor
final class MirrorWindowModel: ObservableObject {
    @Published var payload: LiveViewPayload?
    @Published var full = false
    @Published var open = false
    let surface = MirrorSurfaceView()
    let world = MirrorWorld.shared
    @Published var face: MirrorFace = .page
    @Published var name = ""
    @Published var icon: NSImage?
    @Published var out = ""
    @Published var shape: CGFloat = MirrorSurfaceView.viewSize.width / MirrorSurfaceView.viewSize.height
    var takeOut: () -> Void = {}
    var touch: ([String: Any]) -> Void = { _ in }
    var hide: () -> Void = {}
    var hand: () -> Void = {}
    var grow: () -> Void = {}
}

private struct Page: NSViewRepresentable {
    let surface: MirrorSurfaceView
    func makeNSView(context: Context) -> MirrorSurfaceView { surface }
    func updateNSView(_ view: MirrorSurfaceView, context: Context) {}
}

private struct LiveDot: View {
    let color: Color
    let moving: Bool
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: still || !moving)) { line in
            let turn = line.date.timeIntervalSinceReferenceDate / 1.6
            let share = still || !moving ? 1 : turn - floor(turn)
            Circle().fill(color).frame(width: 7, height: 7)
                .background { Circle().fill(color.opacity(0.5 * (1 - share))).scaleEffect(1 + 1.8 * share) }
        }
        .frame(width: 7, height: 7)
    }
}

struct MirrorWindowView: View {
    @ObservedObject var model: MirrorWindowModel
    static let margin: CGFloat = 9
    static let bar: CGFloat = 46

    var body: some View {
        ZStack {
            if model.full { full } else { floating }
        }
        .environment(\.controlActiveState, .key)
        .scaleEffect(model.open ? 1 : 0.955)
        .opacity(model.open ? 1 : 0)
        .animation(.spring(response: 0.42, dampingFraction: 0.84), value: model.open)
        .animation(.spring(response: 0.46, dampingFraction: 0.88), value: model.full)
    }

    private var floating: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                words
                Spacer(minLength: 12)
                controls
            }
            .padding(.leading, 16)
            .padding(.trailing, 10)
            .frame(height: Self.bar)
            page(radius: 17)
                .padding([.horizontal, .bottom], Self.margin)
        }
        .liquid(RoundedRectangle(cornerRadius: 26, style: .continuous), tint: nil, touch: false)
        .padding(22)
    }

    private var full: some View {
        ZStack(alignment: .bottom) {
            FrostedDesk().ignoresSafeArea()
            page(radius: 22)
                .shadow(color: .black.opacity(0.32), radius: 44, y: 22)
                .padding(.horizontal, 56)
                .padding(.top, 48)
                .padding(.bottom, 104)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            HStack(spacing: 14) {
                words
                controls
            }
            .padding(.leading, 20)
            .padding(.trailing, 10)
            .frame(height: 54)
            .liquid(RoundedRectangle(cornerRadius: 27, style: .continuous), tint: nil, touch: false)
            .padding(.bottom, 28)
        }
    }

    private func page(radius: CGFloat) -> some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        return ZStack {
            switch model.face {
            case .desk: MirrorDesk(world: model.world)
            case .page: Page(surface: model.surface)
            case .guest(let name): GuestView(world: model.world, name: name, send: model.touch)
            case .paper(let url): PaperView(url: url).id(url)
            }
        }
            .aspectRatio(model.shape, contentMode: .fit)
            .background(.white.opacity(0.06))
            .clipShape(shape)
            .overlay { shape.strokeBorder(.white.opacity(0.2), lineWidth: 0.7) }
            .overlay {
                if model.payload?.inUserHands == true {
                    shape.strokeBorder(GlassTone.voice[0].opacity(0.85), lineWidth: 2.2)
                }
            }
    }

    private var words: some View {
        HStack(spacing: 11) {
            if let icon = model.icon {
                Image(nsImage: icon).resizable().frame(width: 24, height: 24)
            } else {
                LiveDot(color: model.payload?.stateColor ?? .white, moving: model.payload?.isMoving ?? false)
            }
            VStack(alignment: .leading, spacing: 1) {
                Text(String((model.name.isEmpty ? model.payload?.title ?? tr("SSME's mirror") : model.name).prefix(56))).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                if model.name.isEmpty, let state = model.payload?.stateLabel, !state.isEmpty { Text(state).font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1) }
            }
        }
        .fixedSize(horizontal: model.full, vertical: true)
    }

    private var controls: some View {
        let mine = model.payload?.inUserHands == true
        return HStack(spacing: 7) {
            if !model.out.isEmpty {
                Button(action: model.takeOut) { Text(model.out).font(.system(size: 12, weight: .medium)).padding(.horizontal, 3).frame(height: 20) }.glassButton()
            }
            if model.payload != nil, model.face == .page { Button(action: model.hand) {
                Label(mine ? tr("Give back control") : tr("Take control"), systemImage: mine ? "hand.raised.fill" : "hand.raised")
                    .font(.system(size: 12, weight: .medium)).padding(.horizontal, 3).frame(height: 20)
            }
            .glassButton(prominent: mine) }
            round(model.full ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right",
                  model.full ? tr("Make smaller") : tr("Full screen"), model.grow)
            round("xmark", tr("Hide"), model.hide)
        }
        .buttonBorderShape(.capsule)
    }

    private func round(_ symbol: String, _ name: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol).font(.system(size: 11, weight: .semibold)).frame(width: 16, height: 20)
        }
        .glassButton()
        .help(name)
        .accessibilityLabel(name)
    }
}

private struct FrostedDesk: NSViewRepresentable {
    func makeNSView(context: Context) -> NSVisualEffectView {
        let view = NSVisualEffectView()
        view.material = .fullScreenUI
        view.blendingMode = .behindWindow
        view.state = .active
        return view
    }

    func updateNSView(_ view: NSVisualEffectView, context: Context) {}
}

private final class MirrorHostingView: NSHostingView<MirrorWindowView> {
    override var mouseDownCanMoveWindow: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

@MainActor
final class LiveViewPanelController {
    let model = MirrorWindowModel()
    let panel: FloatingSlimePanel
    private var resting = NSRect.zero
    private var escape: Any?
    private var closing = 0
    private var askedFull = false
    private(set) var missionId = ""
    private(set) var inUserHands = false

    var onHide: (() -> Void)?
    var onTakeOver: ((String) -> Void)?
    var onGiveBack: ((String) -> Void)?
    var onInput: ((String, [String: Any]) -> Void)?

    var onGuest: (([String: Any]) -> Void)?
    var onBrowser: ((URL) -> Void)?

    var isShown: Bool { panel.isVisible }

    func present(_ face: MirrorFace, name: String, icon: NSImage?, out: String, shape: CGFloat) {
        letGo()
        missionId = ""
        inUserHands = false
        asked = true
        model.payload = nil
        model.surface.acceptsHand = false
        model.face = face
        model.name = name
        model.icon = icon
        model.out = out
        if case .guest = face { model.world.watch("window", true) } else { model.world.watch("window", false) }
        panel.allowsKeyFocus = true
        fit(shape)
        closing += 1
        panel.orderFrontRegardless()
        DispatchQueue.main.async { self.model.open = true }
    }

    func present(paper url: URL) {
        let app = NSWorkspace.shared.urlForApplication(toOpen: url), size = Self.paperShape(url)
        let called = app.map { FileManager.default.displayName(atPath: $0.path).replacingOccurrences(of: ".app", with: "") }
        present(.paper(url), name: url.lastPathComponent, icon: NSWorkspace.shared.icon(forFile: url.path), out: called.map { tr("Open in") + " " + $0 } ?? "", shape: size)
    }

    static func paperShape(_ url: URL) -> CGFloat {
        switch url.pathExtension.lowercased() {
        case "docx", "doc", "pages", "odt", "rtf", "txt", "md", "pdf": return 0.86
        case "png", "jpg", "jpeg", "heic", "gif", "webp": return NSImage(contentsOf: url).map { min(max($0.size.width / max($0.size.height, 1), 0.6), 2.2) } ?? 1.4
        default: return 1.6
        }
    }

    private func fit(_ shape: CGFloat) {
        model.shape = shape
        let visible = (panel.screen ?? NSScreen.main ?? NSScreen.screens.first)?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let around = 44 + 2 * MirrorWindowView.margin, above = MirrorWindowView.bar + MirrorWindowView.margin + 44
        var page = CGSize(width: min(980, visible.width * 0.66), height: 0)
        page.height = page.width / shape
        let most = visible.height * 0.88 - above
        if page.height > most { page = CGSize(width: most * shape, height: most) }
        let size = CGSize(width: page.width + around, height: page.height + above)
        resting = NSRect(x: visible.midX - size.width / 2, y: visible.midY - size.height / 2, width: size.width, height: size.height)
        if !model.full { panel.setFrame(resting, display: true) }
    }

    private var holdsAGuest: Bool {
        switch model.face {
        case .guest, .paper: return true
        case .desk, .page: return false
        }
    }

    private func letGo() {
        if case .guest(let name) = model.face { onGuest?(["do": "quit", "app": name]) }
        if model.face != .desk, model.face != .page { model.face = .desk }
        model.name = ""
        model.icon = nil
        model.out = ""
        model.shape = MirrorSurfaceView.viewSize.width / MirrorSurfaceView.viewSize.height
    }

    private func takeOut() {
        switch model.face {
        case .guest(let name):
            onGuest?(["do": "show", "app": name, "face": "theirs"])
            model.face = .desk
        case .paper(let url): NSWorkspace.shared.open(url)
        case .page: if let url = URL(string: model.payload?.url ?? "") { onBrowser?(url) }
        case .desk: break
        }
        asked = false
        letGo()
        if missionId.isEmpty { close() } else { onHide?() }
    }

    init() {
        let visible = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let size = Self.size(width: min(900, visible.width * 0.62))
        resting = NSRect(x: visible.minX + 12, y: visible.maxY - size.height - 8, width: size.width, height: size.height)
        panel = FloatingSlimePanel(contentRect: resting)
        panel.isMovable = true
        panel.isMovableByWindowBackground = true
        panel.contentView = MirrorHostingView(rootView: MirrorWindowView(model: model))
        model.hide = { [weak self] in
            guard let self else { return }
            self.asked = false
            self.letGo()
            if self.missionId.isEmpty { self.close() } else { self.onHide?() }
        }
        model.takeOut = { [weak self] in self?.takeOut() }
        model.touch = { [weak self] order in
            guard let self, case .guest(let name) = self.model.face else { return }
            self.onGuest?(order.merging(["app": name, "by": "person"]) { first, _ in first })
        }
        model.hand = { [weak self] in self?.toggleHand() }
        model.grow = { [weak self] in self?.toggleFull() }
        model.surface.onInput = { [weak self] event in
            guard let self, self.inUserHands else { return }
            self.onInput?(self.missionId, event)
        }
    }

    static func size(width: CGFloat) -> CGSize {
        let page = width - 44 - 2 * MirrorWindowView.margin
        let height = page * MirrorSurfaceView.viewSize.height / MirrorSurfaceView.viewSize.width
        return CGSize(width: width, height: height + MirrorWindowView.bar + MirrorWindowView.margin + 44)
    }

    private(set) var asked = false

    func rehearse(faces folder: String) async {
        typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
        guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImageFromArray") else { return }
        let shoot = unsafeBitCast(symbol, to: Shoot.self), root = URL(fileURLWithPath: folder)
        panel.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) - 2)
        func snap(_ name: String) async {
            var plain = Transaction()
            plain.disablesAnimations = true
            withTransaction(plain) { model.open = true }
            try? await Task.sleep(nanoseconds: 2_600_000_000)
            var ids: [UnsafeRawPointer?] = [UnsafeRawPointer(bitPattern: UInt(panel.windowNumber))]
            guard let list = CFArrayCreate(nil, &ids, 1, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() else { return print("sans image", name) }
            try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent(name + ".png"))
        }
        toggleDesk()
        await snap("1-miroir")
        for (index, file) in ((try? FileManager.default.contentsOfDirectory(at: root.appendingPathComponent("papiers"), includingPropertiesForKeys: nil)) ?? []).sorted(by: { $0.path < $1.path }).enumerated() where !file.lastPathComponent.hasPrefix(".") {
            present(paper: file)
            try? await Task.sleep(nanoseconds: 1_200_000_000)
            await snap("2-document-\(index)")
        }
        let app = "/Applications/Numbers.app", world = model.world
        GuestView.sees = { false }
        world.pretend(DeskWindow(id: 7, app: "Numbers", title: "ventes", place: CGRect(x: 24, y: 40, width: 1100, height: 720), parts: Self.sampleParts))
        present(.guest("Numbers"), name: "Numbers", icon: NSWorkspace.shared.icon(forFile: app), out: tr("Take it to my screen"), shape: 1100 / 720)
        await snap("3-application")
    }

    private static let sampleParts: [DeskPart] = {
        func part(_ kind: DeskPart.Kind, _ words: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, on: Bool = false) -> DeskPart { DeskPart(kind: kind, words: words, place: CGRect(x: 24 + x, y: 40 + y, width: w, height: h), on: on) }
        var rows = [part(.button, "Table", 300, 14, 80, 34), part(.button, "Chart", 390, 14, 80, 34, on: true), part(.button, "Text", 480, 14, 80, 34), part(.button, "Shape", 570, 14, 80, 34), part(.button, "Sheet 1", 24, 70, 110, 28, on: true)]
        for (r, row) in [["Mois", "Ventes"], ["Janvier", "1240"], ["Fevrier", "980"], ["Mars", "1575"], ["Avril", "1130"]].enumerated() {
            for (c, word) in row.enumerated() { rows.append(part(.field, word, 40 + CGFloat(c) * 150, 130 + CGFloat(r) * 38, 150, 38)) }
        }
        return rows
    }()

    func rehearse(into folder: String) {
        typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
        guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImageFromArray") else { return }
        let shoot = unsafeBitCast(symbol, to: Shoot.self), root = URL(fileURLWithPath: folder)
        panel.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) - 2)
        toggleDesk()
        var count = 0
        let timer = Timer(timeInterval: 0.6, repeats: true) { [weak self] timer in
            MainActor.assumeIsolated {
                guard let self, count < 160 else { return timer.invalidate() }
                var ids: [UnsafeRawPointer?] = [UnsafeRawPointer(bitPattern: UInt(self.panel.windowNumber))]
                guard let list = CFArrayCreate(nil, &ids, 1, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() else { return }
                count += 1
                try? NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.8])?.write(to: root.appendingPathComponent(String(format: "%03d.jpg", count)))
                let small = ImageRenderer(content: LittleMirror())
                small.scale = 2
                if let image = small.cgImage { try? NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.8])?.write(to: root.appendingPathComponent(String(format: "petit-%03d.jpg", count))) }
            }
        }
        RunLoop.main.add(timer, forMode: .common)
    }

    func toggleDesk() {
        if asked || panel.isVisible {
            asked = false
            if missionId.isEmpty { close() } else { onHide?() }
            return
        }
        asked = true
        model.payload = nil
        letGo()
        model.face = .desk
        fit(model.shape)
        model.world.watch("window", true)
        closing += 1
        panel.orderFrontRegardless()
        DispatchQueue.main.async { self.model.open = true }
    }

    func apply(_ payload: LiveViewPayload) {
        guard payload.visible else {
            missionId = ""
            if holdsAGuest, asked { return }
            if asked {
                model.payload = nil
                model.face = .desk
                model.world.watch("window", true)
            } else {
                close()
            }
            return
        }
        if holdsAGuest { letGo() }
        fill(payload)
        model.face = !payload.url.hasPrefix("http") && !payload.inUserHands ? .desk : .page
        model.out = model.face == .page ? tr("Open in my browser") : ""
        model.world.watch("window", model.face == .desk)
        closing += 1
        if !panel.isVisible { panel.orderFrontRegardless() }
        if !model.open { DispatchQueue.main.async { self.model.open = true } }
        if payload.full != askedFull {
            askedFull = payload.full
            if model.full != payload.full { toggleFull() }
        }
    }

    func fill(_ payload: LiveViewPayload) {
        missionId = payload.missionId
        inUserHands = payload.inUserHands
        model.surface.acceptsHand = payload.inUserHands
        panel.allowsKeyFocus = payload.inUserHands || model.full
        if model.payload?.missionId != payload.missionId || model.payload?.state != payload.state
            || model.payload?.inUserHands != payload.inUserHands || model.payload?.title != payload.title {
            model.payload = payload
        }
        if let raw = payload.imageB64, let data = Data(base64Encoded: raw), let image = NSImage(data: data) {
            model.surface.image = image
        }
    }

    func grow(_ wide: Bool) {
        guard panel.isVisible, model.full != wide else { return }
        toggleFull()
    }

    func toggleFull() {
        let going = !model.full
        if going { resting = panel.frame }
        let screen = (panel.screen ?? NSScreen.main)?.frame ?? resting
        model.full = going
        panel.isMovableByWindowBackground = !going
        panel.allowsKeyFocus = going || inUserHands
        panel.setFrame(going ? screen : resting, display: true)
        if going { panel.makeKey() }
        watchEscape(going)
    }

    private func watchEscape(_ on: Bool) {
        if let escape { NSEvent.removeMonitor(escape) }
        escape = nil
        guard on else { return }
        escape = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self, event.keyCode == 53, self.model.full, !self.inUserHands else { return event }
            self.toggleFull()
            return nil
        }
    }

    func close() {
        inUserHands = false
        missionId = ""
        model.surface.acceptsHand = false
        panel.allowsKeyFocus = false
        model.world.watch("window", false)
        guard panel.isVisible else { return }
        model.open = false
        askedFull = false
        closing += 1
        let ticket = closing
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self, self.closing == ticket else { return }
            if self.model.full { self.toggleFull() }
            self.panel.orderOut(nil)
            self.model.surface.image = nil
        }
    }

    private func toggleHand() {
        if inUserHands {
            onGiveBack?(missionId)
        } else {
            onTakeOver?(missionId)
        }
    }
}
