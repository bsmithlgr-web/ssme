import AVFoundation
import Foundation
import Speech

@available(macOS 26.0, *)
final class Ear: @unchecked Sendable {
    enum Trouble: Error { case unsupported, format }

    private let transcriber: SpeechTranscriber
    private let analyzer: SpeechAnalyzer
    private let format: AVAudioFormat
    private let give: AsyncStream<AnalyzerInput>.Continuation
    private var converter: AVAudioConverter?
    private var source: AVAudioFormat?

    private init(_ transcriber: SpeechTranscriber, _ analyzer: SpeechAnalyzer, _ format: AVAudioFormat, _ give: AsyncStream<AnalyzerInput>.Continuation) {
        self.transcriber = transcriber
        self.analyzer = analyzer
        self.format = format
        self.give = give
    }

    static func engine(_ language: String) -> SpeechTranscriber {
        SpeechTranscriber(
            locale: Locale(identifier: language), transcriptionOptions: [], reportingOptions: [.volatileResults, .fastResults], attributeOptions: []
        )
    }

    static func isReady(_ language: String) async -> Bool {
        await AssetInventory.status(forModules: [engine(language)]) == .installed
    }

    static func install(_ language: String) async throws {
        if let request = try await AssetInventory.assetInstallationRequest(supporting: [engine(language)]) {
            try await request.downloadAndInstall()
        }
    }

    static func open(_ language: String, heard: @escaping @MainActor (String, Bool) -> Void) async throws -> Ear {
        guard SpeechTranscriber.isAvailable else { throw Trouble.unsupported }
        let transcriber = engine(language)
        let analyzer = SpeechAnalyzer(modules: [transcriber])
        guard let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber]) else { throw Trouble.format }
        try await analyzer.prepareToAnalyze(in: format)
        let (stream, give) = AsyncStream.makeStream(of: AnalyzerInput.self)
        Task {
            var settled = ""
            do {
                for try await result in transcriber.results {
                    let words = String(result.text.characters)
                    let whole = (settled + words).trimmingCharacters(in: .whitespacesAndNewlines)
                    if result.isFinal { settled += words }
                    await heard(whole, result.isFinal)
                }
            } catch {}
        }
        try await analyzer.start(inputSequence: stream)
        return Ear(transcriber, analyzer, format, give)
    }

    func take(_ buffer: AVAudioPCMBuffer) {
        if converter == nil || source != buffer.format {
            source = buffer.format
            converter = AVAudioConverter(from: buffer.format, to: format)
        }
        let room = AVAudioFrameCount(Double(buffer.frameLength) * format.sampleRate / buffer.format.sampleRate) + 64
        guard let converter, let out = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: room) else { return }
        var used = false
        converter.convert(to: out, error: nil) { _, status in
            status.pointee = used ? .noDataNow : .haveData
            defer { used = true }
            return used ? nil : buffer
        }
        if out.frameLength > 0 { give.yield(AnalyzerInput(buffer: out)) }
    }

    func close() {
        give.finish()
        let analyzer = analyzer
        Task { await analyzer.cancelAndFinishNow() }
    }

    func settle() async {
        give.finish()
        try? await analyzer.finalizeAndFinishThroughEndOfInput()
    }
}
