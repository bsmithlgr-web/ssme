from __future__ import annotations

import ast
import csv
import html
import io
import re
from pathlib import Path
from typing import Any, Iterator, Optional

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_NUMBER = re.compile(r"-?\d+([.,]\d+)?")


def blocks(text: str) -> Iterator[tuple[str, Any]]:
    table: list[list[str]] = []
    for raw in [*text.replace("\r\n", "\n").split("\n"), ""]:
        line = raw.strip()
        if line.startswith("|") and line.endswith("|") and len(line) > 1:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                table.append(cells)
            continue
        if table:
            yield "table", table
            table = []
        if not line or re.fullmatch(r"([-*_])\1{2,}", line):
            continue
        heading = re.match(r"(#{1,4})\s+(.*)", line)
        if heading:
            yield f"h{len(heading[1])}", heading[2]
        elif re.match(r"[-*•]\s+", line):
            yield "bullet", re.sub(r"^[-*•]\s+", "", line)
        elif re.match(r"\d+[.)]\s+", line):
            yield "number", re.sub(r"^\d+[.)]\s+", "", line)
        else:
            yield "text", line


def _runs(paragraph: Any, text: str) -> None:
    for index, piece in enumerate(_BOLD.split(text)):
        if piece:
            paragraph.add_run(piece).bold = index % 2 == 1 or None


def write_docx(path: Path, text: str) -> None:
    from docx import Document
    from docx.shared import Pt

    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    first = True
    for kind, value in blocks(text):
        if kind == "table":
            wide = max(len(row) for row in value)
            table = document.add_table(rows=0, cols=wide, style="Light Grid Accent 1")
            for row in value:
                for cell, content in zip(table.add_row().cells, row):
                    cell.text = _BOLD.sub(r"\1", content)
        elif kind[0] == "h":
            document.add_heading(_BOLD.sub(r"\1", value), level=0 if first and kind == "h1" else int(kind[1]))
        else:
            style = {"bullet": "List Bullet", "number": "List Number"}.get(kind)
            _runs(document.add_paragraph(style=style), value)
        first = False
    document.save(str(path))


def rows_of(text: str) -> list[list[str]]:
    tables = [value for kind, value in blocks(text) if kind == "table"]
    if tables:
        return [row for table in tables for row in table]
    body = "\n".join(line for line in text.strip().split("\n") if line.strip())
    counts = {mark: sum(1 for line in body.split("\n") if mark in line) for mark in ";\t,"}
    mark = max(counts, key=lambda m: counts[m])
    rows = [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(body), delimiter=mark)]
    while len(rows) > 2 and len(rows[0]) == 1 and len(rows[1]) > 1:
        rows.pop(0)
    return rows


FORMULAS = {
    "SOMME": "SUM", "MOYENNE": "AVERAGE", "SI": "IF", "NB": "COUNT", "NBVAL": "COUNTA", "NB.SI": "COUNTIF", "SOMME.SI": "SUMIF",
    "ARRONDI": "ROUND", "RECHERCHEV": "VLOOKUP", "RECHERCHEX": "XLOOKUP", "AUJOURDHUI": "TODAY", "MÉDIANE": "MEDIAN", "MEDIANE": "MEDIAN",
    "ET": "AND", "OU": "OR", "NON": "NOT", "SOMA": "SUM", "MÉDIA": "AVERAGE", "MEDIA": "AVERAGE", "SE": "IF", "SUMA": "SUM", "PROMEDIO": "AVERAGE",
}


def _formula(cell: str) -> str:
    out = re.sub(r"([A-ZÉ][A-ZÉ.]*)(?=\()", lambda m: FORMULAS.get(m[1], m[1]), cell, flags=re.I)
    return re.sub(r";(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)", ",", out)


def _value(cell: str) -> Any:
    if re.fullmatch(r"(SUM|SOMME|SOMA|SUMA|AVERAGE|MOYENNE|MIN|MAX|COUNT|ROUND|ARRONDI|IF|SI)\([^()]*(\([^()]*\)[^()]*)*\)([*/+-][\d.,]+)?", cell.strip(), re.I):
        cell = f"={cell.strip()}"
    if cell.startswith("=") and len(cell) > 1:
        return _formula(cell.upper() if '"' not in cell else cell)
    plain = cell.replace("\u202f", "").replace("\xa0", "").replace(" ", "")
    if _NUMBER.fullmatch(plain) and not re.match(r"-?0\d", plain):
        number = float(plain.replace(",", "."))
        return int(number) if number.is_integer() and "." not in plain and "," not in plain else number
    return cell


_CALL = re.compile(r"\b(SUM|AVERAGE|MIN|MAX|COUNT)\(([^()]*)\)")
_CELL = re.compile(r"\$?([A-Z]{1,3})\$?([1-9]\d*)")


def _sum(text: str) -> float:
    def value(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return value(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = value(node.left), value(node.right)
            for kind, work in ((ast.Add, left.__add__), (ast.Sub, left.__sub__), (ast.Mult, left.__mul__), (ast.Div, left.__truediv__)):
                if isinstance(node.op, kind):
                    return float(work(right))
        raise ValueError("not a plain sum")

    return value(ast.parse(text, mode="eval"))


def computed(path: Path) -> dict[str, float]:
    from openpyxl import load_workbook

    sheet = load_workbook(str(path)).active
    seen: dict[str, float] = {}

    def number(name: str, depth: int) -> Optional[float]:
        held = sheet[name].value
        if isinstance(held, str) and held.startswith("="):
            return solve(name, depth + 1)
        return float(held) if isinstance(held, (int, float)) else None

    def solve(name: str, depth: int = 0) -> float:
        if depth > 20:
            raise ValueError("circular")
        if name in seen:
            return seen[name]

        def call(match: re.Match[str]) -> str:
            found: list[float] = []
            for part in match[2].split(","):
                part = part.strip().replace("$", "")
                if ":" in part:
                    found += [v for row in sheet[part] for c in row if (v := number(c.coordinate, depth)) is not None]
                elif _CELL.fullmatch(part):
                    single = number(part, depth)
                    found += [] if single is None else [single]
                else:
                    found.append(_sum(part))
            total = {"SUM": sum(found), "COUNT": len(found), "MIN": min(found, default=0), "MAX": max(found, default=0)}
            return repr(float(total[match[1]] if match[1] in total else sum(found) / len(found)))

        text = str(sheet[name].value)[1:]
        text = _CALL.sub(call, text)
        text = _CELL.sub(lambda m: repr(number(m[1] + m[2], depth) or 0.0), text)
        seen[name] = _sum(text)
        return seen[name]

    out = {}
    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                try:
                    out[cell.coordinate] = round(solve(cell.coordinate), 6)
                except (ValueError, SyntaxError, ZeroDivisionError, KeyError, TypeError):
                    continue
    return out


def write_xlsx(path: Path, text: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    rows = rows_of(text)
    for row in rows:
        sheet.append([_value(cell) for cell in row])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DCE9F8")
    sheet.freeze_panes = "A2"
    for index in range(max((len(row) for row in rows), default=0)):
        longest = max((len(row[index]) for row in rows if index < len(row) and not row[index].startswith("=")), default=8)
        sheet.column_dimensions[get_column_letter(index + 1)].width = min(max(longest + 3, 10), 60)
    book.save(str(path))


def write_pptx(path: Path, text: str) -> None:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    slide: Any = None
    body: Any = None
    for kind, value in blocks(text):
        clean = _BOLD.sub(r"\1", value) if isinstance(value, str) else value
        if kind in ("h1", "h2") or slide is None:
            opening = slide is None and kind == "h1"
            slide = deck.slides.add_slide(deck.slide_layouts[0 if opening else 1])
            title, body = slide.shapes.title, slide.placeholders[1]
            tops = (Inches(2.2), Inches(1.6), Inches(4.0), Inches(2.0)) if opening else (Inches(0.5), Inches(1.2), Inches(1.9), Inches(5.0))
            title.left, title.width, title.top, title.height = Inches(0.8), Inches(11.7), tops[0], tops[1]
            body.left, body.width, body.top, body.height = Inches(0.8), Inches(11.7), tops[2], tops[3]
            if kind in ("h1", "h2"):
                title.text = clean
                continue
        for line in [" : ".join(row) for row in clean] if kind == "table" else [clean]:
            frame = body.text_frame
            paragraph = frame.paragraphs[0] if not frame.text else frame.add_paragraph()
            paragraph.text = line
            paragraph.font.size = Pt(24)
    for page in deck.slides:
        for shape in [s for s in page.placeholders if s.has_text_frame and not s.text_frame.text.strip()]:
            shape._element.getparent().remove(shape._element)
    deck.save(str(path))


def page_html(text: str) -> str:
    out = []
    for kind, value in blocks(text):
        if kind == "table":
            rows = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>" for row in value)
            out.append(f"<table>{rows}</table>")
            continue
        inner = _BOLD.sub(r"<b>\1</b>", html.escape(value))
        tag = {"bullet": "li", "number": "li", "text": "p"}.get(kind, kind)
        out.append(f"<{tag}>{inner}</{tag}>")
    style = (
        "body{font:12pt/1.55 -apple-system,Helvetica,sans-serif;margin:2.2cm;color:#1d1d1f}h1{font-size:24pt}h2{font-size:16pt}"
        "table{border-collapse:collapse;margin:1em 0}td{border:1px solid #ccc;padding:6px 10px}li{margin-left:1.2em}"
    )
    return f"<!doctype html><meta charset=utf-8><style>{style}</style>{''.join(out)}"


class Unreadable(ValueError):
    pass


IWORK = {".numbers", ".key", ".pages"}


def iwork_pictures(path: Path, most: int = 4) -> list[bytes]:
    import zipfile

    try:
        with zipfile.ZipFile(path) as box:
            names = box.namelist()
            slides = [name for name in names if re.search(r"(^|/)Data/st-[^/]+\.jpe?g$", name)] if path.suffix.lower() == ".key" else []
            chosen = slides[:most] if len(slides) > 1 else [name for name in names if name.endswith("preview.jpg")][:1]
            return [box.read(name) for name in chosen]
    except (OSError, zipfile.BadZipFile):
        return []


def read_text(path: Path, limit: int = 12000) -> str:
    try:
        return _read_text(path, limit)
    except OSError:
        raise
    except Exception as exc:
        raise Unreadable(f"{path.name} is damaged, protected or not really a {path.suffix or 'text'} file") from exc


def _read_text(path: Path, limit: int) -> str:
    kind = path.suffix.lower()
    if kind == ".docx":
        from docx import Document

        document = Document(str(path))
        parts = [p.text for p in document.paragraphs]
        parts += [" | ".join(cell.text for cell in row.cells) for table in document.tables for row in table.rows]
        return "\n".join(parts)[:limit]
    if kind == ".xlsx":
        from openpyxl import load_workbook

        out = []
        for sheet in load_workbook(str(path)).worksheets:
            out.append(f"[{sheet.title}]")
            for row in sheet.iter_rows(max_row=min(sheet.max_row, 400)):
                line = " | ".join(f"{c.coordinate}: {c.value}" for c in row if c.value is not None)
                out += [line] if line else []
        values = computed(path)
        if values:
            out.append("computed: " + ", ".join(f"{cell} = {value:g}" for cell, value in values.items()))
        return "\n".join(out)[:limit]
    if kind == ".pptx":
        from pptx import Presentation

        slides = list(enumerate(Presentation(str(path)).slides, 1))
        return f"{len(slides)} slides in all\n" + "\n".join(f"[{i}] " + " / ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame) for i, slide in slides)[:limit]
    if kind == ".pdf":
        from pypdf import PdfReader

        pages = PdfReader(str(path)).pages
        out = [f"{len(pages)} pages in all"]
        for number, page in enumerate(pages, 1):
            out.append(f"[{number}] {page.extract_text()}")
            if sum(map(len, out)) > limit:
                break
        return "\n".join(out)[:limit]
    data = path.read_bytes()[: limit * 4]
    if b"\0" in data[:2000]:
        raise ValueError("this file does not hold text")
    return data.decode("utf-8", "replace")[:limit]


def _swap(paragraph: Any, old: str, new: str) -> int:
    count = paragraph.text.count(old)
    if not count:
        return 0
    if sum(run.text.count(old) for run in paragraph.runs) == count:
        for run in paragraph.runs:
            run.text = run.text.replace(old, new)
    else:
        whole = paragraph.text.replace(old, new)
        for index, run in enumerate(paragraph.runs):
            run.text = whole if index == 0 else ""
    return count


def _heading_before(paragraph: Any) -> str:
    from docx.text.paragraph import Paragraph

    node = paragraph._p
    while node is not None:
        if node.tag.endswith("}p"):
            style = Paragraph(node, paragraph._parent).style
            if style is not None and re.fullmatch(r"Heading [1-9]", style.name or ""):
                return str(style.name)
        node = node.getprevious()
    return ""


def _spread(document: Any, paragraph: Any) -> None:
    from copy import deepcopy

    from docx.text.paragraph import Paragraph

    if "\n" not in paragraph.text:
        return
    lines = [line.strip() for line in paragraph.text.split("\n")]
    known = {style.name for style in document.styles}
    title = _heading_before(paragraph)
    look = deepcopy(paragraph.runs[0]._r.rPr) if paragraph.runs and paragraph.runs[0]._r.rPr is not None else None
    for index, run in enumerate(paragraph.runs):
        run.text = lines[0] if index == 0 else ""
    last = paragraph
    rest = [line for line in lines[1:] if line]
    for index, line in enumerate(rest):
        node = deepcopy(paragraph._p)
        for child in list(node):
            if not child.tag.endswith("}pPr"):
                node.remove(child)
        last._p.addnext(node)
        made = Paragraph(node, paragraph._parent)
        marked = re.match(r"(#{1,4})\s+(.*)", line)
        bullet = re.match(r"[-•*]\s+(.*)", line)
        lonely = title and index + 1 < len(rest) and len(line) < 60 and not re.search(r"[.!?:;,]$", line) and not bullet
        style = f"Heading {len(marked[1])}" if marked else "List Bullet" if bullet else title if lonely else ""
        text = marked[2] if marked else bullet[1] if bullet else line
        if style in known:
            made.style = document.styles[style]
        _runs(made, text)
        if style not in known and look is not None:
            for run in made.runs:
                strong = run.bold
                if run._r.rPr is not None:
                    run._r.remove(run._r.rPr)
                run._r.insert(0, deepcopy(look))
                if strong:
                    run.bold = True
        last = made


def _texts(shapes: Any) -> Iterator[Any]:
    for shape in shapes:
        if shape.has_text_frame:
            yield from shape.text_frame.paragraphs
        if getattr(shape, "has_table", False) and shape.has_table:
            yield from (p for r in shape.table.rows for c in r.cells for p in c.text_frame.paragraphs)
        if getattr(shape, "shapes", None) is not None:
            yield from _texts(shape.shapes)


def change(path: Path, old: str, new: str) -> int:
    kind = path.suffix.lower()
    if kind == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(str(path))
        cells = re.findall(r"(?:^|[|\n])\s*([A-Z]{1,3}[1-9]\d{0,6})\s*[:=]\s*([^|\n]*)", new)
        if cells and re.match(r"\s*[A-Z]{1,3}[1-9]\d{0,6}\s*([:=]|$)", old):
            changed = 0
            for name, held in cells:
                value = _value(held.strip())
                if book.active[name].value != value:
                    book.active[name] = value
                    changed += 1
            if changed:
                book.save(str(path))
            return changed
        named = re.fullmatch(r"(?:.*!)?\$?([A-Z]{1,3})\$?([1-9]\d{0,6})(?:\s*[:=].*)?", old.strip(), re.I | re.S)
        cell = (named[1] + named[2]).upper() if named else ""
        new = re.sub(rf"^{cell}\s*[:=]\s*(?=.)", "", new.strip(), flags=re.I) if cell else new
        count = 0
        if re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,6}", cell):
            book.active[cell] = _value(new)
            count = 1
        else:
            for row in (row for sheet in book.worksheets for row in sheet.iter_rows()):
                for item in row:
                    if isinstance(item.value, str) and old in item.value or str(item.value) == old:
                        item.value = _value(str(item.value).replace(old, new))
                        count += 1
        if count:
            book.save(str(path))
        return count
    if kind in (".docx", ".pptx"):
        if kind == ".docx":
            from docx import Document

            document: Any = Document(str(path))
            paragraphs = [*document.paragraphs, *(p for t in document.tables for r in t.rows for c in r.cells for p in c.paragraphs)]
        else:
            from pptx import Presentation

            document = Presentation(str(path))
            paragraphs = [p for slide in document.slides for p in _texts(slide.shapes)]
        count = sum(_swap(p, old, new) for p in paragraphs)
        if count and kind == ".docx" and "\n" in new:
            for paragraph in paragraphs:
                _spread(document, paragraph)
        if count:
            document.save(str(path))
        return count
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count:
        path.write_text(text.replace(old, new), encoding="utf-8")
    return count


WRITERS = {".docx": write_docx, ".xlsx": write_xlsx, ".pptx": write_pptx}
