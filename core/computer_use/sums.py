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
            told.append(f"the formula in {place} gives « {text} », while the numbers above it, {first} to {last}, add up to {sum(above):g}: it does not count these cells. Use fill with ref {place} and =SUM({first}:{last})")
    return told


_TOTAL_ROW = re.compile(r"(grand |overall |le |the )?(total|somme|sum|suma|soma)( general| global)?s?\s*:?")
_NOTES = re.compile(r"(, (Is Editing|Column header cell|Row header cell|Formula result|Header cell))+$")


def table_faults(lines: list[str]) -> list[str]:
    cells: dict[tuple[int, int], str] = {}
    for line in lines:
        for text, letters, row in re.findall(r"Cell «(.*?)» at ([A-Z]{1,3})(\d{1,5})(?!\d)", line):
            cells[(int(row), _column(letters))] = _NOTES.sub("", text).strip()
    if not cells:
        return []
    told = []
    columns = sorted({c for _, c in cells})
    for row in sorted({r for r, _ in cells}):
        held = [cells.get((row, c), "") for c in columns]
        if not _TOTAL_ROW.fullmatch(fold(next((text for text in held if text), ""))):
            continue
        sums = {}
        for c in columns:
            above: list[float] = []
            for up in range(row - 1, 0, -1):
                amount = number(cells.get((up, c), ""))
                if amount is None:
                    break
                above.append(amount)
            if len(above) > 1:
                sums[c] = sum(above)
        for c in columns:
            amount = number(cells.get((row, c), ""))
            if amount is None or not sums:
                continue
            right = [sums[c]] if c in sums else list(sums.values())
            if all(abs(one - amount) > 0.005 for one in right):
                told.append(f"the total of row {row} is {amount:.12g} while the numbers above it add up to {' or '.join(f'{one:.12g}' for one in right)}: write the total under its own column, with the formula of the sum")
    rows: dict[tuple[str, ...], list[int]] = {}
    for row in sorted({r for r, _ in cells}):
        held = tuple(cells.get((row, c), "") for c in columns)
        if sum(bool(text) for text in held) > 1:
            rows.setdefault(held, []).append(row)
    twice = [same for same in rows.values() if len(same) > 1]
    if len(twice) > 1:
        told.append(f"rows {', '.join(str(same[0]) for same in twice)} are written again in rows {', '.join(str(same[1]) for same in twice)}: keep them once")
    return told


_LAST_FIGURE = re.compile(r"(-?\d[\d\s.,\u00a0\u202f']*?)\s*(?:€|\$|£|fcfa|cfa|eur|usd|euros?|dollars?|habitants?|inhabitants|people|personnes?|km|kg|h)?\s*[.;,)]*$", re.I)


def told_total(answer: str) -> str:
    amounts: list[float] = []
    for line in answer.splitlines():
        found = _LAST_FIGURE.search(line.strip().replace("*", ""))
        amount = number(found[1].strip()) if found else None
        if amount is None:
            continue
        if re.match(r"\W*(le |the |el |o )?(grand )?total\b", fold(line)):
            if len(amounts) > 1 and abs(sum(amounts) - amount) > 0.005:
                return f"the answer says a total of {amount:.12g}, while the {len(amounts)} figures it lists add up to {sum(amounts):.12g}"
            amounts = []
        elif re.search(r"[-–—•:|]", line):
            amounts.append(amount)
    return ""


_SAMPLES = re.compile(
    r"placeholder|to get started, just|lorem ipsum|it.s easy to edit text|add more text here|1234 main street|anytown|123[.\s-]456[.\s-]7890|\bsubtitle\b|tap or click|double-click to edit|drag your (own )?photos?"
    r"|texte fictif|toucher ou cliquer|pour commencer, touchez|modifier le texte|sous-titre du document|texto de ejemplo|haz clic|texto de exemplo|toque ou clique",
    re.I,
)


_CHOOSER = re.compile(r"<(all templates|tous les modeles|todas las plantillas|todos los modelos|todos os modelos)>")
_BLANK = re.compile(r"(blank|vierge|vide|en blanco|em branco)\b")
_PLAIN_SHELVES = re.compile(r"<(all templates|recents|basic|basique|base|recientes|basico|basicas|tous les modeles|todas las plantillas|todos os modelos)>")
_MAKES = re.compile(r"(create|creer|crear|criar|choose|choisir)")


def in_the_chooser(lines: list[str]) -> bool:
    return any(_CHOOSER.search(fold(line.replace("«", "<").replace("»", ">"))) for line in lines)


def another_template(lines: list[str], pressed: list[str]) -> str:
    plain = [fold(line.replace("«", "<").replace("»", ">")) for line in lines]
    if not any(_CHOOSER.search(line) for line in plain):
        return ""
    names = [fold(name) for name in pressed if name.strip()]
    shown = [found[1] for line in plain if (found := re.match(r"a\d+ button <([^>]*, [^>]*)", line)) and not _BLANK.match(found[1])]
    chosen = next((name for name in names for title in shown if title.split(",")[0] == name.split(",")[0]), "")
    shelf = next((line for line in plain if re.match(r"a\d+ (row|cell) <", line) and line.endswith("(selected)") and not _PLAIN_SHELVES.search(line)), "")
    makes = any(_MAKES.fullmatch(name) for name in names) and not any(_BLANK.match(name) for name in names)
    return chosen or (shelf.split("<")[1].split(">")[0] if shelf and makes else "")


def samples_left(lines: list[str]) -> str:
    held = [line for line in lines if re.match(r"a\d+ (TextArea|StaticText|LayoutItem|Cell|Unknown|Group) ", line) or not re.match(r"a\d+ |\[", line)]
    left = list(dict.fromkeys(found[0].lower() for line in held for found in _SAMPLES.finditer(line)))
    if len(left) < 2:
        return ""
    return f"the sample text of the template is still in the document ({', '.join(left[:4])}): start again from the blank one, or replace every sample and take away the pictures that have nothing to do with the request"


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


__all__ = ["another_template", "dead_totals", "false_sums", "in_the_chooser", "number", "samples_left", "sober", "table_faults", "told_total"]
