from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any


def about(path: str) -> dict[str, Any]:
    told = subprocess.run(["ffmpeg", "-hide_banner", "-i", path], capture_output=True, text=True).stderr
    long = re.search(r"Duration: (\d+):(\d+):([\d.]+)", told)
    if long is None:
        return {}
    seconds = f"{int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3]):.6f}"
    rate = re.search(r"bitrate: (\d+) kb/s", told)
    kind = re.search(r"Input #0, ([^:]+?), from", told)
    shape = {"filename": path, "nb_streams": 0, "format_name": kind[1] if kind else "", "duration": seconds, "size": str(os.path.getsize(path)), "bit_rate": f"{rate[1]}000" if rate else "0"}
    streams: list[dict[str, Any]] = []
    for index, name, rest in re.findall(r"Stream #0:(\d+)\S*: (Video|Audio): ([^\n]+)", told.split("Output #")[0]):
        one: dict[str, Any] = {"index": int(index), "codec_name": re.split(r"[ ,(]", rest)[0], "codec_type": name.lower()}
        if name == "Video":
            sides, speed = re.search(r"\b(\d{2,5})x(\d{2,5})\b", rest), re.search(r"([\d.]+) fps", rest)
            colour = re.search(r", (yuv\w+|rgb\w+|gray\w*|gbr\w+)", rest)
            fps = float(speed[1]) if speed else 0.0
            ratio = f"{int(fps)}/1" if fps == int(fps) else f"{round(fps * 1001)}/1001"
            one |= {"width": int(sides[1]) if sides else 0, "height": int(sides[2]) if sides else 0, "pix_fmt": colour[1] if colour else "", "r_frame_rate": ratio, "avg_frame_rate": ratio, "nb_frames": str(round(fps * float(seconds)))}
        else:
            pace = re.search(r"(\d+) Hz, (\w+|\d+ channels)", rest)
            count = {"mono": 1, "stereo": 2, "5": 6, "7": 8}.get(pace[2], 1) if pace else 0
            one |= {"sample_rate": pace[1] if pace else "0", "channels": count, "channel_layout": pace[2] if pace else ""}
        own = re.search(r"(\d+) kb/s", rest)
        streams.append(one | {"duration": seconds, "bit_rate": f"{own[1]}000" if own else "0"})
    return {"streams": streams, "format": shape | {"nb_streams": len(streams)}}


def main(given: list[str]) -> int:
    options: dict[str, str] = {}
    flags, path, i = set(), "", 0
    while i < len(given):
        word = given[i].lstrip("-")
        if given[i].startswith("-") and word in ("v", "loglevel", "show_entries", "of", "print_format", "select_streams", "i"):
            options[{"print_format": "of"}.get(word, word)] = given[i + 1] if i + 1 < len(given) else ""
            i += 1
        elif given[i].startswith("-"):
            flags.add(word)
        else:
            path = given[i]
        i += 1
    path = path or options.get("i", "")
    if not os.path.isfile(path):
        print(f"{path}: No such file or directory", file=sys.stderr)
        return 1
    facts = about(path)
    if not facts:
        print(f"{path}: Invalid data found when processing input", file=sys.stderr)
        return 1
    chosen, _, number = options.get("select_streams", "").partition(":")
    kind = {"v": "video", "a": "audio"}.get(chosen)
    if kind:
        facts["streams"] = [s for s in facts["streams"] if s["codec_type"] == kind][int(number or 0) : (int(number) + 1 if number else None)]
    wanted: dict[str, list[str]] = {}
    for part in filter(None, options.get("show_entries", "").split(":")):
        section, _, names = part.partition("=")
        wanted[{"stream": "streams"}.get(section, section)] = [n for n in names.split(",") if n]
    if not wanted:
        wanted = {k: [] for k, flag in (("streams", "show_streams"), ("format", "show_format")) if flag in flags} or {"streams": [], "format": []}
    kept: dict[str, Any] = {}
    for section, names in wanted.items():
        rows = facts.get(section, {})
        pick = lambda row: {k: v for k, v in row.items() if not names or k in names}
        kept[section] = [pick(r) for r in rows] if isinstance(rows, list) else pick(rows)
    form = options.get("of", "default")
    if form.startswith("json"):
        print(json.dumps(kept, indent=4))
        return 0
    bare = bool(re.search(r"(nk|nokey)=1", form)) or form.startswith("csv")
    for section, rows in kept.items():
        for row in rows if isinstance(rows, list) else [rows]:
            if form.startswith("csv"):
                print(",".join(([] if re.search(r"p(rint_section)?=0", form) else [section.rstrip("s")]) + [str(v) for v in row.values()]))
                continue
            if not re.search(r"(nw|noprint_wrappers)=1", form):
                print(f"[{section.rstrip('s').upper()}]")
            for key, value in row.items():
                print(value if bare else f"{key}={value}")
            if not re.search(r"(nw|noprint_wrappers)=1", form):
                print(f"[/{section.rstrip('s').upper()}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
