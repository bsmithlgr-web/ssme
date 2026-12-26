from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any

LEAST = 9
FULL = 0.85


def _lines(centres: list[float], gap: float) -> list[float]:
    found: list[list[float]] = []
    for value in sorted(centres):
        if found and value - found[-1][-1] <= gap:
            found[-1].append(value)
        else:
            found.append([value])
    return [sum(group) / len(group) for group in found]


def _nearest(lines: list[float], value: float) -> int:
    return min(range(len(lines)), key=lambda i: abs(lines[i] - value))


def boards(seen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kinds: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, one in enumerate(seen):
        kinds[(one["g"], (one["c"].split() or [""])[0])].append(index)
    found = []
    for members in kinds.values():
        if len(members) < LEAST:
            continue
        wide, high = Counter((seen[i]["w"], seen[i]["h"]) for i in members).most_common(1)[0][0]
        same = [i for i in members if abs(seen[i]["w"] - wide) <= 2 and abs(seen[i]["h"] - high) <= 2]
        xs = _lines([seen[i]["x"] + wide / 2 for i in same], wide / 3)
        ys = _lines([seen[i]["y"] + high / 2 for i in same], high / 3)
        if len(xs) < 3 or len(ys) < 3 or len(same) < LEAST or len(same) < FULL * len(xs) * len(ys):
            continue
        cells: list[list[Any]] = [[None] * len(xs) for _ in ys]
        for i in same:
            one = seen[i]
            cells[_nearest(ys, one["y"] + high / 2)][_nearest(xs, one["x"] + wide / 2)] = dict(one)
        inside = set(same)
        for i, one in enumerate(seen):
            if i in inside or one["w"] > wide * 1.4 or one["h"] > high * 1.4 or not (one["t"] or one["v"] or one["c"]):
                continue
            x, y = one["x"] + one["w"] / 2, one["y"] + one["h"] / 2
            row, col = _nearest(ys, y), _nearest(xs, x)
            cell = cells[row][col]
            if cell is None or abs(xs[col] - x) > wide * 0.35 or abs(ys[row] - y) > high * 0.35:
                continue
            cell["t"] = one["t"] or cell["t"]
            cell["v"] = one["v"] or cell["v"]
            cell["on"] = f"{cell.get('on', '')} {one['c']}".strip()[:120]
        found.append({"rows": len(ys), "cols": len(xs), "cells": cells})
    return sorted(found, key=lambda board: -board["rows"] * board["cols"])[:3]


def as_text(board: dict[str, Any], limit: int = 3600) -> str:
    cells = [cell for row in board["cells"] for cell in row if cell]
    words = Counter(word for cell in cells for word in set(f"{cell['c']} {cell.get('on', '')}".split()))
    telling = {word for word, count in words.items() if count < len(cells)}
    spoken = sum(bool(cell["l"]) for cell in cells) > 0.8 * len(cells)

    def said(cell: Any) -> str:
        if cell is None:
            return " "
        content = cell["t"] or cell["v"]
        if spoken:
            return f"{cell['l']}={content}" if content and len(content) > 1 or content.isalnum() else str(cell["l"])
        own = " ".join(word for word in cell["c"].split() if word in telling)
        return str(content or own or ".")

    lines = [" | ".join(said(cell) for cell in row) for row in board["cells"]]
    head = f"a board of {board['rows']} rows and {board['cols']} columns, from the top left:"
    return "\n".join([head, *(f"{i}: {line}" for i, line in enumerate(lines))])[:limit]


def samples(board: dict[str, Any], number: int = 0) -> str:
    shown: dict[tuple[Any, ...], str] = {}
    for r, row in enumerate(board["cells"]):
        for c, cell in enumerate(row):
            if cell is None:
                continue
            kind = (cell["t"], cell["v"], cell["c"], cell.get("on", ""))
            if kind not in shown and len(shown) < 6:
                shown[kind] = f"page.boards[{number}].cells[{r}][{c}] is {json.dumps(cell, ensure_ascii=False)}"
    return "exactly as the function receives them:\n" + "\n".join(shown.values())
