import Foundation

enum Figures {
    private static let point = #/\b(point|virgule|coma|vírgula|komma)\b/#
    private static let signs = #/\s*(?:,\s)?\s*([+\-−×÷*/()^%=])\s*/#

    private static let readers: [NumberFormatter] = {
        let own = Locale.preferredLanguages.prefix(1).map { String($0.prefix(2)) }
        return (own + ["en", "fr", "es", "pt"]).map { code in
            let reader = NumberFormatter()
            reader.locale = Locale(identifier: code)
            reader.numberStyle = .spellOut
            reader.isLenient = true
            return reader
        }
    }()

    static func read(_ text: String) -> String {
        guard text.count < 400, text.firstMatch(of: point) != nil else { return text }
        var out = "", rest = text[...]
        while !rest.isEmpty {
            let sign = rest.firstMatch(of: signs)
            let piece = String(rest[..<(sign?.range.lowerBound ?? rest.endIndex)]).trimmingCharacters(in: .whitespaces)
            if !piece.isEmpty {
                guard let figure = figure(piece) else { return text }
                out += figure
            }
            guard let sign else { break }
            out += " \(sign.output.1) "
            rest = rest[sign.range.upperBound...]
        }
        return out.replacingOccurrences(of: "  ", with: " ").trimmingCharacters(in: .whitespaces)
    }

    static func inTheirPoint(_ table: String, _ point: String = Locale.current.decimalSeparator ?? ".") -> String {
        table.split(separator: "\n", omittingEmptySubsequences: false).map { row in
            row.split(separator: "\t", omittingEmptySubsequences: false).map { cell in
                guard let found = cell.wholeMatch(of: #/\s*(-?\d+)([.,])(\d{1,2})\s*/#), found.output.2 != point[...] else { return String(cell) }
                return "\(found.output.1)\(point)\(found.output.3)"
            }.joined(separator: "\t")
        }.joined(separator: "\n")
    }

    private static func figure(_ piece: String) -> String? {
        if piece.allSatisfy({ $0.isNumber || ",. \u{202F}\u{00A0}".contains($0) }) { return piece }
        for reader in readers {
            if let number = reader.number(from: piece.lowercased()) { return String(format: "%.12g", number.doubleValue) }
        }
        return nil
    }
}
