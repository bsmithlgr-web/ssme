from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

from core.computer_use.drawing import WIDE, _within
from core.computer_use.reading import plain

LEAST_MINUTES = 2.0
MOST = 6
CARD_SECONDS = 25.0


def same_news(before: str, now: str) -> bool:
    def facts(text: str) -> set[str]:
        clean = plain(re.sub(r"(?<=\d)[\s\u202f\u00a0](?=\d{3})", "", text))
        clean = re.sub(r"\b(a|vers|at)\s+\d{1,2}\s?[h:]\s?\d{0,2}\b", "", clean)
        return set(re.findall(r"-?\d+(?:[.,]\d+)?", clean)) | set(re.findall(r"[a-z]{5,}", clean))

    old, new = facts(before), facts(now)
    figures = {f for f in new if f[-1].isdigit()} ^ {f for f in old if f[-1].isdigit()}
    return bool(old) and not figures and len(new - old) <= max(2, len(new) * 0.34)


class Watches:
    def __init__(self, record: Path) -> None:
        self._record = record
        try:
            self.rows: list[dict[str, Any]] = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.rows = []

    def save(self) -> None:
        self._record.parent.mkdir(parents=True, exist_ok=True)
        self._record.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
        self._record.chmod(0o600)

    def add(self, what: str, minutes: float) -> dict[str, Any]:
        row = {"id": uuid.uuid4().hex[:8], "what": what[:400], "minutes": max(LEAST_MINUTES, min(minutes, 1440.0)), "next": time.time(), "last": "", "missed": 0}
        self.rows = [one for one in self.rows if plain(one["what"]) != plain(what)][-(MOST - 1) :] + [row]
        self.save()
        return row

    def due(self) -> list[dict[str, Any]]:
        return [row for row in self.rows if row["next"] <= time.time()]

    def later(self, row: dict[str, Any]) -> None:
        row["next"] = time.time() + row["minutes"] * 60
        self.save()

    def drop(self, words: str) -> int:
        wanted = {w for w in re.findall(r"[a-z]{4,}", plain(words))} - {"arrete", "arreter", "veille", "suivre", "surveiller", "informe", "courant", "stop", "plus", "tenir", "watching"}
        kept = [row for row in self.rows if wanted and not wanted & set(re.findall(r"[a-z]{4,}", plain(row["what"])))]
        if wanted and len(kept) == len(self.rows):
            kept = []
        gone = len(self.rows) - len(kept)
        self.rows = kept
        self.save()
        return gone


def card(title: list[dict[str, Any]], body: list[dict[str, Any]], rows: int) -> list[dict[str, Any]]:
    high = 27.0
    left, top, wide = WIDE * 0.64, 6.0, WIDE * 0.36
    tall = high * (rows + 1) + 34
    r, points = 14.0, []
    for x, y in ((left + r, top), (left + wide - r, top), (left + wide, top + r), (left + wide, top + tall - r), (left + wide - r, top + tall), (left + r, top + tall), (left, top + tall - r), (left, top + r), (left + r, top)):
        points.append([x, y])
    out = [{"kind": "ink", "points": points, "breaks": [], "text": "", "color": "#1F3A8A", "fill": "#FFFFFF", "alpha": 0.96, "width": 2.0, "filled": True}]
    out += _within(title, left + 14, top + 12, wide - 28, high * 0.72)
    out += _within(body, left + 14, top + 18 + high, wide - 28, high * rows)
    return out
