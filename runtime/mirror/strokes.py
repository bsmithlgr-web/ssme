from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Optional

from playwright.async_api import Page

WIDE, HIGH = 1000.0, 750.0
SPACE = "http://www.w3.org/2000/svg"
_SHAPES = frozenset({"path", "circle", "ellipse", "rect", "line", "polyline", "polygon"})
_KEPT = frozenset(
    "d cx cy r rx ry x y x1 y1 x2 y2 width height points transform fill stroke stroke-width opacity fill-opacity stroke-opacity "
    "stroke-linecap stroke-linejoin fill-rule".split()
)
_STYLED = ("fill", "stroke", "stroke-width", "opacity", "fill-opacity", "stroke-opacity", "stroke-linecap", "stroke-linejoin", "fill-rule")
_VALUE = re.compile(r"[\w\s#.,()%+\-]*")
_GRADIENT = re.compile(r"url\(['\"]?#([\w-]+)['\"]?\)")

FLATTEN = """() => {
  const svg = document.querySelector('svg'), home = svg.getScreenCTM().inverse(), out = [];
  const hex = c => { const m = c.match(/[\\d.]+/g); if (!m || c === 'none' || (m.length > 3 && +m[3] === 0)) return ''; return '#' + m.slice(0, 3).map(v => Math.round(+v).toString(16).padStart(2, '0')).join('') };
  const seen = e => { let o = 1; for (let n = e; n && n !== svg.parentNode; n = n.parentNode) o *= +getComputedStyle(n).opacity; return o };
  for (const e of svg.querySelectorAll('path,circle,ellipse,rect,line,polyline,polygon')) {
    let whole = 0; try { whole = e.getTotalLength() } catch (_) { continue }
    if (!whole || !isFinite(whole)) continue;
    const m = home.multiply(e.getScreenCTM()), s = getComputedStyle(e), count = Math.max(8, Math.min(420, Math.ceil(whole / 4))), step = whole / count;
    const points = [], breaks = []; let last = null;
    for (let i = 0; i <= count; i++) {
      const p = e.getPointAtLength(i * step);
      if (last && Math.hypot(p.x - last.x, p.y - last.y) > step * 1.6 + 0.5) breaks.push(points.length);
      last = p; const q = p.matrixTransform(m); points.push([+q.x.toFixed(1), +q.y.toFixed(1)]);
    }
    const o = seen(e), fill = e.tagName === 'line' ? '' : hex(s.fill), stroke = hex(s.stroke), scale = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
    if (!fill && !stroke) continue;
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    out.push({ points, breaks, fill, stroke, width: stroke ? +(parseFloat(s.strokeWidth) * scale).toFixed(1) : 0, alpha: +(o * +(fill ? s.fillOpacity : s.strokeOpacity)).toFixed(2),
      box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] });
  }
  return out;
}"""


def safe_svg(text: str) -> Optional[str]:
    found = re.search(r"<svg\b.*</svg>", text, re.S)
    if not found or len(found[0]) > 120_000 or "<!DOCTYPE" in found[0] or "<!ENTITY" in found[0]:
        return None
    clean = re.sub(r"<!--.*?-->", "", found[0], flags=re.S)
    clean = re.sub(r"\s(?:xmlns(?::\w+)?|xlink:\w+)=(\"[^\"]*\"|'[^']*')", "", clean)
    try:
        root = ET.fromstring(clean)
    except ET.ParseError:
        return None
    tones: dict[str, str] = {}
    for item in root.iter():
        if item.tag in ("linearGradient", "radialGradient"):
            stops = [str(s.get("stop-color") or _style(s).get("stop-color", "")) for s in item.iter("stop")]
            tones[str(item.get("id"))] = next((s for s in stops[len(stops) // 2 :] + stops if s), "#888888")

    def copy(item: ET.Element) -> Optional[ET.Element]:
        if item.tag not in _SHAPES and item.tag not in ("g", "svg"):
            return None
        made = ET.Element(item.tag)
        own = {k: v for k, v in item.attrib.items() if k in _KEPT}
        own.update({k: v for k, v in _style(item).items() if k in _STYLED})
        for key, value in own.items():
            tone = _GRADIENT.search(value)
            value = tones.get(tone[1], "#888888") if tone else value
            if _VALUE.fullmatch(value):
                made.set(key, value)
        for child in item:
            kept = copy(child)
            if kept is not None:
                made.append(kept)
        return made

    whole = copy(root)
    if whole is None or whole.tag != "svg" or not any(e.tag in _SHAPES for e in whole.iter()):
        return None
    box = str(root.get("viewBox") or "")
    whole.attrib.clear()
    whole.set("xmlns", SPACE)
    whole.set("viewBox", box if re.fullmatch(r"[\d.\s,\-]+", box) else f"0 0 {WIDE:g} {HIGH:g}")
    return ET.tostring(whole, encoding="unicode")


def _style(item: ET.Element) -> dict[str, str]:
    pairs = (part.split(":", 1) for part in str(item.get("style") or "").split(";") if ":" in part)
    return {k.strip(): v.strip() for k, v in pairs}


async def strokes(page: Page, svg: str) -> tuple[list[dict[str, Any]], bytes]:
    await page.set_viewport_size({"width": int(WIDE), "height": int(HIGH)})
    await page.set_content(f"<style>body{{margin:0;background:#fff}}svg{{width:{WIDE:g}px;height:{HIGH:g}px;display:block}}</style>{svg}")
    rows = await page.evaluate(FLATTEN)
    box = [float(x) for x in re.findall(r"-?[\d.]+", re.search(r'viewBox="([^"]+)"', svg)[1])]  # type: ignore[index]
    fit = min(WIDE / box[2], HIGH / box[3])
    left, top = (WIDE - box[2] * fit) / 2 - box[0] * fit, (HIGH - box[3] * fit) / 2 - box[1] * fit
    shapes = []
    for row in rows:
        x0, y0, x1, y1 = row["box"]
        if (x1 - x0) * (y1 - y0) > 0.9 * box[2] * box[3]:
            continue
        shapes.append(
            {
                "kind": "ink",
                "points": [[round(x * fit + left, 1), round(y * fit + top, 1)] for x, y in row["points"]],
                "breaks": row["breaks"],
                "text": "",
                "color": row["stroke"] or row["fill"],
                "fill": row["fill"],
                "alpha": max(0.05, min(1.0, float(row["alpha"]))),
                "width": round(float(row["width"]) * fit, 1),
                "filled": bool(row["fill"]),
            }
        )
    return shapes, await page.screenshot(type="jpeg", quality=85)
