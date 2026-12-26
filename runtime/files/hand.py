from __future__ import annotations

import json
import re
import shutil
import time
import unicodedata
from pathlib import Path
from typing import Any, Optional

from runtime.files.documents import WRITERS, Unreadable, change, read_text
from runtime.files.structure import SOUNDS, structure

CODE = frozenset({".html", ".htm", ".js", ".css", ".py"})
PLACES = {
    "bureau": "Desktop",
    "desktop": "Desktop",
    "telechargements": "Downloads",
    "telechargement": "Downloads",
    "downloads": "Downloads",
    "documents": "Documents",
    "images": "Pictures",
    "pictures": "Pictures",
    "photos": "Pictures",
    "musique": "Music",
    "music": "Music",
    "videos": "Movies",
    "films": "Movies",
    "movies": "Movies",
}
TRASH = frozenset({"trash", "bin", "trash bin", "trash can", "recycle bin", "corbeille", "poubelle", "papelera", "lixeira", "lixo"})
MORE_PLACES = {"documentos": "Documents", "descargas": "Downloads", "escritorio": "Desktop", "imagenes": "Pictures", "imagens": "Pictures", "peliculas": "Movies", "filmes": "Movies", "musica": "Music"}
KINDS = {
    "images": {".png", ".jpg", ".jpeg", ".gif", ".heic", ".webp", ".tiff", ".svg", ".bmp"},
    "videos": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"},
    "music": {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"},
    "pdf": {".pdf"},
    "documents": {".doc", ".docx", ".txt", ".md", ".rtf", ".pages", ".odt"},
    "spreadsheets": {".xls", ".xlsx", ".csv", ".numbers", ".ods"},
    "presentations": {".ppt", ".pptx", ".key", ".odp"},
    "archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".dmg", ".pkg"},
    "code": {".py", ".js", ".ts", ".html", ".css", ".json", ".swift", ".java", ".c", ".cpp", ".go", ".rs", ".sh"},
}
FOLDERS = {
    "images": "Images",
    "videos": "Vidéos",
    "music": "Musique",
    "pdf": "PDF",
    "documents": "Documents",
    "spreadsheets": "Tableurs",
    "presentations": "Présentations",
    "archives": "Archives",
    "code": "Code",
    "screenshots": "Captures d’écran",
}
TEXT = {".txt", ".md", ".csv", ".html", ".css", ".js", ".ts", ".json", ".py", ".swift", ".sh", ".xml", ".yaml", ".yml", ".svg", ".tsv"}
_SHOT = re.compile(r"^(capture d.{0,3}ecran|screenshot|screen shot|screen recording|enregistrement de l.{0,3}ecran)")


def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()


def list_of(folder: Path) -> list[Path]:
    return sorted(folder.iterdir())


class FileTrouble(ValueError):
    pass


class FileHand:
    def __init__(self, record: Path, home: Optional[Path] = None) -> None:
        self.home = (home or Path.home()).resolve()
        self.base = self.home / "Documents" / "SSME"
        self._record = record
        try:
            saved = json.loads(record.read_text())
        except (OSError, ValueError):
            saved = {}
        self.mine: set[str] = set(saved.get("mine", []))
        self.past: list[list[list[str]]] = saved.get("past", [])

    def _save(self) -> None:
        self._record.parent.mkdir(parents=True, exist_ok=True)
        self._record.write_text(json.dumps({"mine": sorted(self.mine)[-4000:], "past": self.past[-40:]}, ensure_ascii=False))
        self._record.chmod(0o600)

    def place(self, text: str) -> Path:
        raw = text.strip().strip("\"'«» ")
        if not raw:
            raise FileTrouble("a path is needed")
        if raw.startswith("~"):
            raw = str(self.home) + raw[1:]
        path = Path(raw)
        if not path.is_absolute():
            first, *rest = path.parts
            known = PLACES.get(plain(first))
            path = self.home.joinpath(known, *rest) if known else self.base.joinpath(*path.parts)
        elif self.home in path.parents:
            first, *rest = path.relative_to(self.home).parts
            known = PLACES.get(plain(first))
            if known and not (self.home / first).exists():
                path = self.home.joinpath(known, *rest)
        final = path.resolve()
        if final != self.home and self.home not in final.parents:
            final = self._same_place_here(path) or final
        if final != self.home and self.home not in final.parents:
            raise FileTrouble(f"{final} is outside the user's folder; use Desktop/…, Documents/…, Downloads/… or Pictures/…")
        inside = final.relative_to(self.home).parts
        if any(part.startswith(".") for part in inside) or (inside and inside[0] in ("Library", "Applications")):
            raise FileTrouble(f"{self.show(final)} belongs to the system or holds secrets, a name never starts with a dot")
        return final

    def doorway(self, name: str, folder: bool = False) -> Optional[Path]:
        wanted = plain(name).strip(" .!?\"'")
        if wanted in TRASH or wanted in ("~/.trash", str(self.home).lower() + "/.trash"):
            return self.home / ".Trash"
        known = PLACES.get(wanted) or MORE_PLACES.get(wanted)
        if known and (folder or known in ("Desktop", "Downloads", "Documents") or known == "Pictures" and not wanted.startswith("phot")):
            return self.home / known
        if not folder or len(wanted) < 2 or "/" in wanted:
            return None
        found: list[Path] = []
        roots = [self.home, *(self.home / place for place in ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music"))]
        for root in roots:
            try:
                found += [one for one in root.iterdir() if plain(one.name) == wanted and one.is_dir() and not one.suffix and one.name != "Library"]
            except OSError:
                continue
        return found[0] if len(found) == 1 else None

    def _same_place_here(self, path: Path) -> Optional[Path]:
        parts = path.parts
        if len(parts) < 4 or parts[1].lower() not in ("users", "home") or parts[3] not in PLACES.values():
            return None
        here = self.home.joinpath(*parts[3:]).resolve()
        return here if self.home in here.parents and here.exists() else None

    def show(self, path: Path) -> str:
        return "~/" + str(path.relative_to(self.home)) if path != self.home else "~"

    def is_mine(self, path: Path) -> bool:
        return any(str(p) in self.mine for p in (path, *path.parents))

    @staticmethod
    def free(path: Path) -> Path:
        if not path.exists():
            return path
        for number in range(2, 1000):
            other = path.with_name(f"{path.stem} {number}{path.suffix}")
            if not other.exists():
                return other
        raise FileTrouble("too many files have this name")

    def keep(self, moves: list[list[str]]) -> None:
        if moves:
            self.past.append(moves)
        self._save()

    def _parents(self, path: Path) -> list[list[str]]:
        made = []
        for folder in [p for p in reversed(path.parents) if not p.exists()]:
            folder.mkdir()
            self.mine.add(str(folder))
            made.append(["made", str(folder), ""])
        return made

    def make_folder(self, path: Path) -> str:
        if path.is_dir():
            return f"{self.show(path)} already exists"
        moves = self._parents(path)
        path.mkdir()
        self.mine.add(str(path))
        self.keep([*moves, ["made", str(path), ""]])
        return f"folder created: {self.show(path)}"

    def prepare(self, path: Path) -> list[list[str]]:
        if path.is_dir():
            raise FileTrouble("a folder already has this name")
        if path.exists():
            return [self._before(path)]
        return [*self._parents(path), ["made", str(path), ""]]

    def put_back(self, fresh: Path, path: Path) -> None:
        moves = [self._before(path)] if path.exists() else [*self._parents(path), ["made", str(path), ""]]
        shutil.copy2(str(fresh), str(path))
        self.keep(moves)

    def _before(self, path: Path) -> list[str]:
        folder = self._record.parent / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        kept = self.free(folder / f"{time.time_ns()}{path.suffix}")
        shutil.copy2(str(path), str(kept))
        return ["edited", str(path), str(kept)]

    def written(self, path: Path, moves: list[list[str]]) -> str:
        if moves[-1][0] == "made":
            self.mine.add(str(path))
        self.keep(moves)
        return f"file written: {self.show(path)} ({path.stat().st_size} bytes)"

    def change(self, path: Path, old: str, new: str) -> str:
        if not path.is_file():
            raise FileTrouble(f"no file at {self.show(path)}")
        if not old:
            raise FileTrouble("old must hold the exact text to replace, or a cell such as B3")
        kept = self._before(path)
        was = read_text(path, 400000)
        count = change(path, old, new)
        if not count:
            raise FileTrouble("this text is not in the file; read it and copy the exact words")
        self.keep([kept])
        told = f"changed {count} place{'s' if count > 1 else ''} in {self.show(path)}, the old version is kept"
        now = read_text(path, 400000)
        if now == was.replace(old, new):
            told += f"; read back: «{old[:60]}» became «{new[:60]}» everywhere and every other word is the same"
        return told

    def write(self, path: Path, content: str) -> str:
        kind = path.suffix.lower()
        if kind not in WRITERS and kind not in TEXT:
            raise FileTrouble(f"cannot write {kind or 'a file without extension'}: use .docx .xlsx .pptx .pdf .txt .md .csv .html or a code file")
        moves = self.prepare(path)
        if kind in WRITERS:
            WRITERS[kind](path, content)
        else:
            path.write_text(content, encoding="utf-8")
        return self.written(path, moves)

    def read(self, path: Path) -> str:
        if not path.is_file():
            raise FileTrouble(f"no file at {self.show(path)}")
        made = structure(path, 9000)
        if path.suffix.lower() in SOUNDS:
            return f"{path.name}\n{made}"
        return read_text(path) + (f"\n<structure>\n{made}\n</structure>" if made else "")

    def find(self, name: str) -> list[Path]:
        wanted = [w for w in re.findall(r"[a-z0-9]+", plain(name)) if len(w) > 1]
        if not wanted:
            raise FileTrouble("a name to look for is needed")
        found: list[tuple[int, int, Path]] = []
        seen = 0
        waiting = [self.home / place for place in dict.fromkeys(PLACES.values()) if (self.home / place).is_dir()]
        while waiting and seen < 60000:
            folder = waiting.pop(0)
            try:
                inside = list_of(folder)
            except OSError:
                continue
            for item in inside:
                seen += 1
                if item.name.startswith(".") or item.name in ("node_modules", "__pycache__") or item.is_symlink():
                    continue
                here = plain(item.name)
                hits = sum(1 for w in wanted if w in here)
                if hits:
                    found.append((-hits, len(item.parts), item))
                if item.is_dir() and len(item.relative_to(self.home).parts) < 8 and not item.suffix:
                    waiting.append(item)
        best = min((row[0] for row in found), default=0)
        return [row[2] for row in sorted(found, key=lambda r: (r[0], r[1], str(r[2]))) if row[0] == best][:20]

    def list(self, path: Path) -> str:
        if not path.is_dir():
            raise FileTrouble(f"no folder at {self.show(path)}")
        rows = []
        for item in sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))[:200]:
            if not item.name.startswith("."):
                rows.append(f"{self.show(item)}/" if item.is_dir() else f"{self.show(item)} ({item.stat().st_size} bytes)")
        return f"{self.show(path)} holds {len(rows)} things\n" + "\n".join(rows)

    def _shift(self, source: Path, target: Path) -> list[str]:
        shutil.move(str(source), str(target))
        for known in [k for k in self.mine if k == str(source) or k.startswith(f"{source}/")]:
            self.mine.discard(known)
            self.mine.add(str(target) + known[len(str(source)) :])
        return ["moved", str(source), str(target)]

    def move(self, source: Path, target: Path, copy: bool = False) -> tuple[str, Path]:
        if not source.exists():
            raise FileTrouble(f"nothing at {self.show(source)}")
        if source == self.home or source.parent == self.home:
            raise FileTrouble("a main folder does not move")
        if target.is_dir() or (source.is_file() and not target.suffix):
            target = target / source.name
        if source.is_dir() and (target == source or source in target.parents):
            raise FileTrouble("a folder cannot go inside itself")
        if source.resolve() == target.resolve():
            return f"already there, nothing moved: {self.show(source)}", target
        moves = self._parents(target)
        target = self.free(target)
        if copy:
            (shutil.copytree if source.is_dir() else shutil.copy2)(str(source), str(target))
            moves.append(["made", str(target), ""])
        else:
            moves.append(self._shift(source, target))
        self.keep(moves)
        return f"{'copied' if copy else 'moved'}: {self.show(source)} → {self.show(target)}", target

    def kind_of(self, path: Path) -> str:
        if _SHOT.match(plain(path.name)):
            return "screenshots"
        return next((kind for kind, ends in KINDS.items() if path.suffix.lower() in ends), "")

    def matching(self, folder: Path, kind: str) -> list[Path]:
        if not folder.is_dir():
            raise FileTrouble(f"no folder at {self.show(folder)}")
        wanted = kind.strip().lower()
        if wanted not in FOLDERS and wanted != "all" and not re.fullmatch(r"\.[a-z0-9]{1,6}", wanted):
            raise FileTrouble(f"unknown kind: use one of {', '.join([*FOLDERS, 'all'])} or an extension such as .png")
        files = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".") and not p.is_symlink()]
        if wanted == "all":
            return sorted(p for p in files if self.kind_of(p))
        if wanted.startswith("."):
            return sorted(p for p in files if p.suffix.lower() == wanted)
        return sorted(p for p in files if self.kind_of(p) == wanted or (wanted == "images" and self.kind_of(p) == "screenshots"))

    def gather(self, files: list[Path], target: Optional[Path]) -> str:
        moves: list[list[str]] = []
        counts: dict[str, int] = {}
        for item in files:
            folder = target or item.parent / FOLDERS[self.kind_of(item)]
            moves += self._parents(folder / "x")
            moves.append(self._shift(item, self.free(folder / item.name)))
            counts[self.show(folder)] = counts.get(self.show(folder), 0) + 1
        self.keep(moves)
        if not counts:
            return "nothing of this kind was there"
        return "sorted, nothing more to move: " + ", ".join(f"{n} into {place}" for place, n in counts.items())

    def _to_trash(self, path: Path) -> Path:
        trash = self.home / ".Trash"
        trash.mkdir(exist_ok=True)
        target = trash / path.name
        if target.exists():
            target = self.free(trash / f"{path.stem} {time.strftime('%H.%M.%S')}{path.suffix}")
        shutil.move(str(path), str(target))
        return target

    def trash(self, path: Path) -> str:
        if not path.exists():
            raise FileTrouble(f"nothing at {self.show(path)}")
        if path == self.home or path.parent == self.home:
            raise FileTrouble("a main folder never goes to the trash")
        target = self._to_trash(path)
        self.keep([["moved", str(path), str(target)]])
        return f"in the trash: {self.show(path)}"

    def undo(self) -> str:
        if not self.past:
            return "nothing to undo"
        done = 0
        for what, first, second in reversed(self.past.pop()):
            source, target = Path(first), Path(second)
            if what == "edited" and target.exists():
                shutil.copy2(str(target), str(source))
                done += 1
            elif what == "moved" and target.exists() and not source.exists():
                source.parent.mkdir(parents=True, exist_ok=True)
                self._shift(target, source)
                done += 1
            elif what == "made" and source.is_file():
                self._to_trash(source)
                self.mine.discard(first)
                done += 1
            elif what == "made" and source.is_dir() and not any(source.iterdir()):
                source.rmdir()
                self.mine.discard(first)
        self._save()
        return f"undone: {done} files are back as they were"

    def proof(self, path: Path, open_it: bool = False) -> dict[str, Any]:
        fact: dict[str, Any] = {"path": self.show(path), "exists": path.exists()}
        if path.is_dir():
            inside = [p for p in path.iterdir() if not p.name.startswith(".")]
            folders = [p for p in inside if p.is_dir()]
            fact["files_directly_inside"] = len(inside) - len(folders)
            fact["folders_inside"] = {p.name: sum(1 for x in p.iterdir() if not x.name.startswith(".")) for p in folders if open_it or self.is_mine(p)}
        elif path.is_file():
            fact["bytes"] = path.stat().st_size
            if path.suffix.lower() in SOUNDS and (open_it or self.is_mine(path)):
                fact["heard"] = structure(path, 1500)
            if path.suffix.lower() == ".pdf":
                data = path.read_bytes()
                fact["real_pdf"] = data[:5] == b"%PDF-"
                fact["pages"] = len(re.findall(rb"/Type\s*/Page\b", data))
            if (open_it or self.is_mine(path)) and path.suffix.lower() in TEXT | set(WRITERS) | {".pdf"}:
                try:
                    fact["content_read_back"] = read_text(path, 9000 if path.suffix.lower() in CODE else 2500)
                    fact["structure_read_back"] = structure(path, 3800)
                except (Unreadable, OSError):
                    fact["content_read_back"] = "cannot be opened: damaged or protected"
        return fact
