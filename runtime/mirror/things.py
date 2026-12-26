from __future__ import annotations

import asyncio
import io
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Optional

from PIL import Image, ImageChops, ImageFilter, ImageStat
from playwright.async_api import Error as PlaywrightError, Frame as WebFrame, JSHandle, Page

_COMMON_JS = r"""
  const CONTROL = 'button,a[href],input,textarea,select,summary,label,iframe,canvas,video,li,tr,article,[role=button],[role=link],[role=menuitem],[role=menuitemcheckbox],[role=option],[role=tab],[role=checkbox],[role=radio],[role=switch],[role=row],[role=listitem],[role=textbox],[role=combobox],[role=slider],[role=columnheader],[role=spinbutton],[role=treeitem],[contenteditable=""],[contenteditable=true],[onclick],th,audio,[draggable=true],[tabindex="0"],[title]:not(abbr):not(svg *)';
  const ROW = 'li,tr,article,[role=row],[role=listitem],[role=option],[role=article]';
  const squash = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const up = (e) => e.parentElement || (e.getRootNode && e.getRootNode().host) || null;
  const near = (e, what) => { for (let n = e; n; n = up(n)) if (n.matches && n.matches(what)) return n; return null; };
  const within = (inner, outer) => { for (let n = inner; n; n = up(n)) if (n === outer) return true; return false; };
  const deep = (x, y) => {
    let e = document.elementFromPoint(x, y);
    while (e && e.shadowRoot) { const i = e.shadowRoot.elementFromPoint(x, y); if (!i || i === e) break; e = i; }
    return e;
  };
  const editable = (e) => e.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.tagName);
  const hidden = (e) => /password/i.test([e.type, e.getAttribute('type'), e.autocomplete, e.name, e.id].join(' '))
    || /one-time-code|cc-/i.test(e.getAttribute('autocomplete') || '');
  const INLINE = new Set(['A', 'B', 'I', 'U', 'EM', 'STRONG', 'SPAN', 'SMALL', 'SUP', 'SUB', 'MARK', 'CODE', 'TIME', 'FONT', 'BDI', 'ABBR', 'LABEL']);
  const line = (e) => {
    const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    let out = '', block = null, seen = 0;
    for (let n = walk.nextNode(); n && seen < 60 && out.length < 80; n = walk.nextNode()) {
      seen++;
      const text = n.nodeValue.replace(/\s+/g, ' '), home = n.parentElement;
      if (!text.trim() || !home || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(home.tagName)) { if (out && text) out += ' '; continue; }
      if (home.checkVisibility && !home.checkVisibility()) continue;
      let b = home;
      while (b !== e && INLINE.has(b.tagName) && b.parentElement) b = b.parentElement;
      if (block && b !== block) break;
      block = b;
      out += text;
    }
    return squash(out);
  };
  const aside = (e) => {
    if (['checkbox', 'radio'].includes((e.type || '').toLowerCase())) {
      const row = near(up(e) || e, ROW);
      if (row) return line(row);
      for (let n = e.nextSibling; n; n = n.nextSibling) {
        if (n.nodeType === 1 && editable(n)) break;
        const text = squash(n.nodeType === 3 ? n.nodeValue : n.textContent);
        if (text) return text.slice(0, 60);
      }
      return '';
    }
    for (let n = e, far = 0; n && far < 4 && n !== document.body; n = n.parentElement, far++)
      for (let b = n.previousSibling; b; b = b.previousSibling) {
        const text = squash(b.nodeType === 3 ? b.nodeValue : b.nodeType === 1 && !editable(b) ? b.textContent : '');
        if (text) return text.slice(-60);
      }
    return '';
  };
  const toned = (e) => {
    const b = e.getBoundingClientRect ? e.getBoundingClientRect() : null;
    if (!b || b.width < 6 || b.height < 6 || b.width > 90 || b.height > 90 || editable(e) || e.querySelector && e.querySelector('svg,img')) return '';
    let c = (e.dataset && e.dataset.color) || getComputedStyle(e).backgroundColor;
    const k = e.tagName === 'CANVAS' ? e : e.querySelector && e.querySelector('canvas');
    if (k) try {
      const p = k.getContext('2d').getImageData(0, 0, k.width, k.height).data, at = (u, v) => { const i = 4 * (Math.floor(k.height * v) * k.width + Math.floor(k.width * u)); return [p[i], p[i + 1], p[i + 2], p[i + 3]] };
      const mid = at(0.5, 0.5), dots = [];
      for (let u = 0.3; u < 0.72; u += 0.05) for (let v = 0.3; v < 0.72; v += 0.05) dots.push(at(u, v));
      if (dots.filter((d) => Math.abs(d[0] - mid[0]) + Math.abs(d[1] - mid[1]) + Math.abs(d[2] - mid[2]) > 90).length > dots.length * 0.2) return 'pattern of several colours';
      if (mid[3]) c = `rgb(${mid[0]},${mid[1]},${mid[2]})`;
    } catch (_) { }
    const h = /^#([0-9a-f]{6})$/i.exec(c), m = h ? [0, 2, 4].map((i) => parseInt(h[1].slice(i, i + 2), 16)) : (c.match(/[\d.]+/g) || []).map(Number);
    if (m.length < 3 || m.length > 3 && m[3] < 0.5) return '';
    const [r, g, u] = m, top = Math.max(r, g, u), low = Math.min(r, g, u), l = (top + low) / 510, d = top - low;
    let name;
    if (d < 24) name = l < 0.12 ? 'black' : l > 0.94 ? 'white' : l > 0.65 ? 'light grey' : 'grey';
    else {
      const t = top === r ? ((g - u) / d + 6) % 6 : top === g ? (u - r) / d + 2 : (r - g) / d + 4, q = t * 60;
      const base = q < 14 || q >= 346 ? 'red' : q < 42 ? (l < 0.38 ? 'brown' : 'orange') : q < 70 ? 'yellow' : q < 165 ? 'green' : q < 200 ? 'cyan' : q < 255 ? 'blue' : q < 290 ? 'purple' : 'pink';
      name = (l < 0.22 && base !== 'brown' ? 'dark ' : l > 0.72 ? 'light ' : '') + base;
    }
    return 'colour ' + name + ' #' + [r, g, u].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');
  };
  const title = (e) => {
    const said = squash(e.getAttribute('aria-label'));
    if (said) return said.slice(0, 80);
    if (editable(e)) {
      const by = (e.getAttribute('aria-labelledby') || '').split(' ').map((i) => i && document.getElementById(i)).filter(Boolean).map((n) => n.textContent).join(' ');
      const label = e.labels && e.labels.length ? e.labels[0].innerText : '';
      const kind = (e.type || '').toLowerCase();
      if (['submit', 'button', 'reset'].includes(kind)) return squash(e.value).slice(0, 80);
      return squash(by || label || e.getAttribute('placeholder') || e.getAttribute('data-placeholder') || e.title || e.name || aside(e)).slice(0, 80);
    }
    if (drops(e)) return squash(e.id || String(e.className || '') || aside(e)).slice(0, 60);
    const first = line(e);
    if (first) return first.slice(0, 80);
    const icon = e.querySelector ? e.querySelector('[data-icon],[aria-label],title,img[alt]') : null;
    return squash(e.title || e.alt || (icon && (icon.getAttribute('aria-label') || icon.getAttribute('data-icon') || icon.getAttribute('alt') || icon.textContent)) || '').slice(0, 80) || toned(e);
  };
  const table = (e) => {
    const t = near(e, 'table,[role=grid],[role=table]');
    if (!t) return '';
    const all = [...document.querySelectorAll('table,[role=grid],[role=table]')].filter((x) => x.getClientRects().length);
    if (all.length < 2) return '';
    const said = squash(t.caption ? t.caption.innerText : t.getAttribute('aria-label'));
    return said ? said.slice(0, 40) : 'table ' + (all.indexOf(t) + 1);
  };
  const place = (e, own) => { if (['TH'].includes(e.tagName) || e.getAttribute('role') === 'columnheader') return table(e); const r = near(up(e) || e, ROW); const t = r && r !== e ? title(r) : ''; return t === (own === undefined ? title(e) : own) ? '' : t; };
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };
  const lifted = () => !!document.querySelector('[draggable=true]');
  const drops = (e) => !!(e.ondrop || e.getAttribute('ondrop') || e.getAttribute('dropzone')) || lifted() && e.getAttribute('draggable') !== 'true' && !e.matches(CONTROL) && /(^|[-_\s])(drop\w*|zones?|panier|basket|cart|target|depot|receiver|slot)(?![a-z])/i.test(e.id + ' ' + (typeof e.className === 'string' ? e.className : ''));
  const role = (e) => {
    const said = e.getAttribute('role');
    if (said) return said;
    if (drops(e)) return 'zone';
    const tag = e.tagName.toLowerCase(), kind = (e.type || '').toLowerCase();
    if (tag === 'a') return 'link';
    if (tag === 'input' && kind === 'range') return 'slider';
    if (tag === 'input') return ['checkbox', 'radio'].includes(kind) ? kind : ['submit', 'button', 'reset', 'image'].includes(kind) ? 'button' : 'field';
    if (tag === 'textarea' || e.isContentEditable) return 'field';
    return { button: 'button', select: 'list', li: 'row', tr: 'row', article: 'row', summary: 'button', iframe: 'frame', canvas: 'drawing', video: 'video', audio: 'sound', th: 'column' }[tag] || 'item';
  };
  const state = (e) => {
    const out = [];
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') out.push('disabled');
    if (e.checked === true || e.getAttribute('aria-checked') === 'true') out.push('checked');
    for (const k of ['expanded', 'selected', 'pressed']) if (e.getAttribute('aria-' + k) === 'true') out.push(k);
    if (editable(e) && !['checkbox', 'radio', 'submit', 'button', 'reset', 'file'].includes((e.type || '').toLowerCase())) {
      const v = hidden(e) ? (e.value ? '(hidden)' : '') : squash('value' in e ? e.value : e.innerText);
      out.push('= "' + (e.tagName === 'SELECT' ? squash(e.selectedOptions[0] && e.selectedOptions[0].label) : v).slice(0, 60) + '"');
      if (e.tagName === 'SELECT') out.push('choices: ' + [...e.options].slice(0, 14).map((o) => squash(o.label)).join(' | ').slice(0, 260) + (e.options.length > 14 ? ' | …' : ''));
    }
    if (e.draggable && e.getAttribute('draggable') === 'true') out.push('can be dragged');
    if (drops(e)) out.push('things can be dropped here' + (line(e) ? ', it holds: ' + squash(e.innerText).slice(0, 80) : ''));
    if (e.type === 'range') out.push('from ' + (e.min || 0) + ' to ' + (e.max || 100) + ', type the number you want in it');
    if (e.tagName === 'VIDEO' || e.tagName === 'AUDIO') out.push((e.paused ? 'paused' : 'playing') + ' at ' + Math.round(e.currentTime) + ' s of ' + Math.round(e.duration || 0) + ' s' + (e.tagName === 'VIDEO' ? ', handle it with the tool video: find, scan, seek, play, pause' : ''));
    if (e.tagName === 'CANVAS') { const b = box(e); out.push(e.width + '×' + e.height + ' px, from ' + Math.round(b[0] / innerWidth * 1000) + ',' + Math.round(b[1] / innerHeight * 1000) + ' to ' + Math.round((b[0] + b[2]) / innerWidth * 1000) + ',' + Math.round((b[1] + b[3]) / innerHeight * 1000) + ' of the screen' + (b[2] > 160 && b[3] > 100 ? '; a place on it is given with this target and x, y or points from 0 to 1000 counted on this surface alone' : '')); }
    return out.join(' ');
  };
"""

RECORD_JS = "() => {" + _COMMON_JS + r"""
  const W = innerWidth, H = innerHeight, STEP = 64, whole = W * H;
  const things = [], index = new Map();
  const visible = (b) => b[2] >= 3 && b[3] >= 3 && b[0] + b[2] > 0 && b[1] + b[3] > 0 && b[0] < W && b[1] < H;
  const add = (u, b, control, points) => {
    if (index.has(u)) return;
    const own = control || b[2] * b[3] < whole * 0.35 ? title(u) : '';
    index.set(u, things.length);
    things.push({ node: u, tag: u.tagName, box: b, title: own, place: own ? place(u, own) : '', control, points });
  };
  const probe = (e, b) => {
    const cut = [Math.max(b[0], 0), Math.max(b[1], 0), Math.min(b[0] + b[2], W), Math.min(b[1] + b[3], H)];
    const at = (u, v) => [cut[0] + (cut[2] - cut[0]) * u, cut[1] + (cut[3] - cut[1]) * v];
    const free = ([x, y]) => { const top = deep(Math.min(x, W - 1), Math.min(y, H - 1)); return !!top && (within(top, e) || (e.tagName === 'LABEL' && e.control === top)); };
    if (free(at(0.5, 0.5)) && (b[2] * b[3] < 12000 || free(at(0.12, 0.2)) && free(at(0.88, 0.8)))) return null;
    const points = [];
    for (const v of [0.12, 0.5, 0.88]) for (const u of [0.08, 0.36, 0.64, 0.92]) { const q = at(u, v); points.push([q[0], q[1], free(q)]); }
    return points.some((q) => q[2]) ? points : undefined;
  };
  let left = 420;
  const roots = [document];
  for (let i = 0; i < roots.length && i < 200; i++) for (const e of roots[i].querySelectorAll('*')) if (e.shadowRoot) roots.push(e.shadowRoot);
  for (const root of roots) for (const e of root.querySelectorAll(CONTROL)) {
    const b = box(e);
    if (!visible(b) || left-- <= 0) continue;
    const points = probe(e, b);
    if (points !== undefined) add(e, b, true, points);
  }
  for (const root of roots) for (const e of root.querySelectorAll('[data-color],[class*=color],[class*=colour],[class*=Color],[class*=swatch],[class*=Swatch],[class*=palette]')) {
    if (index.has(e) || !e.parentElement || [...e.parentElement.children].filter((n) => n.className === e.className).length < 4 || left < 60) continue;
    const b = box(e);
    if (!visible(b) || b[2] > 60 || b[3] > 60 || b[2] < 8 || !toned(e)) continue;
    left--;
    const points = probe(e, b);
    if (points !== undefined) add(e, b, true, points);
  }
  for (const root of roots) for (const e of root.querySelectorAll('div,section,ul,ol,main,td,aside,form,p')) {
    if (index.has(e) || !drops(e)) continue;
    const b = box(e);
    if (!visible(b) || b[2] * b[3] > whole * 0.6 || left-- <= 0) continue;
    add(e, b, true, probe(e, b) || null);
  }
  const solid = things.filter((t) => t.points === null && !['LI', 'TR', 'ARTICLE'].includes(t.tag)).map((t) => t.box);
  const pointer = (e) => {
    let best = null;
    for (let n = e; n && n.nodeType === 1 && n !== document.body && n !== document.documentElement; n = up(n)) {
      if (getComputedStyle(n).cursor !== 'pointer') break;
      const b = box(n);
      if (b[2] * b[3] > whole * 0.35) break;
      best = n;
    }
    return best;
  };
  for (let y = STEP / 2; y < H; y += STEP) for (let x = STEP / 2; x < W; x += STEP) {
    if (solid.some((b) => x >= b[0] && x < b[0] + b[2] && y >= b[1] && y < b[1] + b[3])) continue;
    const e = deep(x, y);
    if (!e || index.has(e)) continue;
    const control = near(e, CONTROL), unit = control || pointer(e);
    if (unit && !index.has(unit)) {
      add(unit, box(unit), true, null);
      if (!control && up(unit)) for (const n of up(unit).children) {
        const b = box(n);
        if (n !== unit && n.tagName === unit.tagName && n.className === unit.className && visible(b) && left-- > 0) {
          const points = probe(n, b);
          if (points !== undefined) add(n, b, true, points);
        }
      }
    }
    if (!unit) add(e, box(e), false, null);
  }
  const kin = (t) => [t.tag, t.title, t.place].join('\u0001'), twins = new Map();
  for (const t of things) { t.turn = twins.get(kin(t)) || 0; twins.set(kin(t), t.turn + 1); }
  for (const t of things) t.twins = twins.get(kin(t));
  return { things, W, H };
}"""

HOME_JS = "() => performance.timeOrigin + ' ' + location.href.split('#')[0]"

SAME_JS = r"""(m, old) => {
  const loose = (s) => s.toLowerCase().replace(/\d+/g, '#');
  const kin = (t) => [t.tag, t.title, t.place].join('\u0001');
  const byNode = new Map(old.things.map((t, i) => [t.node, i])), byKin = new Map(old.things.map((t, i) => [kin(t) + '\u0001' + t.turn, i]));
  const kept = m.things.map((t) => { const i = byNode.get(t.node); return i !== undefined && loose(old.things[i].title) === loose(t.title) ? i : -1; });
  const taken = new Set(kept);
  m.names = old.names || new WeakMap();
  m.owners = old.owners || new Map();
  return kept.map((i, n) => {
    const t = m.things[n], was = byNode.get(t.node);
    const row = [i, '', was === undefined || i >= 0 ? -1 : was];
    if (i >= 0) return row;
    const said = (m.names.get(t.node) || {})[t.title];
    if (said) { row[1] = said; return row; }
    if (!t.title) return row;
    const j = byKin.get(kin(t) + '\u0001' + t.turn);
    if (j === undefined || taken.has(j) || old.things[j].twins !== t.twins || old.things[j].node.isConnected) return row;
    taken.add(j);
    row[0] = j;
    return row;
  });
}"""

NAME_JS = """(m, pairs) => {
  m.names = m.names || new WeakMap();
  m.owners = m.owners || new Map();
  for (const [i, ref] of pairs) {
    const t = m.things[i];
    const said = m.names.get(t.node) || {};
    said[t.title] = ref;
    m.names.set(t.node, said);
    m.owners.set(ref, new WeakRef(t.node));
  }
}"""

ALIVE_JS = """(m, refs) => refs.filter((ref) => { const kept = m.owners && m.owners.get(ref), node = kept && kept.deref(); return !!node && node.isConnected; })"""

LIST_JS = "(m) => {" + _COMMON_JS + r"""
  const out = [];
  const pressed = new Set(m.things.filter((t) => ['A', 'BUTTON'].includes(t.tag)).map((t) => t.title));
  const bare = (t) => (!t.title || t.title.startsWith('colour ') && t.twins >= 4) && t.control && t.node.isConnected && t.box[2] >= 18 && t.box[3] >= 18 && ['button', 'gridcell', 'cell', 'square'].includes(role(t.node));
  const cells = m.things.filter(bare), like = new Map();
  for (const t of m.things) if (t.control && cells.some((c) => c.tag === t.tag && c.node.parentElement && t.node.parentElement && (c.node.parentElement === t.node.parentElement || c.node.parentElement.parentElement === t.node.parentElement.parentElement))) like.set(t, 1);
  const steps = (k) => { const out = []; for (const v of [...like.keys()].map((t) => t.box[k] + t.box[k + 2] / 2).sort((a, b) => a - b)) if (!out.length || v - out[out.length - 1] > 8) out.push(v); return out; };
  const across = steps(0), down = steps(1), at = (list, v) => list.findIndex((o) => Math.abs(o - v) <= 8) + 1;
  m.things.forEach((t, i) => {
    if (!t.control || !t.node.isConnected) return;
    const [x, y, w, h] = t.box;
    if (w * h > m.W * m.H * 0.6 && t.tag !== 'CANVAS') return;
    const kind = role(t.node);
    if (kind === 'row' && pressed.has(t.title)) return;
    if (bare(t)) {
      const spot = cells.length > 1 ? ` empty, row ${at(down, y + h / 2)} column ${at(across, x + w / 2)}` : ' empty';
      out.push([i, kind, t.title, t.place, (spot + ' ' + state(t.node)).trim(), Math.round(x + w / 2), Math.round(y + h / 2)]);
      return;
    }
    if (!t.title && !['field', 'list', 'drawing', 'frame', 'checkbox', 'radio', 'video', 'sound'].includes(kind)) return;
    out.push([i, kind, t.title, t.place, state(t.node), Math.round(x + w / 2), Math.round(y + h / 2)]);
  });
  return out.slice(0, 400);
}"""

FIND_JS = "(m, [x, y, wanted]) => {" + _COMMON_JS + r"""
  let t = null, rx = 0.5, ry = 0.5;
  if (wanted >= 0) t = m.things[wanted] || null;
  else {
    let size = Infinity;
    for (const o of m.things) {
      const b = o.box, area = b[2] * b[3];
      if (x < b[0] || y < b[1] || x >= b[0] + b[2] || y >= b[1] + b[3] || area >= size) continue;
      if (o.points) {
        const q = o.points.reduce((n, c) => Math.hypot(c[0] - x, c[1] - y) < Math.hypot(n[0] - x, n[1] - y) ? c : n);
        if (!q[2]) continue;
      }
      size = area;
      t = o;
    }
    if (t) { rx = (x - t.box[0]) / Math.max(t.box[2], 1); ry = (y - t.box[1]) / Math.max(t.box[3], 1); }
  }
  if (!t) return { status: 'unknown', x, y, title: '' };
  const said = { title: t.title, place: t.place, frame: t.tag === 'IFRAME' };
  const area = t.box[2] * t.box[3];
  const vague = wanted < 0 && !t.control && (area > m.W * m.H * 0.35 || (!t.title && ['HTML', 'BODY'].includes(t.tag)));
  if (vague) {
    const now = deep(x, y);
    if (now && t.node.isConnected && !within(now, t.node)) return { ...said, status: 'covered', by: title(now) };
    return { ...said, status: 'free', x, y };
  }
  const loose = (s) => s.toLowerCase().replace(/\d+/g, '#');
  const same = (n) => loose(title(n)) === loose(t.title) && loose(place(n)) === loose(t.place);
  const shown = (n) => { const b = n.getBoundingClientRect(); return b.width > 2 && b.height > 2; };
  let node = t.node, status = 'same';
  if (!node.isConnected || !shown(node) || !same(node)) {
    const changed = node.isConnected && shown(node) ? title(node) : null;
    const root = node.isConnected ? node.getRootNode() : document;
    const twins = [...root.querySelectorAll(t.tag)].filter((n) => shown(n) && same(n));
    const exact = twins.length > 1 ? twins.filter((n) => title(n) === t.title && place(n) === t.place) : [];
    const other = exact.length === 1 ? exact[0] : twins.length === 1 ? twins[0] : twins.length === t.twins ? twins[t.turn] : null;
    if (!other || !t.title) {
      if (changed !== null && !t.title && !title(node)) { status = 'same'; }
      else return { ...said, status: changed === null ? 'gone' : 'changed', now: changed || '', many: twins.length };
    } else { node = other; status = 'found'; }
  }
  const sheet = (n) => ['canvas', 'svg'].includes(n.tagName.toLowerCase());
  const layered = (top) => sheet(node) && sheet(top) && !within(node, top) && (() => { const a = box(node), c = box(top); return c[2] * c[3] > a[2] * a[3] * 0.8; })();
  const b = box(node);
  const resized = Math.abs(b[2] - t.box[2]) > t.box[2] * 0.3 || Math.abs(b[3] - t.box[3]) > t.box[3] * 0.3;
  const tries = [[resized ? 0.5 : rx, resized ? 0.5 : ry], [0.5, 0.5], [0.2, 0.5], [0.8, 0.5], [0.5, 0.2], [0.5, 0.8]];
  const open = () => {
    const [x0, y0, x1, y1] = [Math.max(b[0], 0), Math.max(b[1], 0), Math.min(b[0] + b[2], innerWidth - 1), Math.min(b[1] + b[3], innerHeight - 1)];
    const edge = [x0, y0, x1, y1], along = (side, k) => side % 2 ? edge[0] + (edge[2] - edge[0]) * k : edge[1] + (edge[3] - edge[1]) * k;
    const taken = (px, py) => { const top = deep(px, py); return !!top && !within(top, node) && !within(node, top) && !sheet(top); };
    const line = (side, at) => { for (let k = 0.15; k <= 0.86; k += 0.05) if (side % 2 ? taken(along(side, k), at) : taken(at, along(side, k))) return true; return false; };
    for (const side of [0, 2, 1, 3]) {
      const step = side < 2 ? 8 : -8, most = (side % 2 ? y1 - y0 : x1 - x0) * 0.3;
      let last = 0;
      for (let away = 2; away < most; away += 8) if (line(side, edge[side] + Math.sign(step) * away)) last = away + 12;
      edge[side] += Math.sign(step) * last;
    }
    return edge;
  };
  let seen = false, by = '';
  for (const [u, v] of tries) {
    const px = b[0] + b[2] * u, py = b[1] + b[3] * v;
    if (px < 0 || py < 0 || px >= innerWidth || py >= innerHeight) continue;
    seen = true;
    const top = deep(px, py);
    if (top && (within(top, node) || (node.tagName === 'LABEL' && node.control === top) || layered(top))) {
      if (status === 'same' && Math.hypot(px - x, py - y) > 3 && wanted < 0) status = 'moved';
      return { ...said, status, x: px, y: py, now: title(node), left: b[0], top: b[1], shown: [Math.max(b[0], 0), Math.max(b[1], 0), Math.min(b[0] + b[2], innerWidth - 1), Math.min(b[1] + b[3], innerHeight - 1)], surface: sheet(node), free: sheet(node) ? open() : null, exact: title(node) === t.title && place(node) === t.place };
    }
    by = by || (top ? title(top) || title(near(top, CONTROL) || top) : '');
  }
  return { ...said, status: seen ? 'covered' : 'outside', by };
}"""


@dataclass(frozen=True)
class Thing:
    ref: str
    role: str
    title: str
    place: str
    state: str
    x: float
    y: float

    @property
    def identity(self) -> tuple[str, str, str]:
        return (self.role, self.title, self.place)

    def line(self) -> str:
        where = f" in « {self.place} »" if self.place else ""
        return f"{self.ref} {self.role} « {self.title} »{where} {self.state}".rstrip()


@dataclass(frozen=True)
class Found:
    status: str
    x: float = 0.0
    y: float = 0.0
    title: str = ""
    place: str = ""
    now: str = ""
    by: str = ""
    exact: bool = True
    shown: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0)
    surface: bool = False
    free: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0)

    def at(self, share: Any) -> tuple[float, float]:
        left, top, right, bottom = self.shown
        across, down = (min(max(float(v), 0.0), 1000.0) / 1000.0 for v in share[:2])
        return left + (right - left) * across, top + (bottom - top) * down

    @property
    def usable(self) -> bool:
        return self.status in ("same", "moved", "found", "free")

    def problem(self) -> str:
        name = f"« {self.title} »" if self.title else "what you aimed at"
        if self.status == "gone":
            return f"{name} is no longer on the page. Nothing was clicked. Look again."
        if self.status == "changed":
            return f"{name} is now « {self.now} ». Nothing was clicked. Look again."
        if self.status == "covered":
            return f"{name} is covered by « {self.by or 'another element'} ». Nothing was clicked. Look again."
        return f"{name} left the visible part of the page. Nothing was clicked. Scroll to it."


@dataclass
class Sighting:
    url: str = ""
    picture: bytes = b""
    maps: dict[WebFrame, JSHandle] = field(default_factory=dict)
    things: list[Thing] = field(default_factory=list)
    refs: dict[str, tuple[WebFrame, int]] = field(default_factory=dict)
    count: int = 0
    homes: dict[WebFrame, str] = field(default_factory=dict)
    memory: dict[tuple[WebFrame, str, str, str], list[str]] = field(default_factory=dict)
    turned: dict[str, str] = field(default_factory=dict)

    async def forget(self) -> None:
        maps, self.maps = self.maps, {}
        for handle in maps.values():
            try:
                await handle.dispose()
            except PlaywrightError:
                continue


async def _origin(frame: WebFrame) -> tuple[float, float]:
    x = y = 0.0
    while frame.parent_frame is not None:
        owner = await frame.frame_element()
        corner = await owner.evaluate("(e) => { const r = e.getBoundingClientRect(); return [r.left + e.clientLeft, r.top + e.clientTop]; }")
        x, y, frame = x + corner[0], y + corner[1], frame.parent_frame
    return x, y


async def _kept(handle: JSHandle, old: Optional[JSHandle]) -> list[list[Any]]:
    if old is None:
        return []
    try:
        return list(await asyncio.wait_for(handle.evaluate(SAME_JS, old), timeout=1.0))
    except (PlaywrightError, asyncio.TimeoutError):
        return []


async def record(page: Page, last: Optional[Sighting] = None) -> Sighting:
    last = last or Sighting()
    sighting = Sighting(url=page.url, count=last.count)
    known = {place: ref for ref, place in last.refs.items()}

    async def one(frame: WebFrame) -> tuple[WebFrame, Optional[JSHandle], list[Any], list[list[Any]], str, tuple[float, float]]:
        try:
            handle = await asyncio.wait_for(frame.evaluate_handle(RECORD_JS), timeout=1.5)
            rows, home = await handle.evaluate(LIST_JS), str(await handle.evaluate(HOME_JS))
            return frame, handle, rows, await _kept(handle, last.maps.get(frame)), home, await _origin(frame)
        except (PlaywrightError, asyncio.TimeoutError):
            return frame, None, [], [], "", (0.0, 0.0)

    for frame, handle, rows, kept, home, (left, top) in await asyncio.gather(*(one(f) for f in page.frames[:12])):
        if handle is None:
            continue
        sighting.maps[frame], sighting.homes[frame] = handle, home
        if home == last.homes.get(frame):
            sighting.memory.update({key: refs for key, refs in last.memory.items() if key[0] is frame})
        stay = {known[(frame, i)] for i, *_ in kept if (frame, i) in known} | {said for _, said, _ in kept if said}
        crowd = Counter((role, title, place) for _, role, title, place, *_ in rows)
        turns: Counter[tuple[str, str, str]] = Counter()
        asked = [ref for key, refs in sighting.memory.items() if key[0] is frame and key[1:] in crowd for ref in refs if ref not in stay]
        try:
            stay |= set(await handle.evaluate(ALIVE_JS, asked)) if asked else set()
        except PlaywrightError:
            stay |= set(asked)
        now: dict[tuple[WebFrame, str, str, str], list[str]] = {}
        for index, role, title, place, state, x, y in rows:
            if role == "frame":
                continue
            key, turn = (frame, role, title, place), turns[(role, title, place)]
            turns[(role, title, place)] += 1
            same, said, was = kept[index] if index < len(kept) else (-1, "", -1)
            ref = known.get((frame, same)) or said or None
            before = sighting.memory.get(key, [])
            if ref is None and title and len(before) == crowd[(role, title, place)] and before[turn] not in stay:
                ref = before[turn]
            if ref is None:
                sighting.count += 1
                ref = f"e{sighting.count}"
            now.setdefault(key, []).append(ref)
            if (frame, was) in known and known[(frame, was)] != ref:
                sighting.turned[known[(frame, was)]] = ref
            sighting.refs[ref] = (frame, index)
            sighting.things.append(Thing(ref, role, title, place, state, x + left, y + top))
        sighting.memory.update(now)
        try:
            await handle.evaluate(NAME_JS, [[index, ref] for ref, (place, index) in sighting.refs.items() if place is frame])
        except PlaywrightError:
            continue
    return sighting


async def _ask(handle: JSHandle, x: float, y: float, index: int) -> dict[str, Any]:
    return dict(await asyncio.wait_for(handle.evaluate(FIND_JS, [x, y, index]), timeout=1.5))


def _found(raw: dict[str, Any], dx: float = 0.0, dy: float = 0.0) -> Found:
    return Found(
        str(raw["status"]),
        float(raw.get("x") or 0.0) + dx,
        float(raw.get("y") or 0.0) + dy,
        str(raw.get("title") or ""),
        str(raw.get("place") or ""),
        str(raw.get("now") or ""),
        str(raw.get("by") or ""),
        bool(raw.get("exact", True)),
        tuple(float(v) + (dy if i % 2 else dx) for i, v in enumerate(raw.get("shown") or (0.0,) * 4)),
        bool(raw.get("surface")),
        tuple(float(v) + (dy if i % 2 else dx) for i, v in enumerate(raw.get("free") or raw.get("shown") or (0.0,) * 4)),
    )


async def find(sighting: Sighting, page: Page, x: float, y: float) -> Found:
    frame, left, top = page.main_frame, 0.0, 0.0
    for _ in range(5):
        handle = sighting.maps.get(frame)
        if handle is None:
            return Found("unknown", x + left, y + top)
        try:
            raw = await _ask(handle, x, y, -1)
        except (PlaywrightError, asyncio.TimeoutError):
            return Found("gone", title="the page you saw")
        if not raw.get("frame") or raw["status"] not in ("same", "moved", "found"):
            return _found(raw, left, top)
        inner = None
        for child in sighting.maps:
            if child.parent_frame is frame and not child.is_detached() and await _sits_at(child, raw):
                inner = child
        if inner is None:
            return _found(raw, left, top)
        owner = await inner.frame_element()
        rim = await owner.evaluate("(e) => [e.clientLeft, e.clientTop]")
        x, y = raw["x"] - raw["left"] - rim[0], raw["y"] - raw["top"] - rim[1]
        left, top, frame = left + raw["left"] + rim[0], top + raw["top"] + rim[1], inner
    return Found("unknown", x + left, y + top)


async def _sits_at(inner: WebFrame, raw: dict[str, Any]) -> bool:
    owner = await inner.frame_element()
    corner = await owner.evaluate("(e) => { const r = e.getBoundingClientRect(); return [r.left, r.top]; }")
    return bool(abs(corner[0] - raw["left"]) < 1.5 and abs(corner[1] - raw["top"]) < 1.5)


async def find_ref(sighting: Sighting, ref: str) -> Found:
    known = sighting.refs.get(ref)
    if known is None:
        return Found("gone", title=ref)
    frame, index = known
    try:
        raw = await _ask(sighting.maps[frame], 0.0, 0.0, index)
        left, top = await _origin(frame)
    except (PlaywrightError, asyncio.TimeoutError):
        return Found("gone", title=ref)
    return _found(raw, left, top)


def effect(before: Sighting, after: Sighting, limit: int = 8) -> str:
    if before.url != after.url:
        return f"The page is now {after.url[:160]}."
    here, there = {t.ref: t for t in before.things}, {t.ref: t for t in after.things}
    turned = [(here[a], there[b]) for a, b in after.turned.items() if a in here and b in there and (here[a].title or there[b].title)]
    moved = {t.ref for pair in turned for t in pair}
    old, new = Counter(t.identity for t in before.things if t.ref not in moved), Counter(t.identity for t in after.things if t.ref not in moved)
    lines = [f"new {b.role} « {b.title} » ({b.ref}) in the place of gone {a.role} « {a.title} » ({a.ref})" for a, b in turned]
    lines += [f"new {r} « {n} »" + (f" in « {p} »" if p else "") for (r, n, p) in (new - old) if n]
    lines += [f"gone {r} « {n} »" + (f" in « {p} »" if p else "") for (r, n, p) in (old - new) if n]
    was = {t.identity: t.state for t in before.things if old[t.identity] == 1}
    lines += [
        f"{t.role} « {t.title} »: {was[t.identity] or 'plain'} → {t.state or 'plain'}"
        for t in after.things
        if new[t.identity] == 1 and t.identity in was and was[t.identity] != t.state
    ]
    if not lines:
        return ""
    more = len(lines) - limit
    return "; ".join(lines[:limit]) + (f"; and {more} more" if more > 0 else "") + "."


def money_changed(found: Found) -> bool:
    return not found.exact and bool(re.search(r"\d", found.title + found.now))


def changed_dots(before: bytes, after: bytes, place: tuple[float, ...], tone: int = 34) -> int:
    area = tuple(int(v) for v in place)
    with Image.open(io.BytesIO(before)) as old, Image.open(io.BytesIO(after)) as new:
        bands = ImageChops.difference(old.convert("RGB").crop(area), new.convert("RGB").crop(area)).split()
    strongest = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2])
    return sum(strongest.histogram()[tone:])


def shows(picture: bytes, spot: tuple[float, float], tone: str, near: int = 40) -> bool:
    with Image.open(io.BytesIO(picture)) as image:
        dot = image.convert("RGB").getpixel((int(spot[0]), int(spot[1])))
    return sum(abs(a - int(tone[i : i + 2], 16)) for a, i in zip(dot, (1, 3, 5))) < near


def blank(picture: bytes, place: tuple[float, ...]) -> bool:
    area = tuple(int(v) for v in place)
    with Image.open(io.BytesIO(picture)) as image:
        sheet = image.convert("L").crop(area)
    paper = max(range(256), key=sheet.histogram().__getitem__)
    marks = sum(count for tone, count in enumerate(sheet.histogram()) if abs(tone - paper) > 40)
    return marks < sheet.width * sheet.height * 0.004


def followed(before: bytes, after: bytes, path: list[tuple[float, float]], tone: int = 34) -> float:
    with Image.open(io.BytesIO(before)) as old, Image.open(io.BytesIO(after)) as new:
        bands = ImageChops.difference(old.convert("RGB"), new.convert("RGB")).split()
    strongest = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2]).filter(ImageFilter.MaxFilter(5))
    dots = []
    for (x0, y0), (x1, y1) in zip(path, path[1:]):
        pieces = max(1, int(math.dist((x0, y0), (x1, y1)) / 8))
        dots += [strongest.getpixel((int(x0 + (x1 - x0) * k / pieces), int(y0 + (y1 - y0) * k / pieces))) >= tone for k in range(pieces)]
    return sum(dots) / max(len(dots), 1)


def looks_the_same(before: bytes, after: bytes, x: float, y: float, reach: int = 22, limit: float = 9.0) -> bool:
    if before == after:
        return True
    area = (int(x) - reach, int(y) - reach, int(x) + reach, int(y) + reach)
    with Image.open(io.BytesIO(before)) as old, Image.open(io.BytesIO(after)) as new:
        difference = ImageChops.difference(old.convert("L").crop(area), new.convert("L").crop(area))
    return float(ImageStat.Stat(difference).mean[0]) < limit
