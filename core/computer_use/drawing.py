from __future__ import annotations

import re
from typing import Any

from core.computer_use.reading import plain

WIDE, HIGH = 1000.0, 750.0
MODELS_AT_MOST = 3
ENOUGH = 1.9


def article_url(title: str) -> str:
    name = re.sub(r"[^\w\s(),.'’\-]", "", title).strip().replace(" ", "_")
    return f"https://en.wikipedia.org/wiki/{name[:1].upper()}{name[1:120]}" if name else ""


def known_as(names: list[str], articles: list[str]) -> list[str]:
    titles = [re.sub(r"\s*\(([^)]*)\)", r" \1", title).strip() for title in articles]
    return list(dict.fromkeys(name for name in [*names, *titles, *(title.split()[-1] for title in titles if title)] if name.strip()))


def likeness(seen: str, names: list[str], cut: float) -> float:
    said = re.sub(r"[^a-z ]", "", plain(seen)).strip()
    known = [plain(name).strip() for name in names if name.strip()]
    if not said:
        return 1.0 - 6.0 * cut
    if any(said in (name, f"a {name}", f"an {name}", f"the {name}") for name in known):
        return 2.0 - 6.0 * cut
    if any(re.search(rf"\b{re.escape(name)}s?\b", said) for name in known):
        return 1.5 - 6.0 * cut
    return 0.0


_POOR_MODEL = re.compile(
    r"\b(map|range|distribution|skulls?|skeletons?|skeletal|bones?|anatomy|diagram|spectrogram|logo|flags?|coat of arms|disease|lesions?|dead|killed|whaling|hunt\w*|chart|graph"
    r"|fossils?|teeth|tracks?|footprints?|stamp|x-ray|interior|inside|cockpit|engine|closeup|close-up|section|plan|scheme|cladogram|dissection|eggs?|dung|cooked|meat)\b"
)


def promising(pictures: list[tuple[str, str]], names: list[str], most: int) -> list[str]:
    kept: list[tuple[int, int, str]] = []
    for index, (address, about) in enumerate(pictures):
        words = plain(f"{re.sub(r'[_%+-]+', ' ', address.split('?')[0].rsplit('/', 1)[-1])} {about}")
        if _POOR_MODEL.search(words):
            continue
        named = any(re.search(rf"\b{re.escape(plain(name))}", words) for name in names if name.strip())
        kept.append((0 if named else 1, index, address))
    return list(dict.fromkeys(address for _, _, address in sorted(kept)))[:most]


def _within(part: list[dict[str, Any]], left: float, top: float, wide: float, high: float) -> list[dict[str, Any]]:
    xs = [p[0] for shape in part for p in shape["points"]]
    ys = [p[1] for shape in part for p in shape["points"]]
    if not xs:
        return []
    across, down = max(max(xs) - min(xs), 1.0), max(max(ys) - min(ys), 1.0)
    scale = min(wide / across, high / down)
    x0 = left + (wide - across * scale) / 2 - min(xs) * scale
    y0 = top + (high - down * scale) / 2 - min(ys) * scale
    return [
        {**shape, "points": [[round(x * scale + x0, 1), round(y * scale + y0, 1)] for x, y in shape["points"]], "width": round(float(shape["width"]) * scale, 2)}
        for shape in part
    ]


def side_by_side_ink(parts: list[list[dict[str, Any]]], top: float = 0.0, high: float = HIGH) -> list[dict[str, Any]]:
    room = WIDE / max(len(parts), 1)
    return [shape for index, part in enumerate(parts) for shape in _within(part, room * (index + 0.03), top + high * 0.02, room * 0.94, high * 0.96)]


def tinted(part: list[dict[str, Any]], color: str) -> list[dict[str, Any]]:
    red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    darker = "#{:02X}{:02X}{:02X}".format(*(round(v * 0.55) for v in (red, green, blue)))
    lighter = "#{:02X}{:02X}{:02X}".format(*(round(v + (255 - v) * 0.72) for v in (red, green, blue)))

    def light(tone: str) -> float:
        return sum(weight * int(tone[i : i + 2], 16) for weight, i in ((0.3, 1), (0.59, 3), (0.11, 5)))

    levels = sorted(light(shape["fill"]) for shape in part if shape["fill"])
    if not levels:
        return part
    low, high = levels[(len(levels) - 1) // 3], levels[(2 * len(levels) - 1) // 3]

    def tone(old: str) -> str:
        return "" if not old else darker if light(old) <= low else lighter if light(old) > high else color.upper()

    return [{**shape, "fill": tone(shape["fill"]), "color": tone(shape["color"]) or darker} for shape in part]


def composed(parts: list[list[dict[str, Any]]], words: list[tuple[str, list[dict[str, Any]]]]) -> list[dict[str, Any]]:
    if not parts:
        shares = [max(1, len(ink)) ** -0.35 for _, ink in words]
        out, top = [], HIGH * 0.08
        for (_, ink), share in zip(words, shares):
            high = HIGH * 0.84 * share / sum(shares)
            out += _within(ink, WIDE * 0.04, top + high * 0.08, WIDE * 0.92, high * 0.84)
            top += high
        return out
    above, below = [ink for place, ink in words if place == "top"], [ink for place, ink in words if place != "top"]
    strip = HIGH * 0.2
    top, bottom = strip * bool(above), strip * bool(below)
    out = side_by_side_ink(parts, top, HIGH - top - bottom)
    for lines, start in ((above, 0.0), (below, HIGH - strip)):
        for index, ink in enumerate(lines):
            out += _within(ink, WIDE * 0.08, start + strip * (index + 0.1) / len(lines), WIDE * 0.84, strip * 0.8 / len(lines))
    return out


def cutout(emoji: str) -> list[dict[str, Any]]:
    text = emoji.strip()
    if not text or len(text) > 8 or re.search(r"[A-Za-z0-9]", text):
        return []
    return [
        {"kind": "cutout", "points": [[0.0, 0.0], [700.0, 700.0]], "breaks": [], "text": text, "color": "#4FD8FF", "fill": "", "alpha": 1.0, "width": 3.0, "filled": True}
    ]


def clean_ink(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept = []
    for row in rows[:600]:
        points = [[float(p[0]), float(p[1])] for p in row.get("points", []) if len(p) == 2]
        tones = [str(row.get(key, "")) for key in ("fill", "color")]
        if len(points) < 3 or not all(re.fullmatch(r"#[0-9a-fA-F]{6}|", tone) for tone in tones):
            continue
        kept.append(
            {
                "kind": "ink",
                "points": points,
                "breaks": [int(b) for b in row.get("breaks", []) if 0 < int(b) < len(points)],
                "text": "",
                "color": tones[1] or tones[0],
                "fill": tones[0],
                "alpha": max(0.05, min(1.0, float(row.get("alpha", 1.0)))),
                "width": max(0.0, min(40.0, float(row.get("width", 0.0)))),
                "filled": bool(tones[0]),
            }
        )
    return kept
