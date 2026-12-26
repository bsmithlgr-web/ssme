from __future__ import annotations

from typing import Any

from playwright.async_api import Page

FACES = {
    "hand": "'Bradley Hand','Segoe Print','Comic Neue',cursive",
    "script": "'Snell Roundhand','Savoye LET','Segoe Script',cursive",
    "elegant": "Didot,'Bodoni 72','Playfair Display',Georgia,serif",
    "bold": "'Avenir Next Heavy','Futura','Segoe UI Black','DejaVu Sans',sans-serif",
    "chalk": "Chalkduster,'Marker Felt','Segoe Print',cursive",
    "round": "'Arial Rounded MT Bold','Nunito',Verdana,sans-serif",
}
LONGEST = 280

TRACE_JS = """([lines, face]) => {
  const SIZE = 150, PAD = 70, out = [], c = document.createElement('canvas'), g = c.getContext('2d', { willReadFrequently: true });
  const heavy = /Heavy|Futura/.test(face) ? '800 ' : '', font = `${heavy}${SIZE}px ${face}`;
  g.font = font;
  const wide = Math.max(...lines.map(l => g.measureText(l).width));
  const follow = (on, w, h) => {
    const at = (x, y) => x < 0 || y < 0 || x >= w || y >= h ? 0 : on[y * w + x], next = new Map(), key = (x, y) => x.toFixed(3) + ',' + y.toFixed(3);
    const mix = (a, b) => (0.5 - a) / (b - a);
    for (let y = -1; y < h; y++) for (let x = -1; x < w; x++) {
      const a = at(x, y), b = at(x + 1, y), d = at(x + 1, y + 1), e = at(x, y + 1), k = (a > .5) * 8 + (b > .5) * 4 + (d > .5) * 2 + (e > .5) * 1;
      if (!k || k === 15) continue;
      const N = () => [x + mix(a, b), y], E = () => [x + 1, y + mix(b, d)], S = () => [x + mix(e, d), y + 1], W = () => [x, y + mix(a, e)];
      const add = (p, q) => next.set(key(...p), q);
      const pairs = { 1: [[S, W]], 2: [[E, S]], 3: [[E, W]], 4: [[N, E]], 5: [[N, W], [S, E]], 6: [[N, S]], 7: [[N, W]], 8: [[W, N]], 9: [[S, N]], 10: [[W, S], [E, N]], 11: [[E, N]], 12: [[W, E]], 13: [[S, E]], 14: [[W, S]] }[k];
      for (const [p, q] of pairs) add(p(), q());
    }
    const loops = [];
    while (next.size) {
      const start = next.keys().next().value, loop = []; let k = start;
      while (next.has(k)) { const p = next.get(k); next.delete(k); loop.push(p); k = key(...p) }
      if (loop.length > 6) loops.push(loop);
    }
    return loops;
  };
  const thin = (loop) => { const kept = [loop[0]]; for (const p of loop) { const q = kept[kept.length - 1]; if (Math.hypot(p[0] - q[0], p[1] - q[1]) >= 2.2) kept.push(p) } kept.push(kept[0]); return kept };
  lines.forEach((line, row) => {
    g.font = font;
    const left = (wide - g.measureText(line).width) / 2, letters = [...line];
    letters.forEach((letter, i) => {
      if (!letter.trim()) return;
      const x = left + g.measureText(letters.slice(0, i + 1).join('')).width - g.measureText(letter).width, w = Math.ceil(g.measureText(letter).width + PAD * 2), h = Math.ceil(SIZE * 1.5 + PAD);
      c.width = w; c.height = h; g.font = font; g.fillStyle = '#000'; g.textBaseline = 'alphabetic'; g.fillText(letter, PAD, SIZE * 1.1);
      const data = g.getImageData(0, 0, w, h).data, on = new Float32Array(w * h);
      for (let j = 0; j < on.length; j++) on[j] = data[j * 4 + 3] / 255;
      const points = [], breaks = [];
      for (const loop of follow(on, w, h).sort((a, b) => b.length - a.length)) { if (points.length) breaks.push(points.length); for (const p of thin(loop)) points.push([+(p[0] - PAD + x).toFixed(1), +(p[1] + row * SIZE * 1.25).toFixed(1)]) }
      if (points.length) out.push({ letter, points, breaks });
    });
  });
  return out;
}"""


def in_lines(text: str, most: int = 18) -> list[str]:
    lines: list[str] = []
    for part in text.strip()[:LONGEST].split("\n"):
        line = ""
        for word in part.split():
            if line and len(line) + 1 + len(word) > most:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            lines.append(line)
    return lines[:6]


async def letters(page: Page, text: str, style: str, color: str, most: int = 0) -> list[dict[str, Any]]:
    lines = in_lines(text, most or (18 if len(text) > 26 else 26))
    if not lines:
        return []
    traced = await page.evaluate(TRACE_JS, [lines, FACES.get(style, FACES["hand"])])
    return [{"points": one["points"], "breaks": one["breaks"], "fill": color, "color": color, "width": 0.0, "alpha": 1.0} for one in traced]
