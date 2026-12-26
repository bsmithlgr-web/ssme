from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from core.computer_use.reading import words

KEPT = 120
CLOSE = 0.3


class Habits:
    def __init__(self, record: Path) -> None:
        self._record = record
        try:
            self.known: list[dict[str, Any]] = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.known = []

    def _save(self) -> None:
        self._record.parent.mkdir(parents=True, exist_ok=True)
        self._record.write_text(json.dumps(self.known[-KEPT:], ensure_ascii=False), encoding="utf-8")
        self._record.chmod(0o600)

    @staticmethod
    def _close(one: str, other: str) -> bool:
        a, b = words(one), words(other)
        return bool(a & b) and len(a & b) >= CLOSE * min(len(a), len(b))

    def of(self, kind: str, place: str, goal: str) -> list[dict[str, Any]]:
        same = [h for h in self.known if h["kind"] == kind and h["place"] == place and self._close(goal, h["goal"])]
        return sorted(same, key=lambda h: (h["lost"] - h["won"], -h["last"]))[:2]

    def keep(self, kind: str, place: str, goal: str, code: str, pause: float = 0.0) -> None:
        same = next((h for h in self.known if h["kind"] == kind and h["place"] == place and h["code"] == code), None)
        if same is None:
            same = {"kind": kind, "place": place, "goal": goal[:300], "code": code, "pause": pause, "won": 0, "lost": 0, "last": 0.0}
            self.known.append(same)
        same["won"], same["last"] = int(same["won"]) + 1, time.time()
        self._save()

    def failed(self, kind: str, place: str, code: str) -> None:
        for one in [h for h in self.known if h["kind"] == kind and h["place"] == place and h["code"] == code]:
            one["lost"] = int(one["lost"]) + 1
            if one["lost"] > one["won"] + 1:
                self.known.remove(one)
            self._save()
