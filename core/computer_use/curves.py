from __future__ import annotations

import ast
import math
import re
from typing import Any, Callable, Optional

from core.computer_use.drawing import HIGH, WIDE

_CALLS: dict[str, Callable[[float], float]] = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "ln": math.log, "log": math.log10, "sqrt": math.sqrt, "abs": abs, "atan": math.atan, "racine": math.sqrt,
}
_POWERS = str.maketrans({"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6"})


def _plain(expr: str) -> str:
    text = re.sub(r"([⁰¹²³⁴⁵⁶]+)", lambda m: "**" + m[1].translate(_POWERS), expr.strip())
    text = re.sub(r"^\s*(?:[a-z]\s*\(\s*x\s*\)|y)\s*=", "", text)
    text = text.replace("^", "**").replace("×", "*").replace("·", "*").replace("÷", "/").replace("−", "-").replace("√", "sqrt").replace("π", "pi").replace(",", ".")
    text = re.sub(r"(\d)\s*(?=[a-zA-Z(])", r"\1*", text)
    text = re.sub(r"\)\s*(?=[\dx(])", ")*", text)
    return re.sub(r"\bx\s*(?=\()", "x*", text).strip()


def value_at(expr: str, x: float = 0.0) -> Optional[float]:
    def value(node: ast.expr) -> float:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)  # type: ignore[arg-type]
        if isinstance(node, ast.Name):
            return {"x": x, "pi": math.pi, "e": math.e}[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords:
            return float(_CALLS[node.func.id](value(node.args[0])))
        if isinstance(node, ast.BinOp):
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > 40 or abs(left) > 1e6:
                    raise ValueError
                return float(left**right)
            return {ast.Add: left + right, ast.Sub: left - right, ast.Mult: left * right}.get(type(node.op)) if not isinstance(node.op, ast.Div) else left / right  # type: ignore[return-value]
        raise ValueError

    try:
        found = value(ast.parse(_plain(expr)[:200], mode="eval").body)
        return found if isinstance(found, float) and math.isfinite(found) else None
    except (ValueError, KeyError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None


def pretty(line: str) -> str:
    return re.sub(r"\^\(?(\d)\)?(?!\d)", lambda m: "⁰¹²³⁴⁵⁶⁷⁸⁹"[int(m[1])], line).replace("**2", "²").replace("*", " × ").replace("sqrt", "√")


def false_line(line: str) -> bool:
    sides = [side.strip() for side in re.split(r"(?<![<>!≤≥])=", line)]
    if len(sides) < 2 or "?" in line or re.search(r"[a-wyzA-WYZ]{2,}|x", re.sub(r"sqrt|racine|sin|cos|tan|exp|ln|log|abs|pi", "", line)):
        return False
    values = [value_at(side) for side in sides]
    known = [v for v in values if v is not None]
    return len(known) == len(values) and any(abs(v - known[0]) > max(0.006, abs(known[0]) * 0.006) for v in known)


def _ink(points: list[list[float]], color: str, width: float, filled: bool = False) -> dict[str, Any]:
    return {"kind": "ink", "points": [[round(x, 1), round(y, 1)] for x, y in points], "breaks": [], "text": "", "color": color, "fill": color if filled else "", "alpha": 1.0, "width": width, "filled": filled}


TONES = ("#D64541", "#2E7D32", "#8E44AD")


def plot(curves: list[str], points: list[tuple[float, float, str]], first: float, last: float, box: tuple[float, float, float, float] = (20.0, 30.0, WIDE * 0.52, HIGH * 0.92)) -> tuple[list[dict[str, Any]], list[tuple[str, float, float]]]:
    if not last > first:
        first, last = -5.0, 5.0
    samples = [[(x, value_at(expr, x)) for x in (first + (last - first) * i / 160 for i in range(161))] for expr in curves[:3]]
    heights = sorted([y for row in samples for _, y in row if y is not None] + [y for _, y, _ in points])
    if not heights:
        return [], []
    low, high = heights[len(heights) // 40], heights[-1 - len(heights) // 40]
    low, high = min(low, 0.0, *[p[1] for p in points]), max(high, 0.0, *[p[1] for p in points])
    pad = max((high - low) * 0.1, 0.5)
    low, high = low - pad, high + pad
    left, top, wide, tall = box

    def at(x: float, y: float) -> list[float]:
        return [left + (x - first) / (last - first) * wide, top + (high - y) / (high - low) * tall]

    out: list[dict[str, Any]] = []
    labels: list[tuple[str, float, float]] = []
    axis_x, axis_y = min(max(0.0, first), last), 0.0
    for a, b, head in ((at(first, axis_y), at(last, axis_y), (-14, 7)), (at(axis_x, low), at(axis_x, high), (7, 14))):
        out.append(_ink([a, b, b], "#333333", 2.5))
        out.append(_ink([[b[0] + (head[0] if head[0] < 0 else -head[0]), b[1] - (head[1] if head[0] < 0 else -head[1])], b, [b[0] + head[0], b[1] + (head[1])]], "#333333", 2.5))
    step = next(s for s in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 1e9) if (last - first) / s <= 11)
    tick = math.ceil(first / step) * step
    while tick <= last:
        if abs(tick) > 1e-9:
            x, y = at(tick, axis_y)
            out.append(_ink([[x, y - 5], [x, y + 5], [x, y + 5.5]], "#333333", 2.0))
            labels.append((f"{tick:g}", x, y + 22))
        tick += step
    for row, tone in zip(samples, TONES):
        piece: list[list[float]] = []
        for x, y in [*row, (last, None)]:
            if y is not None and low <= y <= high:
                piece.append(at(x, y))
            elif len(piece) > 2:
                out.append(_ink([*piece, *piece[-2:0:-1]], tone, 5.0))
                piece = []
            else:
                piece = []
    for x, y, name in points[:6]:
        cx, cy = at(x, y)
        out.append(_ink([[cx + 8 * math.cos(k * math.pi / 8), cy + 8 * math.sin(k * math.pi / 8)] for k in range(17)], "#1F3A8A", 0.0, True))
        if name:
            labels.append((name[:12], cx + 22, cy - 20))
    return out, labels
