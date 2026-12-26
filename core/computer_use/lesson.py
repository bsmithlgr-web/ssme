from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from core.computer_use.curves import false_line, value_at
from core.computer_use.drawing import HIGH, WIDE, _within
from core.computer_use.reading import compute, plain

LASTS = 900.0
_ONES = {
    word: value
    for value, words in enumerate(
        (
            "zero", "un une one uno", "deux two dos", "trois three tres", "quatre four cuatro", "cinq five cinco", "six seis", "sept seven siete", "huit eight ocho", "neuf nine nueve",
            "dix ten diez", "onze eleven once", "douze twelve doce", "treize thirteen trece", "quatorze fourteen catorce", "quinze fifteen quince", "seize sixteen", "seventeen", "eighteen", "nineteen",
        )
    )
    for word in words.split()
}
_TENS = {"vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "septante": 70, "octante": 80, "nonante": 90, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
STOPS = re.compile(r"\b(stop|arrete\w*|on arrete|c'?est fini|fin de la lecon|ca suffit|enough|finish(ed)?|basta)\b")


def heard_number(text: str) -> Optional[float]:
    digits = re.findall(r"-?\d+(?:[.,]\d+)?", re.sub(r"(?<=\d)[\s\u202f\u00a0](?=\d{3}\b)", "", text))
    if digits:
        return float(digits[-1].replace(",", "."))
    total, current, found = 0, 0, False
    for word in re.findall(r"[a-z]+", plain(text)):
        if word in ("cent", "cents", "hundred"):
            current, found = max(current, 1) * 100, True
        elif word in ("mille", "thousand"):
            total, current, found = total + max(current, 1) * 1000, 0, True
        elif word in ("vingt", "vingts") and current % 100 == 4:
            current, found = current - 4 + 80, True
        elif word in _TENS:
            current, found = current + _TENS[word], True
        elif word in _ONES and not (word in ("un", "une", "one") and not found and len(text.split()) > 3):
            current, found = current + _ONES[word], True
    return float(total + current) if found else None


@dataclass
class Lesson:
    asked: str
    talk: list[str] = field(default_factory=list)
    question: str = ""
    sum: str = ""
    right: int = 0
    wrong: int = 0
    row: int = 0
    at: float = field(default_factory=time.monotonic)

    @property
    def running(self) -> bool:
        return time.monotonic() - self.at < LASTS

    def checked(self, said: str) -> str:
        every = values(self.sum)
        given = heard_number(said)
        if not self.question or not every:
            return ""
        wanted = next((v for v in every if given is not None and abs(given - v) < max(1e-6, abs(v) * 0.006)), every[0])
        if given is None and LOST.search(plain(said)):
            self.row += 1
            return f"The pupil does not know. Times in a row without the right answer: {self.row}. Do not ask the same question again: ask a smaller one that leads to it."
        if given is None:
            return "The pupil gave no number: it is a question or a remark."
        if abs(given - wanted) < max(1e-6, abs(wanted) * 0.006):
            self.right, self.row = self.right + 1, 0
            return f"Checked by calculation: RIGHT. {self.sum} = {wanted:g}."
        self.wrong, self.row = self.wrong + 1, self.row + 1
        return f"Checked by calculation: WRONG. The pupil said {given:g}, {self.sum} = {wanted:g}. Wrong answers in a row: {self.row}."


def values(total: str) -> list[float]:
    found = [compute(part) if compute(part) is not None else value_at(part) for part in total.split(";") if part.strip()]
    return [value for value in found if value is not None]


LOST = re.compile(r"\b(sais pas|sait pas|aucune idee|pas compris|comprends? pas|no idea|don'?t know|no se)\b")
MATHS = re.compile(r"\b(math\w*|calcul\w*|addition\w*|soustract\w*|multipli\w*|division\w*|diviser|pourcentage\w*|fraction\w*|tables?|nombres?|compter|arithm\w*|subtract\w*|percent\w*|numbers?|sumas?|restas?|equations?|derive\w*|integral\w*|fonctions?|courbes?|algebre|geometri\w*|trigonometri\w*|statisti\w*|probabilit\w*|physique|mecanique|resistance des materiaux|poutres?|moments?|beton|genie civil|limites?|matrices?|vecteurs?|equation\w*|calculus|engineering)\b")
_HOW_MANY = re.compile(r"\b(combien|quel nombre|quel est le (nombre|resultat|total|reste|prix)|calcule|how many|how much|cuantos?|cuantas?|what is \d)\b")


def fault(step: dict[str, Any], before: str = "", maths: bool = False, row: int = 0) -> str:
    question, total = str(step["question"]).strip(), str(step["sum"]).strip()
    if not question:
        return ""
    value = next(iter(values(total)), None)
    wrong = next((line for line in step["lines"] if false_line(str(line))), "")
    if wrong:
        return f"This line of the board is false: {wrong}. Work it out again and correct the reasoning."
    for x, y in ((float(p["x"]), float(p["y"])) for p in step.get("points") or []):
        drawn = [value_at(str(c), x) for c in step.get("curves") or []]
        if drawn and all(v is None or abs(v - y) > max(0.02, abs(y) * 0.02) for v in drawn) and abs(y) > 1e-9:
            return f"The point ({x:g}, {y:g}) is not on the curve. Work out its place again."
    if (maths or _HOW_MANY.search(plain(question))) and value is None:
        return "The question asks for a number, so sum must hold the calculation that gives it."
    if value is not None and re.fullmatch(r"\s*-?[\d.,]+\s*", total):
        return "The answer is already in the question. Ask something the pupil has to work out, with a real calculation in sum."
    if row >= 2 and plain(question) == plain(before):
        return "This very question already failed twice. Show the whole reasoning in say, then ask another one with other numbers, easier."
    if value is not None and any(abs(float(n.replace(",", ".")) - value) < 1e-9 for n in re.findall(r"\d+(?:[.,]\d+)?", str(step["say"]))) and plain(question) == plain(before):
        return "You gave the answer just before asking for it. Change the numbers of the question."
    return ""


def once(say: str, question: str) -> str:
    kept = [part for part in re.split(r"(?<=[.!?])\s+", say.strip()) if part and not (question and part.rstrip().endswith("?")) and plain(part).strip(" ?!.") not in plain(question)]
    return " ".join([*kept, question]).strip()


def board(lines: list[list[dict[str, Any]]], groups: list[tuple[list[dict[str, Any]], int, int]], drawn: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = list(drawn or [])
    if drawn:
        for index, ink in enumerate(lines):
            high = HIGH * 0.9 / len(lines)
            out += _within(ink, WIDE * 0.6, HIGH * 0.05 + high * index, WIDE * 0.39, high)
        return out
    shown = [(thing, max(0, min(30, count)), taken) for thing, count, taken in groups if thing and count > 0]
    part = HIGH * (0.56 if lines else 0.9) if shown else 0.0
    for index, (thing, count, taken) in enumerate(shown):
        room, across = WIDE / len(shown), 5 if count > 4 else max(count, 1)
        down = -(-count // across)
        cell = min(room * 0.86 / across, part * 0.92 / down, 150.0)
        left, top = room * index + (room - cell * across) / 2, (part - cell * down) / 2
        for number in range(count):
            x, y = left + cell * (number % across), top + cell * (number // across)
            out += _within(thing, x + cell * 0.08, y + cell * 0.08, cell * 0.84, cell * 0.84)
            if number >= count - taken:
                for a, b in (((0.1, 0.1), (0.9, 0.9)), ((0.9, 0.1), (0.1, 0.9))):
                    stroke = [[x + cell * a[0], y + cell * a[1]], [x + cell * b[0], y + cell * b[1]], [x + cell * b[0] + 0.5, y + cell * b[1] + 0.5]]
                    out.append({"kind": "ink", "points": stroke, "breaks": [], "text": "", "color": "#C0392B", "fill": "", "alpha": 1.0, "width": max(3.0, cell * 0.07), "filled": False})
    for index, ink in enumerate(lines):
        high = min((HIGH - part) / len(lines), 230.0)
        out += _within(ink, WIDE * 0.05, part + (HIGH - part - high * len(lines)) / 2 + high * (index + 0.1), WIDE * 0.9, high * 0.8)
    return out
