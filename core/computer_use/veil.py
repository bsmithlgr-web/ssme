from __future__ import annotations

import plistlib
import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from core.computer_use.policy import fold

SHELVES = ("/System/Applications", "/Applications", "/System/Applications/Utilities", "/Applications/Utilities", str(Path.home() / "Applications"))
_APPLE_WORDS = "/System/Library/Frameworks/AppKit.framework/Resources"
FRAMES = ("/System/Library/PrivateFrameworks", "/System/Library/Frameworks", "/System/iOSSupport/System/Library/PrivateFrameworks")
KIN = {
    "MobileSMS": ("ChatKit", "Messages", "IMDaemonCore"), "FaceTime": ("ConversationKit", "FaceTime", "CommunicationsUI"), "Notes": ("Notes",), "AddressBook": ("Contacts", "AddressBook"),
    "iCal": ("Calendar", "EventKitUI"), "reminders": ("Reminders",), "mail": ("Mail", "Email"), "Photos": ("Photos", "PhotoLibrary"), "VoiceMemos": ("VoiceMemos",), "journal": ("Journal",),
    "Maps": ("Maps", "MapsUI", "MapsSupport"), "weather": ("Weather", "WeatherUI", "WeatherCore", "WeatherFoundation"),
}
SPOKEN = ("en", "English", "Base", "fr", "French", "es", "Spanish", "pt", "Portuguese")
ALWAYS = frozenset(
    "new add done cancel save delete send search close open back edit share more options title note notes name first last company phone mobile email address date time to message body today tomorrow all day"
    " list lists list view sidebar menu window untitled nouveau ajouter fermer envoyer rechercher annuler enregistrer nom prenom titre minimise zoom".split()
)


_TIMES = frozenset(
    "january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec monday tuesday wednesday thursday friday saturday sunday mon tue wed thu fri sat sun"
    " janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre lundi mardi mercredi jeudi vendredi samedi dimanche lun mar mer jeu ven sam dim am pm at a from to de until noon midnight today tomorrow aujourd hui demain".split()
)


_DATES = ("DateTimeArea", "DateField", "TimeField")
_LINKS = frozenset("am pm at a from to de until".split())
_CLOCK = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|(?<![\d:.])\d{1,2}\s?[:h]\s?\d{2}(?::\d{2})?(?![\d:.])")


_QUANTITY = re.compile(r"(about |env\w*\.? |≈ ?|~ ?)?\d[\d.,]*\s?(km|m|mi|miles?|h|hr|hrs|hours?|heures?|min|mins|minutes?)\b\.?", re.I)


def _is_quantity(text: str) -> bool:
    return bool(_QUANTITY.search(text)) and not re.sub(r"[\W_]+", "", _QUANTITY.sub("", text))


def _is_time(text: str) -> bool:
    rest, clocks = _CLOCK.subn(" ", text)
    words = _bare(rest).split()
    numbers = [word for word in words if re.fullmatch(r"\d{1,2}(st|nd|rd|th|h|am|pm)?|(19|20)\d{2}", word)]
    names = [word for word in words if word in _TIMES]
    if len(numbers) + len(names) != len(words) or len(numbers) > 2:
        return False
    return clocks > 0 and not numbers or any(word not in _LINKS for word in names)


@lru_cache(maxsize=1)
def _shelf() -> dict[str, Path]:
    found: dict[str, Path] = {}
    for shelf in map(Path, SHELVES):
        for app in shelf.glob("*.app") if shelf.is_dir() else ():
            try:
                found.setdefault(str(plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"]).lower(), app)
            except (OSError, KeyError, ValueError, plistlib.InvalidFileException):
                continue
    return found


def _said_in(folder: Path) -> Iterable[str]:
    tables = [*folder.glob("*.loctable"), *(f for tongue in SPOKEN for f in folder.glob(f"{tongue}.lproj/*.strings"))]
    for table in tables:
        try:
            held = plistlib.loads(table.read_bytes())
        except (OSError, ValueError, plistlib.InvalidFileException):
            continue
        for words in [held[t] for t in SPOKEN if isinstance(held.get(t), dict)] if table.suffix == ".loctable" else [held]:
            for value in words.values():
                if isinstance(value, str):
                    yield value


@lru_cache(maxsize=24)
def labels_of(identity: str) -> frozenset[str]:
    app = _shelf().get(identity.lower())
    kin = next((names for mark, names in KIN.items() if identity.lower().endswith(mark.lower())), (identity.rsplit(".", 1)[-1],))
    folders = [app / "Contents/Resources"] if app is not None else []
    folders += [frame / part for home in map(Path, FRAMES) if home.is_dir() for name in kin for frame in home.glob(f"{name}*.framework") for part in ("Resources", "Versions/A/Resources")]
    folders += [Path(_APPLE_WORDS)]
    known = {_bare(said) for folder in dict.fromkeys(folders) if folder.is_dir() for said in _said_in(folder)}
    return frozenset(k for k in known if k and "%" not in k and len(k) <= 120)


HAS_KEYBOARD = "(has the keyboard)"
_NOTES = r"((?: \((?:selected|disabled|has the keyboard)\))*)$"
_ERASES = re.compile(r"(^|\+)(delete|backspace)$|cmd\+x$")
_FIELD = re.compile(r"a\d+ (TextArea|TextField|ComboBox|SearchField) «(.*?)»(?: = (.*?))?" + _NOTES, re.S)
UNSEEN = "You cannot see what this would change, and it may belong to the person. Select the thing asked for by its name, or open it, and act only once its name is shown in the window."


def _bare(text: str) -> str:
    return " ".join(re.sub(r"[^\w&]+", " ", fold(text)).split())


class Veil:
    def __init__(self, identity: str, asked: str) -> None:
        self.labels = labels_of(identity)
        self.people = re.search(r"(addressbook|mobilesms|facetime|mail|photos|mobilephone)$", identity.lower()) is not None
        self.words = set(_bare(asked).split())
        self.written: list[str] = []
        self.mine = False
        self.unseen_choice = False

    def wrote(self, text: str) -> None:
        self.words |= set(_bare(text).split())

    def _named(self, text: str) -> bool:
        bare = _bare(text)
        return bool(bare) and bare not in self.labels and self.open(text) and any(word in self.words and word not in ALWAYS and word not in _TIMES for word in bare.split())

    def shows_it(self, lines: list[str]) -> bool:
        if self.unseen_choice:
            return False
        for line in lines:
            field = _FIELD.match(line)
            if field and field[1] != "SearchField" and _bare(field[2]) not in ("search", "rechercher") and field[3] != "(private)" and self._named(field[3] or ""):
                return True
            chosen = re.match(r"a\d+ \w+ «(.*?)».*\(selected\)", line, re.S)
            if chosen and self._named(chosen[1]):
                return True
        return False

    def allows(self, action: str, text: str, line: str, lines: list[str], erases: bool = False) -> bool:
        key = text.lower().replace(" ", "")
        wipes = action == "key" and _ERASES.search(key) is not None
        if not (erases or wipes or action in ("write", "type", "fill")):
            return True
        if not any(row.startswith("[") for row in lines):
            return False
        held = _FIELD.match(line) if action == "write" and line else next((found for row in lines if HAS_KEYBOARD in row and (found := _FIELD.match(row))), None)
        if not erases and held is not None:
            return self.mine or held[3] != "(private)" or self.shows_it(lines)
        return self.shows_it(lines) if erases or wipes else True

    def did(self, action: str, before: list[str]) -> None:
        if action in ("write", "type", "fill"):
            self.mine = True
        elif action == "key":
            focus = next((found for row in before if HAS_KEYBOARD in row and (found := _FIELD.match(row))), None)
            self.mine = focus is not None and (self.mine or focus[3] != "(private)")
        elif action not in ("see", "look", "scroll"):
            self.mine = False

    def open(self, text: str, listed: bool = False) -> bool:
        text = text.removeprefix("beside ")
        bare = _bare(text)
        if _is_time(text) or _is_quantity(text):
            return True
        if not bare or bare in self.labels and not listed or re.fullmatch(r"[\d ]{1,4}|no name at x \d+ y \d+", bare):
            return True
        return all(word in self.words or word in ALWAYS for word in bare.split())

    def over(self, lines: list[str]) -> list[str]:
        out, hidden = [], 0
        self.unseen_choice = False
        for line in lines:
            if line.startswith("(no window yet"):
                out.append(line)
                continue
            window = re.match(r"\[(\w+)\] (.*)$", line, re.S)
            if window:
                out.append(line if self.open(window[2]) else f"[{window[1]}] (private)")
                continue
            found = re.match(r"(a\d+) (\w+) «(.*?)»(?: = (.*?))?" + _NOTES, line, re.S)
            if not found:
                hidden += 1
                continue
            ref, role, title, value, state = found.groups()
            seen, kept = role in _DATES or self.open(title, self.people and role in ("Row", "Cell")), value is None or self.open(value)
            if not seen and role in ("Row", "Cell", "StaticText", "Image", "Link", "Group", "Heading", "List", "Unknown", "LayoutItem"):
                hidden += 1
                self.unseen_choice = self.unseen_choice or "(selected)" in state
                continue
            if role in ("TextArea", "TextField") and not (value or "").strip():
                out.append(f"{ref} {role} «{title if seen else 'a field'}» = empty{state}")
                continue
            out.append(f"{ref} {role} «{title if seen else '(private)'}»" + ("" if value is None else f" = {value if kept else '(private)'}") + state)
        return out + ([f"({hidden} personal lines stay on this Mac and are not shown to you)"] if hidden else [])
