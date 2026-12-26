from __future__ import annotations

import re
from collections.abc import Iterable

from core.computer_use.policy import fold, host_of
from runtime.mirror.things import Thing

_MESSENGER = re.compile(r"(^|\.)(whatsapp\.com|messenger\.com|telegram\.org|slack\.com|discord\.com|teams\.microsoft\.com|teams\.live\.com)$")
_WRITES = re.compile(
    r"\b(ecri[stvrz]\w*|envoi\w*|envoy\w*|repond\w*|dis|text|send|write|reply|answer|tell|escrib\w*|envia\w*|manda\w*|dile|responde\w*|escrev\w*|diz|diga)\b|^message\b"
)
_READS = re.compile(r"\b(lis|lire|lit|read|leer|lee|ler|leia|resum\w*|summar\w*|dis[- ]moi|tell me|dime|me diga|tradui\w*|translat\w*|verifi\w*|check\w*|supprim\w*|delete|appel\w*|call)\b")
WORDS = frozenset(
    "new chat chats message messages search start or type write send reply back close cancel menu more options unread all favorites groups group attach emoji emojis sticker stickers list results contacts contact"
    " nouvelle nouveau discussion discussions rechercher recherche demarrer ou une un ecrire ecrivez taper tapez saisir entrez envoyer repondre retour fermer annuler plus d options non lues lus toutes tous favoris groupes groupe"
    " joindre inserer liste resultats nom name numero number input textbox text field zone de texte champ saisie the a to in and et des du la le les"
    " whatsapp web messenger telegram signal slack discord teams wds ic filled light outline refreshed"
    " nuevo nueva chat buscar escribe escribir un mensaje enviar volver cerrar cancelar nova conversa pesquisar escreva mensagem voltar fechar".split()
)
ROW_ROLES = ("row", "listitem", "option", "gridcell", "treeitem")
FIELD_ROLES = ("field", "textbox", "combobox", "searchbox")
_PRESSED = (*ROW_ROLES, *FIELD_ROLES, "button", "tab", "link", "menuitem", "item")
_FLAGS = ("disabled", "checked", "expanded", "selected", "pressed")
MOST_LINES = 70


def is_messenger(url: str) -> bool:
    return bool(_MESSENGER.search(host_of(url)))


def only_writes(words: str) -> bool:
    said = fold(words)
    return bool(_WRITES.search(said)) and not _READS.search(said)


def bare(text: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", fold(text)).split())


class PageVeil:
    def __init__(self, asked: str) -> None:
        self.said = set(bare(asked).split())
        self.mine: list[str] = []
        self.message = ""
        self.proved = False

    def hears(self, text: str) -> None:
        self.said |= set(bare(text).split())

    def wrote(self, text: str, message: bool = False) -> None:
        self.message = text if message else self.message
        self.mine.append(bare(text))
        self.hears(text)

    def name(self, text: str, field: bool = False) -> str:
        words = bare(text).split()
        if words and all(word in self.said or word in WORDS for word in words):
            return " ".join(text.split())
        told = [word for word in dict.fromkeys(words) if word in self.said or word in WORDS]
        named = any(word in self.said and word not in WORDS and len(word) > 1 for word in told)
        return f"{' '.join(told)} (with other words kept private)" if told and (named or field) else ""

    def value(self, state: str) -> str:
        found = re.search(r'= "(.*)"', state, re.S)
        if found is None:
            return ""
        held = bare(found[1])
        if not found[1].strip():
            return " = empty"
        return f' = "{found[1]}"' if held and self.is_mine(found[1]) else " = (private)"

    def is_mine(self, text: str) -> bool:
        held = bare(text)
        return any(one == held or len(held) > 40 and one.startswith(held) for one in self.mine)

    def line(self, thing: Thing) -> str:
        name = self.name(thing.title, thing.role in FIELD_ROLES)
        if thing.role not in _PRESSED or not name and thing.role not in FIELD_ROLES:
            return ""
        before = thing.state.split('= "', 1)[0].split()
        flags = [flag for flag in _FLAGS if flag in before]
        return f"{thing.ref} {thing.role} « {name or 'a field'} »{self.value(thing.state)}" + (f" ({', '.join(flags)})" if flags else "")

    def over(self, things: Iterable[Thing]) -> list[str]:
        told, hidden = [], 0
        for thing in things:
            line = self.line(thing)
            if line and len(told) < MOST_LINES:
                told.append(line)
            else:
                hidden += 1
        return told + ([f"({hidden} other things of this page stay on this Mac and are not shown to you)"] if hidden else [])

    def shows(self, thing: Thing) -> bool:
        return bool(self.line(thing))
