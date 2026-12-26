import AVFoundation
import AppKit
import CoreAudio
import IOBluetooth
import ScreenCaptureKit

@MainActor
final class MacSystem: NSObject, SCStreamDelegate {
    typealias Trouble = AppHand.Trouble
    static let orders: Set<String> = [
        "state", "stop_app", "wallpaper", "screenshot", "record", "bluetooth", "volume", "pane", "inspect", "install", "move_app", "remove_app"
    ]
    private static let panes = [
        "bluetooth": "com.apple.BluetoothSettings", "wallpaper": "com.apple.Wallpaper-Settings.extension", "displays": "com.apple.Displays-Settings.extension",
        "sound": "com.apple.Sound-Settings.extension", "network": "com.apple.Network-Settings.extension", "wifi": "com.apple.wifi-settings-extension",
        "notifications": "com.apple.Notifications-Settings.extension", "battery": "com.apple.Battery-Settings.extension",
        "appearance": "com.apple.Appearance-Settings.extension", "desktop": "com.apple.Desktop-Settings.extension",
        "storage": "com.apple.settings.Storage", "keyboard": "com.apple.Keyboard-Settings.extension", "updates": "com.apple.Software-Update-Settings.extension"
    ]
    static var pageNames: String { panes.keys.sorted().joined(separator: ", ") }

    static func page(_ name: String) -> URL? {
        panes[name.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()].flatMap { URL(string: "x-apple.systempreferences:\($0)") }
    }

    private let locate: (String) -> URL?
    private let guarded: Set<String>
    private let shelf: String

    init(locate: @escaping (String) -> URL?, guarded: Set<String>, shelf: String) {
        self.locate = locate
        self.guarded = guarded
        self.shelf = shelf
    }

    func run(_ order: [String: Any]) async throws -> [String: Any] {
        let text = { (key: String) in (order[key] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines) }
        switch text("do") {
        case "state": return told(await state())
        case "stop_app": return told([try await stop(text("target"))])
        case "wallpaper": return told([try wallpaper(text("target"))])
        case "screenshot": return told([try await capture(text("target"))])
        case "record": return told([try await film(text("target"), seconds: Double(text("value")) ?? 10)])
        case "bluetooth": return told(try await bluetooth(text("value"), text("target")))
        case "volume": return told([try await volume(text("value"))])
        case "pane":
            guard let url = Self.page(text("target")) else { throw Trouble(say: "no such page; there is \(Self.pageNames)") }
            guard NSWorkspace.shared.open(url) else { throw Trouble(say: "the page did not open") }
            return told(["opened on the person's screen: \(text("target"))"])
        case "inspect": return try await unpacked(text("target")) { app in try await self.identity(app) }
        case "install": return told([try await install(text("target"))])
        case "move_app": return told([try move(text("target"), to: text("value"))])
        case "remove_app": return told([try remove(text("target"))])
        default: throw Trouble(say: "unknown order")
        }
    }

    private static func speaker() -> String? {
        var place = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDefaultOutputDevice, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        var device = AudioDeviceID(0), size = UInt32(MemoryLayout<AudioDeviceID>.size)
        guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &place, 0, nil, &size, &device) == noErr else { return nil }
        place.mSelector = kAudioObjectPropertyName
        var name: Unmanaged<CFString>?
        size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
        guard AudioObjectGetPropertyData(device, &place, 0, nil, &size, &name) == noErr else { return nil }
        return name?.takeRetainedValue() as String?
    }

    private func told(_ lines: [String]) -> [String: Any] { ["ok": true, "lines": lines] }

    private static func tool(_ path: String, _ words: [String]) async -> (status: Int32, text: String) {
        await Task.detached(priority: .userInitiated) {
            let process = Process(), pipe = Pipe()
            process.executableURL = URL(fileURLWithPath: path)
            process.arguments = words
            process.standardOutput = pipe
            process.standardError = pipe
            process.standardInput = FileHandle.nullDevice
            guard (try? process.run()) != nil else { return (-1, "") }
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            return (process.terminationStatus, String(decoding: data, as: UTF8.self))
        }.value
    }

    private static func short(_ url: URL) -> String {
        url.path.replacingOccurrences(of: NSHomeDirectory(), with: "~")
    }

    private static func plain(_ name: String) -> String {
        name.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).replacingOccurrences(of: ".app", with: "")
    }

    private func state() async -> [String] {
        let rows = await Self.tool("/bin/ps", ["-Axo", "pid=,ppid=,pcpu=,rss="]).text.split(separator: "\n").compactMap { line -> (Int32, Int32, Double, Double)? in
            let parts = line.split(separator: " ")
            guard parts.count == 4, let pid = Int32(parts[0]), let parent = Int32(parts[1]) else { return nil }
            return (pid, parent, Double(parts[2].replacingOccurrences(of: ",", with: ".")) ?? 0, (Double(parts[3]) ?? 0) / 1024)
        }
        let apps = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular }
        let roots = Set(apps.map(\.processIdentifier)), parents = Dictionary(rows.map { ($0.0, $0.1) }, uniquingKeysWith: { a, _ in a })
        var power: [Int32: Double] = [:], memory: [Int32: Double] = [:]
        for row in rows {
            var owner: Int32? = row.0
            for _ in 0..<12 {
                guard let current = owner, !roots.contains(current) else { break }
                owner = parents[current]
            }
            if let owner, roots.contains(owner) {
                power[owner, default: 0] += row.2
                memory[owner, default: 0] += row.3
            }
        }
        var lines = apps.sorted { memory[$0.processIdentifier, default: 0] > memory[$1.processIdentifier, default: 0] }.map { app in
            let pid = app.processIdentifier
            return "app «\(app.localizedName ?? "?")»: about \(Int(memory[pid, default: 0])) MB of memory, \(Int(power[pid, default: 0])) % of one processor core\(app.isActive ? ", in front" : app.isHidden ? ", hidden" : "")"
        }
        let free = await Self.tool("/usr/bin/memory_pressure", ["-Q"]).text.split(separator: ":").last.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? "?"
        let disk = try? URL(fileURLWithPath: "/").resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey, .volumeTotalCapacityKey])
        if let told = await Self.tool("/usr/sbin/system_profiler", ["SPBluetoothDataType"]).text.firstMatch(of: #/State: (On|Off)/#) { lines.append("Bluetooth: \(told.output.1.lowercased())") }
        lines.append("memory: \(ProcessInfo.processInfo.physicalMemory >> 30) GB in all, \(free) free")
        lines.append("disk: \((disk?.volumeAvailableCapacityForImportantUsage ?? 0) / 1_000_000_000) GB free of \((disk?.volumeTotalCapacity ?? 0) / 1_000_000_000) GB")
        let battery = await Self.tool("/usr/bin/pmset", ["-g", "batt"]).text
        if let found = battery.range(of: #"\d+%; [a-zA-Z ]+"#, options: .regularExpression) { lines.append("battery: \(battery[found])") }
        if let speaker = Self.speaker() { lines.append("sound output: \(speaker)") }
        lines.append("volume: \(await Self.tool("/usr/bin/osascript", ["-e", "output volume of (get volume settings)"]).text.trimmingCharacters(in: .whitespacesAndNewlines)) of 100")
        if let screen = NSScreen.main, let image = NSWorkspace.shared.desktopImageURL(for: screen) { lines.append("wallpaper: \(Self.short(image))") }
        return lines
    }

    private func stop(_ name: String) async throws -> String {
        let wanted = Self.plain(name), place = locate(name)?.standardizedFileURL
        guard let app = NSWorkspace.shared.runningApplications.first(where: {
            $0.activationPolicy == .regular && (Self.plain($0.localizedName ?? "") == wanted || place != nil && $0.bundleURL?.standardizedFileURL == place)
        }) else { throw Trouble(say: "this application is not running") }
        guard app.bundleIdentifier != "com.apple.finder", app.processIdentifier != ProcessInfo.processInfo.processIdentifier else {
            throw Trouble(say: "the Mac or SSME needs this one")
        }
        if app.bundleIdentifier == OwnOffice.identity, Ledger().owns(app.processIdentifier) { app.forceTerminate() } else { app.terminate() }
        for _ in 0..<40 {
            try await Task.sleep(nanoseconds: 150_000_000)
            if app.isTerminated {
                let left = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular && !$0.isTerminated }.compactMap(\.localizedName)
                return "closed: \(app.localizedName ?? name). Still running: \(left.joined(separator: ", "))"
            }
        }
        throw Trouble(say: "\(app.localizedName ?? name) is still open: it most likely asks the person something, such as saving a document. Never force it")
    }

    private func wallpaper(_ path: String) throws -> String {
        let url = URL(fileURLWithPath: (path as NSString).expandingTildeInPath)
        guard NSImage(contentsOf: url) != nil else { throw Trouble(say: "this file is not a picture") }
        guard let main = NSScreen.main else { throw Trouble(say: "no screen") }
        let before = NSWorkspace.shared.desktopImageURL(for: main).map(Self.short) ?? "unknown"
        for screen in NSScreen.screens { try NSWorkspace.shared.setDesktopImageURL(url, for: screen, options: [:]) }
        guard NSWorkspace.shared.desktopImageURL(for: main)?.standardizedFileURL == url.standardizedFileURL else { throw Trouble(say: "the Mac kept its wallpaper") }
        return "the wallpaper is now \(Self.short(url)); before it was \(before)"
    }

    private static func sight() async throws -> (SCContentFilter, SCStreamConfiguration) {
        guard CGPreflightScreenCaptureAccess() else { throw Trouble(say: "screen") }
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first(where: { $0.displayID == CGMainDisplayID() }) ?? content.displays.first else { throw Trouble(say: "no screen") }
        let own = content.applications.filter { $0.processID == ProcessInfo.processInfo.processIdentifier }
        let filter = SCContentFilter(display: display, excludingApplications: own, exceptingWindows: []), how = SCStreamConfiguration()
        how.width = Int(Float(display.width) * filter.pointPixelScale)
        how.height = Int(Float(display.height) * filter.pointPixelScale)
        how.showsCursor = true
        return (filter, how)
    }

    private static func target(_ path: String, _ ending: String) throws -> URL {
        let url = URL(fileURLWithPath: (path as NSString).expandingTildeInPath)
        guard url.path.hasPrefix(NSHomeDirectory() + "/"), url.pathExtension.lowercased() == ending else { throw Trouble(say: "give a .\(ending) file in the person's folders") }
        guard !FileManager.default.fileExists(atPath: url.path) else { throw Trouble(say: "this file exists already, choose another name") }
        return url
    }

    private func capture(_ path: String) async throws -> String {
        let url = try Self.target(path, "png"), (filter, how) = try await Self.sight()
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: how)
        guard let data = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:]) else { throw Trouble(say: "no picture") }
        try data.write(to: url)
        return "the screen is saved in \(Self.short(url)), \(image.width) x \(image.height), \(data.count / 1024) KB"
    }

    private func film(_ path: String, seconds: Double) async throws -> String {
        guard #available(macOS 15.0, *) else { throw Trouble(say: "this Mac is too old to record its screen this way") }
        let url = try Self.target(path, "mp4"), (filter, how) = try await Self.sight(), length = min(max(seconds, 1), 120)
        how.minimumFrameInterval = CMTime(value: 1, timescale: 30)
        let stream = SCStream(filter: filter, configuration: how, delegate: self), settings = SCRecordingOutputConfiguration(), watcher = Recording()
        settings.outputURL = url
        settings.outputFileType = .mp4
        settings.videoCodecType = .h264
        try stream.addRecordingOutput(SCRecordingOutput(configuration: settings, delegate: watcher))
        try await stream.startCapture()
        try await Task.sleep(nanoseconds: UInt64(length * 1_000_000_000))
        try await stream.stopCapture()
        for _ in 0..<50 where !watcher.ended { try await Task.sleep(nanoseconds: 100_000_000) }
        let real = try await AVURLAsset(url: url).load(.duration).seconds
        guard real > 0.5 else { throw Trouble(say: "nothing was recorded") }
        return "the screen was recorded for \(String(format: "%.1f", real)) seconds in \(Self.short(url))"
    }

    private func bluetooth(_ action: String, _ name: String) async throws -> [String] {
        if ["on", "off"].contains(action) {
            typealias Switch = @convention(c) (Int32) -> Void
            guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "IOBluetoothPreferenceSetControllerPowerState") else {
                throw Trouble(say: "this Mac only lets the person turn Bluetooth on or off")
            }
            unsafeBitCast(symbol, to: Switch.self)(action == "on" ? 1 : 0)
            try await Task.sleep(nanoseconds: 1_500_000_000)
        }
        guard let radio = IOBluetoothHostController.default() else { throw Trouble(say: "no Bluetooth on this Mac") }
        let lit = radio.powerState == kBluetoothHCIPowerStateON
        if ["on", "off"].contains(action), lit != (action == "on") { throw Trouble(say: "the Mac did not turn Bluetooth \(action)") }
        let known = (IOBluetoothDevice.pairedDevices() as? [IOBluetoothDevice]) ?? []
        if ["connect", "disconnect"].contains(action) {
            guard lit else { throw Trouble(say: "Bluetooth is off") }
            let wanted = Self.plain(name)
            let close = known.filter { Self.plain($0.name ?? "") == wanted }.first ?? known.first { !wanted.isEmpty && Self.plain($0.name ?? "").contains(wanted) }
            guard let device = close else {
                throw Trouble(say: "no paired device has this name. Known: \(known.compactMap(\.name).joined(separator: ", ")). A new device must be paired by the person, open the page bluetooth for them")
            }
            let hidden = Unmanaged.passRetained(device), joins = action == "connect"
            let address = UInt(bitPattern: hidden.toOpaque())
            _ = await Task.detached { () -> IOReturn in
                guard let pointer = UnsafeMutableRawPointer(bitPattern: address) else { return kIOReturnError }
                let device = Unmanaged<IOBluetoothDevice>.fromOpaque(pointer).takeRetainedValue()
                return joins ? device.openConnection() : device.closeConnection()
            }.value
            for _ in 0..<30 where device.isConnected() != joins { try await Task.sleep(nanoseconds: 200_000_000) }
            guard device.isConnected() == joins else { throw Trouble(say: "\(device.name ?? name) did not \(action): it may be off or too far") }
        }
        return ["bluetooth: \(lit ? "on" : "off")"] + known.map { "paired «\($0.name ?? "?")»: \($0.isConnected() ? "connected" : "not connected")" }
    }

    private func volume(_ value: String) async throws -> String {
        guard let level = Int(value), (0...100).contains(level) else { throw Trouble(say: "give a number from 0 to 100") }
        _ = await Self.tool("/usr/bin/osascript", ["-e", "set volume output volume \(level)"])
        let now = await Self.tool("/usr/bin/osascript", ["-e", "output volume of (get volume settings)"]).text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let real = Int(now), abs(real - level) <= 2 else { throw Trouble(say: "the volume stayed at \(now)") }
        return "the volume is at \(real) of 100"
    }

    private func unpacked<T>(_ path: String, _ work: (URL) async throws -> T) async throws -> T {
        let url = URL(fileURLWithPath: (path as NSString).expandingTildeInPath), files = FileManager.default
        guard files.fileExists(atPath: url.path) else { throw Trouble(say: "no such file") }
        if url.pathExtension.lowercased() == "app" { return try await work(url) }
        let room = files.temporaryDirectory.appendingPathComponent("ssme-\(UUID().uuidString)")
        try files.createDirectory(at: room, withIntermediateDirectories: true)
        let result: Result<T, Error>
        let disk = url.pathExtension.lowercased() == "dmg"
        do {
            switch url.pathExtension.lowercased() {
            case "dmg":
                guard await Self.tool("/usr/bin/hdiutil", ["attach", url.path, "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", room.path]).status == 0 else {
                    throw Trouble(say: "this disk image does not open by itself; it may ask to accept a licence, which only the person can do")
                }
            case "zip":
                guard await Self.tool("/usr/bin/ditto", ["-x", "-k", url.path, room.path]).status == 0 else { throw Trouble(say: "this archive does not open") }
            case "pkg", "mpkg": throw Trouble(say: "this installer asks for the password of the Mac: only the person can run it")
            default: throw Trouble(say: "give a .dmg, a .zip or a .app")
            }
            let first = (try? files.contentsOfDirectory(at: room, includingPropertiesForKeys: nil)) ?? []
            let deeper = first.filter { $0.pathExtension.isEmpty && !$0.path.hasSuffix("/Applications") }.flatMap { (try? files.contentsOfDirectory(at: $0, includingPropertiesForKeys: nil)) ?? [] }
            let found = (first + deeper).filter { $0.pathExtension == "app" }
            guard found.count == 1, let app = found.first else { throw Trouble(say: found.isEmpty ? "there is no application inside" : "there are several applications inside: \(found.map(\.lastPathComponent).joined(separator: ", "))") }
            result = .success(try await work(app))
        } catch {
            result = .failure(error)
        }
        if disk { _ = await Self.tool("/usr/bin/hdiutil", ["detach", room.path, "-force"]) }
        try? files.removeItem(at: room)
        return try result.get()
    }

    private func identity(_ app: URL) async throws -> [String: Any] {
        guard let bundle = Bundle(url: app), let id = bundle.bundleIdentifier else { throw Trouble(say: "this application is broken") }
        let verdict = await Self.tool("/usr/sbin/spctl", ["--assess", "--type", "execute", "-v", app.path])
        let signed = await Self.tool("/usr/bin/codesign", ["-dv", "--verbose=4", app.path]).text.split(separator: "\n").first { $0.hasPrefix("Authority=") }
        return [
            "ok": true, "id": id, "name": app.deletingPathExtension().lastPathComponent, "version": bundle.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?",
            "author": signed.map { $0.replacingOccurrences(of: "Authority=", with: "").replacingOccurrences(of: "Developer ID Application: ", with: "") } ?? "",
            "accepted": verdict.status == 0, "installed": locate(id) != nil || FileManager.default.fileExists(atPath: "\(shelf)/\(app.lastPathComponent)")
        ]
    }

    private func install(_ path: String) async throws -> String {
        let source = URL(fileURLWithPath: (path as NSString).expandingTildeInPath)
        return try await unpacked(path) { app in
            let known = try await self.identity(app)
            guard known["accepted"] as? Bool == true else { throw Trouble(say: "macOS does not recognise who made this application: SSME does not install it") }
            guard known["installed"] as? Bool != true else { throw Trouble(say: "this application is already installed") }
            let files = FileManager.default, home = files.isWritableFile(atPath: shelf) ? shelf : NSHomeDirectory() + "/Applications"
            let place = URL(fileURLWithPath: home).appendingPathComponent(app.lastPathComponent)
            guard !files.fileExists(atPath: place.path) else { throw Trouble(say: "this application is already installed") }
            guard await Self.tool("/usr/bin/ditto", [app.path, place.path]).status == 0 else {
                try? files.removeItem(at: place)
                throw Trouble(say: "the copy to \(home) failed")
            }
            var mark = [UInt8](repeating: 0, count: 512)
            let size = getxattr(source.path, "com.apple.quarantine", &mark, mark.count, 0, 0)
            if size > 0 { setxattr(place.path, "com.apple.quarantine", mark, size, 0, 0) }
            guard await Self.tool("/usr/bin/codesign", ["--verify", "--strict", place.path]).status == 0 else { throw Trouble(say: "the installed copy is damaged") }
            return "installed: \(Self.short(place)), version \(known["version"] ?? "?"), made by \(known["author"] ?? "?")"
        }
    }

    private func movable(_ name: String) throws -> URL {
        guard let url = locate(name) else { throw Trouble(say: "this application is not installed") }
        let id = Bundle(url: url)?.bundleIdentifier ?? ""
        guard !url.path.hasPrefix("/System/"), !guarded.contains(id), id != Bundle.main.bundleIdentifier else { throw Trouble(say: "this application belongs to the Mac or to SSME") }
        guard NSRunningApplication.runningApplications(withBundleIdentifier: id).isEmpty else { throw Trouble(say: "this application is open: close it first") }
        return url
    }

    private func move(_ name: String, to folder: String) throws -> String {
        let whole = (folder as NSString).expandingTildeInPath
        guard whole.hasPrefix("/"), !whole.contains("/../") else { throw Trouble(say: "give the whole path of the folder, such as /Applications/Games") }
        let url = try movable(name), home = URL(fileURLWithPath: whole).standardizedFileURL
        guard home.path == shelf || home.path.hasPrefix(shelf + "/") || home.path.hasPrefix(NSHomeDirectory() + "/") else { throw Trouble(say: "choose /Applications or a folder of the person") }
        if url.deletingLastPathComponent().standardizedFileURL == home { return "it is already there: \(Self.short(url))" }
        try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true)
        let place = home.appendingPathComponent(url.lastPathComponent)
        guard !FileManager.default.fileExists(atPath: place.path) else { throw Trouble(say: "there is already one there") }
        try FileManager.default.moveItem(at: url, to: place)
        return "moved from \(Self.short(url)) to \(Self.short(place))"
    }

    private func remove(_ name: String) throws -> String {
        let url = try movable(name)
        var kept: NSURL?
        try FileManager.default.trashItem(at: url, resultingItemURL: &kept)
        guard !FileManager.default.fileExists(atPath: url.path) else { throw Trouble(say: "the application is still there") }
        return "\(url.lastPathComponent) is in the Trash and can be put back. Its documents and settings were not touched"
    }
}

@available(macOS 15.0, *)
private final class Recording: NSObject, SCRecordingOutputDelegate, @unchecked Sendable {
    private(set) var ended = false
    func recordingOutputDidFinishRecording(_ recordingOutput: SCRecordingOutput) { ended = true }
    func recordingOutput(_ recordingOutput: SCRecordingOutput, didFailWithError error: Error) { ended = true }
}
