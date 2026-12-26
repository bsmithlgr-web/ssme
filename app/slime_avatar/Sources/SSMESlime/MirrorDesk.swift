import AppKit
import SwiftUI

struct MirrorDesk: View {
    @ObservedObject var world: MirrorWorld
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        GeometryReader { room in
            let share = room.size.width / MirrorWorld.size.width
            ZStack(alignment: .topLeading) {
                ground
                ForEach(world.windows) { DeskWindowView(window: $0, share: share) }
                if let theirs = world.theirs { DeskWindowView(window: theirs, share: share).transition(.opacity) }
                if world.windows.isEmpty, world.theirs == nil { quiet(share) }
                shelf(share)
                ForEach(world.taps) { Ripple(tap: $0, share: share, still: still) }
                pointer(share).opacity(world.windows.isEmpty && world.theirs == nil ? 0 : 1)
            }
            .animation(.easeOut(duration: 0.25), value: world.windows.map(\.place))
            .animation(.easeInOut(duration: 0.3), value: world.theirs?.id)
        }
        .clipped()
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(world.doing.isEmpty ? tr("SSME's mirror") : world.doing)
    }

    @ViewBuilder private var ground: some View {
        if let paper = world.paper {
            Color.clear.overlay { Image(nsImage: paper).resizable().scaledToFill() }.overlay(.black.opacity(0.10)).clipped()
        } else {
            LinearGradient(colors: [Color(red: 0.09, green: 0.17, blue: 0.36), Color(red: 0.24, green: 0.50, blue: 0.78)], startPoint: .top, endPoint: .bottom)
        }
    }

    private func quiet(_ share: CGFloat) -> some View {
        Text(tr("Nothing is open in the mirror"))
            .font(.system(size: max(26 * share, 12), weight: .medium)).foregroundStyle(.white.opacity(0.86))
            .shadow(color: .black.opacity(0.35), radius: 6 * share)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private func shelf(_ share: CGFloat) -> some View {
        HStack(spacing: 10 * share) {
            ForEach(world.shelf, id: \.name) { row in
                Image(nsImage: row.icon).resizable().frame(width: 58 * share, height: 58 * share).transition(.scale.combined(with: .opacity))
            }
        }
        .padding(8 * share)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 20 * share, style: .continuous))
        .opacity(world.shelf.isEmpty ? 0 : 1)
        .animation(.spring(response: 0.4, dampingFraction: 0.8), value: world.shelf.map(\.name))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
        .padding(.bottom, 10 * share)
    }

    private func pointer(_ share: CGFloat) -> some View {
        let size = max(30 * share, 15)
        return ZStack(alignment: .topLeading) {
            Arrow().fill(Color(red: 0.18, green: 0.55, blue: 1)).overlay(Arrow().stroke(.white, lineWidth: max(2.2 * share, 1.2)))
                .frame(width: size * 0.72, height: size)
                .shadow(color: .black.opacity(0.35), radius: 3 * share, y: 1.5 * share)
            if !world.typing.isEmpty {
                Text(world.typing).font(.system(size: max(19 * share, 10), weight: .medium)).lineLimit(1).foregroundStyle(.white)
                    .padding(.horizontal, 11 * share).padding(.vertical, 5 * share)
                    .background(Color(red: 0.10, green: 0.32, blue: 0.78), in: Capsule())
                    .fixedSize().offset(x: size * 0.8, y: size * 0.95).transition(.opacity)
            }
        }
        .offset(x: world.pointer.x * share, y: world.pointer.y * share)
        .animation(still ? nil : .spring(response: 0.34, dampingFraction: 0.86), value: world.pointer)
        .animation(.easeOut(duration: 0.2), value: world.typing)
    }
}

struct LittleMirror: View {
    static let size = CGSize(width: 348, height: 217)

    var body: some View {
        MirrorDesk(world: .shared)
            .frame(width: Self.size.width, height: Self.size.height)
            .onAppear { MirrorWorld.shared.watch("panel", true) }
            .onDisappear { MirrorWorld.shared.watch("panel", false) }
    }
}

private struct Arrow: Shape {
    func path(in rect: CGRect) -> Path {
        let shape: [(CGFloat, CGFloat)] = [(0, 0), (0, 0.86), (0.33, 0.655), (0.61, 1), (0.83, 0.93), (0.55, 0.586), (1, 0.586)]
        return Path { path in
            path.addLines(shape.map { CGPoint(x: rect.minX + $0.0 * rect.width, y: rect.minY + $0.1 * rect.height) })
            path.closeSubpath()
        }
    }
}

private struct Ripple: View {
    let tap: DeskTap
    let share: CGFloat
    let still: Bool

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 40, paused: still)) { line in
            let age = min(max(line.date.timeIntervalSince(tap.when), 0) / 0.9, 1), wide = (still ? 60 : 18 + 92 * (1 - pow(1 - age, 3))) * share
            let ink = tap.borrowed ? Color(red: 1, green: 0.62, blue: 0.16) : Color(red: 0.25, green: 0.62, blue: 1)
            Circle().strokeBorder(ink.opacity(still ? 0.8 : 1 - age), lineWidth: max(5 * share, 1.6))
                .background(Circle().fill(ink.opacity(still ? 0.2 : 0.35 * (1 - age))))
                .frame(width: wide, height: wide)
                .position(x: tap.at.x * share, y: tap.at.y * share)
        }
        .allowsHitTesting(false)
    }
}

struct DeskWindowView: View {
    let window: DeskWindow
    let share: CGFloat
    var bare = false

    var body: some View {
        let wide = window.place.width * share, high = window.place.height * share, round = bare ? 0 : 12 * share
        ZStack(alignment: .topLeading) {
            if let picture = window.picture {
                Image(nsImage: picture).resizable().interpolation(.high)
            } else {
                RoundedRectangle(cornerRadius: round, style: .continuous).fill(Color(red: 0.965, green: 0.97, blue: 0.98))
                Canvas { context, _ in draw(&context) }
            }
        }
        .frame(width: wide, height: high)
        .clipShape(RoundedRectangle(cornerRadius: round, style: .continuous))
        .overlay { RoundedRectangle(cornerRadius: round, style: .continuous).strokeBorder(window.theirs ? Color(red: 1, green: 0.62, blue: 0.16) : .black.opacity(0.16), lineWidth: window.theirs ? max(4 * share, 1.6) : bare ? 0 : 0.6) }
        .overlay(alignment: .top) {
            if window.theirs {
                Text(tr("Your window")).font(.system(size: max(18 * share, 9), weight: .semibold)).foregroundStyle(.black.opacity(0.8))
                    .padding(.horizontal, 10 * share).padding(.vertical, 3 * share)
                    .background(Color(red: 1, green: 0.74, blue: 0.36), in: Capsule()).offset(y: -12 * share)
            }
        }
        .shadow(color: .black.opacity(bare ? 0 : 0.34), radius: 22 * share, y: 12 * share)
        .offset(x: window.place.minX * share, y: window.place.minY * share)
    }

    private func draw(_ context: inout GraphicsContext) {
        let ink = Color(red: 0.12, green: 0.14, blue: 0.19), blue = Color(red: 0.13, green: 0.45, blue: 0.95)
        for part in window.parts {
            let box = CGRect(x: (part.place.minX - window.place.minX) * share, y: (part.place.minY - window.place.minY) * share, width: part.place.width * share, height: part.place.height * share)
            guard box.width > 1.5, box.height > 1.5 else { continue }
            let round = Path(roundedRect: box, cornerRadius: min(6 * share, box.height / 2), style: .continuous)
            var layer = context
            layer.opacity = part.dim ? 0.42 : 1
            switch part.kind {
            case .button, .menu:
                layer.fill(round, with: .color(part.on ? blue : .black.opacity(0.07)))
                write(part.words, in: box, &layer, part.on ? .white : ink, .center)
            case .field:
                layer.fill(round, with: .color(.white))
                layer.stroke(round, with: .color(part.writes ? blue : .black.opacity(0.16)), lineWidth: part.writes ? max(2.4 * share, 1.2) : 0.6)
                write(part.words, in: box.insetBy(dx: 6 * share, dy: 0), &layer, ink, .leading)
            case .row:
                if part.on { layer.fill(round, with: .color(blue.opacity(0.18))) }
                write(part.words, in: box.insetBy(dx: 4 * share, dy: 0), &layer, ink, .leading)
            case .text:
                write(part.words, in: box, &layer, ink, .leading)
            case .tick:
                layer.fill(round, with: .color(part.on ? blue : .white))
                layer.stroke(round, with: .color(.black.opacity(0.25)), lineWidth: 0.6)
            case .picture:
                layer.fill(round, with: .color(.black.opacity(0.05)))
            }
        }
    }

    private func write(_ words: String, in box: CGRect, _ context: inout GraphicsContext, _ ink: Color, _ side: HorizontalAlignment) {
        guard !words.isEmpty else { return }
        let tall = box.height / share, size = min(max(tall > 60 ? 16 : tall * 0.56, 9), 30) * share
        guard size > 2.6 else { return }
        let first = context.resolve(Text(words).font(.system(size: size))).measure(in: CGSize(width: 4000, height: 400)).width
        let fits = tall > 60 || first <= box.width ? size : max(size * box.width / first, size * 0.5)
        let text = context.resolve(Text(words).font(.system(size: fits)).foregroundStyle(ink))
        var inside = context
        inside.clip(to: Path(box))
        let room = CGSize(width: box.width, height: max(box.height, size * 1.3)), need = text.measure(in: tall > 60 ? room : CGSize(width: 4000, height: room.height))
        let x = side == .center ? max(box.minX, box.midX - need.width / 2) : box.minX, y = tall > 60 ? box.minY + 4 * share : box.midY - need.height / 2
        inside.draw(text, in: CGRect(x: x, y: y, width: tall > 60 ? room.width : need.width + 1, height: tall > 60 ? room.height : need.height + 1))
    }
}
