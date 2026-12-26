import AppKit
import Darwin

@MainActor
final class Ledger {
    private let place: URL
    private(set) var made: [pid_t: Double] = [:]

    init(_ folder: URL = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme")) {
        place = folder.appendingPathComponent("mirror_apps.json")
        guard let data = try? Data(contentsOf: place), let held = try? JSONDecoder().decode([String: Double].self, from: data) else { return }
        for (key, start) in held { if let pid = pid_t(key), let now = Self.start(of: pid), abs(now - start) < 1 { made[pid] = start } }
    }

    static func start(of pid: pid_t) -> Double? {
        var info = proc_bsdinfo()
        guard proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, Int32(MemoryLayout<proc_bsdinfo>.size)) > 0 else { return nil }
        return Double(info.pbi_start_tvsec) + Double(info.pbi_start_tvusec) / 1_000_000
    }

    static let leaks = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme/leaks.log")

    static func leaked(_ who: String, _ place: CGRect, _ when: String) {
        let clock = DateFormatter()
        clock.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
        let line = Data("\(clock.string(from: Date())) \(who) \(Int(place.width))x\(Int(place.height)) \(when)\n".utf8)
        if let hand = try? FileHandle(forWritingTo: leaks) { hand.seekToEndOfFile(); hand.write(line); try? hand.close() } else { try? line.write(to: leaks) }
    }

    static func abroad(_ pids: Set<pid_t>) -> [(pid_t, CGRect)] {
        let theirs = MirrorScreen.theirs(), shown = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        return shown.compactMap { info in
            guard let pid = info[kCGWindowOwnerPID as String] as? pid_t, pids.contains(pid), let bounds = info[kCGWindowBounds as String] as? NSDictionary, let place = CGRect(dictionaryRepresentation: bounds),
                  place.width > 30, place.height > 30, theirs.contains(where: { $0.insetBy(dx: 3, dy: 3).intersects(place) }) else { return nil }
            return (pid, place)
        }
    }

    static func bears(_ pid: pid_t) -> Bool {
        var ask: [Int32] = [CTL_KERN, KERN_PROCARGS2, pid], size = 0
        guard sysctl(&ask, 3, nil, &size, nil, 0) == 0, size > 0 else { return false }
        var held = [UInt8](repeating: 0, count: size)
        guard sysctl(&ask, 3, &held, &size, nil, 0) == 0 else { return false }
        let words = String(decoding: held.prefix(size), as: UTF8.self).split(separator: "\0", omittingEmptySubsequences: true).prefix(14)
        return words.contains { $0.hasSuffix("/.ssme/desk") || $0.contains("/.ssme/office-mirror") }
    }

    func owns(_ pid: pid_t) -> Bool {
        guard let start = made[pid], let now = Self.start(of: pid) else { return false }
        return abs(now - start) < 1
    }

    func add(_ pid: pid_t) {
        guard let start = Self.start(of: pid) else { return }
        made[pid] = start
        write()
    }

    func drop(_ pid: pid_t) {
        guard made.removeValue(forKey: pid) != nil else { return }
        write()
    }

    private func write() {
        made = made.filter { owns($0.key) }
        try? FileManager.default.createDirectory(at: place.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? JSONEncoder().encode(Dictionary(uniqueKeysWithValues: made.map { (String($0.key), $0.value) })).write(to: place, options: .atomic)
    }
}
