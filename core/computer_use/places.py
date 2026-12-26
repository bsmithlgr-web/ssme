from __future__ import annotations

import re
from urllib.parse import urlsplit

from core.computer_use.reading import plain

SITES = {
    "wikipedia": "https://fr.wikipedia.org/",
    "whatsapp": "https://web.whatsapp.com/",
    "youtube": "https://www.youtube.com/",
    "gmail": "https://mail.google.com/",
    "google docs": "https://docs.google.com/document/",
    "google sheets": "https://docs.google.com/spreadsheets/",
    "google maps": "https://www.google.com/maps",
    "google traduction": "https://translate.google.com/",
    "openstreetmap": "https://www.openstreetmap.org/",
    "excalidraw": "https://excalidraw.com/",
    "todomvc": "https://demo.playwright.dev/todomvc/",
    "canva": "https://www.canva.com/",
    "figma": "https://www.figma.com/",
    "notion": "https://www.notion.so/",
    "spotify": "https://open.spotify.com/",
    "bbc afrique": "https://www.bbc.com/afrique",
    "bbc": "https://www.bbc.com/",
    "github": "https://github.com/",
    "python": "https://www.python.org/",
    "word": "https://word.cloud.microsoft/",
    "excel": "https://excel.cloud.microsoft/",
}
DIRECTORY = """
- a country, a city, a person, a thing, history, science: https://fr.wikipedia.org/wiki/NAME, where NAME is the exact article title with a capital letter. For the population of Dakar it is Dakar, not Senegal.
- news: https://www.francetvinfo.fr/ (sections /monde/ /sports/ /economie/ /culture/ /sciences/espace/ /politique/), Africa https://www.bbc.com/afrique or https://www.rfi.fr/fr/afrique/, Senegal https://www.seneweb.com/
- weather: https://wttr.in/CITY?lang=fr
- currencies: https://www.xe.com/currencyconverter/convert/?Amount=1&From=EUR&To=XOF
- cooking: https://www.marmiton.org/recettes/recherche.aspx?aqt=WORDS
- places and addresses: https://www.openstreetmap.org/search?query=WORDS
- films in cinemas: https://www.allocine.fr/film/aucinema/
- programming: https://developer.mozilla.org/fr/search?q=WORDS or https://github.com/search?q=WORDS&type=repositories
- research papers: https://arxiv.org/search/?query=WORDS&searchtype=all
- anything else: the official site of the thing, or https://marginalia-search.com/search?query=ENGLISH+WORDS""".strip()
REFUSING = frozenset({"bing.com", "duckduckgo.com", "html.duckduckgo.com", "search.brave.com", "ecosia.org", "startpage.com", "qwant.com", "mojeek.com"})
_HUMAN = re.compile(
    r"not a robot|pas un robot|unusual traffic|trafic exceptionnel|made by a human|verify (that )?you are (a )?human|etes (bien )?(un )?humain"
    r"|checking your browser|captcha|bots use duckduckgo|complete the (following )?(challenge|security check)|press and hold"
)
_ADDRESS = re.compile(r"\b((?:https?://)?(?:[a-z0-9-]+\.)+(?:com|org|net|fr|io|dev|sn|info|edu|gouv\.fr|co|app|ai)(?:/[^\s,;]*)?)", re.I)


TELL = """You are SSME, a computer-use engine. Answer the person in their language, in one or two natural spoken sentences, only from the facts. If the facts do not hold the answer, say so simply."""


def refuses_robots(url: str) -> bool:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    if re.fullmatch(r"google\.[a-z.]{2,6}", host):
        return urlsplit(url).path.rstrip("/") in ("", "/search")
    return host in REFUSING


def human_check(title: str, text: str) -> bool:
    return len(text) < 2500 and bool(_HUMAN.search(plain(f"{title}\n{text}")))


def known_place(*texts: str) -> str:
    for text in texts:
        address = _ADDRESS.search(text)
        if address:
            found = address.group(1)
            return found if found.startswith("http") else f"https://{found}"
        low = plain(text)
        for name, url in SITES.items():
            if re.search(rf"\b{re.escape(name)}\b", low):
                return url
    return ""
