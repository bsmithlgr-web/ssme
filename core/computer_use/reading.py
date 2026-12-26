from __future__ import annotations

import ast
import math
import operator
import re
import unicodedata
from typing import Optional

_WORD = re.compile(r"[a-z0-9]{3,}")
_COMMON = frozenset(
    "les des une est sur dans par pour avec que qui quoi quel quelle quels quelles combien comment aux son ses leur "
    "the and for with what which how many much who are was this that from cherche trouve dis moi donne selon ajoute".split()
)


def plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"(?<=\d)[\s.,](?=\d{3}\b)", "", folded)


def words(text: str) -> set[str]:
    return {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in _WORD.findall(plain(text))} - _COMMON


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", plain(text)))


def unfounded(text: str, known: str) -> list[str]:
    base = plain(known)
    loose = sorted(numbers(text) - numbers(known))
    names = re.findall(r"(?<![.!?…:»]\s)(?<!^)\b[A-ZÀ-Ý][\w-]{2,}", text)
    return loose + [name for name in dict.fromkeys(names) if plain(name) not in base]


_TONGUES = {
    "fr": "le la les des un une est dans sur avec pour et du au je mon ma mes ce cette que qui sous",
    "en": "the a an is in with for and of to my this that it me please create make put called enter save write find tell read what which how each its their them these from by they has have open add then into answer show without",
    "es": "el los las una es en con para y del al mi mis esta que por hoy nota escritorio crea haz pon",
    "pt": "o os as um uma na no com para e do da em meu minha esta que por cria faz coloca area trabalho",
    "it": "il lo gli una nel nella con per e di del mio mia questa che crea fai metti sulla scrivania",
    "de": "der die das ein eine ist im auf mit und von mein meine diese erstelle mach bitte schreibtisch",
}


def tongue(text: str) -> str:
    said = set(re.findall(r"[a-z]+", plain(text)))
    scores = {name: len(said & set(words.split())) for name, words in _TONGUES.items()}
    best = max(scores, key=lambda name: scores[name])
    rest = max(score for name, score in scores.items() if name != best)
    return best if scores[best] > rest else ""


_ORDER = re.compile(
    r"\b(cherche|trouve|retrouve|cree|fais|ecris|ouvre|range|mets|modifie|corrige|repare|calcule|ajoute|supprime|envoie|prepare|lis|remplace"
    r"|installe|desinstalle|retire|enleve|connecte|deconnecte|relie|active|desactive|allume|eteins|ferme|quitte|baisse|monte|augmente|capture|enregistre|filme|joue|resous|dessine|telecharge|change|regle|traduis|convertis"
    r"|install|uninstall|close|turn|play|solve|record|download"
    r"|renomme|deplace|copie|remplis|compare|find|search|create|make|write|open|sort|put|change|fix|add|delete|send|read|rename|move|copy"
    r"|busca|encuentra|crea|haz|escribe|abre|pon|corrige|cria|faz|escreve|procura)\b"
)
_CLAIM = re.compile(
    r"\b(je n'ai (pas|rien) (pu |reussi )?\w*(trouv|vu|ouvr|lire|acced)|j'ai (deja )?(cherch|regard|verifi|trouv|cre|ecri|rang|corrig|modifi|ajout|ouvert|envoy|supprim)"
    r"|c'est (fait|cree|range|corrige|envoye)|i (could not|couldn't|did not|didn't) find|i('ve| have) (searched|found|created|written|fixed|added)"
    r"|no (he|pude) (encontr|encontrado)|he (buscado|creado|encontrado))"
)


def claims_undone_work(reply: str, asked: str) -> bool:
    return bool(_ORDER.search(plain(asked)) and _CLAIM.search(plain(reply)))


_ELIDES = re.compile(r"\b(je|j|me|te|se|le|la|ne|de|que)\s+(?=[aeiouyéèêàâîôûAEIOUYÉÈÊÀÂÎÔÛ]|h(?:abit|eure|omme|istoire|iver|onn))", re.I)
_STAYS = re.compile(r"(oui|onze|onzième|yaourt|yacht|ouistiti|y\b\S*\w{5,})", re.I)


def elided(text: str) -> str:
    def short(found: re.Match[str]) -> str:
        word = found[1]
        if _STAYS.match(text[found.end() :]) or word.lower() in ("le", "la") and text[: found.start()].rstrip().endswith("-"):
            return found[0]
        return f"{word[0]}'" if word.lower() != "que" else f"{word[:2]}'"

    return _ELIDES.sub(short, text) if tongue(text) == "fr" else text


_REFUSAL = re.compile(
    r"\b(je ne (peux|sais|pourrai|suis) (pas|malheureusement pas)( capable| en mesure| autorise)?\b|je n'ai pas (acces|la possibilite|la capacite|le droit|les moyens)"
    r"|il m'est impossible|impossible pour moi|ce n'est pas (possible|dans mes)|i (can't|cannot|can not|am not able|am unable)|i'm (not able|unable)|i (don't|do not) have access"
    r"|no puedo|no tengo acceso|nao posso|nao consigo|nao tenho acesso|non posso|ich kann (das |es |dir )?(leider )?nicht)"
)


def refuses(reply: str) -> bool:
    return bool(_REFUSAL.search(plain(reply)))


_SIGNS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}


def compute(text: str) -> Optional[float]:
    clean = re.sub(r"(?<=\d)[\s\u202f\u00a0](?=\d{3})", "", text.strip()).replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    clean = re.sub(r"(?<=\d),(?=\d)", ".", re.sub(r"(?<=\d)\s*[xX]\s*(?=[\d(])", "*", clean))

    def value(node: ast.expr) -> float:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in _SIGNS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
                raise ValueError("too large")
            return float(_SIGNS[type(node.op)](left, right))
        raise ValueError("not a sum")

    if not clean or len(clean) > 300:
        return None
    try:
        found = value(ast.parse(clean, mode="eval").body)
    except (SyntaxError, ValueError, TypeError, ArithmeticError, RecursionError):
        return None
    return found if math.isfinite(found) else None


def spoken_number(number: Optional[float], language: str) -> str:
    if number is None:
        return ""
    whole = abs(number - round(number)) < 1e-9
    text = f"{round(number):,}" if whole else f"{number:,.{2 if abs(number) >= 100 else 4}f}".rstrip("0").rstrip(".")
    return text if language == "en" else text.replace(",", " ").replace(".", ",")


_KEPT = re.compile(
    r"\b(note\w*|enregistr\w*|ecrit\w*|sauvegard\w*|mis\w*|ajout\w*|saved|wrote|written|noted|stored|guardad\w*|anotad\w*)\b.{0,40}\b(fichiers?|dossiers?|documents?|bureau|tableau|files?|folder|desktop|archivo|carpeta)\b"
)


def poorer(short: str, whole: str) -> bool:
    facts = set(re.findall(r"\d+(?:[.,]\d+)?", whole)) | {w for w in re.findall(r"[a-z]{5,}", plain(whole))}
    kept = plain(short)
    return len(whole) > 1.5 * len(short) and len(facts) > 7 and sum(fact in kept for fact in facts) < 0.5 * len(facts) and whole.count("\n") > 1


def without_false_files(text: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text)
    kept = []
    for part in parts:
        if not _KEPT.search(plain(part)):
            kept.append(part)
            continue
        clauses = re.split(r",\s+(?:et|puis|and|y)\s+", part)
        true = [clause for clause in clauses if not _KEPT.search(plain(clause))]
        if true and len(true) < len(clauses):
            kept.append(", ".join(true).rstrip(" .") + ".")
    return " ".join(kept)


def opening(text: str, title: str) -> str:
    subject = words(re.split(r" [-—–|] ", title)[0])
    for line in text.split("\n"):
        clean = line.strip()
        if len(clean) > 90 and subject and subject <= words(clean):
            return clean[:520]
    return ""


def related_lines(text: str, goal: str, count: int, width: int = 260) -> list[str]:
    wanted = words(goal)
    asks_number = bool(re.search(r"combien|nombre|prix|how (many|much)|quand|date|heure", plain(goal)))
    seen: dict[str, int] = {}
    for index, line in enumerate(text.split("\n")):
        clean = line.strip()
        if len(clean) > 1:
            seen.setdefault(clean, index)

    def weight(line: str) -> float:
        shared = len(wanted & words(line))
        return 3.0 * shared + (2.0 if asks_number and shared and re.search(r"\d", line) else 0.0) - (0.0 if shared else seen[line] / 1e6)

    best = sorted(seen, key=lambda line: (-weight(line), seen[line]))[:count]
    return [shorten(line, wanted, width) for line in sorted(best, key=lambda line: seen[line])]


def shorten(line: str, wanted: set[str], width: int) -> str:
    if len(line) <= width:
        return line
    pieces = re.split(r"(?<=[.!?;])\s+", line)
    best = max(range(len(pieces)), key=lambda i: (len(wanted & words(pieces[i])), -i))
    out = pieces[best]
    while len(out) < width * 0.7 and best + 1 < len(pieces):
        best += 1
        out += " " + pieces[best]
    return out[:width]


def supported(answer: str, proof: str, goal: str) -> bool:
    if not numbers(answer) <= numbers(proof) | numbers(goal):
        return False
    fresh = words(answer) - words(goal)
    question = bool(re.search(r"\?|combien|quel|quand|qui |ou est|comment|what|which|how|who|when|where", plain(goal)))
    return bool(fresh & words(proof)) if question else bool(words(proof) & words(goal))
