from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

import numpy as np

RATE = 4000
FINE = 16000
LONGEST = 900
SURE = 0.55
WHOLE = 0.3
GOING_ON = 0.12
SAME_PLACE = round(RATE * 0.06)


def _wave(path: Path, rate: int = RATE, longest: int = LONGEST) -> Any:
    tool = shutil.which("ffmpeg")
    if tool is None:
        return np.zeros(0, dtype=np.float32)
    command = [tool, "-loglevel", "error", "-t", str(longest), "-i", str(path), "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    raw = subprocess.run(command, capture_output=True, timeout=40).stdout
    return np.frombuffer(raw[: len(raw) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768


def strongest(path: Path) -> float:
    wave, size = _wave(path, FINE, 120), FINE // 2
    if len(wave) < size:
        return 0.0
    step = max(size, len(wave) // 60)
    shape = np.hanning(size)
    heights = []
    for start in range(0, len(wave) - size + 1, step):
        piece = wave[start : start + size]
        if float(np.sqrt(np.mean(piece**2))) < 0.004:
            continue
        power = np.abs(np.fft.rfft(piece * shape, size * 4))
        heights.append(float(power[80:].argmax() + 80) * FINE / (size * 4))
    return float(np.median(heights)) if heights else 0.0


def _alike(piece: Any, whole: Any) -> tuple[Any, Any]:
    size = 1 << math.ceil(math.log2(len(whole) + len(piece)))
    power = float(np.dot(piece, piece))
    total = np.concatenate(([0.0], np.cumsum(whole.astype(np.float64) ** 2)))
    around = np.sqrt(np.maximum(total[len(piece) :] - total[: -len(piece)], 0.0))
    match = np.fft.irfft(np.fft.rfft(whole, size) * np.conj(np.fft.rfft(piece, size)), size)[: len(whole) - len(piece) + 1]
    return np.where(around > 1e-3, match / np.maximum(math.sqrt(power) * around, 1e-9), 0.0), match / max(power, 1e-9)


def _only(likeness: Any, best: int) -> bool:
    away = np.concatenate((likeness[: max(0, best - RATE // 2)], likeness[best + RATE // 2 :]))
    return not len(away) or float(away.max()) < float(likeness[best]) - 0.02


def _spans(source: Any, made: Any) -> tuple[list[tuple[float, float, float, float]], bool, list[tuple[float, float]]]:
    block = int(min(max(len(source) / 60, RATE), 8 * RATE, len(source)))
    if block < RATE // 4 or len(made) < block:
        return [], False, []
    shift: Optional[int] = None
    steady = False
    inside = len(source) <= len(made)
    likeness, _ = _alike(source, made) if inside else _alike(made, source)
    best = int(likeness.argmax())
    if likeness[best] >= WHOLE:
        steady = not _only(likeness, best)
        shift = None if steady else best if inside else -best
    found: list[list[float]] = []
    missing: list[list[float]] = []
    levels: list[list[float]] = []
    for start in range(0, len(source) - block + 1, block):
        piece = source[start : start + block]
        if float(np.dot(piece, piece)) / block < 1e-7:
            continue
        at, volume, last_start = None, 0.0, len(made) - block
        if shift is not None and -SAME_PLACE <= start + shift <= last_start + SAME_PLACE:
            low = min(max(0, start + shift - SAME_PLACE), last_start)
            near, gain = _alike(piece, made[low : max(low, start + shift + SAME_PLACE) + block])
            if float(near.max()) >= GOING_ON:
                expected = min(max(start + shift - low, 0), len(near) - 1)
                chosen = expected if near[expected] >= near.max() - 0.02 else int(near.argmax())
                at, volume = low + chosen, float(gain[chosen])
        if at is None:
            likeness, gain = _alike(piece, made)
            best = int(likeness.argmax())
            if likeness[best] < SURE:
                if missing and abs(missing[-1][1] * RATE - start) <= 1:
                    missing[-1][1] = (start + block) / RATE
                else:
                    missing.append([start / RATE, (start + block) / RATE])
                continue
            if not _only(likeness, best):
                steady = True
                continue
            at, volume = best, float(gain[best])
        shift = at - start
        level = 20 * math.log10(max(volume, 1e-4))
        last = found[-1] if found else None
        if last and abs(last[4] - shift) <= SAME_PLACE and abs(last[1] * RATE - start) <= 1 and abs(last[3] - level) <= 1.5:
            last[1] = (start + block) / RATE
            levels[-1].append(level)
        else:
            found.append([start / RATE, (start + block) / RATE, at / RATE, level, float(shift)])
            levels.append([level])
    if found and len(source) / RATE - found[-1][1] < block / RATE:
        found[-1][1] = min(len(source), len(made) - found[-1][4]) / RATE
    return [(a, b, at, float(np.median(heard))) for (a, b, at, _, _), heard in zip(found, levels)], steady, [(a, b) for a, b in missing]


def _times(source: Any, made: Any) -> list[float]:
    if len(source) < RATE // 2 or len(made) < 1.5 * len(source):
        return []
    likeness = _alike(source, made)[0].copy()
    best, apart, found = float(likeness.max()), int(len(source) * 0.8), []
    first = int(likeness.argmax())
    aside = [float(np.abs(likeness[at : at + RATE // 50]).max()) for at in (int(first + side * len(source) * share) for side in (-1, 1) for share in (0.31, 0.43)) if 0 <= at < len(likeness) - RATE // 50]
    if not aside or float(np.median(aside)) > 0.75 * best:
        return []
    while len(found) < 24:
        at = int(likeness.argmax())
        if float(likeness[at]) < max(0.12, 0.3 * best):
            break
        found.append(at / RATE)
        likeness[max(0, at - apart) : at + apart] = 0
    return sorted(found)


def placed(made: Path, sources: list[Path]) -> list[str]:
    whole = _wave(made)
    now = strongest(made)
    told = []
    for source in sources[:6]:
        was = strongest(source)
        if was and now:
            told.append(f"strongest frequency: {source.name} {was:.0f} Hz, {made.name} {now:.0f} Hz, {12 * math.log2(now / was):+.1f} semitones")
        wave = _wave(source)
        spans, steady, missing = _spans(wave, whole)
        times = _times(wave, whole)
        if len(times) > 1:
            told.append(f"{source.name} is heard {len(times)} times in {made.name}, starting at " + ", ".join(f"{at:.1f}" for at in times) + f" s; {made.name} lasts {len(whole) / RATE:.1f} s")
        if len(times) > 1 and not spans:
            continue
        if not spans and steady:
            told.append(f"{source.name} is heard in {made.name}, but it is too steady a sound to say where")
            continue
        if not spans:
            told.append(f"{source.name} is not recognised in {made.name}: absent, or its speed or pitch was changed")
            continue
        parts = [
            f"from {at:.1f} to {min(at + b - a, len(whole) / RATE):.1f} s (its own {a:.1f}-{b:.1f} s) at {round(level) or 0:+d} dB" for a, b, at, level in spans[:9]
        ]
        told.append(f"{source.name} is heard in {made.name} " + ", then ".join(parts) + (f", and {len(spans) - 9} more pieces" if len(spans) > 9 else ""))
        if missing:
            told[-1] += f"; NOT HEARD anywhere in {made.name}: its own " + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in missing[:6])
    return told
