import AppKit
import CoreGraphics

@MainActor
final class SlimeGait {
    static let shared = SlimeGait()
    var way: Float = 0
    var press: Float = 0
    var lift: Float = 0

    func rest() { (way, press, lift) = (0, 0, 0) }
}

struct SlimeStep: Equatable {
    var place: CGPoint
    var press: Float
    var lift: Float
}

struct SlimeRoute: Equatable {
    static let beat = 0.46
    static let arc = 15.0
    let from: CGPoint
    let to: CGPoint
    let hops: Int

    init(from: CGPoint, to: CGPoint) {
        self.from = from
        self.to = to
        hops = max(1, Int((hypot(to.x - from.x, to.y - from.y) / 82).rounded(.up)))
    }

    var seconds: Double { Double(hops) * Self.beat }
    var way: Float { abs(to.x - from.x) < 8 ? 0 : to.x > from.x ? 1 : -1 }

    func step(at time: Double) -> SlimeStep {
        guard time < seconds else { return SlimeStep(place: to, press: 0, lift: 0) }
        let count = max(0, time) / Self.beat, hop = floor(count), phase = count - hop
        let air = min(max((phase - 0.22) / 0.56, 0), 1), glide = air * air * (3 - 2 * air), high = sin(air * .pi)
        let share = (hop + glide) / Double(hops)
        let crouch = phase < 0.22 ? sin(phase / 0.22 * .pi / 2) : phase > 0.78 ? sin((1 - phase) / 0.22 * .pi) * 0.9 : max(0, 1 - air * 5)
        return SlimeStep(
            place: CGPoint(x: from.x + (to.x - from.x) * share, y: from.y + (to.y - from.y) * share + high * Self.arc),
            press: Float(crouch) - Float(high) * 0.45, lift: Float(high)
        )
    }
}

enum SlimeWhim: Equatable {
    case stay
    case walk
    case wander
    case face(SlimeMoment)
    case dress
}

struct SlimeWorld {
    var free: CGRect
    var here: CGRect
    var home: CGRect
    var mouse: CGPoint
    var chosenPlace = false
    var livelyRight = false
    var livelyLeft = false
}

enum SlimeWill {
    static let faces: [SlimeMoment] = [.hello, .thinking, .proud, .surprised, .love, .uncertain]

    static func whim<G: RandomNumberGenerator>(busy: Bool, using dice: inout G) -> SlimeWhim {
        let roll = Double.random(in: 0..<1, using: &dice)
        if busy { return roll < 0.62 ? .walk : roll < 0.84 ? .wander : .stay }
        if roll < 0.34 { return .walk }
        if roll < 0.52 { return .wander }
        if roll < 0.72 { return .face(faces.randomElement(using: &dice) ?? .hello) }
        return roll < 0.90 ? .dress : .stay
    }

    static func wait<G: RandomNumberGenerator>(busy: Bool, alone: Double, using dice: inout G) -> Double {
        if busy { return .random(in: 6...10, using: &dice) }
        return alone < 600 ? .random(in: 12...24, using: &dice) : .random(in: 45...80, using: &dice)
    }

    static func spot<G: RandomNumberGenerator>(in world: SlimeWorld, using dice: inout G) -> CGPoint? {
        let side = world.here.width, reach = world.chosenPlace ? 190.0 : world.free.width * 0.5
        let floor = world.chosenPlace ? world.home.minY : world.free.minY + 6
        let low = max(world.free.minX + (world.livelyLeft ? 150 : 8), world.home.minX - reach)
        let high = min(world.free.maxX - side - (world.livelyRight ? 150 : 8), world.home.minX + reach)
        guard high > low else { return nil }
        for _ in 0..<24 {
            let place = CGPoint(x: .random(in: low...high, using: &dice), y: min(floor + .random(in: 0...34, using: &dice), world.free.maxY - side))
            let far = abs(place.x - world.here.minX), centre = CGPoint(x: place.x + side / 2, y: place.y + side / 2)
            let path = CGRect(x: min(place.x, world.here.minX), y: min(place.y, world.here.minY), width: far + side, height: side + 20)
            if far > 110, far < 620, hypot(centre.x - world.mouse.x, centre.y - world.mouse.y) > 210, !path.insetBy(dx: 0, dy: -20).contains(world.mouse) { return place }
        }
        return nil
    }
}

@MainActor
final class SlimeLife {
    struct Body {
        var here: () -> CGRect
        var put: (CGPoint) -> Void
        var world: () -> SlimeWorld?
        var busy: () -> Bool
        var alone: () -> Double
        var allowed: () -> Bool
        var settled: () -> Void
    }

    private let state: SlimeStateModel
    private let body: Body
    private var heart: Timer?
    private var legs: Timer?
    private var nextAt: TimeInterval
    private var dice = SystemRandomNumberGenerator()
    private var greeted: TimeInterval = -100
    private(set) var walks = 0
    var quickly = false

    init(state: SlimeStateModel, body: Body) {
        self.state = state
        self.body = body
        nextAt = CACurrentMediaTime() + 6
    }

    var isWalking: Bool { legs != nil }

    func begin() {
        let timer = Timer(timeInterval: 0.5, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.beat() } }
        RunLoop.main.add(timer, forMode: .common)
        heart = timer
    }

    func end() {
        heart?.invalidate()
        heart = nil
        halt()
    }

    func halt() {
        legs?.invalidate()
        legs = nil
        SlimeGait.shared.rest()
    }

    private func beat() {
        let now = CACurrentMediaTime()
        guard body.allowed() else {
            nextAt = max(nextAt, now + (quickly ? 0.5 : 3))
            return
        }
        greet(now)
        guard legs == nil, now >= nextAt else { return }
        let busy = body.busy(), whim = SlimeWill.whim(busy: busy, using: &dice)
        nextAt = now + (quickly ? 2.2 : SlimeWill.wait(busy: busy, alone: body.alone(), using: &dice))
        act(whim)
    }

    private func greet(_ now: TimeInterval) {
        guard let world = body.world(), legs == nil, now - greeted > 90, !body.busy() else { return }
        let near = hypot(world.here.midX - world.mouse.x, world.here.midY - world.mouse.y)
        guard near < 170, near > world.here.width * 0.45 else { return }
        greeted = now
        nextAt = max(nextAt, now + 5)
        state.feel(.hello, for: 2.2)
    }

    func act(_ whim: SlimeWhim) {
        switch whim {
        case .stay: break
        case .face(let face): state.feel(face, for: 2.8)
        case .dress: state.changeClothes()
        case .walk, .wander:
            guard let world = body.world(), let goal = SlimeWill.spot(in: world, using: &dice) else { return }
            walk(to: goal, doubting: whim == .wander)
        }
    }

    func walk(to goal: CGPoint, doubting: Bool = false) {
        halt()
        walks += 1
        let route = SlimeRoute(from: body.here().origin, to: goal), start = CACurrentMediaTime()
        let turnsAt = doubting && route.hops > 1 ? Double(max(1, route.hops / 2)) * SlimeRoute.beat : .infinity
        state.awaken(for: route.seconds + 1)
        SlimeGait.shared.way = route.way
        let timer = Timer(timeInterval: 1 / 60, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                let time = CACurrentMediaTime() - start, step = route.step(at: min(time, turnsAt))
                self.body.put(step.place)
                SlimeGait.shared.press = step.press
                SlimeGait.shared.lift = step.lift
                if time >= turnsAt { return self.changeMind() }
                guard time >= route.seconds else { return }
                self.halt()
                self.body.settled()
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        legs = timer
    }

    private func changeMind() {
        halt()
        body.settled()
        state.feel(Bool.random() ? .thinking : .surprised, for: 1.5)
        Task { @MainActor [weak self] in
            try? await Task.sleep(nanoseconds: 1_500_000_000)
            guard let self, self.legs == nil, self.body.allowed(), let world = self.body.world(), let goal = SlimeWill.spot(in: world, using: &self.dice) else { return }
            self.walk(to: goal)
        }
    }
}
