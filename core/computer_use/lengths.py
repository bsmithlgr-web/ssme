from __future__ import annotations

import re
from typing import Optional

from core.computer_use.policy import fold

FILMS = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".gif"})
SOUNDS = frozenset({".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"})
_WORDS = {"un": 1, "une": 1, "one": 1, "deux": 2, "two": 2, "dos": 2, "trois": 3, "three": 3, "tres": 3, "quatre": 4, "four": 4, "cinq": 5, "five": 5, "dix": 10, "ten": 10, "demi": 0.5, "half": 0.5}
_N = r"(\d+(?:[.,]\d+)?|un|une|one|deux|two|dos|trois|three|tres|quatre|four|cinq|five|dix|ten)"
_SPAN = re.compile(rf"\b(?:de|du|from|entre|between)\s+(?:la\s+)?(?:seconde\s+|second\s+)?(\d+(?:[.,]\d+)?)\s*(?:s|sec|secondes?|seconds?)?\s+(?:a|to|et|and|jusqu'a|until)\s+(?:la\s+)?(?:seconde\s+|second\s+)?(\d+(?:[.,]\d+)?)\s*(?:s|sec|secondes?|seconds?)\b")
_MARKS = re.compile(r"\b(?:seconde|second)\s+(\d+(?:[.,]\d+)?)\s+(?:a|to|et|and|jusqu'a|until)\s+(?:la\s+)?(?:seconde|second)\s+(\d+(?:[.,]\d+)?)")
_FASTER = re.compile(rf"\b{_N}\s+(?:fois|times)\s+(?:plus\s+)?(vite|rapide|faster|lent|lentement|slower)\b|\b(double|half)\s+(?:the\s+)?speed\b")
_JOIN = re.compile(rf"\b(?:fondus?\s+(?:enchaine)s?|cross-?\s?fades?|fundidos?)\s+(?:d'|de |of |de\s+)?(?:{_N}|(une\s+demi|half\s+a))[ -]*(?:s|sec|secondes?|seconds?|segundos?)\b|\b{_N}[ -]?second\s+cross-?\s?fades?\b")


def amount(text: str) -> float:
    return float(_WORDS[text]) if text in _WORDS else float(text.replace(",", "."))


def expected(said: str, parts: list[float]) -> Optional[tuple[float, str]]:
    words = fold(said)
    spans = [(amount(a), amount(b)) for a, b in (_SPAN.findall(words) or _MARKS.findall(words))]
    pace = 1.0
    found = _FASTER.search(words)
    if found:
        times = 2.0 if found[3] else amount(found[1])
        pace = times if found[3] != "half" and (found[2] or "").startswith(("vite", "rapide", "faster")) or found[3] == "double" else 1 / times
    if spans and all(b > a for a, b in spans):
        total = sum(b - a for a, b in spans) / pace
        return total, " + ".join(f"{b - a:g}" for a, b in spans) + (f", at {pace:g} times the speed" if pace != 1 else "")
    joined = _JOIN.search(words)
    if joined and len(parts) > 1:
        fade = 0.5 if joined[2] else amount(joined[1] or joined[3])
        return sum(parts) - fade * (len(parts) - 1), " + ".join(f"{part:g}" for part in parts) + f", less {len(parts) - 1} joins of {fade:g} s"
    if found and len(parts) == 1:
        return parts[0] / pace, f"{parts[0]:g} at {pace:g} times the speed"
    return None


def wrong(said: str, parts: list[float], name: str, seconds: float) -> str:
    wanted = expected(said, parts)
    if wanted is None or seconds <= 0 or abs(seconds - wanted[0]) <= max(0.3, 0.04 * wanted[0]):
        return ""
    return f"{name} lasts {seconds:.2f} s, while what was asked makes {wanted[0]:.2f} s ({wanted[1]}): a part is cut or its place in time is wrong"
