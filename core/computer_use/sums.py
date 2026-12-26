from __future__ import annotations

import re
from typing import Optional

from core.computer_use.policy import fold

_CELL = re.compile(r"Cell «(.*?)(?:, Formula result)?» at ([A-Z]{1,3})(\d{1,5})(?!\d)")
_FORMULA = re.compile(r"Cell «[^»]*, Formula result» at ([A-Z]{1,3}\d{1,5})")
_TOTAL = re.compile(r"\b(total|somme|sum|suma|soma|totaux)\b")
_EMPTY_RESULT = re.compile(r"^(0([.,]0+)?|false|true|faux|vrai|falso|verdadero|verdadeiro|#\w+.*|error.*|erreur.*|⚠.*)$", re.I)


def number(text: str) -> Optional[float]:
    bare = re.sub(r"[\s\u00a0\u202f€$£¥]|FCFA|CFA|EUR|USD", "", text)
    if not re.fullmatch(r"-?\d{1,3}(([,.' ]\d{3})+)?([.,]\d+)?|-?\d+([.,]\d+)?", bare):
        return None
    if re.search(r"[.,]\d{3}$", bare) and not re.search(r"[.,]\d{3}[.,]", bare) and len(re.findall(r"[.,]", bare)) == 1:
        return float(re.sub(r"[.,]", "", bare))
    whole, mark, rest = re.match(r"(.*?)(?:([.,])(\d{1,2}|\d{4,}))?$", bare).groups()  # type: ignore[union-attr]
    return float(f"{re.sub(r'[^0-9-]', '', whole)}.{rest or 0}") if whole or mark else None


def _column(letters: str) -> int:
    return sum((ord(letter) - 64) * 26**place for place, letter in enumerate(reversed(letters)))


def dead_totals(lines: list[str]) -> list[str]:
    cells: dict[tuple[int, int], tuple[str, str]] = {}
    formulas: set[str] = set()
    for line in lines:
        formulas |= set(_FORMULA.findall(line))
        for text, letters, row in _CELL.findall(line):
            cells[(int(row), _column(letters))] = (text, f"{letters}{row}")
    told = []
    for (row, column), (text, place) in sorted(cells.items()):
        if place not in formulas or not _EMPTY_RESULT.match(text.strip()):
            continue
        label = next((cells[(row, c)][0] for c in range(column - 1, 0, -1) if (row, c) in cells), "")
        head = next((cells[(r, column)][0] for r in range(row - 1, 0, -1) if (r, column) in cells and number(cells[(r, column)][0]) is None), "")
        above, first, last = [], "", ""
        for r in range(row - 1, 0, -1):
            found = cells.get((r, column))
            amount = number(found[0]) if found else None
            if found is None or amount is None:
                break
            above.append(amount)
            first, last = found[1], last or found[1]
        if len(above) > 1 and sum(above) and (_TOTAL.search(fold(label)) or _TOTAL.search(fold(head)) or not label):
            told.append(f"the formula in {place} gives « {text} », while the numbers above it, {first} to {last}, add up to {sum(above):g}: it does not count these cells. Open {place} and write =SUM({first}:{last})")
    return told


def _figures(text: str) -> set[str]:
    joined = re.sub(r"(?<=\d)[\s,.\u00a0\u202f'](?=\d{3}(?!\d))", "", text)
    return {found.replace(",", ".").rstrip("0").rstrip(".") if re.search(r"[.,]", found) else found for found in re.findall(r"\d+(?:[.,]\d+)?", joined)}


_INVENTED = r"(?:\s*,?\s*(?:\(|=|:|equal(?:s|ing)?(?: to)?|egale?s? a|égale?s? à|soit|of|de|is|est|at|à|que)?\s*)[€$£]?\s?{figure}\s?(?:€|\$|£|fcfa|euros?|dollars?)?\)?"


def sober(goal: str, known: str) -> str:
    strange = {figure for figure in _figures(goal) - _figures(known) if len(figure.replace(".", "")) > 2}
    for figure in sorted(strange, key=len, reverse=True):
        spaced = r"[\s,.\u00a0\u202f']?".join(re.escape(part) for part in re.findall(r"\d{1,3}(?=(?:\d{3})*(?:\.|$))|\.\d+", figure)) if figure.replace(".", "").isdigit() else re.escape(figure)
        goal = re.sub(_INVENTED.replace("{figure}", spaced), "", goal, flags=re.I)
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s{2,}", " ", goal)).strip()


def false_sums(rows: list[list[object]]) -> list[str]:
    told = []
    for r, row in enumerate(rows):
        label = next((str(cell) for cell in row if isinstance(cell, str) and cell.strip()), "")
        if not re.fullmatch(r"(grand |overall |le |the )?(total|somme|sum|suma|soma)( general| global)?s?\s*:?", fold(label)):
            continue
        for c, cell in enumerate(row):
            if isinstance(cell, bool) or not isinstance(cell, (int, float)):
                continue
            above: list[float] = []
            for up in range(r - 1, -1, -1):
                other = rows[up][c] if c < len(rows[up]) else None
                if isinstance(other, bool) or not isinstance(other, (int, float)):
                    break
                above.append(float(other))
            if len(above) > 1 and abs(sum(above) - float(cell)) > 0.005:
                told.append(f"the total written is {cell:g} while the {len(above)} numbers above it add up to {sum(above):g}: write the formula of the sum")
    return told


__all__ = ["dead_totals", "false_sums", "number", "sober"]
