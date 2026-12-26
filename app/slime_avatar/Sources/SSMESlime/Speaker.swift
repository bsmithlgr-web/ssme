import AVFoundation
import Foundation

@MainActor
final class Speaker {
    struct Trace {
        var asked = 0, started = 0, finished = 0, cut = 0
        var firstSound: [Double] = [], pauses: [Double] = []
    }

    private struct Phrase { let text: String; let turn: Int; let askedAt: Double }

    private let engine = AVAudioEngine()
    private let player = AVAudioPlayerNode()
    private let synthesizer = AVSpeechSynthesizer()
    private let format = AVAudioFormat(standardFormatWithSampleRate: 24_000, channels: 1)!
    private var waiting: [Phrase] = []
    private var worker: Task<Void, Never>?
    private var turn = 0
    private var pending = 0
    private var quietSince: Double?
    private(set) var trace = Trace()

    var cloud: ((String) -> AsyncThrowingStream<Data, Error>?)?
    var onSpeaking: ((Bool) -> Void)?
    var onLevel: ((Double) -> Void)?
    var volume: Float = 1 { didSet { engine.mainMixerNode.outputVolume = volume } }
    var isSpeaking: Bool { worker != nil || pending > 0 }

    init() {
        engine.attach(player)
        engine.connect(player, to: engine.mainMixerNode, format: format)
    }

    static func phrases(_ text: String) -> [String] {
        var clean = text.replacingOccurrences(of: #"https?://\S+"#, with: "", options: .regularExpression)
        clean = clean.replacingOccurrences(of: #"[*_`#>|]+"#, with: " ", options: .regularExpression)
        clean = clean.replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces)
        guard !clean.isEmpty else { return [] }
        var out: [String] = []
        clean.enumerateSubstrings(in: clean.startIndex..., options: [.bySentences, .localized]) { part, _, _, _ in
            guard let part = part?.trimmingCharacters(in: .whitespaces), !part.isEmpty else { return }
            if let last = out.last, last.count < 24 { out[out.count - 1] = last + " " + part } else { out.append(part) }
        }
        return out.isEmpty ? [clean] : out
    }

    func say(_ text: String) {
        let phrases = Self.phrases(text)
        guard !phrases.isEmpty else { return }
        turn += 1
        let now = CACurrentMediaTime()
        trace.asked += phrases.count
        waiting += phrases.map { Phrase(text: $0, turn: turn, askedAt: now) }
        if worker == nil { worker = Task { [weak self] in await self?.run() } }
    }

    func hush() {
        let had = isSpeaking
        trace.cut += waiting.count + (pending > 0 ? 1 : 0)
        waiting = []
        worker?.cancel()
        worker = nil
        synthesizer.stopSpeaking(at: .immediate)
        player.stop()
        pending = 0
        if had { onSpeaking?(false) }
        onLevel?(0)
    }

    private func run() async {
        onSpeaking?(true)
        while !waiting.isEmpty, !Task.isCancelled {
            let phrase = waiting.removeFirst()
            await speak(phrase)
            if let next = waiting.first, next.turn != phrase.turn { try? await Task.sleep(nanoseconds: 260_000_000) }
        }
        while pending > 0, !Task.isCancelled { try? await Task.sleep(nanoseconds: 20_000_000) }
        guard !Task.isCancelled else { return }
        worker = nil
        quietSince = nil
        if waiting.isEmpty { onSpeaking?(false); onLevel?(0) } else { worker = Task { [weak self] in await self?.run() } }
    }

    private func speak(_ phrase: Phrase) async {
        var heard = false
        for await buffer in sounds(phrase.text) {
            if Task.isCancelled { return }
            if !heard {
                heard = true
                trace.started += 1
                trace.firstSound.append((CACurrentMediaTime() - phrase.askedAt) * 1000)
                if let quietSince, pending == 0 { trace.pauses.append((CACurrentMediaTime() - quietSince) * 1000) }
            }
            play(buffer)
        }
        if heard, !Task.isCancelled { trace.finished += 1 }
    }

    private func play(_ buffer: AVAudioPCMBuffer) {
        if !engine.isRunning {
            engine.mainMixerNode.outputVolume = volume
            engine.prepare()
            try? engine.start()
        }
        pending += 1
        let current = turn
        player.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { [weak self] _ in
            Task { @MainActor [weak self] in
                guard let self, self.pending > 0, current <= self.turn else { return }
                self.pending -= 1
                if self.pending == 0 { self.quietSince = CACurrentMediaTime() }
            }
        }
        if !player.isPlaying, engine.isRunning { player.play() }
        watchLevel(buffer)
    }

    private func watchLevel(_ buffer: AVAudioPCMBuffer) {
        guard let samples = buffer.floatChannelData?[0] else { return }
        let step = Int(format.sampleRate / 30), total = Int(buffer.frameLength)
        var levels: [Double] = []
        for start in stride(from: 0, to: total, by: step) {
            var sum: Float = 0
            let end = min(start + step, total)
            for index in start..<end { sum += samples[index] * samples[index] }
            levels.append(min(Double(sqrt(sum / Float(max(end - start, 1)))) * 6.5, 1))
        }
        let lead = max(0, (levelsUntil ?? 0) - CACurrentMediaTime())
        levelsUntil = CACurrentMediaTime() + lead + Double(total) / format.sampleRate
        let own = turn
        Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(lead * 1_000_000_000))
            for level in levels {
                guard let self, self.isSpeaking, own == self.turn || !self.waiting.isEmpty || self.pending > 0 else { return }
                self.onLevel?(level)
                try? await Task.sleep(nanoseconds: 33_000_000)
            }
        }
    }

    private var levelsUntil: Double?

    private func sounds(_ text: String) -> AsyncStream<AVAudioPCMBuffer> {
        AsyncStream { stream in
            let task = Task { [weak self] in
                guard let self else { return stream.finish() }
                if let source = self.cloud?(text) {
                    var got = false
                    do {
                        for try await data in source {
                            if let buffer = self.buffer(from: data) { got = true; stream.yield(buffer) }
                        }
                    } catch {}
                    if got || Task.isCancelled { return stream.finish() }
                }
                await self.local(text) { stream.yield($0) }
                stream.finish()
            }
            stream.onTermination = { _ in task.cancel() }
        }
    }

    private func buffer(from data: Data) -> AVAudioPCMBuffer? {
        let count = data.count / 2
        guard count > 0, let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(count)) else { return nil }
        buffer.frameLength = AVAudioFrameCount(count)
        data.withUnsafeBytes { raw in
            let values = raw.bindMemory(to: Int16.self)
            for index in 0..<count { buffer.floatChannelData![0][index] = Float(Int16(littleEndian: values[index])) / 32768 }
        }
        return buffer
    }

    static func voice(for text: String) -> AVSpeechSynthesisVoice? {
        let language = NSLinguisticTagger.dominantLanguage(for: text) == "en" ? "en" : "fr"
        let liked = AVSpeechSynthesisVoice.speechVoices().filter {
            $0.language.hasPrefix(language) && !$0.identifier.contains("eloquence") && !$0.identifier.contains("speech.synthesis")
        }
        let home = language == "fr" ? "fr-FR" : "en-US"
        return liked.max { ($0.quality.rawValue, $0.language == home ? 1 : 0) < ($1.quality.rawValue, $1.language == home ? 1 : 0) }
            ?? AVSpeechSynthesisVoice(language: home)
    }

    private func local(_ text: String, give: @escaping (AVAudioPCMBuffer) -> Void) async {
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = Self.voice(for: text)
        utterance.rate = text.count > 90 ? 0.52 : 0.50
        utterance.pitchMultiplier = text.hasSuffix("?") ? 1.09 : 1.03
        let wanted = format
        await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
            let once = Once(done)
            var converter: AVAudioConverter?
            synthesizer.write(utterance) { sound in
                guard let sound = sound as? AVAudioPCMBuffer, sound.frameLength > 0 else { return once.finish() }
                if converter == nil { converter = AVAudioConverter(from: sound.format, to: wanted) }
                let room = AVAudioFrameCount(Double(sound.frameLength) * wanted.sampleRate / sound.format.sampleRate) + 64
                guard let converter, let out = AVAudioPCMBuffer(pcmFormat: wanted, frameCapacity: room) else { return }
                var used = false
                converter.convert(to: out, error: nil) { _, status in
                    status.pointee = used ? .noDataNow : .haveData
                    defer { used = true }
                    return used ? nil : sound
                }
                if out.frameLength > 0 { DispatchQueue.main.async { give(out) } }
            }
        }
        await Task.yield()
    }
}

private final class Once: @unchecked Sendable {
    private var done: CheckedContinuation<Void, Never>?
    private let lock = NSLock()
    init(_ done: CheckedContinuation<Void, Never>) { self.done = done }
    func finish() {
        lock.withLock { done.take()?.resume() }
    }
}
