from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from core.computer_use.policy import fold

ASKS = re.compile(r"\b(refr[ae]in\w*|chorus|estribillo|refrao|coro|hook)\b")
_LINE = re.compile(r"^(a\d+) Button «([^»]{3,160})»")
_AT = re.compile(r"Slider «(?:Track Position|Position[^»]*|Progress[^»]*|Lecture[^»]*)» = ([\d.,]+)")
_STOPS = re.compile(r"^(a\d+) Button «(Pause|Mettre en pause|Pausa|Pausar|Pausa[r]?)»", re.I)


@dataclass
class Passage:
    first: str
    after: str
    words: list[str]


def _flat(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", fold(text)).split())


def sung(rows: list[str]) -> list[tuple[str, str]]:
    start = next((i for i, row in enumerate(rows) if re.match(r"a\d+ Group «(Lyrics|Paroles|Letra|Letras)»", row)), -1)
    lines: list[tuple[str, str]] = []
    for row in rows[start + 1 :] if start >= 0 else []:
        found = _LINE.match(row)
        if not found or re.match(r"(written by|ecrit par|paroles|letra)", fold(found[2])) or found[2] == "no name":
            break
        lines.append((found[1], found[2]))
    return lines


def refrain(rows: list[str]) -> Optional[Passage]:
    lines = sung(rows)
    flat = [_flat(text) for _, text in lines]
    best: tuple[int, int, int] = (0, 0, 0)
    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            size = 0
            while i + size < j and j + size < len(flat) and flat[i + size] and flat[i + size] == flat[j + size]:
                size += 1
            if size > best[0]:
                best = (size, i, j)
    size, i, _ = best
    if size < 1 or i + size >= len(lines):
        return None
    return Passage(lines[i][0], lines[i + size][0], [text for _, text in lines[i : i + size]])


def plays(rows: list[str], said: str) -> bool:
    here = next((i for i, row in enumerate(rows) if re.match(r"a\d+ Group «(Mini Player|Lecture en cours|Now Playing)", row)), -1)
    shown = [fold(text) for row in rows[here + 1 : here + 14] for text in re.findall(r"Button «([^»]{2,120})»", row)] if here >= 0 else []
    wish = fold(said)
    return bool(stop_button(rows)) and any(len(title) > 2 and re.search(rf"\b{re.escape(title)}\b", wish) for title in shown)


def lasting(rows: list[str]) -> list[str]:
    return [re.sub(r"^a\d+ ", "", row) for row in rows if "«no name" not in row and not re.match(r"a\d+ (Slider|ScrollBar|ProgressIndicator)\b", row)]


_PRICE = re.compile(r"Button «((?:buy|rent|acheter|louer|comprar|alquilar|alugar)\b[^»]{0,40}\d[^»]{0,12})»", re.I)
_PLAYER = re.compile(r"^a\d+ (Button|Unknown|Group) «Video»")


def screening(before: list[str], rows: list[str]) -> str:
    prices = list(dict.fromkeys(m[1] for row in rows if (m := _PRICE.search(row))))
    opened = any(_PLAYER.match(row) for row in rows) and not any(_PLAYER.match(row) for row in before)
    told = ""
    if opened:
        told += "[engine] A video window has just opened in this application and it plays now: no need to press again, and nothing more to look at.\n"
    if prices and (opened or not any(_PRICE.search(row) for row in before)):
        told += (
            f"[engine] This title is not free: {', '.join(prices[:3])}. What plays without paying is its trailer, never the film. If they asked to pay nothing, look for a title without a price, two or three tries at most; "
            "failing that, open the trailer and finish by saying plainly the title, its price, and that it is the trailer that plays.\n"
        )
    return told


def position(rows: list[str]) -> Optional[float]:
    found = next((m for row in rows if (m := _AT.search(row))), None)
    return float(found[1].replace(",", ".")) if found else None


def stop_button(rows: list[str]) -> str:
    return next((m[1] for row in rows if (m := _STOPS.match(row))), "")
