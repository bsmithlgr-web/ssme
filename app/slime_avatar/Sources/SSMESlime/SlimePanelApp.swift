import AppKit
import Combine
import SwiftUI

public final class FloatingSlimePanel: NSPanel {
    public var allowsKeyFocus: Bool = false

    public override var canBecomeKey: Bool {
        allowsKeyFocus
    }

    public override var canBecomeMain: Bool {
        false
    }

    public init(contentRect: NSRect) {
        super.init(
            contentRect: contentRect,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        self.level = .floating
        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.isFloatingPanel = true
        self.hidesOnDeactivate = false
        self.becomesKeyOnlyIfNeeded = true
        self.isMovable = false
        self.isMovableByWindowBackground = false
        self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        self.animationBehavior = .none
    }
}

@MainActor
public final class SlimePanelAppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let state: SlimeStateModel
    private let daemonClient: DaemonClient
    private let voiceController: VoiceController

    private var avatarPanel: FloatingSlimePanel!
    private var ovalPanel: FloatingSlimePanel!
    private var ovalHostingView: NSHostingView<GlassStageView>!
    private var hideStageTask: Task<Void, Never>?

    private lazy var liveView = LiveViewPanelController()
    private lazy var drawing = ScreenDrawingController()

    private var statusItem: NSStatusItem!
    private var menuStatusHeaderItem: NSMenuItem!
    private var menuInspectItem: NSMenuItem!
    private var menuDiscretionItem: NSMenuItem!
    private var menuToggleAvatarItem: NSMenuItem!
    private var menuDryRunItem: NSMenuItem!
    private var menuEmergencyItem: NSMenuItem!

    private var previousFrontmostApp: NSRunningApplication?
    private var hideAvatarTask: Task<Void, Never>?
    private var cancellables: Set<AnyCancellable> = []

    public init(daemonURLString: String) {
        self.state = SlimeStateModel(daemonURLString: daemonURLString)
        self.daemonClient = DaemonClient(baseURLString: daemonURLString, stateModel: state)
        self.voiceController = VoiceController(stateModel: state)
        super.init()
    }

    public func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)

        wireCallbacks()
        setupFloatingPanels()
        setupMenuBarItem()
        observeStateChanges()

        daemonClient.start()
        daemonClient.sweepTheMirror()
        letItLive()
        if let folder = ProcessInfo.processInfo.environment["SSME_REHEARSE"], !folder.isEmpty { liveView.rehearse(into: folder) }
        if let list = ProcessInfo.processInfo.environment["SSME_ORDERS"], !list.isEmpty { daemonClient.rehearse(orders: URL(fileURLWithPath: list)) }
    }

    public func applicationDidResignActive(_ notification: Notification) {
        ovalPanel?.allowsKeyFocus = false
        previousFrontmostApp = nil
    }

    public func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if rested { return .terminateNow }
        leave()
        return .terminateCancel
    }

    private var rested = false

    private func leave() {
        Task { @MainActor in
            let rest = Task { @MainActor in await self.daemonClient.restHands() }
            let limit = Task { @MainActor in
                try? await Task.sleep(nanoseconds: 9_000_000_000)
                self.daemonClient.putHandsDown()
                exit(0)
            }
            await rest.value
            limit.cancel()
            self.rested = true
            RunLoop.main.perform { MainActor.assumeIsolated { NSApp.terminate(nil) } }
        }
    }

    public func applicationWillTerminate(_ notification: Notification) {
        hideAvatarTask?.cancel()
        voiceController.stopListening(submitIfAvailable: false)
        voiceController.stopSpeakingImmediately(triggerBargeIn: false)
        daemonClient.putHandsDown()
        daemonClient.stop()
    }

    private func wireCallbacks() {
        daemonClient.onLiveView = { [weak self] payload in
            self?.liveView.apply(payload)
        }
        daemonClient.onDraw = { [weak self] payload in
            self?.drawing.apply(payload)
        }
        liveView.onHide = { [weak self] in
            guard let self else { return }
            Task { @MainActor in await self.daemonClient.hideLiveView() }
        }
        liveView.onTakeOver = { [weak self] missionId in
            guard let self else { return }
            Task { @MainActor in await self.daemonClient.act("take-over", on: missionId) }
        }
        liveView.onGiveBack = { [weak self] missionId in
            guard let self else { return }
            Task { @MainActor in await self.daemonClient.act("give-back", on: missionId) }
        }
        liveView.onGuest = { [weak self] order in self?.daemonClient.touchTheGuest(order) }
        liveView.onBrowser = { url in NSWorkspace.shared.open(url) }
        daemonClient.whenShown { [weak self] what in
            guard let self else { return }
            switch what {
            case .paper(let url): self.liveView.present(paper: url)
            case .guest(let name, let icon, let shape): self.liveView.present(.guest(name), name: name, icon: icon, out: tr("Take it to my screen"), shape: shape)
            }
        }
        liveView.onInput = { [weak self] missionId, event in
            self?.daemonClient.sendInput(missionId: missionId, event: event)
        }

        voiceController.speaker.cloud = { [weak self] text in self?.daemonClient.speech(text) }
        voiceController.isWorking = { [weak self] in
            self?.state.activeLanes.contains { !["PAUSED", "WAITING_USER"].contains($0.state.uppercased()) } ?? false
        }
        voiceController.openCloudEar = { [weak self] in await self?.daemonClient.hearing() }
        state.onSpeakRequested = { [weak self] text in
            self?.voiceController.speak(text)
        }

        state.onOverlayStateChanged = { [weak self] in
            self?.refreshCoordinatedWindows(animated: true)
        }

        state.onAnchorRequested = { [weak self] anchor in
            self?.glideAvatar(toAnchorString: anchor)
        }

        state.onVisibilityCommanded = { [weak self] visible in
            self?.applyAvatarVisibilityTransition(visible: visible, notifyDaemon: false)
        }

        state.onPeekImageRequested = { [weak self] in
            self?.fetchAndStorePeekImage()
        }

        state.onCreationPreviewRequested = { [weak self] path in
            self?.fetchAndStoreCreationPreview(path: path)
        }

        voiceController.onFinalTranscript = { [weak self] transcript in
            guard let self else { return }
            if self.moveAside(transcript) || self.dressUp(transcript) || self.mirrorWanted(transcript) { return }
            self.handleLocalOvalVoiceShortcutIfMatched(transcript)
            Task { @MainActor in
                await self.daemonClient.submitIntent(text: transcript, source: "voice")
            }
        }

        voiceController.onBargeIn = { [weak self] transcript in
            self?.daemonClient.triggerBargeIn(transcript: transcript)
        }

        voiceController.onVoiceUnavailableFallback = { [weak self] _ in
            guard let self else { return }
            self.state.isWhisperOpen = true
            self.refreshCoordinatedWindows(animated: false)
        }
    }

    private func handleLocalOvalVoiceShortcutIfMatched(_ text: String) {
        let lower = text.lowercased()
        if lower.contains("mode discrétion") || lower.contains("mode discretion") || lower == "discrétion" {
            daemonClient.requestDiscretion()
        }
    }

    private func observeStateChanges() {
        state.objectWillChange
            .debounce(for: .milliseconds(30), scheduler: RunLoop.main)
            .sink { [weak self] _ in
                self?.state.refreshMoment()
                self?.refreshCoordinatedWindows(animated: true)
                self?.refreshMenuBarState()
            }
            .store(in: &cancellables)
    }

    private func setupFloatingPanels() {
        let size = AnimeSlimeView.canvasSize
        let screenFrame = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1440, height: 900)

        let initialOrigin = originForAnchor(.bottomRight, in: screenFrame, panelSize: size)
        let avatarRect = NSRect(origin: initialOrigin, size: NSSize(width: size, height: size))

        avatarPanel = FloatingSlimePanel(contentRect: avatarRect)
        avatarPanel.allowsKeyFocus = false

        let slimeView = AnimeSlimeView(
            state: state,
            onSlimeTap: { [weak self] in
                self?.handleSlimeTap()
            },
            onBadgeTap: { [weak self] in
                self?.toggleMissionsPopover()
            },
            onDragChanged: { [weak self] delta in
                self?.moveAvatar(by: delta)
            },
            onDragEnded: { [weak self] in
                self?.state.hasUserDraggedAvatar = true
                self?.life?.halt()
                self?.home = nil
                self?.home = nil
                self?.clampAvatarToVisibleScreen()
                self?.repositionCoordinatedPanels(animated: false)
            }
        )
        let avatarHosting = NSHostingView(rootView: slimeView)
        avatarHosting.wantsLayer = true
        avatarHosting.layer?.backgroundColor = NSColor.clear.cgColor
        avatarPanel.contentView = avatarHosting
        avatarPanel.orderFrontRegardless()

        ovalPanel = FloatingSlimePanel(contentRect: NSRect(origin: initialOrigin, size: Self.stageSize))
        ovalPanel.allowsKeyFocus = false
        var actions = GlassActions()
        actions.approve = { [weak self] approval in
            guard let self else { return }
            Task { await self.daemonClient.approveMission(missionId: approval.missionId, opKind: approval.opKind, approvalId: approval.approvalId) }
        }
        actions.reject = { [weak self] approval in
            guard let self else { return }
            Task { await self.daemonClient.rejectMission(missionId: approval.missionId, opKind: approval.opKind, approvalId: approval.approvalId) }
        }
        actions.cancel = { [weak self] id in
            guard let self else { return }
            Task { await self.daemonClient.cancelMission(missionId: id) }
        }
        actions.recheck = { [weak self] id in
            guard let self else { return }
            Task { await self.daemonClient.reconcileMission(missionId: id) }
        }
        actions.showLive = { [weak self] id in
            guard let self else { return }
            Task { await self.daemonClient.act("show", on: id) }
        }
        actions.reveal = { [weak self] path in
            self?.liveView.present(paper: URL(fileURLWithPath: path))
        }
        actions.submit = { [weak self] text in
            guard let self else { return }
            if self.moveAside(text) || self.dressUp(text) || self.mirrorWanted(text) { return }
            self.handleLocalOvalVoiceShortcutIfMatched(text)
            self.voiceController.stopSpeakingImmediately(triggerBargeIn: true, transcript: text)
            Task { await self.daemonClient.submitIntent(text: text, source: "text") }
        }
        actions.openRight = { [weak self] right in
            guard let self else { return }
            Task { await self.daemonClient.openRight(right) }
        }
        actions.chooseLanguage = { [weak self] code in
            guard let self else { return }
            Task { @MainActor in
                await self.daemonClient.choose(language: code)
                self.setupMenuBarItem()
            }
        }
        state.needsLanguage = !Tongue.chosen
        signal(SIGTERM, SIG_IGN)
        let asked = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        asked.setEventHandler { [weak self] in MainActor.assumeIsolated { self?.leave() } }
        asked.resume()
        leaving = asked
        actions.listen = { [weak self] in
            self?.voiceController.startListening()
        }
        actions.close = { [weak self] in
            guard let self else { return }
            self.voiceController.endConversation()
            self.state.isWhisperOpen = false
            self.yieldOverlayKeyFocus()
        }
        actions.wantKeyboard = { [weak self] in
            self?.activateOverlayKeyFocusIfNeeded()
        }
        actions.openDetails = { [weak self] open in
            guard let self else { return }
            self.state.isOvalOpen = open
            self.state.isMissionsPopoverOpen = false
            self.daemonClient.sendWebSocketJSON(["type": "oval_open", "open": open])
        }
        ovalHostingView = NSHostingView(rootView: GlassStageView(state: state, actions: actions))
        ovalHostingView.sizingOptions = []
        ovalPanel.contentView = ovalHostingView
        ovalPanel.orderOut(nil)
    }

    private static let stageSize = NSSize(width: 440, height: 660)

    private func handleSlimeTap() {
        if state.isListening {
            voiceController.stopListening(submitIfAvailable: true)
        } else if state.isWhisperOpen {
            state.isWhisperOpen = false
            yieldOverlayKeyFocus()
        } else {
            voiceController.startListening()
        }
        refreshCoordinatedWindows(animated: true)
    }

    private func toggleMissionsPopover() {
        state.isMissionsPopoverOpen.toggle()
        refreshCoordinatedWindows(animated: true)
    }

    private func toggleEmergencyStop() {
        let shouldResume = state.engine.emergencyStopped
        Task { @MainActor in
            if shouldResume {
                await self.daemonClient.resume()
            } else {
                self.voiceController.stopSpeakingImmediately(triggerBargeIn: false)
                await self.daemonClient.emergencyStop()
            }
        }
    }

    private func fetchAndStorePeekImage() {
        guard !state.isFetchingPeek else { return }
        state.isFetchingPeek = true
        Task { [weak self] in
            guard let self else { return }
            let img = await self.daemonClient.fetchPeekImage()
            self.state.isFetchingPeek = false
            if let img {
                self.state.peekImage = img
                self.refreshCoordinatedWindows(animated: true)
            }
        }
    }

    private func fetchAndStoreCreationPreview(path: String) {
        let trimmed = path.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !state.isFetchingCreationPreview else { return }
        state.isFetchingCreationPreview = true
        Task { [weak self] in
            guard let self else { return }
            let img = await self.daemonClient.fetchArtifactPreview(path: trimmed)
            self.state.isFetchingCreationPreview = false
            if let img {
                self.state.creationPreviewImage = img
                self.state.creationPreviewLoadedPath = trimmed
                self.refreshCoordinatedWindows(animated: true)
            }
        }
    }

    private func applyAvatarVisibilityTransition(visible: Bool, notifyDaemon: Bool) {
        hideAvatarTask?.cancel()
        hideAvatarTask = nil
        life?.halt()
        state.isAvatarVisible = visible
        state.isAvatarHidden = !visible

        if notifyDaemon {
            daemonClient.notifyAvatarVisibility(visible: visible)
        }

        let home = restingPlace ?? avatarPanel.frame
        if visible {
            state.isAvatarPopShown = true
            avatarPanel.setFrame(outside(home), display: true)
            avatarPanel.orderFrontRegardless()
            travel(to: home, seconds: 0.62) { [weak self] in
                guard let self, self.state.isAvatarVisible else { return }
                self.restingPlace = nil
                self.state.triggerBounce()
                self.refreshCoordinatedWindows(animated: true)
            }
        } else {
            yieldOverlayKeyFocus()
            ovalPanel.orderOut(nil)
            restingPlace = home
            travel(to: outside(home), seconds: 0.42) { [weak self] in
                guard let self, !self.state.isAvatarVisible else { return }
                self.state.isAvatarPopShown = false
                self.avatarPanel.orderOut(nil)
                self.avatarPanel.setFrame(home, display: false)
            }
        }

        refreshMenuBarState()
    }

    private func originForAnchor(_ anchor: AvatarAnchor, in visible: NSRect, panelSize: CGFloat) -> NSPoint {
        let marginX: CGFloat = 24
        let marginY: CGFloat = 28
        switch anchor {
        case .bottomRight:
            return NSPoint(x: visible.maxX - panelSize - marginX, y: visible.minY + marginY + (MirrorScreen.livelyCorners.contains("br") ? 130 : 0))
        case .bottomLeft:
            return NSPoint(x: visible.minX + marginX, y: visible.minY + marginY)
        case .topRight:
            return NSPoint(x: visible.maxX - panelSize - marginX, y: visible.maxY - panelSize - marginY)
        case .centerRight:
            return NSPoint(x: visible.maxX - panelSize - marginX, y: visible.midY - panelSize * 0.5)
        }
    }

    private var restingPlace: NSRect?
    private var home: NSRect?
    private var life: SlimeLife?

    private func letItLive() {
        let life = SlimeLife(state: state, body: SlimeLife.Body(
            here: { [weak self] in self?.avatarPanel.frame ?? .zero },
            put: { [weak self] in self?.avatarPanel.setFrameOrigin($0) },
            world: { [weak self] in self?.surroundings() },
            busy: { [weak self] in self?.state.isBusyWithWork ?? false },
            alone: { CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: CGEventType(rawValue: ~0) ?? .mouseMoved) },
            allowed: { [weak self] in self?.mayRoam ?? false },
            settled: { [weak self] in self?.repositionCoordinatedPanels(animated: true) }
        ))
        life.begin()
        self.life = life
    }

    private var mayRoam: Bool {
        guard avatarPanel != nil, state.isAvatarVisible, restingPlace == nil, !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion else { return false }
        guard !state.isSlimeHovered, !state.isWhisperOpen, !state.isListening, !state.isSpeaking, !ovalPanel.isVisible, NSEvent.pressedMouseButtons == 0 else { return false }
        guard ![.approval, .needsYou, .frozen, .protecting].contains(state.moment) else { return false }
        if (CGSessionCopyCurrentDictionary() as? [String: Any])?["CGSSessionScreenIsLocked"] as? Bool == true || CGDisplayIsAsleep(CGMainDisplayID()) != 0 { return false }
        if CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown) < 2 { return false }
        guard let screen = homeScreen, screen.visibleFrame.maxY < screen.frame.maxY - 1 else { return false }
        return true
    }

    private var homeScreen: NSScreen? {
        let centre = NSPoint(x: avatarPanel.frame.midX, y: avatarPanel.frame.midY)
        return NSScreen.screens.first { $0.frame.contains(centre) } ?? NSScreen.screens.first
    }

    private func surroundings() -> SlimeWorld? {
        guard avatarPanel != nil, let free = homeScreen?.visibleFrame else { return nil }
        let corners = MirrorScreen.livelyCorners
        if home == nil || !state.hasUserDraggedAvatar { home = state.hasUserDraggedAvatar ? avatarPanel.frame : NSRect(x: free.midX - avatarPanel.frame.width / 2, y: free.minY, width: avatarPanel.frame.width, height: avatarPanel.frame.height) }
        return SlimeWorld(
            free: free, here: avatarPanel.frame, home: home ?? avatarPanel.frame, mouse: NSEvent.mouseLocation,
            chosenPlace: state.hasUserDraggedAvatar, livelyRight: corners.contains("br"), livelyLeft: corners.contains("bl")
        )
    }

    private func room(of frame: NSRect) -> NSRect {
        let centre = NSPoint(x: frame.midX, y: frame.midY)
        return (NSScreen.screens.first { $0.frame.contains(centre) } ?? NSScreen.screens.first)?.frame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
    }

    private func outside(_ home: NSRect) -> NSRect {
        let screen = room(of: home)
        return NSRect(x: home.midX > screen.midX ? screen.maxX - 6 : screen.minX - home.width + 6, y: home.minY, width: home.width, height: home.height)
    }

    private func travel(to frame: NSRect, seconds: Double, then: @escaping () -> Void) {
        let quick = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        NSAnimationContext.runAnimationGroup { context in
            context.duration = quick ? 0.01 : seconds
            context.timingFunction = CAMediaTimingFunction(controlPoints: 0.22, 0.9, 0.3, 1.0)
            avatarPanel.animator().setFrame(frame, display: true)
        } completionHandler: { MainActor.assumeIsolated { then() } }
    }

    func dressUp(_ said: String) -> Bool {
        switch Costume.wish(in: said) {
        case .change?: state.changeClothes()
        case .wear(let one)?: state.changeClothes(to: one)
        case .bare?: state.changeClothes(to: Costume.none)
        case nil: return false
        }
        return true
    }

    func mirrorWanted(_ said: String) -> Bool {
        guard let wish = MirrorWish.read(said) else { return false }
        if wish != .hide, !liveView.isShown { liveView.toggleDesk() }
        switch wish {
        case .show: break
        case .full: liveView.grow(true)
        case .small: liveView.grow(false)
        case .hide: if liveView.isShown { liveView.toggleDesk() }
        }
        return true
    }

    func moveAside(_ said: String) -> Bool {
        let words = " " + said.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).replacingOccurrences(of: "[^a-z]+", with: " ", options: .regularExpression) + " "
        let goes = [" va ", " vas ", " mets toi ", " deplace toi ", " pousse toi ", " bouge ", " move ", " go to the ", " step ", " muevete ", " ve a la ", " mova ", " va para "]
        guard words.split(separator: " ").count < 9, goes.contains(where: words.contains), avatarPanel != nil else { return false }
        func says(_ list: [String]) -> Bool { list.contains { words.contains(" \($0) ") } }
        let left = says(["gauche", "left", "izquierda", "esquerda"]), right = says(["droite", "right", "derecha", "direita"])
        let up = says(["haut", "top", "up", "arriba", "cima"]), down = says(["bas", "bottom", "down", "abajo", "baixo"]), away = words.contains(" pousse toi ") || words.contains(" bouge ") || words.contains(" step aside ")
        guard left || right || up || down || away else { return false }
        let here = avatarPanel.frame, free = (NSScreen.screens.first { $0.frame.contains(NSPoint(x: here.midX, y: here.midY)) } ?? NSScreen.screens.first)?.visibleFrame ?? room(of: here)
        let toLeft = left || (away && !right && here.midX > free.midX)
        let x = left || right || away ? (toLeft ? free.minX + 24 : free.maxX - here.width - 24) : here.minX
        let y = up ? free.maxY - here.height - 28 : down ? free.minY + 28 : here.minY
        life?.halt()
        state.hasUserDraggedAvatar = true
        state.triggerBounce()
        home = nil
        travel(to: NSRect(x: x, y: y, width: here.width, height: here.height), seconds: 0.7) { [weak self] in
            self?.state.triggerBounce()
            self?.repositionCoordinatedPanels(animated: true)
        }
        return true
    }

    private func glideAvatar(toAnchorString anchorRaw: String) {
        guard avatarPanel != nil, !state.hasUserDraggedAvatar else { return }
        guard let anchor = AvatarAnchor(flexible: anchorRaw) else { return }

        let currentFrame = avatarPanel.frame
        let center = NSPoint(x: currentFrame.midX, y: currentFrame.midY)
        let screen = NSScreen.screens.first { $0.frame.contains(center) }
            ?? NSScreen.main
            ?? NSScreen.screens.first
        guard let visible = screen?.visibleFrame else { return }

        let targetOrigin = originForAnchor(anchor, in: visible, panelSize: currentFrame.width)
        let targetFrame = NSRect(origin: targetOrigin, size: currentFrame.size)

        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.55
            ctx.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            ctx.allowsImplicitAnimation = true
            avatarPanel.animator().setFrame(targetFrame, display: true)
        } completionHandler: { [weak self] in
            Task { @MainActor [weak self] in
                self?.repositionCoordinatedPanels(animated: true)
            }
        }
    }

    private func activateOverlayKeyFocusIfNeeded() {
        if let front = NSWorkspace.shared.frontmostApplication,
           front.processIdentifier != ProcessInfo.processInfo.processIdentifier
        {
            previousFrontmostApp = front
        }
        ovalPanel.allowsKeyFocus = true
        NSApp.activate(ignoringOtherApps: true)
        ovalPanel.makeKeyAndOrderFront(nil)
    }

    private func yieldOverlayKeyFocus() {
        guard ovalPanel.allowsKeyFocus else { return }
        ovalPanel.allowsKeyFocus = false
        ovalPanel.resignKey()
        if let prev = previousFrontmostApp, !prev.isTerminated {
            prev.activate(options: [])
        }
        previousFrontmostApp = nil
    }

    private func moveAvatar(by delta: CGSize) {
        var origin = avatarPanel.frame.origin
        origin.x += delta.width
        origin.y += delta.height
        avatarPanel.setFrameOrigin(origin)
        if state.isOvalVisible { repositionCoordinatedPanels(animated: false) }
    }

    private func clampAvatarToVisibleScreen() {
        let frame = avatarPanel.frame
        let center = NSPoint(x: frame.midX, y: frame.midY)
        let screen = NSScreen.screens.first { $0.frame.contains(center) }
            ?? NSScreen.main
            ?? NSScreen.screens.first
        guard let visible = screen?.visibleFrame else { return }

        var origin = frame.origin
        origin.x = min(max(origin.x, visible.minX - 18), visible.maxX - frame.width + 18)
        origin.y = min(max(origin.y, visible.minY - 12), visible.maxY - frame.height + 12)
        avatarPanel.setFrameOrigin(origin)
    }

    private func refreshCoordinatedWindows(animated: Bool) {
        guard avatarPanel != nil, ovalPanel != nil else { return }
        if state.isAvatarVisible && state.stage != .hidden {
            hideStageTask?.cancel()
            hideStageTask = nil
            repositionCoordinatedPanels(animated: false)
            if !ovalPanel.isVisible { ovalPanel.orderFrontRegardless() }
        } else if ovalPanel.isVisible, hideStageTask == nil {
            yieldOverlayKeyFocus()
            hideStageTask = Task { [weak self] in
                try? await Task.sleep(nanoseconds: 520_000_000)
                guard !Task.isCancelled else { return }
                self?.ovalPanel.orderOut(nil)
                self?.hideStageTask = nil
            }
        }
    }

    private func repositionCoordinatedPanels(animated: Bool) {
        guard avatarPanel != nil, ovalPanel != nil else { return }
        let avatar = avatarPanel.frame
        let centre = NSPoint(x: avatar.midX, y: avatar.midY)
        let screen = NSScreen.screens.first { $0.frame.contains(centre) } ?? NSScreen.main ?? NSScreen.screens.first
        let visible = screen?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let size = Self.stageSize
        let onLeft = avatar.minX - size.width + 34 >= visible.minX || avatar.midX > visible.midX
        if state.ovalIsOnLeft != onLeft { state.ovalIsOnLeft = onLeft }
        let x = onLeft ? avatar.minX - size.width + 34 : avatar.maxX - 34
        let y = min(max(avatar.minY - 12, visible.minY - 20), visible.maxY - size.height)
        ovalPanel.setFrame(NSRect(origin: NSPoint(x: x, y: y), size: size), display: true)
    }

    private func setupMenuBarItem() {
        statusItem = statusItem ?? NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        if let button = statusItem.button {
            button.image = Self.makeSlimeMenuBarImage()
            button.toolTip = "SSME Slime Avatar"
        }

        let menu = NSMenu()
        menu.delegate = self

        menuStatusHeaderItem = NSMenuItem(title: tr("SSME Slime · Calm"), action: nil, keyEquivalent: "")
        menuStatusHeaderItem.isEnabled = false
        menu.addItem(menuStatusHeaderItem)

        menu.addItem(.separator())

        let talkItem = NSMenuItem(title: tr("Talk to the Slime"), action: #selector(menuTalkToSlime), keyEquivalent: "t")
        talkItem.target = self
        menu.addItem(talkItem)

        menuInspectItem = NSMenuItem(
            title: tr("Look at the work"),
            action: #selector(menuInspectProjection),
            keyEquivalent: "i"
        )
        menuInspectItem.target = self
        menu.addItem(menuInspectItem)

        menuDiscretionItem = NSMenuItem(
            title: tr("Quiet"),
            action: #selector(menuDiscretionMode),
            keyEquivalent: "."
        )
        menuDiscretionItem.target = self
        menu.addItem(menuDiscretionItem)

        menuToggleAvatarItem = NSMenuItem(
            title: tr("Hide the Slime"),
            action: #selector(menuToggleAvatarVisibility),
            keyEquivalent: "h"
        )
        menuToggleAvatarItem.target = self
        menu.addItem(menuToggleAvatarItem)

        menu.addItem(.separator())

        menuDryRunItem = NSMenuItem(
            title: tr("Prepare without sending"),
            action: #selector(menuToggleDryRun),
            keyEquivalent: "d"
        )
        menuDryRunItem.target = self
        menu.addItem(menuDryRunItem)

        let eraseItem = NSMenuItem(title: tr("Erase the drawing"), action: #selector(menuEraseDrawing), keyEquivalent: "")
        eraseItem.target = self
        menu.addItem(eraseItem)

        menuEmergencyItem = NSMenuItem(
            title: tr("Emergency stop"),
            action: #selector(menuToggleEmergencyStop),
            keyEquivalent: ""
        )
        menuEmergencyItem.target = self
        menu.addItem(menuEmergencyItem)

        menu.addItem(.separator())

        let languageItem = NSMenuItem(title: tr("Language"), action: nil, keyEquivalent: ""), languages = NSMenu()
        for (code, name) in Tongue.names {
            let item = NSMenuItem(title: name, action: #selector(menuLanguage(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = code
            item.state = code == Tongue.current ? .on : .off
            languages.addItem(item)
        }
        languageItem.submenu = languages
        menu.addItem(languageItem)

        let mirrorItem = NSMenuItem(title: tr("See the mirror"), action: #selector(menuMirror), keyEquivalent: "")
        mirrorItem.target = self
        menu.addItem(mirrorItem)

        let mouseItem = NSMenuItem(title: tr("Let SSME borrow my mouse"), action: #selector(menuBorrow), keyEquivalent: "")
        mouseItem.target = self
        mouseItem.state = Borrow.allowed ? .on : .off
        menu.addItem(mouseItem)

        let quitItem = NSMenuItem(title: tr("Quit"), action: #selector(menuQuit), keyEquivalent: "q")
        quitItem.target = self
        menu.addItem(quitItem)

        statusItem.menu = menu
        refreshMenuBarState()
    }

    public func menuWillOpen(_ menu: NSMenu) {
        refreshMenuBarState()
    }

    private func refreshMenuBarState() {
        guard statusItem != nil else { return }
        let conn = state.isConnected ? tr("Connected") : tr("Offline")
        let missionSuffix = state.activeMissionCount > 0 ? " · \(state.activeMissionCount) \(tr("active"))" : ""
        let emotionLabel = state.currentEmotion.frenchLabel
        menuStatusHeaderItem?.title = "SSME Slime · \(emotionLabel) · \(conn)\(missionSuffix)"
        menuInspectItem?.state = state.effectiveOvalMode == .inspection ? .on : .off
        menuDiscretionItem?.state = !state.isOvalVisible ? .on : .off
        menuToggleAvatarItem?.title = state.isAvatarHidden ? tr("Show the Slime") : tr("Hide the Slime")
        menuDryRunItem?.state = state.engine.dryRun ? .on : .off
        menuEmergencyItem?.title = state.engine.emergencyStopped ? tr("Resume") : tr("Emergency stop")
        statusItem.button?.toolTip = "SSME Slime — \(emotionLabel) · \(state.effectiveOvalMode.frenchLabel) (\(conn))"
    }

    @objc private func menuTalkToSlime() {
        if !state.isAvatarVisible {
            applyAvatarVisibilityTransition(visible: true, notifyDaemon: true)
        }
        voiceController.startListening()
        refreshCoordinatedWindows(animated: true)
    }

    @objc private func menuInspectProjection() {
        if !state.isAvatarVisible {
            applyAvatarVisibilityTransition(visible: true, notifyDaemon: true)
        }
        daemonClient.requestInspection()
        refreshCoordinatedWindows(animated: true)
    }

    @objc private func menuDiscretionMode() {
        daemonClient.requestDiscretion()
        refreshCoordinatedWindows(animated: true)
    }

    @objc private func menuToggleAvatarVisibility() {
        let targetVisible = !state.isAvatarVisible
        applyAvatarVisibilityTransition(visible: targetVisible, notifyDaemon: true)
    }

    @objc private func menuEraseDrawing() {
        drawing.clear()
    }

    @objc private func menuToggleDryRun() {
        let target = !state.engine.dryRun
        Task { @MainActor in
            await self.daemonClient.setDryRun(enabled: target)
        }
    }

    @objc private func menuToggleEmergencyStop() {
        toggleEmergencyStop()
    }

    private var leaving: DispatchSourceSignal?

    @objc private func menuMirror() { liveView.toggleDesk() }

    @objc private func menuBorrow() {
        UserDefaults.standard.set(!Borrow.allowed, forKey: Borrow.key)
        setupMenuBarItem()
    }

    @objc private func menuLanguage(_ sender: NSMenuItem) {
        guard let code = sender.representedObject as? String else { return }
        Task { @MainActor in
            await self.daemonClient.choose(language: code)
            self.setupMenuBarItem()
        }
    }

    @objc private func menuQuit() {
        NSApp.terminate(nil)
    }

    private static func makeSlimeMenuBarImage() -> NSImage {
        let size = NSSize(width: 18, height: 18)
        let image = NSImage(size: size, flipped: false) { rect in
            NSColor.black.setFill()
            let dome = NSBezierPath()
            dome.move(to: NSPoint(x: 9.0, y: 15.6))
            dome.curve(
                to: NSPoint(x: 16.4, y: 6.4),
                controlPoint1: NSPoint(x: 13.8, y: 15.6),
                controlPoint2: NSPoint(x: 16.6, y: 10.8)
            )
            dome.curve(
                to: NSPoint(x: 9.0, y: 2.2),
                controlPoint1: NSPoint(x: 16.2, y: 3.1),
                controlPoint2: NSPoint(x: 12.8, y: 2.2)
            )
            dome.curve(
                to: NSPoint(x: 1.6, y: 6.4),
                controlPoint1: NSPoint(x: 5.2, y: 2.2),
                controlPoint2: NSPoint(x: 1.8, y: 3.1)
            )
            dome.curve(
                to: NSPoint(x: 9.0, y: 15.6),
                controlPoint1: NSPoint(x: 1.4, y: 10.8),
                controlPoint2: NSPoint(x: 4.2, y: 15.6)
            )
            dome.close()
            dome.fill()

            NSGraphicsContext.current?.compositingOperation = .destinationOut
            NSColor.black.setFill()
            NSBezierPath(ovalIn: NSRect(x: 5.3, y: 6.4, width: 2.1, height: 2.7)).fill()
            NSBezierPath(ovalIn: NSRect(x: 10.6, y: 6.4, width: 2.1, height: 2.7)).fill()
            NSBezierPath(ovalIn: NSRect(x: 4.9, y: 11.2, width: 3.2, height: 1.5)).fill()
            return true
        }
        image.isTemplate = true
        return image
    }
}
