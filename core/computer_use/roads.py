from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from core.computer_use.reading import words

KEPT = 300
LONGEST = 2600
CLOSE = 0.5
_ENDS = re.compile(r"\.([a-z0-9]{2,5})\b")
_NAMES = re.compile(r"[\w-]+\.[a-z0-9]{2,5}\b", re.I)


def kinds(text: str) -> set[str]:
    return set(_ENDS.findall(text.lower()))


class Roads:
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
    def _asked(goal: str) -> set[str]:
        return words(_NAMES.sub(" ", goal))

    def keep(self, goal: str, road: list[dict[str, Any]]) -> None:
        text = json.dumps(road, ensure_ascii=False)
        if not road or len(text) > LONGEST:
            return
        known = self.closest(goal)
        if known is not None and self._likeness(goal, known) > 0.85:
            known.update(road=road, proven=int(known["proven"]) + 1, last=time.time())
        else:
            self.known.append({"goal": goal[:400], "kinds": sorted(kinds(f"{goal} {text}")), "road": road, "proven": 1, "last": time.time()})
        self._save()

    def _likeness(self, goal: str, known: dict[str, Any]) -> float:
        asked, before = self._asked(goal), self._asked(str(known["goal"]))
        if not asked or not before:
            return 0.0
        here = kinds(goal)
        return 0.0 if here and not here & set(known["kinds"]) else len(asked & before) / len(asked | before)

    def closest(self, goal: str) -> Optional[dict[str, Any]]:
        best = max(self.known, key=lambda known: self._likeness(goal, known), default=None)
        return best if best is not None and self._likeness(goal, best) >= CLOSE else None

    def told(self, goal: str) -> str:
        known = self.closest(goal)
        if known is None:
            return ""
        return (
            f"<worked_before asked={json.dumps(known['goal'], ensure_ascii=False)} proven=\"{known['proven']}\">\n"
            f"{json.dumps(known['road'], ensure_ascii=False)}\n</worked_before>\n"
            "This road was checked for a similar request. Start from it if it fits, and adapt the names, the numbers and the cells to the task and to what the file really holds."
        )
