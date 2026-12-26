from __future__ import annotations

import glob
import os
import shutil
from pathlib import Path
from typing import Any, Optional

import psutil


def _is_executable_file(path: str | Path) -> bool:
    p = Path(path)
    return p.is_file() and os.access(str(p), os.X_OK)


def find_chromium_executable() -> Optional[str]:
    env_override = os.environ.get("SSME_CHROMIUM_PATH", "").strip()
    if env_override and _is_executable_file(env_override):
        return env_override

    home = Path.home()
    cache_roots = [
        home / "Library" / "Caches" / "ms-playwright",
        home / ".cache" / "ms-playwright",
    ]
    pw_patterns = [
        "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "chromium-*/chrome-linux/chrome",
        "chromium_headless_shell-*/chrome-headless-shell-mac*/chrome-headless-shell",
        "chromium_headless_shell-*/chrome-mac*/headless_shell",
        "chromium_headless_shell-*/chrome-linux/headless_shell",
    ]
    for root in cache_roots:
        if not root.exists():
            continue
        for pat in pw_patterns:
            matches = sorted(glob.glob(str(root / pat)), reverse=True)
            for candidate in matches:
                if _is_executable_file(candidate):
                    return candidate

    mac_candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    ]
    for candidate in mac_candidates:
        if _is_executable_file(candidate):
            return candidate

    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        found = shutil.which(name)
        if found and _is_executable_file(found):
            return found

    return None


def _browser_descendant_pids() -> dict[int, psutil.Process]:
    found: dict[int, psutil.Process] = {}
    try:
        me = psutil.Process(os.getpid())
        for child in me.children(recursive=True):
            try:
                name = (child.name() or "").lower()
                cmdline = " ".join(child.cmdline() or []).lower()
                if any(
                    tok in name or tok in cmdline
                    for tok in ("chrome", "chromium", "headless_shell")
                ):
                    found[child.pid] = child
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return found


def collect_process_tree_pids(root_pid: Optional[int]) -> list[int]:
    if not root_pid or root_pid <= 0:
        return []
    pids: list[int] = []
    try:
        proc = psutil.Process(root_pid)
        pids.append(proc.pid)
        for child in proc.children(recursive=True):
            pids.append(child.pid)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return []
    return sorted(set(pids))


async def launch_headless_chromium(
    pw: Any,
    executable_path: Optional[str] = None,
) -> tuple[Any, Optional[int]]:
    before = _browser_descendant_pids()

    launch_args = [
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-dev-shm-usage",
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "--window-size=1280,800",
    ]

    exe = executable_path or find_chromium_executable()
    launch_kwargs: dict[str, Any] = {
        "headless": True,
        "args": launch_args,
    }

    browser = None
    last_err: Optional[Exception] = None
    attempts: list[Optional[str]] = []
    if executable_path:
        attempts.append(executable_path)
    else:
        if exe:
            attempts.append(exe)
        attempts.append(None)

    for candidate in attempts:
        try:
            kw = dict(launch_kwargs)
            if candidate is not None:
                kw["executable_path"] = candidate
            browser = await pw.chromium.launch(**kw)
            break
        except Exception as exc:
            last_err = exc

    if browser is None:
        raise RuntimeError(
            f"Unable to launch headless Chromium (tried {attempts}): {last_err}"
        ) from last_err

    after = _browser_descendant_pids()
    new_pids = set(after.keys()) - set(before.keys())
    root_pid: Optional[int] = None
    if new_pids:
        roots = []
        for pid in new_pids:
            try:
                ppid = after[pid].ppid()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                ppid = -1
            if ppid not in new_pids:
                roots.append(pid)
        root_pid = min(roots) if roots else min(new_pids)

    return browser, root_pid
