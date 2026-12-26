import AppKit
import ScreenCaptureKit

@available(macOS 15.0, *)
private final class FilmWatcher: NSObject, SCRecordingOutputDelegate, SCStreamDelegate, @unchecked Sendable {
    private(set) var ended = false
    private(set) var broken = false
    func recordingOutputDidFinishRecording(_ recordingOutput: SCRecordingOutput) { ended = true }
    func recordingOutput(_ recordingOutput: SCRecordingOutput, didFailWithError error: Error) { ended = true }
    func stream(_ stream: SCStream, didStopWithError error: Error) { broken = true }
}

@MainActor
enum Filmer {
    static func ownScreen() -> CGDirectDisplayID? {
        var ids = [CGDirectDisplayID](repeating: 0, count: 16), count: UInt32 = 0
        CGGetActiveDisplayList(16, &ids, &count)
        return ids.prefix(Int(count)).first { CGDisplayVendorNumber($0) == 0x4D45 && CGDisplayModelNumber($0) == 0x5353 }
    }

    static func mirror(to path: String, seconds: Double) async -> Int32 {
        for _ in 0..<900 where ownScreen() == nil { try? await Task.sleep(nanoseconds: 100_000_000) }
        guard let id = ownScreen(), let content = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true),
              let display = content.displays.first(where: { $0.displayID == id }) else { return say("no invisible screen to film") }
        let how = SCStreamConfiguration()
        (how.width, how.height) = (display.width, display.height)
        return await record(SCContentFilter(display: display, excludingWindows: []), how, path, seconds) { ownScreen() != id }
    }

    static func window(of app: String, to path: String, seconds: Double) async -> Int32 {
        var found: SCWindow?
        for _ in 0..<600 where found == nil {
            let screens = MirrorScreen.theirs()
            found = (try? await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true))?.windows.first { one in
                one.owningApplication?.applicationName == app && one.frame.width > 500 && one.windowLayer < 20 && screens.contains { $0.contains(CGPoint(x: one.frame.midX, y: one.frame.midY)) }
            }
            if found == nil { try? await Task.sleep(nanoseconds: 100_000_000) }
        }
        guard let found else { return say("no window of \(app) reached the screen") }
        let how = SCStreamConfiguration(), id = found.windowID
        (how.width, how.height) = (Int(found.frame.width / 2) * 4, Int(found.frame.height / 2) * 4)
        how.ignoreShadowsSingleWindow = true
        how.scalesToFit = true
        how.captureResolution = .best
        return await record(SCContentFilter(desktopIndependentWindow: found), how, path, seconds) { MirrorScreen.bounds(of: id) == nil }
    }

    private static func say(_ words: String) -> Int32 {
        fputs("\(words)\n", stderr)
        return 1
    }

    private static func record(_ filter: SCContentFilter, _ how: SCStreamConfiguration, _ path: String, _ seconds: Double, until gone: () -> Bool) async -> Int32 {
        guard #available(macOS 15.0, *) else { return say("this Mac is too old to film this way") }
        how.showsCursor = false
        how.capturesAudio = false
        how.minimumFrameInterval = CMTime(value: 1, timescale: 30)
        let watcher = FilmWatcher(), stream = SCStream(filter: filter, configuration: how, delegate: watcher), settings = SCRecordingOutputConfiguration()
        settings.outputURL = URL(fileURLWithPath: path)
        settings.outputFileType = .mp4
        settings.videoCodecType = .h264
        do {
            try stream.addRecordingOutput(SCRecordingOutput(configuration: settings, delegate: watcher))
            try await stream.startCapture()
        } catch { return say("\(error.localizedDescription)") }
        try? Data("\(Date().timeIntervalSince1970)\n".utf8).write(to: URL(fileURLWithPath: path + ".start"))
        let end = Date().addingTimeInterval(min(max(seconds, 1), 600))
        while Date() < end, !watcher.broken, !gone() { try? await Task.sleep(nanoseconds: 100_000_000) }
        try? await stream.stopCapture()
        for _ in 0..<80 where !watcher.ended { try? await Task.sleep(nanoseconds: 100_000_000) }
        return watcher.ended ? 0 : 1
    }
}
