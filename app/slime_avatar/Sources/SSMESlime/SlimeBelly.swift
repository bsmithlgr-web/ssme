import AppKit
import SwiftUI

struct Swallowed: Equatable {
    let key: String
    let picture: NSImage?
    let symbol: String
    let tint: Color
    var dye: SIMD3<Float>?

    static func == (a: Swallowed, b: Swallowed) -> Bool { a.key == b.key }
}

enum Belly: Equatable {
    case empty, voice, thought
    case holding(Swallowed)

    var key: String {
        switch self {
        case .empty: return "empty"
        case .voice: return "voice"
        case .thought: return "thought"
        case .holding(let item): return item.key
        }
    }
}

struct BellyView: View {
    let belly: Belly
    let activity: SlimeProp?
    var voice: Double
    let still: Bool

    private var tint: Color {
        switch belly {
        case .holding(let item): return item.tint
        case .thought: return Color(red: 0.62, green: 0.56, blue: 1.0)
        default: return Color(red: 0.42, green: 0.84, blue: 1.0)
        }
    }

    var body: some View {
        ZStack {
            if belly != .empty {
                inside
                    .id(belly.key)
                    .transition(
                        .asymmetric(
                            insertion: .scale(scale: 0.12, anchor: .top).combined(with: .offset(y: -34)).combined(with: .opacity),
                            removal: .scale(scale: 0.3).combined(with: .opacity)
                        )
                    )
            }
        }
        .frame(width: 100, height: 48)
        .offset(y: 47)
        .animation(.spring(response: 0.62, dampingFraction: 0.68), value: belly.key)
        .allowsHitTesting(false)
    }

    private var inside: some View {
        TimelineView(.animation(minimumInterval: 1 / 40, paused: still)) { line in
            let t = still ? 2.0 : line.date.timeIntervalSinceReferenceDate
            ZStack {
                Ellipse()
                    .fill(RadialGradient(colors: [Color(red: 0.05, green: 0.22, blue: 0.72).opacity(0.55), tint.opacity(0.42), .clear], center: .center, startRadius: 2, endRadius: 40))
                    .frame(width: 88, height: 46)
                    .blur(radius: 4)
                    .scaleEffect(1 + 0.05 * sin(t * 2.3) + voice * 0.16)
                switch belly {
                case .voice: VoiceCore(level: voice, t: t).scaleEffect(x: 0.86, y: 0.60)
                case .thought: ThoughtCore(t: t).scaleEffect(0.68)
                case .holding(let item): morsel(item, t)
                case .empty: EmptyView()
                }
                Bubbles(t: t, tint: tint).scaleEffect(x: 0.9, y: 0.6)
                Ellipse()
                    .fill(LinearGradient(colors: [.white.opacity(0.50), .white.opacity(0)], startPoint: .topLeading, endPoint: .center))
                    .frame(width: 36, height: 11)
                    .offset(x: -14, y: -14)
                    .blur(radius: 2.4)
            }
            .compositingGroup()
            .mask { Ellipse().frame(width: 92, height: 46).blur(radius: 3.5) }
        }
    }

    private func morsel(_ item: Swallowed, _ t: Double) -> some View {
        ZStack {
            Group {
                if let picture = item.picture {
                    Image(nsImage: picture).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
                        .frame(width: 34, height: 34)
                        .clipShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
                } else {
                    Image(systemName: item.symbol)
                        .font(.system(size: 27, weight: .bold))
                        .foregroundStyle(.white)
                }
            }
            .overlay {
                LinearGradient(colors: [Color(red: 0.55, green: 0.86, blue: 1).opacity(0.12), Color(red: 0.10, green: 0.36, blue: 0.95).opacity(0.26)], startPoint: .top, endPoint: .bottom)
                    .blendMode(.sourceAtop)
            }
            .compositingGroup()
            .shadow(color: item.tint.opacity(0.9), radius: 6)
            .rotation3DEffect(.degrees(sin(t * 0.9) * 16), axis: (x: 0.2, y: 1, z: 0.1))
            .rotationEffect(.degrees(sin(t * 1.25) * 7))
            .offset(x: sin(t * 0.8) * 3.2, y: 1 + cos(t * 1.4) * 1.8)
            if item.picture != nil, let activity {
                Image(systemName: activity.symbol)
                    .font(.system(size: 13, weight: .bold))
                    .foregroundStyle(.white)
                    .shadow(color: activity.tint, radius: 4)
                    .offset(x: cos(t * 1.7) * 30, y: sin(t * 1.7) * 8 + 2)
                    .opacity(0.72 + 0.28 * sin(t * 1.7))
            }
        }
    }
}

private struct VoiceCore: View {
    let level: Double
    let t: Double

    var body: some View {
        Canvas { context, size in
            let middle = CGPoint(x: size.width / 2, y: size.height / 2)
            var soft = context
            soft.addFilter(.blur(radius: 6.5))
            soft.blendMode = .plusLighter
            for (index, color) in GlassTone.voice.enumerated() {
                let turn = t * (1.1 + Double(index) * 0.17) + Double(index) * 1.26
                let reach = 9 + level * 17, radius = 11 + level * 12 + 2.5 * sin(t * 2.4 + Double(index))
                let at = CGPoint(x: middle.x + cos(turn) * reach * 1.25, y: middle.y + sin(turn * 1.15) * reach * 0.7)
                soft.fill(Path(ellipseIn: CGRect(x: at.x - radius, y: at.y - radius, width: radius * 2, height: radius * 2)), with: .color(color.opacity(0.72)))
            }
            for index in 0..<3 {
                var wave = Path()
                let tall = (2.2 + level * 21) * (1 - Double(index) * 0.27)
                for step in 0...40 {
                    let share = Double(step) / 40, x = middle.x - 37 + share * 74
                    let y = middle.y + sin(share * 9.5 + t * (5.2 + Double(index) * 1.3) + Double(index) * 1.9) * tall * pow(sin(share * .pi), 1.7)
                    step == 0 ? wave.move(to: CGPoint(x: x, y: y)) : wave.addLine(to: CGPoint(x: x, y: y))
                }
                context.stroke(wave, with: .color(.white.opacity(0.92 - Double(index) * 0.30)), style: StrokeStyle(lineWidth: 2.1 - Double(index) * 0.5, lineCap: .round))
            }
        }
        .frame(width: 96, height: 76)
        .animation(.easeOut(duration: 0.12), value: level)
    }
}

private struct ThoughtCore: View {
    let t: Double

    var body: some View {
        Canvas { context, size in
            let middle = CGPoint(x: size.width / 2, y: size.height / 2)
            var soft = context
            soft.addFilter(.blur(radius: 4))
            soft.blendMode = .plusLighter
            for index in 0..<26 {
                let share = Double(index) / 26, turn = share * 9.4 + t * (1.9 - share * 0.9), reach = 4 + share * 29
                let at = CGPoint(x: middle.x + cos(turn) * reach, y: middle.y + sin(turn) * reach * 0.58)
                let radius = 1.2 + 2.6 * (1 - share) + 0.6 * sin(t * 4 + Double(index))
                let color = GlassTone.voice[index % GlassTone.voice.count]
                soft.fill(Path(ellipseIn: CGRect(x: at.x - radius * 2, y: at.y - radius * 2, width: radius * 4, height: radius * 4)), with: .color(color.opacity(0.55)))
                context.fill(Path(ellipseIn: CGRect(x: at.x - radius / 2, y: at.y - radius / 2, width: radius, height: radius)), with: .color(.white.opacity(0.95 - share * 0.5)))
            }
        }
        .frame(width: 96, height: 76)
    }
}

private struct Bubbles: View {
    let t: Double
    let tint: Color

    var body: some View {
        Canvas { context, size in
            for index in 0..<7 {
                let seed = Double(index) * 1.7, life = (t * (0.24 + 0.05 * sin(seed)) + seed * 0.37).truncatingRemainder(dividingBy: 1)
                let radius = 1.3 + 1.6 * abs(sin(seed * 2.3))
                let at = CGPoint(x: size.width / 2 + sin(seed * 3.1) * 34 + sin(t * 1.6 + seed) * 2.5, y: size.height * (0.92 - life * 0.84))
                let ring = Path(ellipseIn: CGRect(x: at.x - radius, y: at.y - radius, width: radius * 2, height: radius * 2))
                context.fill(ring, with: .color(tint.opacity(0.20)))
                context.stroke(ring, with: .color(.white.opacity(0.75 * sin(life * .pi))), lineWidth: 0.8)
            }
        }
        .frame(width: 96, height: 76)
    }
}
