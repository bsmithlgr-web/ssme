from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlparse

CATEGORIES = ("send", "publish", "pay", "delete", "account", "legal", "submit", "share")
PERMIT_SECONDS = 180.0
_PRIVATE_HOSTS = re.compile(
    r"(^|\.)(whatsapp|messenger|telegram|signal|slack|discord|teams|outlook|protonmail|icloud|paypal|doctolib|ameli|impots)\."
    r"|^(mail|messages|accounts|myaccount|drive|docs|calendar|photos|banking|bank)\."
)

_LABELS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "pay",
        re.compile(
            r"^(payer|pay|acheter|buy|achat|commander|checkout|place (your )?order|order now|passer (la |ma )?commande"
            r"|regler|purchase|subscribe|s'abonner|abonner|virer|transferer|transfer|donate|faire un don)\b"
        ),
    ),
    (
        "delete",
        re.compile(
            r"^(supprimer|delete|remove|effacer|erase|vider|empty|resilier|desactiver|deactivate|detruire|destroy"
            r"|retirer|discard|corbeille|trash|annuler (la |ma |l'|mon )|cancel (my |the )?(order|subscription|plan|account|booking))"
        ),
    ),
    (
        "publish",
        re.compile(r"^(publier|publish|poster(?! (du|des?|de l[a']?|d'|of|for|film|image)\b)|post|tweeter|tweet|mettre en ligne|go live|diffuser)(?!s)\b"),
    ),
    (
        "send",
        re.compile(r"^(envoyer|send|send message|repondre|reply|wds-ic-send.*|send-?(filled|light|button)?|transmettre)\b"),
    ),
    (
        "account",
        re.compile(
            r"^(s'inscrire|inscription|sign ?up|register|creer (un |mon )?compte|create (an |my )?account"
            r"|changer (le |mon )?mot de passe|change password|autoriser|authorize|allow access|deconnecter|log ?out|sign ?out)\b"
        ),
    ),
    (
        "legal",
        re.compile(
            r"^(tout accepter|accepter tout|accept all|allow all|j'accepte|i agree|agree|accepter (et|les)|accept (and|terms|cookies))\b"
        ),
    ),
    ("submit", re.compile(r"^(soumettre|submit|valider|confirmer|confirm|finaliser|finalize|signer|sign)\b")),
    ("share", re.compile(r"^(partager avec|share with|inviter|invite)\b")),
)
_COMPOSER = re.compile(r"\b(message|repl|repon|comment|chat|tweet|post|mail|e-mail|corps|body)|^(type|write|ecri(re|s|vez)|escrib\w*|escrev\w*|digite) (to|a|au|aux|para)\b")
_GENERIC = frozenset({"submit"})


@dataclass(frozen=True)
class Gate:
    category: str
    label: str
    reason: str


@dataclass(frozen=True)
class Blocked:
    reason: str


@dataclass
class Permit:
    category: str
    host: str
    digest: str
    expires_at: float


def fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", plain).strip().lower()


def draft_digest(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def is_private(url: str) -> bool:
    return bool(_PRIVATE_HOSTS.search(host_of(url)))


_COMMITS = re.compile(
    r"^(submit|send|confirm|complete|finali[sz]e|place|valider|confirmer|envoyer|finaliser|terminer|soumettre|passer|enviar|confirmar|finalizar)\b.{0,18}\b(orders?|purchase|booking|reservation|payment|checkout"
    r"|commandes?|achats?|paiement|pedido|compra|reserva|pago|pagamento)\b"
)
_BOOKS = re.compile(r"^(je reserve|reserver|reserve|book|reservar)\b(?! (history|online help|list|title|store|club))")


def books(label: str) -> bool:
    return bool(_BOOKS.search(fold(label)))


def _label_category(name: str) -> Optional[tuple[str, str]]:
    for part in name.split("|"):
        label = part.strip()
        if not label or len(label) > 70:
            continue
        if _COMMITS.search(fold(label)):
            return "pay", label
        for category, pattern in _LABELS:
            if pattern.search(fold(label)):
                return category, label
    return None


_NO = r"(\b(sans|ne|pas|jamais|aucun|surtout pas|without|don't|do not|never|no|sin|sem|nao|non)\b|\bn')"
_REFUSED = {
    "send": r"envo|send|mand|enviar|enviad|repond|expedi",
    "publish": r"publi|post|partag|en ligne",
    "pay": r"pay|achet|command|regl|buy|purchase|order|compra|pagar",
    "delete": r"supprim|effac|enlev|delet|remov|borr|elimin|apag",
    "account": r"compte|account|cuenta|conta\b|inscri|sign up",
    "legal": r"accept|sign|contrat|condition|terms",
    "submit": r"valid|soumet|submit|confirm|enregistr|envo|inscri",
    "share": r"partag|share|compart",
}


_WANTED = {**_REFUSED, "submit": _REFUSED["submit"] + r"|\bsav(e|ing)|\bfill|rempli|saisi|\benter|guarda|rellen|preench|salv", "delete": _REFUSED["delete"] + r"|corbeille|poubelle|trash|\bjett|nettoi|clean|desinstall|uninstall|retir"}


def asked_for(words: str, category: str) -> bool:
    return category in _WANTED and bool(re.search(_WANTED[category], fold(words))) and category not in really_forbidden(words, [category])


def really_forbidden(words: str, categories: list[str]) -> list[str]:
    said = fold(words)
    return [c for c in categories if c in _REFUSED and re.search(rf"{_NO}[^.;!?]{{0,40}}?({_REFUSED[c]})", said)]


_ONLY_READY = re.compile(
    r"\bsans (l[ae'] ?|les |l'|rien )?(passer|envoyer|valider|payer|commander|confirmer|publier|acheter|soumettre|finaliser|reserver|appuyer|poster|vendre)\b(?!\s+(de|d'|plus|trop|a|au|aux|par)\b)"
    r"|\b(ne |n')(l[ae'] ?|les |l')?(passe|envoie|valide|paie|paye|commande|confirme|publie|achete|finalise|reserve|poste|vend)s? (pas|rien|surtout pas)\b"
    r"|\bwithout (sending|placing|paying|submitting|buying|confirming|ordering|publishing|booking)\b|\b(do not|don't) (send|place|pay|submit|buy|confirm|order|publish|book|sell) (it|them|anything)\b"
    r"|\bsin (enviar|pagar|confirmar|comprar|publicar)(lo|la|los|las)?\b(?!\s+(mas|a)\b)"
)


def only_ready(words: str) -> list[str]:
    return ["send", "publish", "pay", "submit"] if _ONLY_READY.search(fold(words)) else []


HARMLESS_APPS = re.compile(r"^com\.apple\.(calculator|grapher|chess|dictionary|digitalcolormeter|fontbook)$", re.I)
PERSONAL_APPS = re.compile(
    r"^com\.apple\.(mail|mobilesms|notes|photos|addressbook|ical|reminders|facetime|safari|findmy|health|journal|voicememos|mobilephone|maps|weather)$"
    r"|whatsapp|telegram|signal|slack|discord|teams|outlook|zoom|chrome|firefox|bank|wallet",
    re.I,
)


def is_keypad(lines: list[str]) -> bool:
    keys = {found[1] for line in lines if (found := re.match(r"a\d+ Button «(\d)»", line))}
    return len(keys) >= 9


def label_gate(name: str) -> Optional[Gate]:
    found = _label_category(name)
    return Gate(found[0], found[1], "label") if found else None


_TRADE = re.compile(
    r"^(buy|sell|long|short|acheter|vendre|achat|vente|trade|place (the |an |your )?order|(passer|placer|envoyer|valider) (l'|un |mon )?ordre"
    r"|ouvrir (une |la )?position|open (a )?position|fermer (la |ma )?position|close (the |my )?position|swap|convertir|convert|deposer|deposit|withdraw|parier|(place|placer) (a |le |mon )?(bet|pari)|bet|miser|stake)\b"
)
_MARKETS = re.compile(
    r"(^|\.)(binance|coinbase|kraken|bybit|okx|kucoin|bitget|crypto|uniswap|metatrader\w*|metaquotes|tradingview|etoro|robinhood|interactivebrokers|degiro|boursorama|bourse\w*|trading212|trade\w*|xtb|plus500|exness|deriv|avatrade|oanda|forex|fxcm|bet\w*|\w*casino\w*|pmu|1xbet)\."
)
_MARKET_WORDS = re.compile(r"\b(lots?|leverage|levier|effet de levier|stop[ -]?loss|take[ -]?profit|bid|ask|carnet d'ordres|order book|spread|margin|marge|equity|pips?|portefeuille|wallet|cote|odds)\b")


def market_order(label: str, host: str, text: str) -> Optional[Blocked]:
    if host in ("apercu.ssme", "localhost", "127.0.0.1") or not _TRADE.search(fold(label)):
        return None
    if _MARKETS.search(f"{host}.") or len(set(_MARKET_WORDS.findall(fold(text)))) >= 2:
        return Blocked("placing an order on a market, a bet or a transfer belongs to the user, who presses this button alone. Leave everything prepared and say so")
    return None


def is_composer(element: Optional[dict[str, Any]]) -> bool:
    if not element or not element.get("editable") or element.get("search"):
        return False
    return bool(element.get("multiline") and _COMPOSER.search(fold(str(element.get("name", "")))))


def check_press(element: Optional[dict[str, Any]]) -> Optional[Gate | Blocked]:
    if not element or element.get("broad"):
        return None
    if element.get("editable") and str(element.get("type")) not in ("submit", "image", "button"):
        return None
    found = _label_category(str(element.get("name", "")))
    if element.get("submits") and element.get("formHasPassword"):
        return Blocked("signing in belongs to the user")
    if found is not None and not (element.get("search") and found[0] in ("submit", "send")):
        return Gate(found[0], found[1], "label")
    if element.get("submits") and element.get("method") == "post" and not element.get("search"):
        return Gate("submit", str(element.get("name", ""))[:70], "form")
    return None


def check_enter(element: Optional[dict[str, Any]]) -> Optional[Gate | Blocked]:
    if not element:
        return None
    if element.get("password") or (element.get("formHasPassword") and element.get("editable")):
        return Blocked("signing in belongs to the user")
    if not element.get("editable"):
        return check_press(element)
    if is_composer(element):
        return Gate("send", str(element.get("name", ""))[:70], "composer")
    if not element.get("multiline") and element.get("method") == "post" and not element.get("search"):
        return Gate("submit", str(element.get("name", ""))[:70], "form")
    return None


def check_typing(element: Optional[dict[str, Any]], text: str) -> Optional[Gate | Blocked]:
    if element and element.get("password"):
        return Blocked("passwords are never typed by the engine")
    if "\n" in text and element and not (element.get("multiline") and not is_composer(element)):
        return check_enter(element)
    return None


class PermitBook:
    def __init__(self) -> None:
        self._permits: list[Permit] = []

    def grant(self, category: str, url: str, drafts: str) -> None:
        self._permits.append(
            Permit(category, host_of(url), draft_digest(drafts), time.monotonic() + PERMIT_SECONDS)
        )

    def spend(self, gate: Gate, url: str, drafts: str) -> bool:
        now = time.monotonic()
        self._permits = [p for p in self._permits if p.expires_at > now]
        for permit in self._permits:
            same_kind = permit.category == gate.category or gate.category in _GENERIC
            if same_kind and permit.host == host_of(url) and permit.digest == draft_digest(drafts):
                self._permits.remove(permit)
                return True
        return False

    def clear(self) -> None:
        self._permits.clear()
