import SwiftUI

private struct SlimePalette {
    let bodyTop: Color
    let bodyMid: Color
    let bodyBottom: Color
    let subsurface: Color
    let rimLight: Color
    let aura: Color
    let eyeIris: Color
    let blush: Color
    let badgeAccent: Color

    static func forEmotion(_ emotion: SlimeEmotion, intensity: Double = 0.65) -> SlimePalette {
        let boost = 0.88 + min(max(intensity, 0.0), 1.0) * 0.12
        switch emotion {
        case .calm:
            return SlimePalette(
                bodyTop: Color(red: 0.45, green: 0.89, blue: 1.00).opacity(0.84),
                bodyMid: Color(red: 0.19, green: 0.72, blue: 0.96).opacity(0.80),
                bodyBottom: Color(red: 0.14, green: 0.56, blue: 0.90).opacity(0.88),
                subsurface: Color(red: 0.68, green: 0.97, blue: 1.00).opacity(0.72),
                rimLight: Color(red: 0.82, green: 0.98, blue: 1.00).opacity(0.85),
                aura: Color(red: 0.25, green: 0.82, blue: 1.00),
                eyeIris: Color(red: 0.36, green: 0.88, blue: 1.00),
                blush: Color(red: 1.00, green: 0.50, blue: 0.64),
                badgeAccent: Color(red: 0.22, green: 0.80, blue: 0.98)
            )
        case .curious:
            return SlimePalette(
                bodyTop: Color(red: 0.48, green: 0.98, blue: 0.91).opacity(0.88),
                bodyMid: Color(red: 0.14, green: 0.86, blue: 0.82).opacity(0.84),
                bodyBottom: Color(red: 0.10, green: 0.68, blue: 0.78).opacity(0.90),
                subsurface: Color(red: 0.76, green: 1.00, blue: 0.95).opacity(0.80 * boost),
                rimLight: Color(red: 0.86, green: 1.00, blue: 0.97).opacity(0.92),
                aura: Color(red: 0.20, green: 0.96, blue: 0.84),
                eyeIris: Color(red: 0.45, green: 1.00, blue: 0.90),
                blush: Color(red: 1.00, green: 0.54, blue: 0.68),
                badgeAccent: Color(red: 0.18, green: 0.92, blue: 0.80)
            )
        case .focused:
            return SlimePalette(
                bodyTop: Color(red: 0.44, green: 0.86, blue: 1.00).opacity(0.88),
                bodyMid: Color(red: 0.26, green: 0.56, blue: 0.98).opacity(0.84),
                bodyBottom: Color(red: 0.24, green: 0.36, blue: 0.88).opacity(0.90),
                subsurface: Color(red: 0.62, green: 0.88, blue: 1.00).opacity(0.76 * boost),
                rimLight: Color(red: 0.78, green: 0.92, blue: 1.00).opacity(0.90),
                aura: Color(red: 0.34, green: 0.62, blue: 1.00),
                eyeIris: Color(red: 0.48, green: 0.84, blue: 1.00),
                blush: Color(red: 1.00, green: 0.50, blue: 0.68),
                badgeAccent: Color(red: 0.36, green: 0.60, blue: 1.00)
            )
        case .enthusiastic:
            return SlimePalette(
                bodyTop: Color(red: 0.58, green: 0.96, blue: 1.00).opacity(0.90),
                bodyMid: Color(red: 0.28, green: 0.84, blue: 0.94).opacity(0.86),
                bodyBottom: Color(red: 0.44, green: 0.52, blue: 0.96).opacity(0.90),
                subsurface: Color(red: 1.00, green: 0.92, blue: 0.66).opacity(0.82 * boost),
                rimLight: Color(red: 0.96, green: 0.98, blue: 1.00).opacity(0.95),
                aura: Color(red: 0.38, green: 0.94, blue: 0.92),
                eyeIris: Color(red: 1.00, green: 0.88, blue: 0.48),
                blush: Color(red: 1.00, green: 0.48, blue: 0.68),
                badgeAccent: Color(red: 0.34, green: 0.90, blue: 0.86)
            )
        case .joy:
            return SlimePalette(
                bodyTop: Color(red: 0.56, green: 0.98, blue: 0.88).opacity(0.90),
                bodyMid: Color(red: 0.20, green: 0.88, blue: 0.78).opacity(0.86),
                bodyBottom: Color(red: 0.14, green: 0.72, blue: 0.72).opacity(0.90),
                subsurface: Color(red: 0.82, green: 1.00, blue: 0.94).opacity(0.82 * boost),
                rimLight: Color(red: 0.90, green: 1.00, blue: 0.96).opacity(0.95),
                aura: Color(red: 0.24, green: 0.96, blue: 0.76),
                eyeIris: Color(red: 0.50, green: 1.00, blue: 0.88),
                blush: Color(red: 1.00, green: 0.52, blue: 0.66),
                badgeAccent: Color(red: 0.20, green: 0.88, blue: 0.72)
            )
        case .hesitation:
            return SlimePalette(
                bodyTop: Color(red: 0.80, green: 0.64, blue: 1.00).opacity(0.86),
                bodyMid: Color(red: 0.58, green: 0.38, blue: 0.94).opacity(0.84),
                bodyBottom: Color(red: 0.42, green: 0.24, blue: 0.78).opacity(0.90),
                subsurface: Color(red: 0.88, green: 0.78, blue: 1.00).opacity(0.72),
                rimLight: Color(red: 0.92, green: 0.85, blue: 1.00).opacity(0.88),
                aura: Color(red: 0.66, green: 0.44, blue: 0.98),
                eyeIris: Color(red: 0.82, green: 0.66, blue: 1.00),
                blush: Color(red: 1.00, green: 0.52, blue: 0.76),
                badgeAccent: Color(red: 0.66, green: 0.44, blue: 0.98)
            )
        case .surprise:
            return SlimePalette(
                bodyTop: Color(red: 0.76, green: 0.97, blue: 1.00).opacity(0.92),
                bodyMid: Color(red: 0.32, green: 0.84, blue: 1.00).opacity(0.86),
                bodyBottom: Color(red: 0.22, green: 0.64, blue: 0.98).opacity(0.90),
                subsurface: Color(red: 0.95, green: 0.99, blue: 1.00).opacity(0.88),
                rimLight: Color.white.opacity(0.96),
                aura: Color(red: 0.50, green: 0.92, blue: 1.00),
                eyeIris: Color(red: 0.60, green: 0.94, blue: 1.00),
                blush: Color(red: 1.00, green: 0.56, blue: 0.68),
                badgeAccent: Color(red: 0.42, green: 0.86, blue: 1.00)
            )
        case .concerned:
            return SlimePalette(
                bodyTop: Color(red: 1.00, green: 0.88, blue: 0.46).opacity(0.88),
                bodyMid: Color(red: 0.98, green: 0.68, blue: 0.20).opacity(0.84),
                bodyBottom: Color(red: 0.86, green: 0.48, blue: 0.12).opacity(0.90),
                subsurface: Color(red: 1.00, green: 0.94, blue: 0.68).opacity(0.76),
                rimLight: Color(red: 1.00, green: 0.95, blue: 0.76).opacity(0.90),
                aura: Color(red: 1.00, green: 0.74, blue: 0.22),
                eyeIris: Color(red: 1.00, green: 0.82, blue: 0.32),
                blush: Color(red: 1.00, green: 0.44, blue: 0.42),
                badgeAccent: Color(red: 0.98, green: 0.68, blue: 0.18)
            )
        case .frustratedObstacle:
            return SlimePalette(
                bodyTop: Color(red: 1.00, green: 0.68, blue: 0.50).opacity(0.88),
                bodyMid: Color(red: 0.96, green: 0.44, blue: 0.36).opacity(0.86),
                bodyBottom: Color(red: 0.78, green: 0.26, blue: 0.30).opacity(0.92),
                subsurface: Color(red: 1.00, green: 0.82, blue: 0.72).opacity(0.72),
                rimLight: Color(red: 1.00, green: 0.86, blue: 0.80).opacity(0.90),
                aura: Color(red: 0.98, green: 0.48, blue: 0.38),
                eyeIris: Color(red: 1.00, green: 0.72, blue: 0.52),
                blush: Color(red: 1.00, green: 0.36, blue: 0.40),
                badgeAccent: Color(red: 0.96, green: 0.44, blue: 0.36)
            )
        case .confusedAmbiguous:
            return SlimePalette(
                bodyTop: Color(red: 0.74, green: 0.78, blue: 1.00).opacity(0.88),
                bodyMid: Color(red: 0.48, green: 0.54, blue: 0.96).opacity(0.84),
                bodyBottom: Color(red: 0.38, green: 0.36, blue: 0.84).opacity(0.90),
                subsurface: Color(red: 0.88, green: 0.90, blue: 1.00).opacity(0.78),
                rimLight: Color(red: 0.92, green: 0.94, blue: 1.00).opacity(0.90),
                aura: Color(red: 0.58, green: 0.62, blue: 1.00),
                eyeIris: Color(red: 0.78, green: 0.80, blue: 1.00),
                blush: Color(red: 1.00, green: 0.56, blue: 0.76),
                badgeAccent: Color(red: 0.54, green: 0.58, blue: 0.98)
            )
        case .frozenStop:
            return SlimePalette(
                bodyTop: Color(red: 0.98, green: 0.42, blue: 0.48).opacity(0.88),
                bodyMid: Color(red: 0.82, green: 0.16, blue: 0.26).opacity(0.88),
                bodyBottom: Color(red: 0.56, green: 0.08, blue: 0.18).opacity(0.94),
                subsurface: Color(red: 1.00, green: 0.64, blue: 0.68).opacity(0.55),
                rimLight: Color(red: 1.00, green: 0.76, blue: 0.80).opacity(0.88),
                aura: Color(red: 0.96, green: 0.22, blue: 0.30),
                eyeIris: Color(red: 1.00, green: 0.65, blue: 0.68),
                blush: Color.clear,
                badgeAccent: Color(red: 0.94, green: 0.24, blue: 0.30)
            )
        }
    }

    static func forAvatarEmotion(
        _ emotion: AvatarEmotion,
        isFrozen: Bool = false,
        intensity: Double = 0.65
    ) -> SlimePalette {
        if isFrozen {
            return forEmotion(.frozenStop, intensity: 1.0)
        }
        switch emotion {
        case .calm: return forEmotion(.calm, intensity: intensity)
        case .curiosity: return forEmotion(.curious, intensity: intensity)
        case .concentration: return forEmotion(.focused, intensity: intensity)
        case .enthusiasm: return forEmotion(.enthusiastic, intensity: intensity)
        case .joy: return forEmotion(.joy, intensity: intensity)
        case .hesitation: return forEmotion(.hesitation, intensity: intensity)
        case .surprise: return forEmotion(.surprise, intensity: intensity)
        case .riskConcern: return forEmotion(.concerned, intensity: intensity)
        case .obstacleFrustration: return forEmotion(.frustratedObstacle, intensity: intensity)
        case .ambiguityConfusion: return forEmotion(.confusedAmbiguous, intensity: intensity)
        case .satisfaction:
            let boost = 0.88 + min(max(intensity, 0.0), 1.0) * 0.12
            return SlimePalette(
                bodyTop: Color(red: 0.46, green: 0.95, blue: 0.88).opacity(0.88),
                bodyMid: Color(red: 0.16, green: 0.80, blue: 0.76).opacity(0.84),
                bodyBottom: Color(red: 0.10, green: 0.60, blue: 0.66).opacity(0.90),
                subsurface: Color(red: 0.78, green: 1.00, blue: 0.94).opacity(0.78 * boost),
                rimLight: Color(red: 0.88, green: 1.00, blue: 0.97).opacity(0.92),
                aura: Color(red: 0.22, green: 0.90, blue: 0.78),
                eyeIris: Color(red: 0.44, green: 0.96, blue: 0.86),
                blush: Color(red: 1.00, green: 0.56, blue: 0.68),
                badgeAccent: Color(red: 0.18, green: 0.84, blue: 0.74)
            )
        }
    }
}

public struct AnimeSlimeView: View {
    @ObservedObject public var state: SlimeStateModel
    public var previewEmotionOverride: SlimeEmotion?
    public var previewAvatarEmotionOverride: AvatarEmotion?
    public var onSlimeTap: () -> Void
    public var onBadgeTap: () -> Void
    public var onDragChanged: ((CGSize) -> Void)?
    public var onDragEnded: (() -> Void)?

    public static let canvasSize: CGFloat = 158
    private static let reach = canvasSize / 188

    public init(
        state: SlimeStateModel,
        previewEmotionOverride: SlimeEmotion? = nil,
        previewAvatarEmotionOverride: AvatarEmotion? = nil,
        onSlimeTap: @escaping () -> Void = {},
        onBadgeTap: @escaping () -> Void = {},
        onDragChanged: ((CGSize) -> Void)? = nil,
        onDragEnded: (() -> Void)? = nil
    ) {
        self.state = state
        self.previewEmotionOverride = previewEmotionOverride
        self.previewAvatarEmotionOverride = previewAvatarEmotionOverride
        self.onSlimeTap = onSlimeTap
        self.onBadgeTap = onBadgeTap
        self.onDragChanged = onDragChanged
        self.onDragEnded = onDragEnded
    }

    private var activeEmotion: SlimeEmotion {
        if let legacy = previewEmotionOverride { return legacy }
        if let avatar = previewAvatarEmotionOverride {
            switch avatar {
            case .calm, .satisfaction: return .calm
            case .curiosity: return .curious
            case .concentration: return .focused
            case .enthusiasm: return .enthusiastic
            case .joy: return .joy
            case .hesitation: return .hesitation
            case .surprise: return .surprise
            case .riskConcern: return .concerned
            case .obstacleFrustration: return .frustratedObstacle
            case .ambiguityConfusion: return .confusedAmbiguous
            }
        }
        return state.effectiveEmotion
    }

    private var activeAvatarEmotion: AvatarEmotion {
        if let override = previewAvatarEmotionOverride { return override }
        if let legacy = previewEmotionOverride { return AvatarEmotion.from(slimeEmotion: legacy) }
        return state.currentEmotion
    }

    private var isFrozenState: Bool {
        if previewAvatarEmotionOverride != nil { return false }
        if let legacy = previewEmotionOverride { return legacy == .frozenStop }
        return state.behaviorSnapshot.isFrozen || state.effectiveEmotion == .frozenStop
    }

    public var body: some View {
        ZStack {
            if GelRenderer.shared != nil {
                LivingSlimeView(
                    moment: state.moment,
                    voice: state.audioLevel,
                    poke: state.bounceImpulseTime,
                    companions: state.activeMissionCount > 1 ? state.activeMissionCount : 0,
                    visible: state.isAvatarVisible,
                    belly: state.belly,
                    side: Self.canvasSize,
                    costume: state.costume,
                    worn: state.appDye
                )
                .frame(width: Self.canvasSize, height: Self.canvasSize)
            } else {
            TimelineView(.animation(minimumInterval: 1.0 / 60.0)) { timeline in
                let now = timeline.date
                let t = now.timeIntervalSinceReferenceDate
                let mood = state.currentMood
                let emotion = activeEmotion
                let avatarEmotion = activeAvatarEmotion
                let frozen = isFrozenState
                let expression = AvatarBehaviorEngine.expressionParameters(
                    for: avatarEmotion,
                    intensity: state.effectiveEmotionIntensity,
                    isFrozen: frozen,
                    isOvalVisible: state.isOvalVisible,
                    activeMissionCount: state.activeMissionCount
                )
                let palette = SlimePalette.forAvatarEmotion(
                    avatarEmotion,
                    isFrozen: frozen,
                    intensity: expression.intensity
                )
                let gazeOffset = AvatarBehaviorEngine.computeGazeOffset(
                    isOvalVisible: state.isOvalVisible,
                    ovalIsOnLeft: state.ovalIsOnLeft,
                    isFrozen: frozen,
                    emotion: avatarEmotion,
                    time: t
                )
                let drift = AvatarBehaviorEngine.computeAutonomousDrift(
                    time: t,
                    isFrozen: frozen,
                    isHovered: state.isSlimeHovered,
                    ovalIsOnLeft: state.ovalIsOnLeft
                )

                let impulseDt = max(0, now.timeIntervalSince(state.bounceImpulseTime))
                let bounceEnergy = impulseDt < 1.35
                    ? exp(-5.2 * impulseDt) * cos(18.0 * impulseDt)
                    : 0.0

                let targetDroplets = state.effectiveSplitDroplets
                let effectiveDropletCount = targetDroplets > 0 ? targetDroplets : state.lastVisibleDropletCount
                let dropletSpread = state.currentMitosisSpread(at: now)
                let fissionDroplets = AvatarBehaviorEngine.computeFissionDroplets(
                    count: effectiveDropletCount,
                    spread: dropletSpread,
                    time: t
                )

                let moteCount: Int = {
                    if frozen { return 0 }
                    if mood == .executing || avatarEmotion == .concentration || avatarEmotion == .enthusiasm {
                        return min(max(state.activeMissionCount, 1), 10)
                    }
                    return 0
                }()

                Canvas { ctx, size in
                    drawSlimeScene(
                        ctx: &ctx,
                        size: size,
                        t: t,
                        mood: mood,
                        emotion: emotion,
                        avatarEmotion: avatarEmotion,
                        expression: expression,
                        isFrozen: frozen,
                        gazeOffset: gazeOffset,
                        drift: drift,
                        palette: palette,
                        audioLevel: state.audioLevel,
                        bounceEnergy: bounceEnergy,
                        moteCount: moteCount,
                        fissionDroplets: fissionDroplets,
                        isSpeaking: state.isSpeaking,
                        isListening: state.isListening,
                        isHovered: state.isSlimeHovered,
                        isProjectingTowardOval: state.isProjectingTowardOval,
                        ovalIsOnLeft: state.ovalIsOnLeft
                    )
                }
                .frame(width: Self.canvasSize, height: Self.canvasSize)
            }
            }

            SlimeInteractiveHitLayer(
                onTap: {
                    state.triggerBounce()
                    onSlimeTap()
                },
                onHoverChanged: { hovered in
                    state.isSlimeHovered = hovered
                },
                onDragDelta: { delta in
                    onDragChanged?(delta)
                },
                onDragEnd: {
                    onDragEnded?()
                }
            )
            .frame(width: 114 * Self.reach, height: 104 * Self.reach)
            .offset(y: 6 * Self.reach)

            if state.activeMissionCount > 0, !state.isListening {
                Color.clear
                    .contentShape(Ellipse())
                    .frame(width: 60 * Self.reach, height: 46 * Self.reach)
                    .offset(y: 46 * Self.reach)
                    .onTapGesture {
                        state.triggerBounce()
                        onBadgeTap()
                    }
                    .help(tr("See what I am doing"))
            }

            if GelRenderer.shared != nil {
                EmptyView()
            } else if state.currentMood == .approvalRequired || activeEmotion == .concerned {
                moodStatusPill(symbol: "!", color: Color(red: 1.0, green: 0.72, blue: 0.16))
                    .offset(x: 44, y: -36)
                    .allowsHitTesting(false)
            } else if state.currentMood == .uncertain || activeEmotion == .hesitation || activeEmotion == .confusedAmbiguous {
                moodStatusPill(symbol: "?", color: Color(red: 0.68, green: 0.45, blue: 1.0))
                    .offset(x: 44, y: -36)
                    .allowsHitTesting(false)
            }

            if state.activeMissionCount > 0, GelRenderer.shared == nil {
                Button(action: {
                    state.triggerBounce()
                    onBadgeTap()
                }) {
                    Text("\(state.activeMissionCount)")
                        .font(.system(size: 11, weight: .bold, design: .rounded))
                        .monospacedDigit()
                        .foregroundStyle(.white)
                        .padding(.horizontal, 7)
                        .padding(.vertical, 3)
                        .background(
                            Capsule(style: .continuous)
                                .fill(
                                    LinearGradient(
                                        colors: [
                                            SlimePalette.forEmotion(activeEmotion, intensity: state.effectiveEmotionIntensity).badgeAccent,
                                            Color(red: 0.16, green: 0.24, blue: 0.46)
                                        ],
                                        startPoint: .topLeading,
                                        endPoint: .bottomTrailing
                                    )
                                )
                                .overlay(
                                    Capsule(style: .continuous)
                                        .stroke(Color.white.opacity(0.45), lineWidth: 1)
                                )
                                .shadow(color: Color.black.opacity(0.32), radius: 5, y: 2)
                        )
                }
                .buttonStyle(.plain)
                .offset(x: 44, y: 36)
                .help("\(tr("See the active tasks")) (\(state.activeMissionCount))")
            }

            if !state.isConnected {
                Circle()
                    .fill(Color(red: 0.96, green: 0.36, blue: 0.38))
                    .frame(width: 8, height: 8)
                    .overlay(Circle().stroke(Color.white.opacity(0.7), lineWidth: 1))
                    .shadow(color: Color.red.opacity(0.55), radius: 4)
                    .offset(x: -42, y: 36)
                    .allowsHitTesting(false)
                    .help(tr("Connecting to SSME…"))
            }
        }
        .frame(width: Self.canvasSize, height: Self.canvasSize)
        .scaleEffect(state.isAvatarPopShown ? 1.0 : 0.04)
        .opacity(state.isAvatarPopShown ? 1.0 : 0.0)
        .animation(.spring(response: 0.36, dampingFraction: 0.64), value: state.isAvatarPopShown)
        .contentShape(Rectangle())
        .onAppear {
            state.syncMitosisTransitionIfNeeded()
        }
        .onChange(of: state.effectiveSplitDroplets) { _, _ in
            state.syncMitosisTransitionIfNeeded()
        }
    }

    private func moodStatusPill(symbol: String, color: Color) -> some View {
        ZStack {
            Circle()
                .fill(color.opacity(0.28))
                .frame(width: 28, height: 28)
                .blur(radius: 3)
            Circle()
                .fill(color)
                .frame(width: 21, height: 21)
                .overlay(Circle().stroke(Color.white.opacity(0.65), lineWidth: 1.2))
                .shadow(color: color.opacity(0.65), radius: 6, y: 1)
            Text(symbol)
                .font(.system(size: 12, weight: .heavy, design: .rounded))
                .foregroundStyle(Color(red: 0.08, green: 0.07, blue: 0.12))
        }
    }

    private func drawSlimeScene(
        ctx: inout GraphicsContext,
        size: CGSize,
        t: TimeInterval,
        mood: SlimeMood,
        emotion: SlimeEmotion,
        avatarEmotion: AvatarEmotion,
        expression: AvatarExpressionParameters,
        isFrozen: Bool,
        gazeOffset: CGPoint,
        drift: CGSize,
        palette: SlimePalette,
        audioLevel: Double,
        bounceEnergy: Double,
        moteCount: Int,
        fissionDroplets: [FissionDroplet],
        isSpeaking: Bool,
        isListening: Bool,
        isHovered: Bool,
        isProjectingTowardOval: Bool,
        ovalIsOnLeft: Bool
    ) {
        let cx = size.width * 0.5 + drift.width
        let baseCenterY = size.height * 0.56 + drift.height
        let intensity = expression.intensity
        let k = 0.65 + intensity * 0.45

        var scaleX: CGFloat = 1.0
        var scaleY: CGFloat = 1.0
        var bobY: CGFloat = 0.0
        var wobbleAmp: CGFloat = 1.4
        var tiltDegrees: Double = 0.0

        if isFrozen {
            scaleX = 1.0
            scaleY = 1.0
            bobY = 0.0
            wobbleAmp = 0.0
            tiltDegrees = 0.0
        } else {
            switch avatarEmotion {
            case .calm:
                let breath = sin(t * 2.3)
                scaleX = 1.0 + CGFloat(breath) * 0.036
                scaleY = 1.0 - CGFloat(breath) * 0.042
                bobY = CGFloat(sin(t * 1.9 - 0.5)) * 2.8
                wobbleAmp = 1.3
                tiltDegrees = sin(t * 1.1) * 1.2

            case .satisfaction:
                let glowBreath = sin(t * 3.0)
                scaleX = 1.02 + CGFloat(glowBreath) * 0.038
                scaleY = 0.99 - CGFloat(glowBreath) * 0.034
                bobY = -2.2 + CGFloat(sin(t * 2.6)) * 3.2
                wobbleAmp = 1.5
                tiltDegrees = sin(t * 1.8) * 2.4

            case .curiosity:
                let pulse = sin(t * 5.0) * 0.028 + audioLevel * 0.08
                scaleX = 1.0 - CGFloat(pulse * 0.52)
                scaleY = 1.05 + CGFloat(pulse * 0.88)
                bobY = -3.0 + CGFloat(sin(t * 4.2)) * 2.4 - CGFloat(audioLevel) * 4.5
                wobbleAmp = 1.8
                tiltDegrees = -6.5 * k + sin(t * 2.4) * 1.8

            case .concentration:
                let cycle = abs(sin(t * 4.8))
                let hop = pow(cycle, 0.72)
                bobY = -CGFloat(hop) * CGFloat(10.5 * k)
                scaleX = 1.06 - CGFloat(hop) * 0.12
                scaleY = 0.93 + CGFloat(hop) * 0.15
                wobbleAmp = 1.9
                tiltDegrees = (ovalIsOnLeft ? -3.2 : 3.2) * k

            case .enthusiasm:
                let jump = abs(sin(t * 6.4))
                bobY = -CGFloat(jump) * CGFloat(13.0 * k) - 2.0
                scaleX = 1.09 - CGFloat(jump) * 0.16
                scaleY = 0.90 + CGFloat(jump) * 0.20
                wobbleAmp = 2.5
                tiltDegrees = sin(t * 5.2) * 5.2 * k

            case .joy:
                let jump = abs(sin(t * 7.2))
                bobY = -CGFloat(jump) * CGFloat(14.5 * k)
                scaleX = 1.10 - CGFloat(jump) * 0.18
                scaleY = 0.88 + CGFloat(jump) * 0.22
                wobbleAmp = 2.4
                tiltDegrees = sin(t * 4.0) * 3.8

            case .hesitation:
                let wobble = sin(t * 5.6)
                scaleX = 1.0 + CGFloat(wobble) * 0.052
                scaleY = 1.0 - CGFloat(wobble) * 0.048
                bobY = CGFloat(sin(t * 2.8)) * 2.2
                wobbleAmp = 3.2
                tiltDegrees = 4.2 + sin(t * 3.2) * 2.0

            case .surprise:
                let recoil = sin(t * 9.5) * 0.025
                scaleX = 0.91 + CGFloat(recoil)
                scaleY = 1.12 - CGFloat(recoil)
                bobY = -8.0 + CGFloat(abs(sin(t * 5.5))) * -3.5
                wobbleAmp = 2.1
                tiltDegrees = sin(t * 8.0) * 2.2

            case .riskConcern:
                let alert = sin(t * 6.2)
                scaleX = 1.0 + CGFloat(alert) * 0.026
                scaleY = 1.03 - CGFloat(alert) * 0.026
                bobY = -2.0 + CGFloat(abs(sin(t * 3.1))) * -3.2
                wobbleAmp = 1.3
                tiltDegrees = -2.0

            case .obstacleFrustration:
                let tremor = sin(t * 17.0) * 0.018 * k
                scaleX = 1.07 + CGFloat(tremor)
                scaleY = 0.92 - CGFloat(tremor)
                bobY = 1.8 + CGFloat(abs(sin(t * 4.5))) * -1.8
                wobbleAmp = 2.2
                tiltDegrees = sin(t * 14.0) * 1.4

            case .ambiguityConfusion:
                let sway = sin(t * 2.2)
                scaleX = 1.02 + CGFloat(sway) * 0.038
                scaleY = 0.99 - CGFloat(sway) * 0.034
                bobY = CGFloat(sin(t * 3.0)) * 2.6
                wobbleAmp = 2.8
                tiltDegrees = sway * 8.2
            }
        }

        scaleX -= CGFloat(bounceEnergy) * 0.11
        scaleY += CGFloat(bounceEnergy) * 0.13
        bobY -= CGFloat(max(0, bounceEnergy)) * 5.0
        if isHovered && !isFrozen {
            bobY -= 2.2
            scaleX *= 1.02
            scaleY *= 1.02
        }
        if isSpeaking && !isFrozen {
            let talk = sin(t * 14.0) * 0.022
            scaleY += CGFloat(talk)
            scaleX -= CGFloat(talk) * 0.7
        }

        let cy = baseCenterY + bobY
        let halfW: CGFloat = 45.0 * scaleX
        let halfH: CGFloat = 36.5 * scaleY

        if isListening || mood == .listening {
            drawListeningRipples(ctx: &ctx, center: CGPoint(x: cx, y: cy), t: t, audioLevel: audioLevel, color: palette.aura)
        }

        let auraRadius = 58.0 + (isListening ? audioLevel * 12.0 : sin(t * 2.4) * 3.0)
        let auraRect = CGRect(
            x: cx - auraRadius,
            y: cy - auraRadius + 2,
            width: auraRadius * 2,
            height: auraRadius * 2
        )
        ctx.fill(
            Path(ellipseIn: auraRect),
            with: .radialGradient(
                Gradient(colors: [
                    palette.aura.opacity(isListening ? 0.34 : 0.24),
                    palette.aura.opacity(0.08),
                    palette.aura.opacity(0.0)
                ]),
                center: CGPoint(x: cx, y: cy + 2),
                startRadius: 12,
                endRadius: auraRadius
            )
        )

        let shadowScale = max(0.65, 1.0 - (-bobY / 28.0))
        let shadowW = halfW * 1.42 * shadowScale
        let shadowH = 11.0 * shadowScale
        let shadowRect = CGRect(x: cx - shadowW * 0.5, y: baseCenterY + 34 - shadowH * 0.5, width: shadowW, height: shadowH)
        ctx.fill(
            Path(ellipseIn: shadowRect),
            with: .radialGradient(
                Gradient(colors: [
                    Color.black.opacity(0.24 * shadowScale),
                    palette.aura.opacity(0.14 * shadowScale),
                    Color.clear
                ]),
                center: CGPoint(x: cx, y: baseCenterY + 34),
                startRadius: 2,
                endRadius: shadowW * 0.55
            )
        )

        if !fissionDroplets.isEmpty && !isFrozen {
            drawFissionDroplets(
                ctx: &ctx,
                center: CGPoint(x: cx, y: cy),
                t: t,
                droplets: fissionDroplets,
                frontHalf: false,
                palette: palette
            )
        }
        if moteCount > 0 {
            drawOrbitingMotes(ctx: &ctx, center: CGPoint(x: cx, y: cy), t: t, count: moteCount, frontHalf: false, color: palette.aura)
        }

        ctx.drawLayer { bodyCtx in
            bodyCtx.translateBy(x: cx, y: cy)
            bodyCtx.rotate(by: .degrees(tiltDegrees))
            bodyCtx.translateBy(x: -cx, y: -cy)

            drawJellyAppendages(
                ctx: &bodyCtx,
                cx: cx,
                cy: cy,
                halfW: halfW,
                halfH: halfH,
                t: t,
                gesture: expression.pseudopodGesture,
                avatarEmotion: avatarEmotion,
                isFrozen: isFrozen,
                isListening: isListening,
                isProjectingTowardOval: isProjectingTowardOval,
                ovalIsOnLeft: ovalIsOnLeft,
                palette: palette
            )

            let bodyPath = makeSlimeDomePath(
                cx: cx,
                cy: cy,
                halfW: halfW,
                halfH: halfH,
                t: t,
                wobbleAmp: wobbleAmp,
                isFrozen: isFrozen
            )

            let bodyBounds = bodyPath.boundingRect
            bodyCtx.fill(
                bodyPath,
                with: .linearGradient(
                    Gradient(stops: [
                        .init(color: palette.bodyTop, location: 0.0),
                        .init(color: palette.bodyMid, location: 0.52),
                        .init(color: palette.bodyBottom, location: 1.0)
                    ]),
                    startPoint: CGPoint(x: cx - halfW * 0.3, y: bodyBounds.minY),
                    endPoint: CGPoint(x: cx + halfW * 0.25, y: bodyBounds.maxY)
                )
            )

            bodyCtx.drawLayer { layer in
                layer.clip(to: bodyPath)

                let subCenter = CGPoint(x: cx + halfW * 0.14, y: cy + halfH * 0.52)
                let subRadius = halfW * 0.88
                layer.fill(
                    Path(ellipseIn: CGRect(
                        x: subCenter.x - subRadius,
                        y: subCenter.y - subRadius * 0.65,
                        width: subRadius * 2,
                        height: subRadius * 1.3
                    )),
                    with: .radialGradient(
                        Gradient(colors: [
                            palette.subsurface,
                            palette.subsurface.opacity(0.28),
                            Color.clear
                        ]),
                        center: subCenter,
                        startRadius: 3,
                        endRadius: subRadius
                    )
                )

                let crownCenter = CGPoint(x: cx - halfW * 0.18, y: cy - halfH * 0.42)
                layer.fill(
                    Path(ellipseIn: CGRect(
                        x: crownCenter.x - halfW * 0.65,
                        y: crownCenter.y - halfH * 0.48,
                        width: halfW * 1.3,
                        height: halfH * 0.95
                    )),
                    with: .radialGradient(
                        Gradient(colors: [
                            Color.white.opacity(0.42),
                            Color.white.opacity(0.0)
                        ]),
                        center: crownCenter,
                        startRadius: 2,
                        endRadius: halfW * 0.65
                    )
                )

                if !isFrozen {
                    drawInternalBubbles(ctx: &layer, cx: cx, cy: cy, halfW: halfW, halfH: halfH, t: t)
                } else {
                    drawFrozenCrystalFacets(ctx: &layer, cx: cx, cy: cy, halfW: halfW, halfH: halfH)
                }

                drawAnimeSpecularHighlight(ctx: &layer, cx: cx, cy: cy, halfW: halfW, halfH: halfH)
            }

            bodyCtx.stroke(
                bodyPath,
                with: .linearGradient(
                    Gradient(colors: [
                        palette.rimLight,
                        palette.bodyMid.opacity(0.62),
                        palette.subsurface.opacity(0.90)
                    ]),
                    startPoint: CGPoint(x: cx - halfW * 0.5, y: bodyBounds.minY),
                    endPoint: CGPoint(x: cx + halfW * 0.5, y: bodyBounds.maxY)
                ),
                lineWidth: 2.0
            )

            var lowerRim = Path()
            lowerRim.move(to: CGPoint(x: cx - halfW * 0.62, y: cy + halfH * 0.72))
            lowerRim.addQuadCurve(
                to: CGPoint(x: cx + halfW * 0.66, y: cy + halfH * 0.68),
                control: CGPoint(x: cx + halfW * 0.04, y: cy + halfH * 1.02)
            )
            bodyCtx.stroke(
                lowerRim,
                with: .color(Color.white.opacity(0.38)),
                style: StrokeStyle(lineWidth: 2.2, lineCap: .round)
            )

            drawAnimeFace(
                ctx: &bodyCtx,
                cx: cx,
                cy: cy + halfH * 0.08,
                halfW: halfW,
                halfH: halfH,
                t: t,
                avatarEmotion: avatarEmotion,
                isFrozen: isFrozen,
                gazeOffset: gazeOffset,
                palette: palette,
                isSpeaking: isSpeaking
            )
        }

        if !fissionDroplets.isEmpty && !isFrozen {
            drawFissionDroplets(
                ctx: &ctx,
                center: CGPoint(x: cx, y: cy),
                t: t,
                droplets: fissionDroplets,
                frontHalf: true,
                palette: palette
            )
        }
        if moteCount > 0 {
            drawOrbitingMotes(ctx: &ctx, center: CGPoint(x: cx, y: cy), t: t, count: moteCount, frontHalf: true, color: palette.aura)
        }

        if !isFrozen && (avatarEmotion == .joy || avatarEmotion == .enthusiasm || avatarEmotion == .satisfaction || mood == .confirmed) {
            drawConfirmedSparkles(ctx: &ctx, center: CGPoint(x: cx, y: cy - 6), t: t)
        }
        _ = emotion
    }

    private func drawJellyAppendages(
        ctx: inout GraphicsContext,
        cx: CGFloat,
        cy: CGFloat,
        halfW: CGFloat,
        halfH: CGFloat,
        t: TimeInterval,
        gesture: PseudopodGesture,
        avatarEmotion: AvatarEmotion,
        isFrozen: Bool,
        isListening: Bool,
        isProjectingTowardOval: Bool,
        ovalIsOnLeft: Bool,
        palette: SlimePalette
    ) {
        guard !isFrozen else { return }

        let effectiveGesture: PseudopodGesture = isProjectingTowardOval && gesture != .shielding
            ? .pointingTowardOval
            : gesture

        switch effectiveGesture {
        case .pointingTowardOval:
            let dir: CGFloat = ovalIsOnLeft ? -1.0 : 1.0
            let reachWave = CGFloat(sin(t * 3.4)) * 2.8
            let basePt = CGPoint(x: cx + dir * halfW * 0.88, y: cy + halfH * 0.02)
            let tipPt = CGPoint(x: cx + dir * (halfW + 17.5 + reachWave), y: cy - halfH * 0.24 + reachWave * 0.5)
            drawSingleJellyHand(ctx: &ctx, from: basePt, to: tipPt, width: 11.0, palette: palette, luminousTip: true)

            let otherDir = -dir
            let otherBase = CGPoint(x: cx + otherDir * halfW * 0.90, y: cy + halfH * 0.24)
            let otherTip = CGPoint(x: cx + otherDir * (halfW + 7.5), y: cy + halfH * 0.14)
            drawSingleJellyHand(ctx: &ctx, from: otherBase, to: otherTip, width: 9.0, palette: palette, luminousTip: false)

        case .waving:
            let waveL = CGFloat(sin(t * 8.4)) * 6.5
            let waveR = CGFloat(sin(t * 8.4 + 0.6)) * 6.5
            drawSingleJellyHand(
                ctx: &ctx,
                from: CGPoint(x: cx - halfW * 0.88, y: cy + halfH * 0.06),
                to: CGPoint(x: cx - halfW - 14.5, y: cy - halfH * 0.42 + waveL),
                width: 11.2,
                palette: palette,
                luminousTip: avatarEmotion == .enthusiasm || isListening
            )
            drawSingleJellyHand(
                ctx: &ctx,
                from: CGPoint(x: cx + halfW * 0.88, y: cy + halfH * 0.06),
                to: CGPoint(x: cx + halfW + 14.5, y: cy - halfH * 0.42 - waveR),
                width: 11.2,
                palette: palette,
                luminousTip: avatarEmotion == .enthusiasm || isListening
            )

        case .working:
            let workPulseL = CGFloat(sin(t * 6.8)) * 3.2
            let workPulseR = CGFloat(cos(t * 6.8)) * 3.2
            drawSingleJellyHand(
                ctx: &ctx,
                from: CGPoint(x: cx - halfW * 0.86, y: cy + halfH * 0.14),
                to: CGPoint(x: cx - halfW - 11.5, y: cy - halfH * 0.04 + workPulseL),
                width: 10.2,
                palette: palette,
                luminousTip: true
            )
            drawSingleJellyHand(
                ctx: &ctx,
                from: CGPoint(x: cx + halfW * 0.86, y: cy + halfH * 0.14),
                to: CGPoint(x: cx + halfW + 11.5, y: cy - halfH * 0.04 + workPulseR),
                width: 10.2,
                palette: palette,
                luminousTip: true
            )

        case .shielding:
            let guardPulse = CGFloat(sin(t * 5.2)) * 1.8
            drawSingleJellyHand(
                ctx: &ctx,
                from: CGPoint(x: cx - halfW * 0.88, y: cy + halfH * 0.24),
                to: CGPoint(x: cx - halfW - 11.0, y: cy - halfH * 0.18 + guardPulse),
                width: 12.0,
                palette: palette,
                luminousTip: true
            )
            drawSingleJellyHand(
                ctx: &ctx,
                from: CGPoint(x: cx + halfW * 0.88, y: cy + halfH * 0.24),
                to: CGPoint(x: cx + halfW + 11.0, y: cy - halfH * 0.18 - guardPulse),
                width: 12.0,
                palette: palette,
                luminousTip: true
            )

        case .resting:
            if isListening {
                let perk = CGFloat(sin(t * 5.2)) * 2.5
                drawSingleJellyHand(
                    ctx: &ctx,
                    from: CGPoint(x: cx - halfW * 0.88, y: cy + halfH * 0.16),
                    to: CGPoint(x: cx - halfW - 10.0, y: cy - halfH * 0.10 + perk),
                    width: 9.5,
                    palette: palette,
                    luminousTip: true
                )
                drawSingleJellyHand(
                    ctx: &ctx,
                    from: CGPoint(x: cx + halfW * 0.88, y: cy + halfH * 0.16),
                    to: CGPoint(x: cx + halfW + 10.0, y: cy - halfH * 0.10 - perk),
                    width: 9.5,
                    palette: palette,
                    luminousTip: true
                )
            } else {
                let breathNub = CGFloat(sin(t * 2.3)) * 1.2
                drawSingleJellyHand(
                    ctx: &ctx,
                    from: CGPoint(x: cx - halfW * 0.90, y: cy + halfH * 0.30),
                    to: CGPoint(x: cx - halfW - 4.8, y: cy + halfH * 0.24 + breathNub),
                    width: 8.0,
                    palette: palette,
                    luminousTip: false
                )
                drawSingleJellyHand(
                    ctx: &ctx,
                    from: CGPoint(x: cx + halfW * 0.90, y: cy + halfH * 0.30),
                    to: CGPoint(x: cx + halfW + 4.8, y: cy + halfH * 0.24 - breathNub),
                    width: 8.0,
                    palette: palette,
                    luminousTip: false
                )
            }
        }
    }

    private func drawSingleJellyHand(
        ctx: inout GraphicsContext,
        from: CGPoint,
        to: CGPoint,
        width: CGFloat,
        palette: SlimePalette,
        luminousTip: Bool
    ) {
        let dx = to.x - from.x
        let dy = to.y - from.y
        let angle = atan2(dy, dx)
        let perpX = -sin(angle)
        let perpY = cos(angle)

        let baseHalf = width * 0.55
        let tipHalf = width * 0.36

        var limb = Path()
        limb.move(to: CGPoint(x: from.x + perpX * baseHalf, y: from.y + perpY * baseHalf))
        limb.addQuadCurve(
            to: CGPoint(x: to.x + perpX * tipHalf, y: to.y + perpY * tipHalf),
            control: CGPoint(x: (from.x + to.x) * 0.5 + perpX * width * 0.42, y: (from.y + to.y) * 0.5 + perpY * width * 0.42)
        )
        limb.addArc(
            center: to,
            radius: tipHalf,
            startAngle: .radians(angle + .pi * 0.5),
            endAngle: .radians(angle - .pi * 0.5),
            clockwise: true
        )
        limb.addQuadCurve(
            to: CGPoint(x: from.x - perpX * baseHalf, y: from.y - perpY * baseHalf),
            control: CGPoint(x: (from.x + to.x) * 0.5 - perpX * width * 0.42, y: (from.y + to.y) * 0.5 - perpY * width * 0.42)
        )
        limb.closeSubpath()

        ctx.fill(
            limb,
            with: .linearGradient(
                Gradient(colors: [palette.bodyMid, palette.bodyTop]),
                startPoint: from,
                endPoint: to
            )
        )
        ctx.stroke(limb, with: .color(palette.rimLight.opacity(0.75)), lineWidth: 1.3)

        let specRect = CGRect(x: to.x - 2.2, y: to.y - 2.6, width: 3.4, height: 2.2)
        ctx.fill(Path(ellipseIn: specRect), with: .color(Color.white.opacity(0.76)))

        if luminousTip {
            let glowRect = CGRect(x: to.x - 8, y: to.y - 8, width: 16, height: 16)
            ctx.fill(
                Path(ellipseIn: glowRect),
                with: .radialGradient(
                    Gradient(colors: [palette.aura.opacity(0.55), Color.clear]),
                    center: to,
                    startRadius: 1,
                    endRadius: 8
                )
            )
        }
    }

    private func drawFissionDroplets(
        ctx: inout GraphicsContext,
        center: CGPoint,
        t: TimeInterval,
        droplets: [FissionDroplet],
        frontHalf: Bool,
        palette: SlimePalette
    ) {
        for droplet in droplets {
            if frontHalf != droplet.isFrontHalf { continue }

            let i = droplet.index
            let spread = droplet.spread
            let tilt: CGFloat = (i % 2 == 0) ? -0.15 : 0.14

            let localX = CGFloat(cos(droplet.angle)) * droplet.springRadiusX
            let localY = CGFloat(sin(droplet.angle)) * droplet.springRadiusY

            let mx = center.x + localX
            let my = center.y + localY + localX * tilt + droplet.bobOffset - 4.0 * CGFloat(spread)

            let rw: CGFloat = 10.2 * droplet.scale
            let rh: CGFloat = 8.4 * droplet.scale

            if spread > 0.08 && spread < 0.86 {
                let tetherOpacity = (1.0 - abs(spread - 0.45) / 0.48) * 0.48
                var tether = Path()
                tether.move(to: center)
                tether.addQuadCurve(
                    to: CGPoint(x: mx, y: my),
                    control: CGPoint(x: (center.x + mx) * 0.5, y: (center.y + my) * 0.5 - 6.0)
                )
                ctx.stroke(
                    tether,
                    with: .color(palette.rimLight.opacity(max(0, tetherOpacity))),
                    style: StrokeStyle(lineWidth: 2.1 * CGFloat(1.0 - spread * 0.45), lineCap: .round)
                )
            }

            let haloRect = CGRect(x: mx - rw * 1.8, y: my - rh * 1.8, width: rw * 3.6, height: rh * 3.6)
            ctx.fill(
                Path(ellipseIn: haloRect),
                with: .radialGradient(
                    Gradient(colors: [palette.aura.opacity(0.34 * spread), Color.clear]),
                    center: CGPoint(x: mx, y: my),
                    startRadius: 1,
                    endRadius: rw * 1.8
                )
            )

            let miniDome = makeSlimeDomePath(
                cx: mx,
                cy: my,
                halfW: rw,
                halfH: rh,
                t: t + Double(i),
                wobbleAmp: 0.42,
                isFrozen: false
            )
            let bounds = miniDome.boundingRect
            ctx.fill(
                miniDome,
                with: .linearGradient(
                    Gradient(colors: [palette.bodyTop, palette.bodyMid, palette.bodyBottom]),
                    startPoint: CGPoint(x: mx, y: bounds.minY),
                    endPoint: CGPoint(x: mx, y: bounds.maxY)
                )
            )
            ctx.stroke(miniDome, with: .color(palette.rimLight.opacity(0.88)), lineWidth: 1.1)

            let specRect = CGRect(x: mx - rw * 0.58, y: my - rh * 0.56, width: rw * 0.56, height: rh * 0.34)
            ctx.fill(Path(ellipseIn: specRect), with: .color(Color.white.opacity(0.88)))

            if rw >= 5.6 {
                let eyeR: CGFloat = 1.15 * max(0.75, droplet.scale)
                let eyeY = my + rh * 0.06
                let leftE = CGRect(x: mx - rw * 0.30 - eyeR, y: eyeY - eyeR, width: eyeR * 2, height: eyeR * 2.2)
                let rightE = CGRect(x: mx + rw * 0.30 - eyeR, y: eyeY - eyeR, width: eyeR * 2, height: eyeR * 2.2)
                let eyeColor = Color(red: 0.06, green: 0.10, blue: 0.24).opacity(0.88)
                ctx.fill(Path(ellipseIn: leftE), with: .color(eyeColor))
                ctx.fill(Path(ellipseIn: rightE), with: .color(eyeColor))
            }
        }
    }

    private func makeSlimeDomePath(
        cx: CGFloat,
        cy: CGFloat,
        halfW: CGFloat,
        halfH: CGFloat,
        t: TimeInterval,
        wobbleAmp: CGFloat,
        isFrozen: Bool
    ) -> Path {
        let w1 = isFrozen ? 0 : CGFloat(sin(t * 3.1)) * wobbleAmp
        let w2 = isFrozen ? 0 : CGFloat(cos(t * 2.5 + 0.9)) * wobbleAmp

        let top = CGPoint(x: cx + w1 * 0.5, y: cy - halfH * 1.02)
        let rightMid = CGPoint(x: cx + halfW * 1.04 + w2 * 0.6, y: cy + halfH * 0.24)
        let bottom = CGPoint(x: cx, y: cy + halfH * 0.96)
        let leftMid = CGPoint(x: cx - halfW * 1.04 - w1 * 0.6, y: cy + halfH * 0.24)

        var path = Path()
        path.move(to: top)
        path.addCurve(
            to: rightMid,
            control1: CGPoint(x: cx + halfW * 0.64, y: cy - halfH * 1.00),
            control2: CGPoint(x: cx + halfW * 1.06, y: cy - halfH * 0.34)
        )
        path.addCurve(
            to: bottom,
            control1: CGPoint(x: cx + halfW * 1.02, y: cy + halfH * 0.84),
            control2: CGPoint(x: cx + halfW * 0.54, y: cy + halfH * 0.98)
        )
        path.addCurve(
            to: leftMid,
            control1: CGPoint(x: cx - halfW * 0.54, y: cy + halfH * 0.98),
            control2: CGPoint(x: cx - halfW * 1.02, y: cy + halfH * 0.84)
        )
        path.addCurve(
            to: top,
            control1: CGPoint(x: cx - halfW * 1.06, y: cy - halfH * 0.34),
            control2: CGPoint(x: cx - halfW * 0.64, y: cy - halfH * 1.00)
        )
        path.closeSubpath()
        return path
    }

    private func drawAnimeSpecularHighlight(
        ctx: inout GraphicsContext,
        cx: CGFloat,
        cy: CGFloat,
        halfW: CGFloat,
        halfH: CGFloat
    ) {
        var hl = ctx
        hl.translateBy(x: cx - halfW * 0.44, y: cy - halfH * 0.46)
        hl.rotate(by: .degrees(-28))
        let pillRect = CGRect(x: -14.5, y: -5.8, width: 29.0, height: 11.6)
        hl.fill(
            Path(ellipseIn: pillRect),
            with: .linearGradient(
                Gradient(colors: [
                    Color.white.opacity(0.92),
                    Color.white.opacity(0.42)
                ]),
                startPoint: CGPoint(x: 0, y: -6),
                endPoint: CGPoint(x: 0, y: 6)
            )
        )

        let dotRect = CGRect(
            x: cx - halfW * 0.66,
            y: cy - halfH * 0.14,
            width: 6.2,
            height: 6.2
        )
        ctx.fill(Path(ellipseIn: dotRect), with: .color(Color.white.opacity(0.78)))
    }

    private func drawInternalBubbles(
        ctx: inout GraphicsContext,
        cx: CGFloat,
        cy: CGFloat,
        halfW: CGFloat,
        halfH: CGFloat,
        t: TimeInterval
    ) {
        let specs: [(dx: CGFloat, dy: CGFloat, r: CGFloat, speed: Double, phase: Double)] = [
            (-0.56, 0.36, 3.2, 1.3, 0.4),
            (0.58, 0.42, 2.6, 1.7, 1.9),
            (0.46, -0.34, 2.2, 1.1, 3.2),
            (-0.34, 0.56, 1.9, 1.5, 4.7)
        ]
        for b in specs {
            let driftY = CGFloat(sin(t * b.speed + b.phase)) * 3.0
            let bx = cx + halfW * b.dx
            let by = cy + halfH * b.dy + driftY
            let rect = CGRect(x: bx - b.r, y: by - b.r, width: b.r * 2, height: b.r * 2)
            ctx.fill(Path(ellipseIn: rect), with: .color(Color.white.opacity(0.24)))
            ctx.stroke(Path(ellipseIn: rect), with: .color(Color.white.opacity(0.44)), lineWidth: 0.7)
        }
    }

    private func drawFrozenCrystalFacets(
        ctx: inout GraphicsContext,
        cx: CGFloat,
        cy: CGFloat,
        halfW: CGFloat,
        halfH: CGFloat
    ) {
        var facets = Path()
        facets.move(to: CGPoint(x: cx - halfW * 0.85, y: cy - halfH * 0.1))
        facets.addLine(to: CGPoint(x: cx - halfW * 0.15, y: cy - halfH * 0.88))
        facets.addLine(to: CGPoint(x: cx + halfW * 0.45, y: cy - halfH * 0.25))
        facets.addLine(to: CGPoint(x: cx + halfW * 0.85, y: cy + halfH * 0.45))
        facets.move(to: CGPoint(x: cx - halfW * 0.15, y: cy - halfH * 0.88))
        facets.addLine(to: CGPoint(x: cx - halfW * 0.25, y: cy + halfH * 0.82))
        facets.move(to: CGPoint(x: cx + halfW * 0.45, y: cy - halfH * 0.25))
        facets.addLine(to: CGPoint(x: cx - halfW * 0.72, y: cy + halfH * 0.58))
        ctx.stroke(facets, with: .color(Color.white.opacity(0.32)), lineWidth: 1.1)
    }

    private func drawAnimeFace(
        ctx: inout GraphicsContext,
        cx: CGFloat,
        cy: CGFloat,
        halfW: CGFloat,
        halfH: CGFloat,
        t: TimeInterval,
        avatarEmotion: AvatarEmotion,
        isFrozen: Bool,
        gazeOffset: CGPoint,
        palette: SlimePalette,
        isSpeaking: Bool
    ) {
        let eyeOffsetX = halfW * 0.34
        let eyeY = cy - halfH * 0.06
        let leftEyeCenter = CGPoint(x: cx - eyeOffsetX + gazeOffset.x * 0.38, y: eyeY + gazeOffset.y * 0.35)
        let rightEyeCenter = CGPoint(x: cx + eyeOffsetX + gazeOffset.x * 0.38, y: eyeY + gazeOffset.y * 0.35)
        let ink = Color(red: 0.07, green: 0.11, blue: 0.24)

        if !isFrozen {
            let blushOpacity: Double = (avatarEmotion == .joy || avatarEmotion == .enthusiasm || avatarEmotion == .satisfaction) ? 0.56 : 0.36
            let blushY = eyeY + 11.5
            for sign in [-1.0, 1.0] as [CGFloat] {
                let bx = cx + sign * (eyeOffsetX + 9.0) + gazeOffset.x * 0.25
                let rect = CGRect(x: bx - 7.5, y: blushY - 4.0, width: 15.0, height: 8.0)
                ctx.fill(
                    Path(ellipseIn: rect),
                    with: .radialGradient(
                        Gradient(colors: [
                            palette.blush.opacity(blushOpacity),
                            palette.blush.opacity(0.0)
                        ]),
                        center: CGPoint(x: bx, y: blushY),
                        startRadius: 1,
                        endRadius: 8
                    )
                )
            }
        }

        if isFrozen {
            drawCrossEye(ctx: &ctx, center: leftEyeCenter)
            drawCrossEye(ctx: &ctx, center: rightEyeCenter)
            var mouth = Path()
            mouth.move(to: CGPoint(x: cx - 5.5, y: eyeY + 13.0))
            mouth.addLine(to: CGPoint(x: cx + 5.5, y: eyeY + 13.0))
            ctx.stroke(
                mouth,
                with: .color(Color(red: 0.14, green: 0.04, blue: 0.08)),
                style: StrokeStyle(lineWidth: 2.0, lineCap: .round)
            )
            return
        }

        let blinkCycle = t.truncatingRemainder(dividingBy: 3.5)
        let canBlink = (avatarEmotion == .calm || avatarEmotion == .concentration || avatarEmotion == .curiosity)
        let isBlinking = canBlink && (blinkCycle > 3.36)
        let blinkFactor: CGFloat = isBlinking ? 0.14 : 1.0

        switch avatarEmotion {
        case .calm:
            drawBlinkingOrOpenEyes(
                ctx: &ctx,
                left: leftEyeCenter,
                right: rightEyeCenter,
                rx: 5.9,
                ry: 8.1 * blinkFactor,
                isBlinking: blinkFactor < 0.3,
                irisColor: palette.eyeIris,
                gazeOffset: gazeOffset,
                sparkleBoost: false,
                starEye: false
            )
            drawMouthOrSpeaking(ctx: &ctx, cx: cx + gazeOffset.x * 0.25, eyeY: eyeY, t: t, isSpeaking: isSpeaking) { c in
                var smile = Path()
                smile.move(to: CGPoint(x: cx - 5.2 + gazeOffset.x * 0.25, y: eyeY + 10.6))
                smile.addQuadCurve(to: CGPoint(x: cx + 5.2 + gazeOffset.x * 0.25, y: eyeY + 10.6), control: CGPoint(x: cx + gazeOffset.x * 0.25, y: eyeY + 15.4))
                c.stroke(smile, with: .color(ink), style: StrokeStyle(lineWidth: 1.9, lineCap: .round))
            }

        case .satisfaction:
            drawSereneSatisfiedEye(ctx: &ctx, center: leftEyeCenter, irisColor: palette.eyeIris)
            drawSereneSatisfiedEye(ctx: &ctx, center: rightEyeCenter, irisColor: palette.eyeIris)
            drawMouthOrSpeaking(ctx: &ctx, cx: cx + gazeOffset.x * 0.25, eyeY: eyeY, t: t, isSpeaking: isSpeaking) { c in
                var warmSmile = Path()
                warmSmile.move(to: CGPoint(x: cx - 6.2 + gazeOffset.x * 0.25, y: eyeY + 10.2))
                warmSmile.addQuadCurve(to: CGPoint(x: cx + 6.2 + gazeOffset.x * 0.25, y: eyeY + 10.2), control: CGPoint(x: cx + gazeOffset.x * 0.25, y: eyeY + 16.4))
                c.stroke(warmSmile, with: .color(ink), style: StrokeStyle(lineWidth: 2.0, lineCap: .round))
            }

        case .curiosity:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 12.2), width: 9.5, slant: -2.2, lift: 2.2, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 10.8), width: 9.0, slant: 1.0, lift: 1.2, color: ink)
            drawBlinkingOrOpenEyes(
                ctx: &ctx,
                left: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 1.2),
                right: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 0.6),
                rx: 6.4,
                ry: 8.8 * blinkFactor,
                isBlinking: blinkFactor < 0.3,
                irisColor: palette.eyeIris,
                gazeOffset: gazeOffset,
                sparkleBoost: true,
                starEye: false
            )
            drawMouthOrSpeaking(ctx: &ctx, cx: cx + gazeOffset.x * 0.25, eyeY: eyeY, t: t, isSpeaking: isSpeaking) { c in
                var mouth = Path()
                mouth.move(to: CGPoint(x: cx - 4.0 + gazeOffset.x * 0.25, y: eyeY + 10.5))
                mouth.addQuadCurve(to: CGPoint(x: cx + 4.0 + gazeOffset.x * 0.25, y: eyeY + 10.5), control: CGPoint(x: cx + gazeOffset.x * 0.25, y: eyeY + 15.2))
                c.stroke(mouth, with: .color(ink), style: StrokeStyle(lineWidth: 1.9, lineCap: .round))
            }

        case .concentration:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 10.6), width: 9.5, slant: 2.0, lift: 0.4, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 10.6), width: 9.5, slant: -2.0, lift: 0.4, color: ink)
            drawBlinkingOrOpenEyes(
                ctx: &ctx,
                left: leftEyeCenter,
                right: rightEyeCenter,
                rx: 5.6,
                ry: 7.5 * blinkFactor,
                isBlinking: blinkFactor < 0.3,
                irisColor: palette.eyeIris,
                gazeOffset: gazeOffset,
                sparkleBoost: true,
                starEye: false
            )
            drawMouthOrSpeaking(ctx: &ctx, cx: cx + gazeOffset.x * 0.25, eyeY: eyeY, t: t, isSpeaking: isSpeaking) { c in
                var smile = Path()
                smile.move(to: CGPoint(x: cx - 4.6 + gazeOffset.x * 0.25, y: eyeY + 11.0))
                smile.addQuadCurve(to: CGPoint(x: cx + 4.6 + gazeOffset.x * 0.25, y: eyeY + 11.0), control: CGPoint(x: cx + gazeOffset.x * 0.25, y: eyeY + 14.4))
                c.stroke(smile, with: .color(ink), style: StrokeStyle(lineWidth: 1.9, lineCap: .round))
            }

        case .enthusiasm:
            drawBlinkingOrOpenEyes(
                ctx: &ctx,
                left: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 0.8),
                right: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 0.8),
                rx: 6.5,
                ry: 8.8,
                isBlinking: false,
                irisColor: palette.eyeIris,
                gazeOffset: gazeOffset,
                sparkleBoost: true,
                starEye: true
            )
            var mouth = Path()
            mouth.move(to: CGPoint(x: cx - 6.6 + gazeOffset.x * 0.25, y: eyeY + 9.2))
            mouth.addQuadCurve(to: CGPoint(x: cx + 6.6 + gazeOffset.x * 0.25, y: eyeY + 9.2), control: CGPoint(x: cx + gazeOffset.x * 0.25, y: eyeY + 19.2))
            mouth.closeSubpath()
            ctx.fill(mouth, with: .color(Color(red: 0.98, green: 0.42, blue: 0.54).opacity(0.88)))
            ctx.stroke(mouth, with: .color(ink), lineWidth: 1.6)

        case .joy:
            drawHappyCurvedEye(ctx: &ctx, center: leftEyeCenter)
            drawHappyCurvedEye(ctx: &ctx, center: rightEyeCenter)
            var mouth = Path()
            mouth.move(to: CGPoint(x: cx - 6.0 + gazeOffset.x * 0.25, y: eyeY + 9.5))
            mouth.addQuadCurve(to: CGPoint(x: cx + 6.0 + gazeOffset.x * 0.25, y: eyeY + 9.5), control: CGPoint(x: cx + gazeOffset.x * 0.25, y: eyeY + 18.5))
            mouth.closeSubpath()
            ctx.fill(mouth, with: .color(Color(red: 0.96, green: 0.38, blue: 0.50).opacity(0.85)))
            ctx.stroke(mouth, with: .color(ink), lineWidth: 1.5)

        case .hesitation:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 11.0), width: 9.2, slant: -2.6, lift: 0.6, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 11.0), width: 9.2, slant: 2.6, lift: 0.6, color: ink)
            drawExpressiveAnimeEye(ctx: &ctx, center: leftEyeCenter, rx: 5.7, ry: 7.3, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: false, starEye: false)
            drawExpressiveAnimeEye(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 1.0), rx: 4.9, ry: 6.0, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: false, starEye: false)
            var wavy = Path()
            wavy.move(to: CGPoint(x: cx - 6.5, y: eyeY + 12.5))
            wavy.addCurve(
                to: CGPoint(x: cx + 6.5, y: eyeY + 12.5),
                control1: CGPoint(x: cx - 2.5, y: eyeY + 9.0),
                control2: CGPoint(x: cx + 2.5, y: eyeY + 16.0)
            )
            ctx.stroke(wavy, with: .color(Color(red: 0.12, green: 0.10, blue: 0.26)), style: StrokeStyle(lineWidth: 1.9, lineCap: .round))

        case .surprise:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 13.5), width: 9.0, slant: -0.8, lift: 2.8, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 13.5), width: 9.0, slant: 0.8, lift: 2.8, color: ink)
            drawExpressiveAnimeEye(ctx: &ctx, center: leftEyeCenter, rx: 6.6, ry: 9.4, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: true, starEye: false)
            drawExpressiveAnimeEye(ctx: &ctx, center: rightEyeCenter, rx: 6.6, ry: 9.4, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: true, starEye: false)
            let oRect = CGRect(x: cx - 4.0, y: eyeY + 9.5, width: 8.0, height: 8.8)
            ctx.fill(Path(ellipseIn: oRect), with: .color(Color(red: 0.96, green: 0.44, blue: 0.54).opacity(0.75)))
            ctx.stroke(Path(ellipseIn: oRect), with: .color(ink), lineWidth: 1.8)

        case .riskConcern:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 11.8), width: 9.6, slant: -2.4, lift: 1.0, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 11.8), width: 9.6, slant: 2.4, lift: 1.0, color: ink)
            drawExpressiveAnimeEye(ctx: &ctx, center: leftEyeCenter, rx: 6.2, ry: 8.5, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: true, starEye: false)
            drawExpressiveAnimeEye(ctx: &ctx, center: rightEyeCenter, rx: 6.2, ry: 8.5, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: true, starEye: false)
            let oRect = CGRect(x: cx - 3.2, y: eyeY + 9.8, width: 6.4, height: 6.4)
            ctx.stroke(Path(ellipseIn: oRect), with: .color(Color(red: 0.14, green: 0.10, blue: 0.18)), lineWidth: 1.8)

        case .obstacleFrustration:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 9.8), width: 10.5, slant: 3.6, lift: -0.4, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 9.8), width: 10.5, slant: -3.6, lift: -0.4, color: ink)
            drawExpressiveAnimeEye(ctx: &ctx, center: leftEyeCenter, rx: 5.5, ry: 6.6, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: false, starEye: false)
            drawExpressiveAnimeEye(ctx: &ctx, center: rightEyeCenter, rx: 5.5, ry: 6.6, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: false, starEye: false)
            var frown = Path()
            frown.move(to: CGPoint(x: cx - 5.5, y: eyeY + 13.8))
            frown.addQuadCurve(to: CGPoint(x: cx + 5.5, y: eyeY + 13.8), control: CGPoint(x: cx, y: eyeY + 9.6))
            ctx.stroke(frown, with: .color(ink), style: StrokeStyle(lineWidth: 2.0, lineCap: .round))
            drawAnimeSweatdrop(ctx: &ctx, origin: CGPoint(x: cx + halfW * 0.68, y: eyeY - 12.0 + CGFloat(sin(t * 4.5)) * 1.6))

        case .ambiguityConfusion:
            drawBrow(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 12.6), width: 9.5, slant: -2.0, lift: 2.2, color: ink)
            drawBrow(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y - 9.2), width: 9.2, slant: -1.8, lift: -0.6, color: ink)
            drawExpressiveAnimeEye(ctx: &ctx, center: CGPoint(x: leftEyeCenter.x, y: leftEyeCenter.y - 0.8), rx: 6.2, ry: 8.2, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: true, starEye: false)
            drawExpressiveAnimeEye(ctx: &ctx, center: CGPoint(x: rightEyeCenter.x, y: rightEyeCenter.y + 0.8), rx: 5.0, ry: 5.2, irisColor: palette.eyeIris, gazeOffset: gazeOffset, sparkleBoost: false, starEye: false)
            var crooked = Path()
            crooked.move(to: CGPoint(x: cx - 6.0, y: eyeY + 13.2))
            crooked.addCurve(
                to: CGPoint(x: cx + 6.0, y: eyeY + 11.2),
                control1: CGPoint(x: cx - 2.0, y: eyeY + 15.5),
                control2: CGPoint(x: cx + 2.0, y: eyeY + 8.6)
            )
            ctx.stroke(crooked, with: .color(ink), style: StrokeStyle(lineWidth: 1.9, lineCap: .round))
        }
    }

    private func drawSereneSatisfiedEye(ctx: inout GraphicsContext, center: CGPoint, irisColor: Color) {
        var upperArc = Path()
        upperArc.move(to: CGPoint(x: center.x - 6.2, y: center.y + 0.8))
        upperArc.addQuadCurve(
            to: CGPoint(x: center.x + 6.2, y: center.y + 0.8),
            control: CGPoint(x: center.x, y: center.y - 5.2)
        )
        ctx.stroke(
            upperArc,
            with: .color(Color(red: 0.07, green: 0.13, blue: 0.24)),
            style: StrokeStyle(lineWidth: 2.3, lineCap: .round)
        )
        let shimmerRect = CGRect(x: center.x - 4.0, y: center.y + 1.2, width: 8.0, height: 3.0)
        ctx.fill(Path(ellipseIn: shimmerRect), with: .color(irisColor.opacity(0.42)))
    }

    private func drawBlinkingOrOpenEyes(
        ctx: inout GraphicsContext,
        left: CGPoint,
        right: CGPoint,
        rx: CGFloat,
        ry: CGFloat,
        isBlinking: Bool,
        irisColor: Color,
        gazeOffset: CGPoint,
        sparkleBoost: Bool,
        starEye: Bool
    ) {
        if isBlinking {
            for pt in [left, right] {
                var blinkPath = Path()
                blinkPath.move(to: CGPoint(x: pt.x - 5.8, y: pt.y + 1.0))
                blinkPath.addQuadCurve(to: CGPoint(x: pt.x + 5.8, y: pt.y + 1.0), control: CGPoint(x: pt.x, y: pt.y + 4.0))
                ctx.stroke(
                    blinkPath,
                    with: .color(Color(red: 0.07, green: 0.11, blue: 0.24)),
                    style: StrokeStyle(lineWidth: 2.1, lineCap: .round)
                )
            }
        } else {
            drawExpressiveAnimeEye(ctx: &ctx, center: left, rx: rx, ry: ry, irisColor: irisColor, gazeOffset: gazeOffset, sparkleBoost: sparkleBoost, starEye: starEye)
            drawExpressiveAnimeEye(ctx: &ctx, center: right, rx: rx, ry: ry, irisColor: irisColor, gazeOffset: gazeOffset, sparkleBoost: sparkleBoost, starEye: starEye)
        }
    }

    private func drawMouthOrSpeaking(
        ctx: inout GraphicsContext,
        cx: CGFloat,
        eyeY: CGFloat,
        t: TimeInterval,
        isSpeaking: Bool,
        fallback: (inout GraphicsContext) -> Void
    ) {
        if isSpeaking {
            let openH = 3.5 + CGFloat(abs(sin(t * 15.0))) * 4.5
            let speakRect = CGRect(x: cx - 3.6, y: eyeY + 9.5, width: 7.2, height: openH)
            ctx.fill(Path(ellipseIn: speakRect), with: .color(Color(red: 0.95, green: 0.42, blue: 0.54).opacity(0.85)))
            ctx.stroke(Path(ellipseIn: speakRect), with: .color(Color(red: 0.07, green: 0.11, blue: 0.24)), lineWidth: 1.4)
        } else {
            fallback(&ctx)
        }
    }

    private func drawBrow(
        ctx: inout GraphicsContext,
        center: CGPoint,
        width: CGFloat,
        slant: CGFloat,
        lift: CGFloat,
        color: Color
    ) {
        var brow = Path()
        brow.move(to: CGPoint(x: center.x - width * 0.5, y: center.y - slant * 0.5))
        brow.addQuadCurve(
            to: CGPoint(x: center.x + width * 0.5, y: center.y + slant * 0.5),
            control: CGPoint(x: center.x, y: center.y - lift)
        )
        ctx.stroke(brow, with: .color(color.opacity(0.86)), style: StrokeStyle(lineWidth: 1.9, lineCap: .round))
    }

    private func drawAnimeSweatdrop(ctx: inout GraphicsContext, origin: CGPoint) {
        var drop = Path()
        drop.move(to: CGPoint(x: origin.x, y: origin.y - 5.5))
        drop.addCurve(
            to: CGPoint(x: origin.x, y: origin.y + 4.5),
            control1: CGPoint(x: origin.x + 4.8, y: origin.y + 0.5),
            control2: CGPoint(x: origin.x + 3.8, y: origin.y + 4.5)
        )
        drop.addCurve(
            to: CGPoint(x: origin.x, y: origin.y - 5.5),
            control1: CGPoint(x: origin.x - 3.8, y: origin.y + 4.5),
            control2: CGPoint(x: origin.x - 4.8, y: origin.y + 0.5)
        )
        drop.closeSubpath()
        ctx.fill(drop, with: .color(Color(red: 0.68, green: 0.92, blue: 1.00).opacity(0.88)))
        ctx.stroke(drop, with: .color(Color.white.opacity(0.85)), lineWidth: 0.9)
    }

    private func drawExpressiveAnimeEye(
        ctx: inout GraphicsContext,
        center: CGPoint,
        rx: CGFloat,
        ry: CGFloat,
        irisColor: Color,
        gazeOffset: CGPoint,
        sparkleBoost: Bool,
        starEye: Bool
    ) {
        let eyeRect = CGRect(x: center.x - rx, y: center.y - ry, width: rx * 2, height: ry * 2)
        ctx.fill(
            Path(ellipseIn: eyeRect),
            with: .linearGradient(
                Gradient(colors: [
                    Color(red: 0.06, green: 0.09, blue: 0.22),
                    Color(red: 0.11, green: 0.18, blue: 0.38)
                ]),
                startPoint: CGPoint(x: center.x, y: center.y - ry),
                endPoint: CGPoint(x: center.x, y: center.y + ry)
            )
        )

        let gx = min(max(gazeOffset.x * 0.48, -rx * 0.28), rx * 0.28)
        let gy = min(max(gazeOffset.y * 0.42, -ry * 0.20), ry * 0.20)

        let irisRect = CGRect(
            x: center.x - rx * 0.68 + gx,
            y: center.y + ry * 0.12 + gy,
            width: rx * 1.36,
            height: ry * 0.68
        )
        ctx.fill(Path(ellipseIn: irisRect), with: .color(irisColor.opacity(0.62)))

        if starEye {
            let s: CGFloat = rx * 0.68
            let sx = center.x + gx * 0.7
            let sy = center.y + gy * 0.7
            var star = Path()
            star.move(to: CGPoint(x: sx, y: sy - s))
            star.addQuadCurve(to: CGPoint(x: sx + s, y: sy), control: CGPoint(x: sx + s * 0.2, y: sy - s * 0.2))
            star.addQuadCurve(to: CGPoint(x: sx, y: sy + s), control: CGPoint(x: sx + s * 0.2, y: sy + s * 0.2))
            star.addQuadCurve(to: CGPoint(x: sx - s, y: sy), control: CGPoint(x: sx - s * 0.2, y: sy + s * 0.2))
            star.addQuadCurve(to: CGPoint(x: sx, y: sy - s), control: CGPoint(x: sx - s * 0.2, y: sy - s * 0.2))
            star.closeSubpath()
            ctx.fill(star, with: .color(Color(red: 1.0, green: 0.96, blue: 0.72).opacity(0.95)))
        } else {
            let bigR = rx * (sparkleBoost ? 0.44 : 0.38)
            let bigCatch = CGRect(
                x: center.x - rx * 0.50 + gx * 0.65,
                y: center.y - ry * 0.64 + gy * 0.65,
                width: bigR * 2,
                height: bigR * 2
            )
            ctx.fill(Path(ellipseIn: bigCatch), with: .color(.white))

            let smallR = rx * 0.20
            let smallCatch = CGRect(
                x: center.x + rx * 0.12 + gx * 0.55,
                y: center.y + ry * 0.22 + gy * 0.55,
                width: smallR * 2,
                height: smallR * 2
            )
            ctx.fill(Path(ellipseIn: smallCatch), with: .color(Color.white.opacity(0.92)))
        }
    }

    private func drawHappyCurvedEye(ctx: inout GraphicsContext, center: CGPoint) {
        var arc = Path()
        arc.move(to: CGPoint(x: center.x - 6.5, y: center.y + 2.5))
        arc.addQuadCurve(
            to: CGPoint(x: center.x + 6.5, y: center.y + 2.5),
            control: CGPoint(x: center.x, y: center.y - 7.5)
        )
        ctx.stroke(
            arc,
            with: .color(Color(red: 0.07, green: 0.12, blue: 0.24)),
            style: StrokeStyle(lineWidth: 2.5, lineCap: .round)
        )
    }

    private func drawCrossEye(ctx: inout GraphicsContext, center: CGPoint) {
        let r: CGFloat = 5.2
        var cross = Path()
        cross.move(to: CGPoint(x: center.x - r, y: center.y - r))
        cross.addLine(to: CGPoint(x: center.x + r, y: center.y + r))
        cross.move(to: CGPoint(x: center.x + r, y: center.y - r))
        cross.addLine(to: CGPoint(x: center.x - r, y: center.y + r))
        ctx.stroke(
            cross,
            with: .color(Color(red: 0.14, green: 0.04, blue: 0.08)),
            style: StrokeStyle(lineWidth: 2.4, lineCap: .round)
        )
    }

    private func drawListeningRipples(
        ctx: inout GraphicsContext,
        center: CGPoint,
        t: TimeInterval,
        audioLevel: Double,
        color: Color
    ) {
        for i in 0..<3 {
            let phase = (t * 0.85 + Double(i) / 3.0).truncatingRemainder(dividingBy: 1.0)
            let radius = 44.0 + phase * (28.0 + audioLevel * 14.0)
            let opacity = (1.0 - phase) * (0.45 + audioLevel * 0.42)
            let rect = CGRect(
                x: center.x - radius,
                y: center.y - radius * 0.88,
                width: radius * 2,
                height: radius * 1.76
            )
            ctx.stroke(
                Path(ellipseIn: rect),
                with: .color(color.opacity(opacity)),
                lineWidth: 1.8 - CGFloat(phase) * 0.8
            )
        }
    }

    private func drawOrbitingMotes(
        ctx: inout GraphicsContext,
        center: CGPoint,
        t: TimeInterval,
        count: Int,
        frontHalf: Bool,
        color: Color
    ) {
        let clamped = min(max(count, 1), 10)
        for i in 0..<clamped {
            let baseAngle = (Double(i) / Double(clamped)) * .pi * 2.0
            let angle = baseAngle + t * 2.2
            let depth = sin(angle)
            if frontHalf != (depth > 0) { continue }

            let orbitRx: CGFloat = 58.0 + CGFloat(i % 2) * 5.0
            let orbitRy: CGFloat = 22.0 + CGFloat(i % 3) * 3.5
            let tilt: CGFloat = (i % 2 == 0) ? -0.18 : 0.14

            let localX = CGFloat(cos(angle)) * orbitRx
            let localY = CGFloat(sin(angle)) * orbitRy
            let mx = center.x + localX
            let my = center.y + localY + localX * tilt

            let r: CGFloat = 3.2 + CGFloat((depth + 1.0) * 1.1)
            let alpha = 0.48 + (depth + 1.0) * 0.26

            let glowRect = CGRect(x: mx - r * 2.2, y: my - r * 2.2, width: r * 4.4, height: r * 4.4)
            ctx.fill(
                Path(ellipseIn: glowRect),
                with: .radialGradient(
                    Gradient(colors: [
                        color.opacity(alpha * 0.85),
                        color.opacity(0.0)
                    ]),
                    center: CGPoint(x: mx, y: my),
                    startRadius: 0.5,
                    endRadius: r * 2.2
                )
            )
            let coreRect = CGRect(x: mx - r * 0.72, y: my - r * 0.72, width: r * 1.44, height: r * 1.44)
            ctx.fill(Path(ellipseIn: coreRect), with: .color(Color.white.opacity(alpha)))
        }
    }

    private func drawConfirmedSparkles(ctx: inout GraphicsContext, center: CGPoint, t: TimeInterval) {
        let angles: [Double] = [-2.5, -1.7, -0.8, 0.2, 2.7]
        for (idx, angle) in angles.enumerated() {
            let pulse = (sin(t * 7.5 + Double(idx) * 1.3) + 1.0) * 0.5
            let dist: CGFloat = 50.0 + CGFloat(pulse) * 12.0
            let sx = center.x + CGFloat(cos(angle)) * dist
            let sy = center.y + CGFloat(sin(angle)) * dist
            let size: CGFloat = 4.5 + CGFloat(pulse) * 3.5

            var star = Path()
            star.move(to: CGPoint(x: sx, y: sy - size))
            star.addQuadCurve(to: CGPoint(x: sx + size, y: sy), control: CGPoint(x: sx + size * 0.18, y: sy - size * 0.18))
            star.addQuadCurve(to: CGPoint(x: sx, y: sy + size), control: CGPoint(x: sx + size * 0.18, y: sy + size * 0.18))
            star.addQuadCurve(to: CGPoint(x: sx - size, y: sy), control: CGPoint(x: sx - size * 0.18, y: sy + size * 0.18))
            star.addQuadCurve(to: CGPoint(x: sx, y: sy - size), control: CGPoint(x: sx - size * 0.18, y: sy - size * 0.18))
            star.closeSubpath()

            let sparkColor = idx % 2 == 0
                ? Color(red: 0.65, green: 1.0, blue: 0.94)
                : Color(red: 1.0, green: 0.94, blue: 0.56)
            ctx.fill(star, with: .color(sparkColor.opacity(0.55 + pulse * 0.45)))
        }
    }
}

private struct SlimeInteractiveHitLayer: NSViewRepresentable {
    let onTap: () -> Void
    let onHoverChanged: (Bool) -> Void
    let onDragDelta: (CGSize) -> Void
    let onDragEnd: () -> Void

    func makeNSView(context: Context) -> SlimeMouseNSView {
        let view = SlimeMouseNSView()
        view.onTap = onTap
        view.onHoverChanged = onHoverChanged
        view.onDragDelta = onDragDelta
        view.onDragEnd = onDragEnd
        return view
    }

    func updateNSView(_ nsView: SlimeMouseNSView, context: Context) {
        nsView.onTap = onTap
        nsView.onHoverChanged = onHoverChanged
        nsView.onDragDelta = onDragDelta
        nsView.onDragEnd = onDragEnd
    }
}

private final class SlimeMouseNSView: NSView {
    var onTap: (() -> Void)?
    var onHoverChanged: ((Bool) -> Void)?
    var onDragDelta: ((CGSize) -> Void)?
    var onDragEnd: (() -> Void)?

    private var dragStartScreenPoint: NSPoint?
    private var lastScreenPoint: NSPoint?
    private var didDrag: Bool = false
    private var trackingAreaRef: NSTrackingArea?

    override var acceptsFirstResponder: Bool { false }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        if let existing = trackingAreaRef {
            removeTrackingArea(existing)
        }
        let area = NSTrackingArea(
            rect: bounds,
            options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect],
            owner: self,
            userInfo: nil
        )
        addTrackingArea(area)
        trackingAreaRef = area
    }

    override func mouseEntered(with event: NSEvent) {
        onHoverChanged?(true)
        NSCursor.pointingHand.push()
    }

    override func mouseExited(with event: NSEvent) {
        onHoverChanged?(false)
        NSCursor.pop()
    }

    override func mouseDown(with event: NSEvent) {
        let pt = NSEvent.mouseLocation
        dragStartScreenPoint = pt
        lastScreenPoint = pt
        didDrag = false
    }

    override func mouseDragged(with event: NSEvent) {
        guard let start = dragStartScreenPoint, let prev = lastScreenPoint else { return }
        let current = NSEvent.mouseLocation
        let totalDx = current.x - start.x
        let totalDy = current.y - start.y
        if !didDrag && hypot(totalDx, totalDy) > 3.5 {
            didDrag = true
            NSCursor.closedHand.set()
        }
        if didDrag {
            let delta = CGSize(width: current.x - prev.x, height: current.y - prev.y)
            lastScreenPoint = current
            onDragDelta?(delta)
        }
    }

    override func mouseUp(with event: NSEvent) {
        if didDrag {
            NSCursor.pointingHand.set()
            onDragEnd?()
        } else {
            onTap?()
        }
        dragStartScreenPoint = nil
        lastScreenPoint = nil
        didDrag = false
    }
}
