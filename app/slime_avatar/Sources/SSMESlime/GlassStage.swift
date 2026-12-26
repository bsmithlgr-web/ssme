import AppKit
import SwiftUI

public enum GlassStage: Equatable {
    case hidden, bead, work, details, listening, typing, welcome
    case approval(ApprovalPrompt)
    case message(DaemonNotification)

    var key: String {
        switch self {
        case .hidden: return "hidden"
        case .bead: return "bead"
        case .work: return "work"
        case .details: return "details"
        case .listening: return "listening"
        case .typing: return "typing"
        case .welcome: return "welcome"
        case .approval(let approval): return "approval \(approval.id)"
        case .message(let note): return "message \(note.id)"
        }
    }
}

public struct GlassActions {
    var approve: (ApprovalPrompt) -> Void = { _ in }
    var reject: (ApprovalPrompt) -> Void = { _ in }
    var cancel: (String) -> Void = { _ in }
    var recheck: (String) -> Void = { _ in }
    var showLive: (String) -> Void = { _ in }
    var reveal: (String) -> Void = { _ in }
    var submit: (String) -> Void = { _ in }
    var listen: () -> Void = {}
    var close: () -> Void = {}
    var wantKeyboard: () -> Void = {}
    var openDetails: (Bool) -> Void = { _ in }
    var chooseLanguage: (String) -> Void = { _ in }
    var openRight: (String) -> Void = { _ in }
}

enum GlassTone {
    static let voice = [Color(hex: "#59D8FF")!, Color(hex: "#6A7DFF")!, Color(hex: "#C46BFF")!, Color(hex: "#FF77B4")!, Color(hex: "#FFB56B")!]
    static let amber = [Color(hex: "#FFC24D")!, Color(hex: "#FF9A5A")!, Color(hex: "#FFD98A")!]
    static let mint = [Color(hex: "#5FE6B0")!, Color(hex: "#5AC8FF")!, Color(hex: "#A6F3D0")!]
    static let coral = [Color(hex: "#FF7D7D")!, Color(hex: "#FF9E7A")!, Color(hex: "#FF6FA5")!]
}

extension Color {
    init?(hex: String?) {
        guard let hex, hex.hasPrefix("#"), hex.count == 7, let value = UInt32(hex.dropFirst(), radix: 16) else { return nil }
        self.init(
            red: Double((value >> 16) & 0xFF) / 255, green: Double((value >> 8) & 0xFF) / 255, blue: Double(value & 0xFF) / 255
        )
    }
}

private struct OlderGlass: NSViewRepresentable {
    func makeNSView(context: Context) -> NSVisualEffectView {
        let view = NSVisualEffectView()
        view.material = .popover
        view.blendingMode = .behindWindow
        view.state = .active
        return view
    }

    func updateNSView(_ view: NSVisualEffectView, context: Context) {}
}

extension View {
    @ViewBuilder
    func liquid(_ shape: RoundedRectangle, tint: Color?, touch: Bool = true) -> some View {
        if #available(macOS 26.0, *) {
            glassEffect(.regular.tint(tint).interactive(touch), in: shape)
        } else {
            background { OlderGlass().clipShape(shape) }
                .overlay(shape.strokeBorder(.white.opacity(0.22), lineWidth: 1))
                .shadow(color: .black.opacity(0.22), radius: 14, y: 6)
        }
    }

    @ViewBuilder
    func glassButton(prominent: Bool = false) -> some View {
        if #available(macOS 26.0, *) {
            if prominent { buttonStyle(.glassProminent) } else { buttonStyle(.glass) }
        } else if prominent {
            buttonStyle(.borderedProminent)
        } else {
            buttonStyle(.bordered)
        }
    }
}

private struct Aura: View {
    let shape: RoundedRectangle
    let colors: [Color]
    let level: Double
    let moving: Bool
    @Environment(\.accessibilityReduceMotion) private var still

    private func around(_ share: Double, _ size: CGSize) -> CGPoint {
        let w = size.width, h = size.height, total = 2 * (w + h)
        var way = (share - floor(share)) * total
        if way < w { return CGPoint(x: way, y: 0) }
        way -= w
        if way < h { return CGPoint(x: w, y: way) }
        way -= h
        if way < w { return CGPoint(x: w - way, y: h) }
        return CGPoint(x: 0, y: h - (way - w))
    }

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 40, paused: still || !moving)) { line in
            let t = still || !moving ? 3.0 : line.date.timeIntervalSinceReferenceDate
            ZStack {
                light(t, reach: 74 + level * 40, soft: 17)
                    .mask { shape.strokeBorder(.white, lineWidth: 13 + level * 15).blur(radius: 9) }
                    .opacity(0.78)
                light(t, reach: 92, soft: 7)
                    .mask { shape.strokeBorder(.white, lineWidth: 2.4 + level * 1.6).blur(radius: 0.6) }
            }
        }
        .clipShape(shape)
        .animation(.easeOut(duration: 0.14), value: level)
        .allowsHitTesting(false)
    }

    private func light(_ t: Double, reach: Double, soft: Double) -> some View {
        Canvas { context, size in
            context.addFilter(.blur(radius: soft))
            let count = colors.count * 2
            for index in 0..<count {
                let drift = 0.03 * sin(t * 1.3 + Double(index) * 1.7)
                let at = around(Double(index) / Double(count) + t * 0.055 + drift, size)
                let radius = reach * (0.82 + 0.18 * sin(t * 2.1 + Double(index)))
                context.fill(
                    Path(ellipseIn: CGRect(x: at.x - radius, y: at.y - radius, width: radius * 2, height: radius * 2)),
                    with: .radialGradient(
                        Gradient(colors: [colors[index % colors.count], colors[index % colors.count].opacity(0)]),
                        center: at, startRadius: 0, endRadius: radius
                    )
                )
            }
        }
    }
}

private struct AppIcon: View {
    let card: VisualProjectionCard?
    let size: CGFloat

    private var picture: NSImage? {
        card?.appIconB64.flatMap { Data(base64Encoded: $0) }.flatMap(NSImage.init(data:))
    }

    var body: some View {
        Group {
            if let picture {
                Image(nsImage: picture).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
                    .padding(size * 0.13)
                    .background(Color.white)
            } else {
                Image(systemName: card?.appKind.sfSymbolName ?? "globe")
                    .font(.system(size: size * 0.46, weight: .semibold))
                    .foregroundStyle(.white)
                    .frame(width: size, height: size)
                    .background(LinearGradient(colors: [Color(hex: "#72C5FF")!, Color(hex: "#2D6BF6")!], startPoint: .top, endPoint: .bottom))
            }
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: size * 0.27, style: .continuous))
        .shadow(color: .black.opacity(0.14), radius: 2, y: 1)
    }
}

private struct Orbit: View {
    let color: Color
    let size: CGFloat
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: still)) { line in
            Circle()
                .trim(from: 0, to: 0.28)
                .stroke(AngularGradient(colors: [color.opacity(0), color], center: .center, startAngle: .zero, endAngle: .degrees(100)), style: StrokeStyle(lineWidth: 2.4, lineCap: .round))
                .rotationEffect(.degrees(still ? 0 : line.date.timeIntervalSinceReferenceDate * 190))
                .frame(width: size, height: size)
        }
        .allowsHitTesting(false)
    }
}

struct GlassStageView: View {
    @ObservedObject var state: SlimeStateModel
    var actions = GlassActions()
    @Namespace private var space
    @FocusState private var writing: Bool

    private static let ended: Set<String> = ["CONFIRMED", "UNCERTAIN", "FAILED", "CANCELLED"]
    private var stage: GlassStage { state.stage }
    private var live: [VisualProjectionCard] { state.effectiveProjections.filter { !Self.ended.contains($0.status.uppercased()) } }

    private var focus: VisualProjectionCard? {
        switch stage {
        case .approval(let approval): return state.effectiveProjections.first { $0.missionId == approval.missionId }
        case .message(let note): return state.effectiveProjections.first { $0.missionId == note.missionId }
        default: return live.last ?? state.effectiveProjections.first
        }
    }

    private var tint: Color? { Color(hex: focus?.tintHex) }

    private static func deep(_ hex: String?) -> Color {
        guard let base = Color(hex: hex).flatMap({ NSColor($0).usingColorSpace(.sRGB) }) else { return Color(hex: "#2468E8")! }
        return Color(nsColor: NSColor(hue: base.hueComponent, saturation: max(base.saturationComponent, 0.62), brightness: min(base.brightnessComponent, 0.60), alpha: 1))
    }

    private var width: CGFloat? {
        switch stage {
        case .hidden, .bead: return 54
        case .work: return nil
        case .listening, .typing: return 372
        case .approval, .message, .welcome: return 356
        case .details: return 384
        }
    }

    private var shape: RoundedRectangle {
        switch stage {
        case .hidden, .bead, .work: return RoundedRectangle(cornerRadius: 27, style: .continuous)
        case .listening, .typing: return RoundedRectangle(cornerRadius: 30, style: .continuous)
        default: return RoundedRectangle(cornerRadius: 32, style: .continuous)
        }
    }

    private var aura: (colors: [Color], level: Double, moving: Bool)? {
        switch stage {
        case .listening: return (GlassTone.voice, state.audioLevel, true)
        case .approval: return (GlassTone.amber, 0, true)
        case .message(let note):
            switch (note.status ?? "").uppercased() {
            case "CONFIRMED": return (GlassTone.mint, 0, true)
            case "FAILED": return (GlassTone.coral, 0, false)
            case "WAITING_USER", "SIGN_IN", "UNCERTAIN", "PAUSED": return (GlassTone.amber, 0, false)
            default: return state.isSpeaking ? (GlassTone.voice, state.audioLevel, true) : nil
            }
        default: return nil
        }
    }

    var body: some View {
        ZStack(alignment: state.ovalIsOnLeft ? .bottomTrailing : .bottomLeading) {
            Color.clear
            if stage != .hidden {
                content
                    .frame(width: width, alignment: .leading)
                    .fixedSize(horizontal: width == nil, vertical: true)
                    .background { if let aura { Aura(shape: shape, colors: aura.colors, level: aura.level, moving: aura.moving) } }
                    .liquid(shape, tint: tint?.opacity(0.13))
                    .contentShape(shape)
                    .onHover { state.hoverStage($0) }
                    .transition(.scale(scale: 0.12, anchor: state.ovalIsOnLeft ? .bottomTrailing : .bottomLeading).combined(with: .opacity))
            }
        }
        .environment(\.controlActiveState, .key)
        .padding(.bottom, 54)
        .padding(.horizontal, 22)
        .padding(.top, 22)
        .animation(.spring(response: 0.46, dampingFraction: 0.80), value: stage.key)
        .animation(.spring(response: 0.40, dampingFraction: 0.86), value: focus?.summary)
        .onChange(of: stage.key) { _, key in
            guard key == "typing" else { return }
            actions.wantKeyboard()
            writing = true
        }
    }

    @ViewBuilder
    private var content: some View {
        Group {
            switch stage {
            case .hidden: EmptyView()
            case .bead: bead
            case .work: work
            case .details: details
            case .listening: listening
            case .typing: typing
            case .welcome: welcome
            case .approval(let approval): question(approval)
            case .message(let note): message(note)
            }
        }
        .id(stage.key)
        .transition(.opacity.animation(.easeInOut(duration: 0.20)))
    }

    private var bead: some View {
        AppIcon(card: focus, size: 30)
            .frame(width: 54, height: 54)
            .overlay { Orbit(color: tint ?? Color(hex: "#59B8FF")!, size: 47) }
            .overlay(alignment: .topTrailing) {
                if live.count > 1 {
                    Text("\(live.count)")
                        .font(.system(size: 11, weight: .bold, design: .rounded))
                        .foregroundStyle(.white)
                        .frame(width: 18, height: 18)
                        .background(Circle().fill(Color(hex: "#2D6BF6")!))
                        .offset(x: 2, y: -2)
                }
            }
            .onTapGesture { actions.openDetails(true) }
            .accessibilityLabel("\(focus?.appLabel ?? "SSME") \(tr("is working"))")
    }

    private var work: some View {
        HStack(spacing: 11) {
            AppIcon(card: focus, size: 32)
            VStack(alignment: .leading, spacing: 1) {
                Text(focus?.appLabel ?? "SSME").font(.system(size: 14, weight: .semibold))
                Text(focus?.summary ?? tr("Working"))
                    .font(.system(size: 12.5))
                    .foregroundStyle(.secondary)
                    .contentTransition(.interpolate)
            }
            .lineLimit(1)
            .frame(maxWidth: 230, alignment: .leading)
        }
        .padding(.leading, 11)
        .padding(.trailing, 20)
        .frame(height: 54)
        .onTapGesture { actions.openDetails(true) }
    }

    private var welcome: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(tr("Choose your language")).font(.system(size: 17, weight: .semibold))
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 10), GridItem(.flexible())], spacing: 10) {
                ForEach(Tongue.names, id: \.0) { code, name in
                    Button { actions.chooseLanguage(code) } label: { Text(name).frame(maxWidth: .infinity) }
                        .glassButton(prominent: code == Tongue.current)
                }
            }
            .controlSize(.large)
            .buttonBorderShape(.capsule)
            Text(tr("What I see in my own windows goes through the AI model I use. Your messages and your bank never do."))
                .font(.system(size: 12.5))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(20)
    }

    private var listening: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(state.liveTranscript)
                .font(.system(size: 19, weight: .medium))
                .lineLimit(5)
                .lineSpacing(2)
                .contentTransition(.interpolate)
        }
        .frame(maxWidth: .infinity, minHeight: 30, alignment: .leading)
        .padding(.horizontal, 24)
        .padding(.vertical, 20)
    }

    private var typing: some View {
        VStack(alignment: .leading, spacing: 9) {
            if let hint = state.voiceStatusHint {
                Text(hint).font(.system(size: 12.5)).foregroundStyle(.secondary)
            }
            HStack(spacing: 10) {
                TextField(tr("What do you want to do?"), text: $state.whisperDraftText, axis: .vertical)
                    .textFieldStyle(.plain)
                    .font(.system(size: 16))
                    .lineLimit(1...5)
                    .focused($writing)
                    .onSubmit(send)
                Button(action: state.whisperDraftText.isEmpty ? actions.listen : send) {
                    Image(systemName: state.whisperDraftText.isEmpty ? "mic.fill" : "arrow.up")
                        .font(.system(size: 14, weight: .bold))
                        .contentTransition(.symbolEffect(.replace))
                        .frame(width: 20, height: 22)
                }
                .glassButton(prominent: !state.whisperDraftText.isEmpty)
                .buttonBorderShape(.circle)
                .help(state.whisperDraftText.isEmpty ? tr("Speak") : tr("Send"))
            }
        }
        .padding(.leading, 24)
        .padding(.trailing, 12)
        .padding(.vertical, 12)
        .onExitCommand(perform: actions.close)
    }

    private func send() {
        let text = state.whisperDraftText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        state.whisperDraftText = ""
        actions.submit(text)
        actions.close()
    }

    private func question(_ approval: ApprovalPrompt) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 11) {
                AppIcon(card: focus, size: 36)
                VStack(alignment: .leading, spacing: 1) {
                    Text(focus?.appLabel ?? approval.targetResource).font(.system(size: 14, weight: .semibold))
                    Text(tr("Your OK before going on")).font(.system(size: 12.5)).foregroundStyle(.secondary)
                }
            }
            Text(approval.objective)
                .font(.system(size: 15, weight: .medium))
                .lineLimit(5)
                .fixedSize(horizontal: false, vertical: true)
            if let text = approval.payloadPreview, !text.isEmpty {
                Text(text)
                    .font(.system(size: 14))
                    .foregroundStyle(.white)
                    .lineLimit(8)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(
                        UnevenRoundedRectangle(topLeadingRadius: 19, bottomLeadingRadius: 19, bottomTrailingRadius: 6, topTrailingRadius: 19, style: .continuous)
                            .fill(Self.deep(focus?.tintHex))
                    )
                    .frame(maxWidth: .infinity, alignment: .trailing)
            }
            HStack(spacing: 10) {
                Button { actions.reject(approval) } label: { Text(tr("Not now")).frame(maxWidth: .infinity) }
                    .glassButton()
                Button { actions.approve(approval) } label: { Text(approval.opLabel).fontWeight(.semibold).frame(maxWidth: .infinity) }
                    .glassButton(prominent: true)
                    .tint(Color(hex: "#1F66F0"))
                    .keyboardShortcut(.defaultAction)
            }
            .controlSize(.large)
            .buttonBorderShape(.capsule)
        }
        .padding(20)
    }

    private func glyph(_ note: DaemonNotification) -> (String, Color)? {
        switch (note.status ?? "").uppercased() {
        case "CONFIRMED": return ("checkmark", Color(hex: "#22B07D")!)
        case "FAILED": return ("xmark", Color(hex: "#E5484D")!)
        case "UNCERTAIN": return ("questionmark", Color(hex: "#E8930C")!)
        case "WAITING_USER", "SIGN_IN", "PAUSED": return ("hand.raised.fill", Color(hex: "#E8930C")!)
        default: return nil
        }
    }

    private func message(_ note: DaemonNotification) -> some View {
        let sign = glyph(note), status = (note.status ?? "").uppercased()
        return VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 12) {
                if let sign {
                    Image(systemName: sign.0)
                        .font(.system(size: 13, weight: .bold))
                        .foregroundStyle(.white)
                        .frame(width: 28, height: 28)
                        .background(Circle().fill(sign.1.gradient))
                        .transition(.scale)
                }
                VStack(alignment: .leading, spacing: 4) {
                    if sign != nil {
                        Text(note.title).font(.system(size: 13)).foregroundStyle(.secondary).lineLimit(1)
                    }
                    Text(note.body)
                        .font(.system(size: 15, weight: .medium))
                        .lineSpacing(2.5)
                        .lineLimit(9)
                        .fixedSize(horizontal: false, vertical: true)
                        .textSelection(.enabled)
                }
            }
            if status.hasPrefix("RIGHT_") {
                Button(tr("Open Settings")) { actions.openRight(status == "RIGHT_HANDS" ? "hands" : "eyes") }
                    .glassButton(prominent: true)
                    .buttonBorderShape(.capsule)
            }
            if status == "SIGN_IN", let id = note.missionId {
                Button(tr("Open the sign-in page")) { actions.showLive(id) }
                    .glassButton(prominent: true)
                    .controlSize(.regular)
                    .buttonBorderShape(.capsule)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(20)
        .onTapGesture { state.dismissNotification(id: note.id) }
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 11) {
                AppIcon(card: focus, size: 36)
                VStack(alignment: .leading, spacing: 1) {
                    Text(focus?.appLabel ?? tr("Nothing in progress")).font(.system(size: 14, weight: .semibold))
                    Text(focus?.objectTitle ?? tr("SSME is ready for you")).font(.system(size: 12.5)).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
                Button { actions.openDetails(false) } label: { Image(systemName: "chevron.down").font(.system(size: 11, weight: .bold)).frame(width: 14, height: 16) }
                    .glassButton()
                    .buttonBorderShape(.circle)
                    .help(tr("Make smaller"))
            }
            if let focus {
                picture(focus)
                steps(focus)
            }
            ForEach(live.filter { $0.id != focus?.id }.prefix(4)) { card in
                HStack(spacing: 10) {
                    AppIcon(card: card, size: 26)
                    Text(card.appLabel).font(.system(size: 13, weight: .medium))
                    Text(card.summary ?? "").font(.system(size: 12.5)).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            if let focus {
                HStack(spacing: 10) {
                    if let path = state.latestCreation?.artifactPath, state.latestCreation?.missionId == focus.missionId {
                        Button(tr("Open the file")) { actions.reveal(path) }.glassButton()
                    } else {
                        Button(tr("See larger")) { actions.showLive(focus.missionId) }.glassButton()
                    }
                    Spacer()
                    if !Self.ended.contains(focus.status.uppercased()) {
                        Button(tr("Stop")) { actions.cancel(focus.missionId) }.glassButton().tint(Color(hex: "#E5484D"))
                    }
                }
                .buttonBorderShape(.capsule)
            }
        }
        .padding(18)
    }

    private func picture(_ card: VisualProjectionCard) -> some View {
        ZStack {
            Color.primary.opacity(0.06)
            if state.latestCreation?.missionId == card.missionId, let made = state.creationPreviewImage {
                Image(nsImage: made).resizable().aspectRatio(contentMode: .fit)
            } else if card.appKind != .web, !Self.ended.contains(card.status.uppercased()) {
                LittleMirror()
            } else if state.ovalFrameMissionId == card.missionId, let frame = state.ovalFrame {
                Image(nsImage: frame).resizable().aspectRatio(contentMode: .fill)
            } else if Self.ended.contains(card.status.uppercased()) {
                Text(tr("Nothing is open in the mirror")).font(.system(size: 12.5)).foregroundStyle(.secondary)
            } else {
                Text(tr("The picture comes as soon as the page changes")).font(.system(size: 12.5)).foregroundStyle(.secondary)
            }
        }
        .frame(width: 348, height: 217)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
        .onTapGesture { actions.showLive(card.missionId) }
    }

    private func steps(_ card: VisualProjectionCard) -> some View {
        let lines = Array((card.completedSteps ?? []).suffix(3))
        return VStack(alignment: .leading, spacing: 5) {
            ForEach(Array(lines.enumerated()), id: \.offset) { index, line in
                Text(line)
                    .font(.system(size: 13, weight: index == lines.count - 1 ? .medium : .regular))
                    .foregroundStyle(index == lines.count - 1 ? .primary : .secondary)
                    .lineLimit(1)
            }
        }
    }
}
