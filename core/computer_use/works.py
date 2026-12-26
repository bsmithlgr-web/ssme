from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from core.computer_use.policy import fold
from core.computer_use.reading import words

KEPT = 60
_JUST_MADE = re.compile(
    r"\b(viens|venais) (juste )?de\b|\b(tu|vous) (l'|m')?(as|avez) (fait|cree|ecrit|dessine|prepare|construit)|\bton (travail|dessin|document|tableau|budget|fichier)\b|\b(ce|cet|cette|le dernier|la derniere) "
    r"(travail|dessin|document|tableau|budget|fichier|feuille|presentation|diapo\w*|lettre|page|calcul)\b|\byou (just )?(made|wrote|drew|created|did)\b|\byour (work|drawing|document|table|budget|file)\b|\bacabas de\b|\bacabou de\b"
)
_MAKES = re.compile(r"\b(cree|creer|fais|ecris|ecrire|dessine|prepare|construis|redige|make|create|write|draw|build|haz|crea|escribe|faz|cria)[- ]?(moi |me )?\s*(un|une|des|deux|trois|a|an|some|una|uma|um|unos|unas)\b")
_SHOWS_IT = re.compile(r"\b(r?ouvr\w*|montr\w*|affich\w*|expliqu\w*|lis|relis|continu\w*|modifi\w*|corrig\w*|ajout\w*|chang\w*|complet\w*|termin\w*|open|show|explain|read|continue|edit|fix|add|change|finish|abre|muestra|explica|mostra)\b")
_LOOSE = frozenset({"montre", "moi", "ecran", "explique", "formule", "ouvre", "fait", "viens", "show", "open", "screen", "explain", "document", "fichier", "file", "numbers", "pages", "keynote", "word", "excel"})


class Works:
    def __init__(self, record: Path) -> None:
        self._record = record
        try:
            self.known: list[dict[str, Any]] = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.known = []

    def keep(self, path: Path, app: str, said: str, title: str, held: list[str]) -> None:
        self.known = [row for row in self.known if row["path"] != str(path)]
        self.known.append({"path": str(path), "app": app, "said": said[:400], "title": title[:120], "held": [str(line)[:240] for line in held[-60:]], "at": time.time()})
        self._record.parent.mkdir(parents=True, exist_ok=True)
        self._record.write_text(json.dumps(self.known[-KEPT:], ensure_ascii=False), encoding="utf-8")
        self._record.chmod(0o600)

    def asked(self, said: str) -> Optional[dict[str, Any]]:
        wish = fold(said)
        if _MAKES.search(wish) and not _JUST_MADE.search(wish):
            return None
        there = [row for row in self.known if Path(row["path"]).exists()]
        named = words(said) - _LOOSE
        close = [(len(named & words(f"{row['title']} {row['said']} {Path(row['path']).stem}")), row["at"], row) for row in there]
        best = max(close, key=lambda one: one[:2], default=None)
        if best is not None and best[0] and (_JUST_MADE.search(wish) or best[0] >= 2 and _SHOWS_IT.search(wish) and time.time() - best[1] < 7 * 86400):
            return best[2]
        return there[-1] if there and _JUST_MADE.search(wish) and time.time() - there[-1]["at"] < 3600 else None
