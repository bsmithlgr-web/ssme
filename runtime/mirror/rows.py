from __future__ import annotations

import asyncio
from typing import Any

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page

PAGES = 60

ROWS_JS = r"""(known) => {
  const seen = e => { const b = e.getBoundingClientRect(); return b.width > 20 && b.height > 8 }, groups = new Map();
  for (const e of document.querySelectorAll('li,tr,article,section,div,a,dl,p')) {
    if (!e.parentElement || !seen(e) || e.closest('nav,header,footer,aside,[role=navigation],script,style')) continue;
    const text = e.innerText.trim(); if (text.length < 6 || text.length > 1600) continue;
    const key = e.tagName + '.' + (typeof e.className === 'string' ? e.className.trim().split(/\s+/)[0] || '' : '');
    (groups.get(key) || groups.set(key, []).get(key)).push(e);
  }
  let best = null, most = 0, name = '';
  for (const [key, all] of groups) {
    const outer = all.filter(e => !all.some(o => o !== e && o.contains(e)));
    if (key === known) { best = outer; name = key; break }
    if (known || outer.length < 3) continue;
    const kinds = new Set(outer.map(e => e.querySelectorAll('*').length > 1)), area = outer.reduce((n, e) => { const b = e.getBoundingClientRect(); return n + b.width * b.height }, 0), rich = outer.filter(e => /\d/.test(e.innerText) || e.querySelector('a,img,h1,h2,h3,h4')).length / outer.length;
    const score = area * (0.4 + rich) * Math.min(outer.length, 12) * (kinds.has(true) ? 1.4 : 1);
    if (score > most) { most = score; best = outer; name = key }
  }
  if (!best) return { name: '', rows: [] };
  return { name, rows: best.map(e => {
    let text = e.innerText.split('\n').map(t => t.replace(/\s+/g, ' ').trim()).filter(Boolean).join(' | ');
    for (const a of e.querySelectorAll('[title],img[alt]')) { const t = (a.title || a.alt || '').trim(), short = (a.innerText || '').replace(/(\.\.\.|…)\s*$/, '').trim(); if (t.length > 8 && !text.includes(t)) text = short && text.includes(short) ? text.replace(a.innerText.trim(), t) : t + ' | ' + text }
    return text.slice(0, 500);
  }) };
}"""

NEXT_JS = r"""() => {
  const plain = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
  const words = /^(next( page)?|page suivante|suivant(e|s)?|siguiente|seguinte|weiter|older( posts)?|plus ancien(s|nes)?|voir plus|afficher plus|charger plus|load more|show more|more results|plus de resultats|voir la suite|cargar mas|›|»|→|>|>>)( *[›»→>]+)?$/;
  for (const e of document.querySelectorAll('a,button,[role=button],input[type=button]')) {
    const said = plain(e.getAttribute('aria-label') || e.innerText || e.value || ''), b = e.getBoundingClientRect();
    if (b.width < 2 || e.disabled || e.getAttribute('aria-disabled') === 'true' || e.classList.contains('disabled') || e.closest('.disabled,[aria-disabled=true]')) continue;
    if (words.test(said) || e.rel === 'next') return e;
  }
  return null;
}"""


async def all_rows(page: Page, most: int = PAGES) -> tuple[list[str], int, bool]:
    found: dict[str, None] = {}
    turns, still, name = 0, 0, ""
    while turns < most:
        turns += 1
        before = len(found)
        seen = await page.evaluate(ROWS_JS, name)
        name = name or str(seen["name"])
        for row in seen["rows"]:
            found.setdefault(str(row), None)
        handle = (await page.evaluate_handle(NEXT_JS)).as_element()
        url, height = page.url, await page.evaluate("document.documentElement.scrollHeight")
        if handle is not None and not (still and len(found) == before):
            try:
                await handle.scroll_into_view_if_needed(timeout=2000)
                await handle.click(timeout=3000)
            except PlaywrightError:
                return list(found), turns, False
        else:
            await page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        for _ in range(16):
            await asyncio.sleep(0.12)
            if page.url != url or await _count(page) != height:
                break
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=6000)
        except PlaywrightError:
            pass
        await asyncio.sleep(0.15)
        still = still + 1 if len(found) == before else 0
        if still >= 2:
            return list(found), turns, True
    return list(found), turns, False


async def _count(page: Page) -> Any:
    try:
        return await page.evaluate("document.documentElement.scrollHeight")
    except PlaywrightError:
        return None
