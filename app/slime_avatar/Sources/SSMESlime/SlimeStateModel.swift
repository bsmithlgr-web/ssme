import SwiftUI
import simd
import AppKit
import Combine
import Foundation

@MainActor
public final class SlimeStateModel: ObservableObject {
    @Published public var isConnected: Bool = false { didSet { if oldValue, !isConnected { lostAt = Date() } } }
    private var lostAt = Date()
    @Published public var daemonURLString: String = "http://127.0.0.1:8765"
    @Published public var engine: EngineStatus = .defaultIdle
    @Published public var metrics: DaemonMetrics = DaemonMetrics()
    @Published public var activeLanes: [ActiveLane] = []
    @Published public var pendingApprovals: [ApprovalPrompt] = []
    @Published public var results: [MissionResultItem] = []

    @Published public var worldMirror: WorldMirrorState? = nil
    @Published public var identity: DaemonIdentityStatus? = nil
    @Published public var voiceTelemetry: DaemonVoiceTelemetry? = nil
    @Published public var peekImage: NSImage? = nil
    @Published public var isFetchingPeek: Bool = false
    @Published public var creationPreviewImage: NSImage? = nil
    @Published public var creationPreviewLoadedPath: String? = nil
    @Published public var isFetchingCreationPreview: Bool = false

    @Published public var ovalState: OvalUpdatePayload = .emptyPresence
    @Published public var avatarBehavior: AvatarBehaviorPayload = .defaultCalm
    @Published public var hasExplicitAvatarBehavior: Bool = false
    @Published public var ovalManualOverrideMode: OvalMode? = nil
    @Published public var selectedInspectionCardId: String? = nil
    @Published public var ovalIsOnLeft: Bool = true
    @Published public var requestedAnchor: String? = nil
    @Published public var hasUserDraggedAvatar: Bool = false
    @Published public var confidence: Double = 0.92
    @Published public var lastNotificationLevel: String? = nil

    public private(set) var lastVisibleDropletCount: Int = 0
    public private(set) var mitosisTargetSpread: Double = 0.0
    public private(set) var mitosisFromSpread: Double = 0.0
    public private(set) var mitosisTransitionStart: Date = .distantPast
    private var lastSyncedDropletCount: Int = 0

    @Published public var notifications: [DaemonNotification] = []
    @Published public var hoveredNotificationIds: Set<String> = []
    @Published public var confirmedBurstUntil: Date? = nil
    @Published public var bounceImpulseTime: Date = .distantPast
    @Published public var lastBargeInLatencyMs: Double? = nil
    @Published public private(set) var moment: SlimeMoment = .hello
    @Published public var ovalFrame: NSImage? = nil
    @Published public var ovalFrameMissionId: String? = nil
    @Published public var isOvalOpen: Bool = false
    @Published public var quiet: Bool = false
    @Published public var needsLanguage: Bool = false
    @Published private var stageHovered: Bool = false
    private var workUntil: Date = .distantPast
    private var workTask: Task<Void, Never>?
    private var announced: String?
    private var momentSince: Date = Date()
    private var momentTask: Task<Void, Never>?
    private var lastBusyAt: Date = Date()
    private var whim: SlimeMoment?
    private var whimUntil: Date = .distantPast
    private var whimTask: Task<Void, Never>?
    @Published private(set) var leisureCostume: Costume = Costume.leisure(on: Date(), besides: .none)
    @Published private(set) var chosenCostume: Costume?

    @Published public var isListening: Bool = false
    @Published public var isSpeaking: Bool = false
    @Published public var isSpeechMuted: Bool = false
    @Published public var audioLevel: Double = 0.0
    @Published public var liveTranscript: String = ""
    @Published public var voiceStatusHint: String? = nil

    @Published public var isAvatarHidden: Bool = false
    @Published public var isAvatarVisible: Bool = true
    @Published public var isAvatarPopShown: Bool = true
    @Published public var isSlimeHovered: Bool = false
    @Published public var isWhisperOpen: Bool = false
    @Published public var isMissionsPopoverOpen: Bool = false
    @Published public var whisperDraftText: String = ""
    @Published public var isSubmittingIntent: Bool = false

    private var seenConfirmedMissionIds: Set<String> = []
    private var autoDismissTasks: [String: Task<Void, Never>] = [:]
    private var confirmedClearTask: Task<Void, Never>?
    private var discretionResetTask: Task<Void, Never>?
    private var lastNotificationLevelClearTask: Task<Void, Never>?
    private var lastDaemonAnchorValue: String? = nil

    public var onSpeakRequested: ((String) -> Void)?
    public var onOverlayStateChanged: (() -> Void)?
    public var onAnchorRequested: ((String) -> Void)?
    public var onVisibilityCommanded: ((Bool) -> Void)?
    public var onPeekImageRequested: (() -> Void)?
    public var onCreationPreviewRequested: ((String) -> Void)?

    public init(daemonURLString: String = "http://127.0.0.1:8765") {
        self.daemonURLString = daemonURLString
    }

    public var activeMissionCount: Int {
        max(engine.activeMissions, activeLanes.count)
    }

    public var uncertainMissions: [MissionResultItem] {
        var byId: [String: MissionResultItem] = [:]
        for res in results where res.status.uppercased() == "UNCERTAIN" {
            byId[res.missionId] = res
        }
        for lane in activeLanes where lane.state.uppercased() == "UNCERTAIN" {
            if byId[lane.missionId] == nil {
                byId[lane.missionId] = MissionResultItem(
                    missionId: lane.missionId,
                    status: "UNCERTAIN",
                    objective: lane.objective,
                    reason: lane.reason ?? tr("The result could not be checked"),
                    evidenceDigest: nil,
                    targetResource: lane.targetResource,
                    uncertainOps: []
                )
            }
        }
        return Array(byId.values).sorted { $0.missionId < $1.missionId }
    }

    public var isConfirmedBurstActive: Bool {
        guard let until = confirmedBurstUntil else { return false }
        return until > Date()
    }

    public var currentMood: SlimeMood {
        let st = engine.state.uppercased()
        if engine.emergencyStopped || st == "EMERGENCY_STOP" {
            return .emergencyStop
        }
        if isListening {
            return .listening
        }
        if !pendingApprovals.isEmpty || st == "APPROVAL_REQUIRED" {
            return .approvalRequired
        }
        if isConfirmedBurstActive {
            return .confirmed
        }
        if !uncertainMissions.isEmpty || st == "UNCERTAIN" {
            return .uncertain
        }
        if activeMissionCount > 0
            || st == "EXECUTING"
            || st == "PREPARING"
            || st == "WAITING_CONFLICT"
        {
            return .executing
        }
        return .idle
    }

    public var stage: GlassStage {
        if needsLanguage { return .welcome }
        if let approval = pendingApprovals.first { return .approval(approval) }
        if isListening { return liveTranscript.isEmpty ? .hidden : .listening }
        if isWhisperOpen { return .typing }
        if let note = notifications.first { return .message(note) }
        guard ovalManualOverrideMode != .discretion, !quiet else { return .hidden }
        if isOvalOpen || isMissionsPopoverOpen { return .details }
        return .hidden
    }

    private static let ended: Set<String> = ["CONFIRMED", "UNCERTAIN", "FAILED", "CANCELLED"]
    private var workCard: VisualProjectionCard? { effectiveProjections.last { !Self.ended.contains($0.status.uppercased()) } }

    var belly: Belly {
        if isListening || isSpeaking || moment == .listening || moment == .speaking { return .voice }
        guard let card = workCard, activeLanes.contains(where: { $0.state.uppercased() != "PAUSED" }) else {
            return [.thinking, .busy].contains(moment) ? .thought : .empty
        }
        if moment == .thinking && card.appIconB64 == nil { return .thought }
        let picture = card.appIconB64.flatMap { Data(base64Encoded: $0) }.flatMap(NSImage.init(data:))
        return .holding(
            Swallowed(
                key: "\(card.appLabel) \(picture == nil)", picture: picture, symbol: card.appKind.sfSymbolName,
                tint: Color(hex: card.tintHex) ?? Color(red: 0.36, green: 0.74, blue: 1.0), dye: Self.vivid(card.tintHex)
            )
        )
    }

    var appDye: SIMD3<Float>? {
        guard let card = workCard, activeLanes.contains(where: { $0.state.uppercased() != "PAUSED" }) else { return nil }
        return Self.vivid(card.tintHex)
    }

    var isBusyWithWork: Bool {
        isConnected && activeMissionCount > 0 && ![.calm, .sleepy, .offline, .frozen, .approval, .needsYou, .hello].contains(moment)
    }

    var costume: Costume {
        if moment == .frozen || moment == .offline { return .none }
        if let chosen = chosenCostume { return chosen }
        let work = Costume.fitting(workCard?.appLabel, moment)
        if work != .none { return work }
        if moment == .sleepy { return .nightcap }
        return [.calm, .hello, .thinking, .proud, .surprised, .love, .uncertain, .success, .listening, .speaking].contains(moment) ? leisureCostume : .none
    }

    func feel(_ face: SlimeMoment, for seconds: Double) {
        whim = face
        whimUntil = Date().addingTimeInterval(seconds)
        refreshMoment()
        whimTask?.cancel()
        whimTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64((seconds + 0.05) * 1_000_000_000))
            guard !Task.isCancelled else { return }
            self?.refreshMoment()
        }
    }

    func awaken(for seconds: Double) {
        guard moment == .sleepy || moment == .calm else { return }
        feel(.calm, for: seconds)
    }

    func changeClothes(to wanted: Costume? = nil) {
        if let wanted { chosenCostume = wanted } else { chosenCostume = nil }
        leisureCostume = wanted ?? Costume.leisure(on: Date(), besides: leisureCostume)
        if moment == .sleepy { feel(.proud, for: 2) }
        triggerBounce()
    }

    func wearAsItLikes() {
        chosenCostume = nil
        triggerBounce()
    }

    static func vivid(_ hex: String?) -> SIMD3<Float>? {
        guard let hex, hex.hasPrefix("#"), let value = UInt32(hex.dropFirst(), radix: 16), hex.count == 7 else { return nil }
        let colour = SIMD3(Float((value >> 16) & 0xFF), Float((value >> 8) & 0xFF), Float(value & 0xFF)) / 255
        let high = colour.max(), low = colour.min()
        guard high > 0.25, (high - low) / high > 0.18 else {
            return high < 0.34 ? SIMD3(0.21, 0.23, 0.30) : high < 0.72 ? SIMD3(0.60, 0.64, 0.72) : SIMD3(0.88, 0.91, 0.97)
        }
        let pure = (colour - low * 0.55) / (high - low * 0.55)
        return simd_mix(colour / high, pure, SIMD3(repeating: 0.6)) * max(high, 0.86)
    }

    public func hoverStage(_ inside: Bool) {
        stageHovered = inside
        if let note = notifications.first { setNotificationHovered(id: note.id, hovered: inside) }
        if !inside { announceWork(for: 1.2) }
    }

    private func announceWork(for seconds: Double) {
        workUntil = Date().addingTimeInterval(seconds)
        workTask?.cancel()
        workTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64((seconds + 0.05) * 1_000_000_000))
            guard !Task.isCancelled else { return }
            self?.objectWillChange.send()
        }
    }

    private var wantedMoment: SlimeMoment {
        if engine.emergencyStopped { return .frozen }
        if isListening { return .listening }
        if isSpeaking { return .speaking }
        if !isConnected { return Date().timeIntervalSince(lostAt) < 10 ? (moment == .hello ? .hello : .calm) : .offline }
        let told = avatarBehavior.activity.flatMap(SlimeMoment.init(rawValue:)) ?? .calm
        if told != .calm {
            lastBusyAt = Date()
            return told
        }
        if Date().timeIntervalSince(bounceImpulseTime) < 1.6 && isSlimeHovered { return .hello }
        if let whim, Date() < whimUntil { return whim }
        return Date().timeIntervalSince(max(lastBusyAt, bounceImpulseTime)) > 180 ? .sleepy : .calm
    }

    public func refreshMoment() {
        let next = wantedMoment
        momentTask?.cancel()
        let age = Date().timeIntervalSince(momentSince)
        let urgent: Set<SlimeMoment> = [.frozen, .approval, .needsYou, .listening, .protecting, .failed, .success]
        let least = urgent.contains(next) || next == whim ? 0 : 0.85
        if next != moment && age >= least {
            moment = next
            momentSince = Date()
        }
        let wait = next != moment ? least - age : isConnected || moment == .offline ? 30 : 2
        momentTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(max(wait, 0.02) * 1_000_000_000))
            guard !Task.isCancelled else { return }
            self?.refreshMoment()
        }
    }

    public var behaviorSnapshot: AvatarBehaviorSnapshot {
        let effectiveState: String = {
            if engine.emergencyStopped || engine.state.uppercased() == "EMERGENCY_STOP" {
                return "EMERGENCY_STOP"
            }
            if isListening {
                return "LISTENING"
            }
            if effectiveOvalMode == .creation {
                return "CREATING"
            }
            if isConfirmedBurstActive {
                return (isSlimeHovered || isWhisperOpen) ? "CELEBRATING" : "CONFIRMED"
            }
            return engine.state
        }()
        let userInteracting = isListening || isWhisperOpen || isSlimeHovered || isSubmittingIntent
        return AvatarBehaviorEngine.evaluate(
            engineState: effectiveState,
            activeMissionCount: activeMissionCount,
            pendingApprovals: pendingApprovals.count,
            uncertainCount: uncertainMissions.count,
            confidence: confidence,
            userInteracting: userInteracting,
            lastNotificationLevel: lastNotificationLevel,
            isOvalVisible: isOvalVisible,
            daemonBehavior: hasExplicitAvatarBehavior ? avatarBehavior : nil
        )
    }

    public var currentEmotion: AvatarEmotion {
        behaviorSnapshot.emotion
    }

    public var expressionParameters: AvatarExpressionParameters {
        behaviorSnapshot.parameters
    }

    public var effectiveEmotion: SlimeEmotion {
        let st = engine.state.uppercased()
        if engine.emergencyStopped || st == "EMERGENCY_STOP" {
            return .frozenStop
        }
        if isListening {
            if hasExplicitAvatarBehavior && (avatarBehavior.emotion == .confusedAmbiguous || avatarBehavior.emotion == .surprise) {
                return avatarBehavior.emotion
            }
            return .curious
        }
        if hasExplicitAvatarBehavior {
            if isConfirmedBurstActive && avatarBehavior.emotion == .calm {
                return .joy
            }
            if !pendingApprovals.isEmpty && avatarBehavior.emotion == .calm {
                return .concerned
            }
            return avatarBehavior.emotion
        }
        return SlimeEmotion.fallback(for: currentMood)
    }

    public var effectiveEmotionIntensity: Double {
        if hasExplicitAvatarBehavior {
            return min(max(avatarBehavior.intensity, 0.0), 1.0)
        }
        return behaviorSnapshot.parameters.intensity
    }

    public var effectiveSplitDroplets: Int {
        AvatarBehaviorEngine.fissionDropletCount(
            activeMissionCount: activeMissionCount,
            isFrozen: effectiveEmotion == .frozenStop || behaviorSnapshot.isFrozen,
            daemonSplitHint: hasExplicitAvatarBehavior ? avatarBehavior.splitDroplets : nil
        )
    }

    public var latestCreation: VisualProjectionCard? {
        if let creation = worldMirror?.latestCreation {
            return creation
        }
        return effectiveProjections.first(where: {
            $0.appKind == .creative || $0.effectivePreviewPath != nil || $0.imageB64 != nil || $0.artifactPath != nil
        })
    }

    public func syncMitosisTransitionIfNeeded(at now: Date = Date()) {
        let newCount = effectiveSplitDroplets
        guard newCount != lastSyncedDropletCount else { return }
        let current = currentMitosisSpread(at: now)
        mitosisFromSpread = current
        mitosisTransitionStart = now
        lastSyncedDropletCount = newCount
        if newCount > 0 {
            lastVisibleDropletCount = newCount
            mitosisTargetSpread = 1.0
        } else {
            mitosisTargetSpread = 0.0
        }
    }

    public func currentMitosisSpread(at now: Date) -> Double {
        if mitosisTransitionStart == .distantPast {
            return effectiveSplitDroplets > 0 ? 1.0 : 0.0
        }
        let duration: Double = 0.52
        let progress = min(max(now.timeIntervalSince(mitosisTransitionStart) / duration, 0.0), 1.0)
        let eased = 1.0 - pow(1.0 - progress, 3.0)
        return mitosisFromSpread + (mitosisTargetSpread - mitosisFromSpread) * eased
    }

    public var effectiveOvalMode: OvalMode {
        if let override = ovalManualOverrideMode {
            if override == .discretion {
                if isListening { return .listening }
                return .discretion
            }
            return override
        }
        if isListening {
            let baseMode = worldMirror?.mode ?? ovalState.mode
            if baseMode == .presence || baseMode == .discretion {
                return .listening
            }
        }
        if ovalState.visible && ovalState.mode.isExpanded {
            return ovalState.mode
        }
        if let mirror = worldMirror {
            return mirror.mode
        }
        if hasExplicitAvatarBehavior,
           let behaviorOval = avatarBehavior.ovalMode,
           behaviorOval.isExpanded
        {
            return behaviorOval
        }
        return ovalState.mode
    }

    public var isOvalVisible: Bool {
        stage != .hidden
    }

    public var isProjectingTowardOval: Bool {
        guard isOvalVisible else { return false }
        switch effectiveOvalMode {
        case .activity, .multiprojection, .inspection, .creation:
            return true
        case .presence, .listening, .discretion:
            return false
        }
    }

    public var effectiveProjections: [VisualProjectionCard] {
        if let mirrorProjections = worldMirror?.projections, !mirrorProjections.isEmpty {
            return mirrorProjections
        }
        if !ovalState.projections.isEmpty {
            return ovalState.projections
        }
        guard !activeLanes.isEmpty else { return [] }
        let modeString = activeLanes.count >= 2 ? "PARALLEL_DISTINCT" : "SERIALIZED_TEMPORAL_MUX"
        return activeLanes.map { lane in
            let hint = lane.targetResource ?? lane.surfaceId ?? lane.objective
            let kind = AppKind.infer(from: hint)
            let label = Self.inferAppLabel(from: hint)
            return VisualProjectionCard(
                id: lane.missionId,
                missionId: lane.missionId,
                appId: lane.surfaceId ?? "app:\(kind.rawValue)",
                appKind: kind,
                appLabel: label,
                objectTitle: lane.objective,
                resourceId: lane.targetResource,
                status: lane.state,
                executionMode: modeString,
                summary: lane.reason ?? lane.targetResource.map { "\(tr("Target")) : \($0)" } ?? lane.state,
                previewLines: lane.targetResource.map { ["\(tr("Target")) : \($0)"] },
                completedSteps: nil,
                pendingSteps: [lane.state],
                evidenceDigest: nil,
                artifactPath: nil,
                previewPngPath: nil,
                artifactKind: nil,
                imageB64: nil
            )
        }
    }

    public func enterInspectionMode() {
        discretionResetTask?.cancel()
        discretionResetTask = nil
        ovalManualOverrideMode = .inspection
        triggerBounce()
        onPeekImageRequested?()
        onOverlayStateChanged?()
    }

    public func toggleInspectionMode() {
        if effectiveOvalMode == .inspection {
            let activeMirror = worldMirror?.mode.isExpanded == true && worldMirror?.mode != .inspection
            let activeOval = ovalState.visible && ovalState.mode.isExpanded && ovalState.mode != .inspection
            if activeMirror || activeOval {
                ovalManualOverrideMode = nil
            } else {
                enterDiscretionMode()
                return
            }
        } else {
            ovalManualOverrideMode = .inspection
            onPeekImageRequested?()
        }
        triggerBounce()
        onOverlayStateChanged?()
    }

    public func enterDiscretionMode() {
        ovalManualOverrideMode = .discretion
        triggerBounce()
        onOverlayStateChanged?()

        discretionResetTask?.cancel()
        discretionResetTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 420_000_000)
            guard !Task.isCancelled else { return }
            await MainActor.run {
                guard let self else { return }
                if self.ovalManualOverrideMode == .discretion {
                    self.ovalState = OvalUpdatePayload(
                        mode: .presence,
                        visible: false,
                        title: tr("Presence"),
                        subtitle: nil,
                        projections: self.ovalState.projections
                    )
                    if let mirror = self.worldMirror {
                        self.worldMirror = WorldMirrorState(
                            mode: .presence,
                            activePresences: mirror.activePresences,
                            projections: mirror.projections,
                            latestCreation: mirror.latestCreation,
                            channels: mirror.channels
                        )
                    }
                    self.ovalManualOverrideMode = nil
                    self.onOverlayStateChanged?()
                }
            }
        }
    }

    public func setAvatarHidden(_ hidden: Bool, notifyHost: Bool = false) {
        self.isAvatarHidden = hidden
        self.isAvatarVisible = !hidden
        self.isAvatarPopShown = !hidden
        if notifyHost {
            onVisibilityCommanded?(!hidden)
        }
    }

    public func triggerBounce() {
        bounceImpulseTime = Date()
    }

    public func triggerConfirmedBurst() {
        confirmedBurstUntil = Date().addingTimeInterval(2.5)
        triggerBounce()
        confirmedClearTask?.cancel()
        confirmedClearTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 2_550_000_000)
            guard !Task.isCancelled else { return }
            await MainActor.run {
                guard let self else { return }
                if let until = self.confirmedBurstUntil, until <= Date() {
                    self.confirmedBurstUntil = nil
                }
            }
        }
    }

    public func apply(_ message: DaemonMessage) {
        switch message {
        case .status(let payload):
            applyStatus(payload)
        case .notification(let notif):
            applyNotification(notif)
        case .approvalPrompt(let prompt):
            applyApprovalPrompt(prompt)
        case .bargeInAck(let ack):
            applyBargeInAck(ack)
        case .ovalUpdate(let ovalPayload):
            applyOvalUpdate(ovalPayload)
        case .avatarBehavior(let behaviorPayload):
            applyAvatarBehavior(behaviorPayload)
        case .ovalFrame(let frame):
            if let data = Data(base64Encoded: frame.imageB64), let image = NSImage(data: data) {
                ovalFrame = image
                ovalFrameMissionId = frame.missionId
            }
            return
        case .say(let text):
            if !text.isEmpty, !isSpeechMuted { onSpeakRequested?(text) }
            return
        case .liveView, .draw, .ignored:
            return
        }
        syncMitosisTransitionIfNeeded()
        onOverlayStateChanged?()
    }

    private func applyStatus(_ payload: DaemonStatusPayload) {
        self.engine = payload.engine
        self.metrics = payload.metrics
        self.activeLanes = payload.activeLanes
        self.pendingApprovals = payload.pendingApprovals
        self.results = payload.results
        let busy = activeLanes.last.map { "\($0.missionId) \($0.targetResource ?? "")" }
        if busy != announced {
            announced = busy
            if busy != nil { announceWork(for: 3.4) } else { isOvalOpen = false }
        }

        if let mirror = payload.worldMirror {
            let previousMode = self.worldMirror?.mode
            self.worldMirror = mirror
            if previousMode != mirror.mode {
                if mirror.mode == .discretion {
                    enterDiscretionMode()
                } else if mirror.mode == .inspection || mirror.mode == .creation {
                    ovalManualOverrideMode = nil
                    triggerBounce()
                } else if mirror.mode.isExpanded && ovalManualOverrideMode == .discretion {
                    ovalManualOverrideMode = nil
                }
            }
            if mirror.mode == .inspection {
                onPeekImageRequested?()
            }
            if let creationPath = mirror.latestCreation?.effectivePreviewPath,
               creationPath != creationPreviewLoadedPath
            {
                onCreationPreviewRequested?(creationPath)
            }
        }
        if let idInfo = payload.identity {
            self.identity = idInfo
        }
        if let voiceInfo = payload.voice {
            self.voiceTelemetry = voiceInfo
        }

        if let embeddedOval = payload.oval {
            applyOvalUpdate(embeddedOval)
        }
        if let embeddedBehavior = payload.avatarBehavior {
            applyAvatarBehavior(embeddedBehavior)
        }

        for item in payload.results where item.status.uppercased() == "CONFIRMED" {
            if !seenConfirmedMissionIds.contains(item.missionId) {
                seenConfirmedMissionIds.insert(item.missionId)
                triggerConfirmedBurst()
            }
        }
    }

    private func applyOvalUpdate(_ payload: OvalUpdatePayload) {
        let modeChanged = payload.mode != ovalState.mode || payload.visible != ovalState.visible
        self.ovalState = payload

        if payload.mode == .discretion {
            discretionResetTask?.cancel()
            ovalManualOverrideMode = .discretion
            discretionResetTask = Task { [weak self] in
                try? await Task.sleep(nanoseconds: 420_000_000)
                guard !Task.isCancelled else { return }
                await MainActor.run {
                    guard let self else { return }
                    if self.ovalState.mode == .discretion {
                        self.ovalState = OvalUpdatePayload(
                            mode: .presence,
                            visible: false,
                            title: tr("Presence"),
                            subtitle: nil,
                            projections: self.ovalState.projections
                        )
                        self.ovalManualOverrideMode = nil
                        self.onOverlayStateChanged?()
                    }
                }
            }
        } else if payload.visible && payload.mode.isExpanded {
            if ovalManualOverrideMode == .discretion || payload.mode == .inspection || payload.mode == .creation {
                ovalManualOverrideMode = nil
            }
        } else if !payload.visible && payload.mode == .presence {
            if ovalManualOverrideMode != .inspection {
                ovalManualOverrideMode = nil
            }
        }

        if modeChanged {
            triggerBounce()
        }
    }

    private func applyAvatarBehavior(_ payload: AvatarBehaviorPayload) {
        let previousEmotion = self.avatarBehavior.emotion
        self.avatarBehavior = payload
        self.hasExplicitAvatarBehavior = true

        if previousEmotion != payload.emotion {
            triggerBounce()
        }

        if let targetVisible = payload.visible, targetVisible != self.isAvatarVisible {
            self.isAvatarVisible = targetVisible
            self.isAvatarHidden = !targetVisible
            onVisibilityCommanded?(targetVisible)
        }

        if let anchor = payload.anchor?.trimmingCharacters(in: .whitespacesAndNewlines),
           !anchor.isEmpty,
           anchor != lastDaemonAnchorValue
        {
            lastDaemonAnchorValue = anchor
            requestedAnchor = anchor
            if !hasUserDraggedAvatar {
                onAnchorRequested?(anchor)
            }
        }
    }

    private func applyNotification(_ notif: DaemonNotification) {
        lastNotificationLevel = notif.level.lowercased()
        lastNotificationLevelClearTask?.cancel()
        lastNotificationLevelClearTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            guard !Task.isCancelled else { return }
            await MainActor.run {
                self?.lastNotificationLevel = nil
            }
        }

        if let mid = notif.missionId, (notif.status ?? "").uppercased() == "CONFIRMED" {
            seenConfirmedMissionIds.insert(mid)
            triggerConfirmedBurst()
        } else if (notif.status ?? "").uppercased() == "CONFIRMED" {
            triggerConfirmedBurst()
        }

        notifications.removeAll { $0.id == notif.id }
        notifications.insert(notif, at: 0)
        if notifications.count > 3 {
            let dropped = notifications.suffix(from: 3)
            for item in dropped {
                autoDismissTasks[item.id]?.cancel()
                autoDismissTasks.removeValue(forKey: item.id)
            }
            notifications = Array(notifications.prefix(3))
        }

        scheduleAutoDismissIfNeeded(for: notif)

        if let speakText = notif.speak?.trimmingCharacters(in: .whitespacesAndNewlines),
           !speakText.isEmpty,
           !isSpeechMuted {
            onSpeakRequested?(speakText)
        }
    }

    private func applyApprovalPrompt(_ prompt: ApprovalPrompt) {
        if let idx = pendingApprovals.firstIndex(where: { $0.missionId == prompt.missionId && $0.opKind == prompt.opKind }) {
            pendingApprovals[idx] = prompt
        } else {
            pendingApprovals.insert(prompt, at: 0)
        }
        triggerBounce()

        if let speakText = prompt.speak?.trimmingCharacters(in: .whitespacesAndNewlines),
           !speakText.isEmpty,
           !isSpeechMuted {
            onSpeakRequested?(speakText)
        }
    }

    private func applyBargeInAck(_ ack: BargeInAck) {
        lastBargeInLatencyMs = ack.latencyMs
        triggerBounce()
        if let interrupted = ack.interruptedMissionIds, !interrupted.isEmpty {
            let set = Set(interrupted)
            activeLanes.removeAll { set.contains($0.missionId) }
            pendingApprovals.removeAll { set.contains($0.missionId) }
        }
    }

    public func pushLocalToast(
        level: String = "info",
        title: String,
        body: String,
        status: String? = nil
    ) {
        let toast = DaemonNotification(
            id: "local-\(UUID().uuidString)",
            level: level,
            title: title,
            body: body,
            status: status
        )
        applyNotification(toast)
        onOverlayStateChanged?()
    }

    public func dismissNotification(id: String) {
        autoDismissTasks[id]?.cancel()
        autoDismissTasks.removeValue(forKey: id)
        hoveredNotificationIds.remove(id)
        notifications.removeAll { $0.id == id }
        onOverlayStateChanged?()
    }

    public func setNotificationHovered(id: String, hovered: Bool) {
        if hovered {
            hoveredNotificationIds.insert(id)
            autoDismissTasks[id]?.cancel()
            autoDismissTasks.removeValue(forKey: id)
        } else {
            hoveredNotificationIds.remove(id)
            if let notif = notifications.first(where: { $0.id == id }) {
                scheduleAutoDismissIfNeeded(for: notif)
            }
        }
    }

    private func scheduleAutoDismissIfNeeded(for notif: DaemonNotification) {
        guard notif.isAutoDismissable else { return }
        autoDismissTasks[notif.id]?.cancel()
        let notifId = notif.id
        let reading = min(3.2 + Double(notif.body.count) * 0.055, 16)
        autoDismissTasks[notifId] = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(reading * 1_000_000_000))
            while self?.isSpeaking == true { try? await Task.sleep(nanoseconds: 300_000_000) }
            guard !Task.isCancelled else { return }
            await MainActor.run {
                guard let self else { return }
                if !self.hoveredNotificationIds.contains(notifId) {
                    self.dismissNotification(id: notifId)
                }
            }
        }
    }

    public func removePendingApproval(missionId: String, opKind: String) {
        pendingApprovals.removeAll { $0.missionId == missionId && $0.opKind == opKind }
        onOverlayStateChanged?()
    }

    private static func inferAppLabel(from hint: String) -> String {
        let lower = hint.lowercased()
        if lower.contains("whatsapp") { return "WhatsApp" }
        if lower.contains("slack") || lower.contains("conv:") || lower.contains("messag") { return "Messages" }
        if lower.contains("crm") || lower.contains("client") || lower.contains("deal") { return "CRM" }
        if lower.contains("doc") || lower.contains("note") || lower.contains("rapport") { return "Document" }
        if lower.contains("file") || lower.contains("fichier") || lower.contains("dossier") { return tr("Files") }
        if lower.contains("cal") || lower.contains("agenda") || lower.contains("rdv") { return tr("Calendar") }
        if lower.contains("logo") || lower.contains("image") || lower.contains("slide") || lower.contains("video") { return tr("Creation") }
        return "Web"
    }
}

private extension MissionResultItem {
    init(
        missionId: String,
        status: String,
        objective: String?,
        reason: String?,
        evidenceDigest: String?,
        targetResource: String?,
        uncertainOps: [String]
    ) {
        self.missionId = missionId
        self.status = status
        self.objective = objective
        self.reason = reason
        self.evidenceDigest = evidenceDigest
        self.targetResource = targetResource
        self.uncertainOps = uncertainOps
    }
}
