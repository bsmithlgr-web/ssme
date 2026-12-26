from __future__ import annotations

import re
import unicodedata

_MONTHS = {
    name: number
    for number, names in enumerate(
        ("janvier january enero jan janv", "fevrier february febrero feb fevr", "mars march marzo mar", "avril april abril apr avr", "mai may mayo", "juin june junio jun", "juillet july julio jul juil", "aout august agosto aug", "septembre september septiembre sep sept", "octobre october octubre oct", "novembre november noviembre nov", "decembre december diciembre dec"), 1
    )
    for name in names.split()
}


def as_field(text: str, kind: str) -> str:
    said = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()
    clock = re.search(r"\b(\d{1,2})\s*[h:]\s*(\d{2})?\b", said)
    hour = f"{int(clock[1]):02}:{clock[2] or '00'}" if clock and int(clock[1]) < 24 else ""
    if kind == "time":
        return hour
    if kind == "color":
        found = re.search(r"#[0-9a-f]{6}\b", said)
        return found[0] if found else ""
    day = month = year = 0
    if found := re.search(r"\b(\d{4})-(\d{1,2})(?:-(\d{1,2}))?\b", said):
        year, month, day = int(found[1]), int(found[2]), int(found[3] or 1)
    elif found := re.search(r"\b(\d{1,2})[/. -](\d{1,2})[/. -](\d{4})\b", said):
        day, month, year = int(found[1]), int(found[2]), int(found[3])
    elif found := re.search(r"\b(?:(\d{1,2})(?:er|st|nd|rd|th)?\s+(?:de\s+)?)?([a-z]+)\.?(?:\s+(\d{1,2})(?:st|nd|rd|th)?,)?\s+(?:de\s+)?(\d{4})\b", said):
        day, month, year = int(found[1] or found[3] or 1), _MONTHS.get(found[2], 0), int(found[4])
    if not (1 <= month <= 12 and 1 <= day <= 31 and year > 1000):
        return ""
    date = f"{year:04}-{month:02}-{day:02}"
    return {"date": date, "month": date[:7], "datetime-local": f"{date}T{hour or '00:00'}"}.get(kind, "")


FIELD_JS = """([x, y, value]) => {
  let e = x === null ? document.activeElement : document.elementFromPoint(x, y);
  while (e && e.shadowRoot) { const i = x === null ? e.shadowRoot.activeElement : e.shadowRoot.elementFromPoint(x, y); if (!i || i === e) break; e = i; }
  if (e && e.tagName === 'LABEL' && e.control) e = e.control;
  if (!e || e.tagName !== 'INPUT' || !['date', 'month', 'time', 'datetime-local', 'color'].includes(e.type)) return null;
  if (value === null) return { kind: e.type, min: e.min, max: e.max };
  if (e.disabled || e.readOnly) return { kind: e.type, now: e.value };
  e.focus();
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(e, value);
  e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true }));
  return { kind: e.type, now: e.value };
}"""
