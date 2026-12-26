import SwiftUI
import simd

public enum SlimeMoment: String, CaseIterable, Sendable {
    case calm, hello, listening, speaking, thinking, searching, navigating, reading, writing, pointing, drawing
    case downloading, sharing, verifying, approval, needsYou, protecting, paused, success, proud, uncertain, failed
    case offline, frozen, sleepy, surprised, busy, love

    public var label: String {
        switch self {
        case .calm: return tr("Ready")
        case .hello: return tr("Hello")
        case .listening: return tr("Listening")
        case .speaking: return tr("Answering")
        case .thinking: return tr("Thinking")
        case .searching: return tr("Searching")
        case .navigating: return tr("Opening the page")
        case .reading: return tr("Reading")
        case .writing: return tr("Writing")
        case .pointing: return tr("Clicking")
        case .drawing: return tr("Drawing")
        case .downloading: return tr("Downloading")
        case .sharing: return tr("Sharing")
        case .verifying: return tr("Checking")
        case .approval: return tr("Waiting for your OK")
        case .needsYou: return tr("Waiting")
        case .protecting: return tr("You have control")
        case .paused: return tr("Paused")
        case .success: return tr("Done")
        case .proud: return tr("Proud")
        case .uncertain: return tr("Not sure")
        case .failed: return tr("Did not succeed")
        case .offline: return tr("Offline")
        case .frozen: return tr("Everything is stopped")
        case .sleepy: return tr("Resting")
        case .surprised: return tr("Surprised")
        case .busy: return tr("Several tasks")
        case .love: return tr("Thank you")
        }
    }
}

struct SlimeProp: Equatable {
    enum Place: Equatable { case head, rightHand, leftHand, chest }
    let symbol: String
    let tint: Color
    var place: Place = .head
    var size: CGFloat = 26
}

struct SlimeAct {
    enum Motion { case rest, bounce, sway, shake, wave, type, sketch, float, press, nod, melt }
    var pose = SlimeUniforms()
    var motion = Motion.rest
    var props: [SlimeProp] = []
    var lively = false
}

private let sky = Color(red: 0.36, green: 0.74, blue: 1.0)
private let sun = Color(red: 1.0, green: 0.76, blue: 0.26)
private let mint = Color(red: 0.28, green: 0.86, blue: 0.62)
private let rose = Color(red: 1.0, green: 0.46, blue: 0.62)
private let lilac = Color(red: 0.62, green: 0.56, blue: 1.0)

extension SlimeMoment {
    private static let rest = SIMD4<Float>(0.72, -0.44, 0.40, 0)
    private static let high = SIMD4<Float>(0.98, 0.40, 0.32, 1)
    private static let chin = SIMD4<Float>(0.24, -0.36, 0.74, 0)
    private static let front = SIMD4<Float>(0.46, -0.42, 0.72, 0)
    private static let hold = SIMD4<Float>(0.96, 0.02, 0.42, 0)

    var act: SlimeAct {
        var act = SlimeAct()
        var p = SlimeUniforms()
        p.left = Self.rest
        p.right = Self.rest
        switch self {
        case .calm:
            break
        case .hello:
            p.right = Self.high
            p.mouth = [0.70, 0.7, 1, 0]
            act.motion = .wave
            act.lively = true
        case .listening:
            p.left = [0.86, 0.16, 0.40, 0.4]
            p.body.y = -0.35
            p.brows.x = 0.6
            p.mouth = [0, 0.35, 0.9, 0]
            act.motion = .nod
        case .speaking:
            p.mouth = [0.45, 0.55, 1, 0]
            p.right = Self.hold
            act.motion = .nod
            act.lively = true
        case .thinking:
            p.right = Self.chin
            p.look = [0.25, 0.2, 0.75, 0.75]
            p.brows = [0.3, 0.35, 1, 0]
            p.mouth = [0, 0.28, -0.35, 0]
            act.props = [SlimeProp(symbol: "ellipsis", tint: lilac)]
            act.motion = .sway
        case .searching:
            p.right = Self.hold
            p.look = [0.35, 0, 0.9, -0.1]
            p.brows.x = 0.5
            p.mouth = [0.18, 0.2, 1, 1]
            act.props = [SlimeProp(symbol: "magnifyingglass", tint: sky, place: .rightHand, size: 34)]
            act.motion = .sway
            act.lively = true
        case .navigating:
            p.body.y = 0.45
            p.look = [0.35, 0, 1, 0]
            p.mouth = [0.35, 0.5, 1, 0]
            act.props = [SlimeProp(symbol: "safari.fill", tint: sky, place: .rightHand, size: 30)]
            p.right = Self.hold
            act.motion = .bounce
            act.lively = true
        case .reading:
            p.left = Self.front
            p.right = Self.front
            p.look = [0, -0.5, 0, -0.9]
            p.eyes = [0.78, 0.78, 0, 0]
            act.props = [SlimeProp(symbol: "book.fill", tint: sky, place: .chest, size: 32)]
            act.motion = .nod
        case .writing:
            p.left = Self.front
            p.right = Self.front
            p.look = [0.1, -0.3, 0.2, -0.8]
            p.brows.y = 0.2
            act.props = [SlimeProp(symbol: "keyboard.fill", tint: sky, place: .chest, size: 32)]
            act.motion = .type
            act.lively = true
        case .pointing:
            p.right = [0.86, -0.02, 0.62, 0.35]
            p.look = [0.3, 0, 0.8, 0]
            act.props = [SlimeProp(symbol: "cursorarrow.click.2", tint: sky, place: .rightHand, size: 28)]
            act.motion = .press
            act.lively = true
        case .drawing:
            p.right = [0.90, 0.10, 0.50, 0]
            p.look = [0.3, 0, 0.9, 0.2]
            p.mouth = [0, 0.4, 1, 0]
            act.props = [SlimeProp(symbol: "paintbrush.pointed.fill", tint: lilac, place: .rightHand, size: 32)]
            act.motion = .sketch
            act.lively = true
        case .downloading:
            act.props = [SlimeProp(symbol: "arrow.down.circle.fill", tint: sky)]
            p.look.w = 0.8
            act.motion = .bounce
        case .sharing:
            p.right = Self.hold
            act.props = [SlimeProp(symbol: "paperplane.fill", tint: sky, place: .rightHand, size: 28)]
            p.mouth = [0.4, 0.5, 1, 0]
            act.motion = .bounce
        case .verifying:
            p.right = [0.80, 0.02, 0.62, 0]
            p.brows = [-0.3, 0.45, 1, 0]
            p.eyes = [0.72, 1, 0, 0]
            p.mouth = [0, 0.3, 0.2, 0]
            act.props = [SlimeProp(symbol: "checklist", tint: mint, place: .rightHand, size: 30)]
            act.motion = .nod
        case .approval:
            p.right = Self.high
            p.brows = [0.7, -0.25, 1, 0]
            p.mouth = [0.22, 0.15, 1, 1]
            act.props = [SlimeProp(symbol: "hand.raised.fill", tint: sun, size: 28)]
            act.motion = .rest
        case .needsYou:
            p.right = [0.94, 0.30, 0.36, 1]
            p.brows = [0.8, -0.55, 1, 0]
            p.body.y = -0.25
            p.mouth = [0.2, 0.15, 1, 1]
            act.props = [SlimeProp(symbol: "questionmark.bubble.fill", tint: sun, size: 28)]
            act.motion = .wave
        case .protecting:
            p.left = [0.30, -0.30, 0.78, 0]
            p.right = [0.30, -0.30, 0.78, 0]
            p.eyes = [1, 1, 2, 2]
            p.mouth = [0, 0.3, 0.9, 0]
            act.props = [SlimeProp(symbol: "lock.shield.fill", tint: mint, size: 30)]
        case .paused:
            p.eyes = [0.55, 0.55, 0, 0]
            p.body.x = 0.18
            p.mouth = [0, 0.3, 0.3, 0]
            act.props = [SlimeProp(symbol: "pause.circle.fill", tint: lilac)]
        case .success:
            p.left = Self.high
            p.right = Self.high
            p.eyes = [1, 1, 1, 1]
            p.mouth = [1, 0.9, 1, 0]
            p.skin.x = 1
            act.props = [SlimeProp(symbol: "checkmark.seal.fill", tint: mint, size: 28)]
            act.motion = .bounce
            act.lively = true
        case .proud:
            p.eyes = [1, 1, 1, 1]
            p.look.y = 0.6
            p.mouth = [0, 0.5, 1, 0]
            act.props = [SlimeProp(symbol: "sparkles", tint: sun)]
        case .uncertain:
            p.right = Self.chin
            p.brows = [0.6, -0.45, 1, 0]
            p.body.y = -0.4
            p.mouth = [0.15, 0.1, 1, 1]
            act.props = [SlimeProp(symbol: "questionmark", tint: lilac)]
            act.motion = .sway
        case .failed:
            p.brows = [0.5, -0.9, 1, 0]
            p.eyes = [0.85, 0.85, 0, 0]
            p.mouth = [0, 0.4, -0.9, 0]
            p.skin.y = 1
            p.body = [0.32, 0, 0.6, 0]
            p.look.w = -0.5
            act.motion = .melt
        case .offline:
            p.eyes = [1, 1, 2, 2]
            p.body = [0.55, 0, 0.8, 0]
            p.mouth = [0, 0.25, 0.2, 0]
            p.skin.w = 0.45
            act.props = [SlimeProp(symbol: "wifi.slash", tint: Color(white: 0.72))]
        case .frozen:
            p.eyes = [1, 1, 3, 3]
            p.mouth = [0, 0.4, -0.4, 0]
            p.skin = [0.3, 0, 0, 0.85]
            act.props = [SlimeProp(symbol: "stop.circle.fill", tint: Color(red: 1, green: 0.36, blue: 0.36), size: 28)]
        case .sleepy:
            p.eyes = [1, 1, 2, 2]
            p.body = [0.72, 0, 1, 0]
            p.mouth = [0.2, 0.1, 1, 1]
            act.props = [SlimeProp(symbol: "zzz", tint: lilac)]
            act.motion = .melt
        case .surprised:
            p.left = [0.86, 0.10, 0.45, 1]
            p.right = [0.86, 0.10, 0.45, 1]
            p.brows.x = 1.2
            p.mouth = [0.65, 0.1, 1, 1]
            act.props = [SlimeProp(symbol: "exclamationmark.2", tint: sun)]
            act.motion = .shake
            act.lively = true
        case .busy:
            p.left = Self.front
            p.right = Self.hold
            p.brows = [0, 0.4, 1, 0]
            p.eyes.x = 1
            p.mouth = [0.4, 0.5, 1, 0]
            act.props = [SlimeProp(symbol: "square.stack.3d.up.fill", tint: sky, place: .rightHand, size: 28)]
            act.motion = .bounce
            act.lively = true
        case .love:
            p.left = [0.28, -0.26, 0.80, 0]
            p.right = [0.28, -0.26, 0.80, 0]
            p.eyes = [1, 1, 0, 1]
            p.mouth = [0.6, 0.6, 1, 0]
            p.skin.x = 1
            act.props = [SlimeProp(symbol: "heart.fill", tint: rose, place: .chest, size: 34)]
        }
        act.pose = p
        return act
    }
}

@MainActor
final class SlimeActor {
    private(set) var now = SlimeUniforms()
    private var speed = SlimeUniforms()
    private var act = SlimeMoment.calm.act
    private var moment = SlimeMoment.calm
    private var last: TimeInterval = 0
    private var changedAt: TimeInterval = 0
    private var nextBlink: TimeInterval = 2
    private var nextGlance: TimeInterval = 5
    private var glance = SIMD2<Float>(repeating: 0)
    var gaze: SIMD2<Float>?
    var dye = SIMD4<Float>(0.33, 0.67, 1, 0)
    var voice: Float = 0
    var poke: TimeInterval = -10
    var still = false

    func play(_ next: SlimeMoment, at time: TimeInterval) {
        guard next != moment else { return }
        moment = next
        act = next.act
        changedAt = time
    }

    private func spring(_ value: inout SIMD4<Float>, _ pace: inout SIMD4<Float>, _ goal: SIMD4<Float>, _ dt: Float, _ force: Float, _ damp: Float) {
        pace += ((goal - value) * force - pace * damp) * dt
        value += pace * dt
    }

    func step(at time: TimeInterval) -> SlimeUniforms {
        let dt = Float(min(max(time - last, 0.001), 1.0 / 20.0))
        last = time
        var goal = act.pose
        let since = Float(time - changedAt), t = Float(time)
        if still {
            goal.frame.w = 0
        } else {
            move(&goal, t, since)
            if SlimeGait.shared.way != 0 {
                goal.body.y += SlimeGait.shared.way * 0.38
                goal.look.x += SlimeGait.shared.way * 0.85
            }
            let push = Float(time - poke)
            if push < 1.4 { goal.body.x += 0.34 * exp(-4.2 * push) * cos(15 * push) }
            if goal.eyes.z == 0 || goal.eyes.w == 0 { blink(&goal, time) }
            look(&goal, time)
        }
        let half = dt / 2
        for _ in 0..<2 {
            spring(&now.body, &speed.body, goal.body, half, 170, 13)
            spring(&now.left, &speed.left, goal.left, half, 150, 15)
            spring(&now.right, &speed.right, goal.right, half, 150, 15)
            spring(&now.look, &speed.look, goal.look, half, 120, 19)
            spring(&now.brows, &speed.brows, goal.brows, half, 180, 24)
            spring(&now.skin, &speed.skin, goal.skin, half, 60, 15)
            spring(&now.tint, &speed.tint, goal.tint, half, 60, 15)
            spring(&now.dye, &speed.dye, dye, half, 26, 11)
        }
        eyes(&now.eyes, goal.eyes, dt)
        let ease = 1 - exp(-dt * 20)
        now.mouth += SIMD4(goal.mouth.x - now.mouth.x, goal.mouth.y - now.mouth.y, goal.mouth.z - now.mouth.z, 0) * ease
        if goal.mouth.w != now.mouth.w {
            now.mouth.x -= now.mouth.x * (1 - exp(-dt * 60))
            if now.mouth.x < 0.2 { now.mouth.w = goal.mouth.w }
        }
        now.frame = [0, 0, still ? 0 : t.truncatingRemainder(dividingBy: 600), still ? 0 : min(1.2, 0.25 + length(speed.body) * 0.5)]
        let gait = SlimeGait.shared
        guard !still, gait.way != 0 || gait.lift != 0 || gait.press != 0 else { return now }
        var stepping = now
        stepping.body.x += gait.press * 0.40
        stepping.body.w += gait.lift * 0.13
        return stepping
    }

    private func eyes(_ value: inout SIMD4<Float>, _ goal: SIMD4<Float>, _ dt: Float) {
        for side in 0..<2 {
            let style = side + 2
            if value[style] != goal[style] {
                if value[style] == 0 && value[side] > 0.12 {
                    value[side] += (0 - value[side]) * (1 - exp(-dt * 34))
                } else {
                    value[style] = goal[style]
                    value[side] = goal[style] == 0 ? 0.1 : 1
                }
            } else {
                value[side] += (goal[side] - value[side]) * (1 - exp(-dt * 30))
            }
        }
    }

    private func blink(_ goal: inout SlimeUniforms, _ time: TimeInterval) {
        if time > nextBlink + 0.13 {
            nextBlink = time + Double.random(in: 2.2...5.4)
        } else if time > nextBlink {
            if goal.eyes.z == 0 { goal.eyes.x = 0.02 }
            if goal.eyes.w == 0 { goal.eyes.y = 0.02 }
        }
    }

    private func look(_ goal: inout SlimeUniforms, _ time: TimeInterval) {
        guard moment == .calm || moment == .hello || moment == .listening || moment == .speaking || moment == .approval || moment == .needsYou else { return }
        if let gaze {
            goal.look.z = gaze.x
            goal.look.w = gaze.y
            goal.look.x += gaze.x * 0.35
        } else {
            if time > nextGlance {
                nextGlance = time + Double.random(in: 1.8...4.6)
                glance = Bool.random() ? .zero : [Float.random(in: -0.7...0.7), Float.random(in: -0.3...0.5)]
            }
            goal.look.z = glance.x
            goal.look.w = glance.y
        }
    }

    private func move(_ goal: inout SlimeUniforms, _ t: Float, _ since: Float) {
        switch act.motion {
        case .rest:
            goal.body.x += 0.02 * sin(t * 1.6)
        case .bounce:
            let hop = abs(sin(t * 4.2))
            goal.body.w += hop * 0.10
            goal.body.x += 0.10 - hop * 0.20
        case .sway:
            goal.body.y += 0.22 * sin(t * 1.5)
        case .shake:
            goal.body.y += 0.30 * sin(t * 34) * exp(-since * 3)
            goal.body.w += 0.18 * exp(-since * 5)
        case .wave:
            goal.right.x += 0.12 * sin(t * 8.5)
            goal.right.y += 0.05 * cos(t * 8.5)
            goal.body.y += 0.08 * sin(t * 4.2)
        case .type:
            goal.left.y += 0.09 * max(sin(t * 15), 0)
            goal.right.y += 0.09 * max(sin(t * 15 + 3.1), 0)
            goal.look.z += 0.35 * sin(t * 1.7)
        case .sketch:
            goal.right.x += 0.12 * cos(t * 3.4)
            goal.right.y += 0.13 * sin(t * 3.4)
            goal.look.z += 0.25 * cos(t * 3.4)
        case .float:
            goal.body.w += 0.16 + 0.05 * sin(t * 2)
        case .press:
            let tap = max(0, sin(t * 6))
            goal.right.z += 0.16 * tap
            goal.right.y -= 0.05 * tap
        case .nod:
            goal.body.x += 0.035 * sin(t * 2.6)
            goal.look.z += 0.30 * sin(t * 1.1)
        case .melt:
            goal.body.x += 0.05 * sin(t * 1.1)
        }
        if moment == .speaking { goal.mouth.x = 0.07 + min(voice, 1) * 0.86; goal.mouth.y = 0.42 + 0.22 * sin(t * 3.1) }
    }
}
