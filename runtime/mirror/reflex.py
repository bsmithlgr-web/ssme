from __future__ import annotations

import asyncio
import io
import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

from PIL import Image
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, Route

from runtime.mirror.boards import boards

LONGEST = 90.0
FASTEST = 0.03
THINKING = 2.0
REHEARSING = 6.0
IDLE = 4.0
STUCK = 1.0
ROUND = 16
MISSED = 0.35
CODE_LIMIT = 40000
OVER = "the time is over"
GAMES = 12
_LOST = re.compile(r"\b(tu as perdu|perdu|vous avez perdu|you lose|you lost|game over|partie (terminée|finie|nulle)|match nul|it'?s a draw|has perdido|empate)\b", re.I)
_WON = re.compile(r"\b(tu as gagné|gagné|vous avez gagné|you win|you won|victoire|bravo|has ganado|sorti en)\b", re.I)
_RESTART = re.compile(r"\b(rejouer|recommencer|nouvelle partie|réessayer|new game|play again|try again|restart|reiniciar|otra vez)\b", re.I)
ARROWS = ("ArrowLeft", "ArrowDown", "ArrowRight", "ArrowUp")

COLS = 40

SEE_JS = """() => {
  const out = [], W = innerWidth, H = innerHeight;
  const walk = root => {
    for (const e of root.querySelectorAll('*')) {
      if (e.shadowRoot) walk(e.shadowRoot);
      if (out.length >= 900 || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'HEAD', 'META', 'LINK'].includes(e.tagName)) continue;
      const own = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.nodeValue).join(' ').replace(/\\s+/g, ' ').trim();
      const value = 'value' in e && typeof e.value === 'string' && e.type !== 'password' ? e.value : '';
      const kind = typeof e.className === 'string' ? e.className : '';
      const said = (e.getAttribute('aria-label') || '').slice(0, 60);
      const image = e.tagName === 'IMG' ? (e.currentSrc || e.src || '').split(/[?#]/)[0].split('/').pop().slice(0, 60) : '';
      if (!own && !value && !kind && !said && !image && e.tagName !== 'BUTTON' && !/^(button|gridcell|cell)$/.test(e.getAttribute('role') || '')) continue;
      const b = e.getBoundingClientRect();
      if (b.width < 2 || b.height < 2 || b.right < 0 || b.bottom < 0 || b.left > W || b.top > H) continue;
      out.push({ t: own.slice(0, 80), v: value.slice(0, 80), c: kind.slice(0, 90), l: said, s: image, i: e.id || '', g: e.tagName.toLowerCase(), a: e.disabled ? 0 : /^(BUTTON|A|INPUT|SELECT|TEXTAREA|SUMMARY)$/.test(e.tagName) || e.onclick || e.getAttribute('role') === 'button' || getComputedStyle(e).cursor === 'pointer' ? 1 : 0, x: Math.round(b.left), y: Math.round(b.top), w: Math.round(b.width), h: Math.round(b.height) });
    }
  };
  walk(document);
  const canvas = [...document.querySelectorAll('canvas')].map(c => [c, c.getBoundingClientRect()]).filter(([, b]) => b.width * b.height > W * H * 0.06 && b.top < H && b.left < W)
    .sort((a, b) => b[1].width * b[1].height - a[1].width * a[1].height)[0];
  const drawn = canvas && canvas[1];
  let paint = null;
  if (drawn && drawn.top >= 0 && drawn.left >= 0 && drawn.bottom <= H && drawn.right <= W) try {
    const src = canvas[0], known = src.__cell;
    if (known === undefined && src.width * src.height <= 1500000) {
      const q = document.createElement('canvas'); q.width = src.width; q.height = src.height; const k = q.getContext('2d', { willReadFrequently: true }); k.drawImage(src, 0, 0);
      const w = q.width, h = q.height, px = new Uint32Array(k.getImageData(0, 0, w, h).data.buffer), edges = [new Map(), new Map()];
      const note = (m, at) => m.set(at, (m.get(at) || 0) + 1);
      for (let y = 3; y < h; y += 7) for (let x = 1; x < w; x++) if (px[y * w + x] !== px[y * w + x - 1]) note(edges[0], x);
      for (let x = 3; x < w; x += 7) for (let y = 1; y < h; y++) if (px[y * w + x] !== px[(y - 1) * w + x]) note(edges[1], y);
      const all = [...edges[0].keys(), ...edges[1].keys()]; let cell = 0;
      if (edges[0].size && edges[1].size && all.length < 160) for (let g = 80; g >= 8 && !cell; g--) if (w % g === 0 && h % g === 0 && all.every(v => v % g === 0)) cell = g;
      if (cell) src.__cell = cell; else if ((src.__tries = (src.__tries || 0) + 1) > 12) src.__cell = 0;
    }
    const cell = src.__cell || 0, cols = cell ? src.width / cell : COLS, rows = cell ? src.height / cell : Math.max(4, Math.round(cols * drawn.height / drawn.width)), o = document.createElement('canvas'); o.width = cols; o.height = rows;
    const g = o.getContext('2d', { willReadFrequently: true }); if (cell) g.imageSmoothingEnabled = false; else g.imageSmoothingQuality = 'high'; g.drawImage(src, 0, 0, cols, rows);
    const d = g.getImageData(0, 0, cols, rows).data; let any = false; const cells = [];
    for (let i = 0; i < d.length; i += 4) { const k = d[i + 3] / 255; if (k) any = true; cells.push([0, 1, 2].map(j => Math.round(d[i + j] * k + 255 * (1 - k)).toString(16).padStart(2, '0')).join('')) }
    if (any) paint = { x: Math.round(drawn.left), y: Math.round(drawn.top), w: Math.round(drawn.width), h: Math.round(drawn.height), cols, rows, cells, exact: cell > 0 };
  } catch (e) { paint = null }
  const area = drawn && [Math.max(drawn.left, 0), Math.max(drawn.top, 0), Math.min(drawn.right, W), Math.min(drawn.bottom, H)].map(Math.round);
  return { title: document.title, url: location.href, all: out, area: area || null, paint };
}"""

SEE_JS = SEE_JS.replace("COLS", str(COLS))

TEACH_JS = """code => {
  const text = code.replace(/^\\s*```\\w*|```\\s*$/g, '').trim();
  let made = null, wrong = null;
  try { made = (0, eval)(text + "\\n;typeof next === 'function' ? next : null") } catch (e) { wrong = e }
  if (typeof made !== 'function') try { made = (0, eval)('(' + text.replace(/;\\s*$/, '') + ')') } catch (e) { wrong = wrong || e }
  if (typeof made !== 'function' && !/function\\s+next/.test(text)) try { made = (0, eval)('(function next(page, memory) {' + text + '\\n})') } catch (e) { wrong = wrong || e }
  if (typeof made !== 'function') throw wrong || new Error('code must define function next(page, memory)');
  window.open = () => null; window.WebSocket = undefined; window.RTCPeerConnection = undefined;
  window.__next = made; window.__memory = {}; return true;
}"""
ASK_JS = """page => {
  let was = null;
  try { was = structuredClone(window.__memory) } catch (e) {}
  const r = window.__next(page, window.__memory);
  if (typeof r === 'string' || r && !r.wait) window.__before = was;
  return r === undefined ? null : JSON.parse(JSON.stringify(r));
}"""
UNDO_JS = "() => { if (window.__before) window.__memory = window.__before; window.__before = null }"
MIND_JS = "() => { try { return JSON.stringify(window.__memory).slice(0, 700) } catch (e) { return '' } }"


@dataclass
class Played:
    ticks: int
    acts: int
    seconds: float
    ended: str
    last: dict[str, Any]
    mind: str = ""
    moved: int = 0
    places: str = ""


async def look(page: Page) -> dict[str, Any]:
    seen = dict(await asyncio.wait_for(page.evaluate(SEE_JS), 4.0))
    area = seen.pop("area", None)
    seen["boards"] = boards(seen["all"])
    if area and seen.get("paint") is None and area[2] - area[0] > 20 and area[3] - area[1] > 20:
        left, top, right, bottom = area
        raw = await page.screenshot(type="jpeg", quality=80, scale="css", clip={"x": left, "y": top, "width": right - left, "height": bottom - top}, timeout=4000)
        cols, rows = COLS, max(4, round(COLS * (bottom - top) / (right - left)))
        small = Image.open(io.BytesIO(raw)).convert("RGB").resize((cols, rows), Image.Resampling.BOX)
        data = small.tobytes()
        cells = [data[i : i + 3].hex() for i in range(0, len(data), 3)]
        seen["paint"] = {"x": left, "y": top, "w": right - left, "h": bottom - top, "cols": cols, "rows": rows, "cells": cells}
    return seen


def remember(seen: dict[str, Any], shown: dict[tuple[int, int, str], list[str]]) -> None:
    def face(one: dict[str, Any]) -> str:
        return str(one.get("t") or one.get("s") or one.get("l") or "")

    def place(one: dict[str, Any]) -> tuple[int, int, str]:
        return round(one["x"]), round(one["y"]), str(one["g"])

    for one in seen["all"]:
        if not one.get("a") or not face(one):
            continue
        faces = shown.setdefault(place(one), [])
        if face(one) not in faces:
            faces.append(face(one))
            del faces[:-6]
        one["was"] = [f for f in faces if f != face(one)]
    for n, board in enumerate(seen.get("boards") or []):
        for r, line in enumerate(board["cells"]):
            for c, cell in enumerate(line):
                if isinstance(cell, dict) and "x" in cell:
                    cell["row"], cell["col"] = r, c
                    cell["was"] = [f for f in shown.get((round(cell["x"]), round(cell["y"]), str(cell.get("g"))), []) if f != face(cell)]
        there = [cell for line in board["cells"] for cell in line if isinstance(cell, dict) and "was" in cell]
        faces = Counter(face(cell) for cell in there)
        cover = faces.most_common(1)[0][0] if faces and (faces.most_common(1)[0][1] >= 3 or len(shown) and not any(cell["was"] for cell in there)) else board.get("cover")
        kept = shown.get((n, -1, "cover"))
        if kept and kept[0] in faces:
            cover = kept[0]
        elif cover and faces[cover] >= 3:
            shown[(n, -1, "cover")] = [cover]
        for cell in there:
            cell["hides"] = cell["was"][-1] if cell["was"] and face(cell) == cover else None
            cell["covered"] = bool(cell.get("a")) and cover is not None and face(cell) == cover
            cell["face"] = cell["hides"] if cell["covered"] else face(cell) or None


def hidden(seen: dict[str, Any]) -> str:
    told = []
    for board in (seen.get("boards") or [])[:1]:
        cells = [cell for line in board["cells"] for cell in line if isinstance(cell, dict) and cell.get("was")]
        told = [f"cells[{cell['row']}][{cell['col']}].face = {json.dumps(cell['hides'], ensure_ascii=False)}" for cell in cells[:40] if cell.get("hides")]
    return "; ".join(told)


def _under(seen: list[dict[str, Any]], x: float, y: float) -> str:
    there = [e for e in seen if e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]]
    if not there:
        return f"on nothing at {x:.0f},{y:.0f}"
    one = min(there, key=lambda e: e["w"] * e["h"])
    return f"on {one['g']} «{(one['t'] or one['l'] or one['i'] or one['c'])[:40]}» at {x:.0f},{y:.0f}"


def _another(seen: list[dict[str, Any]], x: float, y: float, useless: list[str], turn: int) -> tuple[float, float]:
    there = [e for e in seen if e.get("a") and e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]]
    if not there:
        return x, y
    one = min(there, key=lambda e: e["w"] * e["h"])
    like = [e for e in seen if e.get("a") and e["g"] == one["g"] and e["c"].split()[:1] == one["c"].split()[:1] and abs(e["w"] - one["w"]) < 4]
    middles = [(e["x"] + e["w"] / 2, e["y"] + e["h"] / 2) for e in like]
    left = [m for m in middles if f"click {_under(seen, *m)}" not in useless]
    return left[turn % len(left)] if left else (x, y)


def _touch(seen: list[dict[str, Any]], x: float, y: float) -> tuple[Optional[tuple[int, int]], set[tuple[int, int]]]:
    there = [e for e in seen if e.get("a") and e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]]
    if not there:
        return None, set()
    one = min(there, key=lambda e: e["w"] * e["h"])
    like = [e for e in seen if e.get("a") and e["g"] == one["g"] and e["c"].split()[:1] == one["c"].split()[:1] and e["t"] == one["t"] and abs(e["w"] - one["w"]) < 4]
    return (round(one["x"] + one["w"] / 2), round(one["y"] + one["h"] / 2)), {(round(e["x"] + e["w"] / 2), round(e["y"] + e["h"] / 2)) for e in like}


def _state_at(seen: list[dict[str, Any]], spot: tuple[int, int]) -> Optional[tuple[str, ...]]:
    one = next((e for e in seen if e.get("a") and (round(e["x"] + e["w"] / 2), round(e["y"] + e["h"] / 2)) == spot), None)
    return None if one is None else tuple(str(one.get(k, "")) for k in ("t", "v", "c", "l", "s"))


def circling(recent: list[tuple[int, int]], touched: set[tuple[int, int]], like: set[tuple[int, int]]) -> str:
    few, never = set(recent[-ROUND:]), sorted(like - touched)
    if len(recent) < ROUND or len(few) > 3 or len(never) < max(4, 2 * len(few)):
        return ""
    where = ", ".join(f"{x},{y}" for x, y in sorted(few))
    return f"it goes round in circles: the last {ROUND} clicks all fell on {where}, while {len(never)} others that look the same were never touched, such as {', '.join(f'{x},{y}' for x, y in never[:6])}"


def _ending(seen: list[dict[str, Any]]) -> str:
    return next((e["t"] for e in seen if 2 < len(e["t"]) < 60 and (_LOST.search(e["t"]) or _WON.search(e["t"]))), "")


async def _again(page: Page, seen: list[dict[str, Any]], click: Callable[[float, float], Awaitable[Optional[str]]]) -> None:
    button = next((e for e in seen if e.get("a") and _RESTART.search(e["t"] or e["l"])), None)
    if button is not None:
        await click(button["x"] + button["w"] / 2, button["y"] + button["h"] / 2)
    else:
        await page.reload(wait_until="load", timeout=8000)
    await asyncio.sleep(0.4)


async def _closed(route: Route) -> None:
    await route.abort()


async def teach(thinker: Page, code: str, patience: float = THINKING) -> None:
    if len(code) > CODE_LIMIT:
        raise ValueError("this reflex is too long")
    await thinker.route("**/*", _closed)
    await asyncio.wait_for(thinker.evaluate(TEACH_JS, code), patience)


async def rehearse(thinker: Page, code: str, seen: dict[str, Any]) -> Optional[str]:
    try:
        await teach(thinker, code, REHEARSING)
        order = await asyncio.wait_for(thinker.evaluate(ASK_JS, seen | {"useless": []}), REHEARSING)
    except asyncio.TimeoutError:
        return "too slow to answer"
    except (PlaywrightError, ValueError) as exc:
        return (str(exc).splitlines() or ["it fails"])[0].removeprefix("Page.evaluate: ")[:300]
    if order is None or isinstance(order, str) or isinstance(order, dict) and any(k in order for k in ("key", "click", "wait", "reload", "done")):
        return None
    return f"it answered {json.dumps(order)[:120]}, which is none of key, click, wait, done"


async def play(
    page: Page,
    thinker: Page,
    code: str,
    seconds: float,
    press: Callable[[str], Awaitable[None]],
    click: Callable[[float, float], Awaitable[Optional[str]]],
    pause: float = 0.09,
    clear: Optional[Callable[[], Awaitable[bool]]] = None,
    wakes: int = 0,
    faces: Optional[dict[tuple[int, int, str], list[str]]] = None,
) -> Played:
    await teach(thinker, code, REHEARSING)
    clock = asyncio.get_running_loop().time
    start, ticks, acts, still = clock(), 0, 0, 0
    before: Any = None
    calm, waited = start, None
    useless: list[str] = []
    used: set[str] = set()
    games = moved = woken = roused = 0
    did = ""
    recent: list[tuple[int, int]] = []
    touched: set[tuple[int, int]] = set()
    missed: Optional[tuple[Optional[tuple[int, int]], Any]] = None
    undone = 0

    async def end(ended: str, last: dict[str, Any]) -> Played:
        often = ", ".join(f"{place} ({count} times)" for place, count in pressed.most_common(3))
        told = f"{len(pressed)} different places clicked, most often {often}" if sum(pressed.values()) > 5 else ""
        if roused >= 2:
            told += ". The function kept waiting on a flag of its own memory that nothing clears, so the engine emptied memory before every call: write it without memory"
        return Played(ticks, acts, clock() - start, ended, last, str(await asyncio.wait_for(thinker.evaluate(MIND_JS), THINKING)), moved, told)

    limit = min(max(seconds, 1.0), LONGEST)
    shown = {} if faces is None else faces
    pressed: Counter[str] = Counter()
    while clock() - start < limit:
        seen = await look(page)
        remember(seen, shown)
        now = (seen["all"], seen["paint"] and seen["paint"]["cells"])
        if did and now == before:
            useless = [*useless, did] if did not in useless else useless
        elif did:
            useless = []
            moved += 1
            undone = 0
        elif now != before:
            useless = []
        did = ""
        if roused >= 2:
            await thinker.evaluate("() => { window.__memory = {} }")
        order = await asyncio.wait_for(thinker.evaluate(ASK_JS, seen | {"useless": useless}), THINKING)
        ticks += 1
        if isinstance(order, str):
            order = {"key": order}
        if not isinstance(order, dict) or order.get("wait"):
            if now != waited:
                calm, waited = clock(), now
            elif (
                missed is not None
                and undone < 8
                and clock() - calm > MISSED
                and not _ending(seen["all"])
                and missed[1] == (now if missed[0] is None else _state_at(seen["all"], missed[0]))
            ):
                missed, waited, undone = None, None, undone + 1
                await thinker.evaluate(UNDO_JS)
                continue
            elif clock() - calm > 1.0 and _WON.search(_ending(seen["all"])):
                return await end(f"done: {_ending(seen['all'])}", seen)
            elif clock() - calm > IDLE / 2 and games < GAMES and _ending(seen["all"]) and not _WON.search(_ending(seen["all"])):
                games += 1
                await _again(page, seen["all"], click)
                shown.clear()
                await thinker.evaluate("() => { window.__memory = {} }")
                waited = None
                continue
            elif clock() - calm > STUCK and wakes > 0 and acts > woken and not _ending(seen["all"]):
                wakes, woken, roused = wakes - 1, acts, roused + 1
                await thinker.evaluate("() => { window.__memory = {} }")
                calm = clock()
            elif clock() - calm > IDLE:
                return await end(f"it only waited, answering {json.dumps(order)[:80]}, while the page stood still", seen)
            await asyncio.sleep(max(FASTEST, pause))
            continue
        if "done" in order:
            return await end(f"done: {str(order['done'])[:300]}", seen)
        if order.get("reload"):
            await page.reload(wait_until="load", timeout=8000)
            did, useless, waited, missed = "", [], None, None
            shown.clear()
        elif order.get("key"):
            did = str(order["key"])[:20]
            used |= {did}
            recent.clear()
            if did in useless:
                others = [k for k in (ARROWS if did in ARROWS else sorted(used)) if k not in useless]
                did = others[ticks % len(others)] if others else did
            missed = None, now
            await press(did)
        elif isinstance(order.get("click"), list) and len(order["click"]) == 2:
            x, y = float(order["click"][0]), float(order["click"][1])
            did = f"click {_under(seen['all'], x, y)}"
            if did in useless:
                x, y = _another(seen["all"], x, y, useless, ticks)
                did = f"click {_under(seen['all'], x, y)}"
            pressed[_under(seen["all"], x, y).split(" at ")[-1]] += 1
            spot, like = _touch(seen["all"], x, y)
            if spot is None:
                recent.clear()
            else:
                recent.append(spot)
                touched.add(spot)
            missed = None if spot is None else (spot, _state_at(seen["all"], spot))
            stopped = await click(x, y)
            if stopped:
                return await end(f"stopped: {stopped}", seen)
            looping = circling(recent, touched, like)
            if looping:
                return await end(looping, seen)
        else:
            return await end(f"unknown order {str(order)[:120]}", seen)
        acts += 1
        waited = None
        still = still + 1 if now == before else 0
        before = now
        if still == 6 and clear is not None and await clear():
            still = 0
        if still >= 5 and games < GAMES:
            over = _ending(seen["all"])
            if over and _WON.search(over):
                return await end(f"done: {over}", seen)
            if over:
                games += 1
                await _again(page, seen["all"], click)
                shown.clear()
                await thinker.evaluate("() => { window.__memory = {} }")
                still, useless, did, before, waited = 0, [], "", None, None
                continue
        if still >= (9 if did in useless else 25):
            return await end(f"nothing changed for {still} acts, the last one was {did or 'nothing'}: it has no effect here", seen)
        await asyncio.sleep(max(FASTEST, pause))
    last = await look(page)
    remember(last, shown)
    return await end(OVER, last)


__all__ = ["CODE_LIMIT", "LONGEST", "OVER", "Played", "PlaywrightError", "SEE_JS", "hidden", "look", "play", "rehearse", "remember", "teach"]
