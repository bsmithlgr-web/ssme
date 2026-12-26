import AppKit

@MainActor
enum OwnOffice {
    static let identity = "org.libreoffice.script"
    private static let home = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme/office-mirror")

    static func astray(_ window: CGRect, on room: CGRect?) -> CGFloat {
        guard let room, room.contains(window.origin) else { return 0 }
        return room.minY
    }

    static func leaves(_ order: String, _ words: String) -> Bool {
        let said = words.lowercased().folding(options: .diacriticInsensitive, locale: nil).trimmingCharacters(in: .whitespaces)
        if order == "key" { return said.split(whereSeparator: { " ,".contains($0) }).contains { $0 == "cmd+q" || $0 == "command+q" } }
        let last = (said.components(separatedBy: ">").last ?? said).trimmingCharacters(in: .whitespaces)
        return ["quit", "quitter", "salir", "sair", "exit"].contains { last == $0 || last.hasPrefix($0 + " libreoffice") || last.hasPrefix($0 + " de libreoffice") }
    }

    static func configuration(for url: URL, opening file: URL?) -> NSWorkspace.OpenConfiguration {
        prepare(url)
        let how = NSWorkspace.OpenConfiguration()
        how.activates = false
        how.hides = true
        how.addsToRecentItems = false
        how.createsNewApplicationInstance = true
        how.arguments = ["-env:UserInstallation=\(home.absoluteString.trimmingCharacters(in: CharacterSet(charactersIn: "/")))", "--norestore", "--nologo", "--nofirststartwizard"] + (file.map { [$0.path] } ?? [])
        return how
    }

    private static func prepare(_ url: URL) {
        let files = FileManager.default, user = home.appendingPathComponent("user"), settings = user.appendingPathComponent("registrymodifications.xcu")
        try? files.removeItem(at: home.appendingPathComponent(".lock"))
        if let now = try? String(contentsOf: settings, encoding: .utf8), now.contains("WarnAlienFormat") { return }
        try? files.createDirectory(at: user, withIntermediateDirectories: true)
        let desk = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent(".ssme/desk/office")
        try? files.createDirectory(at: desk, withIntermediateDirectories: true)
        let whole = Bundle(url: url)?.infoDictionary?["CFBundleShortVersionString"] as? String ?? "26.8", version = whole.split(separator: ".").prefix(2).joined(separator: "."), now = Int(Date().timeIntervalSince1970)
        let rows = [
            ("Setup/Office", "ooSetupInstCompleted", "true"), ("Setup/Product", "ooSetupLastVersion", version), ("Setup/Product", "LastTimeDonateShown", "\(now + 315_360_000)"), ("Setup/Product", "LastTimeGetInvolvedShown", "\(now + 315_360_000)"),
            ("Office.Common/Misc", "FirstRun", "false"), ("Office.Common/Misc", "ShowTipOfTheDay", "false"), ("Office.Common/Misc", "UseSystemFileDialog", "false"), ("Office.Recovery/RecoveryInfo", "Enabled", "false"),
            ("Office.Paths/Paths/org.openoffice.Office.Paths:NamedPath['Work']", "WritePath", desk.absoluteString),
            ("Office.Common/Save/Document", "WarnAlienFormat", "false"),
            ("Setup/Office/Factories/org.openoffice.Setup:Factory['com.sun.star.text.TextDocument']", "ooSetupFactoryDefaultFilter", "MS Word 2007 XML"),
            ("Setup/Office/Factories/org.openoffice.Setup:Factory['com.sun.star.sheet.SpreadsheetDocument']", "ooSetupFactoryDefaultFilter", "Calc MS Excel 2007 XML"),
            ("Setup/Office/Factories/org.openoffice.Setup:Factory['com.sun.star.presentation.PresentationDocument']", "ooSetupFactoryDefaultFilter", "Impress MS PowerPoint 2007 XML")
        ].map { "<item oor:path=\"/org.openoffice.\($0.0)\"><prop oor:name=\"\($0.1)\" oor:op=\"fuse\"><value>\($0.2)</value></prop></item>" }
        let text = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<oor:items xmlns:oor=\"http://openoffice.org/2001/registry\" xmlns:xs=\"http://www.w3.org/2001/XMLSchema\" xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\">\n\(rows.joined(separator: "\n"))\n</oor:items>\n"
        try? Data(text.utf8).write(to: settings, options: .atomic)
    }
}
