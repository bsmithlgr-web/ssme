from __future__ import annotations

import plistlib
import re
import subprocess
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Optional

_CHARGE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) [+-]\d{4} .*?Using (AC|Batt)\w*\s*\(Charge: ?(\d{1,3})%?\)", re.M)
_COSTS = re.compile(r"^\s*(\d+)\s+(.+?)\s+(\d+(?:\.\d+)?)\s+\d+(?:\.\d+)?\s*$")
DAY = timedelta(hours=24)
Point = tuple[datetime, bool, int]


def ran(*words: str, patience: float) -> bytes:
    try:
        return subprocess.run(words, capture_output=True, timeout=patience, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return b""


def signed(value: Any) -> int:
    number = int(value or 0)
    return number - (1 << 64) if number >= 1 << 63 else number


def points(log: str) -> list[Point]:
    return [(datetime.strptime(when, "%Y-%m-%d %H:%M:%S"), source == "AC", int(level)) for when, source, level in _CHARGE.findall(log)]


def about_battery(raw: bytes) -> list[str]:
    try:
        found = plistlib.loads(raw)
    except (ValueError, plistlib.InvalidFileException):
        found = []
    if not found:
        return ["This Mac has no battery."]
    one = found[0]
    level, plugged, charging = int(one.get("CurrentCapacity") or 0), bool(one.get("ExternalConnected")), bool(one.get("IsCharging"))
    left = int(one.get("TimeRemaining") or 0)
    lines = [f"battery now: {level} %, " + ("charging" if charging else "plugged in, not charging" if plugged else "running on the battery") + (f", about {left // 60} h {left % 60:02d} left" if 0 < left < 6000 and not plugged else "")]
    load = signed((one.get("PowerTelemetryData") or {}).get("SystemLoad")) / 1000
    drawn = abs(signed(one.get("Voltage")) * signed(one.get("Amperage"))) / 1e6
    watts = load if 0 < load < 400 else drawn if not plugged else 0
    if watts:
        lines.append(f"the whole Mac draws {watts:.1f} W at this moment")
    if one.get("CycleCount"):
        lines.append(f"battery cycles since new: {one['CycleCount']}")
    return lines


def level_now(raw: bytes, now: datetime) -> list[Point]:
    try:
        one = plistlib.loads(raw)[0]
    except (ValueError, IndexError, plistlib.InvalidFileException):
        return []
    return [(now, bool(one.get("ExternalConnected")), int(one.get("CurrentCapacity") or 0))]


def full_energy(raw: bytes) -> float:
    try:
        one = plistlib.loads(raw)[0]
    except (ValueError, IndexError, plistlib.InvalidFileException):
        return 0.0
    held = one.get("AppleRawMaxCapacity") or (one.get("BatteryData") or {}).get("FullChargeCapacity") or 0
    return int(held) * signed(one.get("Voltage")) / 1e6


def last_run(seen: list[Point], whole: float) -> str:
    if not seen:
        return ""
    end = next((n for n in range(len(seen) - 1, -1, -1) if not seen[n][1]), None)
    if end is None:
        return ""
    start = end
    while start > 0 and not seen[start - 1][1] and seen[start - 1][2] >= seen[start][2]:
        start -= 1
    first, last = seen[start], seen[end]
    lost, spent = first[2] - last[2], last[0] - first[0]
    if lost <= 0:
        return ""
    minutes = int(spent.total_seconds() // 60)
    return (
        f"last time on the battery: from {first[0]:%Y-%m-%d %H:%M} to {last[0]:%Y-%m-%d %H:%M}, {first[2]} % down to {last[2]} %, so {lost} % used in {minutes // 60} h {minutes % 60:02d}, sleep included"
        + (f", about {whole * lost / 100:.0f} Wh" if whole > 0 else "")
    )


def by_hour(seen: list[Point], now: datetime) -> str:
    hours: dict[datetime, Point] = {}
    for point in seen:
        if now - DAY <= point[0] <= now:
            hours[point[0].replace(minute=0, second=0)] = point
    return "; ".join(f"{hour:%d/%m %H h}: {level} %{' plugged in' if plugged else ''}" for hour, (_, plugged, level) in sorted(hours.items()))


def costs(told: str, names: dict[int, str], most: int = 10) -> list[str]:
    last = re.split(r"^PID\s.*$", told, flags=re.M)[-1]
    spent: dict[str, float] = {}
    for line in last.splitlines():
        found = _COSTS.match(line)
        if found:
            name = names.get(int(found[1]), found[2])
            spent[name] = spent.get(name, 0.0) + float(found[3])
    return [f"{name}: {cost:.1f}" for name, cost in sorted(spent.items(), key=lambda row: -row[1])[:most] if cost > 0]


def owner(path: str) -> str:
    apps = re.findall(r"([^/]+)\.app/", path + "/")
    return apps[0] if apps else path.rsplit("/", 1)[-1]


def energy(run: Callable[..., bytes] = ran, now: Optional[datetime] = None) -> list[str]:
    raw, now = run("/usr/sbin/ioreg", "-arn", "AppleSmartBattery", patience=8.0), now or datetime.now()
    lines = about_battery(raw)
    seen = points(run("/usr/bin/pmset", "-g", "log", patience=40.0).decode("utf-8", "replace")) + level_now(raw, now) if len(lines) > 1 else []
    lines += [line for line in (last_run(seen, full_energy(raw)),) if line]
    hours = by_hour(seen, now)
    if hours:
        lines.append(f"battery level hour by hour, last 24 hours: {hours}")
    names = {}
    for row in run("/bin/ps", "-axo", "pid=,comm=", patience=8.0).decode("utf-8", "replace").splitlines():
        pid, _, path = row.strip().partition(" ")
        if pid.isdigit():
            names[int(pid)] = owner(path.strip())
    top = costs(run("/usr/bin/top", "-l", "2", "-s", "2", "-n", "40", "-o", "power", "-stats", "pid,command,power,cpu", patience=20.0).decode("utf-8", "replace"), names)
    if top:
        lines.append("what costs the most energy now, as the energy impact of Activity Monitor, a figure without unit: " + "; ".join(top))
    lines.append("macOS keeps no price in money and no exact energy per application of the past days outside the Battery page of the settings.")
    return lines
