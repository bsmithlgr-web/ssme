from __future__ import annotations

import math
import re
import shutil
import subprocess
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

MOST = 5200


def _tone(color: Any) -> str:
    try:
        value = getattr(color, "rgb", None)
    except AttributeError:
        return ""
    return str(value)[-6:] if value is not None and "type" not in str(value) else ""


def _spans(rows: list[int]) -> str:
    parts: list[list[int]] = []
    for row in rows:
        if parts and row == parts[-1][1] + 1:
            parts[-1][1] = row
        else:
            parts.append([row, row])
    told = ",".join(f"{a}" if a == b else f"{a}-{b}" for a, b in parts[:24])
    return told if len(parts) <= 24 else f"{told} … {len(rows)} in all"


def gaps(sheet: Any) -> list[str]:
    found: list[str] = []
    heads: dict[int, str] = {}
    for row in sheet.iter_rows(max_row=min(sheet.max_row, 2000), max_col=40):
        filled = [c for c in row if c.value is not None]
        if len(filled) >= 2 and all(isinstance(c.value, str) and not c.value.startswith("=") for c in filled):
            heads = {c.column: str(c.value) for c in filled}
        elif not filled:
            heads = {}
        elif len(heads) >= 2 and len(filled) >= 2:
            found += [f"{c.coordinate} (under {heads[c.column][:24]})" for c in row if c.column in heads and c.value is None and type(c).__name__ != "MergedCell"]
    return found


def _marks(cells: list[Any], tell: Any) -> str:
    seen: dict[str, list[str]] = {}
    for cell in cells:
        mark = tell(cell)
        if mark:
            seen.setdefault(mark, []).append(cell.coordinate)
    parts = []
    for mark, places in sorted(seen.items(), key=lambda row: len(row[1]))[:3]:
        parts.append(f"{mark} " + ("everywhere" if len(places) == len(cells) > 2 else ", ".join(places[:4]) + (f" … {len(places)} cells" if len(places) > 4 else "")))
    return ", ".join(parts)


def _ink(cell: Any) -> str:
    tone = _tone(cell.font.color) if cell.font is not None and cell.font.color is not None else ""
    return f"#{tone}" if tone and tone != "000000" else ""


def _around(sheet: Any) -> Iterator[str]:
    view = sheet.sheet_view
    page = sheet.page_setup
    facts = [
        ("zoom", f"{view.zoomScale}%" if view.zoomScale else None),
        ("frozen at", sheet.freeze_panes),
        ("filter on", sheet.auto_filter.ref),
        ("pictures", len(sheet._images) or None),
        ("printed on", f"{page.fitToWidth or 0}×{page.fitToHeight or 0} pages" if sheet.sheet_properties.pageSetUpPr and sheet.sheet_properties.pageSetUpPr.fitToPage else None),
    ]
    told = [f"{name} {value}" for name, value in facts if value]
    if told:
        yield "  " + ", ".join(told)
    if sheet.merged_cells.ranges:
        yield "  merged: " + ", ".join(str(r) for r in list(sheet.merged_cells.ranges)[:12])
    for rule in sheet.data_validations.dataValidation[:6]:
        yield f"  data validation on {rule.sqref}: {rule.type} {rule.formula1 or ''}"
    for area in list(sheet.conditional_formatting)[:6]:
        yield f"  conditional format on {area.sqref}: " + ", ".join(f"{r.type} {r.operator or ''} {' '.join(r.formula or [])}".strip() for r in area.rules[:3])
    for chart in sheet._charts[:6]:
        place = getattr(getattr(chart.anchor, "_from", None), "row", None)
        series = [str(getattr(getattr(s.val, "numRef", None), "f", "")) for s in getattr(chart, "series", [])]
        way = {"col": " upright", "bar": " lying"}.get(str(getattr(chart, "barDir", "")), "")
        yield f"  chart {type(chart).__name__}{way} near row {(place or 0) + 1}, {len(series)} series: {', '.join(series[:4])}"
    for pivot in sheet._pivots[:4]:
        yield f"  pivot table «{pivot.name}» at {pivot.location.ref}"
    columns = [k for k, d in sheet.column_dimensions.items() if d.hidden]
    rows = sorted(int(k) for k, d in sheet.row_dimensions.items() if d.hidden)
    if columns:
        yield f"  hidden columns: {', '.join(columns)}"
    if rows:
        yield f"  hidden rows ({len(rows)}): {_spans(rows)}"
    left = gaps(sheet)
    if left:
        yield f"  still empty inside a table: {', '.join(left[:12])}" + (f" … {len(left)} cells" if len(left) > 12 else "")


def _sheet(sheet: Any) -> Iterator[str]:
    yield f"sheet «{sheet.title}» {sheet.dimensions}" + ("" if sheet.sheet_state == "visible" else f" ({sheet.sheet_state})")
    heads = [f"{c.coordinate}={str(c.value)[:28]}" for c in next(sheet.iter_rows(min_row=1, max_row=1), ()) if c.value is not None]
    if heads:
        yield "  first row: " + ", ".join(heads[:24])
    yield from _around(sheet)
    for column in list(sheet.iter_cols(min_row=2, max_row=min(sheet.max_row, 3000)))[:24]:
        filled = [c for c in column if c.value is not None]
        if not filled:
            continue
        kinds = Counter("formula" if isinstance(c.value, str) and c.value.startswith("=") else type(c.value).__name__ for c in filled)
        formats = Counter(c.number_format for c in filled if c.number_format != "General")
        empty = [c.row for c in column if c.value is None]
        notes = [", ".join(f"{n} {k}" for k, n in kinds.most_common(3))]
        first = next((c for c in filled if isinstance(c.value, str) and c.value.startswith("=")), None)
        looks = [
            ("empty rows", _spans(empty) if empty else ""),
            ("such as", f"{first.coordinate} {str(first.value)[:70]}" if first is not None else ""),
            ("format", " / ".join(k[:40] for k, _ in formats.most_common(2))),
            ("background", _marks(filled, lambda c: f"#{_tone(c.fill.fgColor)}" if c.fill is not None and c.fill.fill_type and _tone(c.fill.fgColor) else "")),
            ("font colour", _marks(filled, _ink)),
            ("bold", _marks(filled, lambda c: "bold" if c.font is not None and c.font.bold else "").replace("bold ", "")),
        ]
        yield f"  column {column[0].column_letter}: " + "; ".join([*notes, *(f"{name} {value}" for name, value in looks if value)])


def _xlsx(path: Path) -> Iterator[str]:
    from openpyxl import load_workbook

    book = load_workbook(path)
    for sheet in book.worksheets[:8]:
        yield from _sheet(sheet)


def _said(run: Any) -> str:
    font = run.font
    marks = [name for name in ("bold", "italic", "underline") if getattr(font, name, None)]
    marks += [f"{font.size.pt:g}pt"] if font.size else []
    marks += [str(font.name)] if font.name else []
    tone = _tone(getattr(font, "color", None)) if getattr(getattr(font, "color", None), "type", None) else ""
    return " ".join([*marks, *([f"#{tone}"] if tone else [])])


def _paragraph(item: Any, limit: int = 70) -> str:
    looks = Counter(look for run in item.runs if run.text.strip() for look in [_said(run)] if look)
    notes = [str(item.alignment).split(" ")[0].lower()] if item.alignment is not None else []
    spacing = getattr(getattr(item, "paragraph_format", item), "line_spacing", None)
    notes += [f"line spacing {spacing:g}" if isinstance(spacing, float) else f"line spacing {spacing.pt:g}pt"] if spacing else []
    notes += [" / ".join(look for look, _ in looks.most_common(3))] if looks else []
    return f"«{item.text[:limit]}»" + (f" [{'; '.join(notes)}]" if notes else "")


def _docx(path: Path) -> Iterator[str]:
    from docx import Document

    document = Document(str(path))
    base = document.styles["Normal"].font if "Normal" in [s.name for s in document.styles] else None
    if base is not None:
        yield f"default font {base.name or 'theme'} {f'{base.size.pt:g}pt' if base.size else ''}".strip()
    yield f"{len(document.paragraphs)} paragraphs, {len(document.tables)} tables, {len(document.inline_shapes)} pictures, {len(document.sections)} sections"
    for index, item in enumerate(document.paragraphs[:70]):
        style = "" if item.style is None or item.style.name == "Normal" else f" ({item.style.name})"
        yield f"  p{index}{style} {_paragraph(item)}" if item.text.strip() else f"  p{index}{style} empty"
    for index, table in enumerate(document.tables[:6]):
        yield f"  table {index}: {len(table.rows)}×{len(table.columns)}, first row " + " | ".join(c.text[:20] for c in table.rows[0].cells[:8])
    for index, section in enumerate(document.sections[:3]):
        for name in ("header", "footer"):
            text = " ".join(p.text for p in getattr(section, name).paragraphs).strip()
            if text:
                yield f"  {name} {index}: «{text[:80]}»"


def _shape(shape: Any, label: str, deep: int, frame: tuple[int, int]) -> Iterator[str]:
    box = ""
    if shape.left is not None and shape.width is not None:
        box = f" at {shape.left / 360000:.1f},{shape.top / 360000:.1f} cm size {shape.width / 360000:.1f}×{shape.height / 360000:.1f}"
        if deep == 1 and (shape.left < -9000 or shape.top < -9000 or shape.left + shape.width > frame[0] + 9000 or shape.top + shape.height > frame[1] + 9000):
            box += " (goes past the edge)"
    kind = f"placeholder {str(shape.placeholder_format.type).split(' ')[0].lower()}" if shape.is_placeholder else str(shape.shape_type).split(" ")[0].lower()
    if kind not in ("picture", "group") and shape._element.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}blip") is not None:
        kind += " filled with a picture"
    text = ""
    if shape.has_text_frame and shape.text_frame.text.strip():
        rows = [p for p in shape.text_frame.paragraphs if p.text.strip()]
        text = " " + " ⏎ ".join(_paragraph(p, 40) for p in rows[:4]) + (f" … {len(rows)} paragraphs" if len(rows) > 4 else "")
    if getattr(shape, "has_table", False) and shape.has_table:
        text = f" table {len(shape.table.rows)}×{len(shape.table.columns)}"
    yield f"{'  ' * deep}shape {label} «{shape.name}» {kind}{box}{text}"
    if deep < 3:
        for index, child in enumerate(getattr(shape, "shapes", ()) or ()):
            yield from _shape(child, f"{label}.{index}", deep + 1, frame)


def _pptx(path: Path) -> Iterator[str]:
    from pptx import Presentation

    show = Presentation(str(path))
    frame = (int(show.slide_width or 0), int(show.slide_height or 0))
    yield f"{len(show.slides)} slides, {frame[0] / 360000:.1f} × {frame[1] / 360000:.1f} cm. A picture people see may sit inside a group."
    for number, slide in enumerate(show.slides, 1):
        yield f"slide {number} (layout {slide.slide_layout.name})" + (" with notes" if slide.has_notes_slide else "")
        written = [(shape.top, shape.left, str(index)) for index, shape in enumerate(slide.shapes) if shape.has_text_frame and shape.text_frame.text.strip() and shape.top is not None]
        seen = [label for _, _, label in sorted(written)]
        if len(seen) > 1 and seen != [label for _, _, label in written]:
            yield f"  texts as the eye meets them, from top to bottom: shapes {', '.join(seen)}"
        for index, shape in enumerate(slide.shapes):
            yield from _shape(shape, str(index), 1, frame)


_CELL = re.compile(r"(?<![A-Za-z$!'\d])([A-Z]{1,3})(\d{1,7})(?![\d(A-Za-z])")


def _pattern(cells: list[Any]) -> str:
    seen = Counter(
        _CELL.sub(lambda m, row=cell.row: f"{m[1]}[{int(m[2]) - row:+d}]", cell.value) for cell in cells if isinstance(cell.value, str) and cell.value.startswith("=")
    )
    if sum(seen.values()) < 3:
        return ""
    common, count = seen.most_common(1)[0]
    return common if count >= 0.8 * sum(seen.values()) else "mixed"


def natures(path: Path) -> dict[str, tuple[str, str, str]]:
    if path.suffix.lower() != ".xlsx":
        return {}
    from openpyxl import load_workbook

    found: dict[str, tuple[str, str, str]] = {}
    for sheet in load_workbook(path).worksheets[:8]:
        for column in list(sheet.iter_cols(max_row=min(sheet.max_row, 400)))[:40]:
            cells = [c for c in column if c.value is not None]
            if len(cells) > 2 and isinstance(cells[0].value, str):
                kinds = Counter(type(c.value).__name__ for c in cells[1:])
                formats = Counter(c.number_format for c in cells[1:])
                look = (kinds.most_common(1)[0][0], formats.most_common(1)[0][0], _pattern(cells[1:]))
                found.setdefault(f"{sheet.title} «{cells[0].value[:40]}»", look)
    return found


def drift(before: dict[str, tuple[str, str, str]], after: dict[str, tuple[str, str, str]]) -> list[str]:
    told = []
    for name, (kind, look, pattern) in before.items():
        now = after.get(name)
        if now is None:
            told.append(f"{name} is no longer there")
        elif now[0] != kind and "str" not in (kind, now[0]):
            told.append(f"{name} held {kind} and now reads as {now[0]}: its number format was {look}, it is {now[1]}")
        elif now[1] != look:
            told.append(f"{name} had the number format {look}, now {now[1]}")
        elif pattern not in ("", "mixed") and now[2] == "mixed":
            told.append(f"{name} had formulas that read their own row, and now they read other rows: when rows move, write each formula again for its new row")
    return told[:8]


SOUNDS = frozenset({".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"})


def _heard(path: Path) -> Iterator[str]:
    tool = shutil.which("ffmpeg")
    if tool is None:
        return
    about = subprocess.run([tool, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=20).stderr
    long = re.search(r"Duration: (\d+):(\d+):([\d.]+)", about)
    if long is None:
        yield "not a readable sound or video"
        return
    seconds = int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3])
    yield f"length {seconds:.2f} seconds"
    for kind, told in re.findall(r"Stream #\S+: (Video|Audio): ([^\n]+)", about):
        yield f"  {kind.lower()}: {re.sub(r'[(].*?[)]', '', told)[:140]}"
    if "Audio:" not in about:
        yield "  no sound"
        return
    raw = subprocess.run([tool, "-loglevel", "error", "-t", "1800", "-i", str(path), "-vn", "-ac", "1", "-ar", "4000", "-f", "s16le", "-"], capture_output=True, timeout=40).stdout
    wave = memoryview(raw[: len(raw) // 2 * 2]).cast("h")
    parts = max(1, min(30, round(seconds)))
    step = max(1, len(wave) // parts)
    levels = []
    for index in range(parts):
        piece = wave[index * step : (index + 1) * step]
        power = sum(v * v for v in piece) / max(len(piece), 1)
        levels.append(20 * math.log10(max(math.sqrt(power) / 32768, 1e-5)))
    yield f"  loudness in dB, every {seconds / parts:.1f} s: " + " ".join(f"{level:.0f}" for level in levels)
    quiet = [f"{i * seconds / parts:.0f}-{(i + 1) * seconds / parts:.0f} s" for i, level in enumerate(levels) if level < -55]
    if quiet:
        yield "  silent at " + ", ".join(quiet[:10])


def _pdf(path: Path) -> Iterator[str]:
    from pypdf import PdfReader

    book = PdfReader(str(path))
    yield f"{len(book.pages)} pages"
    for number, page in enumerate(book.pages[:40], 1):
        words = " ".join((page.extract_text() or "").split())[:70]
        yield f"  page {number}: {float(page.mediabox.width):.0f}×{float(page.mediabox.height):.0f} pt" + (f" «{words}»" if words else " no text")


READERS = {".pdf": _pdf, ".xlsx": _xlsx, ".docx": _docx, ".pptx": _pptx, **dict.fromkeys(SOUNDS, _heard)}


def _cut(lines: Iterable[str], limit: int) -> str:
    kept: list[str] = []
    room = limit
    for line in lines:
        room -= len(line) + 1
        if room < 0:
            kept.append("  […]")
            break
        kept.append(line)
    return "\n".join(kept)


def structure(path: Path, limit: int = MOST) -> str:
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        return ""
    try:
        return _cut(reader(path), limit)
    except Exception as exc:
        return f"structure not readable: {type(exc).__name__}"
