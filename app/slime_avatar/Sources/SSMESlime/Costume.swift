import SwiftUI
import simd

enum Costume: String, CaseIterable {
    case none, detective, accountant, writer, painter, postman, scholar, musician, builder, secretary, santa, nightcap, sunglasses, scarf, chef, party, spectator

    private static let trades: [(Costume, [String])] = [
        (.accountant, ["numbers", "excel", "calc", "stocks", "bourse", "budget", "sheet"]),
        (.writer, ["pages", "word", "notes", "textedit", "journal", "docs", "writer", "bear"]),
        (.painter, ["keynote", "freeform", "photos", "figma", "canva", "paint", "impress", "powerpoint", "preview", "apercu", "aperçu", "imovie", "pixel"]),
        (.postman, ["mail", "messages", "whatsapp", "telegram", "slack", "gmail", "facetime", "signal", "discord", "messag"]),
        (.musician, ["music", "musique", "garageband", "podcasts", "spotify", "voice memos", "logic"]),
        (.secretary, ["calendar", "calendrier", "reminders", "rappels", "contacts", "clock", "horloge"]),
        (.spectator, ["apple tv", "youtube", "netflix", "prime video", "disney", "quicktime", "vlc", "vimeo"]),
        (.chef, ["marmiton", "recipe", "recette", "cuisine", "cooking", "allrecipes", "food"]),
        (.scholar, ["dictionary", "dictionnaire", "books", "livres", "wikipedia", "chess", "échecs", "echecs", "xcode", "shortcuts", "raccourcis"]),
        (.builder, ["finder", "fichiers", "files", "system settings", "réglages", "terminal"]),
        (.detective, ["chrome", "safari", "firefox", "google", "bing", "duckduckgo", "maps", "plans", "app store", "weather", "météo", "web"])
    ]

    static func leisure(on date: Date, besides last: Costume, calendar: Calendar = .current) -> Costume {
        let month = calendar.component(.month, from: date), day = calendar.component(.day, from: date), hour = calendar.component(.hour, from: date)
        var closet: [Costume] = [.none, .musician, .writer]
        if month == 12 && day >= 10 || month == 1 && day <= 3 { closet += [.santa, .santa, .santa] }
        if month == 12 && day == 31 || month == 1 && day == 1 { closet += [.party, .party, .party] }
        if [11, 12, 1, 2].contains(month) { closet += [.scarf, .scarf] }
        if (10...17).contains(hour) { closet += [4, 5, 6, 7, 8, 9].contains(month) ? [.sunglasses, .sunglasses] : [.sunglasses] }
        if hour >= 22 || hour < 6 { closet += [.nightcap, .nightcap] }
        return closet.filter { $0 != last }.randomElement() ?? .none
    }

    private static let names: [(Costume, [String])] = [
        (.sunglasses, ["lunettes de soleil", "sunglasses", "gafas de sol", "oculos de sol"]),
        (.spectator, ["lunettes 3d", "lunettes de cinema", "3d glasses", "cinema"]),
        (.nightcap, ["bonnet de nuit", "nightcap", "gorro de dormir"]),
        (.santa, ["noel", "santa", "christmas", "navidad", "natal"]),
        (.builder, ["chantier", "casque jaune", "builder", "hard hat", "constructeur"]),
        (.musician, ["casque audio", "ecouteurs", "musicien", "headphones", "musician", "auriculares"]),
        (.detective, ["detective", "sherlock", "enqueteur"]),
        (.scholar, ["diplome", "toque de diplome", "etudiant", "savant", "graduate", "scholar"]),
        (.chef, ["cuisinier", "cuisiniere", "chef", "toque", "cook", "cocinero", "cozinheiro"]),
        (.painter, ["beret", "peintre", "artiste", "painter", "pintor"]),
        (.postman, ["facteur", "postier", "postman", "cartero", "carteiro"]),
        (.secretary, ["haut de forme", "chapeau haut", "magicien", "top hat"]),
        (.accountant, ["comptable", "visiere", "accountant", "contador"]),
        (.scarf, ["echarpe", "scarf", "bufanda", "cachecol"]),
        (.party, ["fete", "anniversaire", "party", "birthday", "fiesta", "festa"]),
        (.writer, ["lunettes", "ecrivain", "glasses", "gafas", "oculos", "writer"])
    ]

    enum Wish: Equatable { case change, wear(Costume), bare }

    static func wish(in said: String) -> Wish? {
        let words = " " + said.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).lowercased().replacingOccurrences(of: "[^a-z0-9]+", with: " ", options: .regularExpression) + " "
        guard words.split(separator: " ").count < 12 else { return nil }
        func says(_ list: [String]) -> Bool { list.contains { words.contains(" \($0) ") } }
        let clothes = ["habit", "habits", "tenue", "vetement", "vetements", "chapeau", "costume", "outfit", "clothes", "hat", "bonnet", "lunettes", "echarpe", "beret", "toque", "visiere", "casque", "scarf", "glasses", "sunglasses", "headphones", "nightcap", "ropa", "sombrero", "roupa", "chapeu", "gorro", "gafas", "bufanda", "cachecol"]
        guard !says(["panier", "achete", "acheter", "commande", "cherche", "trouve", "prix", "son", "volume", "dossier", "document", "fichier", "page", "cart", "buy", "find", "price", "file"]) else { return nil }
        if says(["enleve", "retire", "ote", "take off", "remove", "quitate", "tira"]), says(clothes) { return .bare }
        let itself = says(["habille toi", "deguise toi", "mets toi en", "dress up", "dress as", "vistete", "disfrazate", "veste te"])
        let dresses = itself || says(clothes) && says(["mets", "remets", "porte", "wear", "put on", "ponte", "coloca", "poe"])
        if dresses, let named = names.first(where: { $0.1.contains { words.contains(" \($0) ") } }) { return .wear(named.0) }
        let changes = says(["change", "changer", "changes", "cambia", "cambiate", "muda", "troca", "autre", "another", "new"])
        return itself || changes && says(clothes) ? .change : nil
    }

    static func fitting(_ label: String?, _ moment: SlimeMoment) -> Costume {
        guard ![.offline, .frozen, .sleepy, .approval, .calm, .hello].contains(moment) else { return .none }
        let name = (label ?? "").lowercased()
        if !name.isEmpty, let trade = trades.first(where: { $0.1.contains { name.contains($0) } }) { return trade.0 }
        switch moment {
        case .searching, .navigating: return .detective
        case .reading, .verifying: return .scholar
        case .writing: return .writer
        case .drawing: return .painter
        case .sharing: return .postman
        case .downloading: return .builder
        default: return .none
        }
    }
}

@MainActor
final class SlimePose {
    var body = SIMD4<Float>(repeating: 0)
    var turn: Float = 0

    var head: CGPoint {
        let high = -0.70 + 1.40 * (1 - body.x * 0.42)
        return CGPoint(x: Double(body.y * (high + 0.72) * 0.42) / 1.46 * 94, y: -Double(high + body.w - 0.16) / 1.46 * 94)
    }
}

struct CostumeView: View {
    let costume: Costume
    let pose: SlimePose
    let still: Bool

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 60, paused: still || costume == .none)) { _ in
            let head = pose.head
            Canvas { context, size in
                context.translateBy(x: size.width / 2 + head.x, y: size.height / 2 + head.y)
                context.rotate(by: .radians(Double(pose.body.y) * 0.34))
                context.scaleBy(x: 1 + Double(pose.body.x) * 0.24, y: 1 - Double(pose.body.x) * 0.2)
                context.translateBy(x: Double(pose.turn) * 3, y: 0)
                Self.draw(costume, &context)
            }
        }
        .allowsHitTesting(false)
        .id(costume)
        .transition(.asymmetric(insertion: .offset(y: -34).combined(with: .opacity), removal: .offset(y: -20).combined(with: .opacity)))
    }

    private static func shine(_ top: Color, _ low: Color, _ from: CGFloat, _ to: CGFloat) -> GraphicsContext.Shading {
        .linearGradient(Gradient(colors: [top, low]), startPoint: CGPoint(x: -14, y: from), endPoint: CGPoint(x: 12, y: to))
    }

    private static func colour(_ hex: String) -> Color { Color(hex: hex) ?? .gray }

    private static func dome(_ wide: CGFloat, _ high: CGFloat, _ base: CGFloat) -> Path {
        Path { p in
            p.move(to: CGPoint(x: -wide, y: base))
            p.addCurve(to: CGPoint(x: 0, y: base - high), control1: CGPoint(x: -wide * 1.04, y: base - high * 0.72), control2: CGPoint(x: -wide * 0.62, y: base - high))
            p.addCurve(to: CGPoint(x: wide, y: base), control1: CGPoint(x: wide * 0.62, y: base - high), control2: CGPoint(x: wide * 1.04, y: base - high * 0.72))
            p.addQuadCurve(to: CGPoint(x: -wide, y: base), control: CGPoint(x: 0, y: base + 11))
        }
    }

    private static func gleam(_ context: inout GraphicsContext, _ path: Path, _ strength: Double = 0.4) {
        var inside = context
        inside.clip(to: path)
        inside.addFilter(.blur(radius: 3))
        let box = path.boundingRect
        inside.fill(Path(ellipseIn: CGRect(x: box.minX + box.width * 0.16, y: box.minY + box.height * 0.10, width: box.width * 0.34, height: box.height * 0.30)), with: .color(.white.opacity(strength)))
    }

    private static func draw(_ costume: Costume, _ context: inout GraphicsContext) {
        context.addFilter(.shadow(color: Color(red: 0.03, green: 0.07, blue: 0.22).opacity(0.38), radius: 2.4, y: 1.6))
        switch costume {
        case .none: break
        case .detective:
            let left = Path { p in
                p.move(to: CGPoint(x: -34, y: 6)); p.addQuadCurve(to: CGPoint(x: -58, y: 18), control: CGPoint(x: -52, y: 4)); p.addQuadCurve(to: CGPoint(x: -26, y: 15), control: CGPoint(x: -42, y: 21)); p.closeSubpath()
            }
            let right = left.applying(CGAffineTransform(scaleX: -1, y: 1)), crown = dome(38, 44, 9)
            for brim in [left, right] { context.fill(brim, with: shine(colour("#A9794A"), colour("#5E3D22"), 0, 20)) }
            context.fill(crown, with: shine(colour("#CFA26C"), colour("#7E5430"), -34, 14))
            var cloth = context
            cloth.clip(to: crown)
            for step in stride(from: -40.0, through: 40, by: 9) {
                cloth.stroke(Path { $0.move(to: CGPoint(x: step, y: -40)); $0.addLine(to: CGPoint(x: step * 1.12, y: 20)) }, with: .color(colour("#5E3D22").opacity(0.42)), lineWidth: 1.5)
                cloth.stroke(Path { $0.move(to: CGPoint(x: -44, y: step)); $0.addLine(to: CGPoint(x: 44, y: step)) }, with: .color(colour("#F3D9AE").opacity(0.34)), lineWidth: 1.3)
            }
            let flap = Path { p in p.move(to: CGPoint(x: 0, y: -36)); p.addQuadCurve(to: CGPoint(x: -25, y: -6), control: CGPoint(x: -27, y: -30)); p.addQuadCurve(to: CGPoint(x: 0, y: -14), control: CGPoint(x: -10, y: -4)); p.addQuadCurve(to: CGPoint(x: 25, y: -6), control: CGPoint(x: 10, y: -4)); p.addQuadCurve(to: CGPoint(x: 0, y: -36), control: CGPoint(x: 27, y: -30)) }
            context.fill(flap, with: shine(colour("#B98752"), colour("#6B4526"), -34, -2))
            for side in [-1.0, 1.0] { context.fill(Path(ellipseIn: CGRect(x: side * 8 - 7, y: -40, width: 14, height: 8)).applying(CGAffineTransform(rotationAngle: side * 0.12)), with: .color(colour("#4A2E18"))) }
            context.fill(Path(ellipseIn: CGRect(x: -3.5, y: -39, width: 7, height: 7)), with: .color(colour("#7E5430")))
            gleam(&context, crown, 0.26)
        case .accountant:
            let band = Path { p in p.move(to: CGPoint(x: -43, y: 22)); p.addQuadCurve(to: CGPoint(x: 43, y: 22), control: CGPoint(x: 0, y: 2)); p.addLine(to: CGPoint(x: 44, y: 29)); p.addQuadCurve(to: CGPoint(x: -44, y: 29), control: CGPoint(x: 0, y: 9)); p.closeSubpath() }
            let peak = Path { p in p.move(to: CGPoint(x: -39, y: 27)); p.addQuadCurve(to: CGPoint(x: 39, y: 27), control: CGPoint(x: 0, y: 10)); p.addQuadCurve(to: CGPoint(x: 0, y: 36), control: CGPoint(x: 36, y: 37)); p.addQuadCurve(to: CGPoint(x: -39, y: 27), control: CGPoint(x: -36, y: 37)) }
            context.fill(peak, with: .linearGradient(Gradient(colors: [colour("#0F9D58").opacity(0.86), colour("#7DF0AE").opacity(0.62)]), startPoint: CGPoint(x: 0, y: 14), endPoint: CGPoint(x: 0, y: 38)))
            context.fill(band, with: shine(colour("#2B3A34"), colour("#121B18"), 8, 30))
            gleam(&context, peak, 0.5)
        case .writer:
            for side in [-1.0, 1.0] {
                let lens = Path(ellipseIn: CGRect(x: side * 20.5 - 16, y: 30, width: 32, height: 33))
                context.fill(lens, with: .color(.white.opacity(0.10)))
                context.stroke(lens, with: shine(colour("#F4C96B"), colour("#A8701E"), 30, 62), lineWidth: 2.6)
                context.stroke(Path { $0.addArc(center: CGPoint(x: side * 20.5, y: 46), radius: 11, startAngle: .degrees(205), endAngle: .degrees(255), clockwise: false) }, with: .color(.white.opacity(0.75)), lineWidth: 1.8)
            }
            context.stroke(Path { $0.move(to: CGPoint(x: -5, y: 44)); $0.addQuadCurve(to: CGPoint(x: 5, y: 44), control: CGPoint(x: 0, y: 39)) }, with: .color(colour("#C48A2E")), lineWidth: 2.6)
        case .painter:
            context.rotate(by: .degrees(-9))
            let cap = Path { p in p.move(to: CGPoint(x: -42, y: 9)); p.addCurve(to: CGPoint(x: 6, y: -24), control1: CGPoint(x: -52, y: -14), control2: CGPoint(x: -22, y: -27)); p.addCurve(to: CGPoint(x: 38, y: 11), control1: CGPoint(x: 36, y: -21), control2: CGPoint(x: 47, y: -2)); p.addQuadCurve(to: CGPoint(x: -42, y: 9), control: CGPoint(x: 0, y: 22)) }
            context.fill(cap, with: shine(colour("#E8455F"), colour("#8E1230"), -22, 16))
            context.stroke(Path { $0.move(to: CGPoint(x: 2, y: -24)); $0.addQuadCurve(to: CGPoint(x: 6, y: -33), control: CGPoint(x: 1, y: -30)) }, with: .color(colour("#8E1230")), style: StrokeStyle(lineWidth: 3.6, lineCap: .round))
            gleam(&context, cap, 0.42)
        case .postman:
            let crown = Path { p in p.move(to: CGPoint(x: -36, y: 8)); p.addCurve(to: CGPoint(x: 0, y: -30), control1: CGPoint(x: -50, y: -16), control2: CGPoint(x: -30, y: -30)); p.addCurve(to: CGPoint(x: 36, y: 8), control1: CGPoint(x: 30, y: -30), control2: CGPoint(x: 50, y: -16)); p.addQuadCurve(to: CGPoint(x: -36, y: 8), control: CGPoint(x: 0, y: 18)) }
            let peak = Path { p in p.move(to: CGPoint(x: -33, y: 10)); p.addQuadCurve(to: CGPoint(x: 33, y: 10), control: CGPoint(x: 0, y: 19)); p.addQuadCurve(to: CGPoint(x: -33, y: 10), control: CGPoint(x: 0, y: 38)) }
            context.fill(crown, with: shine(colour("#3E6BD8"), colour("#142A6E"), -28, 14))
            context.stroke(Path { $0.move(to: CGPoint(x: -36, y: 5)); $0.addQuadCurve(to: CGPoint(x: 36, y: 5), control: CGPoint(x: 0, y: 15)) }, with: .color(colour("#F2C14E")), lineWidth: 3.4)
            context.fill(peak, with: shine(colour("#24304F"), colour("#0A1022"), 10, 30))
            let letter = CGRect(x: -9, y: -17, width: 18, height: 13)
            context.fill(Path(roundedRect: letter, cornerRadius: 2.4), with: .color(colour("#FFE9B0")))
            context.stroke(Path { $0.move(to: CGPoint(x: -8, y: -15.5)); $0.addLine(to: CGPoint(x: 0, y: -9)); $0.addLine(to: CGPoint(x: 8, y: -15.5)) }, with: .color(colour("#B97A10")), lineWidth: 1.6)
            gleam(&context, crown, 0.36)
        case .scholar:
            context.fill(Path { p in p.move(to: CGPoint(x: -28, y: -6)); p.addLine(to: CGPoint(x: 28, y: -6)); p.addQuadCurve(to: CGPoint(x: 31, y: 12), control: CGPoint(x: 33, y: 4)); p.addQuadCurve(to: CGPoint(x: -31, y: 12), control: CGPoint(x: 0, y: 23)); p.addQuadCurve(to: CGPoint(x: -28, y: -6), control: CGPoint(x: -33, y: 4)) }, with: shine(colour("#2C3563"), colour("#10142E"), -6, 18))
            let board = Path { p in p.move(to: CGPoint(x: 0, y: -33)); p.addLine(to: CGPoint(x: 52, y: -15)); p.addLine(to: CGPoint(x: 0, y: 5)); p.addLine(to: CGPoint(x: -52, y: -15)); p.closeSubpath() }
            context.fill(board, with: shine(colour("#4A58A0"), colour("#1A2150"), -32, 6))
            context.stroke(board, with: .color(.white.opacity(0.22)), lineWidth: 1)
            context.stroke(Path { $0.move(to: CGPoint(x: 0, y: -14)); $0.addQuadCurve(to: CGPoint(x: 41, y: 10), control: CGPoint(x: 36, y: -14)) }, with: .color(colour("#F2C14E")), lineWidth: 2.2)
            context.fill(Path(roundedRect: CGRect(x: 37.5, y: 9, width: 7, height: 14), cornerRadius: 3), with: .color(colour("#F2C14E")))
        case .musician:
            context.stroke(Path { $0.move(to: CGPoint(x: -47, y: 40)); $0.addCurve(to: CGPoint(x: 47, y: 40), control1: CGPoint(x: -46, y: -20), control2: CGPoint(x: 46, y: -20)) }, with: shine(colour("#4B4F63"), colour("#15171F"), -10, 40), style: StrokeStyle(lineWidth: 6.4, lineCap: .round))
            for side in [-1.0, 1.0] {
                let cup = Path(roundedRect: CGRect(x: side * 49 - 9, y: 30, width: 18, height: 31), cornerRadius: 8.5)
                context.fill(cup, with: shine(colour("#FF6B88"), colour("#C2183C"), 30, 60))
                gleam(&context, cup, 0.6)
            }
        case .builder:
            let shell = dome(37, 38, 8)
            context.fill(shell, with: shine(colour("#FFD84D"), colour("#E08A00"), -30, 14))
            context.stroke(Path { $0.move(to: CGPoint(x: 0, y: -30)); $0.addQuadCurve(to: CGPoint(x: 0, y: 10), control: CGPoint(x: 2, y: -10)) }, with: .color(colour("#FFF0A8").opacity(0.9)), style: StrokeStyle(lineWidth: 7, lineCap: .round))
            context.fill(Path { p in p.move(to: CGPoint(x: -45, y: 8)); p.addQuadCurve(to: CGPoint(x: 45, y: 8), control: CGPoint(x: 0, y: 19)); p.addQuadCurve(to: CGPoint(x: -45, y: 8), control: CGPoint(x: 0, y: 32)) }, with: shine(colour("#FFC629"), colour("#C97400"), 8, 26))
            gleam(&context, shell, 0.55)
        case .secretary:
            let tube = Path { p in p.move(to: CGPoint(x: -23, y: 6)); p.addQuadCurve(to: CGPoint(x: -26, y: -34), control: CGPoint(x: -20, y: -14)); p.addQuadCurve(to: CGPoint(x: 26, y: -34), control: CGPoint(x: 0, y: -41)); p.addQuadCurve(to: CGPoint(x: 23, y: 6), control: CGPoint(x: 20, y: -14)); p.addQuadCurve(to: CGPoint(x: -23, y: 6), control: CGPoint(x: 0, y: 14)) }
            context.fill(Path { p in p.move(to: CGPoint(x: -43, y: 2)); p.addQuadCurve(to: CGPoint(x: 43, y: 2), control: CGPoint(x: 0, y: 14)); p.addQuadCurve(to: CGPoint(x: -43, y: 2), control: CGPoint(x: 0, y: 28)) }, with: shine(colour("#3A3F58"), colour("#0C0E18"), 0, 20))
            context.fill(tube, with: shine(colour("#4A5070"), colour("#12141F"), -36, 10))
            context.stroke(Path { $0.move(to: CGPoint(x: -22.5, y: 0)); $0.addQuadCurve(to: CGPoint(x: 22.5, y: 0), control: CGPoint(x: 0, y: 8)) }, with: .color(colour("#FF5A5F")), lineWidth: 7)
            gleam(&context, tube, 0.34)
        case .santa:
            let cap = Path { p in
                p.move(to: CGPoint(x: -38, y: 7)); p.addCurve(to: CGPoint(x: 6, y: -41), control1: CGPoint(x: -36, y: -22), control2: CGPoint(x: -18, y: -42))
                p.addCurve(to: CGPoint(x: 52, y: -4), control1: CGPoint(x: 30, y: -40), control2: CGPoint(x: 50, y: -28)); p.addCurve(to: CGPoint(x: 37, y: 6), control1: CGPoint(x: 46, y: -12), control2: CGPoint(x: 38, y: -8))
                p.addQuadCurve(to: CGPoint(x: -38, y: 7), control: CGPoint(x: 0, y: 17))
            }
            context.fill(cap, with: shine(colour("#FF4D55"), colour("#A60F22"), -36, 12))
            var fold = context
            fold.clip(to: cap)
            fold.stroke(Path { $0.move(to: CGPoint(x: 12, y: -34)); $0.addQuadCurve(to: CGPoint(x: 34, y: 4), control: CGPoint(x: 36, y: -24)) }, with: .color(colour("#7E0A18").opacity(0.45)), lineWidth: 3)
            gleam(&context, cap, 0.34)
            let fur = Path { p in p.move(to: CGPoint(x: -43, y: 6)); p.addQuadCurve(to: CGPoint(x: 43, y: 6), control: CGPoint(x: 0, y: 17)) }
            context.stroke(fur, with: shine(.white, colour("#D9E4F2"), 0, 20), style: StrokeStyle(lineWidth: 13, lineCap: .round))
            context.fill(Path(ellipseIn: CGRect(x: 44, y: -12, width: 17, height: 17)), with: shine(.white, colour("#D3DFF0"), -12, 8))
        case .nightcap:
            let cap = Path { p in
                p.move(to: CGPoint(x: -37, y: 8)); p.addCurve(to: CGPoint(x: -4, y: -36), control1: CGPoint(x: -38, y: -20), control2: CGPoint(x: -22, y: -36))
                p.addCurve(to: CGPoint(x: -56, y: 6), control1: CGPoint(x: -30, y: -44), control2: CGPoint(x: -56, y: -26)); p.addCurve(to: CGPoint(x: -37, y: 8), control1: CGPoint(x: -52, y: -4), control2: CGPoint(x: -44, y: -6))
            }
            let crown = dome(37, 42, 8)
            context.fill(cap, with: shine(colour("#8FA5FF"), colour("#4353B8"), -36, 12))
            context.fill(crown, with: shine(colour("#A9B9FF"), colour("#5063C8"), -34, 12))
            var stars = context
            stars.clip(to: crown)
            for (x, y, r) in [(-18.0, -12.0, 2.6), (4.0, -22.0, 3.2), (20.0, -8.0, 2.4), (-4.0, -4.0, 2.0)] { stars.fill(Path(ellipseIn: CGRect(x: x - r, y: y - r, width: r * 2, height: r * 2)), with: .color(colour("#FFE9A8").opacity(0.9))) }
            gleam(&context, crown, 0.3)
            context.stroke(Path { p in p.move(to: CGPoint(x: -41, y: 7)); p.addQuadCurve(to: CGPoint(x: 41, y: 7), control: CGPoint(x: 0, y: 17)) }, with: shine(colour("#EEF2FF"), colour("#B9C6F2"), 0, 20), style: StrokeStyle(lineWidth: 9, lineCap: .round))
            context.fill(Path(ellipseIn: CGRect(x: -64, y: 0, width: 15, height: 15)), with: shine(colour("#FFF3C9"), colour("#F2C14E"), 0, 16))
        case .sunglasses, .spectator:
            let film = costume == .spectator
            for side in [-1.0, 1.0] {
                let lens = Path(roundedRect: CGRect(x: side * 20.5 - 17, y: 32, width: 34, height: film ? 26 : 25), cornerSize: CGSize(width: film ? 6 : 12, height: film ? 6 : 12))
                let tint = film ? (side < 0 ? ("#FF5A6E", "#C2122E") : ("#4FA8FF", "#0B4FB8")) : ("#3A4163", "#0C0F1E")
                context.fill(lens, with: .linearGradient(Gradient(colors: [colour(tint.0).opacity(film ? 0.80 : 0.92), colour(tint.1).opacity(film ? 0.86 : 0.97)]), startPoint: CGPoint(x: side * 20.5 - 12, y: 32), endPoint: CGPoint(x: side * 20.5 + 12, y: 58)))
                context.stroke(lens, with: film ? .color(.white) : shine(colour("#565F86"), colour("#1A1E33"), 30, 60), lineWidth: film ? 3.4 : 2.4)
                context.stroke(Path { $0.move(to: CGPoint(x: side * 20.5 - 9, y: 46)); $0.addLine(to: CGPoint(x: side * 20.5 - 1, y: 37)) }, with: .color(.white.opacity(0.55)), style: StrokeStyle(lineWidth: 3, lineCap: .round))
            }
            context.stroke(Path { $0.move(to: CGPoint(x: -5, y: 41)); $0.addQuadCurve(to: CGPoint(x: 5, y: 41), control: CGPoint(x: 0, y: 37)) }, with: film ? .color(.white) : .color(colour("#2A3050")), lineWidth: 3.2)
        case .scarf:
            let wrap = Path { p in p.move(to: CGPoint(x: -50, y: 60)); p.addQuadCurve(to: CGPoint(x: 50, y: 60), control: CGPoint(x: 0, y: 84)); p.addQuadCurve(to: CGPoint(x: 51, y: 75), control: CGPoint(x: 55, y: 67)); p.addQuadCurve(to: CGPoint(x: -51, y: 75), control: CGPoint(x: 0, y: 101)); p.addQuadCurve(to: CGPoint(x: -50, y: 60), control: CGPoint(x: -55, y: 67)) }
            let tail = Path { p in p.move(to: CGPoint(x: 10, y: 80)); p.addLine(to: CGPoint(x: 28, y: 77)); p.addQuadCurve(to: CGPoint(x: 31, y: 107), control: CGPoint(x: 34, y: 92)); p.addLine(to: CGPoint(x: 14, y: 109)); p.closeSubpath() }
            for (cloth, top, low) in [(tail, "#F0485B", "#A31834"), (wrap, "#FF6474", "#C22340")] {
                context.fill(cloth, with: .linearGradient(Gradient(colors: [colour(top), colour(low)]), startPoint: CGPoint(x: 0, y: 62), endPoint: CGPoint(x: 0, y: 106)))
                var knit = context
                knit.clip(to: cloth)
                for step in stride(from: -60.0, through: 60, by: 15) { knit.stroke(Path { $0.move(to: CGPoint(x: step, y: 52)); $0.addLine(to: CGPoint(x: step + 6, y: 112)) }, with: .color(.white.opacity(0.55)), lineWidth: 4) }
            }
            context.fill(Path(ellipseIn: CGRect(x: 7, y: 71, width: 23, height: 18)), with: .linearGradient(Gradient(colors: [colour("#FF7F8C"), colour("#C22340")]), startPoint: CGPoint(x: 10, y: 71), endPoint: CGPoint(x: 26, y: 89)))
        case .chef:
            let puff = Path { p in
                p.addEllipse(in: CGRect(x: -40, y: -36, width: 36, height: 32)); p.addEllipse(in: CGRect(x: -19, y: -44, width: 40, height: 36)); p.addEllipse(in: CGRect(x: 6, y: -35, width: 35, height: 31))
                p.addRect(CGRect(x: -27, y: -22, width: 55, height: 26))
            }
            context.fill(puff, with: shine(.white, colour("#C9D6E8"), -42, 6))
            let band = Path { p in p.move(to: CGPoint(x: -31, y: -8)); p.addQuadCurve(to: CGPoint(x: 31, y: -8), control: CGPoint(x: 0, y: 1)); p.addLine(to: CGPoint(x: 33, y: 9)); p.addQuadCurve(to: CGPoint(x: -33, y: 9), control: CGPoint(x: 0, y: 20)); p.closeSubpath() }
            context.fill(band, with: shine(.white, colour("#B7C6DC"), -8, 18))
            for x in [-16.0, 0, 16] { context.stroke(Path { $0.move(to: CGPoint(x: x, y: -26)); $0.addLine(to: CGPoint(x: x * 0.94, y: -8)) }, with: .color(colour("#9DB0CC").opacity(0.7)), lineWidth: 1.6) }
        case .party:
            let cone = Path { p in p.move(to: CGPoint(x: 0, y: -44)); p.addLine(to: CGPoint(x: 27, y: 6)); p.addQuadCurve(to: CGPoint(x: -27, y: 6), control: CGPoint(x: 0, y: 15)); p.closeSubpath() }
            context.fill(cone, with: shine(colour("#B06BFF"), colour("#5A22C9"), -40, 12))
            var paper = context
            paper.clip(to: cone)
            for (step, tone) in [(-30.0, "#FFD84D"), (-16, "#4FE0C0"), (-2, "#FF7BAC")] { paper.stroke(Path { $0.move(to: CGPoint(x: -30, y: step + 9)); $0.addLine(to: CGPoint(x: 30, y: step - 5)) }, with: .color(colour(tone)), lineWidth: 5) }
            gleam(&context, cone, 0.3)
            for turn in 0..<8 { let a = Double(turn) * .pi / 4; context.stroke(Path { $0.move(to: CGPoint(x: 0, y: -45)); $0.addLine(to: CGPoint(x: cos(a) * 9, y: -45 + sin(a) * 9)) }, with: .color(colour("#FFD84D")), style: StrokeStyle(lineWidth: 3, lineCap: .round)) }
        }
    }
}
