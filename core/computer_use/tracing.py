from __future__ import annotations

import colorsys
import io
import math
import re
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from typing import Any, NamedTuple

from PIL import Image, ImageDraw

Point = tuple[float, float]
_SWATCH = re.compile(r"#([0-9a-fA-F]{6})\b")
_CODE = re.compile(r'= "#?[0-9a-fA-F]{6}"')
_OPENER = re.compile(r"^(#|hex|colou?rs?|couleurs?|color picker|colou?r picker|stroke colou?r|primary colou?r|farbe|cor|colore)$", re.I)
_BEHIND = re.compile(r"\b(background|fond|arriere-plan|arrière-plan|fondo|hintergrund|sfondo)\b", re.I)
PARTS_AT_MOST = 40
CELL = 3.0
SMALLEST = 9
HATCH = 2
ROWS_AT_ONCE = 12


class Stroke(NamedTuple):
    color: str
    path: list[Point]


class Part(NamedTuple):
    color: str
    at: Point
    share: float = 0.0
    hatch: tuple[Stroke, ...] = ()


class Shape(NamedTuple):
    kind: str
    points: list[Point]
    color: str = ""
    text: str = ""
    fill: bool = False


KINDS = {"rect": 2, "ellipse": 2, "line": 2, "arrow": 2, "polygon": 3, "curve": 2, "text": 1}
SAME_KIND = {"rectangle": "rect", "square": "rect", "box": "rect", "circle": "ellipse", "oval": "ellipse", "triangle": "polygon", "polyline": "curve", "path": "curve", "label": "text"}


def exact(rows: Any) -> tuple[list[Shape], str]:
    shapes: list[Shape] = []
    for n, row in enumerate(rows if isinstance(rows, list) else [], 1):
        kind = str(row.get("kind") or "").strip().lower() if isinstance(row, dict) else ""
        kind = SAME_KIND.get(kind, kind)
        if kind not in KINDS:
            return [], f"shape {n}: kind is one of {', '.join(KINDS)}"
        given = row.get("points") or []
        if given and all(isinstance(v, (int, float)) for v in given) and len(given) % 2 == 0:
            given = [given[i : i + 2] for i in range(0, len(given), 2)]
        try:
            points = [(min(max(float(p[0]), 0.0), 1000.0), min(max(float(p[1]), 0.0), 1000.0)) for p in given]
        except (TypeError, ValueError, IndexError):
            return [], f"shape {n}: points is a list of [x, y] from 0 to 1000"
        if len(points) < KINDS[kind]:
            return [], f"shape {n}: {kind} needs {KINDS[kind]} points"
        color = str(row.get("colour") or row.get("color") or "").strip().lower()
        if color and not re.fullmatch(r"#[0-9a-f]{6}", color):
            return [], f"shape {n}: colour is written #rrggbb"
        shapes.append(Shape(kind, points, color, str(row.get("text") or "").strip()[:200], bool(row.get("fill"))))
    return shapes[:80], "" if shapes else "shapes is a list of shapes"


def corners(shape: Shape) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in shape.points], [p[1] for p in shape.points]
    return min(xs), min(ys), max(xs), max(ys)


def outline(shape: Shape) -> list[list[Point]]:
    left, top, right, bottom = corners(shape)
    if shape.kind == "rect":
        return [[(left, top), (right, top), (right, bottom), (left, bottom), (left, top)]]
    if shape.kind == "ellipse":
        x, y, a, b = (left + right) / 2, (top + bottom) / 2, (right - left) / 2, (bottom - top) / 2
        return [[(x + a * math.cos(math.tau * k / 48), y + b * math.sin(math.tau * k / 48)) for k in range(49)]]
    if shape.kind == "polygon":
        return [[*shape.points, shape.points[0]]]
    if shape.kind == "arrow":
        (u, v), (x, y) = shape.points[-2], shape.points[-1]
        way, long = math.atan2(y - v, x - u), min(18.0, math.dist((u, v), (x, y)) / 3)
        head = [(x - long * math.cos(way + turn), y - long * math.sin(way + turn)) for turn in (0.5, -0.5)]
        return [shape.points, [head[0], (x, y), head[1]]]
    return [] if shape.kind == "text" else [shape.points]


def pools_of(shape: Shape, wide: float, high: float) -> list[Part]:
    line = outline(shape)[0]
    return _pools([(line, shape.color or "#000000")], [Stroke(shape.color or "#000000", line)], wide, high)


def measured(picture: bytes, shapes: list[Shape]) -> list[str]:
    told = []
    with Image.open(io.BytesIO(picture)) as image:
        sheet = image.convert("RGB")
    for n, shape in enumerate(shapes):
        left, top, right, bottom = corners(shape)
        line = f"{shape.kind} from {left:.0f},{top:.0f} to {right:.0f},{bottom:.0f}"
        if shape.fill and shape.color and shape.kind in ("rect", "ellipse", "polygon"):
            edge, over = outline(shape)[0], [outline(s)[0] for s in shapes[n + 1 :] if s.fill and s.kind != "text"]
            dots = [(left + (right - left) * (i + 0.5) / 12, top + (bottom - top) * (j + 0.5) / 12) for i in range(12) for j in range(12)]
            dots = [p for p in dots if inside(edge, p) and not any(inside(o, p) for o in over)]
            wanted = tone_name(*_rgb(shape.color))
            good = sum(tone_name(*sheet.getpixel((min(int(x / 1000 * sheet.width), sheet.width - 1), min(int(y / 1000 * sheet.height), sheet.height - 1)))) == wanted for x, y in dots)
            line += f", {round(100 * good / max(len(dots), 1))} % of its visible inside is {wanted}"
        told.append(line)
    return told


def tones_by_place(picture: bytes, across: int = 6, down: int = 3) -> str:
    with Image.open(io.BytesIO(picture)) as image:
        small = image.convert("RGB").resize((across * 12, down * 12), Image.Resampling.NEAREST)
    rows = []
    for r in range(down):
        row = []
        for c in range(across):
            cell = Counter(tone_name(*small.getpixel((c * 12 + x, r * 12 + y))) for x in range(12) for y in range(12))
            row.append(cell.most_common(1)[0][0])
        rows.append(" ".join(row))
    return " / ".join(rows)


def thinned(points: list[Point], slack: float) -> list[Point]:
    if len(points) < 3:
        return points
    keep, todo = {0, len(points) - 1}, [(0, len(points) - 1)]
    while todo:
        first, last = todo.pop()
        far, where = slack, 0
        for i in range(first + 1, last):
            away = _to_segment(points[i], points[first], points[last])
            if away > far:
                far, where = away, i
        if where:
            keep.add(where)
            todo += [(first, where), (where, last)]
    return [points[i] for i in sorted(keep)]


def _to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    long = dx * dx + dy * dy
    t = 0.0 if long == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / long))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def inside(shape: list[Point], p: Point) -> bool:
    within, j = False, len(shape) - 1
    for i, (x, y) in enumerate(shape):
        u, v = shape[j]
        if (y > p[1]) != (v > p[1]) and p[0] < (u - x) * (p[1] - y) / (v - y) + x:
            within = not within
        j = i
    return within


def _depth(shape: list[Point], p: Point) -> float:
    return min(_to_segment(p, shape[i - 1], shape[i]) for i in range(len(shape)))


def _covered(p: Point, over: list[list[Point]], margin: float) -> bool:
    return any(inside(shape, p) and _depth(shape, p) > margin for shape in over)


def _spaced(points: list[Point], step: float) -> list[Point]:
    out = points[:1]
    for a, b in zip(points, points[1:]):
        pieces = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
        out += [(a[0] + (b[0] - a[0]) * k / pieces, a[1] + (b[1] - a[1]) * k / pieces) for k in range(1, pieces + 1)]
    return out


def _pools(solid: list[tuple[list[Point], str]], strokes: list[Stroke], wide: float, high: float) -> list[Part]:
    across, down = max(int(wide / CELL), 1), max(int(high / CELL), 1)
    sheet = Image.new("L", (across, down), 0)
    pen = ImageDraw.Draw(sheet)
    for n, (shape, _) in enumerate(solid[:250]):
        if len(shape) > 2:
            pen.polygon([(x / CELL, y / CELL) for x, y in shape], fill=n + 1)
    for stroke in strokes:
        pen.line([(x / CELL, y / CELL) for x, y in stroke.path], fill=0, width=3)
    cells, seen, parts = sheet.tobytes(), bytearray(across * down), []
    for start, owner in enumerate(cells):
        if not owner or seen[start]:
            continue
        seen[start], pool = 1, [start]
        for cell in pool:
            x = cell % across
            for near in (cell - 1 if x else -1, cell + 1 if x < across - 1 else -1, cell - across, cell + across):
                if 0 <= near < len(cells) and cells[near] == owner and not seen[near]:
                    seen[near] = 1
                    pool.append(near)
        if len(pool) >= SMALLEST:
            x, y = _deepest(set(pool), across)
            tone = solid[owner - 1][1]
            parts.append(Part(tone, ((x + 0.5) * CELL, (y + 0.5) * CELL), len(pool) / len(cells), tuple(_hatched(set(pool), across, tone))))
    return parts


def _hatched(pool: set[int], across: int, tone: str) -> list[Stroke]:
    rows: dict[int, list[tuple[int, int]]] = {}
    for cell in sorted(pool):
        y, x = divmod(cell, across)
        if y % HATCH:
            continue
        runs = rows.setdefault(y, [])
        if runs and runs[-1][1] == x - 1:
            runs[-1] = (runs[-1][0], x)
        else:
            runs.append((x, x))
    done: list[list[tuple[int, int, int]]] = []
    for y in sorted(rows):
        free = [line for line in done if line[-1][2] == y - HATCH and len(line) < ROWS_AT_ONCE]
        for left, right in rows[y]:
            line = next((one for one in free if one[-1][0] <= right and one[-1][1] >= left), None)
            if line is None:
                done.append([(left, right, y)])
            else:
                free.remove(line)
                line.append((left, right, y))
    strokes = []
    for line in done:
        path: list[Point] = []
        for n, (left, right, y) in enumerate(line):
            a, b, level = (left + 0.5) * CELL, (right + 0.5) * CELL, (y + 0.5) * CELL
            near = min(8.0, (b - a) / 3)
            ends = [(a, level), (a + near, level), (b - near, level), (b, level)]
            path += ends if n % 2 == 0 else ends[::-1]
        strokes.append(Stroke(tone, path))
    return strokes


def _deepest(pool: set[int], across: int) -> Point:
    left = pool
    while True:
        inner = {c for c in left if c - 1 in left and c + 1 in left and c - across in left and c + across in left}
        if not inner:
            cell = min(left)
            return cell % across, cell // across
        left = inner


def _ink(row: dict[str, Any]) -> str:
    return "#000000" if row.get("filled") or min(_rgb(str(row["color"]))) > 224 else str(row["color"])


def laid_out(shapes: list[dict[str, Any]], wide: float, high: float) -> tuple[list[Stroke], list[Part]]:
    rows = [(row, [(float(p[0]), float(p[1])) for p in row["points"]]) for row in shapes[:PARTS_AT_MOST] if len(row.get("points", [])) > 1]
    if not rows or wide <= 0 or high <= 0:
        return [], []
    xs, ys = [p[0] for _, points in rows for p in points], [p[1] for _, points in rows for p in points]
    left, top = min(xs), min(ys)
    fit = min(wide * 0.9 / max(max(xs) - left, 1.0), high * 0.9 / max(max(ys) - top, 1.0))
    dx, dy = (wide - (max(xs) - left) * fit) / 2, (high - (max(ys) - top) * fit) / 2
    placed = [(row, [((x - left) * fit + dx, (y - top) * fit + dy) for x, y in points]) for row, points in rows]
    solid = [thinned(points, 0.8) if row.get("filled") and not row.get("breaks") else [] for row, points in placed]
    strokes: list[Stroke] = []
    for n, (row, points) in enumerate(placed):
        over = [shape for shape in solid[n + 1 :] if len(shape) > 2]
        ink = _ink(row)
        cuts = [0, *(int(b) for b in row.get("breaks") or []), len(points)]
        for a, b in zip(cuts, cuts[1:]):
            run = points[a:b]
            if solid[n] and run and math.dist(run[0], run[-1]) > 0.5:
                run = [*run, run[0]]
            piece: list[Point] = []
            for p in _spaced(thinned(run, 0.8), 4.0):
                if _covered(p, over, 2.0):
                    if len(piece) > 1:
                        strokes.append(Stroke(ink, thinned(piece, 0.8)))
                    piece = []
                else:
                    piece.append(p)
            if len(piece) > 1:
                strokes.append(Stroke(ink, thinned(piece, 0.8)))
    return strokes, _pools([(shape, str(row["fill"])) for shape, (row, _) in zip(solid, placed)], strokes, wide, high)


def preview(strokes: list[Stroke], parts: list[Part], wide: float, high: float, palette: Iterable[str]) -> bytes:
    tones = list(palette)
    sheet = Image.new("RGB", (max(int(wide), 1), max(int(high), 1)), "#ffffff")
    pen = ImageDraw.Draw(sheet)
    for stroke in strokes:
        pen.line(stroke.path, fill=nearest(stroke.color, tones) or stroke.color, width=4, joint="curve")
    for part in parts:
        spot = (min(int(part.at[0]), sheet.width - 1), min(int(part.at[1]), sheet.height - 1))
        ImageDraw.floodfill(sheet, spot, _rgb(nearest(part.color, tones) or part.color))
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=90)
    return out.getvalue()


def likeness(asked: list[dict[str, Any]], seen: dict[str, int], told: str = "") -> float:
    if not asked:
        return 1.0
    counted = sum(max(0.0, 1 - abs(seen.get(row["thing"], 0) - row["count"]) / row["count"]) for row in asked) / len(asked)
    if not told:
        return counted
    named = sum(row["thing"].lower() in told.lower() for row in asked) / len(asked)
    return 0.5 * counted + 0.5 * named


def tone_name(red: int, green: int, blue: int) -> str:
    hue, strength, light = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    hue *= 360
    if light < 0.22:
        return "black"
    if strength < 0.1:
        return "white" if light > 0.93 else "grey"
    if hue < 14 or hue >= 345:
        return "pink" if strength < 0.45 and light > 0.8 else "red"
    if hue < 44:
        return "brown" if light < 0.62 else "orange"
    return next(name for limit, name in ((70, "yellow"), (165, "green"), (195, "cyan"), (255, "blue"), (290, "purple"), (345, "pink")) if hue < limit)


def tones_on(picture: bytes, least: float = 0.004) -> list[tuple[str, float]]:
    with Image.open(io.BytesIO(picture)) as image:
        small = image.convert("RGB").resize((max(image.width // 2, 1), max(image.height // 2, 1)), Image.Resampling.NEAREST)
    total: Counter[str] = Counter()
    for count, dot in small.getcolors(small.width * small.height) or []:
        total[tone_name(*dot)] += count
    whole = sum(total.values())
    return [(name, round(100 * count / whole, 1)) for name, count in total.most_common() if count / whole >= least]


def _rgb(tone: str) -> tuple[int, int, int]:
    return int(tone[1:3], 16), int(tone[3:5], 16), int(tone[5:7], 16)


def _rows(things: Iterable[Any]) -> tuple[list[Any], list[Any]]:
    rows = list(things)
    named = [t for t in rows if _BEHIND.search(f"{t.place} {t.title}")]
    behind = [t for t in rows if t in named or any(abs(t.y - b.y) < 10 and abs(t.x - b.x) < 320 for b in named)]
    front = [t for t in rows if t not in behind]
    return (front, behind) if any(_SWATCH.search(t.title) for t in front) else (rows, [])


def fillings(things: Iterable[Any]) -> tuple[dict[str, str], str]:
    _, behind = _rows(things)
    none = next((t.ref for t in behind if re.fullmatch(r"(transparent|none|no fill|aucun\w*|sans)", t.title.strip().lower())), "")
    return {f"#{tone[1].lower()}": t.ref for t in reversed(behind) if (tone := _SWATCH.search(t.title)) and t.role not in ("drawing", "field", "link")}, none


def swatches(things: Iterable[Any]) -> dict[str, str]:
    found: dict[str, str] = {}
    for thing in _rows(things)[0]:
        tone = _SWATCH.search(thing.title)
        if tone and thing.role not in ("drawing", "field", "link") and len(thing.title) < 60:
            found.setdefault(f"#{tone[1].lower()}", thing.ref)
    return found


def colour_field(things: Iterable[Any]) -> str:
    return next((t.ref for t in things if t.role == "field" and _CODE.search(t.state)), "")


def colour_opener(things: Iterable[Any]) -> str:
    return next((t.ref for t in things if t.role not in ("drawing", "field") and _OPENER.search(t.title.strip())), "")


@lru_cache(maxsize=512)
def _as_seen(tone: str) -> tuple[float, float, float]:
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255 for c in _rgb(tone)))
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    x, y, z = (v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116 for v in (x, y, z))
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def apart(one: str, other: str) -> float:
    return math.dist(_as_seen(one), _as_seen(other))


def nearest(tone: str, palette: Iterable[str]) -> str:
    return min(palette, key=lambda other: apart(tone, other), default="")
