from __future__ import annotations

import asyncio
import io
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from runtime.files.hand import FileTrouble

PLACES = ("/Applications/LibreOffice.app/Contents/MacOS/soffice", "/usr/bin/soffice", "/usr/local/bin/soffice")
SECONDS = 90.0
FORMS = {
    "xlsx": "xlsx:Calc MS Excel 2007 XML",
    "docx": "docx:MS Word 2007 XML",
    "pptx": "pptx:Impress MS PowerPoint 2007 XML",
    "csv": "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,false",
    "txt": "txt:Text (encoded):UTF8",
}
OFFICE = frozenset({".xlsx", ".xls", ".ods", ".csv", ".docx", ".doc", ".odt", ".rtf", ".pptx", ".ppt", ".odp"})
MADE = frozenset({"pdf", "xlsx", "docx", "pptx", "ods", "odt", "odp", "csv", "txt", "html", "rtf", "png", "jpg", "svg"})


def program() -> Optional[str]:
    return next((place for place in PLACES if Path(place).is_file()), None) or shutil.which("soffice")


def drawn(pdf: Path, first: int = 0, most: int = 4, wide: int = 1000) -> list[bytes]:
    import pypdfium2 as pdfium

    book = pdfium.PdfDocument(str(pdf))
    try:
        out = []
        for index in range(first, min(first + most, len(book))):
            page = book[index]
            picture = page.render(scale=wide / page.get_width()).to_pil().convert("RGB")
            made = io.BytesIO()
            picture.save(made, "JPEG", quality=85)
            out.append(made.getvalue())
        return out
    finally:
        book.close()


PICTURES = frozenset({"png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "gif"})


def redrawn(path: Path, target: Path) -> Path:
    from PIL import Image, ImageOps

    with Image.open(path) as picture:
        picture = ImageOps.exif_transpose(picture)
        if target.suffix.lower() in (".jpg", ".jpeg", ".bmp") and picture.mode not in ("RGB", "L"):
            layer = picture.convert("RGBA")
            sheet = Image.new("RGB", layer.size, (255, 255, 255))
            sheet.paste(layer, mask=layer.getchannel("A"))
            picture = sheet
        picture.save(target, **({"quality": 95} if target.suffix.lower() in (".jpg", ".jpeg", ".webp") else {}))
    return target


class Office:
    def __init__(self, home: Path) -> None:
        self._profile = home / "office"
        self._one = asyncio.Lock()

    @staticmethod
    def ready() -> bool:
        return program() is not None

    async def convert(self, path: Path, kind: str, folder: Path) -> Path:
        if path.suffix.lower().lstrip(".") in PICTURES and kind in PICTURES:
            return await asyncio.to_thread(redrawn, path, folder / f"{path.stem}.{kind}")
        tool = program()
        if tool is None:
            raise FileTrouble("LibreOffice is not installed on this computer")
        async with self._one:
            process = await asyncio.create_subprocess_exec(
                tool, "--headless", "--norestore", f"-env:UserInstallation=file://{self._profile}", "--convert-to", FORMS.get(kind, kind), "--outdir", str(folder), str(path),
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            )
            try:
                said, _ = await asyncio.wait_for(process.communicate(), SECONDS)
            except BaseException:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                raise
        made = next(iter(sorted(folder.glob(f"{path.stem}*.{kind}"))), None)
        if made is None:
            raise FileTrouble(f"{path.name} could not become {kind}: {said.decode('utf-8', 'replace').strip()[-160:]}")
        return made

    async def pages(self, path: Path, first: int = 0, most: int = 4) -> list[bytes]:
        with tempfile.TemporaryDirectory(prefix="ssme-pages-") as folder:
            pdf = path if path.suffix.lower() == ".pdf" else await self.convert(path, "pdf", Path(folder))
            return await asyncio.to_thread(drawn, pdf, first, most)

    async def values(self, path: Path) -> dict[str, dict[str, object]]:
        from openpyxl import load_workbook

        with tempfile.TemporaryDirectory(prefix="ssme-values-") as folder:
            made = await self.convert(path, "xlsx", Path(folder))
            book = load_workbook(made, data_only=True)
            return {s.title: {c.coordinate: c.value for r in s.iter_rows(max_row=400, max_col=40) for c in r if c.value is not None} for s in book.worksheets[:6]}
