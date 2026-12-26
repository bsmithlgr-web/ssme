from __future__ import annotations

import asyncio
import hashlib
import os
import re
import resource
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from runtime.files.documents import WRITERS, read_text
from runtime.files.hand import FileHand, FileTrouble
from runtime.files.structure import drift, natures

SECONDS = 30.0
MOST_BYTES = 200 * 1024 * 1024
SHOWN = 6000

PROFILE = """(version 1)
(allow default)
(deny network*)
(deny appleevent-send)
(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc") (global-name "com.apple.pasteboard.1"))
(deny process-exec*)
(allow process-exec* {programs})
(deny file-read* (subpath "{home}") (subpath "/private/tmp") (subpath "/private/var/folders"))
(allow file-read* {readable} (subpath "{bench}"))
(allow file-read-metadata)
(deny file-write*)
(allow file-write* (subpath "{bench}") (literal "/dev/null"))
"""


PLACES_HERE = ("Desktop", "Documents", "Downloads", "Pictures")
FOLDER_FILES = 400
FOLDER_BYTES = 80_000_000
NOT_WORK = frozenset({"node_modules", "__pycache__", "venv", "dist", "build"})


def _here(place: Path) -> dict[str, Path]:
    return {p.name: p for p in sorted(place.iterdir()) if p.is_file() and not p.is_symlink() and not p.name.startswith((".", "~$"))}


def project_files(folder: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    size = 0
    for root, inside, names in os.walk(folder):
        inside[:] = sorted(d for d in inside if not d.startswith(".") and d not in NOT_WORK and not (Path(root) / d).is_symlink())
        for path in (Path(root) / name for name in sorted(names)):
            if path.name.startswith((".", "~$")) or path.is_symlink() or path.suffix == ".pyc":
                continue
            size += path.stat().st_size
            found[str(path.relative_to(folder))] = path
            if len(found) > FOLDER_FILES or size > FOLDER_BYTES:
                raise FileTrouble("this folder is too big to work on at once; give the files you need")
    return found


HAS = "Only these exist here: the standard library, openpyxl, docx, pptx, pypdf, pypdfium2, PIL, numpy, lxml, yaml, and ffmpeg and ffprobe through subprocess for every sound and video. Nothing can be installed."


@dataclass
class Made:
    ok: bool
    said: str
    changed: list[Path] = field(default_factory=list)
    created: list[Path] = field(default_factory=list)
    side_effects: list[str] = field(default_factory=list)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _natures(path: Path) -> dict[str, tuple[str, str, str]]:
    try:
        return natures(path)
    except Exception:
        return {}


def _sheets_on(path: Path) -> set[tuple[int, int]]:
    try:
        deck = Presentation(str(path))
        wide, high = deck.slide_width or 1, deck.slide_height or 1
        return {
            (number, shape.shape_id)
            for number, slide in enumerate(deck.slides, 1)
            for shape in slide.shapes
            if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and (shape.width or 0) >= wide * 0.97 and (shape.height or 0) >= high * 0.97
        }
    except Exception:
        return set()


def painted_over(path: Path, before: set[tuple[int, int]]) -> list[str]:
    return [
        f"slide {number}: a shape as large as the slide was added; that is not a background. Remove it and set slide.background.fill instead"
        for number, _ in sorted(_sheets_on(path) - before)
    ]


def false_titles(path: Path) -> list[str]:
    try:
        from docx import Document

        rows = [p for p in Document(str(path)).paragraphs if p.text.strip()]
    except Exception:
        return []
    if any(p.style.name.lower().startswith(("heading", "title", "titre")) for p in rows):
        return []
    sizes = [run.font.size.pt for p in rows for run in p.runs if run.font.size and len(p.text) > 80]
    usual = max(set(sizes), key=sizes.count) if sizes else 11.0
    return [p.text.strip()[:60] for p in rows if len(p.text) < 70 and p.runs and all(run.bold or (run.font.size and run.font.size.pt > usual + 1) for run in p.runs if run.text.strip())]


def _short(said: str) -> str:
    kept: list[str] = []
    ours = True
    for line in said.split("\n"):
        if line.startswith("  File "):
            ours = ".program.py" in line
        elif not line.startswith("  "):
            ours = True
        if ours and not re.fullmatch(r"\s*[\^~]+\s*", line):
            kept.append(line.replace("File \".program.py\", ", ""))
    return "\n".join(kept).strip().replace(".program.py", "your program")


def _quiet() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (int(SECONDS), int(SECONDS) + 2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MOST_BYTES, MOST_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _profile(bench: Path) -> str:
    programs = {str(Path(sys.executable)), str(Path(sys.executable).resolve())}
    base = Path(sys.base_prefix).resolve()
    programs |= {str(p) for p in (base / "Resources/Python.app/Contents/MacOS/Python",) if p.exists()}
    readable = {str(Path(sys.prefix)), str(Path(sys.prefix).resolve()), str(base)}
    studio = shutil.which("ffmpeg")
    if studio:
        programs.add(str(Path(studio).resolve()))
        readable.add(str(Path(studio).resolve()))
    programs.add(str(bench / ".bin/ffprobe"))
    return PROFILE.format(
        programs=" ".join(f'(literal "{p}")' for p in sorted(programs)),
        readable=" ".join(f'(subpath "{p}")' for p in sorted(readable)),
        home=Path.home().resolve(),
        bench=bench,
    )


def closed_room(bench: Path, system: str = sys.platform) -> list[str]:
    if system == "darwin":
        return ["/usr/bin/sandbox-exec", "-p", _profile(bench)] if Path("/usr/bin/sandbox-exec").exists() else []
    keeper = shutil.which("bwrap") if system.startswith("linux") else None
    if keeper is None:
        return []
    shared = ["/usr", "/bin", "/lib", "/lib64", "/etc/fonts", "/etc/ld.so.cache", str(Path(sys.base_prefix).resolve()), str(Path(sys.prefix).resolve())]
    seen = [word for place in dict.fromkeys(shared) for word in ("--ro-bind-try", place, place)]
    return [keeper, "--unshare-all", "--die-with-parent", "--new-session", *seen, "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(bench), str(bench), "--chdir", str(bench)]


class Workshop:
    def __init__(self, hand: FileHand, seconds: float = SECONDS) -> None:
        self.hand = hand
        self.seconds = seconds

    async def run(self, code: str, files: list[Path]) -> Made:
        if not closed_room(Path(self.hand.home)):
            raise FileTrouble("programs cannot be run safely on this computer")
        folders = [path for path in files if path.is_dir()]
        if len(folders) > 1:
            raise FileTrouble("one folder at a time")
        folder = folders[0] if folders else None
        if folder is not None and len(folder.relative_to(self.hand.home).parts) < 2:
            raise FileTrouble(f"{self.hand.show(folder)} is too wide; give the files, or one project folder in it")
        inner = project_files(folder) if folder else {}
        files = [path for path in files if path != folder and (folder is None or folder not in path.parents)]
        names = [path.name for path in files]
        if set(names) & set(inner):
            raise FileTrouble("a file has the same name as one of the folder; work on them one at a time")
        if len(set(names)) != len(names):
            raise FileTrouble("two of these files have the same name; work on them one at a time")
        wanted = [path for path in files if not path.exists() and path.parent.is_dir() and path.suffix]
        for path in files:
            if not path.is_file() and path not in wanted:
                raise FileTrouble(f"no file at {self.hand.show(path)}")
        files = [path for path in files if path not in wanted]
        root = Path(tempfile.mkdtemp(prefix="ssme-workshop-")).resolve()
        try:
            bench = root / "bench"
            bench.mkdir()
            for name, path in inner.items():
                (bench / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, bench / name)
            for path in files:
                shutil.copy2(path, bench / path.name)
            known = {**inner, **{path.name: path for path in files}}
            before = {name: _digest(path) for name, path in known.items()}
            was = {str(path): _natures(path) for path in known.values()}
            decks = {str(path): _sheets_on(path) for path in known.values() if path.suffix.lower() == ".pptx"}
            (bench / ".tmp").mkdir()
            (bench / ".bin").mkdir()
            for name in ("python", "python3"):
                (bench / ".bin" / name).symlink_to(Path(sys.executable).resolve())
            studio = shutil.which("ffmpeg")
            if studio:
                (bench / ".bin/ffmpeg").symlink_to(Path(studio).resolve())
                asked = bench / ".bin/ffprobe"
                asked.write_text(f"#!{bench / '.bin/python3'} -EsB\n" + Path(__file__).with_name("probe.py").read_text(encoding="utf-8"), encoding="utf-8")
                asked.chmod(0o755)
            for name in PLACES_HERE:
                if folder is None:
                    (bench / name).symlink_to(".")
                elif not (bench / name).exists():
                    (bench / name).mkdir()
            if folder is not None:
                here = bench / folder.relative_to(self.hand.home)
                here.parent.mkdir(parents=True, exist_ok=True)
                here.symlink_to(bench)
                if not (bench / folder.name).exists():
                    (bench / folder.name).symlink_to(".")
            program = bench / ".program.py"
            program.write_text(self._at_the_bench(code, [*files, *wanted], folder), encoding="utf-8")
            self._own = _digest(program)
            ended, said = await self._execute(bench, program, folder is not None)
            program.unlink(missing_ok=True)
            if not ended:
                if "ModuleNotFoundError" in said or "No module named pip" in said:
                    said += f"\n{HAS}"
                return Made(False, f"{_short(said)}\nFiles in the current folder: {', '.join([*names, *sorted(inner)][:40]) or 'none'}")
            made = self._bring_back(bench, known, folder or (files[0].parent if files else wanted[0].parent if wanted else self.hand.base), before, said, folder)
            made.side_effects = [line for path in made.changed for line in drift(was.get(str(path), {}), _natures(path))]
            for path in [p for p in [*made.created, *made.changed] if p.suffix.lower() == ".docx"]:
                titles = false_titles(path)
                if len(titles) > 1:
                    made.side_effects.append(f"{path.name}: {', '.join(f'«{t}»' for t in titles[:6])} only look like titles; give them the real styles Title and Heading 1")
            made.side_effects += [line for path in made.changed if path.suffix.lower() == ".pptx" for line in painted_over(path, decks.get(str(path), set()))]
            return made
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def _at_the_bench(self, code: str, files: list[Path], folder: Optional[Path] = None) -> str:
        if folder is not None:
            inside = re.escape(str(folder.relative_to(self.hand.home)))
            code = re.sub(rf"(?<=[\"'])(?:[^\"'\n]*/)?{inside}(?=[/\"'])", ".", code)
        for path in files:
            inside = str(path.relative_to(self.hand.home)) if self.hand.home in path.parents else path.name
            for form in (str(path), f"~/{inside}", f"/{inside}", inside):
                code = re.sub(rf"(?<=[\"'])(?:[^\"'\n]*/)?{re.escape(form.lstrip('/~'))}(?=[\"'])", lambda _: path.name, code)
        return code

    async def _execute(self, bench: Path, program: Path, project: bool = False) -> tuple[bool, str]:
        process = await asyncio.create_subprocess_exec(
            *closed_room(bench), sys.executable, *(("-E", "-s") if project else ("-I",)), "-B", str(program),
            cwd=bench,
            env={"HOME": str(bench), "TMPDIR": str(bench / ".tmp"), "LANG": "en_US.UTF-8", "PYTHONIOENCODING": "utf-8", "PATH": f"{bench / '.bin'}:/usr/bin:/bin"},
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            preexec_fn=_quiet,
            start_new_session=True,
        )
        try:
            out, _ = await asyncio.wait_for(process.communicate(), self.seconds)
        except BaseException as exc:
            if process.returncode is None:
                os.killpg(process.pid, 9)
                await process.wait()
            if isinstance(exc, asyncio.TimeoutError):
                return False, f"stopped after {self.seconds:g} seconds"
            raise
        text = out.decode("utf-8", "replace").replace(str(bench) + "/", "").replace(str(bench), ".")
        return process.returncode == 0, text if len(text) <= SHOWN else f"{text[: SHOWN // 3]}\n[…]\n{text[-SHOWN * 2 // 3 :]}"

    def _only_renamed(self, bench: Path, known: dict[str, Path], before: dict[str, str], folder: Path, made: Made) -> bool:
        after = {name: _digest(path) for name, path in project_files(bench).items()}
        if set(after) == set(before) and after == before or sorted(after.values()) != sorted(before.values()):
            return False
        waiting: dict[str, list[str]] = {}
        for name in sorted(before):
            if after.get(name) != before[name]:
                waiting.setdefault(before[name], []).append(name)
        plan = [(waiting[digest].pop(0), name) for name, digest in sorted(after.items()) if before.get(name) != digest]
        if any((folder / new).exists() and new not in known for _, new in plan):
            return False
        moves, held = [], []
        for number, (old, new) in enumerate(plan):
            aside = known[old].with_name(f".ssme-{number}-{known[old].name}")
            moves.append(self.hand._shift(known[old], aside))
            held.append((aside, folder / new, old))
        for aside, target, old in held:
            target.parent.mkdir(parents=True, exist_ok=True)
            moves.append(self.hand._shift(aside, target))
            made.created.append(target)
        self.hand.keep(moves)
        made.said += f"\nRenamed, the old names are gone: {', '.join(f'{old} → {new}' for old, new in plan[:40])}"
        return True

    def _bring_back(self, bench: Path, known: dict[str, Path], home: Path, before: dict[str, str], said: str, folder: Optional[Path]) -> Made:
        made = Made(True, said)
        if folder is not None and self._only_renamed(bench, known, before, folder, made):
            return made
        ready = {name: path for name, path in (project_files(bench) if folder else _here(bench)).items() if name not in before or _digest(path) != before[name]}
        for item in ready.values():
            if item.suffix.lower() in WRITERS:
                try:
                    read_text(item, 400)
                except Exception as exc:
                    raise FileTrouble(f"{item.name} would be damaged ({str(exc)[:120]}); nothing was changed") from exc
        moves: list[list[str]] = []
        gone: dict[str, list[str]] = {}
        for name in sorted(known):
            if not (bench / name).exists():
                gone.setdefault(before[name], []).append(name)
        renamed = []
        for name, item in ready.items():
            if name not in known and _digest(item) == self._own:
                continue
            outside = folder is not None and name.split("/", 1)[0] in PLACES_HERE and "/" in name
            target = known.get(name) or self.hand.place(str((self.hand.home if outside else home) / name))
            if name not in known:
                others = (target.with_name(f"{target.stem} {number}{target.suffix}") for number in range(2, 1000))
                target = next(p for p in (target, *others) if not p.exists() or p.is_file() and self.hand.is_mine(p))
            target.parent.mkdir(parents=True, exist_ok=True)
            if name not in known and gone.get(_digest(item)) and not target.exists():
                old = gone[_digest(item)].pop(0)
                moves.append(self.hand._shift(known[old], target))
                made.created.append(target)
                renamed.append(f"{old} → {target.name}")
                continue
            moves += self.hand.prepare(target)
            shutil.copyfile(item, target)
            if name in known:
                made.changed.append(target)
            else:
                self.hand.mine.add(str(target))
                made.created.append(target)
        self.hand.keep(moves)
        left = [name for names in gone.values() for name in names]
        if renamed:
            made.said += f"\nRenamed, the old names are gone: {', '.join(renamed[:40])}"
        if left:
            made.said += f"\nStill there, a program deletes nothing here: {', '.join(left[:20])}. If the person asked to delete them, use files with trash."
        return made
