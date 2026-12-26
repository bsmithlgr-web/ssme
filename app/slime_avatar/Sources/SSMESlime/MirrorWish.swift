import Foundation

enum MirrorWish {
    case show, full, small, hide

    static func read(_ said: String) -> MirrorWish? {
        let words = said.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).replacingOccurrences(of: "[^a-z]+", with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces)
        let start = "^(ssme )?(peux tu |tu peux |can you |please )?", end = "( maintenant| now| s il te plait| stp| please| por favor)?$"
        let mirror = "(me |moi )?(le|the|el|o|ton|your|tu|seu) (monde )?(miroir|mirror|espejo|espelho)( world)?"
        let show = "(montre|montrer|affiche|afficher|ouvre|ouvrir|mets|mettre|show|open|put|muestra|abre|mostra|mostre|pon)( moi| me)? "
        let wide = "( en| in| a| em)? ?(plein ecran|tout l ecran|grand|full ?screen|pantalla completa|tela cheia)"
        func holds(_ rule: String) -> Bool { words.range(of: start + rule + end, options: .regularExpression) != nil }
        if holds(show + mirror + wide) || holds("(agrandis|agrandir|elargis|enlarge|agranda|aumenta) " + mirror + "(\(wide))?") || holds("(make|passe) " + mirror + wide) { return .full }
        if holds("(reduis|reduire|rapetisse|shrink|reduce|reduz) " + mirror) || holds("(make) " + mirror + " (small|smaller)") || holds("(mets|remets|put|montre|show) " + mirror + "( en| in)? (petit|small)") { return .small }
        if holds(show + mirror) { return .show }
        if holds("(cache|cacher|ferme|fermer|hide|close|oculta|esconde|cierra|fecha) " + mirror) { return .hide }
        return nil
    }
}
