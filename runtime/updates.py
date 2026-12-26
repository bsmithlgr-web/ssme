from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from runtime.version import REPOSITORY, VERSION

ROOT = Path(__file__).resolve().parents[1]


class UpdateTrouble(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page: str

    @property
    def newer(self) -> bool:
        return order_of(self.version) > order_of(VERSION)


def order_of(version: str) -> tuple[int, ...]:
    numbers = [int(part) for part in re.findall(r"\d+", version.split("-")[0])][:3]
    return tuple(numbers + [0] * (3 - len(numbers)))


def repository() -> str:
    named = os.environ.get("SSME_REPOSITORY", REPOSITORY).strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", named):
        raise UpdateTrouble("This copy does not know its GitHub address yet. Set REPOSITORY in runtime/version.py, such as name/ssme.")
    return named


def latest(fetch: Callable[..., Any] = httpx.get) -> Release:
    named = repository()
    try:
        answer = fetch(f"https://api.github.com/repos/{named}/releases?per_page=30", headers={"accept": "application/vnd.github+json", "user-agent": "ssme"}, timeout=15.0, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise UpdateTrouble(f"GitHub does not answer: {type(exc).__name__}") from exc
    if answer.status_code == 404:
        raise UpdateTrouble(f"No release is published at {named} yet.")
    if answer.status_code != 200:
        raise UpdateTrouble(f"GitHub answered {answer.status_code}; try again later.")
    out = [row for row in answer.json() if isinstance(row, dict) and not row.get("draft")]
    if not out:
        raise UpdateTrouble(f"No release is published at {named} yet.")
    told = max(out, key=lambda row: order_of(str(row.get("tag_name") or "0")))
    return Release(str(told.get("tag_name") or "0"), str(told.get("body") or "").strip()[:1500], f"https://github.com/{named}/releases")


def git(*words: str, root: Path = ROOT) -> str:
    done = subprocess.run(["git", "-C", str(root), *words], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise UpdateTrouble((done.stderr or done.stdout).strip()[:400] or "git failed")
    return done.stdout.strip()


def install(release: Release, root: Path = ROOT) -> str:
    if not (root / ".git").exists():
        raise UpdateTrouble(f"This copy was not made with git. Download the new one: {release.page}")
    if git("status", "--porcelain", root=root):
        raise UpdateTrouble("You changed files in this copy, so nothing was replaced. Keep your changes in a commit first.")
    before = git("rev-parse", "--short", "HEAD", root=root)
    git("fetch", "--tags", "origin", root=root)
    git("merge", "--ff-only", release.version, root=root)
    return f"{before} to {git('rev-parse', '--short', 'HEAD', root=root)}"
