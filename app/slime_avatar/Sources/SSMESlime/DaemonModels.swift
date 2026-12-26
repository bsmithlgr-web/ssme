import AppKit
import Foundation

public enum SlimeMood: String, CaseIterable, Equatable, Sendable {
    case idle = "IDLE"
    case listening = "LISTENING"
    case executing = "EXECUTING"
    case approvalRequired = "APPROVAL_REQUIRED"
    case uncertain = "UNCERTAIN"
    case confirmed = "CONFIRMED"
    case emergencyStop = "EMERGENCY_STOP"

    public var frenchLabel: String {
        switch self {
        case .idle: return tr("Idle")
        case .listening: return tr("Listening")
        case .executing: return tr("In progress")
        case .approvalRequired: return tr("Waiting for your OK")
        case .uncertain: return tr("To be checked")
        case .confirmed: return tr("Confirmed")
        case .emergencyStop: return tr("Emergency stop")
        }
    }
}

public enum OvalMode: String, Codable, CaseIterable, Equatable, Sendable {
    case presence = "presence"
    case listening = "listening"
    case activity = "activity"
    case multiprojection = "multiprojection"
    case inspection = "inspection"
    case creation = "creation"
    case discretion = "discretion"

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let raw = (try? container.decode(String.self))?
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased() ?? "presence"
        self = OvalMode(rawValue: raw) ?? .presence
    }

    public var isExpanded: Bool {
        switch self {
        case .presence, .discretion:
            return false
        case .listening, .activity, .multiprojection, .inspection, .creation:
            return true
        }
    }

    public var frenchLabel: String {
        switch self {
        case .presence: return tr("Presence")
        case .listening: return tr("Listening")
        case .activity: return tr("Activity")
        case .multiprojection: return tr("Several views")
        case .inspection: return tr("Details")
        case .creation: return tr("Creation")
        case .discretion: return tr("Quiet")
        }
    }

    public var symbolName: String {
        switch self {
        case .presence: return "sparkle"
        case .listening: return "waveform"
        case .activity: return "bolt.circle.fill"
        case .multiprojection: return "point.3.connected.trianglepath.dotted"
        case .inspection: return "eye.circle.fill"
        case .creation: return "wand.and.stars"
        case .discretion: return "minus.circle"
        }
    }
}

public enum SlimeEmotion: String, Codable, CaseIterable, Equatable, Sendable {
    case calm = "calm"
    case curious = "curious"
    case focused = "focused"
    case enthusiastic = "enthusiastic"
    case joy = "joy"
    case hesitation = "hesitation"
    case surprise = "surprise"
    case concerned = "concerned"
    case frustratedObstacle = "frustrated_obstacle"
    case confusedAmbiguous = "confused_ambiguous"
    case frozenStop = "frozen_stop"

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let raw = (try? container.decode(String.self))?
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased() ?? "calm"
        self = SlimeEmotion(rawValue: raw) ?? .calm
    }

    public var frenchLabel: String {
        switch self {
        case .calm: return tr("Calm")
        case .curious: return tr("Curious")
        case .focused: return tr("Focused")
        case .enthusiastic: return tr("Excited")
        case .joy: return tr("Joy")
        case .hesitation: return tr("Hesitant")
        case .surprise: return tr("Surprised")
        case .concerned: return tr("Attentive")
        case .frustratedObstacle: return tr("Obstacle")
        case .confusedAmbiguous: return tr("Unclear")
        case .frozenStop: return tr("Stopped")
        }
    }

    public static func fallback(for mood: SlimeMood) -> SlimeEmotion {
        switch mood {
        case .idle: return .calm
        case .listening: return .curious
        case .executing: return .focused
        case .approvalRequired: return .concerned
        case .uncertain: return .hesitation
        case .confirmed: return .joy
        case .emergencyStop: return .frozenStop
        }
    }
}

public enum AvatarAnchor: String, Codable, CaseIterable, Equatable, Sendable {
    case bottomRight = "bottom_right"
    case bottomLeft = "bottom_left"
    case topRight = "top_right"
    case centerRight = "center_right"

    public init?(flexible raw: String?) {
        guard let cleaned = raw?.trimmingCharacters(in: .whitespacesAndNewlines).lowercased(),
              !cleaned.isEmpty else { return nil }
        self.init(rawValue: cleaned)
    }
}

public enum AppKind: String, Codable, CaseIterable, Equatable, Sendable {
    case messaging = "messaging"
    case document = "document"
    case crm = "crm"
    case web = "web"
    case creative = "creative"
    case filesystem = "filesystem"
    case workspace = "workspace"
    case nativeOs = "native_os"

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let raw = (try? container.decode(String.self))?
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased() ?? "workspace"
        self = AppKind(rawValue: raw) ?? Self.infer(from: raw)
    }

    public static func infer(from hint: String) -> AppKind {
        let lower = hint.lowercased()
        if lower.contains("messag") || lower.contains("whatsapp") || lower.contains("slack") || lower.contains("conv:") {
            return .messaging
        }
        if lower.contains("doc") || lower.contains("note") || lower.contains("rapport") || lower.contains("pdf") {
            return .document
        }
        if lower.contains("crm") || lower.contains("form:") || lower.contains("budget:") || lower.contains("board:") || lower.contains("deal") {
            return .crm
        }
        if lower.contains("creative") || lower.contains("artifact") || lower.contains("logo") || lower.contains("chart") || lower.contains("video") || lower.contains("illustration") {
            return .creative
        }
        if lower.contains("file") || lower.contains("dossier") || lower.contains("fichier") {
            return .filesystem
        }
        if lower.contains("web") || lower.contains("http") {
            return .web
        }
        if lower.contains("native") || lower.contains("macos") {
            return .nativeOs
        }
        return .workspace
    }

    public var sfSymbolName: String {
        switch self {
        case .messaging: return "bubble.left.and.bubble.right.fill"
        case .document: return "doc.richtext.fill"
        case .crm: return "person.crop.rectangle.stack.fill"
        case .web: return "globe"
        case .creative: return "wand.and.stars"
        case .filesystem: return "folder.fill"
        case .workspace: return "square.grid.2x2.fill"
        case .nativeOs: return "macwindow"
        }
    }

    public var frenchName: String {
        switch self {
        case .messaging: return tr("Messages")
        case .document: return "Document"
        case .crm: return "CRM"
        case .web: return "Web"
        case .creative: return tr("Creative studio")
        case .filesystem: return tr("Files")
        case .workspace: return tr("Space")
        case .nativeOs: return tr("System")
        }
    }
}

public struct VisualProjectionCard: Codable, Identifiable, Equatable {
    public let id: String
    public let missionId: String
    public let appId: String
    public let appKind: AppKind
    public let appLabel: String
    public let objectTitle: String
    public let resourceId: String?
    public let status: String
    public let executionMode: String
    public let summary: String?
    public let previewLines: [String]?
    public let completedSteps: [String]?
    public let pendingSteps: [String]?
    public let evidenceDigest: String?
    public let artifactPath: String?
    public let previewPngPath: String?
    public let artifactKind: String?
    public let observedAt: String?
    public let stale: Bool
    public let proofConfirmed: Bool
    public let imageB64: String?
    public let appIconB64: String?
    public let tintHex: String?
    public let draft: String?

    enum CodingKeys: String, CodingKey {
        case id
        case projectionId = "projection_id"
        case missionId = "mission_id"
        case appId = "app_id"
        case appKind = "app_kind"
        case appLabel = "app_label"
        case objectTitle = "object_title"
        case title
        case resourceId = "resource_id"
        case status
        case executionMode = "execution_mode"
        case summary
        case previewLines = "preview_lines"
        case completedSteps = "completed_steps"
        case pendingSteps = "pending_steps"
        case evidenceDigest = "evidence_digest"
        case verifiedDigest = "verified_digest"
        case artifactPath = "artifact_path"
        case previewPngPath = "preview_png_path"
        case artifactKind = "artifact_kind"
        case observedAt = "observed_at"
        case stale
        case proofConfirmed = "proof_confirmed"
        case imageB64 = "image_b64"
        case appIconB64 = "app_icon_b64"
        case tintHex = "tint"
        case draft
    }

    public init(
        id: String,
        missionId: String? = nil,
        appId: String,
        appKind: AppKind? = nil,
        appLabel: String,
        objectTitle: String,
        resourceId: String? = nil,
        status: String,
        executionMode: String,
        summary: String? = nil,
        previewLines: [String]? = nil,
        completedSteps: [String]? = nil,
        pendingSteps: [String]? = nil,
        evidenceDigest: String? = nil,
        artifactPath: String? = nil,
        previewPngPath: String? = nil,
        artifactKind: String? = nil,
        observedAt: String? = nil,
        stale: Bool = false,
        proofConfirmed: Bool = false,
        imageB64: String? = nil
    ) {
        self.id = id
        self.missionId = missionId ?? id
        self.appId = appId
        self.appKind = appKind ?? AppKind.infer(from: "\(appId) \(appLabel) \(resourceId ?? "") \(artifactKind ?? "")")
        self.appLabel = appLabel
        self.objectTitle = objectTitle
        self.resourceId = resourceId
        self.status = status
        self.executionMode = executionMode
        self.summary = summary
        self.previewLines = previewLines
        self.completedSteps = completedSteps
        self.pendingSteps = pendingSteps
        self.evidenceDigest = evidenceDigest
        self.artifactPath = artifactPath
        self.previewPngPath = previewPngPath
        self.artifactKind = artifactKind
        self.observedAt = observedAt
        self.stale = stale
        self.proofConfirmed = proofConfirmed
        self.imageB64 = imageB64
        self.appIconB64 = nil
        self.tintHex = nil
        self.draft = nil
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let decodedMissionId = try? c.decodeIfPresent(String.self, forKey: .missionId)
        let decodedId =
            (try? c.decodeIfPresent(String.self, forKey: .projectionId))
            ?? (try? c.decodeIfPresent(String.self, forKey: .id))
            ?? decodedMissionId
            ?? UUID().uuidString
        self.id = decodedId
        self.missionId = decodedMissionId ?? decodedId
        let appIdVal = (try? c.decode(String.self, forKey: .appId)) ?? "app:mirror"
        self.appId = appIdVal
        let appLabelVal = (try? c.decode(String.self, forKey: .appLabel)) ?? "App"
        self.appLabel = appLabelVal
        let resourceIdVal = try? c.decodeIfPresent(String.self, forKey: .resourceId)
        self.resourceId = resourceIdVal
        let artifactKindVal = try? c.decodeIfPresent(String.self, forKey: .artifactKind)
        self.artifactKind = artifactKindVal
        self.appKind =
            (try? c.decodeIfPresent(AppKind.self, forKey: .appKind))
            ?? AppKind.infer(from: "\(appIdVal) \(appLabelVal) \(resourceIdVal ?? "") \(artifactKindVal ?? "")")
        self.objectTitle =
            (try? c.decodeIfPresent(String.self, forKey: .title))
            ?? (try? c.decodeIfPresent(String.self, forKey: .objectTitle))
            ?? resourceIdVal
            ?? tr("Activity")
        self.status = (try? c.decode(String.self, forKey: .status)) ?? "ACTIVE"
        self.executionMode = (try? c.decode(String.self, forKey: .executionMode)) ?? "SERIALIZED_TEMPORAL_MUX"
        self.summary = try? c.decodeIfPresent(String.self, forKey: .summary)
        self.previewLines = try? c.decodeIfPresent([String].self, forKey: .previewLines)
        self.completedSteps = try? c.decodeIfPresent([String].self, forKey: .completedSteps)
        self.pendingSteps = try? c.decodeIfPresent([String].self, forKey: .pendingSteps)
        let rawDigest =
            (try? c.decodeIfPresent(String.self, forKey: .verifiedDigest))
            ?? (try? c.decodeIfPresent(String.self, forKey: .evidenceDigest))
        self.evidenceDigest = (rawDigest?.isEmpty == true) ? nil : rawDigest
        self.artifactPath = try? c.decodeIfPresent(String.self, forKey: .artifactPath)
        self.previewPngPath = try? c.decodeIfPresent(String.self, forKey: .previewPngPath)
        self.observedAt = try? c.decodeIfPresent(String.self, forKey: .observedAt)
        self.stale = (try? c.decodeIfPresent(Bool.self, forKey: .stale)) ?? false
        self.proofConfirmed = (try? c.decodeIfPresent(Bool.self, forKey: .proofConfirmed)) ?? false
        self.imageB64 = try? c.decodeIfPresent(String.self, forKey: .imageB64)
        self.appIconB64 = try? c.decodeIfPresent(String.self, forKey: .appIconB64)
        self.tintHex = try? c.decodeIfPresent(String.self, forKey: .tintHex)
        self.draft = try? c.decodeIfPresent(String.self, forKey: .draft)
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(id, forKey: .id)
        try c.encode(missionId, forKey: .missionId)
        try c.encode(appId, forKey: .appId)
        try c.encode(appKind, forKey: .appKind)
        try c.encode(appLabel, forKey: .appLabel)
        try c.encode(objectTitle, forKey: .objectTitle)
        try c.encodeIfPresent(resourceId, forKey: .resourceId)
        try c.encode(status, forKey: .status)
        try c.encode(executionMode, forKey: .executionMode)
        try c.encodeIfPresent(summary, forKey: .summary)
        try c.encodeIfPresent(previewLines, forKey: .previewLines)
        try c.encodeIfPresent(completedSteps, forKey: .completedSteps)
        try c.encodeIfPresent(pendingSteps, forKey: .pendingSteps)
        try c.encodeIfPresent(evidenceDigest, forKey: .evidenceDigest)
        try c.encodeIfPresent(artifactPath, forKey: .artifactPath)
        try c.encodeIfPresent(previewPngPath, forKey: .previewPngPath)
        try c.encodeIfPresent(artifactKind, forKey: .artifactKind)
        try c.encodeIfPresent(observedAt, forKey: .observedAt)
        try c.encode(stale, forKey: .stale)
        try c.encode(proofConfirmed, forKey: .proofConfirmed)
        try c.encodeIfPresent(imageB64, forKey: .imageB64)
    }

    public var isTrueParallel: Bool {
        let upper = executionMode.uppercased()
        return upper == "PARALLEL_DISTINCT" || upper == "TRUE_PARALLEL" || upper.contains("PARALL")
    }

    public var isExclusive: Bool {
        let upper = executionMode.uppercased()
        return upper == "EXCLUSIVE" || upper.contains("EXCLU")
    }

    public var isTemporalMux: Bool {
        let upper = executionMode.uppercased()
        return upper == "SERIALIZED_TEMPORAL_MUX" || upper == "TEMPORAL_MUX" || upper.contains("SERIAL") || upper.contains("MUX")
    }

    public var concurrencyBadgeLabel: String {
        if isTrueParallel { return "PARALLÈLE" }
        if isExclusive { return "EXCLUSIF" }
        if isTemporalMux { return "SÉRIALISÉ" }
        let upper = executionMode.uppercased()
        if upper == "QUEUED_PREPARED" || upper == "IDLE" || upper.isEmpty { return "SÉRIALISÉ" }
        return upper.replacingOccurrences(of: "_", with: " ")
    }

    public var shortDigest: String? {
        guard let digest = evidenceDigest?.trimmingCharacters(in: .whitespacesAndNewlines),
              !digest.isEmpty else { return nil }
        let cleaned = digest.replacingOccurrences(of: "sha256:", with: "")
        return "sha256:" + String(cleaned.prefix(12))
    }

    public var liveSummaryText: String {
        if let s = summary?.trimmingCharacters(in: .whitespacesAndNewlines), !s.isEmpty {
            return s
        }
        return currentStepText
    }

    public var currentStepText: String {
        if let firstPending = pendingSteps?.first(where: { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) {
            return firstPending
        }
        if let firstPreview = previewLines?.first(where: { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) {
            return firstPreview
        }
        if let lastCompleted = completedSteps?.last(where: { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) {
            return lastCompleted
        }
        return status
    }

    public var effectivePreviewPath: String? {
        if let png = previewPngPath?.trimmingCharacters(in: .whitespacesAndNewlines), !png.isEmpty {
            return png
        }
        if let art = artifactPath?.trimmingCharacters(in: .whitespacesAndNewlines),
           !art.isEmpty,
           (art.lowercased().hasSuffix(".png") || art.lowercased().hasSuffix(".jpg") || art.lowercased().hasSuffix(".jpeg") || art.lowercased().hasSuffix(".webp")) {
            return art
        }
        return nil
    }

    public func decodedPreviewImage() -> NSImage? {
        guard let raw = imageB64?.trimmingCharacters(in: .whitespacesAndNewlines),
              !raw.isEmpty else { return nil }
        let payload: String
        if let commaIdx = raw.firstIndex(of: ","), raw[..<commaIdx].contains("base64") {
            payload = String(raw[raw.index(after: commaIdx)...])
        } else {
            payload = raw
        }
        guard let data = Data(base64Encoded: payload, options: .ignoreUnknownCharacters) else {
            return nil
        }
        return NSImage(data: data)
    }
}

public struct ApplicationPresenceItem: Decodable, Identifiable, Equatable {
    public var id: String { appId }
    public let appId: String
    public let displayName: String
    public let kind: AppKind
    public let surfaceId: String?
    public let sessionStatus: String
    public let objectCount: Int
    public let lastObservedAt: String?
    public let verifiedDigest: String?

    enum CodingKeys: String, CodingKey {
        case appId = "app_id"
        case displayName = "display_name"
        case kind
        case surfaceId = "surface_id"
        case sessionStatus = "session_status"
        case objectCount = "object_count"
        case lastObservedAt = "last_observed_at"
        case verifiedDigest = "verified_digest"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let aid = (try? c.decode(String.self, forKey: .appId)) ?? UUID().uuidString
        self.appId = aid
        self.displayName = (try? c.decode(String.self, forKey: .displayName)) ?? aid
        self.kind = (try? c.decode(AppKind.self, forKey: .kind)) ?? AppKind.infer(from: aid)
        self.surfaceId = try? c.decodeIfPresent(String.self, forKey: .surfaceId)
        self.sessionStatus = (try? c.decode(String.self, forKey: .sessionStatus)) ?? "connected"
        self.objectCount = (try? c.decode(Int.self, forKey: .objectCount)) ?? 0
        self.lastObservedAt = try? c.decodeIfPresent(String.self, forKey: .lastObservedAt)
        self.verifiedDigest = try? c.decodeIfPresent(String.self, forKey: .verifiedDigest)
    }
}

public struct WorldMirrorChannelsTelemetry: Decodable, Equatable {
    public let activeChannels: Int
    public let totalAllocated: Int
    public let parallelDispatches: Int
    public let serializedDispatches: Int
    public let exclusiveDispatches: Int
    public let physicalCursorHijacks: Int

    enum CodingKeys: String, CodingKey {
        case activeChannels = "active_channels"
        case totalAllocated = "total_allocated"
        case parallelDispatches = "parallel_dispatches"
        case serializedDispatches = "serialized_dispatches"
        case exclusiveDispatches = "exclusive_dispatches"
        case physicalCursorHijacks = "physical_cursor_hijacks"
    }

    public init(
        activeChannels: Int = 0,
        totalAllocated: Int = 0,
        parallelDispatches: Int = 0,
        serializedDispatches: Int = 0,
        exclusiveDispatches: Int = 0,
        physicalCursorHijacks: Int = 0
    ) {
        self.activeChannels = activeChannels
        self.totalAllocated = totalAllocated
        self.parallelDispatches = parallelDispatches
        self.serializedDispatches = serializedDispatches
        self.exclusiveDispatches = exclusiveDispatches
        self.physicalCursorHijacks = physicalCursorHijacks
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.activeChannels = (try? c.decode(Int.self, forKey: .activeChannels)) ?? 0
        self.totalAllocated = (try? c.decode(Int.self, forKey: .totalAllocated)) ?? 0
        self.parallelDispatches = (try? c.decode(Int.self, forKey: .parallelDispatches)) ?? 0
        self.serializedDispatches = (try? c.decode(Int.self, forKey: .serializedDispatches)) ?? 0
        self.exclusiveDispatches = (try? c.decode(Int.self, forKey: .exclusiveDispatches)) ?? 0
        self.physicalCursorHijacks = (try? c.decode(Int.self, forKey: .physicalCursorHijacks)) ?? 0
    }
}

public struct WorldMirrorState: Decodable, Equatable {
    public let mode: OvalMode
    public let activePresences: [ApplicationPresenceItem]
    public let projections: [VisualProjectionCard]
    public let latestCreation: VisualProjectionCard?
    public let channels: WorldMirrorChannelsTelemetry?

    enum CodingKeys: String, CodingKey {
        case mode
        case activePresences = "active_presences"
        case projections
        case latestCreation = "latest_creation"
        case channels
    }

    public init(
        mode: OvalMode = .presence,
        activePresences: [ApplicationPresenceItem] = [],
        projections: [VisualProjectionCard] = [],
        latestCreation: VisualProjectionCard? = nil,
        channels: WorldMirrorChannelsTelemetry? = nil
    ) {
        self.mode = mode
        self.activePresences = activePresences
        self.projections = projections
        self.latestCreation = latestCreation
        self.channels = channels
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.mode = (try? c.decode(OvalMode.self, forKey: .mode)) ?? .presence
        self.activePresences = (try? c.decode([ApplicationPresenceItem].self, forKey: .activePresences)) ?? []
        self.projections = (try? c.decode([VisualProjectionCard].self, forKey: .projections)) ?? []
        self.latestCreation = try? c.decodeIfPresent(VisualProjectionCard.self, forKey: .latestCreation)
        self.channels = try? c.decodeIfPresent(WorldMirrorChannelsTelemetry.self, forKey: .channels)
    }
}

public struct PairedDeviceSummary: Decodable, Identifiable, Equatable {
    public var id: String { deviceId }
    public let deviceId: String
    public let deviceName: String
    public let platform: String
    public let revoked: Bool

    enum CodingKeys: String, CodingKey {
        case deviceId = "device_id"
        case deviceName = "device_name"
        case platform
        case revoked
    }

    public init(deviceId: String, deviceName: String, platform: String = "macos", revoked: Bool = false) {
        self.deviceId = deviceId
        self.deviceName = deviceName
        self.platform = platform
        self.revoked = revoked
    }

    public init(from decoder: Decoder) throws {
        if let single = try? decoder.singleValueContainer(),
           let str = try? single.decode(String.self)
        {
            self.deviceId = str
            self.deviceName = str
            self.platform = "device"
            self.revoked = false
            return
        }
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let did = (try? c.decode(String.self, forKey: .deviceId)) ?? UUID().uuidString
        self.deviceId = did
        self.deviceName = (try? c.decode(String.self, forKey: .deviceName)) ?? did
        self.platform = (try? c.decode(String.self, forKey: .platform)) ?? "device"
        self.revoked = (try? c.decode(Bool.self, forKey: .revoked)) ?? false
    }
}

public struct DaemonIdentityStatus: Decodable, Equatable {
    public let identityDid: String?
    public let rootFingerprint: String?
    public let pairedDevices: [PairedDeviceSummary]
    public let pairedDeviceCount: Int
    public let cloudAccountRequired: Bool

    enum CodingKeys: String, CodingKey {
        case identityDid = "identity_did"
        case rootFingerprint = "root_fingerprint"
        case pairedDevices = "paired_devices"
        case activeDeviceCount = "active_device_count"
        case cloudAccountRequired = "cloud_account_required"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.identityDid = try? c.decodeIfPresent(String.self, forKey: .identityDid)
        self.rootFingerprint = try? c.decodeIfPresent(String.self, forKey: .rootFingerprint)
        if let devices = try? c.decode([PairedDeviceSummary].self, forKey: .pairedDevices) {
            self.pairedDevices = devices
            self.pairedDeviceCount = devices.filter { !$0.revoked }.count
        } else if let intCount = try? c.decode(Int.self, forKey: .pairedDevices) {
            self.pairedDevices = []
            self.pairedDeviceCount = intCount
        } else {
            self.pairedDevices = []
            self.pairedDeviceCount = (try? c.decode(Int.self, forKey: .activeDeviceCount)) ?? 0
        }
        self.cloudAccountRequired = (try? c.decode(Bool.self, forKey: .cloudAccountRequired)) ?? false
    }

    public var shortIdentityLabel: String? {
        if let did = identityDid?.trimmingCharacters(in: .whitespacesAndNewlines), !did.isEmpty {
            return did.count > 22 ? String(did.prefix(20)) + "…" : did
        }
        if let fp = rootFingerprint?.trimmingCharacters(in: .whitespacesAndNewlines), !fp.isEmpty {
            return "id:" + String(fp.prefix(12))
        }
        return nil
    }
}

public struct DaemonVoiceTelemetry: Decodable, Equatable {
    public let sttProvider: String?
    public let ttsProvider: String?
    public let cloudRealtimeVoiceConnected: Bool
    public let isSpeaking: Bool
    public let isListening: Bool
    public let turnsRecorded: Int
    public let avgE2eMs: Double?
    public let bargeInCount: Int
    public let avgBargeInMs: Double?

    enum CodingKeys: String, CodingKey {
        case sttProvider = "stt_provider"
        case ttsProvider = "tts_provider"
        case cloudRealtimeVoiceConnected = "cloud_realtime_voice_connected"
        case isSpeaking = "is_speaking"
        case isListening = "is_listening"
        case turnsRecorded = "turns_recorded"
        case avgE2eMs = "avg_e2e_ms"
        case bargeInCount = "barge_in_count"
        case avgBargeInMs = "avg_barge_in_ms"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.sttProvider = try? c.decodeIfPresent(String.self, forKey: .sttProvider)
        self.ttsProvider = try? c.decodeIfPresent(String.self, forKey: .ttsProvider)
        self.cloudRealtimeVoiceConnected = (try? c.decode(Bool.self, forKey: .cloudRealtimeVoiceConnected)) ?? false
        self.isSpeaking = (try? c.decode(Bool.self, forKey: .isSpeaking)) ?? false
        self.isListening = (try? c.decode(Bool.self, forKey: .isListening)) ?? false
        self.turnsRecorded = (try? c.decode(Int.self, forKey: .turnsRecorded)) ?? 0
        self.avgE2eMs = try? c.decodeIfPresent(Double.self, forKey: .avgE2eMs)
        self.bargeInCount = (try? c.decode(Int.self, forKey: .bargeInCount)) ?? 0
        self.avgBargeInMs = try? c.decodeIfPresent(Double.self, forKey: .avgBargeInMs)
    }
}

public struct OvalUpdatePayload: Codable, Equatable {
    public let mode: OvalMode
    public let visible: Bool
    public let title: String
    public let subtitle: String?
    public let projections: [VisualProjectionCard]

    public static let emptyPresence = OvalUpdatePayload(
        mode: .presence,
        visible: false,
        title: tr("Presence"),
        subtitle: nil,
        projections: []
    )

    enum CodingKeys: String, CodingKey {
        case mode
        case visible
        case title
        case subtitle
        case projections
    }

    public init(
        mode: OvalMode,
        visible: Bool,
        title: String,
        subtitle: String? = nil,
        projections: [VisualProjectionCard] = []
    ) {
        self.mode = mode
        self.visible = visible
        self.title = title
        self.subtitle = subtitle
        self.projections = projections
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let decodedMode = (try? c.decode(OvalMode.self, forKey: .mode)) ?? .presence
        self.mode = decodedMode
        self.visible = (try? c.decode(Bool.self, forKey: .visible)) ?? decodedMode.isExpanded
        self.title = (try? c.decode(String.self, forKey: .title)) ?? decodedMode.frenchLabel
        self.subtitle = try? c.decodeIfPresent(String.self, forKey: .subtitle)
        self.projections = (try? c.decode([VisualProjectionCard].self, forKey: .projections)) ?? []
    }
}

public struct AvatarBehaviorPayload: Codable, Equatable {
    public let emotion: SlimeEmotion
    public let intensity: Double
    public let vocalTone: String?
    public let ovalMode: OvalMode?
    public let splitDroplets: Int?
    public let visible: Bool?
    public let anchor: String?
    public let reason: String?
    public let activity: String?

    public static let defaultCalm = AvatarBehaviorPayload(
        emotion: .calm,
        intensity: 0.45,
        vocalTone: "neutral_warm",
        ovalMode: .presence,
        splitDroplets: 0,
        visible: true,
        anchor: nil,
        reason: "idle"
    )

    enum CodingKeys: String, CodingKey {
        case emotion
        case intensity
        case vocalTone = "vocal_tone"
        case ovalMode = "oval_mode"
        case splitDroplets = "split_droplets"
        case visible
        case anchor
        case reason
        case activity
    }

    public init(
        emotion: SlimeEmotion,
        intensity: Double,
        vocalTone: String? = nil,
        ovalMode: OvalMode? = nil,
        splitDroplets: Int? = nil,
        visible: Bool? = nil,
        anchor: String? = nil,
        reason: String? = nil,
        activity: String? = nil
    ) {
        self.emotion = emotion
        self.intensity = min(max(intensity, 0.0), 1.0)
        self.vocalTone = vocalTone
        self.ovalMode = ovalMode
        self.splitDroplets = splitDroplets
        self.visible = visible
        self.anchor = anchor
        self.reason = reason
        self.activity = activity
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.emotion = (try? c.decode(SlimeEmotion.self, forKey: .emotion)) ?? .calm
        let rawIntensity = (try? c.decode(Double.self, forKey: .intensity)) ?? 0.5
        self.intensity = min(max(rawIntensity, 0.0), 1.0)
        self.vocalTone = try? c.decodeIfPresent(String.self, forKey: .vocalTone)
        self.ovalMode = try? c.decodeIfPresent(OvalMode.self, forKey: .ovalMode)
        self.splitDroplets = try? c.decodeIfPresent(Int.self, forKey: .splitDroplets)
        self.visible = try? c.decodeIfPresent(Bool.self, forKey: .visible)
        self.anchor = try? c.decodeIfPresent(String.self, forKey: .anchor)
        self.reason = try? c.decodeIfPresent(String.self, forKey: .reason)
        self.activity = try? c.decodeIfPresent(String.self, forKey: .activity)
    }
}

public enum AnyCodableValue: Decodable, Equatable {
    case string(String)
    case int(Int)
    case double(Double)
    case bool(Bool)
    case array([AnyCodableValue])
    case object([String: AnyCodableValue])
    case null

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let b = try? container.decode(Bool.self) {
            self = .bool(b)
        } else if let i = try? container.decode(Int.self) {
            self = .int(i)
        } else if let d = try? container.decode(Double.self) {
            self = .double(d)
        } else if let s = try? container.decode(String.self) {
            self = .string(s)
        } else if let arr = try? container.decode([AnyCodableValue].self) {
            self = .array(arr)
        } else if let dict = try? container.decode([String: AnyCodableValue].self) {
            self = .object(dict)
        } else {
            self = .null
        }
    }

    public var compactPreview: String {
        switch self {
        case .string(let s): return s
        case .int(let i): return String(i)
        case .double(let d): return String(format: "%.2f", d)
        case .bool(let b): return b ? "true" : "false"
        case .null: return "null"
        case .array(let arr):
            return "[" + arr.map(\.compactPreview).joined(separator: ", ") + "]"
        case .object(let dict):
            return dict.keys.sorted().map { k in
                "\(k): \(dict[k]?.compactPreview ?? "")"
            }.joined(separator: " · ")
        }
    }
}

public enum DaemonMessage: Equatable {
    case status(DaemonStatusPayload)
    case notification(DaemonNotification)
    case approvalPrompt(ApprovalPrompt)
    case bargeInAck(BargeInAck)
    case ovalUpdate(OvalUpdatePayload)
    case avatarBehavior(AvatarBehaviorPayload)
    case liveView(LiveViewPayload)
    case draw(DrawPayload)
    case ovalFrame(OvalFramePayload)
    case say(String)
    case ignored(String)
}

public struct RawDaemonEnvelope: Decodable {
    public let type: String
    public let data: RawPayload?

    public enum RawPayload {
        case status(DaemonStatusPayload)
        case notification(DaemonNotification)
        case approvalPrompt(ApprovalPrompt)
        case bargeInAck(BargeInAck)
        case ovalUpdate(OvalUpdatePayload)
        case avatarBehavior(AvatarBehaviorPayload)
        case liveView(LiveViewPayload)
        case draw(DrawPayload)
        case ovalFrame(OvalFramePayload)
        case say([String: String])
    }

    enum CodingKeys: String, CodingKey {
        case type
        case data
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let msgType = (try? container.decode(String.self, forKey: .type)) ?? "unknown"
        self.type = msgType

        switch msgType {
        case "status":
            let payload = try container.decode(DaemonStatusPayload.self, forKey: .data)
            self.data = .status(payload)
        case "notification":
            let payload = try container.decode(DaemonNotification.self, forKey: .data)
            self.data = .notification(payload)
        case "approval_prompt":
            let payload = try container.decode(ApprovalPrompt.self, forKey: .data)
            self.data = .approvalPrompt(payload)
        case "barge_in_ack":
            let payload = try container.decode(BargeInAck.self, forKey: .data)
            self.data = .bargeInAck(payload)
        case "oval_update":
            let payload = try container.decode(OvalUpdatePayload.self, forKey: .data)
            self.data = .ovalUpdate(payload)
        case "avatar_behavior":
            let payload = try container.decode(AvatarBehaviorPayload.self, forKey: .data)
            self.data = .avatarBehavior(payload)
        case "live_view":
            self.data = .liveView(try container.decode(LiveViewPayload.self, forKey: .data))
        case "draw":
            self.data = .draw(try container.decode(DrawPayload.self, forKey: .data))
        case "oval_frame":
            self.data = .ovalFrame(try container.decode(OvalFramePayload.self, forKey: .data))
        case "say":
            self.data = .say(try container.decode([String: String].self, forKey: .data))
        default:
            self.data = nil
        }
    }

    public func toMessage() -> DaemonMessage {
        guard let data else { return .ignored(type) }
        switch data {
        case .status(let p): return .status(p)
        case .notification(let n): return .notification(n)
        case .approvalPrompt(let a): return .approvalPrompt(a)
        case .bargeInAck(let b): return .bargeInAck(b)
        case .ovalUpdate(let o): return .ovalUpdate(o)
        case .avatarBehavior(let ab): return .avatarBehavior(ab)
        case .liveView(let v): return .liveView(v)
        case .draw(let d): return .draw(d)
        case .ovalFrame(let f): return .ovalFrame(f)
        case .say(let s): return .say(s["text"] ?? "")
        }
    }
}

public enum DaemonMessageDecoder {
    public static func decode(from data: Data) throws -> DaemonMessage {
        let envelope = try JSONDecoder().decode(RawDaemonEnvelope.self, from: data)
        return envelope.toMessage()
    }

    public static func decode(from text: String) throws -> DaemonMessage {
        guard let data = text.data(using: .utf8) else {
            throw DecodingError.dataCorrupted(
                DecodingError.Context(codingPath: [], debugDescription: "Invalid UTF-8 message")
            )
        }
        return try decode(from: data)
    }
}

public struct DaemonStatusPayload: Decodable, Equatable {
    public let engine: EngineStatus
    public let metrics: DaemonMetrics
    public let activeLanes: [ActiveLane]
    public let pendingApprovals: [ApprovalPrompt]
    public let results: [MissionResultItem]
    public let oval: OvalUpdatePayload?
    public let avatarBehavior: AvatarBehaviorPayload?
    public let worldMirror: WorldMirrorState?
    public let identity: DaemonIdentityStatus?
    public let voice: DaemonVoiceTelemetry?

    enum CodingKeys: String, CodingKey {
        case engine
        case metrics
        case resources
        case streaming
        case activeLanes = "active_lanes"
        case activeMissions = "active_missions"
        case pendingApprovals = "pending_approvals"
        case results
        case oval
        case avatarBehavior = "avatar_behavior"
        case worldMirror = "world_mirror"
        case identity
        case voice
    }

    private struct LegacyResources: Decodable {
        let totalTreeRssMb: Double?
        let totalRssMb: Double?
        let processRssMb: Double?

        enum CodingKeys: String, CodingKey {
            case totalTreeRssMb = "total_tree_rss_mb"
            case totalRssMb = "total_rss_mb"
            case processRssMb = "process_rss_mb"
        }
    }

    private struct LegacyStreaming: Decodable {
        let framesCaptured: Int?
        let damageRectsDetected: Int?

        enum CodingKeys: String, CodingKey {
            case framesCaptured = "frames_captured"
            case damageRectsDetected = "damage_rects_detected"
        }
    }

    public init(
        engine: EngineStatus,
        metrics: DaemonMetrics,
        activeLanes: [ActiveLane],
        pendingApprovals: [ApprovalPrompt],
        results: [MissionResultItem],
        oval: OvalUpdatePayload? = nil,
        avatarBehavior: AvatarBehaviorPayload? = nil,
        worldMirror: WorldMirrorState? = nil,
        identity: DaemonIdentityStatus? = nil,
        voice: DaemonVoiceTelemetry? = nil
    ) {
        self.engine = engine
        self.metrics = metrics
        self.activeLanes = activeLanes
        self.pendingApprovals = pendingApprovals
        self.results = results
        self.oval = oval
        self.avatarBehavior = avatarBehavior
        self.worldMirror = worldMirror
        self.identity = identity
        self.voice = voice
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let decodedLanes =
            (try? c.decode([ActiveLane].self, forKey: .activeLanes))
            ?? (try? c.decode([ActiveLane].self, forKey: .activeMissions))
            ?? []
        let decodedApprovals = (try? c.decode([ApprovalPrompt].self, forKey: .pendingApprovals)) ?? []
        let decodedResults = (try? c.decode([MissionResultItem].self, forKey: .results)) ?? []
        var decodedEngine = (try? c.decode(EngineStatus.self, forKey: .engine)) ?? EngineStatus.defaultIdle
        var decodedMetrics = (try? c.decode(DaemonMetrics.self, forKey: .metrics)) ?? DaemonMetrics()
        let decodedOval = try? c.decodeIfPresent(OvalUpdatePayload.self, forKey: .oval)
        let decodedBehavior = try? c.decodeIfPresent(AvatarBehaviorPayload.self, forKey: .avatarBehavior)
        let decodedWorldMirror = try? c.decodeIfPresent(WorldMirrorState.self, forKey: .worldMirror)
        let decodedIdentity = try? c.decodeIfPresent(DaemonIdentityStatus.self, forKey: .identity)
        let decodedVoice = try? c.decodeIfPresent(DaemonVoiceTelemetry.self, forKey: .voice)

        if decodedMetrics.ramMb == nil, let res = try? c.decode(LegacyResources.self, forKey: .resources) {
            decodedMetrics.ramMb = res.totalTreeRssMb ?? res.totalRssMb ?? res.processRssMb
        }
        if let streaming = try? c.decode(LegacyStreaming.self, forKey: .streaming) {
            if decodedMetrics.screencastFrames == nil {
                decodedMetrics.screencastFrames = streaming.framesCaptured
            }
            if decodedMetrics.screencastDamageRects == nil {
                decodedMetrics.screencastDamageRects = streaming.damageRectsDetected
            }
        }
        if decodedEngine.activeMissions == 0 && !decodedLanes.isEmpty {
            decodedEngine.activeMissions = decodedLanes.count
        } else if decodedEngine.activeMissions == 0, let mCount = decodedMetrics.activeMissions {
            decodedEngine.activeMissions = mCount
        }

        self.engine = decodedEngine
        self.metrics = decodedMetrics
        self.activeLanes = decodedLanes
        self.pendingApprovals = decodedApprovals
        self.results = decodedResults
        self.oval = decodedOval
        self.avatarBehavior = decodedBehavior
        self.worldMirror = decodedWorldMirror
        self.identity = decodedIdentity
        self.voice = decodedVoice
    }
}

public struct EngineStatus: Decodable, Equatable {
    public var state: String
    public var safeMode: Bool
    public var dryRun: Bool
    public var backend: String
    public var plannerMode: String?
    public var emergencyStopped: Bool
    public var activeMissions: Int

    public static let defaultIdle = EngineStatus(
        state: "IDLE",
        safeMode: true,
        dryRun: false,
        backend: "chromium_headless",
        plannerMode: nil,
        emergencyStopped: false,
        activeMissions: 0
    )

    enum CodingKeys: String, CodingKey {
        case state
        case safeMode = "safe_mode"
        case dryRun = "dry_run"
        case backend
        case surfaceBackend = "surface_backend"
        case plannerMode = "planner_mode"
        case emergencyStopped = "emergency_stopped"
        case emergencyStop = "emergency_stop"
        case activeMissions = "active_missions"
    }

    public init(
        state: String,
        safeMode: Bool,
        dryRun: Bool,
        backend: String,
        plannerMode: String?,
        emergencyStopped: Bool,
        activeMissions: Int
    ) {
        self.state = state
        self.safeMode = safeMode
        self.dryRun = dryRun
        self.backend = backend
        self.plannerMode = plannerMode
        self.emergencyStopped = emergencyStopped
        self.activeMissions = activeMissions
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.state = (try? c.decode(String.self, forKey: .state)) ?? "IDLE"
        self.safeMode = (try? c.decode(Bool.self, forKey: .safeMode)) ?? true
        self.dryRun = (try? c.decode(Bool.self, forKey: .dryRun)) ?? false
        self.backend =
            (try? c.decode(String.self, forKey: .backend))
            ?? (try? c.decode(String.self, forKey: .surfaceBackend))
            ?? "chromium_headless"
        self.plannerMode = try? c.decodeIfPresent(String.self, forKey: .plannerMode)
        self.emergencyStopped =
            (try? c.decode(Bool.self, forKey: .emergencyStopped))
            ?? (try? c.decode(Bool.self, forKey: .emergencyStop))
            ?? false
        self.activeMissions = (try? c.decode(Int.self, forKey: .activeMissions)) ?? 0
    }

    public var formattedBackendName: String {
        let lower = backend.lowercased()
        if lower.contains("chromium") || lower.contains("playwright") || lower.contains("cdp") {
            return "Chromium Headless"
        }
        if lower.contains("http") || lower.contains("dom") {
            return "HTTP DOM Headless"
        }
        return backend
            .replacingOccurrences(of: "_", with: " ")
            .capitalized
    }
}

public struct DaemonMetrics: Decodable, Equatable {
    public var ramMb: Double?
    public var screencastFrames: Int?
    public var screencastDamageRects: Int?
    public var activeMissions: Int?

    enum CodingKeys: String, CodingKey {
        case ramMb = "ram_mb"
        case screencastFrames = "screencast_frames"
        case screencastDamageRects = "screencast_damage_rects"
        case activeMissions = "active_missions"
    }

    public init(
        ramMb: Double? = nil,
        screencastFrames: Int? = nil,
        screencastDamageRects: Int? = nil,
        activeMissions: Int? = nil
    ) {
        self.ramMb = ramMb
        self.screencastFrames = screencastFrames
        self.screencastDamageRects = screencastDamageRects
        self.activeMissions = activeMissions
    }
}

public struct ActiveLane: Decodable, Identifiable, Equatable {
    public var id: String { missionId }
    public let missionId: String
    public let laneId: String?
    public let objective: String
    public let state: String
    public let targetResource: String?
    public let surfaceId: String?
    public let priority: Int?
    public let dryRun: Bool?
    public let reason: String?

    enum CodingKeys: String, CodingKey {
        case missionId = "mission_id"
        case laneId = "lane_id"
        case objective
        case state
        case targetResource = "target_resource"
        case surfaceId = "surface_id"
        case priority
        case dryRun = "dry_run"
        case reason
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let mid = (try? c.decode(String.self, forKey: .missionId)) ?? UUID().uuidString
        self.missionId = mid
        self.laneId = try? c.decodeIfPresent(String.self, forKey: .laneId)
        self.objective = (try? c.decode(String.self, forKey: .objective)) ?? mid
        self.state = (try? c.decode(String.self, forKey: .state)) ?? "EXECUTING"
        self.targetResource = try? c.decodeIfPresent(String.self, forKey: .targetResource)
        self.surfaceId = try? c.decodeIfPresent(String.self, forKey: .surfaceId)
        self.priority = try? c.decodeIfPresent(Int.self, forKey: .priority)
        self.dryRun = try? c.decodeIfPresent(Bool.self, forKey: .dryRun)
        self.reason = try? c.decodeIfPresent(String.self, forKey: .reason)
    }
}

public struct MissionResultItem: Decodable, Identifiable, Equatable {
    public var id: String { missionId }
    public let missionId: String
    public let status: String
    public let objective: String?
    public let reason: String?
    public let evidenceDigest: String?
    public let targetResource: String?
    public let uncertainOps: [String]

    enum CodingKeys: String, CodingKey {
        case missionId = "mission_id"
        case status
        case objective
        case reason
        case evidenceDigest = "evidence_digest"
        case targetResource = "target_resource"
        case uncertainOps = "uncertain_ops"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.missionId = (try? c.decode(String.self, forKey: .missionId)) ?? UUID().uuidString
        self.status = (try? c.decode(String.self, forKey: .status)) ?? "UNKNOWN"
        self.objective = try? c.decodeIfPresent(String.self, forKey: .objective)
        self.reason = try? c.decodeIfPresent(String.self, forKey: .reason)
        self.evidenceDigest = try? c.decodeIfPresent(String.self, forKey: .evidenceDigest)
        self.targetResource = try? c.decodeIfPresent(String.self, forKey: .targetResource)
        self.uncertainOps = (try? c.decode([String].self, forKey: .uncertainOps)) ?? []
    }
}

public struct DaemonNotification: Decodable, Identifiable, Equatable {
    public let id: String
    public let level: String
    public let title: String
    public let body: String
    public let speak: String?
    public let missionId: String?
    public let status: String?
    public let evidenceDigest: String?
    public let timestamp: String?

    enum CodingKeys: String, CodingKey {
        case id
        case level
        case title
        case body
        case speak
        case missionId = "mission_id"
        case status
        case evidenceDigest = "evidence_digest"
        case timestamp
    }

    public init(
        id: String = UUID().uuidString,
        level: String,
        title: String,
        body: String,
        speak: String? = nil,
        missionId: String? = nil,
        status: String? = nil,
        evidenceDigest: String? = nil,
        timestamp: String? = nil
    ) {
        self.id = id
        self.level = level
        self.title = title
        self.body = body
        self.speak = speak
        self.missionId = missionId
        self.status = status
        self.evidenceDigest = evidenceDigest
        self.timestamp = timestamp
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.id = (try? c.decode(String.self, forKey: .id)) ?? UUID().uuidString
        self.level = (try? c.decode(String.self, forKey: .level)) ?? "info"
        self.title = (try? c.decode(String.self, forKey: .title)) ?? "SSME"
        self.body = (try? c.decode(String.self, forKey: .body)) ?? ""
        self.speak = try? c.decodeIfPresent(String.self, forKey: .speak)
        self.missionId = try? c.decodeIfPresent(String.self, forKey: .missionId)
        self.status = try? c.decodeIfPresent(String.self, forKey: .status)
        self.evidenceDigest = try? c.decodeIfPresent(String.self, forKey: .evidenceDigest)
        self.timestamp = try? c.decodeIfPresent(String.self, forKey: .timestamp)
    }

    public var shortDigest: String? {
        guard let digest = evidenceDigest?.trimmingCharacters(in: .whitespacesAndNewlines),
              !digest.isEmpty else { return nil }
        let cleaned = digest.replacingOccurrences(of: "sha256:", with: "")
        return "sha256:" + String(cleaned.prefix(10))
    }

    public var isAutoDismissable: Bool {
        !["WAITING_USER", "SIGN_IN", "RIGHT_HANDS", "RIGHT_EYES"].contains((status ?? "").uppercased())
    }
}

public struct ApprovalPrompt: Decodable, Identifiable, Equatable {
    public var id: String { approvalId ?? "\(missionId):\(opKind)" }
    public let missionId: String
    public let approvalId: String?
    public let objective: String
    public let opKind: String
    public let targetResource: String
    public let payloadPreview: String?
    public let speak: String?

    enum CodingKeys: String, CodingKey {
        case missionId = "mission_id"
        case approvalId = "approval_id"
        case objective
        case opKind = "op_kind"
        case targetResource = "target_resource"
        case payloadPreview = "payload_preview"
        case payload
        case speak
    }

    public init(
        missionId: String,
        approvalId: String? = nil,
        objective: String,
        opKind: String,
        targetResource: String,
        payloadPreview: String? = nil,
        speak: String? = nil
    ) {
        self.missionId = missionId
        self.approvalId = approvalId
        self.objective = objective
        self.opKind = opKind
        self.targetResource = targetResource
        self.payloadPreview = payloadPreview
        self.speak = speak
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.missionId = (try? c.decode(String.self, forKey: .missionId)) ?? UUID().uuidString
        self.approvalId = try? c.decodeIfPresent(String.self, forKey: .approvalId)
        self.objective = (try? c.decode(String.self, forKey: .objective)) ?? tr("Sensitive action")
        self.opKind = (try? c.decode(String.self, forKey: .opKind)) ?? "execute"
        self.targetResource = (try? c.decode(String.self, forKey: .targetResource)) ?? "surface"
        self.speak = try? c.decodeIfPresent(String.self, forKey: .speak)

        if let explicitPreview = try? c.decodeIfPresent(String.self, forKey: .payloadPreview),
           !explicitPreview.isEmpty {
            self.payloadPreview = explicitPreview
        } else if let rawPayload = try? c.decodeIfPresent(AnyCodableValue.self, forKey: .payload) {
            let preview = rawPayload.compactPreview
            self.payloadPreview = preview.isEmpty ? nil : preview
        } else {
            self.payloadPreview = nil
        }
    }
}

public extension ApprovalPrompt {
    var opLabel: String {
        let labels = [
            "send": tr("Send"), "publish": tr("Publish"), "pay": tr("Pay"), "delete": tr("Delete"),
            "account": tr("Account"), "legal": tr("Terms"), "submit": tr("Confirm"), "share": tr("Share")
        ]
        return labels[opKind] ?? opKind
    }
}

public struct OvalFramePayload: Decodable, Equatable {
    public let missionId: String
    public let imageB64: String

    enum CodingKeys: String, CodingKey {
        case missionId = "mission_id"
        case imageB64 = "image_b64"
    }
}

public struct BargeInAck: Decodable, Equatable {
    public let latencyMs: Double?
    public let interruptedMissionIds: [String]?

    enum CodingKeys: String, CodingKey {
        case latencyMs = "latency_ms"
        case interruptedMissionIds = "interrupted_mission_ids"
    }

    public init(latencyMs: Double? = nil, interruptedMissionIds: [String]? = nil) {
        self.latencyMs = latencyMs
        self.interruptedMissionIds = interruptedMissionIds
    }
}
