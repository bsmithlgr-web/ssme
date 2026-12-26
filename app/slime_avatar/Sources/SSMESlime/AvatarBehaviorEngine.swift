import CoreGraphics
import Foundation

public enum AvatarEmotion: String, Codable, CaseIterable, Equatable, Sendable {
    case joy = "joy"
    case enthusiasm = "enthusiasm"
    case curiosity = "curiosity"
    case concentration = "concentration"
    case hesitation = "hesitation"
    case surprise = "surprise"
    case obstacleFrustration = "obstacle_frustration"
    case calm = "calm"
    case satisfaction = "satisfaction"
    case riskConcern = "risk_concern"
    case ambiguityConfusion = "ambiguity_confusion"

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let raw = (try? container.decode(String.self))?
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased() ?? "calm"
        self = AvatarEmotion.fromRaw(raw) ?? .calm
    }

    public static func fromRaw(_ raw: String) -> AvatarEmotion? {
        switch raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
        case "joy": return .joy
        case "enthusiasm", "enthusiastic": return .enthusiasm
        case "curiosity", "curious": return .curiosity
        case "concentration", "focused": return .concentration
        case "hesitation", "hesitant": return .hesitation
        case "surprise", "surprised": return .surprise
        case "obstacle_frustration", "frustrated_obstacle", "frustration": return .obstacleFrustration
        case "calm", "idle": return .calm
        case "satisfaction", "satisfied", "confirmed": return .satisfaction
        case "risk_concern", "concerned", "frozen_stop", "approval_required": return .riskConcern
        case "ambiguity_confusion", "confused_ambiguous", "confused": return .ambiguityConfusion
        default: return nil
        }
    }

    public static func from(slimeEmotion: SlimeEmotion) -> AvatarEmotion {
        switch slimeEmotion {
        case .calm: return .calm
        case .curious: return .curiosity
        case .focused: return .concentration
        case .enthusiastic: return .enthusiasm
        case .joy: return .joy
        case .hesitation: return .hesitation
        case .surprise: return .surprise
        case .concerned: return .riskConcern
        case .frustratedObstacle: return .obstacleFrustration
        case .confusedAmbiguous: return .ambiguityConfusion
        case .frozenStop: return .riskConcern
        }
    }

    public var frenchLabel: String {
        switch self {
        case .joy: return tr("Joy")
        case .enthusiasm: return tr("Enthusiasm")
        case .curiosity: return tr("Curiosity")
        case .concentration: return tr("Focus")
        case .hesitation: return tr("Hesitation")
        case .surprise: return tr("Surprise")
        case .obstacleFrustration: return tr("Obstacle")
        case .calm: return tr("Calm")
        case .satisfaction: return tr("Satisfaction")
        case .riskConcern: return tr("Watchfulness")
        case .ambiguityConfusion: return tr("Doubt")
        }
    }
}

public enum AvatarEyeStyle: String, Equatable, Sendable {
    case calmGlossy
    case happyArc
    case starrySparkle
    case wideCurious
    case focusedCrisp
    case asymmetricHesitant
    case wideSurprise
    case furrowedObstacle
    case sereneSatisfied
    case alertConcern
    case confusedMismatch
    case frozenCross
}

public enum PseudopodGesture: String, CaseIterable, Equatable, Sendable {
    case resting
    case waving
    case pointingTowardOval
    case working
    case shielding
}

public struct AvatarExpressionParameters: Equatable, Sendable {
    public let emotion: AvatarEmotion
    public let eyeStyle: AvatarEyeStyle
    public let browTilt: Double
    public let mouthCurve: Double
    public let tintHue: Double
    public let bounceSpeed: Double
    public let anticipationSquash: Double
    public let pseudopodGesture: PseudopodGesture
    public let intensity: Double

    public init(
        emotion: AvatarEmotion,
        eyeStyle: AvatarEyeStyle,
        browTilt: Double,
        mouthCurve: Double,
        tintHue: Double,
        bounceSpeed: Double,
        anticipationSquash: Double,
        pseudopodGesture: PseudopodGesture,
        intensity: Double
    ) {
        self.emotion = emotion
        self.eyeStyle = eyeStyle
        self.browTilt = browTilt
        self.mouthCurve = mouthCurve
        self.tintHue = tintHue
        self.bounceSpeed = bounceSpeed
        self.anticipationSquash = anticipationSquash
        self.pseudopodGesture = pseudopodGesture
        self.intensity = min(max(intensity, 0.0), 1.0)
    }
}

public struct FissionDroplet: Identifiable, Equatable, Sendable {
    public let id: Int
    public let index: Int
    public let totalCount: Int
    public let angle: Double
    public let springRadiusX: CGFloat
    public let springRadiusY: CGFloat
    public let bobOffset: CGFloat
    public let scale: CGFloat
    public let depth: Double
    public let spread: Double
    public let tintShift: Double

    public var isFrontHalf: Bool {
        depth > 0
    }
}

public struct AvatarBehaviorSnapshot: Equatable, Sendable {
    public let emotion: AvatarEmotion
    public let parameters: AvatarExpressionParameters
    public let fissionDropletCount: Int
    public let isFrozen: Bool

    public init(
        emotion: AvatarEmotion,
        parameters: AvatarExpressionParameters,
        fissionDropletCount: Int,
        isFrozen: Bool
    ) {
        self.emotion = emotion
        self.parameters = parameters
        self.fissionDropletCount = fissionDropletCount
        self.isFrozen = isFrozen
    }
}

public enum AvatarBehaviorEngine {
    public static let maxFissionDroplets: Int = 6

    public static func fissionDropletCount(
        activeMissionCount: Int,
        isFrozen: Bool = false,
        daemonSplitHint: Int? = nil
    ) -> Int {
        guard !isFrozen else { return 0 }
        let hinted = max(0, daemonSplitHint ?? 0)
        if activeMissionCount >= 2 {
            return min(max(activeMissionCount, hinted), maxFissionDroplets)
        }
        if hinted >= 2 {
            return min(hinted, maxFissionDroplets)
        }
        return 0
    }

    public static func evaluate(
        engineState: String,
        activeMissionCount: Int,
        pendingApprovals: Int,
        uncertainCount: Int,
        confidence: Double,
        userInteracting: Bool,
        lastNotificationLevel: String?,
        isOvalVisible: Bool = false,
        daemonBehavior: AvatarBehaviorPayload? = nil
    ) -> AvatarBehaviorSnapshot {
        let stateUpper = engineState.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
        let notifLower = (lastNotificationLevel ?? "").trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let clampedConfidence = min(max(confidence, 0.0), 1.0)
        let isFrozen = (stateUpper == "EMERGENCY_STOP")

        let resolvedEmotion: AvatarEmotion
        let intensity: Double

        if isFrozen {
            resolvedEmotion = .riskConcern
            intensity = 1.0
        } else if pendingApprovals > 0 || stateUpper == "APPROVAL_REQUIRED" || notifLower == "risk" || notifLower == "warning" {
            resolvedEmotion = .riskConcern
            intensity = 0.86
        } else if notifLower == "error" || notifLower == "failed" || stateUpper == "FAILED" || stateUpper == "OBSTACLE" || stateUpper == "BLOCKED" {
            resolvedEmotion = .obstacleFrustration
            intensity = 0.80
        } else if notifLower == "surprise" || stateUpper == "SURPRISE" || stateUpper == "BARGE_IN" {
            resolvedEmotion = .surprise
            intensity = 0.88
        } else if stateUpper == "AMBIGUOUS" || stateUpper == "CLARIFICATION_REQUIRED" || clampedConfidence < 0.45 {
            resolvedEmotion = .ambiguityConfusion
            intensity = 0.74
        } else if uncertainCount > 0 || stateUpper == "UNCERTAIN" || (clampedConfidence < 0.72 && (activeMissionCount > 0 || userInteracting)) {
            resolvedEmotion = .hesitation
            intensity = 0.76
        } else if notifLower == "celebration" || stateUpper == "CELEBRATING" || (notifLower == "success" && userInteracting) {
            resolvedEmotion = .joy
            intensity = 0.90
        } else if notifLower == "success" || stateUpper == "CONFIRMED" {
            resolvedEmotion = .satisfaction
            intensity = 0.78
        } else if stateUpper == "LISTENING" || stateUpper == "OBSERVING" || (userInteracting && activeMissionCount == 0) {
            resolvedEmotion = .curiosity
            intensity = 0.76
        } else if stateUpper == "CREATING" || notifLower == "enthusiasm" || (activeMissionCount >= 2 && clampedConfidence >= 0.85) {
            resolvedEmotion = .enthusiasm
            intensity = 0.88
        } else if activeMissionCount >= 1 || stateUpper == "EXECUTING" || stateUpper == "PREPARING" || stateUpper == "WAITING_CONFLICT" {
            resolvedEmotion = .concentration
            intensity = 0.74
        } else if let daemonBehavior, daemonBehavior.emotion != .calm {
            resolvedEmotion = AvatarEmotion.from(slimeEmotion: daemonBehavior.emotion)
            intensity = daemonBehavior.intensity
        } else {
            resolvedEmotion = .calm
            intensity = 0.42
        }

        let params = expressionParameters(
            for: resolvedEmotion,
            intensity: intensity,
            isFrozen: isFrozen,
            isOvalVisible: isOvalVisible,
            activeMissionCount: activeMissionCount
        )

        let droplets = fissionDropletCount(
            activeMissionCount: activeMissionCount,
            isFrozen: isFrozen,
            daemonSplitHint: daemonBehavior?.splitDroplets
        )

        return AvatarBehaviorSnapshot(
            emotion: resolvedEmotion,
            parameters: params,
            fissionDropletCount: droplets,
            isFrozen: isFrozen
        )
    }

    public static func expressionParameters(
        for emotion: AvatarEmotion,
        intensity: Double = 0.72,
        isFrozen: Bool = false,
        isOvalVisible: Bool = false,
        activeMissionCount: Int = 0
    ) -> AvatarExpressionParameters {
        if isFrozen {
            return AvatarExpressionParameters(
                emotion: .riskConcern,
                eyeStyle: .frozenCross,
                browTilt: 0.0,
                mouthCurve: 0.0,
                tintHue: 0.98,
                bounceSpeed: 0.0,
                anticipationSquash: 0.0,
                pseudopodGesture: .shielding,
                intensity: 1.0
            )
        }

        let gesture: PseudopodGesture = {
            if emotion == .riskConcern {
                return .shielding
            }
            if isOvalVisible && (emotion == .concentration || emotion == .enthusiasm || emotion == .satisfaction || activeMissionCount > 0) {
                return .pointingTowardOval
            }
            switch emotion {
            case .joy, .enthusiasm:
                return .waving
            case .concentration, .obstacleFrustration:
                return .working
            case .riskConcern:
                return .shielding
            case .curiosity, .surprise:
                return isOvalVisible ? .pointingTowardOval : .waving
            case .calm, .satisfaction, .hesitation, .ambiguityConfusion:
                return .resting
            }
        }()

        switch emotion {
        case .joy:
            return AvatarExpressionParameters(
                emotion: .joy,
                eyeStyle: .happyArc,
                browTilt: -0.25,
                mouthCurve: 1.0,
                tintHue: 0.47,
                bounceSpeed: 7.2,
                anticipationSquash: 0.85,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .enthusiasm:
            return AvatarExpressionParameters(
                emotion: .enthusiasm,
                eyeStyle: .starrySparkle,
                browTilt: -0.20,
                mouthCurve: 0.92,
                tintHue: 0.51,
                bounceSpeed: 6.4,
                anticipationSquash: 0.80,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .curiosity:
            return AvatarExpressionParameters(
                emotion: .curiosity,
                eyeStyle: .wideCurious,
                browTilt: -0.45,
                mouthCurve: 0.35,
                tintHue: 0.49,
                bounceSpeed: 4.8,
                anticipationSquash: 0.45,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .concentration:
            return AvatarExpressionParameters(
                emotion: .concentration,
                eyeStyle: .focusedCrisp,
                browTilt: 0.48,
                mouthCurve: 0.18,
                tintHue: 0.59,
                bounceSpeed: 4.6,
                anticipationSquash: 0.52,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .hesitation:
            return AvatarExpressionParameters(
                emotion: .hesitation,
                eyeStyle: .asymmetricHesitant,
                browTilt: -0.62,
                mouthCurve: -0.20,
                tintHue: 0.74,
                bounceSpeed: 3.4,
                anticipationSquash: 0.36,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .surprise:
            return AvatarExpressionParameters(
                emotion: .surprise,
                eyeStyle: .wideSurprise,
                browTilt: -0.75,
                mouthCurve: 0.0,
                tintHue: 0.54,
                bounceSpeed: 8.4,
                anticipationSquash: 0.78,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .obstacleFrustration:
            return AvatarExpressionParameters(
                emotion: .obstacleFrustration,
                eyeStyle: .furrowedObstacle,
                browTilt: 0.88,
                mouthCurve: -0.68,
                tintHue: 0.04,
                bounceSpeed: 5.8,
                anticipationSquash: 0.42,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .calm:
            return AvatarExpressionParameters(
                emotion: .calm,
                eyeStyle: .calmGlossy,
                browTilt: 0.0,
                mouthCurve: 0.45,
                tintHue: 0.55,
                bounceSpeed: 2.2,
                anticipationSquash: 0.22,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .satisfaction:
            return AvatarExpressionParameters(
                emotion: .satisfaction,
                eyeStyle: .sereneSatisfied,
                browTilt: -0.10,
                mouthCurve: 0.74,
                tintHue: 0.45,
                bounceSpeed: 3.0,
                anticipationSquash: 0.34,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .riskConcern:
            return AvatarExpressionParameters(
                emotion: .riskConcern,
                eyeStyle: .alertConcern,
                browTilt: -0.68,
                mouthCurve: -0.15,
                tintHue: 0.11,
                bounceSpeed: 5.0,
                anticipationSquash: 0.30,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        case .ambiguityConfusion:
            return AvatarExpressionParameters(
                emotion: .ambiguityConfusion,
                eyeStyle: .confusedMismatch,
                browTilt: -0.35,
                mouthCurve: -0.30,
                tintHue: 0.67,
                bounceSpeed: 2.8,
                anticipationSquash: 0.32,
                pseudopodGesture: gesture,
                intensity: intensity
            )
        }
    }

    public static func computeFissionDroplets(
        count: Int,
        spread: Double,
        time: TimeInterval
    ) -> [FissionDroplet] {
        guard count > 0, spread > 0.02 else { return [] }
        let clamped = min(max(count, 1), maxFissionDroplets)
        let clampedSpread = min(max(spread, 0.0), 1.0)
        let springFactor = clampedSpread + sin(clampedSpread * .pi) * 0.08

        return (0..<clamped).map { i in
            let baseAngle = (Double(i) / Double(clamped)) * .pi * 2.0 + 0.35
            let orbitSpeed = 1.25 + Double(i % 2) * 0.18
            let angle = baseAngle + time * orbitSpeed
            let depth = sin(angle)
            let radiusX = (65.0 + CGFloat(i % 2) * 6.5) * CGFloat(springFactor)
            let radiusY = (28.0 + CGFloat(i % 3) * 4.5) * CGFloat(springFactor)
            let bob = CGFloat(sin(time * 3.6 + Double(i) * 1.35)) * 3.2 * CGFloat(clampedSpread)
            let perspective = 0.80 + CGFloat((depth + 1.0) * 0.15)
            let scale = perspective * CGFloat(0.42 + 0.58 * clampedSpread)

            return FissionDroplet(
                id: i,
                index: i,
                totalCount: clamped,
                angle: angle,
                springRadiusX: radiusX,
                springRadiusY: radiusY,
                bobOffset: bob,
                scale: scale,
                depth: depth,
                spread: clampedSpread,
                tintShift: Double(i) * 0.025
            )
        }
    }

    public static func computeGazeOffset(
        isOvalVisible: Bool,
        ovalIsOnLeft: Bool,
        isFrozen: Bool,
        emotion: AvatarEmotion,
        time: TimeInterval
    ) -> CGPoint {
        guard !isFrozen else { return .zero }

        if isOvalVisible {
            let dirX: CGFloat = ovalIsOnLeft ? -2.6 : 2.6
            let microScanX = CGFloat(sin(time * 1.4)) * 0.45
            let microScanY = CGFloat(cos(time * 1.1)) * 0.35 - 0.35
            return CGPoint(x: dirX + microScanX, y: microScanY)
        }

        switch emotion {
        case .curiosity, .ambiguityConfusion:
            return CGPoint(
                x: CGFloat(sin(time * 1.3)) * 1.5,
                y: -0.6 + CGFloat(cos(time * 0.9)) * 0.4
            )
        case .hesitation:
            return CGPoint(x: 1.4 + CGFloat(sin(time * 0.8)) * 0.6, y: -0.5)
        case .calm, .satisfaction:
            return CGPoint(
                x: CGFloat(sin(time * 0.55)) * 0.8,
                y: CGFloat(cos(time * 0.45)) * 0.35
            )
        default:
            return .zero
        }
    }

    public static func computeAutonomousDrift(
        time: TimeInterval,
        isFrozen: Bool,
        isHovered: Bool,
        ovalIsOnLeft: Bool
    ) -> CGSize {
        guard !isFrozen else { return .zero }
        let dampen: Double = isHovered ? 0.35 : 1.0
        let edgeBiasX: Double = ovalIsOnLeft ? -0.8 : 0.8
        let dx = (sin(time * 0.62) * 2.6 + edgeBiasX) * dampen
        let dy = (cos(time * 0.48) * 2.2) * dampen
        return CGSize(width: CGFloat(dx), height: CGFloat(dy))
    }
}
