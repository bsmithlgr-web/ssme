from __future__ import annotations

import io
import re
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageStat

WIDE, HIGH, GAP = 640, 360, 4
ASK = (
    "{count} numbered pictures from one film. For each number, say in at most eight words what it shows. "
    "Then say which numbers show this: {what}. Answer exactly like this: 1: ... 2: ... MATCH: none, or the numbers"
)


def opened(raw: bytes) -> Image.Image:
    whole = ImageOps.contain(Image.open(io.BytesIO(raw)).convert("RGB"), (WIDE, HIGH))
    frame = Image.new("RGB", (WIDE, HIGH), "black")
    frame.paste(whole, ((WIDE - whole.width) // 2, (HIGH - whole.height) // 2))
    return frame


def tells_nothing(picture: Image.Image, before: Any = None) -> bool:
    small = picture.resize((64, 36)).convert("L")
    if ImageStat.Stat(small).stddev[0] < 6:
        return True
    return before is not None and ImageStat.Stat(ImageChops.difference(small, before.resize((64, 36)).convert("L"))).mean[0] < 2.5


def sheet(pictures: list[Image.Image]) -> bytes:
    rows = (len(pictures) + 1) // 2
    page = Image.new("RGB", (2 * WIDE + 3 * GAP, rows * HIGH + (rows + 1) * GAP), "white")
    for index, picture in enumerate(pictures):
        one = picture.copy()
        draw = ImageDraw.Draw(one)
        draw.rectangle((0, 0, 46, 46), fill="white")
        draw.text((14, 8), str(index + 1), fill="black", font_size=30)
        page.paste(one, (GAP + (index % 2) * (WIDE + GAP), GAP + (index // 2) * (HIGH + GAP)))
    out = io.BytesIO()
    page.save(out, "JPEG", quality=85)
    return out.getvalue()


def read_sheet(said: str, count: int) -> tuple[list[str], list[int]]:
    body, _, tail = said.partition("MATCH")
    told = ["" for _ in range(count)]
    for number, text in re.findall(r"(?:^|\s)\**([1-4])\**\s*[:.)]\s*(.*?)(?=\s\**[1-4]\**\s*[:.)]|$)", body.replace("\n", " ")):
        if int(number) <= count:
            told[int(number) - 1] = text.strip(" *")[:90]
    return told, [] if re.search(r"\bnone\b", tail, re.I) else [int(n) - 1 for n in re.findall(r"[1-4]", tail) if int(n) <= count]
