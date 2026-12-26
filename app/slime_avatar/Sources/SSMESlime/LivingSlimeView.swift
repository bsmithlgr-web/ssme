import MetalKit
import SwiftUI

private struct GelSurface: NSViewRepresentable {
    let moment: SlimeMoment
    let voice: Double
    let poke: Date
    let still: Bool
    let visible: Bool
    let dye: SIMD4<Float>
    let pose: SlimePose

    @MainActor
    final class Driver: NSObject, MTKViewDelegate {
        let actor = SlimeActor()
        var pose: SlimePose?
        weak var view: MTKView?

        nonisolated func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

        private static func gaze(from view: MTKView) -> SIMD2<Float>? {
            guard let window = view.window else { return nil }
            let mouse = NSEvent.mouseLocation, frame = window.frame
            let away = SIMD2(Float(mouse.x - frame.midX), Float(mouse.y - frame.midY))
            let distance = length(away)
            guard distance < 620, distance > 1 else { return nil }
            return away / distance * min(distance / 170, 1)
        }

        nonisolated func draw(in view: MTKView) {
            MainActor.assumeIsolated {
                guard CGDisplayIsAsleep(CGMainDisplayID()) == 0, let gel = GelRenderer.shared, let pass = view.currentRenderPassDescriptor,
                      let drawable = view.currentDrawable, let buffer = gel.buffer() else { return }
                actor.gaze = Self.gaze(from: view)
                if SlimeGait.shared.way != 0, view.preferredFramesPerSecond != 60 { view.preferredFramesPerSecond = 60 }
                var slime = actor.step(at: CACurrentMediaTime())
                pose?.body = slime.body
                pose?.turn = slime.look.x
                slime.frame.x = Float(view.drawableSize.width)
                slime.frame.y = Float(view.drawableSize.height)
                gel.encode(slime, pass: pass, into: buffer)
                buffer.present(drawable)
                buffer.commit()
            }
        }
    }

    func makeCoordinator() -> Driver { Driver() }

    func makeNSView(context: Context) -> MTKView {
        let view = MTKView(frame: .zero, device: GelRenderer.shared?.device)
        view.colorPixelFormat = .bgra8Unorm
        view.clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
        view.layer?.isOpaque = false
        view.framebufferOnly = true
        view.delegate = context.coordinator
        return view
    }

    func updateNSView(_ view: MTKView, context: Context) {
        let actor = context.coordinator.actor
        let time = CACurrentMediaTime()
        actor.play(moment, at: time)
        actor.voice = Float(voice)
        actor.still = still
        actor.dye = dye
        context.coordinator.pose = pose
        actor.poke = time - Date().timeIntervalSince(poke)
        view.isPaused = !visible
        view.preferredFramesPerSecond = moment.act.lively || SlimeGait.shared.way != 0 || Date().timeIntervalSince(poke) < 2 ? 60 : 30
    }
}

private struct PropView: View {
    let prop: SlimeProp
    let still: Bool

    private var spot: CGPoint {
        switch prop.place {
        case .head: return CGPoint(x: 52, y: -60)
        case .rightHand: return CGPoint(x: 68, y: -10)
        case .leftHand: return CGPoint(x: -66, y: -18)
        case .chest: return CGPoint(x: 0, y: 48)
        }
    }

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: still)) { line in
            let t = line.date.timeIntervalSinceReferenceDate
            Image(systemName: prop.symbol)
                .font(.system(size: prop.size, weight: .semibold, design: .rounded))
                .symbolRenderingMode(.hierarchical)
                .foregroundStyle(
                    LinearGradient(colors: [.white, prop.tint], startPoint: .topLeading, endPoint: UnitPoint(x: 0.75, y: 0.9))
                )
                .shadow(color: prop.tint.opacity(0.75), radius: 5)
                .shadow(color: Color(red: 0.05, green: 0.12, blue: 0.35).opacity(0.45), radius: 1.5, y: 1)
                .rotationEffect(.degrees(prop.place == .chest ? 0 : sin(t * 1.8) * 5))
                .offset(x: spot.x, y: spot.y + (prop.place == .chest ? 0 : sin(t * 2.2) * 2.5))
        }
        .transition(.scale(scale: 0.2, anchor: .center).combined(with: .opacity))
    }
}

struct LivingSlimeView: View {
    let moment: SlimeMoment
    var voice: Double = 0
    var poke: Date = .distantPast
    var companions: Int = 0
    var visible = true
    var belly: Belly = .empty
    var side: CGFloat = 188
    var costume: Costume = .none
    var worn: SIMD3<Float>?
    @State private var pose = SlimePose()
    @Environment(\.accessibilityReduceMotion) private var still

    private var dye: SIMD4<Float> {
        if let worn { return SIMD4(worn, 0.88) }
        guard case .holding(let item) = belly, let tint = item.dye else { return SIMD4(0.33, 0.67, 1, 0) }
        return SIMD4(tint, 0.88)
    }

    var body: some View {
        ZStack {
            GelSurface(moment: moment, voice: voice, poke: poke, still: still, visible: visible, dye: dye, pose: pose)
                .frame(width: side, height: side)
            ZStack {
                CostumeView(costume: costume, pose: pose, still: still)
                around
            }
                .animation(.spring(response: 0.5, dampingFraction: 0.62), value: costume)
                .frame(width: 188, height: 188)
                .scaleEffect(side / 188)
                .frame(width: side, height: side)
        }
    }

    private var swallowed: SlimeProp? { moment.act.props.first { $0.place != .head } }

    private var full: Belly {
        if belly == .empty, let swallowed {
            return .holding(Swallowed(key: swallowed.symbol, picture: nil, symbol: swallowed.symbol, tint: swallowed.tint))
        }
        return belly
    }

    private var around: some View {
        ZStack {
            BellyView(belly: full, activity: swallowed, voice: voice, still: still)
            ForEach(0..<min(companions, 5), id: \.self) { index in
                Circle()
                    .fill(RadialGradient(
                        colors: [.white, Color(red: 0.55, green: 0.83, blue: 1), Color(red: 0.16, green: 0.45, blue: 0.96)],
                        center: UnitPoint(x: 0.32, y: 0.28), startRadius: 0, endRadius: 11
                    ))
                    .frame(width: 13, height: 13)
                    .offset(x: CGFloat(index) * 16 - CGFloat(min(companions, 5) - 1) * 8, y: 84)
                    .transition(.scale.combined(with: .opacity))
            }
            ForEach(moment.act.props.filter { $0.place == .head }, id: \.symbol) { prop in
                PropView(prop: prop, still: still)
            }
        }
        .animation(.spring(response: 0.38, dampingFraction: 0.62), value: moment)
        .animation(.spring(response: 0.5, dampingFraction: 0.6), value: companions)
    }
}
