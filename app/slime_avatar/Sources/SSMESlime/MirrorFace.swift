import AppKit
import Quartz
import QuickLookThumbnailing
import ScreenCaptureKit
import SwiftUI
import WebKit

enum MirrorFace: Equatable {
    case desk, page
    case guest(String)
    case paper(URL)
}

enum MirrorCall {
    case paper(URL)
    case guest(String, NSImage?, CGFloat)
}

struct PaperView: View {
    let url: URL
    @State private var first: NSImage?
    @State private var ready = false

    var body: some View {
        ZStack {
            PaperPreview(url: url, ready: $ready)
            if !ready {
                ZStack {
                    Color.white
                    if let first { Image(nsImage: first).resizable().scaledToFit().frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top) } else { ProgressView().controlSize(.regular).tint(.gray) }
                }
                .transition(.opacity)
            }
        }
        .task(id: url) {
            guard !["xlsx", "xls", "csv", "numbers", "ods"].contains(url.pathExtension.lowercased()) else { return }
            let ask = QLThumbnailGenerator.Request(fileAt: url, size: CGSize(width: 1000, height: 1200), scale: 2, representationTypes: .thumbnail)
            if let made = try? await QLThumbnailGenerator.shared.generateBestRepresentation(for: ask) { first = made.nsImage }
        }
    }
}

private struct PaperPreview: NSViewRepresentable {
    let url: URL
    @Binding var ready: Bool

    @MainActor
    final class Watcher {
        private var timer: Timer?

        func wait(for view: QLPreviewView, _ act: @escaping () -> Void) {
            timer?.invalidate()
            var seen = 0
            let beat = Timer(timeInterval: 0.2, repeats: true) { [weak view] beat in
                MainActor.assumeIsolated {
                    guard let view else { return beat.invalidate() }
                    seen = Self.holds(view) ? seen + 1 : 0
                    guard seen >= 4 else { return }
                    beat.invalidate()
                    AppHand.trace("document prêt : \((view.previewItem as? NSURL)?.lastPathComponent ?? "")")
                    act()
                }
            }
            RunLoop.main.add(beat, forMode: .common)
            timer = beat
        }

        func stop() { timer?.invalidate() }

        private static func holds(_ view: NSView) -> Bool {
            if let page = view as? WKWebView { return !page.isLoading && page.bounds.width > 40 }
            if String(describing: type(of: view)).contains("DisplayBundleContainer") { return view.subviews.contains { $0.bounds.width > 40 } && view.subviews.allSatisfy { !hasAPageLoading($0) } }
            return view.subviews.contains(where: holds)
        }

        private static func hasAPageLoading(_ view: NSView) -> Bool { (view as? WKWebView)?.isLoading == true || view.subviews.contains(where: hasAPageLoading) }
    }

    func makeCoordinator() -> Watcher { Watcher() }

    func makeNSView(context: Context) -> QLPreviewView {
        let view = QLPreviewView(frame: .zero, style: .normal) ?? QLPreviewView()
        view.autostarts = true
        view.shouldCloseWithWindow = false
        view.previewItem = url as NSURL
        context.coordinator.wait(for: view) { withAnimation(.easeOut(duration: 0.25)) { ready = true } }
        return view
    }

    func updateNSView(_ view: QLPreviewView, context: Context) {
        guard (view.previewItem as? NSURL) as URL? != url else { return }
        view.previewItem = url as NSURL
        ready = false
        context.coordinator.wait(for: view) { withAnimation(.easeOut(duration: 0.25)) { ready = true } }
    }

    static func dismantleNSView(_ view: QLPreviewView, coordinator: Watcher) {
        coordinator.stop()
        view.close()
    }
}

final class GuestSurface: NSView, NSTextInputClient {
    var send: (([String: Any]) -> Void)?
    private var start: CGPoint?
    private var marked = ""
    private var rolled: CGFloat = 0

    override var acceptsFirstResponder: Bool { true }
    override var mouseDownCanMoveWindow: Bool { false }
    override var isFlipped: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    private func share(_ event: NSEvent) -> CGPoint {
        let at = convert(event.locationInWindow, from: nil)
        return CGPoint(x: min(max(at.x / max(bounds.width, 1) * 1000, 0), 1000), y: min(max(at.y / max(bounds.height, 1) * 1000, 0), 1000))
    }

    override func mouseDown(with event: NSEvent) {
        window?.makeKey()
        window?.makeFirstResponder(self)
        start = share(event)
    }

    override func mouseUp(with event: NSEvent) {
        guard let from = start else { return }
        let to = share(event)
        start = nil
        if hypot(to.x - from.x, to.y - from.y) < 6 {
            send?(["do": "tap", "x": from.x, "y": from.y, "count": "\(min(event.clickCount, 2))"])
        } else {
            send?(["do": "drag", "x": from.x, "y": from.y, "x2": to.x, "y2": to.y])
        }
    }

    override func rightMouseUp(with event: NSEvent) {
        let at = share(event)
        send?(["do": "tap", "x": at.x, "y": at.y, "count": "1", "button": "right"])
    }

    override func scrollWheel(with event: NSEvent) {
        rolled += event.scrollingDeltaY / (event.hasPreciseScrollingDeltas ? 14 : 1)
        guard abs(rolled) >= 1 else { return }
        let at = share(event), lines = Int(rolled)
        rolled -= CGFloat(lines)
        send?(["do": "scroll", "x": at.x, "y": at.y, "lines": "\(-lines)"])
    }

    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        guard window?.firstResponder === self, event.modifierFlags.contains(.command), let key = event.charactersIgnoringModifiers?.lowercased(), key.count == 1, !["q", "h", "m", "w"].contains(key) else { return super.performKeyEquivalent(with: event) }
        send?(["do": "key", "text": "cmd+" + (event.modifierFlags.contains(.shift) ? "shift+" : "") + key])
        return true
    }

    override func keyDown(with event: NSEvent) { interpretKeyEvents([event]) }

    override func doCommand(by selector: Selector) {
        let keys: [Selector: String] = [
            #selector(insertNewline(_:)): "return", #selector(insertTab(_:)): "tab", #selector(insertBacktab(_:)): "shift+tab", #selector(deleteBackward(_:)): "delete",
            #selector(cancelOperation(_:)): "escape", #selector(moveLeft(_:)): "left", #selector(moveRight(_:)): "right", #selector(moveUp(_:)): "up", #selector(moveDown(_:)): "down",
            #selector(moveLeftAndModifySelection(_:)): "shift+left", #selector(moveRightAndModifySelection(_:)): "shift+right"
        ]
        if let key = keys[selector] { send?(["do": "key", "text": key]) }
    }

    func insertText(_ string: Any, replacementRange: NSRange) {
        let text = (string as? NSAttributedString)?.string ?? (string as? String) ?? ""
        marked = ""
        if !text.isEmpty { send?(["do": "type", "text": text]) }
    }

    func setMarkedText(_ string: Any, selectedRange: NSRange, replacementRange: NSRange) { marked = (string as? NSAttributedString)?.string ?? (string as? String) ?? "" }
    func unmarkText() { marked = "" }
    func selectedRange() -> NSRange { NSRange(location: 0, length: 0) }
    func markedRange() -> NSRange { marked.isEmpty ? NSRange(location: NSNotFound, length: 0) : NSRange(location: 0, length: marked.utf16.count) }
    func hasMarkedText() -> Bool { !marked.isEmpty }
    func attributedSubstring(forProposedRange range: NSRange, actualRange: NSRangePointer?) -> NSAttributedString? { nil }
    func validAttributesForMarkedText() -> [NSAttributedString.Key] { [] }
    func firstRect(forCharacterRange range: NSRange, actualRange: NSRangePointer?) -> NSRect { window?.convertToScreen(convert(bounds, to: nil)) ?? .zero }
    func characterIndex(for point: NSPoint) -> Int { 0 }
}

private struct GuestTouch: NSViewRepresentable {
    let send: ([String: Any]) -> Void

    func makeNSView(context: Context) -> GuestSurface {
        let view = GuestSurface()
        view.send = send
        return view
    }

    func updateNSView(_ view: GuestSurface, context: Context) { view.send = send }
}

@MainActor
final class GuestStream: NSObject, SCStreamOutput {
    let layer = CALayer()
    private var stream: SCStream?
    private var shown: CGWindowID = 0

    override init() {
        super.init()
        layer.contentsGravity = .resize
        layer.isOpaque = true
    }

    func follow(_ window: CGWindowID) {
        guard window != shown, CGPreflightScreenCaptureAccess() else { return }
        rest()
        shown = window
        Task { @MainActor in
            guard let content = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false), shown == window,
                  let found = content.windows.first(where: { $0.windowID == window }) else { return }
            let how = SCStreamConfiguration(), scale = min(1600 / max(found.frame.width, 1), 2)
            how.width = Int(found.frame.width * scale)
            how.height = Int(found.frame.height * scale)
            how.minimumFrameInterval = CMTime(value: 1, timescale: 30)
            how.queueDepth = 3
            how.showsCursor = false
            how.ignoreShadowsSingleWindow = true
            if #available(macOS 14.2, *) { how.includeChildWindows = true }
            let made = SCStream(filter: SCContentFilter(desktopIndependentWindow: found), configuration: how, delegate: nil)
            guard (try? made.addStreamOutput(self, type: .screen, sampleHandlerQueue: .main)) != nil, (try? await made.startCapture()) != nil else { return }
            stream = made
        }
    }

    func rest() {
        let old = stream
        stream = nil
        shown = 0
        layer.contents = nil
        if let old { Task { try? await old.stopCapture() } }
    }

    nonisolated func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, let pixels = CMSampleBufferGetImageBuffer(sample), let surface = CVPixelBufferGetIOSurface(pixels)?.takeUnretainedValue() else { return }
        MainActor.assumeIsolated {
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            layer.contents = surface
            CATransaction.commit()
        }
    }
}

private struct GuestPicture: NSViewRepresentable {
    let stream: GuestStream

    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        view.wantsLayer = true
        view.layer?.addSublayer(stream.layer)
        return view
    }

    func updateNSView(_ view: NSView, context: Context) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        stream.layer.frame = view.bounds
        CATransaction.commit()
    }
}

struct GuestView: View {
    @ObservedObject var world: MirrorWorld
    let name: String
    let send: ([String: Any]) -> Void
    @State private var stream = GuestStream()
    static var sees = { CGPreflightScreenCaptureAccess() }

    private var main: DeskWindow? { world.windows.filter { $0.app == name }.max { $0.place.width * $0.place.height < $1.place.width * $1.place.height } }

    var body: some View {
        GeometryReader { room in
            ZStack(alignment: .topLeading) {
                Color(red: 0.965, green: 0.97, blue: 0.98)
                if let main {
                    let share = room.size.width / max(main.place.width, 1)
                    if Self.sees() {
                        GuestPicture(stream: stream).frame(width: room.size.width, height: room.size.height)
                    } else {
                        ForEach(world.windows.filter { $0.app == name }) { window in
                            DeskWindowView(window: window, share: share, bare: window.id == main.id)
                                .offset(x: -main.place.minX * share, y: -main.place.minY * share)
                        }
                    }
                    GuestTouch(send: send)
                } else {
                    ProgressView().controlSize(.large).frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
        }
        .clipped()
        .onChange(of: main?.id, initial: true) { _, now in if let now, Self.sees() { stream.follow(now) } }
        .onDisappear { stream.rest() }
    }
}
