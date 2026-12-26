from __future__ import annotations

import base64
import colorsys
import io
from dataclasses import dataclass
from typing import Optional

from PIL import Image

SIDE = 96


@dataclass(frozen=True)
class AppIcon:
    png_b64: str
    tint: str


def tint_of(image: Image.Image) -> str:
    small = image.convert("RGBA").resize((24, 24))
    families: dict[int, list[float]] = {}
    grey, solid = 0.0, 0.0
    for red, green, blue, alpha in small.getdata():
        grey += (0.299 * red + 0.587 * green + 0.114 * blue) * alpha / 255
        solid += alpha / 255
        hue, light, colour = colorsys.rgb_to_hls(red / 255, green / 255, blue / 255)
        share = (alpha / 255) * colour * (1.0 - abs(2 * light - 1.0))
        held = families.setdefault(int(hue * 12) % 12, [0.0, 0.0, 0.0, 0.0])
        for index, part in enumerate((red, green, blue, 1.0)):
            held[index] += share * part
    if sum(held[3] for held in families.values()) < 6.0:
        return "#5CB8FF" if solid < 40 else "#{0:02X}{0:02X}{0:02X}".format(int(grey / solid))
    main = max(families, key=lambda name: families[name][3] + 0.5 * sum(families.get((name + step) % 12, [0.0] * 4)[3] for step in (-1, 1)))
    near = [families[name] for name in ((main - 1) % 12, main, (main + 1) % 12) if name in families]
    weight = sum(held[3] for held in near)
    total = [sum(held[index] for held in near) for index in range(3)]
    return "#" + "".join(f"{int(t / weight):02X}" for t in total)


def read_icon(raw: bytes) -> Optional[AppIcon]:
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.width * source.height > 4_000_000:
                return None
            image = source.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    image.thumbnail((SIDE, SIDE))
    out = io.BytesIO()
    image.save(out, "PNG")
    return AppIcon(base64.standard_b64encode(out.getvalue()).decode("ascii"), tint_of(image))


def small_view(jpeg: bytes) -> str:
    with Image.open(io.BytesIO(jpeg)) as source:
        source.draft("RGB", (640, 400))
        image = source.convert("RGB")
    image.thumbnail((660, 412))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=74)
    return base64.standard_b64encode(out.getvalue()).decode("ascii")
