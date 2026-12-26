from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import math
import mimetypes
import re
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import quote, unquote, urljoin, urlparse

from PIL import Image
from playwright.async_api import (
    BrowserContext,
    CDPSession,
    Dialog,
    Download,
    Error as PlaywrightError,
    FileChooser,
    Page,
    Playwright,
    Request,
    async_playwright,
)

from runtime.chromium.browser_launcher import find_chromium_executable
from runtime.mirror.dates import FIELD_JS, as_field
from runtime.mirror.things import Found, Sighting, find, find_ref, looks_the_same, record

VIEW_WIDTH = 1280
VIEW_HEIGHT = 800
NEW_PAGE_LIMIT_MS = 9000.0
QUIET_ARGS = (
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--mute-audio",
)
BACKGROUND_REQUESTS = frozenset({"eventsource", "websocket", "ping", "media"})
ALLOWED_SCHEMES = frozenset({"http", "https"})

_KEY_NAMES = {
    "return": "Enter",
    "enter": "Enter",
    "kp_enter": "Enter",
    "esc": "Escape",
    "escape": "Escape",
    "tab": "Tab",
    "space": "Space",
    "backspace": "Backspace",
    "delete": "Delete",
    "del": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "pageup": "PageUp",
    "page_up": "PageUp",
    "prior": "PageUp",
    "pagedown": "PageDown",
    "page_down": "PageDown",
    "next": "PageDown",
    "up": "ArrowUp",
    "down": "ArrowDown",
    "left": "ArrowLeft",
    "right": "ArrowRight",
    "arrowup": "ArrowUp",
    "arrowdown": "ArrowDown",
    "arrowleft": "ArrowLeft",
    "arrowright": "ArrowRight",
    "ctrl": "ControlOrMeta",
    "control": "ControlOrMeta",
    "cmd": "Meta",
    "command": "Meta",
    "super": "Meta",
    "meta": "Meta",
    "win": "Meta",
    "alt": "Alt",
    "option": "Alt",
    "shift": "Shift",
    "minus": "-",
    "plus": "+",
    "period": ".",
    "comma": ",",
    "slash": "/",
}

_DESCRIBE_JS = """
(el) => {
  const control = el.closest
    ? el.closest('button,a[href],input,textarea,select,summary,label,[role=button],[role=link],[role=menuitem],[role=option],[role=tab],[role=checkbox],[role=switch],[contenteditable=""],[contenteditable=true],[tabindex]')
    : null;
  const pick = (e) => {
    if (!e || e.nodeType !== 1) return null;
    const PRESSED = 'button,a[href],[role=button],[role=menuitem],[role=checkbox],[role=switch],input,select,textarea';
    const inner = e.querySelectorAll && !e.matches(PRESSED) ? [...e.querySelectorAll(PRESSED)] : [];
    let own = (e.innerText || e.textContent || '').replace(/\\s+/g, ' ').trim();
    for (const one of inner) { const said = (one.innerText || '').replace(/\\s+/g, ' ').trim(); if (said) own = own.replace(said, ' ').replace(/\\s+/g, ' ').trim(); }
    const labelled = (e.getAttribute('aria-labelledby') || '').split(' ')
      .map((i) => i && e.ownerDocument.getElementById(i)).filter(Boolean)
      .map((n) => (n.innerText || n.textContent || '').trim()).join(' ');
    const label = e.labels && e.labels.length ? e.labels[0].innerText.trim() : '';
    const icon = e.querySelectorAll ? [...e.querySelectorAll('[data-icon],[aria-label],title,img[alt]')].find((i) => !inner.some((one) => one.contains(i))) : null;
    const iconName = icon
      ? (icon.getAttribute('data-icon') || icon.getAttribute('aria-label') || icon.getAttribute('alt') || icon.textContent || '')
      : '';
    const form = e.closest ? e.closest('form') : null;
    const editable = e.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.tagName);
    const fieldNames = [e.getAttribute('aria-label'), labelled, label, e.getAttribute('placeholder'),
      e.getAttribute('data-placeholder'), e.getAttribute('title'), e.getAttribute('name')];
    const names = editable ? fieldNames : [...fieldNames, own.length <= 90 ? own : '', e.getAttribute('value'), iconName];
    return {
      tag: e.tagName.toLowerCase(),
      type: (e.getAttribute('type') || '').toLowerCase(),
      role: (e.getAttribute('role') || '').toLowerCase(),
      name: names.filter(Boolean).join(' | ').slice(0, 240),
      editable,
      multiline: e.isContentEditable || e.tagName === 'TEXTAREA',
      disabled: !!e.disabled || e.getAttribute('aria-disabled') === 'true' || !!(e.closest && e.closest('fieldset[disabled]')),
      password: e.tagName === 'INPUT' && (e.type || '').toLowerCase() === 'password',
      href: e.tagName === 'A' ? (e.href || '') : '',
      submits: (e.tagName === 'BUTTON' && (e.type || 'submit') === 'submit' && !!form)
        || (e.tagName === 'INPUT' && ['submit', 'image'].includes((e.type || '').toLowerCase())),
      search: !!(form && (form.getAttribute('role') === 'search' || form.querySelector('input[type=search],[role=searchbox]')))
        || (e.getAttribute('type') || '').toLowerCase() === 'search' || e.getAttribute('role') === 'searchbox',
      method: form ? (form.getAttribute('method') || 'get').toLowerCase() : '',
      formHasPassword: !!(form && form.querySelector('input[type=password]')),
      broad: !control && (['HTML', 'BODY', 'MAIN'].includes(e.tagName) || e.clientWidth * e.clientHeight > innerWidth * innerHeight * 0.35),
    };
  };
  return pick(control || el);
}
"""

_PROPOSED_JS = """
(typed) => {
  let f = document.activeElement;
  while (f && f.shadowRoot && f.shadowRoot.activeElement) f = f.shadowRoot.activeElement;
  if (!f || !['INPUT', 'TEXTAREA'].includes(f.tagName) && !f.isContentEditable) return { lines: [], waits: false };
  const plain = (s) => s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const want = plain(typed), b = f.getBoundingClientRect(), lines = [];
  const said = (k) => (f.getAttribute(k) || '').toLowerCase();
  const waits = said('autocomplete') === 'off' || said('role') === 'combobox' || !!said('aria-autocomplete') || !!said('aria-haspopup') || !!said('list') || !!said('aria-controls');
  const search = said('type') === 'search' || said('role') === 'searchbox' || !!f.closest('[role=search],form[role=search]') || ['q', 'query', 'search'].includes(said('name'));
  if (search || want.length < 2) return { lines: [], waits: false };
  const roots = [f.getRootNode()]; if (roots[0] !== document) roots.push(document);
  for (const root of roots) for (const e of root.querySelectorAll('li,div,a,button,span,option,[role=option],[role=menuitem]')) {
    if (e.contains(f) || f.contains(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 20 || r.height < 10 || r.height > 120 || r.top < b.bottom - 6 || r.top > b.bottom + 420 || r.left > b.right || r.right < b.left) continue;
    const text = (e.innerText || '').replace(/\\s+/g, ' ').trim();
    if (!text || text.length > 160 || !plain(text).includes(want)) continue;
    const pressable = getComputedStyle(e).cursor === 'pointer' || !!e.closest('[role=option],[role=listbox],[role=menuitem],li,a,button');
    if (!pressable || [...e.children].some((c) => plain(c.innerText || '') === plain(text))) continue;
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    let top = document.elementFromPoint(x, y); while (top && top.shadowRoot && top.shadowRoot.elementFromPoint(x, y) !== top && top.shadowRoot.elementFromPoint(x, y)) top = top.shadowRoot.elementFromPoint(x, y);
    if (!top || !(e.contains(top) || top.contains(e))) continue;
    if (!lines.some((l) => l.text === text)) lines.push({ text, x, y, exact: plain(text) === want });
  }
  return { lines: lines.slice(0, 12), waits };
}
"""

_CUES_JS = """
async () => {
  const film = [...document.querySelectorAll('video')].sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
  if (!film) return [];
  const track = [...film.textTracks].find((t) => ['subtitles', 'captions'].includes(t.kind));
  if (!track) return [];
  const was = track.mode;
  if (was === 'disabled') track.mode = 'hidden';
  for (let n = 0; n < 20 && !(track.cues && track.cues.length); n++) await new Promise((go) => setTimeout(go, 100));
  const rows = [...(track.cues || [])].map((c) => [c.startTime, String(c.text || '').replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ').trim()]).filter(([, t]) => t);
  track.mode = was;
  return rows;
}
"""

_SAID_JS = """
() => {
  const stamp = /^\\s*((?:\\d{1,2}:)?\\d{1,2}:\\d{2})\\s*(?:\\d+ (?:seconds?|secondes?|minutes?)[^\\n]*)?\\s*/, kinds = new Map();
  const seconds = (t) => t.split(':').reduce((n, x) => n * 60 + +x, 0);
  for (const e of document.querySelectorAll('div,li,p,button,tr,[role=button],[role=listitem],ytd-transcript-segment-renderer')) {
    const r = e.getBoundingClientRect();
    if (r.width < 60 || r.height < 8 || r.height > 170) continue;
    const text = (e.innerText || '').trim(), at = stamp.exec(text);
    if (!at) continue;
    const said = text.slice(at[0].length).replace(/\\s+/g, ' ').trim();
    if (said.length < 2 || said.length > 400 || /^\\d{1,2}:\\d{2}/.test(said)) continue;
    const kind = e.tagName + ' ' + (typeof e.className === 'string' ? e.className : ''), rows = kinds.get(kind) || new Map();
    rows.set(at[1] + said.slice(0, 40), [seconds(at[1]), said]);
    kinds.set(kind, rows);
  }
  const rising = (rows) => rows.every((r, i) => !i || r[0] >= rows[i - 1][0]);
  const best = [...kinds.values()].map((m) => [...m.values()]).filter((r) => r.length >= 6 && rising(r)).sort((a, b) => b.length - a.length)[0];
  return best || [];
}
"""

_WAY_JS = """
(wanted) => {
  const rule = new RegExp(wanted, 'i');
  const good = [...document.querySelectorAll('button,[role=button],a,label,summary,[role=tab],[role=menuitem],tp-yt-paper-button')].filter((e) => rule.test((e.innerText || '').trim() || e.getAttribute('aria-label') || ''));
  const shown = good.find((e) => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 8; });
  return shown || null;
}
"""

_POINT_JS = """
([x, y]) => {
  let e = document.elementFromPoint(x, y);
  while (e && e.shadowRoot) {
    const inner = e.shadowRoot.elementFromPoint(x, y);
    if (!inner || inner === e) break;
    e = inner;
  }
  return e;
}
"""

_ACTIVE_JS = """
() => {
  let e = document.activeElement;
  while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement;
  return e;
}
"""

_SLIDER_JS = """([x, y]) => {
  let e = x === null ? document.activeElement : document.elementFromPoint(x, y);
  while (e && e.shadowRoot) { const i = x === null ? e.shadowRoot.activeElement : e.shadowRoot.elementFromPoint(x, y); if (!i || i === e) break; e = i; }
  if (e && e.tagName === 'LABEL' && e.control) e = e.control;
  if (e && e.type !== 'range') e = e.closest('[role=slider]');
  if (!e) return null;
  e.focus();
  const at = (own, said, other) => { const v = parseFloat(own || e.getAttribute(said)); return isNaN(v) ? other : v; };
  return { now: at(e.value, 'aria-valuenow', 0), min: at(e.min, 'aria-valuemin', 0), max: at(e.max, 'aria-valuemax', 100), step: at(e.step, 'data-step', 1) || 1 };
}"""
_COVER_JS = """() => {
  const at = (x, y) => document.elementFromPoint(innerWidth * x, innerHeight * y), e = at(.5, .5);
  return e && e.tagName === 'IFRAME' && [[.15, .25], [.85, .25], [.15, .8], [.85, .8]].filter(([x, y]) => at(x, y) === e).length > 2 ? e : null;
}"""
_AD_NAMES = re.compile(r"\b(google_ads|aswift_|ad_iframe)", re.I)
_AD_HOSTS = re.compile(r"(^|\.)(googlesyndication\.com|doubleclick\.net|googleadservices\.com|adnxs\.com|amazon-adsystem\.com)$", re.I)
_CHECKS = re.compile(r"captcha|challenge|turnstile", re.I)
_CLOSE = re.compile(r"^\W*(close|fermer|cerrar|schlie(ß|ss)en|dismiss|skip|ignorer|passer|[x×✕])(\s+(close|fermer|ad|this ad|l'annonce|la publicité))*\W*$", re.I)

_READY_JS = """
() => [document.readyState, location.href === 'about:blank'
  || performance.getEntriesByName('first-contentful-paint').length > 0]
"""

_SECRET_RULE = """
  const secret = (e) => (e.type || '').toLowerCase() === 'password' || (e.getAttribute('type') || '').toLowerCase() === 'password'
    || /password|one-time-code|cc-|pin/i.test(e.getAttribute('autocomplete') || '')
    || /passw|passcode|mot ?de ?passe|cvv|cvc|otp|one.?time/i.test([e.name, e.id, e.getAttribute('aria-label'), e.placeholder].join(' '));
"""

_CODE_JS = r"""
(mark) => {
  const all = [], walk = (root) => { root.querySelectorAll('input').forEach((e) => all.push(e)); root.querySelectorAll('*').forEach((e) => e.shadowRoot && walk(e.shadowRoot)); };
  walk(document);
  const seen = (e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 4 && r.height > 4 && s.visibility !== 'hidden' && s.display !== 'none' && !e.disabled && !e.readOnly; };
  const said = (e) => [e.name, e.id, e.placeholder, e.getAttribute('aria-label'), ...[...(e.labels || [])].map((l) => l.innerText)].join(' ');
  const money = /paiement|payment|3-?d.?secure|virement|transfer|\bcard\b|carte bancaire|achat|purchase|montant|amount/i;
  const kind = (e) => ['text', 'tel', 'number', 'password', ''].includes((e.getAttribute('type') || '').toLowerCase());
  const open = all.filter((e) => seen(e) && kind(e));
  let fields = open.filter((e) => /one-time-code/i.test(e.autocomplete || ''));
  if (!fields.length) fields = open.filter((e) => /\b(otp|one.?time|verification|confirmation|security|sms|2fa|mfa)\b.{0,20}|\bcode\b/i.test(said(e)) && !/postal|zip|promo|coupon|pays|country|gift/i.test(said(e)));
  const boxes = open.filter((e) => e.maxLength === 1);
  if (boxes.length >= 4 && boxes.length <= 8 && (!fields.length || fields.some((e) => boxes.includes(e)))) fields = boxes;
  else fields = fields.slice(0, 1);
  if (mark) fields.forEach((e, i) => { e.setAttribute('data-ssme-code', String(i)); e.style.setProperty('-webkit-text-security', 'disc', 'important'); });
  return { count: fields.length, money: money.test(document.body.innerText.slice(0, 6000)) };
}
"""

_FIELDS_JS = """
() => {""" + _SECRET_RULE + """
  const hidden = [], open = [];
  const walk = (root) => {
    root.querySelectorAll('input,textarea').forEach((e) => { if (e.value) (secret(e) ? hidden : open).push(e.value); });
    root.querySelectorAll('[contenteditable=""],[contenteditable=true]').forEach((e) => { if (e.innerText) open.push(e.innerText); });
    root.querySelectorAll('*').forEach((e) => e.shadowRoot && walk(e.shadowRoot));
  };
  walk(document);
  return { hidden, open };
}
"""

_LINES_JS = r"""
(whole) => {
  const INLINE = new Set(['A', 'B', 'I', 'U', 'EM', 'STRONG', 'SPAN', 'SMALL', 'SUP', 'SUB', 'MARK', 'CODE', 'TIME', 'FONT', 'BDI', 'ABBR', 'LABEL', 'CITE', 'Q', 'S', 'DATA']);
  const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE']);
  const out = [], homes = new Map();
  let room = whole ? 60000 : 12000, last = null, cell = null;
  const home = (e) => {
    let h = homes.get(e);
    if (h) return h;
    h = e;
    while (INLINE.has(h.tagName) && h.parentElement) h = h.parentElement;
    const row = h.closest('tr');
    h = [row && row.textContent.length < 400 ? row : h, h];
    homes.set(e, h);
    return h;
  };
  const walk = (root) => {
    const it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = it.nextNode(); n && room > 0; n = it.nextNode()) {
      const parent = n.parentElement, text = n.nodeValue.replace(/\s+/g, ' ');
      if (!parent || SKIP.has(parent.tagName)) continue;
      if (!text.trim()) { if (last && text && home(parent)[0] === last && !out[out.length - 1].endsWith(' ')) out[out.length - 1] += ' '; continue; }
      if (parent.checkVisibility && !parent.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
      if (!whole) {
        const range = document.createRange();
        range.selectNodeContents(n);
        const box = range.getBoundingClientRect();
        if (box.width < 1 || box.height < 1 || box.bottom <= 0 || box.top >= innerHeight || box.right <= 0 || box.left >= innerWidth) continue;
      }
      const [block, inner] = home(parent);
      if (last === block) out[out.length - 1] += (cell !== inner ? ' : ' : '') + text; else out.push(text);
      last = block;
      cell = inner;
      room -= text.length;
    }
    root.querySelectorAll('*').forEach((e) => e.shadowRoot && walk(e.shadowRoot));
  };
  if (document.body) walk(document.body);
  return out.map((t) => t.trim()).filter(Boolean).join('\n');
}
"""

_ICONS_JS = """
() => [...document.querySelectorAll('link[rel~="icon"],link[rel="apple-touch-icon"],link[rel="apple-touch-icon-precomposed"]')]
  .map((l) => [l.href, l.rel.includes('apple') ? 180 : Math.max(0, ...(l.sizes ? [...l.sizes].map((s) => parseInt(s) || 0) : [0]))])
  .filter(([href]) => /^https?:/.test(href) && !/\\.svg([?#]|$)/.test(href))
  .sort((a, b) => b[1] - a[1]).map(([href]) => href).slice(0, 3)
"""

_DRAFT_JS = """
() => {""" + _SECRET_RULE + """
  const out = [];
  const walk = (root) => {
    root.querySelectorAll('input,textarea,select,[contenteditable=""],[contenteditable=true]').forEach((e) => {
      const t = (e.type || '').toLowerCase();
      if (['hidden', 'password', 'submit', 'button', 'image'].includes(t) || secret(e)) return;
      const box = e.getBoundingClientRect();
      if (box.width < 2 || box.height < 2) return;
      const v = ['checkbox', 'radio'].includes(t) ? (e.checked ? 'on' : '') : ('value' in e ? e.value : e.innerText);
      if (v && String(v).trim()) out.push(String(v).trim());
    });
    root.querySelectorAll('*').forEach((e) => e.shadowRoot && walk(e.shadowRoot));
  };
  walk(document);
  return out.join('\\n').slice(0, 4000);
}
"""


_VALUE_LINE = re.compile(r"^(\s*- (?:textbox|searchbox|combobox|spinbutton)\b.*?): (.+)$")


def mask_secrets(snapshot: str, hidden: list[str], shown: list[str]) -> str:
    if not hidden:
        return snapshot
    known = {" ".join(v.split()) for v in shown}
    lines = []
    for line in snapshot.splitlines():
        found = _VALUE_LINE.match(line)
        if found and " ".join(found.group(2).strip("\"'").split()) not in known:
            line = f"{found.group(1)}: (hidden)"
        lines.append(line)
    text = "\n".join(lines)
    for value in hidden:
        if len(value) >= 4:
            text = text.replace(value, "(hidden)")
    return text


CUT_JS = r"""() => {
  const kinds = {}, cut = new Set();
  for (const e of document.body ? document.body.querySelectorAll('*') : []) {
    if (cut.size > 60 || e.children.length || !e.getClientRects().length) continue;
    const t = e.textContent.trim(); if (!t) continue;
    if (t.length > 15 && /(…|\.\.\.)$/.test(t)) cut.add(t.replace(/(…|\.\.\.)$/, '').trim());
    const st = getComputedStyle(e);
    if (t.length > 15 && st.textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth + 2) cut.add(t);
    const raw = e.textContent.replace(/^\s+/, ''), up = e.parentElement;
    (kinds[`${e.tagName}.${e.className} ${up ? up.tagName + '.' + String(up.className).split(' ')[0] : ''}`] ||= []).push([raw.length, t]);
  }
  for (const all of Object.values(kinds)) {
    const most = Math.max(...all.map(x => x[0])), long = all.filter(x => x[0] === most);
    if (all.length > 2 && long.length > 1 && most >= 20 && new Set(long.map(x => x[1])).size > 1 && long.some(x => /[\p{L},]$/u.test(x[1]))) long.forEach(x => cut.add(x[1]));
  }
  return [...cut];
}"""


class SpaceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Frame:
    seq: int
    jpeg: bytes
    captured_at: float
    digest: str
    width: int = VIEW_WIDTH
    height: int = VIEW_HEIGHT

    @property
    def age_ms(self) -> float:
        return (time.monotonic() - self.captured_at) * 1000.0

    def base64(self) -> str:
        return base64.standard_b64encode(self.jpeg).decode("ascii")


@dataclass
class DownloadedFile:
    path: str
    size: int
    sha256: str


@dataclass
class SpaceStats:
    frames: int = 0
    settle_ms: deque[float] = field(default_factory=lambda: deque(maxlen=400))
    act_ms: deque[float] = field(default_factory=lambda: deque(maxlen=400))


def to_playwright_key(combo: str) -> str:
    parts = [p for p in re.split(r"\+(?!$)", combo.strip()) if p]
    if not parts:
        raise SpaceError("empty key")
    out: list[str] = []
    for part in parts:
        low = part.strip().lower()
        if low in _KEY_NAMES:
            out.append(_KEY_NAMES[low])
        elif re.fullmatch(r"f\d{1,2}", low):
            out.append(low.upper())
        elif len(part) == 1:
            out.append(part.lower() if len(parts) > 1 else part)
        else:
            raise SpaceError(f"unknown key: {part}")
    return "+".join(out)


def safe_url(raw: str) -> str:
    text = raw.strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", text) or re.match(r"^[\w.-]+:\d+(/|$)", text):
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        raise SpaceError(f"address not allowed: {raw[:120]}")
    return text


_CHOOSE_JS = """([x, y, text]) => {
  const list = x === null ? document.activeElement : document.elementFromPoint(x, y)?.closest('select, label')
  const menu = list?.tagName === 'LABEL' ? list.control : list
  if (menu?.tagName !== 'SELECT') return ''
  const fold = s => (s || '').normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().trim()
  const all = [...menu.options], want = fold(text)
  const pick = all.find(o => fold(o.label) === want || fold(o.value) === want) || (want && all.find(o => fold(o.label).includes(want)))
  if (!pick) return 'no such choice; there is: ' + all.map(o => o.label).slice(0, 40).join(', ')
  menu.focus()
  menu.value = pick.value
  menu.dispatchEvent(new Event('input', { bubbles: true }))
  menu.dispatchEvent(new Event('change', { bubbles: true }))
  return 'chosen: ' + pick.label
}"""
_TICK_JS = """([x, y]) => {
  const hit = document.elementFromPoint(x, y)
  const near = hit?.closest('input, label, [role=checkbox], [role=switch], [role=radio]')
  const box = near?.tagName === 'LABEL' ? near.control : near
  if (!box) return null
  if (['checkbox', 'radio'].includes(box.type)) return box.checked
  const said = box.getAttribute?.('aria-checked')
  return said === null || said === undefined ? null : said === 'true'
}"""
_FORM_JS = """() => {
  const rows = []
  for (const el of document.querySelectorAll('input, select, textarea')) {
    if (['hidden', 'password', 'submit', 'button', 'file'].includes(el.type) || !el.getClientRects().length) continue
    const name = (el.labels?.[0]?.innerText || el.getAttribute('aria-label') || el.placeholder || el.name || '').replace(/\\s+/g, ' ').trim().slice(0, 60)
    if (el.type === 'radio' && !el.checked) continue
    const held = el.type === 'checkbox' ? (el.checked ? 'checked' : 'not checked') : el.type === 'radio' ? 'chosen'
      : el.tagName === 'SELECT' ? 'chosen ' + (el.selectedOptions[0]?.label || 'nothing') : el.value.slice(0, 200)
    rows.push(name + ': ' + (held || 'empty'))
  }
  return rows
}"""
_REPLACE_JS = """el => {
  if (el.isContentEditable) {
    const range = document.createRange()
    range.selectNodeContents(el)
    const chosen = getSelection()
    chosen.removeAllRanges()
    chosen.addRange(range)
    return true
  }
  if (!('value' in el) || el.readOnly || el.disabled || ['BUTTON', 'SELECT'].includes(el.tagName)) return false
  if (['checkbox', 'radio', 'button', 'submit', 'file', 'range', 'color'].includes(el.type)) return false
  if (el.select) el.select()
  return true
}"""


_PICTURES_JS = """() => [...document.querySelectorAll('main img, #content img')].filter(i =>
  /\\.(jpe?g|png|webp)/i.test(i.src) && !/\\.svg/i.test(i.src) && (+i.getAttribute('width') || i.naturalWidth) >= 96).slice(0, 40).map(i => {
  const best = (i.srcset || '').split(',').map(x => x.trim().split(' ')[0]).filter(Boolean).pop() || i.src;
  return [new URL(best, location.href).href, (i.closest('figure, li')?.innerText || i.alt || '').slice(0, 160)] })"""


_BIGGEST_FILM_JS = """() => [...document.querySelectorAll('video')].filter(v => v.getClientRects().length)
  .sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0] || null"""
_FILM_JS = """() => { const v = (""" + _BIGGEST_FILM_JS + """)(); if (!v) return null;
  if (v.readyState < 1) v.load(); return { at: v.currentTime, length: v.duration || 0, paused: v.paused } }"""
_SET_FILM_JS = """async ([at, play]) => { const v = (""" + _BIGGEST_FILM_JS + """)();
  const until = (name, ok) => ok() ? 0 : new Promise(done => { v.addEventListener(name, done, { once: true }); setTimeout(done, 6000) });
  if (at !== null) { v.preload = 'auto'; await until('loadedmetadata', () => v.readyState >= 1);
    const wanted = Math.min(Math.max(at, 0), Math.max((v.duration || at) - 0.05, 0)); v.pause();
    if (Math.abs(v.currentTime - wanted) > 0.02) { const landed = until('seeked', () => false); v.currentTime = wanted; await landed }
    await until('canplay', () => v.readyState >= 2) }
  if (play === true) await v.play().catch(() => 0); if (play === false) v.pause();
  return { at: v.currentTime, length: v.duration || 0, paused: v.paused } }"""
PREVIEW = "http://apercu.ssme"
RANGE_AT_MOST = 4_000_000
STILL_LOADING_MS = 950.0
PAGE_PARTS = frozenset({".html", ".htm", ".css", ".js", ".mjs", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".woff", ".woff2", ".ttf", ".mp3", ".wav", ".mp4", ".webm"})


def _turns(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> bool:
    before, after = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
    return abs(math.remainder(after - before, math.tau)) > 0.6


class MissionSpace:
    def __init__(self, browser: "MirrorBrowser", space_id: str) -> None:
        self.browser = browser
        self.space_id = space_id
        self.pages: list[Page] = []
        self.active: Optional[Page] = None
        self.cursor: tuple[float, float] = (VIEW_WIDTH / 2, VIEW_HEIGHT / 2)
        self.stats = SpaceStats()
        self.downloads: list[DownloadedFile] = []
        self.pending_dialog: Optional[Dialog] = None
        self.pending_chooser: Optional[FileChooser] = None
        self.notices: list[str] = []
        self.on_frame: Optional[Callable[["MissionSpace", Frame], None]] = None
        self._frame: Optional[Frame] = None
        self._seq = 0
        self._changed = asyncio.Event()
        self._cdp: Optional[CDPSession] = None
        self._cast_page: Optional[Page] = None
        self._last_change = time.monotonic()
        self._moved = False
        self.sighting = Sighting()
        self._acted_at = 0.0
        self._new_page_at = 0.0
        self._awaited: dict[Request, float] = {}
        self._switching = asyncio.Lock()
        self._tasks: set[asyncio.Task[Any]] = set()
        self.closed = False

    def _spawn(self, coro: Awaitable[Any]) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._reap)

    def _reap(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None and not self.closed:
            self.notices.append(f"background error: {str(task.exception())[:160]}")

    async def open(self) -> None:
        page = await self.browser.new_page()
        await self.adopt(page)

    async def adopt(self, page: Page) -> None:
        if page in self.pages:
            return
        self.pages.append(page)
        page.on("dialog", self._on_dialog)
        page.on("filechooser", self._on_chooser)
        page.on("download", lambda d: self._spawn(self._on_download(d)))
        page.on("request", self._on_request)
        page.on("response", lambda response: self._on_answer(response.request))
        page.on("requestfailed", self._on_answer)
        page.on("framenavigated", lambda frame: self._on_navigated(page, frame))
        page.on("close", lambda p: self._on_close(p))
        page.on("crash", lambda p: self._spawn(self._on_crash(p)))
        await self._focus(page)

    def _on_request(self, request: Request) -> None:
        now = time.monotonic()
        if (self._moved or now - self._acted_at < 1.0) and request.resource_type not in BACKGROUND_REQUESTS:
            self._awaited[request] = now

    def _on_answer(self, request: Request) -> None:
        if self._awaited.pop(request, None) is not None:
            self._last_change = time.monotonic()

    def _waiting_for_network(self) -> bool:
        limit = time.monotonic() - 1.5
        self._awaited = {r: t for r, t in self._awaited.items() if t > limit}
        return bool(self._awaited)

    def _on_dialog(self, dialog: Dialog) -> None:
        if dialog.type == "beforeunload":
            self._spawn(dialog.accept())
            return
        if dialog.type == "alert":
            self.notices.append(f"the page said « {dialog.message[:300]} » and its message was closed")
            self._spawn(dialog.accept())
            return
        self.pending_dialog = dialog
        self.notices.append(f"dialog {dialog.type}: {dialog.message[:300]}")

    def _on_chooser(self, chooser: FileChooser) -> None:
        self.pending_chooser = chooser
        self.notices.append("file chooser opened")

    async def _on_download(self, download: Download) -> None:
        folder = self.browser.downloads_dir / self.space_id
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w.\- ]", "_", Path(download.suggested_filename).name) or "file"
        target = folder / name
        n = 1
        while target.exists():
            target = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
            n += 1
        await download.save_as(str(target))
        data = target.read_bytes()
        item = DownloadedFile(str(target), len(data), hashlib.sha256(data).hexdigest())
        self.downloads.append(item)
        self.notices.append(f"download saved: {target.name} ({item.size} bytes)")

    def _on_close(self, page: Page) -> None:
        if page in self.pages:
            self.pages.remove(page)
        if page is self.active and not self.closed:
            self.active = None
            if self.pages:
                self._spawn(self._focus(self.pages[-1]))

    async def _on_crash(self, page: Page) -> None:
        url = page.url
        self.notices.append("page crashed and was reopened")
        await page.close()
        fresh = await self.browser.new_page()
        await self.adopt(fresh)
        if urlparse(url).scheme in ALLOWED_SCHEMES:
            await fresh.goto(url, wait_until="commit", timeout=20000)

    async def _focus(self, page: Page) -> None:
        async with self._switching:
            if self._cast_page is page and self._cdp is not None:
                self.active = page
                return
            await self._stop_cast()
            self.active = page
            self._moved = True
            cdp = await page.context.new_cdp_session(page)
            cdp.on("Page.screencastFrame", lambda e, c=cdp: self._on_cast(c, e))
            await cdp.send("Page.enable")
            await cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
            await cdp.send(
                "Page.startScreencast",
                {
                    "format": "jpeg",
                    "quality": 82,
                    "maxWidth": VIEW_WIDTH,
                    "maxHeight": VIEW_HEIGHT,
                    "everyNthFrame": 1,
                },
            )
            self._cdp = cdp
            self._cast_page = page

    async def _stop_cast(self) -> None:
        cdp, self._cdp, self._cast_page = self._cdp, None, None
        if cdp is None:
            return
        try:
            await cdp.send("Page.stopScreencast")
            await cdp.detach()
        except PlaywrightError:
            return

    def _on_cast(self, cdp: CDPSession, event: dict[str, Any]) -> None:
        self._spawn(self._ack(cdp, event["sessionId"]))
        if cdp is not self._cdp:
            return
        meta = event.get("metadata") or {}
        if (
            abs(float(meta.get("deviceWidth", VIEW_WIDTH)) - VIEW_WIDTH) > 1
            or abs(float(meta.get("deviceHeight", VIEW_HEIGHT)) - VIEW_HEIGHT) > 1
        ):
            return
        self._store(base64.b64decode(event["data"]))

    async def _ack(self, cdp: CDPSession, session_id: int) -> None:
        try:
            await cdp.send("Page.screencastFrameAck", {"sessionId": session_id})
        except PlaywrightError:
            return

    def _store(self, jpeg: bytes) -> Frame:
        digest = hashlib.sha256(jpeg).hexdigest()
        now = time.monotonic()
        previous = self._frame
        self._seq += 1
        frame = Frame(self._seq, jpeg, now, digest)
        self._frame = frame
        self.stats.frames += 1
        if previous is None or previous.digest != digest:
            self._last_change = now
            self._changed.set()
            if self.on_frame is not None:
                self.on_frame(self, frame)
        return frame

    @property
    def frame(self) -> Optional[Frame]:
        return self._frame

    def page(self) -> Page:
        if self.active is None or self.active.is_closed():
            raise SpaceError("no open page")
        return self.active

    def _on_navigated(self, page: Page, frame: Any) -> None:
        if frame == page.main_frame:
            self._new_page_at = time.monotonic()
        if page is self.active and frame.parent_frame is None:
            self._moved = True

    async def settle(self, quiet_ms: float = 140.0, limit_ms: float = 2600.0) -> None:
        start = time.monotonic()
        self._last_change = max(self._last_change, start)
        while True:
            now = time.monotonic()
            elapsed = (now - start) * 1000.0
            quiet = (now - self._last_change) * 1000.0
            if self.pending_dialog is not None or elapsed >= NEW_PAGE_LIMIT_MS:
                break
            if elapsed >= limit_ms and (not self._moved or (await self._ready_state())[1]):
                break
            need = quiet_ms if not self._waiting_for_network() else max(quiet_ms * 3, STILL_LOADING_MS if self._new_page_at > start - 1.5 else 0.0)
            if quiet >= need:
                state, painted = await self._ready_state()
                if state != "loading" and (painted or not self._moved or (state == "complete" and quiet >= 700)):
                    break
            self._changed.clear()
            try:
                await asyncio.wait_for(
                    self._changed.wait(), timeout=max(0.05, (need - quiet) / 1000.0)
                )
            except asyncio.TimeoutError:
                continue
        await self.close_ad(patience=1.0)
        self.stats.settle_ms.append((time.monotonic() - start) * 1000.0)

    async def close_ad(self, patience: float = 7.0) -> bool:
        try:
            cover = (await asyncio.wait_for(self.page().evaluate_handle(_COVER_JS), 0.5)).as_element()
            frame = await cover.content_frame() if cover is not None else None
            if cover is None or frame is None:
                return False
            inside = [frame]
            for one in inside:
                inside += one.child_frames
            named = f"{await cover.get_attribute('id') or ''} {await cover.get_attribute('name') or ''}"
            if _CHECKS.search(" ".join(f.url for f in inside)) or not (_AD_NAMES.search(named) or any(_AD_HOSTS.search(urlparse(f.url).hostname or "") for f in inside)):
                return False
            end = time.monotonic() + patience
            while True:
                for one in inside:
                    for button in await one.query_selector_all("#dismiss-button,button,[role=button],[aria-label]"):
                        label = f"{await button.get_attribute('aria-label') or ''} {await button.inner_text()}".strip()
                        if _CLOSE.search(label) and len(label) < 40 and await button.is_visible():
                            await button.click(timeout=1200)
                            return True
                if time.monotonic() > end:
                    return False
                await asyncio.sleep(0.4)
        except (PlaywrightError, asyncio.TimeoutError):
            return False

    async def _ready_state(self) -> tuple[str, bool]:
        try:
            state, painted = await asyncio.wait_for(self.page().evaluate(_READY_JS), timeout=0.4)
            return str(state), bool(painted)
        except (PlaywrightError, asyncio.TimeoutError):
            return "loading", False

    async def look(self, fresh: bool = False) -> Frame:
        if self.pending_dialog is not None and self._frame is not None:
            return self._frame
        if self._frame is None or fresh or self._moved:
            self._moved = False
            raw = await self.page().screenshot(
                type="jpeg", quality=82, scale="css", animations="allow", caret="initial", timeout=8000
            )
            return self._store(raw)
        return self._frame

    async def sight(self) -> tuple[Frame, Sighting]:
        frame = await self.look()
        if self.pending_dialog is not None:
            return frame, self.sighting
        seen = await record(self.page(), self.sighting)
        latest = await self.look()
        if latest.digest != frame.digest:
            await seen.forget()
            frame, seen = latest, await record(self.page(), self.sighting)
        seen.picture = frame.jpeg
        before, self.sighting = self.sighting, seen
        await before.forget()
        return frame, seen

    async def locate(self, x: float, y: float) -> Found:
        found = await find(self.sighting, self.page(), x, y)
        if found.status != "unknown":
            return found
        now = (await self.look()).jpeg
        same = not self.sighting.picture or looks_the_same(self.sighting.picture, now, x, y)
        return Found("free", found.x, found.y) if same else Found("changed", title="this spot", now="something else")

    async def locate_ref(self, ref: str) -> Found:
        return await find_ref(self.sighting, ref)

    async def zoom(self, region: tuple[float, float, float, float]) -> bytes:
        x0, y0, x1, y1 = region
        x0, x1 = sorted((max(0.0, x0), min(float(VIEW_WIDTH), x1)))
        y0, y1 = sorted((max(0.0, y0), min(float(VIEW_HEIGHT), y1)))
        if x1 - x0 < 4 or y1 - y0 < 4:
            raise SpaceError("zoom region too small")
        if self._cdp is None:
            raise SpaceError("no live view")
        scale = min(VIEW_WIDTH / (x1 - x0), VIEW_HEIGHT / (y1 - y0), 4.0)
        scroll = await self.page().evaluate("[window.scrollX, window.scrollY]")
        shot = await self._cdp.send(
            "Page.captureScreenshot",
            {
                "format": "jpeg",
                "quality": 88,
                "clip": {
                    "x": x0 + scroll[0],
                    "y": y0 + scroll[1],
                    "width": x1 - x0,
                    "height": y1 - y0,
                    "scale": scale,
                },
            },
        )
        raw = base64.b64decode(shot["data"])
        with Image.open(io.BytesIO(raw)) as image:
            if image.width <= VIEW_WIDTH and image.height <= VIEW_HEIGHT:
                return raw
            image.thumbnail((VIEW_WIDTH, VIEW_HEIGHT))
            out = io.BytesIO()
            image.convert("RGB").save(out, "JPEG", quality=88)
            return out.getvalue()

    async def _act(self, work: Awaitable[Any]) -> None:
        start = self._acted_at = time.monotonic()
        task = asyncio.ensure_future(work)
        while not task.done():
            await asyncio.wait({task}, timeout=0.05)
            if self.pending_dialog is not None and not task.done():
                self._tasks.add(task)
                task.add_done_callback(self._reap)
                break
        if task.done():
            task.result()
        self.stats.act_ms.append((time.monotonic() - start) * 1000.0)

    def _point(self, x: float, y: float) -> tuple[float, float]:
        if not (0 <= x < VIEW_WIDTH and 0 <= y < VIEW_HEIGHT):
            raise SpaceError(f"point outside the view: {x},{y}")
        self.cursor = (float(x), float(y))
        return self.cursor

    async def _with_modifiers(self, modifiers: Optional[str], work: Callable[[], Awaitable[Any]]) -> None:
        keys = to_playwright_key(modifiers).split("+") if modifiers else []
        page = self.page()
        for key in keys:
            await page.keyboard.down(key)
        try:
            await work()
        finally:
            for key in reversed(keys):
                await page.keyboard.up(key)

    async def click(
        self,
        x: Optional[float] = None,
        y: Optional[float] = None,
        *,
        button: str = "left",
        count: int = 1,
        modifiers: Optional[str] = None,
    ) -> None:
        px, py = self._point(x, y) if x is not None and y is not None else self.cursor
        page = self.page()

        async def work() -> None:
            await page.mouse.move(px, py)
            await page.mouse.click(px, py, button=button, click_count=count)  # type: ignore[arg-type]

        await self._act(self._with_modifiers(modifiers, work))

    async def move(self, x: float, y: float) -> None:
        px, py = self._point(x, y)
        await self._act(self.page().mouse.move(px, py, steps=4))

    async def mouse_down(self) -> None:
        await self._act(self.page().mouse.down())

    async def mouse_up(self) -> None:
        await self._act(self.page().mouse.up())

    async def drag(self, path: list[tuple[float, float]], modifiers: Optional[str] = None, stride: float = 0.0, corners: bool = True) -> None:
        if len(path) < 2:
            raise SpaceError("a drag needs two points")
        points = [self._point(*p) for p in path]
        page = self.page()

        async def work() -> None:
            await page.mouse.move(*points[0])
            await page.mouse.down()
            try:
                for n in range(1, len(points)):
                    last, point = points[n - 1], points[n]
                    far = math.dist(last, point)
                    await page.mouse.move(*point, steps=max(1, min(14, int(far / (stride or 6.0)))) if stride or len(points) > 5 else 14)
                    if stride and corners and (n == len(points) - 1 or _turns(last, point, points[n + 1])):
                        for lean in (0.4, -0.4, 0.4, -0.4, 0.0):
                            await page.mouse.move(point[0] + lean, point[1] + lean)
            finally:
                await page.mouse.up()

        await self._act(self._with_modifiers(modifiers, work))

    async def scroll(
        self,
        dx: float,
        dy: float,
        x: Optional[float] = None,
        y: Optional[float] = None,
        modifiers: Optional[str] = None,
    ) -> None:
        px, py = self._point(x, y) if x is not None and y is not None else self.cursor
        page = self.page()

        async def work() -> None:
            await page.mouse.move(px, py)
            await page.mouse.wheel(dx, dy)

        await self._act(self._with_modifiers(modifiers, work))

    async def code_wanted(self, mark: bool = False) -> dict[str, Any]:
        return dict(await self.page().evaluate(_CODE_JS, mark))

    async def proposed(self, typed: str) -> dict[str, Any]:
        try:
            return dict(await self.page().evaluate(_PROPOSED_JS, typed))
        except PlaywrightError:
            return {"lines": [], "waits": False}

    async def _press_named(self, wanted: str) -> bool:
        way = (await self.page().evaluate_handle(_WAY_JS, wanted)).as_element()
        if way is None:
            return False
        try:
            await way.scroll_into_view_if_needed(timeout=2000)
            box = await way.bounding_box()
            if box is None:
                return False
            await self.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        except (PlaywrightError, SpaceError):
            return False
        return True

    async def film_words(self) -> list[tuple[float, str]]:
        rows = await self.page().evaluate(_CUES_JS)
        if not rows:
            transcript = r"^(show |open |afficher la |ouvrir la )?(transcript|transcription|transcripcion|transcricao)$"
            opened = await self._press_named(transcript)
            for way in (r"^(\.\.\.|…)?\s*(more|plus|show more|afficher plus|voir plus|mas|mostrar mas|mostrar mais)$", r"^(description|descripcion|descricao)$"):
                if not opened and await self._press_named(way):
                    for _ in range(6):
                        await asyncio.sleep(0.3)
                        opened = await self._press_named(transcript)
                        if opened:
                            break
            for _ in range(16 if opened else 0):
                await asyncio.sleep(0.25)
                rows = await self.page().evaluate(_SAID_JS)
                if rows:
                    break
        return [(float(at), str(said)) for at, said in rows]

    async def fill_code(self, code: str) -> int:
        page, asked = self.page(), await self.code_wanted(mark=True)
        count = int(asked["count"])

        async def work() -> None:
            if count == 1:
                await page.locator('css=[data-ssme-code="0"]').fill(code, timeout=4000)
                return
            for index, digit in enumerate(code[:count]):
                await page.locator(f'css=[data-ssme-code="{index}"]').fill(digit, timeout=4000)

        if count:
            await self._act(work())
        return count

    async def type_text(self, text: str) -> None:
        page = self.page()
        chunks = re.split(r"(\n)", text.replace("\r\n", "\n"))

        async def work() -> None:
            for chunk in chunks:
                if chunk == "\n":
                    await page.keyboard.press("Enter")
                elif len(chunk) > 60:
                    await page.keyboard.insert_text(chunk)
                elif chunk:
                    await page.keyboard.type(chunk)

        await self._act(work())

    async def press(self, combo: str, repeat: int = 1) -> None:
        key = to_playwright_key(combo)
        page = self.page()

        async def work() -> None:
            for _ in range(max(1, min(100, int(repeat)))):
                await page.keyboard.press(key)

        await self._act(work())

    async def hold(self, combo: str, seconds: float) -> None:
        keys = to_playwright_key(combo).split("+")
        page = self.page()
        for key in keys:
            await page.keyboard.down(key)
        try:
            await asyncio.sleep(max(0.0, min(20.0, seconds)))
        finally:
            for key in reversed(keys):
                await page.keyboard.up(key)

    async def goto(self, url: str) -> None:
        target = safe_url(url)
        try:
            answer = await self.page().goto(target, wait_until="domcontentloaded", timeout=25000)
            if answer is not None and answer.status >= 400:
                missing = answer.status in (404, 410)
                self.notices.append(
                    f"The site answered {answer.status}: " + ("this address does not exist, do not guess addresses" if missing else "it refuses or fails")
                )
        except PlaywrightError as exc:
            text = str(exc)
            if "ERR_ABORTED" in text and self.downloads:
                return
            raise SpaceError((text.splitlines() or [""])[0][:220]) from exc

    async def preview(self, path: Path) -> str:
        folder = path.parent.resolve()

        async def serve(route: Any) -> None:
            wanted = (folder / unquote(urlparse(route.request.url).path).lstrip("/")).resolve()
            inside = folder in wanted.parents and not any(part.startswith(".") for part in wanted.relative_to(folder).parts)
            if inside and wanted.suffix.lower() in PAGE_PARTS and wanted.is_file() and wanted.stat().st_size < 60_000_000:
                part = re.fullmatch(r"bytes=(\d+)-(\d*)", str(route.request.headers.get("range", "")))
                size = wanted.stat().st_size
                if part is None or int(part[1]) >= size:
                    await route.fulfill(path=str(wanted), headers={"Accept-Ranges": "bytes", "Content-Type": mimetypes.guess_type(wanted.name)[0] or "application/octet-stream"})
                    return
                first = int(part[1])
                last = min(int(part[2]) if part[2] else size - 1, first + RANGE_AT_MOST - 1, size - 1)
                with wanted.open("rb") as source:
                    source.seek(first)
                    data = source.read(last - first + 1)
                kind = mimetypes.guess_type(wanted.name)[0] or "application/octet-stream"
                await route.fulfill(status=206, body=data, headers={"Accept-Ranges": "bytes", "Content-Range": f"bytes {first}-{last}/{size}", "Content-Type": kind})
            else:
                await route.fulfill(status=404, body="")

        page = self.page()
        await page.unroute(f"{PREVIEW}/**")
        await page.route(f"{PREVIEW}/**", serve)
        address = f"{PREVIEW}/{quote(path.name)}"
        await page.goto(address, wait_until="load", timeout=15000)
        return address

    async def film(self) -> dict[str, Any]:
        for frame in self.page().frames:
            found = await frame.evaluate(_FILM_JS)
            if found:
                return dict(found)
        raise SpaceError("no video on this page")

    async def set_film(self, at: Optional[float] = None, play: Optional[bool] = None) -> dict[str, Any]:
        for frame in self.page().frames:
            if await frame.evaluate(_FILM_JS):
                return dict(await asyncio.wait_for(frame.evaluate(_SET_FILM_JS, [at, play]), timeout=12.0))
        raise SpaceError("no video on this page")

    async def film_picture(self) -> bytes:
        for frame in self.page().frames:
            handle = (await frame.evaluate_handle(_BIGGEST_FILM_JS)).as_element()
            if handle is not None:
                return bytes(await handle.screenshot(type="jpeg", quality=88, timeout=8000))
        raise SpaceError("no video on this page")

    async def keep_page(self, path: Path) -> None:
        page = self.page()
        if path.suffix.lower() == ".pdf":
            await page.emulate_media(media="screen")
            await page.pdf(path=str(path), format="A4", print_background=True, margin={"top": "12mm", "bottom": "12mm", "left": "10mm", "right": "10mm"})
        else:
            await page.screenshot(path=str(path), full_page=True, type="png" if path.suffix.lower() == ".png" else "jpeg")

    async def pictures(self) -> list[tuple[str, str]]:
        return [(str(x), str(about)) for x, about in await self.page().evaluate(_PICTURES_JS)]

    async def fetch(self, url: str, limit: int = 4_000_000) -> bytes:
        answer = await self.page().context.request.get(safe_url(url), headers={"referer": self.page().url}, timeout=8000)
        body = await answer.body() if answer.ok else b""
        return body if len(body) <= limit else b""

    async def history(self, action: str) -> None:
        page = self.page()
        call = {"back": page.go_back, "forward": page.go_forward, "reload": page.reload}.get(action)
        if call is None:
            raise SpaceError(f"unknown navigation: {action}")
        await call(wait_until="domcontentloaded", timeout=20000)

    async def tab(self, action: str, index: Optional[int] = None) -> str:
        if action == "new":
            page = await self.browser.new_page()
            await self.adopt(page)
        elif action in ("switch", "close"):
            if index is None or not 0 <= index < len(self.pages):
                raise SpaceError("no such tab")
            if action == "switch":
                await self._focus(self.pages[index])
            else:
                if len(self.pages) == 1:
                    raise SpaceError("the last tab cannot be closed")
                target = self.pages[index]
                if target is self.active:
                    await self._focus(next(p for p in self.pages if p is not target))
                await target.close()
        elif action != "list":
            raise SpaceError(f"unknown tab action: {action}")
        rows = []
        for i, page in enumerate(self.pages):
            mark = "*" if page is self.active else " "
            rows.append(f"{mark}{i}: {await self._title(page)} <{page.url[:160]}>")
        return "\n".join(rows)

    async def _title(self, page: Page) -> str:
        try:
            return (await asyncio.wait_for(page.title(), timeout=1.0))[:120]
        except (PlaywrightError, asyncio.TimeoutError):
            return ""

    async def answer_dialog(self, accept: bool, text: Optional[str] = None) -> None:
        dialog, self.pending_dialog = self.pending_dialog, None
        if dialog is None:
            raise SpaceError("no dialog is open")
        if accept:
            await dialog.accept(text or "")
        else:
            await dialog.dismiss()

    async def upload(self, path: Path) -> None:
        chooser, self.pending_chooser = self.pending_chooser, None
        if chooser is None:
            raise SpaceError("no file chooser is open")
        await chooser.set_files(str(path))

    async def _describe(self, handle: Any) -> Optional[dict[str, Any]]:
        element = handle.as_element()
        return None if element is None else await element.evaluate(_DESCRIBE_JS)

    async def element_at(self, x: float, y: float) -> Optional[dict[str, Any]]:
        frame: Any = self.page().main_frame
        for _ in range(5):
            handle = await frame.evaluate_handle(_POINT_JS, [x, y])
            element = handle.as_element()
            if element is None:
                return None
            inner = await element.content_frame()
            if inner is None:
                return await self._describe(handle)
            box = await element.evaluate(
                "(e) => { const r = e.getBoundingClientRect(); return [r.left + e.clientLeft, r.top + e.clientTop]; }"
            )
            x, y, frame = x - box[0], y - box[1], inner
        return None

    async def focused(self) -> Optional[dict[str, Any]]:
        frame: Any = self.page().main_frame
        for _ in range(5):
            handle = await frame.evaluate_handle(_ACTIVE_JS)
            element = handle.as_element()
            if element is None:
                return None
            inner = await element.content_frame()
            if inner is None:
                return await self._describe(handle)
            frame = inner
        return None

    async def ticked_at(self, x: float, y: float) -> Optional[bool]:
        found = await self.page().evaluate(_TICK_JS, [x, y])
        return bool(found) if found is not None else None

    async def form(self) -> list[str]:
        return [str(row) for row in await self.page().evaluate(_FORM_JS)][:40]

    async def choose_at(self, x: Optional[float], y: Optional[float], text: str) -> str:
        return await self._date_to(x, y, text) or await self._slide_to(x, y, text) or str(await self.page().evaluate(_CHOOSE_JS, [x, y, text]))

    async def _date_to(self, x: Optional[float], y: Optional[float], text: str) -> str:
        field = await self.page().evaluate(FIELD_JS, [x, y, None])
        if not field:
            return ""
        value = as_field(text, field["kind"])
        if not value:
            return f"no such value: this field takes a {field['kind']}, such as 2027-03-12 for a day or 18:30 for an hour"
        after = await self.page().evaluate(FIELD_JS, [x, y, value])
        if not after or after.get("now") != value:
            return f"no such value: the field refused {value}"
        return f"the {field['kind']} is now {value}"

    async def _slide_to(self, x: Optional[float], y: Optional[float], text: str) -> str:
        number = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?)\s*%?\s*", text)
        slider = await self.page().evaluate(_SLIDER_JS, [x, y])
        if not slider:
            return ""
        if number is None:
            return f"no such value: this slider takes a number from {slider['min']:g} to {slider['max']:g}"
        wanted = float(number[1].replace(",", "."))
        if not slider["min"] <= wanted <= slider["max"]:
            return f"no such value: this slider goes from {slider['min']:g} to {slider['max']:g}"
        steps = round((wanted - slider["now"]) / slider["step"])
        for _ in range(min(abs(steps), 1000)):
            await self.page().keyboard.press("ArrowRight" if steps > 0 else "ArrowLeft")
        after = await self.page().evaluate(_SLIDER_JS, [x, y])
        if after and abs(after["now"] - wanted) > abs(slider["step"]) / 2:
            return f"no such value: the slider stopped at {after['now']:g}"
        return f"the slider is now at {wanted:g}"

    async def ready_to_replace(self) -> bool:
        frame: Any = self.page().main_frame
        for _ in range(5):
            handle = await frame.evaluate_handle(_ACTIVE_JS)
            element = handle.as_element()
            if element is None:
                return False
            inner = await element.content_frame()
            if inner is None:
                return bool(await element.evaluate(_REPLACE_JS))
            frame = inner
        return False

    async def drafts(self) -> str:
        parts: list[str] = []
        for frame in self.page().frames[:12]:
            try:
                text = await asyncio.wait_for(frame.evaluate(_DRAFT_JS), timeout=1.0)
            except (PlaywrightError, asyncio.TimeoutError):
                continue
            if text:
                parts.append(text)
        return "\n".join(parts)[:4000]

    async def cut_texts(self) -> list[str]:
        try:
            return [str(x) for x in await self.page().evaluate(CUT_JS)]
        except PlaywrightError:
            return []

    async def where_is(self, text: str) -> Optional[tuple[float, float]]:
        try:
            spot = self.page().get_by_text(text[:80]).first
            await spot.scroll_into_view_if_needed(timeout=1500)
            box = await spot.bounding_box(timeout=1500)
        except PlaywrightError:
            return None
        return (box["x"] + min(box["width"] / 2, 60), box["y"] + box["height"] / 2) if box else None

    async def visible_text(self, limit: int = 6000, whole: bool = False) -> str:
        parts: list[str] = []
        for frame in self.page().frames[:12]:
            try:
                text = await asyncio.wait_for(frame.evaluate(_LINES_JS, whole), timeout=2.0)
            except (PlaywrightError, asyncio.TimeoutError):
                continue
            if text:
                parts.append(text)
        return "\n".join(parts)[:limit]

    async def read(self, limit: int = 12000, start: int = 0) -> str:
        page = self.page()
        parts: list[str] = []
        for frame in page.frames[:12]:
            try:
                text = await asyncio.wait_for(
                    frame.locator("body").aria_snapshot(timeout=2500), timeout=3.0
                )
                fields = await asyncio.wait_for(frame.evaluate(_FIELDS_JS), timeout=1.0)
                text = mask_secrets(text, fields["hidden"], fields["open"])
            except (PlaywrightError, asyncio.TimeoutError):
                continue
            if text.strip():
                parts.append(text)
        body = "\n".join(parts)
        head = f"url: {page.url}\ntitle: {await self._title(page)}\n"
        left = len(body) - start - limit
        return head + body[start : start + limit] + (f"\n[{left} more characters]" if left > 0 else "")

    async def icon(self) -> Optional[bytes]:
        page = self.page()
        try:
            links = list(await asyncio.wait_for(page.evaluate(_ICONS_JS), timeout=1.5))
        except (PlaywrightError, asyncio.TimeoutError):
            return None
        for link in [*links, urljoin(page.url, "/favicon.ico")]:
            try:
                answer = await page.context.request.get(link, timeout=5000)
                body = await answer.body() if answer.ok else b""
            except PlaywrightError:
                continue
            if 60 < len(body) < 1_000_000:
                return body
        return None

    async def where(self) -> tuple[str, str]:
        page = self.page()
        return page.url, await self._title(page)

    def take_notices(self) -> list[str]:
        out, self.notices = self.notices, []
        return out

    async def close(self) -> None:
        self.closed = True
        dialog, self.pending_dialog = self.pending_dialog, None
        if dialog is not None:
            try:
                await asyncio.wait_for(dialog.dismiss(), timeout=2.0)
            except (PlaywrightError, asyncio.TimeoutError):
                pass
        await self._stop_cast()
        for page in list(self.pages):
            try:
                await page.close()
            except PlaywrightError:
                continue
        self.pages.clear()
        for task in list(self._tasks):
            task.cancel()


class MirrorBrowser:
    def __init__(self, home: Path, executable: Optional[str] = None) -> None:
        self.home = home
        self.profile_dir = home / "profile"
        self.downloads_dir = home / "downloads"
        self._executable = executable
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self.spaces: dict[str, MissionSpace] = {}
        self._lock = asyncio.Lock()
        self._used = time.monotonic()

    @property
    def context(self) -> BrowserContext:
        if self._context is None:
            raise SpaceError("mirror is not running")
        return self._context

    @property
    def running(self) -> bool:
        return self._context is not None

    async def start(self) -> None:
        async with self._lock:
            if self._context is not None:
                return
            executable = self._executable or find_chromium_executable()
            if executable is None:
                raise SpaceError("no Chromium found: run `playwright install chromium`")
            for folder in (self.home, self.profile_dir, self.downloads_dir):
                folder.mkdir(parents=True, exist_ok=True)
                folder.chmod(0o700)
            for left in reversed(range(8)):
                try:
                    self._context = await self._launch(executable)
                    break
                except PlaywrightError as exc:
                    if not left or "ProcessSingleton" not in str(exc):
                        raise
                    await asyncio.sleep(1.0)
            self._context.on("page", lambda page: asyncio.ensure_future(self._route(page)))
            self._context.on("close", lambda _: self._lost())

    async def _launch(self, executable: str) -> BrowserContext:
        self._playwright = await async_playwright().start()
        return await self._playwright.chromium.launch_persistent_context(
            str(self.profile_dir),
            headless=True,
            executable_path=executable,
            viewport={"width": VIEW_WIDTH, "height": VIEW_HEIGHT},
            device_scale_factor=1,
            accept_downloads=True,
            args=list(QUIET_ARGS),
        )

    async def new_page(self) -> Page:
        await self.awake()
        return await self.context.new_page()

    async def awake(self) -> None:
        self._used = time.monotonic()
        if self._context is None:
            await self.start()

    def _busy(self) -> bool:
        return any(not space.closed for space in self.spaces.values())

    async def nap(self, rest: float) -> bool:
        if self._context is None or self._busy() or time.monotonic() - self._used < rest:
            return False
        await MirrorBrowser.stop(self)
        return True

    def _lost(self) -> None:
        self._context = None

    async def _route(self, page: Page) -> None:
        try:
            opener = await page.opener()
        except PlaywrightError:
            return
        if opener is None:
            return
        for space in self.spaces.values():
            if opener in space.pages:
                await space.adopt(page)
                space.notices.append("a new tab opened and is now active")
                return

    def host_for(self, url: str) -> "MirrorBrowser":
        return self

    async def print_pdf(self, markup: str, target: Path) -> None:
        page = await self.new_page()
        try:
            await page.set_content(markup, wait_until="load")
            await page.pdf(path=str(target), format="A4", print_background=True)
        finally:
            await page.close()

    async def space(self, space_id: str, url: str = "") -> MissionSpace:
        self._used = time.monotonic()
        existing = self.spaces.get(space_id)
        if existing is not None and not existing.closed:
            return existing
        host = self.host_for(url)
        host._used = self._used
        await host.start()
        space = MissionSpace(host, space_id)
        self.spaces[space_id] = space
        await space.open()
        return space

    async def release(self, space_id: str) -> None:
        space = self.spaces.pop(space_id, None)
        self._used = time.monotonic()
        if space is not None:
            space.browser._used = self._used
            await space.close()

    async def stop(self) -> None:
        for space_id in list(self.spaces):
            await self.release(space_id)
        context, self._context = self._context, None
        if context is not None:
            try:
                await context.close()
            except PlaywrightError:
                pass
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
