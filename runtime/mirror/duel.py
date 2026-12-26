from __future__ import annotations

import asyncio
import re
from typing import Any, Optional

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page

from runtime.mirror.reflex import teach

THINK_MS = 650
CHECKING = 9.0

SEARCH_JS = r"""
const __page = p => JSON.parse(JSON.stringify({ ...p, useless: [], paint: null }));
const __same = (a, b) => JSON.stringify(a.board) === JSON.stringify(b.board);
const __best = (root, legal, visited) => {
  const stop = performance.now() + THINK_MS, late = () => performance.now() > stop, WIN = 1e6;
  const value = (s, depth, low, high, mine, ply, loud) => {
    if (late()) throw 'late';
    const r = result(s);
    if (r !== null && r !== undefined) return r ? r * (WIN - ply) : 0;
    const now = score(s);
    if (depth <= 0) {
      if (loud <= 0) return now;
      if (mine ? now >= high : now <= low) return now;
      if (mine) low = Math.max(low, now); else high = Math.min(high, now);
    }
    let kids = moves(s).map(m => { const n = play(s, m); return [score(n), n] });
    if (depth <= 0) kids = kids.filter(([v]) => Math.abs(v - now) >= 0.9);
    if (!kids.length) return now;
    kids.sort((a, b) => mine ? b[0] - a[0] : a[0] - b[0]);
    if (depth <= 0) kids = kids.slice(0, 6);
    let top = depth <= 0 ? now : mine ? -Infinity : Infinity;
    for (const [, n] of kids) {
      const v = value(n, depth - 1, low, high, !mine, ply + 1, depth <= 0 ? loud - 1 : loud);
      if (mine) { if (v > top) top = v; if (v > low) low = v } else { if (v < top) top = v; if (v < high) high = v }
      if (low >= high) break;
    }
    return top;
  };
  let order = legal.map(m => { const n = play(root, m), known = visited[JSON.stringify(n.board)] || 0; return { m, n, known, v: score(n) } }).sort((a, b) => b.v - a.v), chosen = order[0], depth = 0;
  try {
    for (depth = 1; depth < 9; depth++) {
      let low = -Infinity; const row = [];
      for (const o of order) {
        const r = result(o.n), room = r === null || r === undefined ? moves(o.n).length : 0;
        let v = value(o.n, depth - 1, low === -Infinity ? low : low - 3, Infinity, false, 1, 3);
        if (Math.abs(v) < WIN / 2) v = v - 0.012 * room - 0.6 * o.known;
        row.push({ ...o, v }); if (v > low) low = v;
        if (v > WIN / 2) break;
      }
      order = [...row.sort((a, b) => b.v - a.v), ...order.filter(o => !row.some(x => x.m === o.m))]; chosen = order[0];
      if (chosen.v > WIN / 2) break;
    }
  } catch (e) { if (e !== 'late') throw e }
  return { m: chosen.m, n: chosen.n, depth };
};
function next(page, memory) {
  const M = memory; M.visited = M.visited || {}; M.bad = M.bad || {}; M.q = M.q || []; M.turns = M.turns || 0; M.facts = M.facts || [];
  if (M.q.length) return M.q.shift();
  let s = read(page);
  if (!s) return { wait: true };
  if (M.last) {
    if (__same(s, M.last.before)) {
      if ((M.last.grace = (M.last.grace || 0) + 1) < 4) return { wait: true };
      const k = JSON.stringify(s.board); (M.bad[k] = M.bad[k] || []).push(JSON.stringify(M.last.m)); M.refused = (M.refused || 0) + 1; if (M.facts.length < 6) M.facts.push({ kind: 'refused', page: M.last.page, clicks: M.last.clicks }); s = M.last.before; M.last = null;
    } else if (__same(s, M.last.after)) {
      if ((M.last.held = (M.last.held || 0) + 1) < 60) return { wait: true };
      return { wait: true };
    } else {
      let known = null;
      if (result(M.last.after) === null) for (const r of moves(M.last.after)) { const n = play(M.last.after, r); if (__same(n, s)) { known = n; break } }
      if (!known && result(M.last.after) === null) {
        const now = JSON.stringify(s.board);
        if (M.odd !== now) { M.odd = now; return { wait: true } }
        if (M.facts.length < 6) M.facts.push({ kind: 'unknown', page: M.last.page, clicks: M.last.clicks, after: __page(page) });
      }
      if (known) s = known; else M.surprise = (M.surprise || 0) + 1;
      M.last = null;
    }
  }
  const r = result(s);
  M.stuck = r !== null && r !== undefined ? `result(state) says ${r}` : null;
  if (M.stuck) return { wait: true };
  const k = JSON.stringify(s.board), legal = moves(s).filter(m => !(M.bad[k] || []).includes(JSON.stringify(m)));
  if (!legal.length) { M.stuck = 'moves(state) finds nothing the page accepts'; return { wait: true } }
  const b = __best(s, legal, M.visited), after = JSON.stringify(b.n.board);
  M.visited[after] = (M.visited[after] || 0) + 1; M.turns++; M.depth = b.depth;
  const g = gestures(b.m, page, s); M.last = { before: s, after: b.n, m: b.m, page: __page(page), clicks: g }; M.q = g.slice(1); return g[0];
}
""".replace("THINK_MS", str(THINK_MS))

SHARE_JS = "Object.assign(window, { read, moves, play, result, score, gestures, counts: typeof counts === 'undefined' ? undefined : counts, start: typeof start === 'undefined' ? undefined : start });"

CHECK_JS = r"""page => {
  const short = v => (JSON.stringify(v) || String(v)).slice(0, 420), s = read(page), rest = v => short({ ...v, board: undefined });
  if (!s || !s.board) return 'read(page) gave ' + short(s ?? null) + '; it must give {board: [...], ...} for the position on the page now';
  const kept = JSON.stringify(s), first = moves(s);
  if (!Array.isArray(first) || !first.length) return 'moves(state) is empty for the position on the page. board: ' + short(s.board) + ', the rest of the state: ' + rest(s) + '. Follow one piece by hand: whose turn is it in the state, how does moves tell its pieces apart, what filters every move out?';
  if (JSON.stringify(s) !== kept) return 'moves changed the state it was given; copy before you change anything';
  const g = gestures(first[0], page, s);
  if (!Array.isArray(g) || !g.length || !g.every(x => x && (x.key || Array.isArray(x.click) && x.click.length === 2 && x.click.every(Number.isFinite)))) return 'gestures gave ' + short(g ?? null) + '; it must give a list of {click: [x, y]} or {key: ...}';
  const n = play(s, first[0]);
  if (JSON.stringify(s) !== kept) return 'play changed the state it was given; copy the board first';
  if (JSON.stringify(n.board) === JSON.stringify(s.board)) return 'play gave back the same board for ' + short(first[0]);
  if (typeof score(s) !== 'number' || !Number.isFinite(score(s))) return `score(state) gives ${String(score(s))} for the board ${short(s.board)}, the rest of the state: ${rest(s)}. It must be a finite number: look for a table read with a key it does not have, or a missing return`;
  const from = typeof start !== 'undefined' && start && start.board ? start : s, begin = moves(from);
  if (from.board.length !== s.board.length) return 'start.board has ' + from.board.length + ' squares and read gives ' + s.board.length;
  if (typeof counts !== 'undefined' && Array.isArray(counts)) {
    const walk = (x, d) => { const r = result(x); if (r !== null && r !== undefined) return 0; const l = moves(x); return d === 1 ? l.length : l.reduce((t, m) => t + walk(play(x, m), d - 1), 0) };
    for (let d = 1; d <= Math.min(3, counts.length); d++) { const got = walk(from, d); if (got === counts[d - 1]) continue;
      const wrong = `counting every line of ${d} move(s) from ${from === s ? 'this position' : 'start'} gives ${got}, and you know that ${counts[d - 1]} is right${d > 1 ? `, while the count for ${d - 1} is right` : ''}. `;
      if (d === 1) return wrong + 'Moves found now: ' + begin.map(m => JSON.stringify(m)).join(' ').slice(0, 900);
      let dead = '';
      const dig = (x, left, path) => { if (dead) return; const r = result(x), l = moves(x); if (r !== null && r !== undefined || !l.length) { dead = `After ${path.map(short).join(' then ')} the state is ${short(x)}: there result gives ${short(r ?? null)} and moves finds ${l.length} moves. The game goes on there, so it is wrong.`; return } if (left) for (const m of l) dig(play(x, m), left - 1, [...path, m]) };
      if (got < counts[d - 1] * 0.98) dig(from, d - 1, []);
      if (dead) return wrong + dead;
      const x = play(from, begin[0]), l = moves(x);
      return wrong + `Lines after each first move: ${begin.map(m => `${short(m).slice(0, 50)} ${walk(play(from, m), d - 1)}`).join('; ').slice(0, 900)}. After ${short(begin[0])} the other side has ${l.length} moves: ${l.map(m => JSON.stringify(m)).join(' ').slice(0, 700)}` }
  }
  const stop = performance.now() + 2500; let seed = 7; const dice = n => (seed = seed * 16807 % 2147483647) % n;
  for (let game = 0; game < 6 && performance.now() < stop; game++) {
    let x = s;
    for (let ply = 0; ply < 60 && performance.now() < stop; ply++) {
      const r = result(x); if (r !== null && r !== undefined) { if (![1, 0, -1].includes(r)) return 'result gave ' + short(r) + '; it must be null, 1, 0 or -1'; break }
      const l = moves(x); if (!l.length) return 'no move is left and result(state) still says that the game goes on, after ' + ply + ' moves: ' + short(x.board);
      x = play(x, l[dice(l.length)]);
      if (!Number.isFinite(score(x))) return 'score is not a number after ' + ply + ' moves';
    }
  }
  return '';
}"""


def quoted(rules: str, line: int) -> str:
    lines = rules.splitlines()
    if not 1 <= line <= len(lines):
        return ""
    return f" at line {line}: {lines[line - 1].strip()[:200]}"


async def written_wrong(thinker: Page, rules: str) -> str:
    session = await thinker.context.new_cdp_session(thinker)
    try:
        await session.send("Runtime.enable")
        told = await session.send("Runtime.compileScript", {"expression": rules, "sourceURL": "", "persistScript": False})
    finally:
        await session.detach()
    wrong = told.get("exceptionDetails")
    if not wrong:
        return ""
    said = str(wrong.get("exception", {}).get("description") or wrong.get("text")).splitlines()[0]
    return said + quoted(rules, int(wrong.get("lineNumber", -1)) + 1)


LEARNED_JS = """() => { const m = window.__memory || {}; let now = null; try { now = m.last ? m.last.before.board : null } catch (e) {} return { facts: m.facts || [], stuck: m.stuck || '', board: now ? JSON.stringify(now) : '', turns: m.turns || 0 } }"""

FACTS_JS = r"""facts => {
  const text = v => JSON.stringify(v), line = b => text(b).slice(0, 420);
  for (const f of facts) {
    const s = read(f.page); if (!s) return 'read(page) gives null on a position met during the game';
    const m = moves(s).find(m => text(gestures(m, f.page, s)) === text(f.clicks));
    if (f.kind === 'refused' && m) return `on the position ${line(s.board)} your moves(state) holds ${text(m)}, but the page refused it: this move is not legal there. Is the own side left in check, is the way blocked, is a line or a direction wrong?`;
    if (f.kind === 'unknown' && m) {
      const t = play(s, m), after = read(f.after);
      if (after && !(result(t) === null && moves(t).some(r => text(play(t, r).board) === text(after.board)))) return `after ${text(m)} on the position ${line(s.board)}, the other side really moved and the page became ${line(after.board)}. Your rules do not find this move, or play writes the board otherwise`;
    }
  }
  return '';
}"""

_TOP = re.compile(r"^(?:const|let|var|function|async function)\s+([\w$]+)", re.M)
NEEDED = frozenset({"read", "moves", "result", "play", "score", "gestures"})


def _pieces(code: str) -> tuple[str, list[tuple[str, str]]]:
    starts = list(_TOP.finditer(code))
    ends = [m.start() for m in starts[1:]] + [len(code)]
    return code[: starts[0].start()] if starts else code, [(m[1], code[m.start() : end].rstrip()) for m, end in zip(starts, ends)]


def merged(old: str, new: str) -> str:
    _, given = _pieces(new)
    names = {name for name, _ in given}
    if NEEDED <= names or not given:
        return new if NEEDED <= names else old
    head, kept = _pieces(old)
    fresh = dict(given)
    known = {name for name, _ in kept}
    lines = [text for name, text in given if name not in known] + [fresh.pop(name, text) for name, text in kept]
    return "\n".join([head.rstrip(), *lines]).strip()


async def learned(thinker: Page) -> dict[str, Any]:
    try:
        return dict(await asyncio.wait_for(thinker.evaluate(LEARNED_JS), 4))
    except (asyncio.TimeoutError, PlaywrightError):
        return {"facts": [], "stuck": "", "turns": 0}


async def examined(thinker: Page, rules: str, seen: dict[str, Any], facts: Optional[list[dict[str, Any]]] = None) -> Optional[str]:
    rules = rules.strip()
    try:
        wrong = await written_wrong(thinker, rules)
        if wrong:
            return wrong[:400]
        await teach(thinker, f"{rules}\n{SEARCH_JS}\n{SHARE_JS}")
        fault = str(await asyncio.wait_for(thinker.evaluate(CHECK_JS, seen), CHECKING))
        if not fault and facts:
            fault = str(await asyncio.wait_for(thinker.evaluate(FACTS_JS, facts), CHECKING))
        return fault or None
    except asyncio.TimeoutError:
        return "the check did not end: something loops for ever or is far too slow"
    except (PlaywrightError, ValueError) as exc:
        said, place = (str(exc).splitlines() or ["it fails"])[0].removeprefix("Page.evaluate: "), re.search(r"<anonymous>:(\d+):\d+", str(exc))
        return (said + (quoted(rules, int(place[1])) if place else ""))[:400]
