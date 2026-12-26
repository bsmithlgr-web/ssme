import AVFoundation
import Foundation
import Speech

@MainActor
public final class VoiceController: NSObject {
    private weak var stateModel: SlimeStateModel?
    let speaker = Speaker()
    private let microphone = AVAudioEngine()
    private var closeEar: (() -> Void)?
    private var silence: Task<Void, Never>?
    private var opening: Task<Void, Never>?
    private var words = ""
    private var sent = false
    private var tapped = false
    private(set) var conversing = false
    private var older: SFSpeechRecognitionTask?
    private var learning: Task<Void, Never>?

    public var onFinalTranscript: ((String) -> Void)?
    public var onBargeIn: ((String) -> Void)?
    public var onVoiceUnavailableFallback: ((String) -> Void)?
    var openCloudEar: (() async -> URLSessionWebSocketTask?)?
    var isWorking: (() -> Bool)?

    public init(stateModel: SlimeStateModel) {
        self.stateModel = stateModel
        super.init()
        speaker.onSpeaking = { [weak self] speaking in
            guard let self else { return }
            self.stateModel?.isSpeaking = speaking
            if !speaking { self.listenAgain() }
        }
        speaker.onLevel = { [weak self] level in
            guard let state = self?.stateModel, !state.isListening else { return }
            state.audioLevel = level
        }
    }

    public func speak(_ text: String) {
        guard let stateModel, !stateModel.isSpeechMuted else { return }
        if stateModel.isListening {
            guard words.isEmpty else { return }
            endListening()
        }
        speaker.say(text)
    }

    public func stopSpeakingImmediately(triggerBargeIn: Bool, transcript: String = "") {
        let was = speaker.isSpeaking
        let talking = conversing
        conversing = false
        speaker.hush()
        conversing = talking
        if triggerBargeIn && was { onBargeIn?(transcript) }
    }

    private func listenAgain() {
        guard conversing, stateModel?.isListening == false, isWorking?() != true else { return }
        Task { [weak self] in
            try? await Task.sleep(nanoseconds: 220_000_000)
            guard let self, self.conversing, !self.speaker.isSpeaking, self.stateModel?.isListening == false else { return }
            self.open(patience: 7)
        }
    }

    public func toggleListening() {
        if stateModel?.isListening == true { stopListening(submitIfAvailable: true) } else { startListening() }
    }

    public func startListening() {
        stopSpeakingImmediately(triggerBargeIn: true, transcript: "voice_tap_barge_in")
        conversing = true
        open(patience: 12)
    }

    public func endConversation() {
        conversing = false
        stopListening(submitIfAvailable: false)
    }

    public func stopListening(submitIfAvailable: Bool) {
        let said = words.trimmingCharacters(in: .whitespacesAndNewlines)
        endListening()
        if submitIfAvailable, !said.isEmpty, !sent {
            sent = true
            onFinalTranscript?(said)
        } else if !submitIfAvailable || said.isEmpty {
            conversing = false
        }
    }

    private func endListening() {
        opening?.cancel()
        opening = nil
        silence?.cancel()
        silence = nil
        if tapped {
            microphone.inputNode.removeTap(onBus: 0)
            tapped = false
        }
        if microphone.isRunning { microphone.stop() }
        closeEar?()
        closeEar = nil
        older?.cancel()
        older = nil
        words = ""
        stateModel?.liveTranscript = ""
        stateModel?.isListening = false
        stateModel?.audioLevel = 0
    }

    private func open(patience: Double) {
        endListening()
        sent = false
        opening = Task { [weak self] in
            guard let self else { return }
            guard await AVCaptureDevice.requestAccess(for: .audio) else {
                return self.apologise(tr("I cannot use the microphone. Turn SSME on in Settings, Privacy, Microphone."))
            }
            guard let take = await self.chooseEar(), !Task.isCancelled else { return }
            self.hear(take, patience: patience)
        }
    }

    private func chooseEar() async -> ((AVAudioPCMBuffer) -> Void)? {
        if let line = await openCloudEar?() { return cloud(line) }
        if #available(macOS 26.0, *), SpeechTranscriber.isAvailable {
            if await Ear.isReady("fr-FR") {
                if let ear = try? await Ear.open("fr-FR", heard: { [weak self] text, _ in self?.heard(text) }) {
                    closeEar = { ear.close() }
                    return { ear.take($0) }
                }
            } else {
                prepareEar()
            }
        }
        return await olderEar()
    }

    func prepareEar() {
        guard #available(macOS 26.0, *), learning == nil else { return }
        learning = Task.detached(priority: .utility) {
            if await !Ear.isReady("fr-FR") { try? await Ear.install("fr-FR") }
        }
    }

    private func olderEar() async -> ((AVAudioPCMBuffer) -> Void)? {
        let allowed = await withCheckedContinuation { done in
            SFSpeechRecognizer.requestAuthorization { done.resume(returning: $0 == .authorized) }
        }
        guard allowed, let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "fr-FR")), recognizer.isAvailable else {
            apologise(tr("I cannot listen right now. Write to me here."))
            return nil
        }
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        older = recognizer.recognitionTask(with: request) { [weak self] result, error in
            Task { @MainActor [weak self] in
                if let result { self?.heard(result.bestTranscription.formattedString) }
                if error != nil, self?.words.isEmpty == true, self?.stateModel?.isListening == true {
                    self?.endListening()
                    self?.apologise(tr("I did not hear you well. Write to me here, or try again."))
                }
            }
        }
        closeEar = { request.endAudio() }
        return { request.append($0) }
    }

    private func cloud(_ line: URLSessionWebSocketTask) -> (AVAudioPCMBuffer) -> Void {
        let ear = Task { [weak self] in
            var settled = ""
            while !Task.isCancelled, let message = try? await line.receive() {
                guard case .string(let text) = message, let data = text.data(using: .utf8),
                      let told = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { break }
                let part = (told["text"] as? String ?? "").trimmingCharacters(in: .whitespaces)
                let whole = (settled + " " + part).trimmingCharacters(in: .whitespaces)
                if told["final"] as? Bool == true, !part.isEmpty { settled = whole }
                self?.heard(whole)
            }
        }
        closeEar = {
            ear.cancel()
            line.cancel(with: .normalClosure, reason: nil)
        }
        let wanted = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true)!
        var converter: AVAudioConverter?
        return { buffer in
            if converter == nil { converter = AVAudioConverter(from: buffer.format, to: wanted) }
            let room = AVAudioFrameCount(Double(buffer.frameLength) * 16_000 / buffer.format.sampleRate) + 32
            guard let converter, let out = AVAudioPCMBuffer(pcmFormat: wanted, frameCapacity: room) else { return }
            var used = false
            converter.convert(to: out, error: nil) { _, status in
                status.pointee = used ? .noDataNow : .haveData
                defer { used = true }
                return used ? nil : buffer
            }
            guard out.frameLength > 0, let samples = out.int16ChannelData?[0] else { return }
            line.send(.data(Data(bytes: samples, count: Int(out.frameLength) * 2))) { _ in }
        }
    }

    private func hear(_ take: @escaping (AVAudioPCMBuffer) -> Void, patience: Double) {
        let input = microphone.inputNode, format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else { return apologise(tr("I cannot find a microphone. Write to me here.")) }
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
            take(buffer)
            let level = Self.level(buffer)
            Task { @MainActor [weak self] in
                guard let state = self?.stateModel, state.isListening else { return }
                state.audioLevel = state.audioLevel * 0.5 + level * 0.5
            }
        }
        tapped = true
        microphone.prepare()
        do { try microphone.start() } catch {
            endListening()
            return apologise(tr("The microphone is busy. Write to me here."))
        }
        stateModel?.voiceStatusHint = nil
        stateModel?.isWhisperOpen = false
        stateModel?.isListening = true
        stateModel?.triggerBounce()
        wait(patience)
    }

    func heard(_ text: String) {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty, clean != words, stateModel?.isListening == true else { return }
        words = clean
        stateModel?.liveTranscript = clean
        wait(Self.patience(after: clean))
    }

    private func wait(_ seconds: Double) {
        silence?.cancel()
        silence = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
            guard !Task.isCancelled, let self, self.stateModel?.isListening == true else { return }
            self.stopListening(submitIfAvailable: true)
        }
    }

    static func patience(after words: String) -> Double {
        let parts = words.lowercased().split(separator: " ").map(String.init)
        let open: Set<String> = [
            "et", "ou", "mais", "donc", "de", "du", "des", "le", "la", "les", "un", "une", "à", "au", "aux", "que", "qui", "pour",
            "avec", "sur", "dans", "puis", "euh", "alors", "aussi", "je", "tu", "il", "mon", "ma", "mes", "par", "exemple", "comme",
            "and", "or", "the", "to", "of"
        ]
        let last = (parts.last ?? "").trimmingCharacters(in: .punctuationCharacters)
        if open.contains(last) { return 2.8 }
        if parts.count < 3 { return 1.7 }
        return words.hasSuffix("?") || words.hasSuffix(".") ? 1.1 : 1.5
    }

    private func apologise(_ reason: String) {
        conversing = false
        stateModel?.isListening = false
        stateModel?.audioLevel = 0
        stateModel?.voiceStatusHint = reason
        stateModel?.isWhisperOpen = true
        onVoiceUnavailableFallback?(reason)
    }

    private nonisolated static func level(_ buffer: AVAudioPCMBuffer) -> Double {
        guard let samples = buffer.floatChannelData?[0], buffer.frameLength > 0 else { return 0 }
        var sum: Float = 0
        for index in 0..<Int(buffer.frameLength) { sum += samples[index] * samples[index] }
        let db = 20 * log10(max(Double(sqrt(sum / Float(buffer.frameLength))), 1e-5))
        return min(max((db + 52) / 42, 0), 1)
    }
}
