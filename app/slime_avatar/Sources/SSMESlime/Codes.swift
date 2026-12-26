import AppKit
import LocalAuthentication

@MainActor
enum Codes {
    static let sources = ["com.apple.MobileSMS"]
    private static let speaks = "code|verif|otp|passcode|one.time|pin\\b|codigo|clave|senha|confirm"
    private static let money = "paiement|payment|payer|\\bpay\\b|achat|purchase|virement|transfer|transaction|montant|amount|carte|\\bcard\\b|retrait|withdraw|pago|compra|pagamento|\\b(eur|usd|kes|xaf|xof|cdf|gbp)\\b|[€$£]"
    private static let old = "hier|yesterday|ayer|ontem|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|monday|tuesday|wednesday|thursday|friday|saturday|sunday"

    private static func plain(_ text: String) -> String { text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).lowercased() }
    private static func has(_ pattern: String, _ text: String) -> Bool { text.range(of: pattern, options: .regularExpression) != nil }

    enum Trouble: String, Error {
        case none = "no recent message holds a code that names this site; the person may type it themself"
        case money = "this code is for a payment, so only the person types it"
        case refused = "the person did not give their fingerprint, so nothing was filled"
    }

    static func pick(from rows: [String], names: [String], now: Date = Date()) throws -> String {
        let names = names.map(plain).filter { $0.count > 2 }
        for row in rows.prefix(60) {
            let said = plain(row)
            guard has(speaks, said), names.contains(where: said.contains), fresh(said, now) else { continue }
            let bare = row.replacingOccurrences(of: "\\b\\d{1,2}[:h]\\d{2}(\\s?[AaPp][Mm])?", with: " ", options: .regularExpression)
            guard let place = bare.range(of: "(?<![\\d.,/-])(\\d{3}[ -]\\d{3}|\\d{4,8})(?![\\d/]|[.,]\\d)", options: .regularExpression) else { continue }
            if has(money, said) { throw Trouble.money }
            return bare[place].filter(\.isNumber)
        }
        throw Trouble.none
    }

    private static func fresh(_ said: String, _ now: Date) -> Bool {
        if has(old, said) { return false }
        guard let place = said.range(of: "\\b\\d{1,2}[:h]\\d{2}(\\s?[ap]m)?", options: .regularExpression) else { return has("\\b(now|maintenant|a l'instant|ahora|agora|just now)\\b", said) }
        let clock = String(said[place]), parts = clock.split(whereSeparator: { !$0.isNumber }).compactMap { Int($0) }
        guard parts.count >= 2 else { return false }
        var hour = parts[0] % 24
        if clock.hasSuffix("pm"), hour < 12 { hour += 12 }
        if clock.hasSuffix("am"), hour == 12 { hour = 0 }
        let here = Calendar.current.dateComponents([.hour, .minute], from: now), gap = (here.hour! * 60 + here.minute!) - (hour * 60 + parts[1])
        return (0...12).contains((gap + 1440) % 1440)
    }

    static func agreed(_ why: String) async -> Bool {
        let person = LAContext()
        person.touchIDAuthenticationAllowableReuseDuration = 0
        var trouble: NSError?
        guard person.canEvaluatePolicy(.deviceOwnerAuthentication, error: &trouble) else { return false }
        return (try? await person.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: why)) ?? false
    }
}
