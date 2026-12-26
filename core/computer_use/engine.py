from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import time
from collections import Counter, deque
from dataclasses import dataclass, replace
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator, Awaitable, Callable, Optional, TypeVar
from urllib.parse import unquote, urlsplit

from PIL import Image, ImageChops, ImageDraw
from playwright.async_api import Error as PlaywrightError

from agents.models.base import ComputerModel, Conversation, ModelError, ToolCall, ToolResult, Turn, Usage
from core.arbitration.arbiter import TransactionArbiter
from core.computer_use import drawing, prompts, tracing
from core.computer_use.mission import (
    TERMINAL,
    Approval,
    Brief,
    ComputerMission,
    MissionState,
    Step,
)
from core.computer_use.policy import (
    PERSONAL_APPS,
    asked_for,
    books,
    label_gate,
    really_forbidden,
    CATEGORIES,
    Blocked,
    Gate,
    PermitBook,
    check_enter,
    check_press,
    check_typing,
    draft_digest,
    fold,
    host_of,
    is_keypad,
    is_private,
    market_order,
    only_ready,
)
from core.computer_use.places import human_check, known_place, refuses_robots
from core.computer_use.reading import claims_undone_work, compute, elided, opening, plain, refuses, related_lines, spoken_number, tongue, poorer, unfounded, without_false_files
from core.computer_use.curves import plot, pretty, value_at
from core.computer_use.habits import Habits
from core.computer_use.lesson import MATHS, STOPS, Lesson, board, fault, heard_number, once
from core.computer_use.roads import Roads
from core.computer_use.veil import HAS_KEYBOARD, SHELVES, UNSEEN, Veil
from core.computer_use.page_veil import FIELD_ROLES, ROW_ROLES, PageVeil, bare, is_messenger, only_writes
from core.computer_use import lengths, passages
from core.computer_use.sums import another_template, dead_totals, false_sums, in_the_chooser, samples_left, sober, table_faults, told_total
from core.computer_use.tongues import told as in_tongue
from core.computer_use.watch import CARD_SECONDS, Watches, card, same_news
from core.computer_use.works import Works
from core.journal.causal_journal import CausalJournal
from core.missions.models import HandleLease, Permission, TargetBinding, new_id
from runtime.energy import energy
from runtime.files.documents import IWORK, Unreadable, iwork_pictures, page_html, read_text
from runtime.files.hand import FileHand, FileTrouble
from runtime.files.office import MADE, OFFICE, Office
from runtime.files.probe import about
from runtime.files.ear import placed
from runtime.files.sheets import ASK, opened, read_sheet, sheet, tells_nothing
from runtime.files.structure import SOUNDS, structure
from runtime.files.workshop import Workshop, project_files
from runtime.mirror.browser import PREVIEW, VIEW_HEIGHT, VIEW_WIDTH, Frame, MirrorBrowser, MissionSpace, SpaceError, to_playwright_key
from runtime.mirror import duel, reflex
from runtime.mirror.boards import as_text, boards, samples
from runtime.mirror.letters import in_lines, letters
from runtime.mirror.regular import DualMirror
from runtime.mirror.rows import all_rows
from runtime.mirror.strokes import safe_svg, strokes
from runtime.mirror.things import Found, blank, changed_dots, effect, followed, shows, money_changed

T = TypeVar("T")
TALK_SECONDS = 300.0
NEEDS_A_KEY = "Il me faut une clé de modèle pour ce travail : le petit modèle de ton Mac ne sait que lire et remplir des pages simples. Ajoute une clé avec : ./ssme key nvidia --window"
GIVE_UP_AFTER = 7
SAME_WALL = 5
PASSAGE_SECONDS = 150.0
PASSAGE_BEAT = 0.4
REOPENED_AT_MOST = 6
FRESH_EYE_AT = 4
PROGRAMS = frozenset({".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".html", ".css", ".sh", ".rb", ".php", ".java", ".c", ".cpp", ".go", ".rs", ".swift"})
FILE_TOOLS = ("files", "read_file", "write_file", "edit_file")
NO_PAGE = "No page is open, so there is nothing to click or type here. To read a file use read_file with its exact path; to change anything in it, its zoom or its layout included, use run_code; to look for one use files with find."
ON_IT = {
    "fr": "D'accord, je m'en occupe.",
    "en": "Okay, I'm on it.",
    "es": "Vale, me pongo a ello.",
    "pt": "Certo, já trato disso.",
    "it": "Va bene, ci penso io.",
    "de": "Alles klar, ich kümmere mich darum.",
}
ON_DISK = "Checked on the disk. If this completes the task, finish now without looking again."
MANY_FILES = 30
STUCK = (
    "[engine] {count} turns in a row changed nothing. The same thing again will not work. If the lines read on this page already "
    "hold what was asked, call finish now. Otherwise take another road: open_url with the direct address, a search, read_page, or scroll."
)
FACTS_SECONDS = 600.0
Listener = Callable[[str, ComputerMission, dict[str, Any]], None]
SKIPPED = "Not executed: an earlier action in this turn failed."
TRY_FIRST = (
    "[engine] You have not tried anything yet, so you cannot be blocked. Act first: mac_app with list, then open, for an application of the Mac; "
    "files with find for a file or a folder; open_url for the web. Give up only after a real attempt has failed, and say what it answered."
)
ALLOW_ME = (
    "Mes mains attendent un accord de ton Mac : Accessibilité. Clique sur le bouton quand tu veux, et allume SSME dans la liste, une seule fois. "
    "Je continue tout seul après."
)
SCREEN_ASKED = re.compile(r"\b(captur\w*|ecran|screen\w*|enregistr\w*|film\w*|record\w*|pantalla|tela)\b")
ONLY_THOUGHT = {"fr": "Ce que je crois, à vérifier :", "en": "What I believe, to be checked:", "es": "Lo que creo, por comprobar:", "pt": "O que acredito, a verificar:"}
_DOCUMENTS = {".csv", ".tsv", ".xlsx", ".xls", ".numbers", ".ods", ".docx", ".doc", ".pages", ".odt", ".rtf", ".txt", ".pptx", ".ppt", ".key", ".odp", ".pdf", ".png", ".jpg", ".jpeg", ".heic", ".html", ".mov", ".mp4", ".m4a", ".mp3"}
_MAC_WORDS = (
    r"\b(des)?install\w*|\bbluetooth\b|\bfond d'? ?ecran\b|\bwallpaper\b|\b(capture|enregistre\w*|filme\w*) (de |d'|mon |ton |l'|cet |my |the )*(ecran|screen)\b|\bscreenshot\b"
    r"|\b(re|de)?connect\w* .{0,24}\b(casque|ecouteurs?|enceinte|airpods|clavier|souris|manette|headphones|earbuds|speaker|keyboard|mouse)\b"
    r"|\b(ralenti\w*|rame|slow\w*|memoire vive|ram|batterie|battery|volume du (son|mac)|le volume (a|de) )\b|\b(ferme\w*|quitte\w*|desinstalle\w*|supprime\w*|retire\w*|deplace\w*|close|quit|uninstall) (de |l'|toutes les |une |un |the |my |mon )*(appli\w*|apps?|logiciels?|programmes?)\b"
)
ABOUT_THE_MAC = re.compile(_MAC_WORDS)
MOUSE_LENT = "mouse_borrowed"
APP_ORDERS = ("list", "open", "see", "press", "select", "write", "key", "menu", "play", "save", "quit", "tap", "type", "fill", "drag", "scroll")
SYSTEM_STEPS = {
    "state": "Regarde l'état du Mac",
    "energy": "Regarde ce que le Mac consomme",
    "stop_app": "Ferme {target}",
    "wallpaper": "Change le fond d'écran",
    "screenshot": "Capture l'écran",
    "record": "Enregistre l'écran",
    "bluetooth": "S'occupe du Bluetooth",
    "volume": "Règle le volume",
    "install": "Installe {target}",
    "move_app": "Déplace {target}",
    "remove_app": "Met {target} à la Corbeille",
    "pane": "Ouvre une page des Réglages",
}
HAND_WAIT_SECONDS = 1800.0
HOW_IT_LOOKS = "Describe this page: what is at the top, in the middle, at the bottom, on the left and on the right, the colours of the background and of the texts, tables and charts, and any text cut off, hidden or overlapping."
APP_STUCK = "You work in an application of the Mac: read the last list of its window, name a control exactly as that list writes it, or choose another road, such as a menu, a key, or a row to select first."
APP_SAME = "[engine] Nothing changed in this window. Do not repeat the same action: try key with return, tab, space or an arrow, a menu, or another control.\n"
APP_TAP = "[engine] Nothing changed in this window. Do not repeat the same action: use tap on this control, a real click, or tap with count 2 on what must be chosen first, or a menu or a key.\n"
EYES_AGAIN = 6.0
_SAME_GESTURE: dict[str, dict[str, str]] = {
    "click": {"action": "tap"}, "left_click": {"action": "tap"}, "double_click": {"action": "tap", "count": "2"}, "right_click": {"action": "tap", "button": "right"}, "keypress": {"action": "key"},
}
_MAKES = re.compile(r"\b(make|create|add|write|rename|set up|schedule|cree|creer|ajoute|ajouter|ecris|ecrire|renomme|planifie|crea|anade|escribe|cria|adiciona|escreve)\b")
NOT_MADE = (
    "[engine] In this task you only opened and looked: nothing was made by you, and what the window shows was there before you came. "
    "Make what was asked now, as a new one. If the person clearly wanted no second one, finish and say that it was already there."
)
_LIFE = (
    (r"mobilesms|whatsapp|telegram|signal|slack|discord|teams|messenger", r"messag|\bsms\b|\btext|ecri|write|repond|reply|chat|\bdis\b|\btell\b|escrib|escrev"),
    (r"mail|outlook", r"mail|courriel|correo|inbox|boite de reception"),
    (r"facetime|phone", r"appel|call|telephon|llama|liga"),
    (r"ical|calendar|fantastical", r"calend|agenda|event|evenement|rendez|meeting|reunion|cita|compromisso"),
    (r"remind|todo|things", r"remind|rappel|record|lembr|\btask|tache"),
    (r"notes|journal|bear|notion", r"\bnot|journal|memo"),
    (r"addressbook|contacts", r"contact|numero|phone|adresse|address"),
    (r"photo", r"photo|image|picture|album|foto"),
    (r"\.weather$", r"\bmeteo|weather|temps qu|\btemps\b|forecast|clima|\btiempo\b|tempo\b"),
    (r"\.maps$", r"\bplans?\b|\bmaps?\b|itinerair|\broute|trajet|direction|distance|\bruta|\brota"),
    (r"voicememos", r"dictaphone|voice|memo|enregistr|record"),
)
_SAVES_AS = re.compile(r"(?i)\b(save|export|enregistre\w*|exporte\w*|sauve\w*|guarda\w*|exporta\w*|salv\w*)\b.{0,160}\.(html?|txt|rtf|pages|numbers|key|xlsx|docx|pptx|pdf|csv|png)\b", re.S)
_SURELY_FOR_THEM = re.compile(
    r"\b(mets|lance|joue|passe|fais|play|put on|start|pon|toca|bota)\b[- ]?(moi|nous|me|us)?\b.{0,30}\b(chanson|musique|film|serie|episode|video|clip|song|music|movie|show|cancion|pelicula|musica|filme)\b"
    r"|\b(montre|explique|enseigne|apprends|show|explain|teach|muestra|explica|ensena|mostra|ensina)\b[- ]?(la|le|les|it|them)?[- ]?(moi|nous|me|us)\b"
)
_FOR_THEM = re.compile(
    r"montre|affiche|ecout|entend|regard|\b(r?ouvr\w*|ouvert\w*|open|launch|display|abre\w*|abrir)\b|\b(mets?|joue|lance|passe|fais)\b|\bplay\b|put on|\bshow\b|let me|watch|listen|hear|film|movie|chanson|song|musi[cq]|video|expli|explain|enseign|apprend|teach|"
    r"ecran|screen|chez moi|muestra|escuch|pelicula|cancion|mostra|ouvir|filme"
)
_SAVE_PANEL = re.compile(r"saveAsNameTextField|StaticText «File name:»|StaticText «(Save As|Enregistrer sous|Guardar como|Salvar como)")
_AT_THEIRS = re.compile(r"naviga|brows|chrome|safari|firefox|ecran|screen|chez moi|pantalla|tela|montre|affiche|\b(r?ouvr\w*|lance\w*|open|launch|start|show|display|abre\w*|abrir|mets|va sur|go to)\b")
_IN_MOTION = re.compile(r"\b(video\w*|film\w*|movies?|series?|episodes?|clip\w*|musi\w+|chanson\w*|songs?|ecout\w*|listen|watch|regarder|pelicul\w*|cancion\w*)\b|youtube|youtu\.be|netflix|vimeo|dailymotion|twitch|spotify|deezer|primevideo|disney")
_AT_THEIR_BROWSER = re.compile(r"naviga|brows|chrome|safari|firefox")
_A_FOLDER = re.compile(r"\b(dossiers?|repertoires?|folders?|finder|carpetas?|pastas?)\b")
_UNSEEN = re.compile(r"sans ((me|rien|le|la|les|nous) )*(montrer|afficher|ouvrir)|en arriere[- ]plan|en silence|discretement|dans (le|ton) miroir|in the background|without (showing|opening)|silently|quietly|in (the|your) mirror|en segundo plano|em segundo plano")
_TAKES_THE_SCREEN = re.compile(r"screenshot|screencapture|siri|launchpad|expose|missioncontrol|apps\.launcher|backup\.launcher|screensaver|migrat|bootcamp|diskutility|screensharing", re.I)
_MAKERS = re.compile(r"iwork|textedit|libreoffice|openoffice|microsoft\.(word|excel|powerpoint)|preview$|calculator", re.I)
_ENGAGES = re.compile(r"^(always |toujours )?(allow|autoriser|permitir|install|installer|instalar|turn on|activer|activar|ativar|accept|accepter|aceptar|aceitar|trust|faire confiance|grant|join|rejoindre|call|appeler)\b")
_WATCHES = re.compile(
    r"\b(montre[- ]?(moi|le|la|nous)? (ce que|comment|en direct|ton travail|ton ecran|le miroir)|(je (veux|voudrais|peux)|laisse[- ]moi|fais[- ]moi) (te |le |la )?(voir|regarder|suivre)"
    r"|en direct|en live|show (me|us) (how|what you|your screen|live)|let me (watch|see|follow)|i (want|would like|'d like) to (watch|see|follow)|watch you|live view"
    r"|muestrame (como|lo que)|quiero ver|dejame ver|mostr[ae]-?(me)? (como|o que)|quero ver|deixa-me ver)\b"
)
_OPENS = re.compile(r"^\W*(peux-tu |tu peux |can you |please )?(ouvre|ouvrir|lance|demarre|open|launch|start|abre|inicia)\b")
_LEFT_OPEN = re.compile(r"\b(laiss\w*|gard\w*)\b.{0,40}\bouvert|\b(leave|keep)\b.{0,40}\bopen\b|\b(deja|manten)\b.{0,40}\babiert|\b(deixa|mantem)\b.{0,40}\babert")
_SHOWS = re.compile(r"\b(montre|affiche|mets?[- ](le|la)[- ]a l'ecran|show|display|muestra|mostra|mostre)\b")
_THEIR_SCREEN = re.compile(
    r"\b(mon ecran|sur l'ecran|devant moi|ma fenetre|cette (page|fenetre)|ce (document|fichier|tableau|texte|classeur)|que j'ai ouvert|j'ai (sous les yeux|ouvert)|que je (regarde|vois)|ouvert chez moi"
    r"|my (screen|window)|in front of me|this (page|window|document|file|sheet|table|text)|i have open|i('m| am) looking at|mi pantalla|esta (pagina|ventana)|este documento|minha tela|esta janela)\b"
)
HANDS_DECIDE = (
    "You are the hands of the person: nobody answers questions while you work. Take the most likely choice, the one a careful person would make, go on, and name that choice in one short phrase of your final answer. "
    "Only if nothing can be done without a fact that exists nowhere, finish as blocked and say which fact."
)
_THEIR_PART = re.compile(
    r"\b(connect(e|er|ez|ion)?|identifi\w*|mot de passe|code (recu|sms|de verification)|captcha|robot|humain|sign.?in|log.?in|password|passcode|verification code|human|two.?factor|inicia\w* sesion|contrasena|senha|entrar na conta)\b"
)
_APP_WORDS = re.compile(
    r" (apps?|applications?|logiciels?|programmes?|programs?|aplicacion(es)?|aplicativos?|reglages?|parametres?|settings|preferences|ajustes|fenetres?|windows?|ventanas?|janelas?|ecran|screen|pantalla|tela|mac|bluetooth|wifi|volume"
    r"|devant moi|in front of me|ouvert|open(ed)?|word|excel|powerpoint|office|calculatrice|calculator|notes?|rappels?|calendrier|contacts?|messages?|musique|photos?|plans|meteo|raccourcis) "
)
_PRESSED = re.compile(r"a\d+ (Button|MenuButton|MenuItem|CheckBox|RadioButton|Link|Tab|Switch|PopUpButton) ")
UNSAVED = (
    "The document in {app} is not saved, and the person must never have to do it. Save it yourself now: menu File > Save, a short clear name, in the folder asked or else in Documents, then press Save. "
    "If the application asks anything, such as to replace or to keep, answer it. Then call finish again."
)
SPOKEN_AS = {"en": "English", "fr": "French", "es": "Spanish", "pt": "Portuguese"}
_NEVER_SHOWN = re.compile(r"bank|wallet|chrome|firefox|safari|passwords|keychain", re.I)
_MESSENGERS = re.compile(r"mobilesms|whatsapp|telegram|signal|slack|discord|teams|messenger|mail|outlook", re.I)
MAC_SETTINGS = "com.apple.systempreferences"
MY_EYES = (
    "Mes yeux attendent un accord de ton Mac : Enregistrement de l'écran. Je ne regarde que ma propre fenêtre. "
    "Clique sur le bouton quand tu veux, et allume SSME dans la liste, une seule fois. En attendant, je continue sans voir."
)
DRAW_SECONDS = 22.0
ARTISTS = 3
NO_DOUBLE_CLICK = 0.7
RECOGNISED = 0.95
FAR_TONE = 18.0
FOLLOW_AT_MOST = 60.0
EYE_AWAY = (
    "[engine] You looked several times without acting, so the eye is put away until you act. Every control of the page is in the list of things: click one by its name, there is no need to find where it is. "
    "The text of the page is given to you as well. For a problem to work out, call solve; for a game that moves or has many turns, call reflex."
)
USE_IT = (
    "This page is there to be used, as a person would, with open_url, clicks and typing. Reading or changing its code would fake the result, and the user would be told something false. "
    "If a button stays disabled, something on the page is still missing: look for a list to choose in, an empty field, a box to tick."
)
TEST_SECONDS = 12.0
TEST_JS = """async code => {
  const run = (0, eval)('(async () => {' + code + '\\n})');
  const got = await run();
  return got === undefined ? 'nothing; end the code with return' : typeof got === 'string' ? got : JSON.stringify(got);
}"""
WHO_JS = """(messenger) => {
  const seen = e => { const b = e.getBoundingClientRect(); return b.width > 2 && b.height > 2 && b.bottom > 0 && b.top < innerHeight };
  const said = [...document.querySelectorAll('h1,h2,h3,h4,[role=heading],[aria-selected=true],[aria-current=true],[aria-current=page]')].filter(seen).map(e => e.innerText.replace(/\\s+/g, ' ').trim()).filter(t => t && t.length < 60);
  const fields = [...document.querySelectorAll('textarea,input:not([type=hidden]),[contenteditable=true],[role=textbox]')].filter(seen).map(e => (e.getAttribute('aria-label') || e.getAttribute('placeholder') || '').trim()).filter(t => t && t.length < 60);
  const to = [...document.querySelectorAll('input,textarea,[role=combobox]')].filter(seen).filter(e => /^(to|cc|a|à|para|recipient|destinataire)\\b/i.test((e.name || e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].innerText) || '').trim()) || /@/.test(e.value || '')).map(e => (e.value || e.innerText || '').trim()).filter(t => t && t.length < 90);
  let pane = '';
  const box = messenger ? [...document.querySelectorAll('textarea,[contenteditable=true]')].filter(seen).pop() : null;
  for (let n = box; n && n !== document.body && !pane; n = n.parentElement) {
    const top = n.querySelector('header');
    if (top) pane = ((top.querySelector('[title]') || {}).title || top.innerText || '').split('\\n').map(t => t.trim()).filter(Boolean)[0] || '';
  }
  return { said: pane ? [pane.slice(0, 80)] : [...new Set(said)].slice(0, 8), fields: [...new Set([...to, ...fields])].slice(0, 10) };
}"""
THERE_JS = """(text) => {
  const plain = s => (s || '').toLowerCase().replace(/[^\\p{L}\\p{N}]+/gu, ' ').trim();
  const wanted = plain(text);
  if (!wanted) return 0;
  const same = e => plain(e.textContent) === wanted;
  return [...document.querySelectorAll('span,div,p,li')].filter(e => !e.closest('[contenteditable=true],textarea,input') && same(e) && ![...e.children].some(same)).length;
}"""
VEILED_STEPS = 36
SIGN_IN_SECONDS = 900.0
_RENEWS = re.compile(r"\b(reload|refresh|recharge[rz]|actualise[rz]|recargar|recarregar)\b")
_SEARCHES = re.compile(r"\b(search|recherch\w*|busca\w*|buscar|pesquis\w*)\b")
_NOT_LINKED = re.compile(r"\b(qr|scan\w*|scann\w*|numeris\w*|escane\w*|log ?in|sign ?in|se connecter|connecte[zr]|connexion|link (a|your|with)|lier (un|votre|ton)|inicia\w* sesion|entrar)\b")
BY_HAND = (
    "[engine] So many gestures by hand are slow and blind. The tool reflex plays alone, ten times a second: call reflex with goal, what the page must show at the end."
)
OLD_SHEET = (
    "This sheet already holds a drawing that you did not make in this task. It may be the person's: never erase or cover it. Open a new page or a new file on this site, "
    "or call trace with within, an empty place of the sheet."
)
MIDDLE = (
    "Pressed in the middle of that surface, because no place was given. Give x and y with the target for a point, or drag with the target and points for a stroke, "
    "both counted on that surface from 0 to 1000."
)
SHEET = (
    "[engine] {ref} is a sheet to draw on, in the page itself. For anything made of several parts, your first call is the tool trace, with target {ref} and the whole scene in words: "
    "it composes the figure, keeps the proportions, takes the brush, the colours and the fill tool of the page and draws it all with your mouse. Nothing has to be chosen before. "
    "Strokes by hand are for a detail or a correction afterwards."
)
EXACT_SHEET = (
    "[engine] {ref} is a sheet to draw on, in the page itself. What is asked is made of exact shapes: your first call is the tool lay_shapes, with target {ref} and every shape in one call, each with its place from 0 to 1000 on the sheet, "
    "its colour, and the word written inside it if there is one. It takes the tools and the colours of the page by itself. Nothing has to be chosen before."
)
_EXACT = re.compile(
    r"\b(schema\w*|diagram\w*|flowchart|organigramme|flag|drapeau|bandera|bandeira|plan|floor plan|rectangles?|squares?|carres?|boxes|box|arrows?|fleches?|flechas?|stripes?|bandes?|bands?|charts?|graph\w*|triangles?|geometr\w*|timeline|frise|mind ?map|carte mentale|grid|grille|echiquier)\b"
)
_FREEHAND = (
    re.compile(r"\b(brush|paintbrush|pinceau|pincel|pinsel|pennello)\b"),
    re.compile(r"\b(pencil|pen|crayon|stylo|freehand|free draw|main levee|lapiz|lapis|stift|matita|draw)\b"),
)
_SHUTS = re.compile(r"(close|fermer|ok|done|termine|apply|appliquer|x|×|✕|cerrar|fechar|schliessen|chiudi)")
_GOES_ON = re.compile(
    r"\b(continue|continuer|again|encore|ajoute\w*|add|modifie\w*|change|corrige\w*|fix|finish|finis|termine|complete|same|meme|(ce|mon|le) (dessin|bateau|croquis)|(this|that|my) (drawing|sketch|picture)|anade|agrega|adiciona)\b"
)
_GESTURES = re.compile(r"\b(steps?|how|doing|does|done|actions?|gestures?|hands?|moves?|visible|happens?|happening|shown?|etapes?|gestes?)\b")
_EXPLAINS = re.compile(r"\b(expli\w*|etapes?|resume\w*|raconte\w*|decri\w*|summar\w*|steps?|describe|tell me what|what happens|que se passe|resum\w*|erklar\w*)\b")
_FILLS = re.compile(r"\b(fill|bucket|remplir|remplissage|pot de peinture|rellen\w*|balde|preench\w*|full\w*eimer|farbeimer)\b")
COLLECT = (
    "[engine] You are going down this page by hand. The tool collect goes through the whole list to its end in one call and gives every line once, without missing or counting one twice: call it now, with keep if only some lines matter."
)
_WHOLE_LIST = re.compile(r"\b(combien|nombre|how many|count|total|tous|toutes|all|every|chaque|le moins|la moins|le plus|la plus|cheapest|most|least|cuantos|cuantas|quantos|quantas|wie viele|liste|list)\b")
_KITCHEN = re.compile(r"\b(l'outil|the tool|(check|controle|verification) independant\w*|independent (check|judge)|le juge|the judge|run_code|read_file|mac_app|open_url|the engine|le moteur)\b")
_FILLED_BY_HAND = re.compile(r"\b(nom|name|prenom|e-?mail|courriel|telephone|phone|tel|adresse|address|carte|card|nombre|correo|direccion|nome|endereco)\b[^:]*: (?!empty\b|vide\b)\S")
_EVERY_CASE = re.compile(r"\b(ne \w+ jamais|never \w+|imbattable|unbeatable|toujours \w+|always \w+|dans tous les cas|in every case|quoi qu'il arrive|whatever happens|nunca \w+|siempre \w+)\b")
_MAKES = re.compile(r"\b(fais|fait|cree|ecris|programme|construis|developpe|make|build|write|create|code|haz|crea|escribe|faz|cria)\b")
_FEED = re.compile(r"\b(rss|atom|flux|feeds?|podcasts?)\b")
FEEDS_JS = """() => [...document.querySelectorAll('link[rel~=alternate]')].filter(l => /rss|atom|feed|xml/i.test(l.type)).map(l => [l.title || '', l.href])
  .concat([...document.querySelectorAll('a[href]')].filter(a => /(\\/(rss|feed|atom)\\b|\\.(rss|xml)(\\?|$))/i.test(a.href)).map(a => [(a.innerText || a.title || '').trim().slice(0, 60), a.href]))
  .filter(([, u], i, all) => all.findIndex(([, v]) => v === u) === i)"""
VEILED = (
    "[engine] Every control has just gone out of reach: a clear layer of the page covers it all, as when a tool or a mode was opened by mistake. Press Escape with key, then look at the list again."
)
NO_FIELD = (
    "Nothing was typed: no text is open on this page, so each letter would act as a shortcut of the page and could start another tool. Click a field first; on a sheet, use its text tool or double click where the word goes. "
    "If the letters are really meant as keys of the page, as in a game, send them again and they will be typed."
)
_TOOLS_OF = {
    "rect": re.compile(r"^(rectangle|rectangulo|retangulo|rechteck|rettangolo|square|box)\b"),
    "ellipse": re.compile(r"^(ellipse|oval|circle|cercle|elipse|circulo|kreis)\b"),
    "line": re.compile(r"^(line|straight line|ligne|trait|linea|linha|linie)\b"),
    "arrow": re.compile(r"^(arrow|fleche|flecha|pfeil|freccia)\b"),
    "text": re.compile(r"^(text|texte|texto|testo)\b"),
}
_DRAWS = re.compile(r"\b(schema|diagram\w*|flowchart|organigramme|croquis|mind ?map|carte mentale|draw|drawing|sketch|paint|dessin\w*|peins|peindre|trace[rz]?|dibuja\w*|desenh\w*|zeichne\w*)\b")
SCAN_FRAMES = 12
WATCH_BEAT = 4.0
WAKE_BEAT, WAKE_FIRST, WAKE_LAST = 3.0, 15.0, 600.0
READY_SCHEMA: dict[str, Any] = {"type": "object", "properties": {"ready": {"type": "boolean"}}, "required": ["ready"], "additionalProperties": False}
_NO_MODEL = re.compile(r"model_(network|rate|server|credit|auth|missing_key)\b")
FILM_PICTURES = 96
REFLEX_ROUNDS = 2
SOLVE_ROUNDS = 3
SOLVE_WRITERS = 3
SOLVE_PATIENCE = 70.0
REFLEX_WRITERS = 3
REFLEX_THINKERS = 2
REFLEX_THOUGHT = 9000
REFLEX_PATIENCE = 135.0
REFLEX_SECONDS = 260.0
REFLEX_SLICE = 30.0
DUEL_WRITERS = 3
DUEL_ROUNDS = 9
DUEL_PATIENCE = 75.0
SCREEN_FIRST = "Pour voir ton écran, il me faut un accord de ton Mac : Enregistrement de l'écran. Clique sur le bouton, allume SSME dans la liste, puis redemande-moi."
LOOK_AT_MOST = 8
TOO_FAST_SECONDS = 4.0
DRAWING = {"fr": "Je te dessine ça.", "en": "Let me draw that.", "es": "Te lo dibujo.", "pt": "Vou desenhar.", "it": "Te lo disegno.", "de": "Ich zeichne es dir."}
_WAITING_FOR_USER = frozenset({"auth", "credit", "missing_key", "network", "rate", "server"})
_CLICKS = {
    "left_click": ("left", 1),
    "double_click": ("left", 2),
    "triple_click": ("left", 3),
    "right_click": ("right", 1),
    "middle_click": ("middle", 1),
}
_EMERGENCY = re.compile(r"(arret d'urgence|emergency stop|stop d'urgence)")
_STOP = re.compile(r"(stop|arrete|arrete[- ]toi|arrete tout|stop tout|arrete[- ]toi immediatement|annule tout)")
_PAUSE = re.compile(r"(pause|mets? (tout )?en pause)")
_RESUME = re.compile(r"(reprends|reprendre|reprends tout|continue|resume)")
_SHOW = re.compile(r"(montre|montre[- ]moi|fais voir|affiche)( ce que tu fais| ton ecran| ton travail| le miroir)?")
_WIDE = re.compile(
    r"((montre|mets|met|affiche|passe|ouvre)([- ](moi|le|la|toi|ca))* )?((en|sur) )?(plein|grand|tout l') ?ecran|(montre|affiche)([- ]moi)?( ca)? en grand"
    r"|en grand|agrandis( la vue| l'ecran| la fenetre| ca)?"
)
_NARROW = re.compile(r"(reduis|retrecis)( la vue| l'ecran| la fenetre| ca)?|(quitte|enleve|sors du|arrete) (le )?plein ecran")
_HIDE = re.compile(
    r"(cache|masque|ferme)( tout| la vue| l'ecran| la fenetre| le miroir| ca)?|je ne veux plus (rien |le |la |les )?voir( .{1,40})?"
)
_ERASE = re.compile(r"(efface|enleve|retire) (le|ton|tes|les|ce|mes) dessins?")
_ASKS_TO_SEE = re.compile(r"\b(ouvre|ouvrir|montre|montrer|affiche|afficher|voir|open|show|see)\b")
_ALREADY = re.compile(r"\b(c'est (fait|pret|cree|termine)|voila|cree,|termine|j'ai (cree|fait|ecrit|range|mis)|done|it's ready)\b")
_STEPPER = re.compile(r"« ?([+\-−–›»>▶]|plus|moins|suivant|precedent|next|previous|augmenter|diminuer|increase|decrease|add one)\b|« ?[+\-−›»>▶]")
_ADDS = re.compile(r"\b(panier|cart|basket|carrito|acheter|buy|commander|reserver|book now|j'aime|like|suivre|follow|voter|vote)\b")
_HOLE = re.compile(r": (empty|chosen (nothing|choisir|choisissez|selectionn|select|choose|please|--|-)[^:]*)$")
_SLIDES = re.compile(r"\b(\d{1,2}) (diapo|slide|page|planche|lamina)")
_FILE_NAME = re.compile(r"[\w-]+\.(?:docx|xlsx|pptx|pdf|txt|csv|md|html|py)\b")
_ANY_FILE = re.compile(r"[^\s\"'«»/,;:()]+\.(?:docx?|xlsx?|pptx?|pdf|txt|csv|md|html|py|js|json|png|jpe?g|svg|gif|webp|heic|mp4|mov|m4v|mkv|webm|avi|mp3|m4a|wav|aac|flac|ogg|srt|vtt|zip|ods|odt|odp|key|numbers|pages|rtf)\b", re.I)
_REWRITE = re.compile(r"\b(reecri\w*|ecrase\w*|recommence\w* (a|de) zero|repars? de zero|remplace\w* (tout le|le) (fichier|contenu|document)|overwrite|rewrite|from scratch)\b")
_KIND_WORD = re.compile(r"(note|nota|notas|fichier|file|archivo|arquivo|document|documento|tableur|planilha|hoja|page|script|lettre|carta|presentation) ")
_ON_MAC = re.compile(r"\b(dossiers?|fichiers?|tableurs?|bureau|telechargements|folders?|files?|desktop|carpetas?|archivos?|escritorio|pastas?|planilhas?)\b")
_ON_WEB = re.compile(r"\b(https?|www|sites?|web|internet|wikipedia|page web|website|google|telecharge|download)\b|\.(com|fr|org|net)\b")
_NAMED_PLACE = re.compile(r"\b(cherche|trouve|retrouve|ouvre|dans|find|open|in|busca|abre)\b.{0,24}\b(dossiers?|fichiers?|folders?|files?|carpeta|archivo|pasta)\b")
_FOLDER_NAMED = re.compile(r"\b(?:dossiers?|folder|directory|carpeta|pasta|cartella|ordner)\s+[«\"']?\s*([\w-]{2,})")
_REWORKS = re.compile(r"\b(modifi\w*|corrig\w*|repar\w*|amelior\w*|tradui\w*|reecri\w*|refai\w*|refond\w*|embelli\w*|code|source|edit\w*|fix\w*|improve\w*|rewrite\w*|translat\w*|repair\w*|corrige\w*|arregl\w*|convert\w*|export\w*|copi\w*|renomm\w*)\b")
_MAYBE_REWORKS = re.compile(r"\b(ajout\w*|remplac\w*|replace\w*|supprim\w*|enlev\w*|transform\w*|change[rsz]?|add|mets|remove)\b")
_PARTS_OF_A_PAGE = re.compile(r"\b(boutons?|titres?|sections?|liens?|paragraphes?|textes?|couleurs?|styles?|images?|police|fond|logo|en-?tete|pied de page|menu|script|formulaire|colonnes?|button|title|link|text|colou?r|heading)\b")
_FOUND_NOTHING = re.compile(r"\b(aucune solution|pas de solution|no solution|not found|introuvable|aucun mat|no mate|sin solucion|impossible)\b|^\s*(none|\[\]|false)\s*$")
_RECIPIENT = re.compile(r"(?:\b(?:à|a|to|pour|for|avec|with)|\bdis|\b[ée]cris|\br[ée]ponds|\b(?:[Tt]ell|[Tt]ext|[Mm]essage|[Ee]mail|[Aa]nswer|[Aa]sk|[Dd]ile)(?: to)?)\s+((?:[A-ZÉÈÀÎÔÇ][\w'’-]+)(?:\s+[A-ZÉÈÀÎÔÇ][\w'’-]+){0,2})")
_NOT_PEOPLE = frozenset(fold(x) for x in ("Dakar", "Whatsapp", "Gmail", "Desktop", "Bureau", "Noël", "Christmas", "Je", "Que", "I", "The", "Word", "Excel",
    *"Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche Monday Tuesday Wednesday Thursday Friday Saturday Sunday Lunes Martes Miércoles Jueves Viernes Sábado Domingo Segunda Terça Quarta Quinta Sexta".split(),
    *"Janvier Février Mars Avril Mai Juin Juillet Août Septembre Octobre Novembre Décembre January February March April May June July August September October November December".split()))
_TAKES_AWAY = re.compile(r"\b(supprim\w*|enlev\w*|retir\w*|effac\w*|remplac\w*|renomm\w*|delete\w*|remove\w*|replace\w*|rename\w*|elimin\w*|borr\w*)\b")
_ADMITS = re.compile(r"\b(aucune?s?|n'existe|n'y a|n'est pas|n'etait pas|introuvable|pas (de|trouve)|rien|deja|no such|not found|does not exist|no hay)\b")
_MADE_BEFORE = re.compile(
    r"\b(dans|sous|vers|en|nomme\w*(-l[ae]s?)?|appell?e\w*(-l[ae]s?)?|into|in|to|as|called|named|fais(-moi)?|faire|cree\w*|creer|ecris|ecrire|redige\w*|genere\w*|produis|construis|monte|make|create|write|build|donne(-moi)?|obtenir|enregistre\w*|sauve\w*|exporte\w*|et|,)\s+(un |une |le |la |l'|mon |ton |the |a )?(nouveau |nouvelle |new )?(fichier |document |tableau |file )?$"
)
_TELLS = re.compile(r"\b(quels?|quelles?|qui|que|qu'|combien|dis|donne|liste\w*|resume\w*|lis|raconte|what|which|who|list|tell|read|que dice|cuales|quais)\b")
_PROBLEM = re.compile(r"\b(mat en|mate in|en (un|deux|trois|quatre|\d) coups?|in (one|two|three|\d) moves?)\b")
_DUEL = re.compile(r"\b(echecs?|mat en (un|deux|trois|quatre|\d)|mate in|chess|ajedrez|dames|checkers|draughts|othello|reversi|puissance ?4|connect ?(four|4)|morpion|tic[ -]?tac|gomoku|awale|mancala|jeu de go)\b")
_PLAYS = re.compile(r"\b(jou(e|er|ons|ez)|partie|play|game|juega|jugar|spiel\w*|gioca\w*|jog(a|ar|ue))\b")
_SORTS = re.compile(r"\b(range|trie|classe|organise|ordonne|sort|organize|tidy|ordena|organiza)\w*\b.{0,60}\b(type|genre|sorte|categorie|extension|kind|tipo)")
_SUM = re.compile(r"\d\s*(x|\*|×|fois|plus|\+|moins|-|÷|/|divise par|divisé par|% de|pour cent de)\s*\d", re.I)
_UNDO = re.compile(r"((finalement|non|en fait),? ?)*(annule|defais|reviens en arriere|remets)( (ca|cela|ce changement|le dernier changement|ce que tu (viens de faire|as fait)|tout comme avant|comme avant))*|undo( that| this)?")
_FOLLOWS = re.compile(r"\b(suis|suivre|observe|pendant|ce que je fais|film\w*|video|watch|follow)\b")
_THANKS = re.compile(r"(merci|thank you|thanks)( beaucoup| a toi| bien)?")
HUMANS_ONLY = "This page checks for a human. Never touch it. Open another site with open_url, or call ask_user if only this site will do."
KEPT_CALLS = frozenset({"fill_code", "run_code", "mac_app", "mac_system", "person_screen"})
LEAVING = frozenset({"open_url", "ask_user", "finish", "screenshot", "wait"})
LOOKING = frozenset({"screenshot", "zoom", "cursor_position", "wait"})
ACTIVITIES = {
    "type": "writing",
    "key": "writing",
    "hold_key": "writing",
    "left_click_drag": "drawing",
    "drag_path": "drawing",
    "trace": "drawing",
    "lay_shapes": "drawing",
    "scroll": "reading",
    "scroll_by": "reading",
    "zoom": "reading",
    "screenshot": "reading",
    "read_page": "reading",
    "files": "writing",
    "read_file": "reading",
    "write_file": "writing",
    "edit_file": "writing",
    "mac_app": "clicking",
    "person_screen": "reading",
    "fill_code": "protecting",
    "mac_system": "clicking",
    "run_code": "writing",
    "look": "reading",
    "convert_file": "writing",
    "save_page": "downloading",
    "video": "reading",
    "reflex": "pointing",
    "test_page": "verifying",
    "solve": "thinking",
    "collect": "reading",
    "open_url": "navigating",
    "navigate": "navigating",
    "tabs": "navigating",
    "upload_file": "sharing",
    **{name: "pointing" for name in (*_CLICKS, "left_mouse_down", "left_mouse_up", "dialog")},
}
MANUAL_NOTE = "The user worked in the page themself and gave it back. Look at its real state before going on."


def on_this_mac(words: str, url: str) -> bool:
    said = fold(words)
    if not url or not _ON_MAC.search(said) or _ON_WEB.search(said):
        return False
    name = host_of(url).removeprefix("www.").split(".")
    return not any(len(part) > 3 and part in said for part in name)


def mended(answer: str, whole: dict[str, str]) -> str:
    for text, full in whole.items():
        parts = [re.escape(word) for word in text.split()]
        found = re.search(r"\s+".join(parts) + r"[\w'’-]*\s*(?:…|\.\.\.)?", answer) if parts else None
        if found is not None and full not in " ".join(answer.split()):
            answer = answer[: found.start()] + full + answer[found.end() :]
    return answer


def cut_in(answer: str, cut: list[str], seen: str = "") -> list[str]:
    said, known, found = " ".join(answer.split()), " ".join(seen.split()), []
    for text in cut:
        end = " ".join(text.split())[-28:]
        at = said.find(end)
        if len(end) < 14 or at < 0:
            continue
        follows = re.match(r"[\w'’-]*(?:,? [\w'’-]+)?", said[at + len(end) :])
        rest = follows[0] if follows else ""
        if not rest or rest.isspace() or seen and f"{end}{rest}" not in known:
            found.append(text)
    return found


def without_a_claim(answer: str, asked: str) -> str:
    before = {"en": "I am not sure I managed it, and I could not prove it.", "es": "No estoy seguro de haberlo logrado.", "pt": "Não tenho certeza de ter conseguido."}
    plainly = before.get(tongue(asked) or "fr", "Je ne suis pas sûr d'avoir réussi : je n'ai pas pu le prouver.")
    return plainly if not answer.strip() or answer.startswith(plainly) else f"{plainly} {ONLY_THOUGHT.get(tongue(asked) or 'fr', ONLY_THOUGHT['fr'])} {answer}"


def readable(lines: list[Any]) -> list[str]:
    out = []
    for line in (re.sub(r"[\u200e\u200f\u2066-\u2069\u202a-\u202e]", "", str(x)) for x in lines):
        found = re.match(r"(a\d+ \w+) «_NS:\d+»(?: = (.*))?$", line, re.S)
        if found and not found[2]:
            continue
        out.append(f"{found[1]} «{found[2]}»" if found else line)
    return out


def without_margin(jpeg: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(jpeg)) as source:
            picture = source.convert("RGB")
    except OSError:
        return jpeg
    drawn = ImageChops.difference(picture, Image.new("RGB", picture.size, "white")).convert("L").point(lambda level: 255 if level > 8 else 0).getbbox()
    if drawn is None or (drawn[2] >= picture.width - 4 and drawn[3] >= picture.height - 4):
        return jpeg
    out = io.BytesIO()
    picture.crop((0, 0, drawn[2], drawn[3])).save(out, "JPEG", quality=88)
    return out.getvalue()


def with_cursor(jpeg: bytes, at: tuple[float, float]) -> bytes:
    try:
        with Image.open(io.BytesIO(jpeg)) as source:
            picture = source.convert("RGB")
    except OSError:
        return jpeg
    x, y, size = at[0] / 1000 * picture.width, at[1] / 1000 * picture.height, max(picture.width / 1280, 0.6)
    arrow = [(x + a * size, y + b * size) for a, b in ((0, 0), (0, 25), (6, 19), (11, 29), (15, 27), (10, 17), (18, 17))]
    pen = ImageDraw.Draw(picture)
    pen.polygon(arrow, fill="#2D8CFF")
    pen.line([*arrow, arrow[0]], fill="white", width=max(round(2 * size), 1), joint="curve")
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=86)
    return out.getvalue()


_CLAIMED = re.compile(r"<(goal|person_said|must_be_true|constraints|agent_claim)>.*?</\1>", re.S)


def unsupported(verdict: dict[str, Any], told: str) -> list[str]:
    def flat(text: str) -> str:
        return " ".join(re.sub(r"[^\w%=+.,:/-]+", " ", fold(text.replace("\\n", " "))).split())

    facts, loose = flat(_CLAIMED.sub(" ", told)), []
    for check in verdict.get("checks") or []:
        seen = str(check.get("seen") or "")
        quotes = [flat(q) for q in re.findall(r"«\s*(.+?)\s*»|“(.+?)”|\"(.{2,}?)\"", seen, re.S) for q in q if q]
        quotes = [q for q in quotes if len(q) > 1]
        if check.get("done") and quotes and not any(q in facts for q in quotes):
            loose.append(f"{str(check.get('asked') or '')[:120]}: {seen[:160]}")
    return loose


_OPENS_A_PLACE = re.compile(
    r"^(?:(?:s'il te plait|stp|please|por favor|peux[- ]tu|tu peux|can you|est[- ]ce que tu peux)[, ]+)*(?:me )?(?:r?ouvr(?:e|ir|ez)|montre|affiche|open|show|abre|abrir|muestra|mostra)[- ]?(?:moi|me|nous|us)?\s+"
    r"(?:(?:le|la|les|l'|mon|ma|mes|ton|ta|the|my|your|mi|el|meu|minha|a|o)\s*)?(?P<kind>(?:dossiers?|repertoire|folder|carpeta|pasta)\s+)?(?:(?:de|des|du|d'|of|de la)\s*)?(?:(?:les|la|l'|the|my|mes)\s*)?[«\"]?\s*"
    r"(?P<name>[^,;:.!?«»\"]{2,50}?)\s*[»\"]?(?P<after>\s+(?:folder|dossier))?"
    r"(?P<tail>(?:[, ]+(?:directement|tout de suite|maintenant|vite|now|right now|please|s'il te plait|stp|por favor|pour moi|for me|"
    r"(?:sur|a|dans|on|en|in|na|no) (?:mon |ma |l'|my |the |mi |la |minha |meu |ton |your )?(?:bureau|ecran|interface|desktop|screen|pantalla|tela|miroir|mirror|monde(?: miroir)?)|a l'ecran|chez moi))*)[ .!]*$"
)
_REWORKS_IT = re.compile(r"\b(modifi\w*|corrig\w*|ajout\w*|chang\w*|complet\w*|remplac\w*|suppri\w*|traduis\w*|envoi\w*|envoy\w*|continu\w*|edit|fix|add|change|replace|delete|translate|send|finish|cambia|agrega|corrige|muda|adiciona)\b")
_EXPLAINS = re.compile(r"\b(expli\w*|enseign\w*|appren\w*|comment|pourquoi|how|why|teach|explain\w*|ensena\w*|ensina\w*|como|por que)\b")
_AT_THEIR_PLACE = re.compile(r"\b(mon|my|mi|meu|minha|l'|the|la) ?(bureau|ecran|interface|desktop|screen|pantalla|tela)\b|\bchez moi\b|^\W*(montre|affiche|show|muestra|mostra)\b")


_ALREADY = re.compile(r"\b(deja|already|ya (esta|lo|la|hice)|ja (esta|foi|fiz))\b")
_DRAWS_HERE = re.compile(
    r"\b(dessin\w*|draw\w*|dibuj\w*|desenh\w*|trace|esquisse|sketch)\b[^.;!?]{0,60}\b(sur|on|en|na|no|dans) (mon|l'|ton|my|the|mi|la|minha|meu) ?(ecran|screen|pantalla|tela|bureau|desktop|interface)\b"
    r"|\b(sur|on|en|na|no) (mon|l'|my|the|mi|la|minha) ?(ecran|screen|pantalla|tela)\b[^.;!?]{0,30}\b(dessin\w*|draw\w*|dibuj\w*|desenh\w*|trace)\b"
)
_FADES = re.compile(
    r"\b(effac\w*|enlev\w*|retir\w*|disparai\w*|erase|remove|clear|disappear|borr\w*|quita\w*|apag\w*|pendant|for|durante|por)\b[^.;!?0-9]{0,30}(\d{1,3}) ?(s|sec|secondes?|seconds?|segundos?|min|minutes?|minutos?)\b"
)


def fades_after(said: str) -> float:
    found = _FADES.search(fold(said))
    return 0.0 if not found else min(3600.0, float(found[2]) * (60.0 if found[3].startswith("min") else 1.0))


def place_asked(said: str) -> tuple[str, bool, bool]:
    words = fold(said)
    found = _OPENS_A_PLACE.match(words)
    if not found:
        return "", False, False
    return found["name"].strip(), bool(found["kind"] or found["after"]), bool(_AT_THEIR_PLACE.search(words if found["name"] not in ("bureau", "desktop") else words.replace(found["name"], "", 1))) and not _UNSEEN.search(words)


def where_asked(where: str, said: str) -> str:
    words = fold(said)
    if _UNSEEN.search(words):
        return "mirror"
    if where == "mirror" and _SURELY_FOR_THEM.search(words):
        return "show"
    return where if where == "open" and _AT_THEIRS.search(words) or where == "show" and _FOR_THEM.search(words) else "mirror"


@lru_cache(maxsize=1)
def apps_here() -> tuple[str, ...]:
    return tuple(sorted({app.stem for shelf in map(Path, SHELVES) if shelf.is_dir() for app in shelf.glob("*.app")}, key=len, reverse=True))


_ACCOUNT_BUTTON = re.compile(r"Button «(Account Settings|Account|Réglages du compte|Compte|Ajustes de la cuenta|Cuenta|Ajustes da conta|Conta)»")


def sample_content(before: list[str], now: list[str]) -> list[str]:
    def figures(text: str) -> set[str]:
        return {f"{float(re.sub(r'[ ,\u00a0\u202f]', '', found)):g}" for found in re.findall(r"(?<![\w.])\d{1,3}(?:[ ,\u00a0\u202f]\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?", text)}

    def bare(row: str) -> str:
        return row.split(" ", 1)[-1].replace(" (selected)", "").replace(f" {HAS_KEYBOARD}", "")

    cells = [row for row in now if re.match(r"a\d+ Cell «", row)]
    theirs = set().union(*(figures(row.split("«", 1)[1].split("»", 1)[0]) for row in cells)) if cells else set()
    old = {bare(row) for row in before}
    fresh = [row for row in now if re.match(r"a\d+ LayoutItem «[^»]*\d", row) and bare(row) not in old]
    if len(theirs) < 2 or len(fresh) < 3 or theirs & set().union(*(figures(row) for row in fresh)):
        return []
    return [row.split("«", 1)[1].split("»", 1)[0] for row in fresh]


_FALLS_SHORT = re.compile(
    r"\b(pas|manque\w*|impossible|bloqu\w*|echou\w*|incomplet\w*|rate\w*|not|n't|cannot|can't|could not|missing|failed|unable|stuck|incomplete|no pud\w*|falta\w*|imposible|nao|falhou|impossivel)\b|\bn'"
)
_PAST_SUM = re.compile(r"^a\d+ (Row|Cell) «[\d\s.,()+\-−–×÷*/%√^πe]+ \| [\-−\d\s.,E∞]+»( \(selected\))?$")


def without_past_sums(lines: list[str]) -> list[str]:
    kept = [line for line in lines if not _PAST_SUM.match(line)]
    return kept if len(kept) == len(lines) else [*kept, "(the past calculations of the person stay on this Mac and are not shown to you)"]


_PLACE = re.compile(r"(-?\d{1,3}\.\d{3,})\s?(?:,|%2[Cc]|/)\s?(-?\d{1,3}\.\d{3,})")


def places_in(text: str) -> list[tuple[str, str]]:
    return [(a, b) for a, b in _PLACE.findall(text)]


def nameless(lines: list[str], names: tuple[str, ...]) -> list[str]:
    for name in names:
        lines = [re.sub(rf"\b{re.escape(name)}\b", "the person", line, flags=re.I) for line in lines]
    return [re.sub(r"«[^»]*, (Continue|Reprendre|Continuer|Continuar), (Play|Lire|Lecture|Reproducir|Reproduzir)[^»]*»( = [^ ]+)?", "«something they are watching»", line) for line in lines]


def named_site(said: str) -> str:
    found = re.search(r"\b(?:on|in|at|sur|dans|en|avec|with|using)\s+(?:the site |le site )?(?:https?://)?((?:[a-z0-9-]+\.)+(?:app|com|org|net|io|fr|co|dev|be|ch|ca|eu|uk|es|pt|br|art|studio|site|page|me|info)(?:/[^\s,;]*)?)", said, re.I)
    return found[1].rstrip(".") if found else ""


def on_a_new_sheet(said: str, address: str) -> str:
    site = named_site(said)
    if not site or not _DRAWS.search(fold(said)) or _GOES_ON.search(fold(said)) or host_of(address).removeprefix("www.") != site.lower().removeprefix("www."):
        return address
    parts = urlsplit(address)
    return address if not (parts.path.strip("/") or parts.query or parts.fragment) or re.search(r"/\S*[a-z0-9]", said.lower().split(site.lower(), 1)[-1].split(" ")[0]) else f"{parts.scheme}://{parts.netloc}/"


def counted_names(said: str, rows: list[str]) -> str:
    plain_said = re.sub(r"\bhttps?://\S+", " ", said)
    names = dict.fromkeys(re.findall(r"(?<![.!?] )(?<!^)\b[A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+)*", plain_said) + re.findall(r"[«\"“]\s*([^»\"”]{2,60}?)\s*[»\"”]", plain_said))
    folded = [fold(row) for row in rows]
    found = [(name, sum(re.search(rf"\b{re.escape(fold(name))}\b", row) is not None for row in folded)) for name in names]
    return "; ".join(f"{count} of the {len(rows)} lines hold « {name} »" for name, count in found[:6] if count)


def in_every_case(said: str) -> str:
    plain_said = fold(said)
    promise = _EVERY_CASE.search(plain_said)
    if promise is None or not _MAKES.search(plain_said):
        return ""
    return (
        f"\n[engine] « {promise[0]} » is a promise about every case, not about the one you will see. Rules of thumb break it: decide by a complete search of what can follow, such as every answer of the other side to the end of the game. "
        "Then prove it: with test_page or run_code, try every possible sequence on the functions you wrote, count the cases where the promise fails, and finish only when that count is 0. One game played is no proof."
    )


def apps_named_in(said: str) -> list[str]:
    return [name for name in apps_here() if re.search(rf"\b(?i:in|open|use|with|launch|start|dans|ouvre|ouvrir|lance|avec|utilise)\s+(?:the\s+|l'|la\s+|le\s+)?{re.escape(name)}\b(?!['’])", said)]


def as_keys(name: str) -> str:
    said = re.sub(r"\s*\+\s*", "+", name.strip().lower()).replace("command", "cmd").replace("option", "alt").replace("control", "ctrl").replace("⌘", "cmd+").replace("⇧", "shift+").replace("++", "+")
    said = re.sub(r"^(?:ctrl)\+(?=(?:shift\+)?[acvxzsbiunopfw]$)", "cmd+", said)
    named = r"return|enter|tab|escape|esc|space|delete|backspace|up|down|left|right|home|end"
    found = re.fullmatch(rf"((?:cmd|shift|alt|ctrl)\+)*({named})|((?:cmd|shift|alt|ctrl)\+)+[a-z0-9]", said)
    order = [part for part in ("cmd", "ctrl", "alt", "shift") if part in said.split("+")[:-1]]
    return "+".join([*order, said.split("+")[-1].replace("esc", "escape").replace("escapeape", "escape")]) if found else ""


def painted(paint: Optional[dict[str, Any]]) -> str:
    if not paint:
        return "null, nothing is painted on this page"
    cells, cols = paint["cells"], paint["cols"]
    step = 1 if paint.get("exact") and cols <= 40 else 3
    coarse = [" ".join(cells[row * cols + col] for col in range(step // 2, cols, step)) for row in range(step // 2, paint["rows"], step)]
    return json.dumps({k: v for k, v in paint.items() if k != "cells"}) + (", every cell, row by row:\n" if step == 1 else ", one cell in nine of its colours:\n") + "\n".join(coarse)


def written_reflex(text: str) -> dict[str, Any]:
    block = re.search(r"```[a-z]*\n(.*?)(?:```|\Z)", text, re.S)
    code = (block[1] if block else text).strip()
    pause, idea = re.search(r"//\s*pause\s*:?\s*([\d.]+)", code), re.search(r"//\s*idea\s*:?\s*([^\n]+)", code)
    return {"code": code, "pause": float(pause[1].strip(".") or 0) if pause else 0.1, "idea": idea[1].strip() if idea else ""}


class Waiting(asyncio.Queue[Any]):
    thought = 0


def reflex_question(goal: str, seen: dict[str, Any], tries: list[str]) -> str:
    bare = [{k: v for k, v in x.items() if v != ""} for x in seen["all"]]
    seen = {**seen, "all": [{"t": "", "v": "", "c": "", **x} for x in bare]}
    texts = sorted((x for x in seen["all"] if x["t"] or x["v"]), key=lambda x: (len(x["t"]) > 24, x["y"], x["x"]))
    plain = [x for x in seen["all"] if not (x["t"] or x["v"]) and x["c"]]
    taps = [f"{x['g']} «{(x['t'] or x.get('l') or x.get('i') or x['c'])[:24]}» at {x['x'] + x['w'] // 2},{x['y'] + x['h'] // 2}" for x in seen["all"] if x.get("a")]
    return "\n".join(
        [
            f"<goal>{goal}</goal>",
            f"<page title={json.dumps(seen['title'], ensure_ascii=False)}>{len(seen['all'])} visible elements",
            f"how many of each class: {json.dumps(dict(Counter(x['c'] for x in seen['all'] if x['c']).most_common(24)), ensure_ascii=False)[:1500]}",
            *(f"page.boards[{i}]: {as_text(board)}\n{samples(board, i)}" for i, board in enumerate(seen.get("boards") or [])),
            f"with a text or a value: {json.dumps(texts[:90], ensure_ascii=False)[:7000]}",
            f"what a click can act on, {len(taps)} in all, nothing else reacts: {'; '.join(taps[:90])[:3600]}" if taps else "nothing here is made to be clicked; the page may still listen to clicks on what is drawn, or to keys",
            f"without text, some of them: {json.dumps(plain[:24], ensure_ascii=False)[:2400]}",
            f"page.paint: {painted(seen.get('paint'))}</page>",
            *tries[-REFLEX_WRITERS - REFLEX_THINKERS :],
        ]
    )


def changed_pages(before: str, path: Path) -> list[int]:
    if path.suffix.lower() != ".pptx" or "\nslide " not in before:
        return [1]
    then, now = ({x.split(" ", 1)[0]: x for x in text.split("\nslide ")[1:]} for text in (before, structure(path, 60000)))
    changed = [int(n) for n, text in now.items() if n.isdigit() and then.get(n) != text]
    return changed[:3] or [1]


def shown_undone(verdict: dict[str, Any]) -> bool:
    return any(isinstance(row, dict) and row.get("done") is False and len(str(row.get("seen", ""))) > 12 for row in verdict.get("checks") or [])


def strict_verdict(verdict: dict[str, Any]) -> dict[str, Any]:
    left = [row for row in verdict.get("checks") or [] if isinstance(row, dict) and row.get("done") is False]
    if not left or verdict.get("verdict") != "achieved":
        return verdict
    told = "; ".join(f"{row.get('asked')} (seen: {row.get('seen')})" for row in left[:4])
    return {**verdict, "verdict": "not_achieved", "reason": f"Not everything was found: {told}", "missing": told}


def as_picture(path: Path) -> bytes:
    from PIL import Image

    with Image.open(path) as image:
        small = image.convert("RGB")
        small.thumbnail((1280, 1280))
        out = io.BytesIO()
        small.save(out, "JPEG", quality=85)
        return out.getvalue()


def _control(line: str) -> str:
    return line.split(" ", 1)[-1].split("»", 1)[0]


def aim(seen: list[str], now: list[str], ref: str, label: str = "") -> tuple[str, str]:
    refs = [line for line in now if re.match(r"a\d+ ", line)]
    chosen = next((line for line in seen if line.startswith(f"{ref} ")), "") if ref else ""
    if chosen:
        same = [line for line in seen if re.match(r"a\d+ ", line) and _control(line) == _control(chosen)]
        here = [line for line in refs if _control(line) == _control(chosen)]
        place = same.index(chosen)
        if len(here) > place:
            return here[place].split(" ", 1)[0], here[place]
        raise ValueError(f"{_control(chosen)}» is no longer in the window. Look at what it holds now: " + " / ".join(refs[:40]))
    wanted = fold(label or ref).strip(" .…«»")
    here = [line for line in refs if wanted and fold(_control(line).split("«", 1)[-1]).strip(" .…") == wanted]
    if len(here) == 1:
        return here[0].split(" ", 1)[0], here[0]
    raise ValueError(("Several controls have this name; give the ref: " + " / ".join(here[:12])) if here else "No such control. The window holds: " + " / ".join(refs[:60]))


def several(given: Any) -> list[str]:
    if isinstance(given, str):
        try:
            read = json.loads(given)
        except ValueError:
            read = None
        given = read if isinstance(read, list) else re.split(r"\s*[,;\n]\s*", given.strip().strip("[]"))
    return [str(x).strip().strip("\"'") for x in given or [] if str(x).strip().strip("\"'")]


def plain_order(words: str) -> dict[str, Any]:
    return {
        "title": words[:60],
        "instruction": words,
        "success_criteria": [],
        "constraints": [],
        "forbidden": [],
        "resource": "",
        "start_url": "",
        "visible": False,
        "depends_on": [],
    }


def side_by_side(pictures: list[str]) -> list[dict[str, Any]]:
    kept = [p.strip() for p in pictures if p.strip() and not re.search(r"[A-Za-z0-9]", p) and len(p.strip()) <= 8][:4]
    room = 880.0 / max(len(kept), 1)
    wide, high = min(room, 440.0), min(room * 1.45, 640.0)
    left = 500.0 - wide * len(kept) / 2
    return [
        {
            "kind": "picture",
            "points": [[left + wide * i, 500.0 - high / 2], [left + wide * (i + 1), 500.0 + high / 2]],
            "text": text,
            "color": "#4FD8FF",
            "width": 3.0,
            "filled": True,
        }
        for i, text in enumerate(kept)
    ]


def clean_shape(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    points = [
        [max(0.0, min(1000.0, float(p[0]))), max(0.0, min(1000.0, float(p[1])))]
        for p in row["points"][:400]
        if isinstance(p, list) and len(p) == 2
    ]
    needed = {"text": 1, "polygon": 3}.get(str(row["kind"]), 2)
    if len(points) < needed:
        return None
    color = str(row["color"])
    return {
        "kind": str(row["kind"]),
        "points": points,
        "text": str(row["text"])[:200],
        "color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#4FD8FF",
        "width": max(1.0, min(40.0, float(row["width"]))),
        "filled": bool(row["filled"]),
    }


def one_result_one_mission(rows: list[dict[str, Any]], words: str) -> list[dict[str, Any]]:
    named = set(_FILE_NAME.findall(words.lower()))
    holding = [i for i, row in enumerate(rows) if named & set(_FILE_NAME.findall(str(row["instruction"]).lower()))]
    into_one_file = len(rows) > 1 and len(named) == 1 and len(holding) == 1
    if len(rows) < 3 and not into_one_file:
        return rows
    for index, last in enumerate(rows):
        feeds, waiting = set(), [index]
        while waiting:
            for before in rows[waiting.pop()]["depends_on"]:
                if isinstance(before, int) and 0 <= before < len(rows) and before not in feeds:
                    feeds.add(before)
                    waiting.append(before)
        if feeds == set(range(len(rows))) - {index} or into_one_file and index == holding[0]:
            return [
                {
                    **last,
                    "instruction": words,
                    "success_criteria": [x for row in rows for x in row["success_criteria"]][:8],
                    "constraints": list(dict.fromkeys(x for row in rows for x in row["constraints"])),
                    "forbidden": list(dict.fromkeys(x for row in rows for x in row["forbidden"])),
                    "start_url": next((row["start_url"] for row in rows if str(row["start_url"]).strip()), ""),
                    "visible": any(row["visible"] for row in rows),
                    "depends_on": [],
                }
            ]
    return rows


def reworks(words: str) -> bool:
    said = fold(words)
    return bool(_REWORKS.search(said) or _MAYBE_REWORKS.search(said) and _PARTS_OF_A_PAGE.search(said))


def paths_in(said: str, home: Path) -> list[Path]:
    found: list[Path] = []
    for start in re.finditer(r"(?<![\w:/.])(?:/|~/)(?=[\w.])", said):
        rest = said[start.start() : start.start() + 400].split("\n", 1)[0]
        ends = sorted({m.start() for m in re.finditer(r"[\s,;:)\"'»]|\.(?=\s|$)|/", rest)} | {len(rest)}, reverse=True)
        for end in ends:
            text = rest[:end].rstrip(" /")
            path = Path(str(home) + text[1:] if text.startswith("~") else text)
            if len(text) > 2 and path.exists() and home in path.parents:
                found.append(path)
                break
    return list(dict.fromkeys(found))


_MAKES_ONE = re.compile(
    r"\b(fais|cree|ecris|construis|programme|developpe|dessine|make|build|write|create|draw|haz|crea|escribe|faz|cria)(-moi| moi| me)?\s+((sur|dans|on|in|en)\s+(\w+\s+){1,3})?(un|une|des|a|an|some|una|uma|um)\s+[^.;:!?]{2,55}"
    r"(?<!\bde)(?<!\bdu)(?<!\bd')(?<!\bdes)(?<!\bfrom)(?<!\bof)(?<!\bavec)(?<!\bwith)(?<!\bdepuis)(?<!\bdans)(?<!\bin)(?<!\bsur)(?<!\bon)(?<!\bpour)(?<!\bfor)(?<!\bet)(?<!\band)\s$"
)


_MADE_STRAIGHT = re.compile(
    r"\b(monte|assemble|cree|creer|fais|genere|compose|produis|fabrique|construis|compile|exporte|ecris|redige|prepare|make|create|build|render|export|produce|generate|write|haz|crea|genera|escribe|faz|cria|gera)(-moi| moi| me)?"
    r"\s+((le|la|the|el|o|un|une|a|una|uma)\s+)?((fichier|video|film|file|movie|page|document|archivo|arquivo)\s+)?$"
)


def missing_sources(words: str, present: set[str]) -> list[str]:
    absent = []
    last: tuple[int, bool] = (-1, False)
    words = re.sub(r"\b(?:https?://|www\.)\S+", lambda m: " " * len(m[0]), words)
    for found in _ANY_FILE.finditer(words):
        begin = next(
            (m.start() for m in re.finditer(r"(?<![\w:/.])(?:/|~/)", words[: found.start()]) if Path(words[m.start() : found.start()].rstrip("/") or "/").expanduser().is_dir()),
            found.start(),
        )
        name, before = found[0], f"{fold(words[max(0, begin - 60) : begin])} ".lstrip()
        starts = not before.strip() or re.search(r"[.;:!?]\s*(dans|in|en)?\s*$", before) is not None or re.fullmatch(r"\s*(dans|in|en)\s*", fold(words[:begin])) is not None
        made = _MADE_STRAIGHT.search(before) is not None or (_MADE_BEFORE.search(before) is not None or _MAKES_ONE.search(before) is not None) and not starts
        if last[0] >= 0 and re.fullmatch(r"\s*(,|et|and|puis|then|y|e|ou|or|&)\s*(puis |then |and |et )?(le |la |the |el )?", fold(words[last[0] : begin]) + " "):
            made = last[1]
        last = found.end(), made
        if name.lower() not in present and not made:
            absent.append(name)
    return list(dict.fromkeys(absent))


_MONEY = re.compile(r"[€$£¥]|\b(euros?|dollars?|pounds?|livres|yens?|francs?|fcfa|cfa|pesos?|reais|real)\b")


def money_in(text: str) -> set[str]:
    return {found[0].rstrip("s") for found in _MONEY.finditer(text.lower())}


def only_looks(seen: str, exact: str) -> str:
    if not exact.strip():
        return seen
    kept = [part for part in re.split(r"(?<=[.!?])\s+|\n+", seen) if part.strip() and not unfounded(part, exact)]
    return " ".join(kept) or "nothing unusual in its look"


def roles_of_files(words: str) -> str:
    named = list(dict.fromkeys(found[0] for found in _ANY_FILE.finditer(re.sub(r"\b(?:https?://|www\.)\S+", "", words))))
    given = missing_sources(words, set())
    made = [name for name in named if name not in given]
    if not made or len(named) < 2:
        return ""
    return f"<files_named>to be made by you, not there yet and never a source: {', '.join(made)}{'; given, to be used: ' + ', '.join(given) if given else ''}</files_named>"


def one_place_named(rows: list[dict[str, Any]], said: str) -> bool:
    if any(str(row["start_url"]).strip() for row in rows):
        return False
    folders = set(_FOLDER_NAMED.findall(fold(said)))
    return len(folders) == 1 or not folders and len({name.lower() for name in _ANY_FILE.findall(said)}) == 1


def one_object_one_mission(rows: list[dict[str, Any]], said: str) -> list[dict[str, Any]]:
    objects = {(host_of(str(row["start_url"])), str(row["resource"]).strip().lower()) for row in rows}
    if len(rows) < 2 or (len(objects) != 1 or not next(iter(objects))[1]) and not one_place_named(rows, said):
        return rows
    joined = dict(rows[0])
    joined["title"] = said[:80]
    joined["instruction"] = said + "\n" + "\n".join(f"- {row['instruction']}" for row in rows)
    for key in ("success_criteria", "constraints", "forbidden"):
        joined[key] = list(dict.fromkeys(item for row in rows for item in row[key]))
    joined["visible"] = any(row["visible"] for row in rows)
    joined["depends_on"] = []
    return [joined]


def plain_sentences(text: str) -> str:
    text = re.sub(r"\*\*|__|`|^#+\s*", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


class MissionStopped(Exception):
    pass


class MissionSuspended(Exception):
    pass


@dataclass(frozen=True)
class Limits:
    max_turns: int = 60
    max_seconds: float = 1500.0
    max_missions: int = 5
    judge_rounds: int = 2
    kept_views: int = 3


class ComputerUseEngine:
    def __init__(
        self,
        home: Path,
        model_factory: Callable[[], ComputerModel],
        *,
        mirror: Optional[MirrorBrowser] = None,
        journal: Optional[CausalJournal] = None,
        limits: Limits = Limits(),
    ) -> None:
        self.home = home
        home.mkdir(parents=True, exist_ok=True)
        home.chmod(0o700)
        self.mirror = mirror or DualMirror(home)
        self.journal = journal or CausalJournal(db_path=home / "journal.db")
        self.limits = limits
        self.missions: dict[str, ComputerMission] = {}
        self.emergency = False
        self._factory = model_factory
        self._model: Optional[ComputerModel] = None
        self._listeners: list[Listener] = []
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._slots = asyncio.Semaphore(limits.max_missions)
        self._arbiter = TransactionArbiter()
        self._views: deque[str] = deque()
        self._permits: dict[str, PermitBook] = {}
        self._dispatched: dict[str, set[tuple[str, str, str, str]]] = {}
        self._manual: set[str] = set()
        self._guarded: set[str] = set()
        folder = os.environ.get("SSME_FILES_HOME", "").strip()
        self.files = FileHand(home / "files.json", Path(folder) if folder else None)
        self.roads = Roads(home / "roads.json")
        self.habits = Habits(home / "habits.json")
        self.watches = Watches(home / "watches.json")
        self.works = Works(home / "works.json")
        self._sheets = 0
        self._fading: Optional[asyncio.Task[None]] = None
        self._programs: dict[str, tuple[str, str, str]] = {}
        self._lesson: Optional[Lesson] = None
        self.office = Office(home)
        self._road: dict[str, list[dict[str, Any]]] = {}
        self._as_they_were: dict[str, dict[str, str]] = {}
        self._forms_before: dict[str, dict[str, str]] = {}
        self._touched: dict[str, list[Path]] = {}
        self._readable: set[str] = set()
        self._looked: set[str] = set()
        self._warned: dict[str, set[str]] = {}
        self._done: dict[str, list[str]] = {}
        self._pressed: dict[str, Counter[str]] = {}
        self._lines: dict[str, tuple[str, frozenset[str]]] = {}
        self._sent: dict[str, list[list[str]]] = {}
        self._apps: dict[str, dict[str, list[str]]] = {}
        self._app_views: dict[str, dict[str, list[str]]] = {}
        self._app_repeats: dict[str, Counter[str]] = {}
        self._app_states: dict[str, dict[str, set[str]]] = {}
        self._app_frames: dict[str, Frame] = {}
        self._app_at: dict[str, tuple[float, float]] = {}
        self._app_written: dict[str, set[str]] = {}
        self._told_idle: set[str] = set()
        self._told_absent: set[str] = set()
        self._lost_app: set[str] = set()
        self._on_show: dict[str, set[str]] = {}
        self._show_after: set[str] = set()
        self._figures: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._drawn_on: dict[str, tuple[str, str]] = {}
        self._kept_sheet: set[str] = set()
        self._shut_out: set[str] = set()
        self._traced: dict[str, set[str]] = {}
        self._went_down: Counter[str] = Counter()
        self._scrolled: Counter[str] = Counter()
        self._told_whole: set[str] = set()
        self._no_finer: set[tuple[str, str]] = set()
        self._laid: dict[str, list[str]] = {}
        self._sent_to_shapes: set[str] = set()
        self._as_keys: set[tuple[str, str]] = set()
        self._watched: dict[str, tuple[str, str]] = {}
        self._heard: dict[str, tuple[str, str]] = {}
        self._told_film: set[str] = set()
        self._complete: dict[str, bool] = {}
        self._absent: dict[str, list[str]] = {}
        self._wanted: dict[str, list[dict[str, Any]]] = {}
        self._told_sheet: set[str] = set()
        self._for_their_eyes: dict[str, str] = {}
        self._file_shown: dict[str, Path] = {}
        self.trials_come_to_the_screen = False
        self.lock_beat = 4.0
        self._view_since: dict[str, float] = {}
        self.rest_beat, self.view_rest, self.browser_rest = 15.0, 300.0, 60.0
        self._person: Optional[tuple[str, ...]] = None
        self._before_closing: dict[str, dict[str, list[str]]] = {}
        self.speech_pace = 15.0
        self._app_turns: dict[str, asyncio.Lock] = {}
        self._app_held: dict[str, dict[str, asyncio.Lock]] = {}
        self._app_typed: dict[str, dict[str, list[str]]] = {}
        self._veils: dict[tuple[str, str], Veil] = {}
        self._unseen: set[tuple[str, str]] = set()
        self._unkept: dict[str, set[str]] = {}
        self._app_last: dict[tuple[str, str], str] = {}
        self._app_kept: dict[tuple[str, str], str] = {}
        self._app_looks: dict[str, Counter[str]] = {}
        self._lent: dict[str, dict[Path, tuple[Path, str]]] = {}
        self._app_unsaved: dict[str, set[str]] = {}
        self._told_to_save: set[str] = set()
        self.app_icons: dict[str, bytes] = {}
        self.hand_points: Callable[[], bool] = lambda: False
        self.hand_types: Callable[[], bool] = lambda: True
        self._blind_until = 0.0
        self._shelf = [fold(app.stem) for shelf in map(Path, SHELVES) if shelf.is_dir() for app in shelf.glob("*.app")]
        self._in_front: set[str] = set()
        self._eyes_asked = False
        self._looks: dict[str, dict[str, str]] = {}
        self._worked_at: dict[str, int] = {}
        self._last_opened: dict[str, str] = {}
        self._ahead: dict[str, asyncio.Future[Any]] = {}
        self._look_row: Counter[str] = Counter()
        self._afresh: set[str] = set()
        self._previewed: dict[str, Path] = {}
        self._missing: dict[str, list[str]] = {}
        self._told_false: set[str] = set()
        self._told_cut: Counter[str] = Counter()
        self._whole: dict[str, list[str]] = {}
        self._no_such_device: dict[str, str] = {}
        self._gathered: dict[str, list[str]] = {}
        self._reminded: set[str] = set()
        self._open_apps: list[str] = []
        self._opened: dict[str, Counter[str]] = {}
        self.dialogue: deque[tuple[float, str, str]] = deque(maxlen=12)
        self.on_frame: Optional[Callable[[ComputerMission, Frame], None]] = None
        self.on_hand: Optional[Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]] = None
        self.hand_ready: Callable[[], bool] = lambda: False
        self.hand_wait = 1.5
        self.hand_patience = 24
        self.app_beats = (0.3, 0.9)
        self.app_patience = 90.0
        self.eye: Optional[Callable[[bytes], Awaitable[str]]] = None
        self.sight: Any = None
        self._same_wall: dict[str, Counter[str]] = {}
        self._passages: set[str] = set()
        self._app_wrote: dict[tuple[str, str], list[str]] = {}
        self._asked_work: dict[str, Optional[dict[str, Any]]] = {}
        self.on_open: Optional[Callable[[Path], None]] = None
        self.on_open_page: Optional[Callable[[str], bool]] = None
        self.on_view: Optional[Callable[[Optional[ComputerMission]], None]] = None
        self.on_draw: Optional[Callable[[dict[str, Any]], None]] = None
        self.shown: Optional[str] = None
        self.wide = False
        self.prepare_only = False

    def listen(self, listener: Listener) -> None:
        self._listeners.append(listener)

    def _emit(
        self, kind: str, mission: ComputerMission, category: str, payload: Optional[dict[str, Any]] = None
    ) -> None:
        data = payload or {}
        self.journal.record(mission.mission_id, kind, category, data)
        kept = mission.to_dict()
        if mission.verdict.get("private"):
            kept["answer"] = "(private)"
        self.journal.save_checkpoint(mission.mission_id, kept, mission.state.value)
        for listener in list(self._listeners):
            listener(kind, mission, data)

    def _doing(self, mission: ComputerMission, activity: str) -> None:
        if mission.activity != activity:
            mission.activity = activity
            for listener in list(self._listeners):
                listener("activity", mission, {})

    def _move(
        self,
        mission: ComputerMission,
        state: MissionState,
        category: str = "system",
        payload: Optional[dict[str, Any]] = None,
    ) -> None:
        held = mission.state is MissionState.PAUSED and not mission.running.is_set()
        if held and state is not MissionState.PAUSED and state not in TERMINAL:
            mission.before_pause = state
            return
        if mission.move(state):
            self._emit(f"state:{state.value}", mission, category, payload)

    def model(self) -> ComputerModel:
        if self._model is None:
            self._model = self._factory()
        return self._model

    async def reload_model(self) -> None:
        old, self._model = self._model, None
        if old is not None:
            await old.aclose()

    async def start(self) -> None:
        for row in reversed(self.journal.list_checkpoints()[:40]):
            if "instruction" not in row["lane"]:
                continue
            mission = ComputerMission.from_checkpoint(row["lane"])
            self.missions[mission.mission_id] = mission
            if not mission.terminal:
                mission.before_pause = MissionState.OBSERVING
                mission.state = MissionState.PAUSED
                mission.running.clear()
                mission.restarted = True
                mission.reason = "restart"
                self._emit("interrupted_by_restart", mission, "system")
        await self.mirror.start()
        self._tasks["watch"] = asyncio.create_task(self._keep_watch())
        self._tasks["waker"] = asyncio.create_task(self._go_on_when_the_model_is_back())
        self._tasks["rest"] = asyncio.create_task(self._let_the_mirror_rest())

    def _asleep(self) -> list[ComputerMission]:
        return [m for m in self.missions.values() if m.state is MissionState.PAUSED and _NO_MODEL.match(m.reason or "") and m.mission_id not in self._tasks]

    async def _let_the_mirror_rest(self) -> None:
        while True:
            await asyncio.sleep(self.rest_beat)
            old = [i for i in self._views if i != self.shown and i not in self._manual and time.monotonic() - self._view_since.get(i, 0.0) > self.view_rest]
            for mission_id in old:
                self._views.remove(mission_id)
                self._view_since.pop(mission_id, None)
                await self.mirror.release(mission_id)
            if not self.active() and self.shown is None:
                await self.mirror.nap(self.browser_rest)

    async def _go_on_when_the_model_is_back(self) -> None:
        pause = WAKE_FIRST
        while True:
            await asyncio.sleep(WAKE_BEAT)
            if not self._asleep() or self.emergency:
                pause = WAKE_FIRST
                continue
            await asyncio.sleep(pause)
            if any((m.reason or "").startswith(("model_auth", "model_missing_key")) for m in self._asleep()):
                await self.reload_model()
            try:
                if self.model().can_write:
                    await self.model().written("Answer with the word ok.", "ok ?", 20.0)
                else:
                    await self.model().structured("Answer with ready true.", "ready ?", [], "ready", READY_SCHEMA)
            except (ModelError, KeyError):
                pause = min(pause * 1.8, WAKE_LAST)
                continue
            pause = WAKE_FIRST
            for mission in self._asleep():
                self._emit("model_is_back", mission, "system", {"waited_for": mission.reason})
                self.resume(mission.mission_id)

    async def _keep_watch(self) -> None:
        while True:
            for row in self.watches.due():
                if self.emergency or any(m.source == "watch" for m in self.active()):
                    break
                self.watches.later(row)
                await self._look_for_news(row)
            await asyncio.sleep(WATCH_BEAT)

    async def _look_for_news(self, row: dict[str, Any]) -> None:
        asked = f"{row['what']}\nOne look, now: read it and answer with the present facts only, in one short sentence, with the figures and the names. Do not write any file, do not set anything up, do not speak of a change or of a next time."
        mission = ComputerMission(instruction=row["what"], source="watch")
        self.missions[mission.mission_id] = mission
        self._emit("mission_created", mission, "requested", {"instruction": row["what"], "source": "watch"})

        async def work() -> None:
            self._move(mission, MissionState.UNDERSTANDING)
            await self._plan(mission, [{**plain_order(row["what"]), "instruction": asked}])

        self._spawn(mission, work())
        await mission.finished.wait()
        if mission.state is not MissionState.SUCCEEDED or not mission.answer.strip():
            row["missed"] = int(row.get("missed", 0)) + 1
            self.watches.save()
            return
        news, before = " ".join(mission.answer.split())[:260], str(row["last"])
        if row not in self.watches.rows or same_news(before, news):
            return
        row["last"], row["missed"] = news, 0
        self.watches.save()
        self._emit("news", mission, "observed", {"first": not before})
        told = ComputerMission(instruction=f"(veille) {row['what']}", source="voice")
        self.missions[told.mission_id] = told
        self._reply(told, news if not before else f"Du nouveau : {news}")
        await self._show_news(row["what"], news)

    async def _show_news(self, what: str, news: str) -> None:
        if self.on_draw is None:
            return
        name = f"news-{new_id('n')}"
        try:
            page = (await self.mirror.space(name)).page()
            title = drawing.clean_ink(await letters(page, "À savoir", "round", "#D64541", 40))
            body = drawing.clean_ink(await letters(page, news, "round", "#1F3A8A", 32))
        except (SpaceError, PlaywrightError):
            return
        finally:
            await self.mirror.release(name)
        self._draw_out({"clear": True, "shapes": card(title, body, len(in_lines(news, 32)))})
        mark = self._sheets

        async def later() -> None:
            await asyncio.sleep(CARD_SECONDS)
            if self._sheets == mark:
                self._draw_out({"clear": True, "shapes": []})

        self._tasks["card"] = asyncio.create_task(later())

    def _watch(self, mission: ComputerMission, what: str, minutes: float, reply: str) -> None:
        if minutes < 0:
            gone = self.watches.drop(what)
            self._reply(mission, "D'accord, je ne surveille plus rien là-dessus." if gone else "Je ne surveillais rien.")
            return
        row = self.watches.add(what or mission.instruction, minutes or 30.0)
        self._reply(mission, reply or f"D'accord, je te préviens dès qu'il y a du nouveau, je regarde toutes les {row['minutes']:g} minutes.")

    async def stop(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        await self.mirror.stop()
        await self.reload_model()
        self.journal.close()

    def active(self) -> list[ComputerMission]:
        return [m for m in self.missions.values() if not m.terminal]

    def submit(self, text: str, source: str = "text") -> ComputerMission:
        instruction = text.strip()
        if not instruction:
            raise ValueError("empty instruction")
        mission = ComputerMission(instruction=instruction, source=source)
        self.missions[mission.mission_id] = mission
        self._said("person", instruction)
        self._emit("mission_created", mission, "requested", {"instruction": instruction, "source": source})
        if self._control(mission, fold(instruction).strip(" .!?")):
            return mission
        if self.emergency:
            mission.reason = "emergency_stop"
            mission.answer = "Arrêt d'urgence actif. Dis « reprends » pour me réactiver."
            self._move(mission, MissionState.FAILED, "rejected")
            return mission
        self._spawn(mission, self._understand(mission))
        return mission

    def _control(self, mission: ComputerMission, words: str) -> bool:
        others = [m for m in self.active() if m is not mission]
        if _EMERGENCY.fullmatch(words):
            self.emergency_stop(keep=mission)
            reply = "Arrêt d'urgence : plus aucune action ne part."
        elif _STOP.fullmatch(words):
            for item in others:
                self.cancel(item.mission_id)
            learning, self._lesson = self._lesson is not None and self._lesson.running, None
            reply = f"{len(others)} mission(s) arrêtée(s)." if others else "D'accord, on arrête la leçon ici." if learning else "Aucune mission en cours."
        elif _PAUSE.fullmatch(words):
            for item in others:
                self.pause(item.mission_id)
            reply = f"{len(others)} mission(s) en pause." if others else "Aucune mission en cours."
        elif _SHOW.fullmatch(words):
            known = [m for m in self.missions.values() if m.mission_id in self.mirror.spaces]
            live = [m for m in known if not m.terminal] or known
            if live:
                self.show(live[-1].mission_id)
            reply = f"Voici « {live[-1].title} » en direct." if live else "Rien n'est ouvert dans le miroir."
        elif _WIDE.fullmatch(words):
            known = [m for m in self.missions.values() if m.mission_id in self.mirror.spaces]
            live = [m for m in known if m.mission_id == self.shown] or [m for m in known if not m.terminal] or known
            if live:
                self.show(live[-1].mission_id, wide=True)
            reply = "Voilà, en plein écran." if live else "Je n'ai rien d'ouvert à te montrer."
        elif _NARROW.fullmatch(words):
            if self.shown:
                self.show(self.shown, wide=False)
            reply = "C'est réduit." if self.shown else "Rien n'est affiché."
        elif _HIDE.fullmatch(words):
            reply = "C'est caché, je continue dans le miroir." if self.hide() else "Rien n'est affiché."
        elif _ERASE.fullmatch(words):
            self._draw_out({"clear": True, "shapes": []})
            reply = "Dessin effacé."
        elif _UNDO.fullmatch(words) and not any(not m.terminal for m in others):
            reply = self._take_back(mission)
        elif _THANKS.fullmatch(words):
            mission.activity = "love"
            reply = "Avec plaisir."
        elif _RESUME.fullmatch(words):
            self.emergency = False
            waiting = [m for m in others if m.state is MissionState.PAUSED]
            for item in waiting:
                self.resume(item.mission_id)
            reply = f"{len(waiting)} mission(s) reprise(s)." if waiting else "Je suis prêt."
        else:
            return False
        self._reply(mission, reply)
        return True

    def _reply(self, mission: ComputerMission, text: str, private: bool = False) -> None:
        mission.answer = text
        self._said("you", "(looked at the person's screen and told them what is on it)" if private else text)
        mission.verdict = {"kind": "reply", **({"private": True} if private else {})}
        if mission.state is MissionState.CREATED:
            self._move(mission, MissionState.UNDERSTANDING)
        self._move(mission, MissionState.SUCCEEDED, "system", {"reply": "(private)" if private else text})

    def _spawn(self, mission: ComputerMission, work: Awaitable[None]) -> None:
        async def guard() -> None:
            try:
                await work
            except MissionStopped:
                await self._drop_ahead(mission)
                mission.reason = mission.reason or "stopped"
                if not mission.terminal:
                    self._move(mission, MissionState.CANCELLED, "cancelled", {"reason": mission.reason})
            except MissionSuspended as exc:
                mission.reason = str(exc)
                if mission.reason.startswith(("model_auth", "model_missing_key")):
                    await self.reload_model()
                mission.restarted = True
                mission.running.clear()
                self._move(mission, MissionState.PAUSED, "system", {"reason": mission.reason})
            except ModelError as exc:
                mission.reason = f"model_{exc.kind}: {exc}"
                self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                mission.reason = f"{type(exc).__name__}: {str(exc)[:300]}"
                if not mission.terminal:
                    self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})

        task = asyncio.ensure_future(guard())
        self._tasks[mission.mission_id] = task
        task.add_done_callback(lambda t, i=mission.mission_id: self._forget(i, t))

    def _forget(self, mission_id: str, task: asyncio.Task[None]) -> None:
        if self._tasks.get(mission_id) is task:
            del self._tasks[mission_id]

    def facts(self, exclude: Optional[ComputerMission] = None) -> str:
        rows = []
        now = datetime.now(timezone.utc)
        for mission in list(self.missions.values())[-8:]:
            if mission is exclude or mission.verdict.get("kind") == "reply":
                continue
            if mission.terminal and mission.finished_at:
                if (now - datetime.fromisoformat(mission.finished_at)).total_seconds() > FACTS_SECONDS:
                    continue
            rows.append(
                {
                    "id": mission.mission_id,
                    "title": mission.title,
                    "instruction": mission.instruction if not mission.brief else mission.brief.instruction,
                    "state": mission.state.value,
                    "verified": mission.verdict.get("verdict") == "achieved",
                    "result": mission.answer,
                    "why_it_stopped": mission.reason,
                    "waiting_question": mission.question,
                    "waiting_approval": mission.approval.summary if mission.approval else "",
                    "page": f"{mission.page_title} {mission.url}".strip(),
                    "last_actions": [s.label for s in mission.steps[-10:]],
                    "dispatched": [s.label for s in mission.steps if s.consequential],
                }
            )
        rows += [{"kept_informed_of": row["what"], "every_minutes": row["minutes"]} for row in self.watches.rows]
        if self._lesson is not None and self._lesson.running:
            rows.append({"lesson_running": self._lesson.asked, "question_waiting": self._lesson.question})
        return json.dumps(rows, ensure_ascii=False)

    async def _teach(self, mission: ComputerMission) -> None:
        said = mission.instruction
        lesson = self._lesson if self._lesson is not None and self._lesson.running else None
        checked = lesson.checked(said) if lesson is not None else ""
        if lesson is None:
            lesson = self._lesson = Lesson(asked=said)
        lesson.at = time.monotonic()
        lesson.talk.append(f"pupil: {said}")
        told = (
            f"<asked_at_the_start>{lesson.asked}</asked_at_the_start>\n<lesson_so_far>\n" + "\n".join(lesson.talk[-16:-1]) + "\n</lesson_so_far>\n"
            f"<score>right {lesson.right}, wrong {lesson.wrong}</score>\n<pupil_says_now>{said}</pupil_says_now>\n<check>{checked or 'nothing to calculate'}</check>"
            + ("\n<note>The pupil wants to stop: finish the lesson.</note>" if STOPS.search(fold(said)) else "")
        )
        waiting, wrong = (lesson.question, lesson.sum), ""
        for _ in range(3):
            note = f"\n<note>Your last proposal was refused before the pupil heard it: {wrong}</note>" if wrong else ""
            step, usage = await self._until(mission, self.model().structured(prompts.LESSON_SYSTEM, told + note, [], "lesson", prompts.LESSON_SCHEMA))
            mission.usage.add(usage)
            wrong = fault(step, waiting[0], bool(MATHS.search(fold(lesson.asked))), lesson.row)
            if not wrong:
                break
        if lesson.row >= 2 and plain(str(step["question"])) != plain(waiting[0]):
            lesson.row = 0
        lesson.question, lesson.sum = str(step["question"]).strip(), str(step["sum"]).strip()
        if not lesson.question and not step["finished"] and waiting[0]:
            lesson.question, lesson.sum = waiting
        spoken = plain_sentences(once(str(step["say"]), lesson.question))
        lesson.talk.append(f"teacher: {spoken}" + (f" [on the board: {' / '.join(step['lines'])}]" if step["lines"] else ""))
        await self._write_on_the_board(mission, step)
        self._emit("taught", mission, "system", {"checked": checked, "sum": lesson.sum, "right": lesson.right, "wrong": lesson.wrong})
        if step["finished"] or not lesson.question:
            self._lesson = None
        self._reply(mission, spoken)

    async def _write_on_the_board(self, mission: ComputerMission, step: dict[str, Any]) -> None:
        curves = [str(c) for c in step.get("curves") or [] if value_at(str(c), 1.3) is not None or value_at(str(c), 0.4) is not None]
        if self.on_draw is None or not (step["lines"] or step["groups"] or curves):
            return
        answer = compute(str(step["sum"])) if str(step["sum"]).strip() else None
        lines = [str(line)[:48] for line in step["lines"][:6] if str(line).strip()]
        drawn: list[dict[str, Any]] = []
        if answer is not None:
            lines = [re.sub(rf"=\s*{re.escape(f'{answer:g}')}\s*$", "= ?", line) for line in lines]
        try:
            page = (await self._until(mission, self.mirror.space(mission.mission_id))).page()
            lines = [pretty(line) for line in lines]
            blocks = ["\n".join(lines)] if curves and lines else lines
            written = [drawing.clean_ink(await self._until(mission, letters(page, block, "round", "#1F3A8A", 25 if curves else 0))) for block in blocks]
            if curves:
                marks = [(float(p["x"]), float(p["y"]), str(p["name"])) for p in step.get("points") or []]
                drawn, names = plot(curves, marks, float(step.get("from") or 0), float(step.get("to") or 0))
                for text, x, y in names:
                    ink = drawing.clean_ink(await self._until(mission, letters(page, text, "round", "#333333")))
                    drawn += drawing._within(ink, x - 9 * len(text), y - 11, 18 * len(text), 22)
            groups = []
            for row in step["groups"][:3] if not drawn else []:
                color = str(row["color"]) if re.fullmatch(r"#[0-9a-fA-F]{6}", str(row["color"])) else "#D64541"
                groups.append((drawing.clean_ink(await self._until(mission, letters(page, str(row["thing"])[:4], "round", color))), int(row["count"]), int(row["taken"])))
        finally:
            await self.mirror.release(mission.mission_id)
        self._draw_out({"clear": True, "shapes": board([ink for ink in written if ink], groups, drawn)})

    async def _understand(self, mission: ComputerMission) -> None:
        self._move(mission, MissionState.UNDERSTANDING)
        if self._lesson is not None and self._lesson.running and self._lesson.question:
            if heard_number(mission.instruction) is not None and len(mission.instruction.split()) <= 12 or STOPS.search(fold(mission.instruction)):
                await self._teach(mission)
                return
        if await self._open_the_place(mission):
            return
        started = time.monotonic()
        self._start_ahead(mission)
        try:
            facts = f"<facts>{self.facts(mission)}</facts>\n<conversation>\n{self._talk(mission)}\n</conversation>"
            words = f"<user_says>{mission.instruction}</user_says>\n{roles_of_files(mission.instruction)}".strip()
            told = f"<what_you_are>{prompts.WHAT_YOU_ARE}</what_you_are>\n<directory>\n{prompts.DIRECTORY}\n</directory>\n{facts}\n{words}"
            data, usage = await self._until(
                mission, self.model().structured(prompts.ROUTER_SYSTEM, told, [], "decision", prompts.ROUTER_SCHEMA)
            )
            invented = self._invented(data, told)
            if invented:
                mission.usage.add(usage)
                self._emit("unfounded_reply", mission, "system", {"what": invented})
                note = f"<note>{prompts.UNFOUNDED.format(what=', '.join(invented[:6]))}</note>"
                data, usage = await self._until(
                    mission,
                    self.model().structured(
                        prompts.ROUTER_SYSTEM, f"{told}\n{note}", [], "decision", prompts.ROUTER_SCHEMA
                    ),
                )
                still = self._invented(data, told)
                if still == ["work that was not done"]:
                    data = {**data, "intent": "missions", "reply": "D'accord, je m'en occupe.", "missions": [plain_order(mission.instruction)]}
                elif still:
                    data = {**data, "reply": in_tongue("Je n'en suis pas sûr. Tu veux que je cherche ?", tongue(mission.instruction) or "fr"), "unsure": True}
            if data["intent"] == "answer" and refuses(str(data["reply"])):
                mission.usage.add(usage)
                self._emit("refused_before_trying", mission, "system", {"reply": str(data["reply"])[:200]})
                data, usage = await self._until(
                    mission,
                    self.model().structured(
                        prompts.ROUTER_SYSTEM, f"{told}\n<note>{prompts.TRY}</note>", [], "decision", prompts.ROUTER_SCHEMA
                    ),
                )
        except ModelError as exc:
            if exc.kind in _WAITING_FOR_USER:
                raise MissionSuspended(f"model_{exc.kind}: {exc}") from exc
            if exc.kind != "structured":
                raise
            usage = Usage()
            data = {"intent": "missions", "reply": "D'accord, je m'en occupe.", "target_ids": [], "guidance": "", "sum": "", "missions": [plain_order(mission.instruction)]}
        if data["intent"] == "answer" and (data.get("unsure") or _ALREADY.search(fold(str(data["reply"])))) and (named := [n for n in dict.fromkeys(_ANY_FILE.findall(mission.instruction)) if not self._named_files(n)]):
            self._emit("not_there_any_more", mission, "observed", {"files": named[:4]})
            data = {**data, "intent": "missions", "reply": ON_IT.get(tongue(mission.instruction) or "fr", ON_IT["fr"]), "missions": [plain_order(mission.instruction)]}
        heard, spoken = tongue(mission.instruction), tongue(str(data["reply"]))
        if data["intent"] == "answer" and heard and spoken and heard != spoken:
            try:
                again, more = await self._until(
                    mission, self.model().structured(prompts.ROUTER_SYSTEM, f"{told}\n<note>Your reply was « {str(data['reply'])[:400]} ». Give the same reply in the language of user_says.</note>", [], "decision", prompts.ROUTER_SCHEMA)
                )
                mission.usage.add(more)
                if again["intent"] == "answer" and tongue(str(again["reply"])) in (heard, None):
                    data = {**data, "reply": again["reply"]}
            except ModelError:
                pass
        if data["intent"] == "missions" and self.on_draw is not None and _DRAWS_HERE.search(fold(mission.instruction)) and not named_site(mission.instruction) and not apps_named_in(mission.instruction):
            data = {**data, "intent": "draw", "missions": []}
        if data["intent"] == "draw" and ((site := named_site(mission.instruction)) or apps_named_in(mission.instruction)):
            data = {**data, "intent": "missions", "reply": ON_IT.get(tongue(mission.instruction) or "fr", ON_IT["fr"]), "missions": [{**plain_order(mission.instruction), "start_url": f"https://{site}" if site else ""}]}
        data = {**data, "missions": [{**row, "start_url": on_a_new_sheet(mission.instruction, str(row.get("start_url") or ""))} for row in data["missions"]]}
        mission.usage.add(usage)
        mission.timings["model_ms"] += (time.monotonic() - started) * 1000.0
        intent = str(data["intent"])
        targets = self._targets(data["target_ids"], mission)
        if intent != "missions" or len(data["missions"]) != 1 or str(data["missions"][0]["start_url"]).strip():
            await self._drop_ahead(mission)
        reply = str(data["reply"]).strip()
        if intent == "answer":
            reply = self._with_sum(reply, str(data.get("sum") or ""), tongue(mission.instruction) or "fr")
        if intent == "missions" and data["missions"]:
            if reply:
                spoken = tongue(mission.instruction)
                if _ALREADY.search(fold(reply)) or spoken in ON_IT and tongue(reply) not in ("", spoken):
                    reply = ON_IT.get(spoken, ON_IT["fr"])
                reply = elided(reply)
                self._said("you", reply)
                self._emit("acknowledged", mission, "system", {"say": reply})
            await self._plan(mission, data["missions"])
            return
        if intent == "guide" and targets and str(data["guidance"]).strip():
            for item in targets:
                self.guide(item.mission_id, str(data["guidance"]))
        elif intent == "pause":
            for item in targets:
                self.pause(item.mission_id)
        elif intent == "resume":
            for item in targets:
                self.resume(item.mission_id)
        elif intent == "cancel":
            live = [item for item in targets if not item.terminal]
            for item in live:
                self.cancel(item.mission_id)
            if not live:
                reply = self._take_back(mission)
        elif intent == "show":
            known = [m for m in self.missions.values() if m.mission_id in data["target_ids"]]
            visible = [m for m in known or targets if m.mission_id in self.mirror.spaces]
            if visible:
                self.show(visible[-1].mission_id)
            elif not await self._apps_seen("show"):
                reply = "Cette page n'est plus ouverte dans le miroir."
        elif intent == "hide":
            self.hide()
            await self._apps_seen("hide")
        elif intent == "erase":
            self._draw_out({"clear": True, "shapes": []})
        elif intent == "draw":
            await self._draw(mission)
            return
        elif intent == "watch":
            self._watch(mission, str(data["guidance"]).strip(), float(data.get("every_minutes") or 0), reply)
            return
        elif intent == "teach":
            await self._teach(mission)
            return
        elif intent == "look_at_screen":
            await self._see_screen(mission)
            return
        self._reply(mission, reply or "D'accord.")

    @staticmethod
    def _with_sum(reply: str, expression: str, language: str) -> str:
        result = spoken_number(compute(expression), language)
        if not result:
            return reply.replace("{result}", "").strip()
        if "{result}" in reply:
            return reply.replace("{result}", result)
        return reply if result in reply else f"{'That makes' if language == 'en' else 'Ça fait'} {result}."

    async def _apps_seen(self, order: str) -> bool:
        if self.on_hand is None or not self._open_apps:
            last = next((Path(p) for p in reversed(list(self._app_kept.values())) if p and Path(p).is_file()), None)
            if order == "show" and last is not None and self.on_open is not None:
                self.on_open(last)
                return True
            return False
        names = self._open_apps[-1:] if order == "show" else list(self._open_apps)
        return any([bool((await self.on_hand({"do": order, "app": name})).get("ok")) for name in names])

    def _take_back(self, mission: ComputerMission) -> str:
        if not self.files.past:
            return "Rien n'est en cours, et il n'y a rien à annuler."
        self._step(mission, "Annule le dernier changement de fichiers")
        told = self.files.undo()
        return "C'est annulé, tout est revenu comme avant." if told.startswith("undone") else "Je n'ai rien pu remettre en place."

    async def _draw(self, mission: ComputerMission) -> None:
        if self.on_draw is None:
            self._reply(mission, "Aucun écran n'est relié pour dessiner.")
            return
        asked = f"<conversation>\n{self._talk(mission)}\n</conversation>\n<user_says>{mission.instruction}</user_says>"
        data = await self._compose(mission, asked)
        models = [row for row in data.get("models", []) if row.get("articles")][: drawing.MODELS_AT_MOST]
        svg, design = str(data.get("svg") or ""), str(data.get("design") or "").strip()
        words = [row for row in data.get("words") or [] if str(row.get("text") or "").strip()][:5]
        parts: list[list[dict[str, Any]]] = []
        missing: list[str] = []
        near: list[str] = []
        written: list[tuple[str, list[dict[str, Any]]]] = []
        if models or svg or design or words:
            self._emit("acknowledged", mission, "system", {"say": DRAWING.get(tongue(mission.instruction), DRAWING["fr"])})
            self._doing(mission, "drawing")
            try:
                for row in models:
                    part = await self._from_a_model(mission, row)
                    if not part:
                        part = drawing.cutout(str(row.get("emoji", "")))
                        (near if part else missing).append(str(row.get("called") or row["articles"][0]))
                    parts.append(part)
                for row in words:
                    color = str(row.get("color") or "")
                    ink = await self._until(
                        mission,
                        letters((await self._until(mission, self.mirror.space(mission.mission_id))).page(), str(row["text"]), str(row.get("style") or "hand"), color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#1F3A8A"),
                    )
                    written.append((str(row.get("place") or "middle"), drawing.clean_ink(ink)))
                if svg:
                    parts.append(await self._from_a_plan(mission, asked, svg, [str(x) for x in data.get("svg_names", [])]))
                elif design:
                    parts.append(await self._from_a_design(mission, design, [str(x) for x in data.get("svg_names", [])]))
            finally:
                await self.mirror.release(mission.mission_id)
        tint = str(data.get("tint") or "")
        if re.fullmatch(r"#[0-9a-fA-F]{6}", tint):
            parts = [drawing.tinted(part, tint) if part and part[0]["kind"] == "ink" else part for part in parts]
        shapes = drawing.composed([part for part in parts if part], [(place, ink) for place, ink in written if ink])
        shapes += [shape for shape in (clean_shape(row) for row in data["shapes"][:400]) if shape is not None]
        if not shapes or not self._draw_out({"clear": bool(data["clear_first"]), "shapes": shapes}):
            self._reply(mission, "Je n'ai pas réussi à préparer ce dessin.")
            return
        said = str(data["reply"]).strip() or "C'est dessiné."
        wait = fades_after(mission.instruction)
        if wait:
            self._fading = asyncio.create_task(self._fade(self._sheets, wait))
        if missing:
            said = f"Il me manque un bon modèle pour : {', '.join(missing)}. Le reste est dessiné."
        elif near:
            said = f"Je n'ai pas trouvé de bon modèle pour : {', '.join(near)}. J'ai mis le dessin le plus proche."
        self._reply(mission, said)

    async def _fade(self, sheet: int, wait: float) -> None:
        await asyncio.sleep(wait)
        if self._sheets == sheet:
            self._draw_out({"clear": True, "shapes": []})

    async def _compose(self, mission: ComputerMission, asked: str) -> dict[str, Any]:
        started = time.monotonic()
        data, usage = await self._until(
            mission, self.model().structured(prompts.DRAW_SYSTEM, asked, [], "drawing", prompts.DRAW_SCHEMA)
        )
        mission.usage.add(usage)
        mission.timings["model_ms"] += (time.monotonic() - started) * 1000.0
        return data

    async def _named(self, picture: bytes) -> str:
        try:
            return (await self.eye(picture)).strip() if self.eye is not None and picture else ""
        except (ModelError, OSError):
            return ""

    async def _from_a_model(self, mission: ComputerMission, row: dict[str, Any]) -> list[dict[str, Any]]:
        names = drawing.known_as([str(x) for x in row.get("names", [])], [str(x) for x in row["articles"]])
        best: tuple[float, list[dict[str, Any]], str] = (0.7, [], "")
        started = time.monotonic()
        for title in [str(x) for x in row["articles"]][:3]:
            url = drawing.article_url(title)
            if not url or self.on_hand is None or best[1] or time.monotonic() - started > DRAW_SECONDS:
                break
            self._step(mission, f"Cherche un modèle : {title}")
            for address, image in await self._models_in(mission, url, names):
                if time.monotonic() - started > DRAW_SECONDS:
                    break
                told = await self.on_hand({"do": "sketch", "image": base64.b64encode(image).decode()})
                shapes = drawing.clean_ink(told.get("shapes", [])) if told.get("ok") else []
                if not shapes:
                    continue
                seen = await self._until(mission, self._named(base64.b64decode(str(told.get("picture", "")))))
                score = drawing.likeness(seen, names, float(told.get("cut", 0.0)))
                self._emit("sketched", mission, "observed", {"from": address[:200], "seen": seen[:60], "score": round(score, 2)})
                if score > best[0]:
                    best = (score, shapes, address)
                if score >= drawing.ENOUGH:
                    break
        if best[1]:
            self._step(mission, f"Dessine d'après {best[2].split('?')[0].rsplit('/', 1)[-1][:80]}")
        return best[1]

    async def _models_in(self, mission: ComputerMission, url: str, names: list[str]) -> list[tuple[str, bytes]]:
        try:
            space = await self._until(mission, self.mirror.space(mission.mission_id, url))
            await self._until(mission, space.goto(url))
            if any("429" in notice for notice in space.take_notices()):
                await self._until(mission, asyncio.sleep(TOO_FAST_SECONDS))
                await self._until(mission, space.goto(url))
            wanted = drawing.promising(await self._until(mission, space.pictures()), names, LOOK_AT_MOST)
            images = await self._until(mission, asyncio.gather(*(space.fetch(address) for address in wanted), return_exceptions=True))
        except (SpaceError, PlaywrightError):
            return []
        return [(address, image) for address, image in zip(wanted, images) if isinstance(image, bytes) and image]

    async def _from_a_plan(self, mission: ComputerMission, asked: str, svg: str, names: list[str]) -> list[dict[str, Any]]:
        best: tuple[float, list[dict[str, Any]]] = (-1.0, [])
        for turn in range(2):
            safe = safe_svg(svg)
            if safe is not None:
                space = await self._until(mission, self.mirror.space(mission.mission_id))
                shapes, picture = await self._until(mission, strokes(space.page(), safe))
                seen = await self._until(mission, self._named(picture))
                score = drawing.likeness(seen, names, 0.0)
                self._emit("sketched", mission, "observed", {"from": "plan", "seen": seen[:60], "score": round(score, 2)})
                if shapes and score > best[0]:
                    best = (score, shapes)
                if score >= 1.0 or not names:
                    break
            else:
                seen = "nothing, the svg is not valid"
            if turn == 0:
                note = prompts.DRAW_AGAIN.format(seen=seen or "unknown", names=" or ".join(names))
                svg = str((await self._compose(mission, f"{asked}\n<note>{note}</note>")).get("svg") or "")
        return drawing.clean_ink(best[1])

    async def _from_a_design(self, mission: ComputerMission, design: str, names: list[str]) -> list[dict[str, Any]]:
        self._step(mission, "Dessine d'après son idée")
        best: tuple[float, list[dict[str, Any]]] = (-1.0, [])
        artists = [asyncio.create_task(self._svg_of(mission, design)) for _ in range(ARTISTS)]
        try:
            for ready in asyncio.as_completed(artists):
                try:
                    safe = safe_svg(await self._until(mission, ready))
                except ModelError:
                    continue
                if safe is None:
                    continue
                space = await self._until(mission, self.mirror.space(mission.mission_id))
                shapes, picture = await self._until(mission, strokes(space.page(), safe))
                seen = await self._until(mission, self._named(picture)) if names else ""
                score = drawing.likeness(seen, names, 0.0) if names else min(len(shapes), 30) / 30
                self._emit("sketched", mission, "observed", {"from": "design", "seen": seen[:60], "score": round(score, 2)})
                if shapes and score > best[0]:
                    best = (score, shapes)
                if score >= 1.0:
                    break
        finally:
            for artist in artists:
                artist.cancel()
            await asyncio.gather(*artists, return_exceptions=True)
        return drawing.clean_ink(best[1])

    async def _svg_of(self, mission: ComputerMission, asked: str) -> str:
        if self.model().can_write:
            text, usage = await self.model().written(prompts.SVG_SYSTEM, asked, 40.0)
        else:
            made, usage = await self.model().structured(prompts.SVG_SYSTEM, asked, [], "drawing", prompts.SVG_SCHEMA)
            text = str(made["svg"])
        mission.usage.add(usage)
        return text

    async def _composed(self, mission: ComputerMission, figure: str, tones: list[str], wide: float, high: float) -> list[dict[str, Any]]:
        asked = figure + prompts.TRACED + (f"\nUse only these colours: {', '.join(tones[:40])}." if tones else "")
        room = f"sketch-{mission.mission_id}"
        best: tuple[float, list[dict[str, Any]], str] = (-1.0, [], "")
        try:
            wanted = await self._until(mission, self._things_wanted(mission))
            for turn in range(2):
                note = f"\nA first sketch was shown to someone who was not told the subject. They saw: {best[2]}. Rebuild it so that each thing is recognised at once." if turn else ""
                best = await self._best_sketch(mission, asked + note, room, tones, wide, high, wanted, best)
                if best[0] >= RECOGNISED or not best[2]:
                    break
            return best[1]
        finally:
            await self.mirror.release(room)

    async def _best_sketch(
        self, mission: ComputerMission, asked: str, room: str, tones: list[str], wide: float, high: float, wanted: list[dict[str, Any]], best: tuple[float, list[dict[str, Any]], str]
    ) -> tuple[float, list[dict[str, Any]], str]:
        artists = [asyncio.create_task(self._svg_of(mission, asked)) for _ in range(ARTISTS)]
        try:
            for ready in asyncio.as_completed(artists):
                try:
                    safe = safe_svg(await self._until(mission, ready))
                except ModelError:
                    continue
                if safe is None:
                    continue
                sketch = await self._until(mission, self.mirror.space(room))
                shapes = drawing.clean_ink((await self._until(mission, strokes(sketch.page(), safe)))[0])
                lines, parts = tracing.laid_out(shapes, wide, high)
                if not lines:
                    continue
                picture = await asyncio.to_thread(tracing.preview, lines, parts, wide, high, tones)
                seen, told = await self._until(mission, self._counted(wanted, picture)), ""
                if seen and self.sight is not None:
                    try:
                        told = " ".join(str(await self._until(mission, self.sight.describe(picture, "What is drawn here? Name each thing.", "en"))).split())[:300]
                    except (ModelError, OSError, ValueError):
                        told = ""
                score = tracing.likeness(wanted, seen, told) if seen else 0.0
                self._emit("sketched", mission, "observed", {"from": "figure", "seen": json.dumps(seen), "told": told[:160], "score": round(score, 2)})
                if score > best[0]:
                    best = (score, shapes, told)
                if score >= RECOGNISED or not seen:
                    break
            return best
        finally:
            for artist in artists:
                artist.cancel()
            await asyncio.gather(*artists, return_exceptions=True)

    async def _things_wanted(self, mission: ComputerMission) -> list[dict[str, Any]]:
        if mission.mission_id not in self._wanted:
            try:
                data, usage = await self.model().structured(prompts.THINGS_SYSTEM, mission.instruction, [], "things", prompts.THINGS_SCHEMA)
                mission.usage.add(usage)
                rows: dict[str, dict[str, Any]] = {}
                for row in data["things"][:8]:
                    name, count = str(row["thing"]).strip().lower()[:30], int(row["count"])
                    if name and 0 < count < 30:
                        rows[name] = {**row, "thing": name, "count": max(count, rows.get(name, row)["count"])}
                self._wanted[mission.mission_id] = list(rows.values())
            except (ModelError, KeyError, TypeError, ValueError):
                return []
        return self._wanted[mission.mission_id]

    async def _counted(self, wanted: list[dict[str, Any]], picture: bytes) -> dict[str, int]:
        seen: dict[str, int] = {}
        for row in wanted if self.sight is not None else []:
            asked = f"How many {row['thing']}{'' if row['thing'].endswith('s') else 's'} are visible in this picture? Answer with one number, 0 if none is visible."
            try:
                number = re.search(r"\d+", str(await self.sight.describe(picture, asked, "en")))
            except (ModelError, OSError, ValueError):
                return {}
            if number:
                seen[row["thing"]] = int(number[0])
        return seen

    async def _trace(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        target, figure = str(call.args.get("target") or ""), str(call.args.get("figure") or "").strip()
        exact, wrong = tracing.exact(call.args["shapes"]) if call.args.get("shapes") else ([], "")
        if wrong or not exact and not figure:
            return ToolResult(call, f"Nothing was drawn. {wrong or 'Give figure, the whole scene in words, or shapes, each with its place'}.", error=True)
        if not exact and _EXACT.search(fold(mission.instruction)) and mission.mission_id not in self._sent_to_shapes:
            self._sent_to_shapes.add(mission.mission_id)
            return ToolResult(call, "What is asked is made of exact shapes, and a sketch would not be exact. Call lay_shapes with every shape, its place from 0 to 1000, its colour and its word.", error=True)
        figure = figure or json.dumps(call.args.get("shapes"), sort_keys=True)
        sheet = await space.locate_ref(target)
        if not sheet.usable:
            return ToolResult(call, sheet.problem(), error=True)
        if not sheet.surface:
            return ToolResult(call, f"{target} is not a surface to draw on. Give the drawing of the list.", error=True)
        if figure in self._traced.get(mission.mission_id, set()) or self._traced.get(mission.mission_id) and self._complete.get(mission.mission_id):
            return ToolResult(call, f"The figure is already on the sheet: tracing again would only cover it. {await self._what_is_there(mission, space)}", error=True)
        await self._take_a_brush(mission, space)
        sheet = await self._until(mission, space.locate_ref(target))
        if not sheet.usable or not sheet.surface:
            target = await self._until(mission, self._sheet_on(space)) or target
            sheet = await self._until(mission, space.locate_ref(target))
            if not sheet.usable:
                return ToolResult(call, sheet.problem(), error=True)
        palette = tracing.swatches(space.sighting.things)
        ready = self._figures.setdefault(mission.mission_id, {})
        left, top, right, bottom = sheet.free
        within = call.args.get("within")
        if isinstance(within, list) and len(within) == 4 and all(isinstance(v, (int, float)) for v in within):
            (left, top), (right, bottom) = sheet.at((min(within[0], within[2]), min(within[1], within[3]))), sheet.at((max(within[0], within[2]), max(within[1], within[3])))
            if self._traced.get(mission.mission_id) and (right - left) * (bottom - top) > 0.4 * (sheet.free[2] - sheet.free[0]) * (sheet.free[3] - sheet.free[1]):
                return ToolResult(call, "That place would cover the drawing already there. Give a smaller one, only as large as the part that is absent.", error=True)
        elif self._traced.get(mission.mission_id):
            return ToolResult(call, "Something is already drawn on this sheet. To add to it, call trace with within: the place the new part takes, left, top, right, bottom, from 0 to 1000 on the surface, beside or on what is there.", error=True)
        if min(right - left, bottom - top) < 20:
            return ToolResult(call, "That place is too small to draw in.", error=True)
        if not self._traced.get(mission.mission_id) and not isinstance(within, list) and mission.mission_id not in self._drawn_on:
            if not await asyncio.to_thread(blank, (await self._until(mission, space.look(fresh=True))).jpeg, (left, top, right, bottom)):
                return ToolResult(call, OLD_SHEET, error=True)
        if exact:
            return await self._lay(mission, space, call, target, exact, (left, top, right, bottom), figure)
        if figure not in ready:
            self._step(mission, "Compose la figure")
            ready[figure] = await self._composed(mission, figure, [*palette, *([] if "#ffffff" in palette or not palette else ["#ffffff"])], right - left, bottom - top)
        lines, parts = tracing.laid_out(ready[figure], right - left, bottom - top)
        if not lines:
            ready.pop(figure)
            return ToolResult(call, "The figure could not be composed. Describe it with fewer parts and call trace again.", error=True)
        self._step(mission, f"Dessine à la souris, {len(lines)} traits")
        held, taken = "", {}
        for n, line in enumerate(lines):
            held = await self._take_colour(mission, space, line.color, palette, held, taken)
            path = [(left + x, top + y) for x, y in line.path]
            before = (await self._until(mission, space.look(fresh=True))).jpeg if n == 0 else b""
            self._drawn_on[mission.mission_id] = (target, space.page().url.split("#")[0].rstrip("/"))
            await self._until(mission, space.drag(path, stride=45.0))
            if n == 0 and not await self._until(mission, self._marked(space, before, path)):
                await self._until(mission, space.drag(path, stride=45.0))
                if await self._until(mission, self._marked(space, before, path)):
                    continue
                return ToolResult(call, "The first stroke left nothing on the surface, so the drawing stopped there. Take a freehand tool, such as a pencil or a brush, then call trace again with the same words.", error=True)
        pot = next((t for t in space.sighting.things if t.role != "drawing" and _FILLS.search(fold(t.title))), None)
        self._traced.setdefault(mission.mission_id, set()).add(figure)
        if pot is not None and parts:
            poured = await self._pour(mission, space, pot.ref, parts, palette, (left, top, right, bottom), held, taken)
            return ToolResult(call, f"Done by your own hand: {len(lines)} strokes traced and {poured} of {len(parts)} parts coloured. {await self._what_is_there(mission, space)}")
        if parts and held:
            self._step(mission, f"Colorie {len(parts)} parties au pinceau")
            bare = (await self._until(mission, space.look(fresh=True))).jpeg
            for part in parts:
                if await asyncio.to_thread(shows, bare, (left + part.at[0], top + part.at[1]), part.color):
                    continue
                held = await self._take_colour(mission, space, part.color, palette, held, taken)
                for line in part.hatch:
                    await self._until(mission, space.drag([(left + x, top + y) for x, y in line.path], stride=120.0, corners=False))
            return ToolResult(call, f"Done by your own hand: {len(lines)} strokes traced and {len(parts)} parts coloured with the brush. {await self._what_is_there(mission, space)}")
        return ToolResult(call, f"Traced: {len(lines)} strokes are on the surface, in the one colour this page has in hand. No palette and no colour code were found on it: if colours were asked, find where the page keeps them.")

    async def _take_tool(self, mission: ComputerMission, space: MissionSpace, wanted: re.Pattern[str]) -> bool:
        for turn in range(2):
            tool = next((t for t in space.sighting.things if t.role not in ("drawing", "field") and wanted.search(fold(t.title).strip())), None)
            spot = await self._until(mission, space.locate_ref(tool.ref)) if tool is not None else None
            if spot is not None and spot.usable:
                await self._until(mission, space.click(spot.x, spot.y))
                await self._until(mission, space.settle())
                await self._until(mission, space.sight())
                return True
            if turn == 0:
                await self._until(mission, space.sight())
        return False

    async def _lay(
        self, mission: ComputerMission, space: MissionSpace, call: ToolCall, target: str, shapes: list[tracing.Shape], place: tuple[float, float, float, float], figure: str
    ) -> ToolResult:
        left, top, right, bottom = place
        wide, high = right - left, bottom - top

        def there(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
            return [(min(max(left + x / 1000 * wide, left + 1), right - 2), min(max(top + y / 1000 * high, top + 1), bottom - 2)) for x, y in points]

        self._step(mission, f"Pose {len(shapes)} formes à la souris")
        self._drawn_on[mission.mission_id] = (target, space.page().url.split("#")[0].rstrip("/"))
        self._traced.setdefault(mission.mission_id, set()).add(figure)
        held, taken, told, missed, painted = "", {}, [], 0, list(shapes)
        for n, shape in enumerate(shapes, 1):
            name = f"{n}. {shape.kind}" + (f" « {shape.text} »" if shape.text else "")
            lines = [there(line) for line in tracing.outline(shape)]
            done, filled = not lines, False
            if lines:
                before = (await self._until(mission, space.look(fresh=True))).jpeg
                if shape.kind in _TOOLS_OF and await self._take_tool(mission, space, _TOOLS_OF[shape.kind]):
                    inside, empty = tracing.fillings(space.sighting.things)
                    boxed = bool(inside) and shape.kind in ("rect", "ellipse")
                    if boxed and shape.fill:
                        paint = tracing.nearest(shape.color or "#ffffff", inside)
                        painted[n - 1] = shape._replace(color=paint)
                        await self._press_ref(mission, space, inside[paint])
                    elif boxed and empty:
                        await self._press_ref(mission, space, empty)
                    filled = boxed and shape.fill
                    line_tone = "#000000" if filled else shape.color or "#000000"
                    held = await self._take_colour(mission, space, line_tone, tracing.swatches(space.sighting.things), held, taken)
                    a, b, c, d = tracing.corners(shape)
                    ends = there([(a, b), (c, d)] if shape.kind in ("rect", "ellipse") else [shape.points[0], shape.points[-1]])
                    await self._until(mission, space.drag(ends))
                    done = await self._until(mission, self._marked(space, before, lines[0], 0.35))
                if not done:
                    await self._take_a_brush(mission, space)
                    held = await self._take_colour(mission, space, shape.color or "#000000", tracing.swatches(space.sighting.things), held, taken)
                    for line in lines:
                        await self._until(mission, space.drag(line, stride=45.0))
                    done = await self._until(mission, self._marked(space, before, lines[0], 0.35))
            if done and shape.fill and not filled and lines and shape.kind in ("rect", "ellipse", "polygon"):
                pools = tracing.pools_of(shape._replace(points=[(x - left, y - top) for x, y in there(shape.points)]), wide, high)
                pot = next((t for t in space.sighting.things if t.role != "drawing" and _FILLS.search(fold(t.title))), None)
                if pot is not None:
                    await self._pour(mission, space, pot.ref, pools, tracing.swatches(space.sighting.things), place, held, taken)
                elif shape.text:
                    painted[n - 1] = shape._replace(fill=False)
                else:
                    await self._take_a_brush(mission, space)
                    held = await self._take_colour(mission, space, shape.color or "#000000", tracing.swatches(space.sighting.things), held, taken)
                    for line in (one for pool in pools for one in pool.hatch):
                        await self._until(mission, space.drag([(left + x, top + y) for x, y in line.path], stride=120.0, corners=False))
            wrote = await self._write_on(mission, space, shape, there) if shape.text else True
            missed += not done or not wrote
            told.append(name + (": done" if done and wrote else ": the shape did not appear" if not done else ": the word was not written, no text opened there"))
        sheet = await self._sheet_picture(space, await self._until(mission, space.look(fresh=True)))
        seen = await asyncio.to_thread(tracing.tones_by_place, sheet)
        facts = await asyncio.to_thread(tracing.measured, sheet, painted)
        self._laid.setdefault(mission.mission_id, []).extend(f"{one} ({fact})" for one, fact in zip(told, facts))
        self._done.setdefault(mission.mission_id, []).append("shapes laid on the sheet by hand, each looked for in the picture afterwards: " + "; ".join(self._laid[mission.mission_id])[:2400])
        self._complete[mission.mission_id] = not missed
        end = "What was asked is there: call finish now." if not missed else "Correct only what is missing."
        return ToolResult(call, f"{'; '.join(told)}.\nMain colours now, by place, top row first, left to right: {seen}.\n{end}")

    async def _press_ref(self, mission: ComputerMission, space: MissionSpace, ref: str) -> bool:
        spot = await self._until(mission, space.locate_ref(ref))
        if spot.usable:
            await self._until(mission, space.click(spot.x, spot.y))
        return bool(spot.usable)

    async def _write_on(self, mission: ComputerMission, space: MissionSpace, shape: tracing.Shape, there: Callable[[list[tuple[float, float]]], list[tuple[float, float]]]) -> bool:
        a, b, c, d = tracing.corners(shape)
        ((x, y),) = there([((a + c) / 2, (b + d) / 2)])

        async def ready() -> bool:
            await self._until(mission, asyncio.sleep(0.2))
            seat = await self._until(mission, space.focused())
            return bool(seat and seat.get("editable"))

        await self._until(mission, space.click(x, y, count=2))
        if not await ready():
            if not await self._take_tool(mission, space, _TOOLS_OF["text"]):
                return False
            await self._until(mission, space.click(x, y))
            if not await ready():
                return False
        await self._until(mission, space.type_text(shape.text))
        await self._until(mission, space.press("Escape"))
        await self._until(mission, space.settle())
        return True

    async def _take_a_brush(self, mission: ComputerMission, space: MissionSpace) -> None:
        for wanted in _FREEHAND:
            brush = next((t for t in space.sighting.things if t.role != "drawing" and wanted.search(fold(t.title))), None)
            spot = await self._until(mission, space.locate_ref(brush.ref)) if brush is not None else None
            if spot is not None and spot.usable:
                await self._until(mission, space.click(spot.x, spot.y))
                await self._until(mission, space.settle())
                await self._until(mission, space.sight())
                return

    async def _take_colour(self, mission: ComputerMission, space: MissionSpace, color: str, palette: dict[str, str], held: str, taken: dict[str, float]) -> str:
        tone = tracing.nearest(color, palette) or color
        if tone == held or color == held:
            return held
        if palette and tracing.apart(color, tone) > FAR_TONE and (mission.mission_id, color) not in self._no_finer:
            if await self._mix(mission, space, color, tone, palette):
                return color
            self._no_finer.add((mission.mission_id, color))
        if palette:
            spot = await self._until(mission, space.locate_ref(palette[tone]))
            if not spot.usable:
                return held
            await self._until(mission, asyncio.sleep(max(0.0, taken.get(tone, 0.0) + NO_DOUBLE_CLICK - time.monotonic())))
            await self._until(mission, space.click(spot.x, spot.y))
            taken[tone] = time.monotonic()
            return tone
        opener = tracing.colour_opener(space.sighting.things)
        field = tracing.colour_field(space.sighting.things)
        if not field and opener:
            spot = await self._until(mission, space.locate_ref(opener))
            if spot.usable:
                await self._until(mission, space.click(spot.x, spot.y))
                await self._until(mission, space.settle())
                await self._until(mission, space.sight())
                field = tracing.colour_field(space.sighting.things)
        spot = await self._until(mission, space.locate_ref(field)) if field else None
        if spot is None or not spot.usable:
            return held
        await self._until(mission, space.click(spot.x, spot.y))
        if not await self._until(mission, space.ready_to_replace()):
            return held
        await self._until(mission, space.type_text(tone))
        await self._until(mission, space.press("Enter"))
        if opener:
            await self._until(mission, space.press("Escape"))
        await self._until(mission, space.settle())
        await self._until(mission, space.sight())
        if opener and tracing.colour_field(space.sighting.things):
            leave = next((t.ref for t in space.sighting.things if _SHUTS.fullmatch(fold(t.title).strip())), "")
            spot = await self._until(mission, space.locate_ref(leave)) if leave else None
            if spot is not None and spot.usable:
                await self._until(mission, space.click(spot.x, spot.y))
                await self._until(mission, space.settle())
                await self._until(mission, space.sight())
        return tone

    async def _holds_something(self, mission: ComputerMission, space: MissionSpace, points: list[tuple[float, float]]) -> bool:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        place = (max(min(xs) - 6, 0.0), max(min(ys) - 6, 0.0), min(max(xs) + 6, VIEW_WIDTH - 1.0), min(max(ys) + 6, VIEW_HEIGHT - 1.0))
        return not await asyncio.to_thread(blank, (await self._until(mission, space.look(fresh=True))).jpeg, place)

    async def _mix(self, mission: ComputerMission, space: MissionSpace, color: str, tone: str, palette: dict[str, str]) -> bool:
        spot = await self._until(mission, space.locate_ref(palette[tone]))
        if not spot.usable:
            return False
        await self._until(mission, asyncio.sleep(NO_DOUBLE_CLICK))
        await self._until(mission, space.click(spot.x, spot.y, count=2))
        await self._until(mission, space.settle())
        await self._until(mission, space.sight())
        more = {shade: ref for shade, ref in tracing.swatches(space.sighting.things).items() if shade not in palette}
        field, found = tracing.colour_field(space.sighting.things), False
        if field:
            place = await self._until(mission, space.locate_ref(field))
            if place.usable:
                await self._until(mission, space.click(place.x, place.y))
                if await self._until(mission, space.ready_to_replace()):
                    await self._until(mission, space.type_text(color))
                    found = True
        elif more and tracing.apart(color, (best := tracing.nearest(color, more))) < 0.6 * tracing.apart(color, tone):
            place = await self._until(mission, space.locate_ref(more[best]))
            if place.usable:
                await self._until(mission, space.click(place.x, place.y))
                found = True
        leave = next((t.ref for t in space.sighting.things if fold(t.title).strip() in (("ok", "apply", "appliquer", "done") if found else ("cancel", "annuler", "close"))), "")
        place = await self._until(mission, space.locate_ref(leave)) if leave else None
        if place is not None and place.usable:
            await self._until(mission, space.click(place.x, place.y))
        elif field or more:
            await self._until(mission, space.press("Enter" if found else "Escape"))
        await self._until(mission, space.settle())
        await self._until(mission, space.sight())
        return found

    async def _what_is_there(self, mission: ComputerMission, space: MissionSpace) -> str:
        wanted = await self._until(mission, self._things_wanted(mission))
        seen = await self._until(mission, self._counted(wanted, await self._sheet_picture(space, await self._until(mission, space.look(fresh=True)))))
        if not seen:
            return "Look at the sheet once: correct what is wrong, or finish if it shows what was asked."
        lacking = [row["thing"] for row in wanted if seen.get(row["thing"], 0) == 0]
        self._emit("counted", mission, "observed", {"seen": seen, "lacking": lacking})
        self._complete[mission.mission_id] = not lacking
        told = ", ".join(f"{row['thing']} {seen.get(row['thing'], 0)} of {row['count']}" for row in wanted)
        if lacking:
            return f"An eye counted on the sheet: {told}. Still absent: {', '.join(lacking)}. Add only what is absent, with trace and within, the place it takes on the sheet."
        return f"An eye counted on the sheet: {told}. What was asked is there: call finish now."

    async def _sheet_picture(self, space: MissionSpace, frame: Frame) -> bytes:
        ref = await self._sheet_on(space)
        place = tuple(int(v) for v in (await space.locate_ref(ref)).free) if ref else (0, 0, VIEW_WIDTH, VIEW_HEIGHT)

        def cut() -> bytes:
            out = io.BytesIO()
            with Image.open(io.BytesIO(frame.jpeg)) as whole:
                whole.convert("RGB").crop(place).save(out, "JPEG", quality=90)
            return out.getvalue()

        return await asyncio.to_thread(cut)

    async def _what_was_laid(self, mission: ComputerMission, sheet: bytes) -> str:
        words = ""
        if self.sight is not None:
            try:
                words = " ".join(str(await self._until(mission, self.sight.describe(sheet, "Copy every word that is written in this picture, and nothing else. Answer none if there is no writing.", "en"))).split())[:300]
            except (ModelError, OSError, ValueError):
                words = ""
        by_place = await asyncio.to_thread(tracing.tones_by_place, sheet)
        told = (
            "Measured by the engine in the picture of the sheet, shape by shape, after they were laid. This is the proof of what is drawn: neither the words of the page nor its list of controls can show it. "
            "Places go from 0 to 1000 on the sheet, left to right and top to bottom, so 0 to 1000 is its whole width or height.\n" + "\n".join(self._laid[mission.mission_id])[:3000]
            + f"\nMain colours by place, top row first, left to right: {by_place}." + (f"\nWords an eye reads on the sheet: {words}" if words else "")
        )
        self._emit("sheet_seen", mission, "observed", {"told": told[-600:], "absent": []})
        return told

    async def _what_is_drawn(self, mission: ComputerMission, space: MissionSpace, frame: Frame) -> str:
        if mission.mission_id not in self._drawn_on:
            return ""
        if not await self._sheet_on(space):
            return ""
        sheet = await self._sheet_picture(space, frame)
        if self._laid.get(mission.mission_id):
            return await self._what_was_laid(mission, sheet)
        try:
            found, usage = await self._until(mission, self.model().structured(prompts.SHEET_SYSTEM, "What is drawn on this sheet?", [sheet], "sheet", prompts.SHEET_SCHEMA))
            mission.usage.add(usage)
            told = json.dumps(found["things"], ensure_ascii=False)[:1800] if self.model().sees else ""
        except (ModelError, KeyError):
            told = ""
        if not told and self.sight is not None:
            question = "This is a sheet to draw on. Name each thing that is drawn on it, with its colour and its place. If the sheet is blank, say that it is blank."
            try:
                told = str(await self._until(mission, self.sight.describe(sheet, question, "en"))).strip()[:1500]
            except (ModelError, OSError, ValueError):
                return ""
        wanted = await self._until(mission, self._things_wanted(mission))
        seen = await self._until(mission, self._counted(wanted, sheet))
        absent = [row["thing"] for row in wanted if seen.get(row["thing"]) == 0]
        if seen:
            told = "; ".join(
                f"{row['thing']}: {seen.get(row['thing'], 'not counted')} seen, {row['count']} asked" + (f", in {row['colour']}" if row.get("colour") else "") for row in wanted
            ) + f"\n{told}"
        told += f"\nColours measured on the sheet, dot by dot, exact: {', '.join(f'{name} {share} %' for name, share in await asyncio.to_thread(tracing.tones_on, sheet))}. White is the paper: a thing asked in white is right when its outline is there and nothing is painted in it. By place, top row first, left to right: {await asyncio.to_thread(tracing.tones_by_place, sheet)}. Check the order and the places asked against this."
        self._emit("sheet_seen", mission, "observed", {"told": told[:600], "absent": absent})
        self._absent[mission.mission_id] = absent
        return prompts.SHEET_RULE + told if told else ""

    async def _pour(self, mission: ComputerMission, space: MissionSpace, pot: str, parts: list[tracing.Part], palette: dict[str, str], place: tuple[float, float, float, float], held: str, taken: dict[str, float]) -> int:
        self._step(mission, f"Colorie {len(parts)} parties")
        tool = await self._until(mission, space.locate_ref(pot))
        if not tool.usable:
            return 0
        await self._until(mission, space.click(tool.x, tool.y))
        poured, whole = 0, max((place[2] - place[0]) * (place[3] - place[1]), 1.0)
        for part in parts:
            tone = tracing.nearest(part.color, palette) or part.color
            before = (await self._until(mission, space.look(fresh=True))).jpeg
            here = (place[0] + part.at[0], place[1] + part.at[1])
            if await asyncio.to_thread(shows, before, here, part.color) or await asyncio.to_thread(shows, before, (place[0] + part.at[0], place[1] + part.at[1]), tone):
                poured += 1
                continue
            if tone != held:
                held = await self._take_colour(mission, space, part.color, palette, held, taken)
                before = (await self._until(mission, space.look(fresh=True))).jpeg
            await self._until(mission, space.click(place[0] + part.at[0], place[1] + part.at[1]))
            await self._until(mission, asyncio.sleep(0.15))
            after = (await self._until(mission, space.look(fresh=True))).jpeg
            spread = await asyncio.to_thread(changed_dots, before, after, place) / whole
            if spread > part.share * 1.4 + 0.02:
                await self._until(mission, space.press("ControlOrMeta+z"))
                self._emit("overflowed", mission, "observed", {"part": tone or part.color, "spread": round(spread, 3), "expected": round(part.share, 3)})
            else:
                poured += 1
        return poured

    @staticmethod
    async def _sheet_on(space: MissionSpace) -> str:
        best = (60_000.0, "")
        for thing in [t for t in space.sighting.things if t.role == "drawing"][:12]:
            spot = await space.locate_ref(thing.ref)
            left, top, right, bottom = spot.shown
            if spot.usable and spot.surface and (right - left) * (bottom - top) > best[0]:
                best = ((right - left) * (bottom - top), thing.ref)
        return best[1]

    async def _marked(self, space: MissionSpace, before: bytes, path: list[tuple[float, float]], least: float = 0.5) -> bool:
        await asyncio.sleep(0.2)
        now = (await space.look(fresh=True)).jpeg
        return await asyncio.to_thread(followed, before, now, path) > least

    def _draw_out(self, sheet: dict[str, Any]) -> bool:
        if self.on_draw is None:
            return False
        self._sheets += 1
        self.on_draw(sheet)
        return True

    def show(self, mission_id: str, wide: Optional[bool] = None) -> None:
        mission = self._get(mission_id)
        if mission_id not in self.mirror.spaces:
            raise ValueError("this page is no longer open")
        self.shown = mission_id
        self.wide = self.wide if wide is None else wide
        self._emit("shown", mission, "system")
        if self.on_view is not None:
            self.on_view(mission)

    async def show_app(self, mission_id: str) -> bool:
        return mission_id not in self.mirror.spaces and bool(self._apps.get(mission_id)) and await self._apps_seen("show")

    def hide(self) -> bool:
        mission = self.missions.get(self.shown or "")
        self.shown = None
        self.wide = False
        if mission is not None:
            self._emit("hidden", mission, "system")
            if mission.mission_id in self._manual:
                self.give_back(mission.mission_id)
        if self.on_view is not None:
            self.on_view(None)
        return mission is not None

    def take_over(self, mission_id: str) -> None:
        mission = self._get(mission_id)
        if mission_id not in self.mirror.spaces:
            raise ValueError("this page is no longer open")
        if mission_id in self._manual:
            return
        self._manual.add(mission_id)
        self.pause(mission_id)
        mission.reason = "the user has the hand"
        self._emit("user_took_over", mission, "system")

    def give_back(self, mission_id: str) -> None:
        mission = self._get(mission_id)
        if mission_id not in self._manual:
            return
        self._manual.discard(mission_id)
        self._emit("user_gave_back", mission, "system")
        if not mission.terminal:
            mission.guidance.append(MANUAL_NOTE)
            mission.guided.set()
            self.resume(mission_id)

    def in_user_hands(self, mission_id: str) -> bool:
        return mission_id in self._manual

    async def user_input(self, mission_id: str, event: dict[str, Any]) -> None:
        if mission_id not in self._manual:
            raise PermissionError("the user does not have the hand")
        space = self.mirror.spaces.get(mission_id)
        if space is None:
            raise ValueError("this page is no longer open")
        kind = str(event.get("kind"))
        x, y = float(event.get("x") or 0), float(event.get("y") or 0)
        if mission_id in self._app_frames and self._open_apps and self.on_hand is not None and not self._get(mission_id).url.startswith("http"):
            return await self._in_their_hands(kind, x, y, event)
        if kind == "click":
            await space.click(x, y, button=str(event.get("button") or "left"), count=int(event.get("count") or 1))
        elif kind == "scroll":
            await space.scroll(float(event.get("dx") or 0), float(event.get("dy") or 0), x, y)
        elif kind == "text":
            await space.type_text(str(event.get("text") or ""))
        elif kind == "key":
            await space.press(str(event.get("key") or ""))
        elif kind == "drag":
            await space.drag([(float(p[0]), float(p[1])) for p in event.get("path") or []])
        else:
            raise ValueError("unknown input")

    async def _in_their_hands(self, kind: str, x: float, y: float, event: dict[str, Any]) -> None:
        assert self.on_hand is not None
        at = {"x": str(x / VIEW_WIDTH * 1000), "y": str(y / VIEW_HEIGHT * 1000)}
        path = [(float(p[0]) / VIEW_WIDTH * 1000, float(p[1]) / VIEW_HEIGHT * 1000) for p in event.get("path") or []]
        orders: dict[str, dict[str, str]] = {
            "click": {"do": "tap", **at, "button": str(event.get("button") or "left"), "count": str(event.get("count") or 1)},
            "scroll": {"do": "scroll", **at, "lines": str(round(float(event.get("dy") or 0) / 20) or 1)},
            "text": {"do": "key", "text": str(event.get("text") or "")},
            "key": {"do": "key", "text": str(event.get("key") or "").lower()},
            "drag": {"do": "drag", "x": str(path[0][0]), "y": str(path[0][1]), "x2": str(path[-1][0]), "y2": str(path[-1][1])} if path else {},
        }
        if not orders.get(kind):
            raise ValueError("unknown input")
        told = await self.on_hand({**orders[kind], "app": self._open_apps[-1]})
        if not told.get("ok"):
            raise ValueError(str(told.get("why")))

    def open_for_user(self, url: str) -> ComputerMission:
        mission = ComputerMission(instruction=f"Ouvrir {url} pour moi", source="user")
        mission.brief = Brief(title=host_of(url) or url, instruction=mission.instruction, start_url=url)
        self.missions[mission.mission_id] = mission
        self._emit("mission_created", mission, "requested", {"url": url})
        self._spawn(mission, self._hosted(mission))
        return mission

    async def _hosted(self, mission: ComputerMission) -> None:
        self._move(mission, MissionState.WAITING_RESOURCE)
        self._move(mission, MissionState.OBSERVING)
        space = await self._open_space(mission)
        await self._see(mission, space)
        self._move(mission, MissionState.READY)
        self._move(mission, MissionState.RUNNING)
        self.show(mission.mission_id)
        self.take_over(mission.mission_id)
        await self._until(mission, mission.guided.wait())
        mission.guidance.clear()
        mission.guided.clear()
        await self._see(mission, space, fresh=True)
        self._move(mission, MissionState.VERIFYING)
        self._reply(mission, f"Merci. La session de {host_of(mission.url)} reste dans le miroir.")
        await self._keep_view(mission)

    @staticmethod
    def _invented(data: dict[str, Any], told: str) -> list[str]:
        reply = str(data["reply"]).strip()
        if data["intent"] != "answer":
            return []
        if claims_undone_work(reply, told.rsplit("<user_says>", 1)[-1]):
            return ["work that was not done"]
        reply = " ".join(part for part in re.split(r"(?<=[.!?])\s+", reply) if not part.endswith("?"))
        loose = unfounded(reply, told)
        return [] if _SUM.search(told.rsplit("<user_says>", 1)[-1]) and all(x.isdigit() for x in loose) else loose

    @staticmethod
    def _first_address(url: str, *texts: str) -> str:
        return url if url and not refuses_robots(url) else known_place(*texts)

    def _talk(self, mission: ComputerMission) -> str:
        recent = [row for row in self.dialogue if time.monotonic() - row[0] < TALK_SECONDS]
        for index in range(len(recent) - 1, -1, -1):
            if recent[index][1:] == ("person", mission.instruction):
                del recent[index]
                break
        return "\n".join(f"{who}: {text[:300]}" for _, who, text in recent if who != "you" or not refuses(text)) or "(nothing yet)"

    def _said(self, who: str, text: str) -> None:
        self.dialogue.append((time.monotonic(), who, text))

    def _targets(self, ids: list[Any], exclude: ComputerMission) -> list[ComputerMission]:
        live = [m for m in self.active() if m is not exclude]
        chosen = [m for m in live if m.mission_id in ids]
        return chosen or ([] if ids else live)

    async def _plan(self, mission: ComputerMission, rows: list[dict[str, Any]]) -> None:
        rows = one_result_one_mission(one_object_one_mission(rows, mission.instruction), mission.instruction)
        proven = " ".join(other.answer for other in self.missions.values() if other is not mission and other.verdict.get("verdict") == "achieved")
        known_figures = f"{mission.instruction} {proven} " + " ".join(line for line in self._talk(mission).splitlines() if line.startswith("person:"))
        group = [mission]
        for _ in rows[1:]:
            extra = ComputerMission(instruction=mission.instruction, source=mission.source)
            self.missions[extra.mission_id] = extra
            group.append(extra)
        for index, (item, row) in enumerate(zip(group, rows)):
            item.group_id = mission.mission_id
            spoken, written = tongue(mission.instruction), tongue(str(row["instruction"]))
            if spoken and written and spoken != written and len(rows) == 1:
                row = {**row, "instruction": mission.instruction, "title": mission.instruction[:60], "success_criteria": []}
            if on_this_mac(mission.instruction, str(row["start_url"])) or apps_named_in(mission.instruction) and not re.search(r"https?://|\bwww\.", mission.instruction):
                row = {**row, "start_url": "", "instruction": mission.instruction if len(rows) == 1 else row["instruction"]}
            item.brief = Brief(
                title=str(row["title"])[:120],
                instruction=sober(str(row["instruction"]), known_figures),
                success_criteria=[goal for x in row["success_criteria"] if (goal := sober(str(x), known_figures))],
                constraints=[str(x) for x in row["constraints"]],
                forbidden=list(dict.fromkeys([*really_forbidden(mission.instruction, [str(x) for x in row["forbidden"] if x in CATEGORIES]), *only_ready(mission.instruction)])),
                resource=str(row["resource"]).strip().lower(),
                start_url="" if "http" not in mission.instruction and (apps_named_in(mission.instruction) or re.search(r"(^|\s)[~/][^\s]*/", mission.instruction)) else self._first_address(str(row["start_url"]).strip(), str(row["instruction"]), mission.instruction),
                visible=bool(row["visible"]) and bool(_WATCHES.search(fold(mission.instruction))),
                where=where_asked(str(row.get("where") or "mirror"), mission.instruction),
            )
            item.depends_on = [
                group[d].mission_id for d in row["depends_on"] if isinstance(d, int) and 0 <= d < index
            ]
            self._emit("mission_planned", item, "decided", item.brief.to_dict())
        for item in group[1:]:
            self._spawn(item, self._run(item))
        await self._run(mission)

    async def _until(self, mission: ComputerMission, work: Awaitable[T]) -> T:
        task = asyncio.ensure_future(work)
        stop = asyncio.ensure_future(mission.stopping.wait())
        try:
            await asyncio.wait({task, stop}, return_when=asyncio.FIRST_COMPLETED)
            if task.done():
                return task.result()
            raise MissionStopped()
        finally:
            stop.cancel()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def _control_point(self, mission: ComputerMission) -> None:
        if mission.stopping.is_set():
            raise MissionStopped()
        if not mission.running.is_set():
            await self._until(mission, mission.running.wait())

    async def _show_result(self, mission: ComputerMission) -> None:
        later = mission.mission_id in self._show_after
        self._show_after.discard(mission.mission_id)
        if mission.brief is None or mission.brief.where != "show" or self._on_show.get(mission.mission_id):
            return
        if await self._bring_to_them(mission) or self._apps.get(mission.mission_id) and not later and mission.mission_id not in self._show_after:
            return
        self._show_after.discard(mission.mission_id)
        read = self._file_shown.pop(mission.mission_id, None)
        made = [path for path in self._touched.get(mission.mission_id, []) if path.is_file()] or ([read] if read is not None and read.is_file() else [])
        if mission.source == "trial":
            self._emit("would_show", mission, "system", {"what": str(made[-1]) if made else mission.url})
        elif made and self.on_open is not None:
            self.on_open(made[-1])
        elif mission.url.startswith(("http://", "https://")):
            plays = _IN_MOTION.search(fold(f"{mission.instruction} {host_of(mission.url)}")) or _AT_THEIR_BROWSER.search(fold(mission.instruction))
            if not plays and mission.mission_id in self.mirror.spaces and self.on_view is not None:
                self.show(mission.mission_id, wide=False)
            elif self.on_open_page is not None:
                await asyncio.to_thread(self.on_open_page, mission.url)

    async def _bring_to_them(self, mission: ComputerMission) -> bool:
        name = self._for_their_eyes.pop(mission.mission_id, "")
        if not name or self.on_hand is None:
            return False
        if mission.source == "trial" and not self.trials_come_to_the_screen:
            self._emit("would_show", mission, "system", {"what": name})
            return True
        told = await self.on_hand({"do": "show", "app": name})
        self._note_window(mission, name, "show", str(told.get("why") or f"on their screen {told.get('where') or ''}"), [])
        if told.get("ok"):
            self._on_show.setdefault(mission.mission_id, set()).add(name)
        elif told.get("later"):
            self._show_after.add(mission.mission_id)
        return bool(told.get("ok"))

    async def _open_the_place(self, mission: ComputerMission) -> bool:
        name, folder, theirs = place_asked(mission.instruction)
        place = self.files.doorway(name, folder) if name else None
        if place is None or not place.is_dir():
            return False
        called = "La Corbeille" if place.name == ".Trash" else f"Le dossier « {place.name} »"
        mirrored = not theirs and self.on_hand is not None and self.hand_ready()
        if mission.source == "trial" and theirs and not self.trials_come_to_the_screen:
            self._emit("would_show", mission, "system", {"what": str(place)})
        for state in (MissionState.WAITING_RESOURCE, MissionState.OBSERVING, MissionState.PLANNING, MissionState.READY, MissionState.RUNNING):
            self._move(mission, state)
        lines: list[str] = []
        if mirrored and self.on_hand is not None:
            self._step(mission, f"Ouvre « {'Corbeille' if place.name == '.Trash' else place.name} » dans mon miroir")
            told = await self.on_hand({"do": "folder", "text": str(place)})
            lines = [str(line) for line in told.get("lines", [])]
            mirrored = bool(told.get("ok"))
            if not mirrored:
                self._emit("action_failed", mission, "failed", {"action": "folder", "error": str(told.get("why") or "")[:200]})
        if not mirrored and not theirs and self.on_hand is not None and self.hand_ready():
            mission.answer = f"Je n'ai pas pu ouvrir {'la Corbeille' if place.name == '.Trash' else f'le dossier « {place.name} »'} dans mon miroir. Dis « montre-moi » et je l'ouvre sur ton écran."
            mission.reason = mission.answer
            self._said("you", mission.answer)
            self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
            return True
        if not mirrored and (mission.source != "trial" or self.trials_come_to_the_screen):
            self._step(mission, f"Ouvre « {'Corbeille' if place.name == '.Trash' else place.name} » sur ton écran")
            told = await self.on_hand({"do": "folder", "text": str(place), "share": True}) if self.on_hand is not None and self.hand_ready() else {}
            if not told.get("ok") and self.on_open is not None:
                self.on_open(place)
        self._move(mission, MissionState.VERIFYING)
        mission.answer = f"{called} est {'ouverte' if place.name == '.Trash' else 'ouvert'} {'dans mon miroir' if mirrored else 'sur ton écran'}."
        self._said("you", mission.answer)
        self._move(mission, MissionState.SUCCEEDED, "confirmed", {"place": str(place), "where": "mirror" if mirrored else "screen", "lines": len(lines)})
        return True

    async def _show_the_work(self, mission: ComputerMission) -> bool:
        said = fold(mission.instruction)
        work = self._work_asked(mission) if mission.brief is not None and mission.brief.where == "show" else None
        if work is None or _REWORKS_IT.search(said):
            return False
        place, app = Path(work["path"]), str(work["app"])
        if app and (self.on_hand is None or not self.hand_ready()):
            return False
        for state in (MissionState.WAITING_RESOURCE, MissionState.OBSERVING, MissionState.PLANNING, MissionState.READY, MissionState.RUNNING):
            self._move(mission, state)
        self._step(mission, f"Ouvre « {place.name} » sur ton écran")
        if mission.source == "trial" and not self.trials_come_to_the_screen:
            self._emit("would_show", mission, "system", {"what": str(place)})
        elif app and self.on_hand is not None:
            told = await self._until(mission, self.on_hand({"do": "open", "app": app, "text": str(place)}))
            told = await self._until(mission, self.on_hand({"do": "show", "app": app})) if told.get("ok") else told
            self._note_window(mission, app, "show", str(told.get("why") or f"on their screen {told.get('where') or ''}"), [])
            if not told.get("ok"):
                mission.reason = str(told.get("why") or "")[:200]
                mission.answer = f"Je n'ai pas pu poser « {place.name} » sur ton écran."
                self._said("you", mission.answer)
                self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
                return True
            self._on_show.setdefault(mission.mission_id, set()).add(app)
        elif self.on_open is not None:
            self.on_open(place)
        mission.answer = in_tongue(f"« {place.name} » est sur ton écran.", tongue(mission.instruction) or "fr")
        if _EXPLAINS.search(said):
            held = "\n".join(work["held"])
            heard = tongue(mission.instruction) or "fr"
            told_work = f"<language>{ {'en': 'English', 'fr': 'French', 'es': 'Spanish', 'pt': 'Portuguese'}.get(heard, 'French') }</language>\n<person_said>{mission.instruction}</person_said>\n<work name={json.dumps(place.name, ensure_ascii=False)} made_for={json.dumps(work['said'], ensure_ascii=False)}>\n{held[:5000]}\n</work>"
            for _ in range(2):
                spoken, usage = await self._until(mission, self.model().structured(prompts.EXPLAIN_WORK, told_work, [], "explain", prompts.EXPLAIN_SCHEMA))
                mission.usage.add(usage)
                words = plain_sentences(str(spoken.get("say") or ""))
                if words and not unfounded(words, f"{told_work}") and tongue(words) in (heard, None) and not (money_in(words) - money_in(f"{mission.instruction} {work['said']} {held}")):
                    mission.answer = words
                    break
        self._said("you", mission.answer)
        self._move(mission, MissionState.VERIFYING)
        self._move(mission, MissionState.SUCCEEDED, "confirmed", {"work": str(place), "app": app})
        return True

    async def _open_at_theirs(self, mission: ComputerMission) -> bool:
        brief = mission.brief
        if brief is None or brief.where != "open" or mission.source == "trial" and not self.trials_come_to_the_screen or self.on_open_page is None or not brief.start_url.startswith(("http://", "https://")):
            return False
        site = host_of(brief.start_url).removeprefix("www.")
        for state in (MissionState.WAITING_RESOURCE, MissionState.OBSERVING, MissionState.PLANNING, MissionState.READY, MissionState.RUNNING):
            self._move(mission, state)
        self._step(mission, f"Ouvre {site} dans ton navigateur")
        opened = await asyncio.to_thread(self.on_open_page, brief.start_url)
        self._move(mission, MissionState.VERIFYING)
        mission.answer = f"{site} s'ouvre dans ton navigateur." if opened else f"Ton navigateur n'a pas voulu ouvrir {site}."
        if not opened:
            mission.reason = mission.answer
        self._move(mission, MissionState.SUCCEEDED if opened else MissionState.FAILED, "confirmed" if opened else "failed", {"url": brief.start_url})
        return True

    async def _run(self, mission: ComputerMission) -> None:
        if await self._open_at_theirs(mission) or await self._show_the_work(mission):
            return
        if self.model().small and (mission.brief is None or not mission.brief.start_url.startswith("http") or _ANY_FILE.search(mission.instruction)):
            mission.answer = in_tongue(NEEDS_A_KEY, tongue(mission.instruction) or "fr")
            mission.reason = "no model key"
            self._said("you", mission.answer)
            self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
            return
        self._move(mission, MissionState.WAITING_RESOURCE)
        upstream: list[ComputerMission] = []
        for other_id in mission.depends_on:
            other = self.missions[other_id]
            await self._until(mission, other.finished.wait())
            if other.state is not MissionState.SUCCEEDED:
                mission.reason = f"depends on « {other.title} », which ended as {other.state.value}"
                self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
                return
            upstream.append(other)
        await self._until(mission, self._slots.acquire())
        lease: Optional[HandleLease] = None
        try:
            if mission.brief and mission.brief.resource:
                lease = await self._until(mission, self._lease(mission, mission.brief.resource))
            await self._control_point(mission)
            if self.on_hand is not None and apps_named_in(mission.instruction):
                for _ in range(self.hand_patience):
                    if self.hand_ready():
                        break
                    await self._until(mission, asyncio.sleep(0.5))
            await self._work(mission, upstream)
        finally:
            if lease is not None:
                await self._arbiter.release(lease)
            self._slots.release()
            try:
                await self._leave_apps(mission)
            finally:
                if mission.state is not MissionState.PAUSED:
                    self._give_turns_back(mission)
            await self._keep_view(mission)

    async def _lease(self, mission: ComputerMission, resource: str) -> HandleLease:
        return await self._arbiter.acquire(
            mission.mission_id,
            "mirror",
            {resource: "write"},
            TargetBinding("mirror", resource, "", resource, app_id="mirror"),
            {Permission.READ, Permission.WRITE},
            lease_sec=self.limits.max_seconds * 4,
            timeout_sec=self.limits.max_seconds * 4,
        )

    def _on_my_desk(self, mission: ComputerMission, path: Path) -> Path:
        if not any(path.is_relative_to(self.files.home / guarded) for guarded in ("Desktop", "Documents", "Downloads", "Library/Mobile Documents")):
            return path
        desk = self.home / "desk" / mission.mission_id
        desk.mkdir(parents=True, exist_ok=True)
        desk.chmod(0o700)
        copy = desk / path.name
        lent = self._lent.setdefault(mission.mission_id, {})
        if copy not in lent:
            shutil.copy2(path, copy)
            lent[copy] = (path, hashlib.sha256(copy.read_bytes()).hexdigest())
        return copy

    def _through_my_desk(self, mission: ComputerMission, path: Path) -> Path:
        if not any(path.is_relative_to(self.files.home / guarded) for guarded in ("Desktop", "Documents", "Downloads", "Library/Mobile Documents")):
            return path
        desk = self.home / "desk" / mission.mission_id
        desk.mkdir(parents=True, exist_ok=True)
        desk.chmod(0o700)
        return desk / path.name

    def _deliver(self, mission: ComputerMission, made: Path, path: Path) -> Path:
        if made.parent != self.home / "desk" / mission.mission_id or not made.is_file():
            return made
        final = path if path.suffix.lower() == made.suffix.lower() else path.with_name(f"{path.name if not path.suffix else path.stem}{made.suffix}")
        if final.exists() and not self.files.is_mine(final):
            final = self.files.free(final)
        final.parent.mkdir(parents=True, exist_ok=True)
        if not final.exists():
            self.files.mine.add(str(final))
        self._lent.setdefault(mission.mission_id, {})[made] = (final, "")
        self._back_home(mission)
        return final

    def _back_home(self, mission: ComputerMission) -> None:
        for copy, (path, was) in list(self._lent.get(mission.mission_id, {}).items()):
            if not copy.is_file() or (now := hashlib.sha256(copy.read_bytes()).hexdigest()) == was:
                continue
            self.files.put_back(copy, path)
            self._lent[mission.mission_id][copy] = (path, now)
            self._touched.setdefault(mission.mission_id, []).append(path)
            self._done.setdefault(mission.mission_id, []).append(f"changed {self.files.show(path)} in its application, checked on the disk")

    async def _leave_apps(self, mission: ComputerMission) -> None:
        if self.on_hand is None or mission.state is MissionState.PAUSED:
            if mission.state is not MissionState.PAUSED:
                self._give_turns_back(mission)
            return
        written = self._app_written.get(mission.mission_id, set())
        shown = self._on_show.pop(mission.mission_id, set())
        self._for_their_eyes.pop(mission.mission_id, None)
        stays = mission.source != "trial" and mission.state is MissionState.SUCCEEDED and (_LEFT_OPEN.search(fold(mission.instruction)) or _OPENS.search(fold(mission.instruction)) or _SHOWS.search(fold(mission.instruction)))
        for name in [n for n in self._apps.get(mission.mission_id, {}) if n in self._open_apps and n not in shown and not (stays and (n in written or _OPENS.search(fold(mission.instruction))))]:
            if name in written and name in self._app_unsaved.get(mission.mission_id, set()):
                await self._keep(mission, name)
            await self.on_hand({"do": "quit", "app": name})
            self._open_apps.remove(name)
        self._give_turns_back(mission)
        await asyncio.to_thread(self._back_home, mission)

    async def _keep_view(self, mission: ComputerMission) -> None:
        if mission.state is MissionState.PAUSED:
            return
        if mission.mission_id in self.mirror.spaces and mission.mission_id not in self._views:
            self._views.append(mission.mission_id)
            self._view_since[mission.mission_id] = time.monotonic()
        spare = [i for i in self._views if i != self.shown and i not in self._manual]
        for mission_id in spare[: max(0, len(self._views) - self.limits.kept_views)]:
            self._views.remove(mission_id)
            await self.mirror.release(mission_id)

    def _briefing(self, mission: ComputerMission, upstream: list[ComputerMission]) -> str:
        brief = mission.brief or Brief(mission.instruction[:90], mission.instruction)
        lines = [f"<task>{brief.instruction}</task>"]
        if mission.instruction != brief.instruction:
            lines.append(
                f"<person_said>{mission.instruction}</person_said> Their own words decide the names, the amounts and the language of what you write. "
                "If they asked for several things, do only the task above."
            )
        if brief.success_criteria:
            lines.append("<must_be_true_at_the_end>\n- " + "\n- ".join(brief.success_criteria) + "\n</must_be_true_at_the_end>")
        if brief.constraints:
            lines.append("<constraints>\n- " + "\n- ".join(brief.constraints) + "\n</constraints>")
        for other in upstream:
            lines.append(f"<result_of_earlier_mission title={json.dumps(other.title, ensure_ascii=False)}>{other.answer}</result_of_earlier_mission>")
        if mission.restarted and mission.steps:
            done = "\n- ".join(s.label for s in mission.steps[-25:])
            sent = [s.label for s in mission.steps if s.consequential]
            lines.append(f"<already_done>\n- {done}\n</already_done>")
            lines.append(
                "This mission was interrupted. Look at the real state first."
                + (f" Already dispatched, never repeat without proof that it failed: {'; '.join(sent)}." if sent else "")
            )
        found = self._named_files(mission.instruction)
        absent = self._missing.setdefault(mission.mission_id, missing_sources(mission.instruction, {p.name.lower() for p in found}))
        if absent:
            lines.append(
                f"The person speaks of {', '.join(absent)} as something that already exists, and nothing of that name is on this Mac. Look for it once with files, action find, with other spellings. "
                "If it is not there, finish as blocked and say so. Never make a file of that name yourself."
            )
        pages = [self.files.show(path) for path in found if self._is_to_be_used(mission, path)]
        if pages:
            lines.append(f"A page of this Mac to use as a person would: open it first with open_url: {', '.join(pages)}.")
        named = [self.files.show(path) for path in found if not self._is_to_be_used(mission, path)]
        if named:
            self._looked.add(mission.mission_id)
            lines.append(f"Files named in the task, found on this Mac: {', '.join(named)}. Read them first with read_file, all in one turn, then act.")
        elif _NAMED_PLACE.search(fold(mission.instruction)) and not _ON_WEB.search(fold(mission.instruction)):
            lines.append("The folder or file named in the task is on this Mac: start with files, action find, and its name.")
        folders = [path for path in paths_in(mission.instruction, self.files.home) if path.is_dir()]
        if folders:
            lines.append("Folders named in the task, they exist: " + ", ".join(f"«{path}»" for path in folders) + ". Give these paths exactly, spaces included; what is to be made there goes there.")
        if _SORTS.search(fold(mission.instruction)):
            lines.append(
                "To sort a folder by type, one single call does everything: files, action gather, path of the folder, kind all, without to. "
                "It makes the folders itself. Then finish. Do not list, make folders or move files one by one."
            )
        if ABOUT_THE_MAC.search(fold(mission.instruction)) and self.on_hand is not None and self.hand_ready():
            lines.append("This is about the Mac itself: call mac_system at once with the action that does it; it asks the person when it must, and its answer is the proof. Do not read or unpack an installer yourself, and do not look for another tool.")
        if _DUEL.search(fold(mission.instruction)) and not reworks(mission.instruction):
            lines.append("This is a game between two sides: open the page, then call reflex at once with the goal. The rules are written and checked, and the best move is searched many moves ahead, for a whole game or for a problem such as a mate. Do not look at the board and do not move by hand.")
        elif _PLAYS.search(fold(mission.instruction)):
            lines.append("If this is a game to play on a page: open the page, then call reflex at once with the goal. It reads the board and plays by itself; do not look at it, do not press the keys by hand.")
        before = self.roads.told(brief.instruction)
        if before:
            lines.append(before)
        lines.append(f"Local date and time: {time.strftime('%A %d %B %Y, %H:%M')}.")
        if tongue(mission.instruction) in SPOKEN_AS:
            lines.append(f"The person speaks {SPOKEN_AS[tongue(mission.instruction)]} here: write in that language everything you write, documents, messages and your final answer included, unless they ask for another one.")
        return "\n".join(lines)

    def _named_files(self, said: str) -> list[Path]:
        found: list[Path] = [path for path in paths_in(said, self.files.home) if path.is_file()]
        for name in dict.fromkeys(n for n in _ANY_FILE.findall(said) if n.lower() not in {p.name.lower() for p in found}):
            try:
                found += [p for p in self.files.find(name) if p.name.lower() == name.lower()][:2]
            except FileTrouble:
                continue
        return found[:8]

    async def _open_space(self, mission: ComputerMission) -> MissionSpace:
        existed = mission.mission_id in self.mirror.spaces
        target = mission.url or (mission.brief.start_url if mission.brief else "")
        if not mission.url and set(places_in(target)) - set(places_in(mission.instruction)):
            target = "/".join(target.split("/")[:3]) + "/"
        space = await self._until(mission, self.mirror.space(mission.mission_id, target))
        if mission.mission_id in self._views:
            self._views.remove(mission.mission_id)
        space.on_frame = lambda _, frame: self._framed(mission, frame)
        if not existed:
            if target and target != "about:blank":
                try:
                    await self._until(mission, space.goto(target))
                except SpaceError as exc:
                    space.notices.append(f"could not open {target}: {exc}")
            if mission.brief and mission.brief.visible:
                self.show(mission.mission_id)
        return space

    def _framed(self, mission: ComputerMission, frame: Frame) -> None:
        if self.on_frame is not None:
            self.on_frame(mission, frame)

    async def _see(self, mission: ComputerMission, space: MissionSpace, fresh: bool = False) -> Frame:
        started = time.monotonic()
        await self._until(mission, space.settle())
        if fresh:
            frame = await self._until(mission, space.look(fresh=True))
        else:
            frame, _ = await self._until(mission, space.sight())
        mission.url, mission.page_title = await space.where()
        frame = await self._app_view(mission, frame)
        mission.timings["see_ms"] += (time.monotonic() - started) * 1000.0
        return frame

    async def _app_view(self, mission: ComputerMission, frame: Frame) -> Frame:
        known, name = self._apps.get(mission.mission_id, {}), self._open_apps[-1] if self._open_apps else ""
        if not self.hand_points() or self.on_hand is None or (mission.mission_id, name) in self._veils or (mission.mission_id, name) in self._unseen or name not in known or mission.url.startswith("http") or time.monotonic() < self._blind_until:
            return frame
        told = await self._until(mission, self.on_hand({"do": "look", "app": name}))
        if not told.get("ok") or not told.get("image"):
            if told.get("why") == "screen":
                self._blind_until = time.monotonic() + EYES_AGAIN
                await self._ask_for_eyes(mission)
            self._note_window(mission, name, "look", f"failed: {told.get('why')}", [])
            return frame
        jpeg = base64.b64decode(str(told["image"]))
        if not told.get("fits"):
            jpeg = await asyncio.to_thread(without_margin, jpeg)
        self._save(mission, f"window-{len(mission.steps):03d}.jpg", jpeg)
        seen = Frame(frame.seq, jpeg, time.monotonic(), hashlib.sha256(jpeg).hexdigest())
        at = self._app_at.get(mission.mission_id)
        self._app_frames[mission.mission_id] = replace(seen, jpeg=await asyncio.to_thread(with_cursor, jpeg, at)) if at else seen
        if self.on_frame is not None:
            self.on_frame(mission, self._app_frames[mission.mission_id])
        return seen

    async def _ask_for_eyes(self, mission: ComputerMission) -> None:
        if self._eyes_asked or self.on_hand is None:
            return
        self._eyes_asked = True
        self._emit("right_missing", mission, "system", {"right": "eyes", "say": MY_EYES})

    def _guard_privacy(self, mission: ComputerMission) -> None:
        if self.model().public_only and is_private(mission.url):
            raise ModelError("private", f"this trial model may not receive personal data from {host_of(mission.url)}")

    async def _think(self, mission: ComputerMission, work: Awaitable[Turn]) -> Turn:
        started = time.monotonic()
        self._doing(mission, "thinking")
        try:
            turn = await self._until(mission, work)
        except ModelError as exc:
            if exc.kind in _WAITING_FOR_USER:
                raise MissionSuspended(f"model_{exc.kind}: {exc}") from exc
            raise
        mission.timings["model_ms"] += (time.monotonic() - started) * 1000.0
        mission.usage.add(turn.usage)
        mission.turns += 1
        self._emit(
            "model_decided",
            mission,
            "decided",
            {"calls": [c.name for c in turn.calls], "asked": [json.dumps(c.args, ensure_ascii=False)[:200] for c in turn.calls], "note": turn.text[:300], "turn": mission.turns},
        )
        return turn

    async def _work(self, mission: ComputerMission, upstream: list[ComputerMission]) -> None:
        self._move(mission, MissionState.OBSERVING)
        ahead = self._ahead.pop(mission.mission_id, None)
        begun = await self._until(mission, ahead) if ahead is not None else None
        if begun is not None and not upstream:
            space, talk, turn, frame = begun
            self._emit("observed", mission, "observed", {"url": mission.url, "frame": frame.digest})
            self._move(mission, MissionState.PLANNING)
        else:
            space = await self._open_space(mission)
            frame = await self._see(mission, space)
            self._emit("observed", mission, "observed", {"url": mission.url, "frame": frame.digest})
            if self.model().public_only and is_messenger(mission.url) and only_writes(mission.instruction):
                await self._behind_a_veil(mission, space)
                return
            self._guard_privacy(mission)
            self._move(mission, MissionState.PLANNING)
            talk = self._new_talk(mission)
            await self._tell(mission, space, talk)
            given = await self._read_ahead(mission, space)
            turn = await self._think(mission, talk.open(self._briefing(mission, upstream) + given, frame.jpeg))
        self._move(mission, MissionState.READY)
        self._move(mission, MissionState.RUNNING)
        await self._go(mission, space, talk, turn)

    async def _behind_a_veil(self, mission: ComputerMission, space: MissionSpace) -> None:
        for state in (MissionState.PLANNING, MissionState.READY, MissionState.RUNNING):
            self._move(mission, state)
        home, veil = host_of(mission.url), PageVeil(mission.instruction)
        if not await self._messenger_open(mission, space):
            mission.answer = "La messagerie n'est pas encore reliée à SSME, donc je n'ai rien écrit. Redemande-le-moi quand tu veux la relier."
            mission.reason = "the messenger is not signed in"
            self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
            return
        done: list[str] = []
        prepared_only = self.prepare_only or bool(mission.brief and "send" in mission.brief.forbidden)
        sent = pushed = 0
        for _ in range(VEILED_STEPS):
            await self._control_point(mission)
            for word in mission.guidance:
                veil.hears(word)
                done.append(f"the person says: {word}")
            mission.guidance.clear()
            mission.guided.clear()
            await self._see(mission, space)
            if host_of(mission.url) != home:
                break
            step = await self._veiled_step(mission, space, veil, done, prepared_only)
            action, ref, text = str(step["action"]), str(step["ref"]).strip(), str(step["text"]).strip()
            if action == "finish":
                if step["status"] != "done":
                    mission.answer = mission.reason = plain_sentences(text) or "blocked"
                    self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
                    return
                ready = prepared_only and veil.message and bare(veil.message) in bare(await space.drafts())
                if sent or ready:
                    await self._veiled_end(mission, space, veil, bool(sent))
                    return
                pushed += 1
                if pushed > 2:
                    break
                done.append("finish refused by the engine: nothing was sent yet and no message is ready")
                continue
            if action == "ask":
                done.append(f"you asked « {text} » and the person answered: {(answer := await self._question(mission, text))}")
                veil.hears(answer)
                continue
            if action == "wait":
                if done[-6:] == ["waited"] * 6:
                    break
                await self._until(mission, asyncio.sleep(1.5))
                done.append("waited")
                continue
            told, went = await self._veiled_act(mission, space, veil, action, ref, text)
            sent += went
            done.append(f"{action} {ref or text}: {told}")
        mission.reason = mission.reason or "the message was not written before the limit of steps"
        mission.answer = "Je n'ai pas réussi à écrire ce message : rien n'est parti. Tu veux que je réessaie ?" if not sent else "Le message est parti, mais je n'ai pas pu finir le reste."
        self._move(mission, MissionState.UNCERTAIN if sent else MissionState.FAILED, "uncertain" if sent else "failed", {"reason": mission.reason})

    async def _veiled_step(self, mission: ComputerMission, space: MissionSpace, veil: PageVeil, done: list[str], prepared_only: bool) -> dict[str, Any]:
        lines = veil.over(space.sighting.things)
        self._emit("observed", mission, "observed", {"url": host_of(mission.url), "shown": lines[:40]})
        told = (
            f"<request>{mission.instruction}</request>\n"
            + ("<limit>The person wants the message prepared and not sent.</limit>\n" if prepared_only else "")
            + "<done_so_far>\n" + ("\n".join(done[-14:]) or "nothing yet") + "\n</done_so_far>\n<controls_now>\n" + "\n".join(lines) + "\n</controls_now>"
        )
        started = time.monotonic()
        self._doing(mission, "thinking")
        try:
            step, usage = await self._until(mission, self.model().structured(prompts.VEILED_SYSTEM, told, [], "veiled_step", prompts.VEILED_SCHEMA))
        except ModelError as exc:
            if exc.kind in _WAITING_FOR_USER:
                raise MissionSuspended(f"model_{exc.kind}: {exc}") from exc
            raise
        mission.timings["model_ms"] += (time.monotonic() - started) * 1000.0
        mission.usage.add(usage)
        mission.turns += 1
        self._emit("model_decided", mission, "decided", {"calls": [step["action"]], "note": "", "turn": mission.turns})
        return step

    async def _veiled_act(self, mission: ComputerMission, space: MissionSpace, veil: PageVeil, action: str, ref: str, text: str) -> tuple[str, int]:
        if action == "key":
            key = to_playwright_key(text)
            if key not in ("Enter", "Escape", "Tab", "ArrowDown", "ArrowUp"):
                return "this key is not used here", 0
            focus = await space.focused()
            if key == "Enter" and focus and focus.get("editable") and not focus.get("search") and not _SEARCHES.search(fold(str(focus.get("name", "")))):
                return await self._veiled_send(mission, space, veil, lambda: space.press("Enter"))
            self._step(mission, f"Appuie sur {key}")
            await space.press(key)
            return "done", 0
        thing = next((t for t in space.sighting.things if t.ref == ref), None)
        if thing is None or not veil.shows(thing):
            return "there is no such ref in the list", 0
        aim = await space.locate_ref(ref)
        if not aim.usable:
            return "it moved or is gone, read the new list", 0
        element = await space.element_at(aim.x, aim.y)
        name = veil.name(thing.title) or "un champ"
        if action == "press":
            gate = check_press(element) if thing.role not in (*ROW_ROLES, *FIELD_ROLES) else None
            if isinstance(gate, Gate) and gate.category == "send":
                return await self._veiled_send(mission, space, veil, lambda: space.click(aim.x, aim.y))
            if gate is not None:
                return "refused by the engine: only writing and sending a message is possible here", 0
            self._step(mission, f"Clique sur « {name[:70]} »")
            await space.click(aim.x, aim.y)
            return "done", 0
        if thing.role not in FIELD_ROLES or not text:
            return "this is not a field, or the text is empty", 0
        if element is not None and element.get("password"):
            return "refused by the engine: passwords belong to the person", 0
        held = veil.value(thing.state)
        if held == " = (private)":
            return "refused by the engine: this field already holds something the person wrote, and it is left as it is", 0
        await space.click(aim.x, aim.y)
        if held not in ("", " = empty"):
            await space.ready_to_replace()
        said = " ".join(text.split())
        veil.wrote(said, message=not _SEARCHES.search(fold(thing.title)))
        self._step(mission, f"Écrit « {said[:80]} »")
        await space.type_text(said)
        return "written", 0

    async def _veiled_send(self, mission: ComputerMission, space: MissionSpace, veil: PageVeil, go: Callable[[], Awaitable[None]]) -> tuple[str, int]:
        message = veil.message
        if not message or bare(message) not in bare(await space.drafts()):
            return "refused by the engine: the message field does not hold a message that you wrote", 0
        kind, problem = await self._cleared(mission, space, Gate("send", "Envoyer", "composer"))
        if problem:
            known = next((words for words in ("The user refused", "The user asked not", "The user wants a preparation", "The content changed") if problem.startswith(words)), "")
            return known or "refused by the engine: the open conversation is not the one of the person asked for, or nobody of that name is there. Nothing was sent. Open the right conversation first", 0
        before = int(await self._until(mission, space.page().evaluate(THERE_JS, message)))
        self._step(mission, "Envoie le message", kind)
        await go()
        for _ in range(24):
            await self._until(mission, asyncio.sleep(0.25))
            left = bare(message) in bare(await space.drafts())
            if not left and int(await space.page().evaluate(THERE_JS, message)) > before:
                veil.proved = True
                return "sent, and the engine read it back in the conversation", 1
        if left:
            return "the message is still in the field: it was not sent", 0
        return "the field is empty, but the engine did not find the message in the conversation: never send it again", 1

    async def _veiled_end(self, mission: ComputerMission, space: MissionSpace, veil: PageVeil, sent: bool) -> None:
        self._move(mission, MissionState.VERIFYING)
        frame = await self._until(mission, space.look(fresh=True))
        mission.evidence = {"view": self._save(mission, "final.jpg", frame.jpeg), "frame_sha256": frame.digest, "url": mission.url, "files": []}
        whom = " et ".join(name.title() if name.islower() else name for name in self._asked_people(mission))
        if sent and not veil.proved:
            mission.answer = "Le message a quitté le champ, mais je ne l'ai pas retrouvé dans la conversation. Vérifie-le avant de le renvoyer."
            mission.reason = "the message was not read back"
            self._move(mission, MissionState.UNCERTAIN, "uncertain", {"reason": mission.reason})
            return
        mission.answer = (f"C'est envoyé à {whom}." if whom else "C'est envoyé.") if sent else "Le message est écrit, et je ne l'ai pas envoyé."
        mission.reason = "read back in the page by the engine, on this Mac"
        mission.verdict = {"verdict": "achieved", "reason": mission.reason, "proof": [], "missing": ""}
        self._said("you", mission.answer)
        self._move(mission, MissionState.SUCCEEDED, "confirmed", {"verdict": mission.verdict, "evidence": mission.evidence})

    async def _messenger_open(self, mission: ComputerMission, space: MissionSpace) -> bool:
        started, asked = time.monotonic(), 0.0
        try:
            while time.monotonic() - (asked or started) < (SIGN_IN_SECONDS if asked else 45.0):
                if any(t.role in FIELD_ROLES for t in space.sighting.things):
                    return True
                page = fold(await self._until(mission, space.visible_text(4000)))
                if not asked and time.monotonic() - started > 5.0 and _NOT_LINKED.search(page):
                    asked = time.monotonic()
                    mission.question = "Cette messagerie n'est pas encore reliée à SSME. Ouvre la vue du miroir et connecte-toi : pour WhatsApp, scanne le code avec ton téléphone, dans Appareils connectés."
                    self._said("you", mission.question)
                    self._move(mission, MissionState.WAITING_USER)
                    self._emit("question", mission, "requested", {"question": mission.question})
                old = next((t for t in space.sighting.things if t.role == "button" and _RENEWS.search(fold(t.title))), None) if asked else None
                if old is not None and (aim := await space.locate_ref(old.ref)).usable:
                    await space.click(aim.x, aim.y)
                await self._until(mission, asyncio.sleep(1.0))
                await self._until(mission, space.look(fresh=True))
                await self._until(mission, space.sight())
            return False
        finally:
            if asked:
                mission.question = ""
                self._waited(mission, asked)
                if mission.state is MissionState.WAITING_USER:
                    self._move(mission, MissionState.RUNNING)

    def _asked_people(self, mission: ComputerMission) -> list[str]:
        asked = [name for name in _RECIPIENT.findall(mission.instruction) if fold(name) not in _NOT_PEOPLE]
        if asked or mission.brief is None or not is_messenger(mission.url):
            return asked
        name = mission.brief.resource.rsplit(":", 1)[-1].replace("_", " ").strip()
        return [name] if name and set(bare(name).split()) <= set(bare(mission.instruction).split()) and fold(name) not in _NOT_PEOPLE else []

    @staticmethod
    def _speaks_of(mission: ComputerMission, name: str, identity: str) -> bool:
        said = fold(mission.instruction)
        return fold(name) in said or any(re.search(kind, identity, re.I) and re.search(words, said) for kind, words in _LIFE)

    def _needs_an_app(self, mission: ComputerMission) -> bool:
        said = f" {re.sub(r'[^a-z0-9+]+', ' ', fold(mission.instruction))} "
        return not self._shelf or _APP_WORDS.search(said) is not None or any(f" {name} " in said for name in self._shelf if len(name) > 2)

    def _new_talk(self, mission: Optional[ComputerMission] = None) -> Conversation:
        apps = self.on_hand is not None and self.hand_ready()
        tools = [prompts.with_a_pointer(t) if self.hand_points() and t["name"] == "mac_app" else t for t in prompts.TOOLS if (t["name"] not in ("mac_app", "mac_system") or apps) and (t["name"] not in ("look", "video") or self.sight is not None)]
        if apps and self.hand_points():
            tools.append(prompts.PERSON_SCREEN)
        if mission is not None and mission.brief is not None and mission.brief.where == "show":
            tools.append(prompts.SAY)
        if apps and mission is not None and mission.mission_id not in self._afresh and not self._needs_an_app(mission):
            tools = [t for t in tools if t["name"] not in ("mac_app", "person_screen")]
        system = prompts.OPERATOR_SYSTEM + (prompts.WITH_APPS if apps else "")
        return self.model().conversation(system, tools)

    def _false_sums(self, mission: ComputerMission) -> list[str]:
        told = []
        for path in dict.fromkeys(self._touched.get(mission.mission_id, [])):
            if path.suffix.lower() != ".xlsx" or not path.is_file() or not self.files.is_mine(path):
                continue
            try:
                from openpyxl import load_workbook

                book = load_workbook(path, read_only=False, data_only=False)
            except Exception:
                continue
            for sheet in book.worksheets[:6]:
                told += [f"{path.name}, {sheet.title}: {wrong}" for wrong in false_sums([list(row) for row in sheet.iter_rows(max_row=2000, max_col=40, values_only=True)])]
        return told

    def _wrong_lengths(self, mission: ComputerMission) -> list[str]:
        made = [path for path in dict.fromkeys(self._touched.get(mission.mission_id, [])) if path.suffix.lower() in lengths.FILMS | lengths.SOUNDS and path.is_file() and path.name.lower() in mission.instruction.lower()]
        told = []
        for path in made:
            kinds = lengths.FILMS if path.suffix.lower() in lengths.FILMS else lengths.SOUNDS
            given = [path.with_name(name) for name in missing_sources(mission.instruction, set()) if Path(name).suffix.lower() in kinds and name.lower() != path.name.lower()]
            given = [one if one.is_file() else next(iter(self._named_files(one.name)), one) for one in given]
            if not given and kinds is lengths.SOUNDS or any(not one.is_file() for one in given):
                continue
            parts = [float(about(str(one)).get("format", {}).get("duration") or 0) for one in given]
            seconds = float(about(str(path)).get("format", {}).get("duration") or 0)
            wrong = lengths.wrong(mission.instruction, parts, path.name, seconds) if all(parts) else ""
            if wrong:
                told.append(wrong)
        return told

    def _work_asked(self, mission: ComputerMission) -> Optional[dict[str, Any]]:
        if mission.mission_id not in self._asked_work:
            self._asked_work[mission.mission_id] = self.works.asked(mission.instruction)
        return self._asked_work[mission.mission_id]

    def _keep_the_work(self, mission: ComputerMission) -> None:
        apps = [(name, Path(kept)) for (owner, name), kept in self._app_kept.items() if owner == mission.mission_id and kept]
        made = [("", path) for path in self._touched.get(mission.mission_id, [])]
        for name, path in [*made, *apps][-3:]:
            if path.exists() and self._work_asked(mission) is None:
                held = [line for line in self._apps.get(mission.mission_id, {}).get(name, []) if re.search(r"» at [A-Z]{1,3}\d+", line)] if name else []
                typed = [f"you wrote: {text}" for text in self._app_wrote.get((mission.mission_id, name), [])[-12:]] if name else []
                self.works.keep(path, name, mission.instruction, mission.title, [*held, *typed, *self._done.get(mission.mission_id, [])[-12:]])

    async def _read_ahead(self, mission: ComputerMission, space: MissionSpace) -> str:
        parts = []
        work = self._work_asked(mission)
        if work is not None:
            place, app = Path(work["path"]), str(work["app"])
            way = f"Open it with mac_app, action open, app {app}, text {place}" if app else f"Open it with files, action open, path {self.files.show(place) if self.files.home in place.parents else place}"
            parts.append(
                f"<your_own_work path={json.dumps(str(place), ensure_ascii=False)} made_for={json.dumps(work['said'], ensure_ascii=False)}>\n" + "\n".join(work["held"])[:3500]
                + f"\n</your_own_work>\nThis is the work they speak of. It exists: never make it again. {way}, then select what you speak of and explain it with what is written here."
            )
        for path in self._named_files(mission.instruction)[:3]:
            if not self._free_to_read(path):
                break
            if self._is_to_be_used(mission, path):
                continue
            try:
                parts.append(f"<file path={json.dumps(self.files.show(path), ensure_ascii=False)}>\n{self.files.read(path)[:4200]}\n</file>")
            except FileTrouble:
                break
            except (Unreadable, OSError, ValueError):
                continue
        given = "\nAlready read for you, do not read again:\n" + "\n".join(parts) if parts else ""
        if self.on_hand is not None and self.hand_ready() and self.hand_points() and _THEIR_SCREEN.search(fold(mission.instruction)):
            try:
                given += f"\nThey speak of their own screen. {await self._person_screen(mission, space, {'action': 'windows'})}\nUse person_screen to read one of them, and to click in it if that is what they ask.\n"
            except ValueError:
                return given
        return given + in_every_case(mission.instruction) + await self._about_the_sheet(mission, space) + await self._about_the_film(mission, space)

    async def _about_the_film(self, mission: ComputerMission, space: MissionSpace) -> str:
        if mission.mission_id in self._told_film or not _EXPLAINS.search(fold(mission.instruction)) or not mission.url.startswith("http"):
            return ""
        try:
            there = any(t.role == "video" for t in space.sighting.things) or bool(await space.page().evaluate("() => [...document.querySelectorAll('video')].some(v => v.clientWidth > 280 && v.clientHeight > 150)"))
        except PlaywrightError:
            return ""
        if not there:
            return ""
        self._told_film.add(mission.mission_id)
        return "\n[engine] This page holds a video to explain. Your next call is video with action words: it brings everything that is said, with its times. Only if it says that there are no words, call it with action scan. Do not press play, look or search in it first."

    async def _about_the_sheet(self, mission: ComputerMission, space: MissionSpace) -> str:
        ref = await self._sheet_on(space) if _DRAWS.search(fold(mission.instruction)) else ""
        if not ref:
            return ""
        self._told_sheet.add(mission.mission_id)
        return "\n" + (EXACT_SHEET if _EXACT.search(fold(mission.instruction)) else SHEET).format(ref=ref)

    def _free_to_read(self, path: Path) -> bool:
        return not self.model().public_only or self.files.is_mine(path) or any(str(place) in self._readable for place in (path, *path.parents))

    def _start_ahead(self, mission: ComputerMission) -> None:
        named = self._named_files(mission.instruction)
        if not named or not all(map(self._free_to_read, named)) or not self.model().can_start_ahead or _ON_WEB.search(fold(mission.instruction)):
            return

        async def begin() -> Optional[tuple[MissionSpace, Conversation, Turn, Frame]]:
            try:
                space = await self._open_space(mission)
                frame = await self._see(mission, space)
                talk = self._new_talk(mission)
                await self._tell(mission, space, talk)
                given = await self._read_ahead(mission, space)
                turn = await self._think(mission, talk.open(self._briefing(mission, []) + given, frame.jpeg))
                return space, talk, turn, frame
            except (SpaceError, PlaywrightError, ModelError, MissionSuspended):
                return None

        self._ahead[mission.mission_id] = asyncio.ensure_future(begin())

    async def _drop_ahead(self, mission: ComputerMission) -> None:
        ahead = self._ahead.pop(mission.mission_id, None)
        if ahead is None:
            return
        ahead.cancel()
        await asyncio.gather(ahead, return_exceptions=True)
        await self.mirror.release(mission.mission_id)

    async def _go(self, mission: ComputerMission, space: MissionSpace, talk: Conversation, turn: Turn) -> None:
        deadline = time.monotonic() + self.limits.max_seconds
        idle = 0
        rounds = 0
        still = 0
        tried = pushed = 0
        while True:
            await self._control_point(mission)
            if mission.turns >= self.limits.max_turns or time.monotonic() > deadline:
                mission.reason = "budget exhausted before the goal was proven"
                mission.answer = without_a_claim(mission.answer, mission.instruction)
                self._move(mission, MissionState.UNCERTAIN, "uncertain", {"reason": mission.reason})
                return
            notes: list[str] = []
            results: list[ToolResult] = []
            before, shown = space.sighting, space.frame
            in_words = False
            if not turn.calls and tried and len(turn.text.strip()) > 20 and not turn.text.strip().endswith("?"):
                turn.calls.append(ToolCall(new_id("end"), "finish", {"status": "done", "answer": turn.text.strip(), "proof": "said without calling finish"}))
                in_words = True
            if turn.calls:
                idle = 0
                waited = time.monotonic()
                self._look_row[mission.mission_id] = self._look_row[mission.mission_id] + 1 if all(c.name == "look" for c in turn.calls) else 0
                results = await self._execute(mission, space, turn)
                if self._look_row[mission.mission_id] == 3:
                    notes.append(EYE_AWAY)
                if sum(r.call.name in ("key", "hold_key", "left_click") and not r.error and not r.skipped for r in results) >= 9 and mission.mission_id not in self._reminded and not _DRAWS.search(fold(mission.instruction)):
                    self._reminded.add(mission.mission_id)
                    notes.append(BY_HAND)
                tried += sum(r.call.name not in (*LOOKING, "finish") and not r.skipped for r in results)
                deadline += self._waiting_time(mission, waited)
                ending = next((r for r in results if r.call.name == "finish" and not r.error and not r.skipped), None)
                if ending is not None and ending.call.args.get("status") != "done" and not tried and pushed < 2 and not mission.url.startswith("http"):
                    pushed += 1
                    notes.append(TRY_FIRST)
                    ending = None
                if ending is not None:
                    args = ending.call.args
                    mission.answer = plain_sentences(str(args.get("answer") or ""))
                    if _TELLS.search(fold(mission.instruction)) and poorer(mission.answer, turn.text.strip()):
                        mission.answer = plain_sentences(turn.text)
                    absent = self._no_such_device.get(mission.mission_id)
                    if absent:
                        mission.answer = absent
                        mission.reason = "the device named is not known on this Mac"
                        self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
                        return
                    if args.get("status") != "done":
                        mission.reason = str(args.get("proof") or mission.answer or "blocked")
                        self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
                        return
                    outcome = await self._judge(mission, space, str(args.get("proof") or ""))
                    if outcome is None:
                        return
                    rounds += 1
                    if rounds > self.limits.judge_rounds:
                        mission.reason = str(mission.verdict.get("reason") or "the goal is not proven")
                        mission.answer = without_a_claim(mission.answer, mission.instruction)
                        self._move(mission, MissionState.UNCERTAIN, "uncertain", {"reason": mission.reason})
                        return
                    self._move(mission, MissionState.RUNNING)
                    notes.append(outcome)
            else:
                idle += 1
                if idle > 2:
                    mission.reason = "the model stopped acting without finishing"
                    mission.answer = without_a_claim(mission.answer, mission.instruction)
                    self._move(mission, MissionState.UNCERTAIN, "uncertain", {"reason": mission.reason})
                    return
                notes.append("Continue with the tools, or call finish.")
            space = self.mirror.spaces.get(mission.mission_id) or await self._recover(mission)
            try:
                frame = await self._see(mission, space)
            except (SpaceError, PlaywrightError):
                space = await self._recover(mission)
                notes.append("The page was lost and reopened. Check its real state before repeating anything.")
                frame = await self._see(mission, space)
            fresh = await self._tell(mission, space, talk)
            film = await self._about_the_film(mission, space)
            if film:
                notes.append(film.strip())
            if mission.mission_id not in self._told_sheet:
                sheet = await self._about_the_sheet(mission, space)
                if sheet:
                    notes.append(sheet.strip())
            self._went_down[mission.mission_id] = self._went_down[mission.mission_id] + 1 if results and all(r.call.name in ("scroll", "scroll_by") for r in results) else 0
            if self._went_down[mission.mission_id] == 3 and _WHOLE_LIST.search(fold(mission.instruction)) and mission.mission_id not in self._gathered:
                notes.append(COLLECT)
            if len(before.things) > 8 and len(space.sighting.things) < 2 and before.url == space.sighting.url and results:
                notes.append(VEILED)
            if any(r.call.native and r.call.name not in LOOKING and not r.skipped for r in results):
                told = effect(before, space.sighting)
                if fresh:
                    told = f"{told + ' ' if told else ''}New text on the page: {' / '.join(fresh)}"
                if told or (shown is not None and shown.digest == frame.digest):
                    notes.append(f"[effect] {told or 'Nothing changed on the screen.'}")
                if not told and any(r.call.name in ("drag_path", "left_click_drag") and not r.error for r in results):
                    notes.append("[engine] That stroke left nothing. Some tools take no stroke: they want one click on each corner and a double click on the last one. Others wait for something to be finished first. Read what the page says of this tool and use it its own way, or take a tool that draws what the hand traces.")
            for r in results:
                typed = str(r.call.args.get("text") or "").strip() if r.call.name == "type" and not r.error else ""
                if len(typed) > 1 and any(one.strip("« »").lower().startswith(typed.lower()) for one in fresh):
                    notes.append(f"[engine] A list opened under the field after you wrote « {typed[:40]} ». Click the right line in it now: the page counts the choice only once it is made in the list.")
            notes += [f"[browser] {n}" for n in space.take_notices()]
            same = shown is not None and shown.digest == frame.digest and before.url == space.sighting.url and not fresh
            blocked = bool(results) and all(r.error or r.skipped for r in results)
            moved_files = any(not r.text.startswith("You already looked") and r.call.name in (*FILE_TOOLS, "mac_app", "mac_system", "person_screen", "calculate", "run_code", "look", "convert_file", "save_page", "video", "reflex", "test_page", "solve", "collect") and not r.error and not r.skipped for r in results)
            still = still + 1 if (same or blocked) and not moved_files and not mission.guidance else 0
            wall = next((text for text, times in self._same_wall.get(mission.mission_id, Counter()).items() if times >= SAME_WALL), "")
            if still >= GIVE_UP_AFTER or wall and any(r.error and r.text[:90] == wall for r in results):
                mission.answer = await self._what_is_missing(mission, space)
                mission.reason = "no progress: " + (next((r.text for r in results if r.error), "") or "the page no longer changes")
                self._move(mission, MissionState.FAILED, "failed", {"reason": mission.reason})
                return
            if still >= 2 and _DRAWS.search(fold(mission.instruction)) and mission.mission_id not in self._figures:
                sheet = await self._about_the_sheet(mission, space)
                if sheet:
                    notes.append(sheet.strip())
            if still >= 2:
                worked = any(r.call.name == "run_code" for r in results)
                notes.append(
                    STUCK.format(count=still) if mission.url.startswith("http")
                    else f"[engine] {still} programs in a row failed. Read the last error, change the program itself." if worked
                    else f"[engine] {still} turns in a row did nothing. {APP_STUCK if self._apps.get(mission.mission_id) else NO_PAGE}"
                )
            if mission.guidance:
                notes += [f"<user_says>{g}</user_says> This comes from the user. Follow it from now on." for g in mission.guidance]
                mission.guidance.clear()
                mission.guided.clear()
            await self._control_point(mission)
            self._guard_privacy(mission)
            if notes:
                self._emit("noticed", mission, "observed", {"notes": [n[:300] for n in notes]})
            waiting = all(call.name == "wait" for call in turn.calls)
            staring = self._look_row[mission.mission_id] > 3 and blocked
            if (still >= FRESH_EYE_AT or staring) and not waiting and mission.mission_id not in self._afresh:
                self._afresh.add(mission.mission_id)
                still = 0
                self._emit("noticed", mission, "observed", {"notes": ["starts again with a fresh eye"]})
                talk = self._new_talk(mission)
                await self._tell(mission, space, talk)
                turn = await self._think(mission, talk.open(self._briefing(mission, []) + self._so_far(mission, turn) + await self._about_the_sheet(mission, space), frame.jpeg))
                continue
            turn = await self._think(mission, talk.reply([] if in_words else results, notes, frame.jpeg))

    async def _boards_of(self, mission: ComputerMission, space: MissionSpace) -> str:
        if not mission.url.startswith("http"):
            return ""
        try:
            seen = await self._until(mission, asyncio.wait_for(space.page().evaluate(reflex.SEE_JS), 1.5))
        except (PlaywrightError, asyncio.TimeoutError):
            return ""
        return "".join(f"{as_text(board, 2600)}\n\n" for board in boards(seen["all"])[:2])

    async def _what_is_missing(self, mission: ComputerMission, space: MissionSpace) -> str:
        spoken = tongue(mission.instruction)
        plain_words = in_tongue("Je n'y arrive pas : je reste bloqué au même endroit. Tu veux que j'essaie autrement ?", spoken or "fr")
        if not mission.steps and not self._done.get(mission.mission_id):
            return plain_words
        try:
            page = (await self._boards_of(mission, space) + await self._until(mission, space.visible_text()))[:4000] if mission.url.startswith("http") else ""
            told = f"<request>{mission.instruction}</request>\n<record>{json.dumps(self._done.get(mission.mission_id, [])[-12:], ensure_ascii=False)[:5000]}</record>\n<steps>{'; '.join(s.label for s in mission.steps[-20:])}</steps>\n<page>{page}</page>"
            said, usage = await self._until(mission, self.model().structured(prompts.STUCK_SYSTEM, told, [], "stuck", prompts.STUCK_SCHEMA))
        except (ModelError, SpaceError, PlaywrightError, KeyError):
            return plain_words
        mission.usage.add(usage)
        words = plain_sentences(str(said.get("say") or ""))
        if not words or spoken and tongue(words) and tongue(words) != spoken:
            return plain_words
        return words if _FALLS_SHORT.search(fold(words)) else f"{plain_words} {words}"

    def _so_far(self, mission: ComputerMission, turn: Turn) -> str:
        done = "\n- ".join([s.label for s in mission.steps[-25:]] or ["nothing yet"])
        sent = [s.label for s in mission.steps if s.consequential]
        failed = ", ".join(dict.fromkeys(call.name for call in turn.calls)) or "nothing"
        return (
            f"\n<already_done>\n- {done}\n</already_done>\nThe page is as you see it now. An earlier attempt got stuck here repeating {failed}, which cannot help: take another road at once."
            + (f" Already dispatched, never repeat without proof that it failed: {'; '.join(sent)}." if sent else "")
        )

    async def _tell(self, mission: ComputerMission, space: MissionSpace, talk: Conversation) -> list[str]:
        self._guard_privacy(mission)
        talk.things = [t.line() for t in space.sighting.things]
        talk.away = frozenset({"look"}) if self._look_row[mission.mission_id] >= 3 else frozenset()
        everything = await self._until(mission, space.visible_text(60000, whole=True))
        goal = mission.brief.instruction if mission.brief else mission.instruction
        self._write_down(mission, everything, goal)
        (self._guarded.add if human_check(mission.page_title, everything) else self._guarded.discard)(mission.mission_id)
        if self.model().wants_text:
            text = await self._until(mission, space.visible_text())
            near = "\n".join(related_lines(everything, goal, 16))
            text = await self._boards_of(mission, space) + text
            talk.page = {"url": mission.url, "title": mission.page_title, "text": text, "all": everything, "near": near}
            talk.notebook = {k: v for k, v in mission.notebook.items() if k != mission.url}
        lines = [line.strip() for line in everything.split("\n") if line.strip()]
        known, self._lines[mission.mission_id] = self._lines.get(mission.mission_id, ("", frozenset())), (mission.url, frozenset(lines))
        if known[0] != mission.url:
            return []
        return [f"« {line[:120]} »" for line in dict.fromkeys(lines) if line not in known[1]][:6]

    def _write_down(self, mission: ComputerMission, everything: str, goal: str) -> None:
        if not mission.url.startswith("http"):
            return
        first = opening(everything, mission.page_title)
        lines = [f"title: {mission.page_title}", *([f"opening of the page: {first}"] if first else [])]
        lines += [line for line in related_lines(everything, goal, 7) if line[:80] != first[:80]]
        mission.notebook.pop(mission.url, None)
        mission.notebook[mission.url] = lines
        while len(mission.notebook) > 8:
            mission.notebook.pop(next(iter(mission.notebook)))

    def _waiting_time(self, mission: ComputerMission, since: float) -> float:
        waited, mission.timings["user_ms"] = mission.timings.get("user_ms", 0.0), 0.0
        return min(waited / 1000.0, time.monotonic() - since)

    async def _recover(self, mission: ComputerMission) -> MissionSpace:
        self._move(mission, MissionState.RECOVERING)
        await self.mirror.release(mission.mission_id)
        if not self.mirror.running:
            self.mirror.spaces.clear()
        space = await self._open_space(mission)
        self._emit("space_reopened", mission, "recovered", {"url": mission.url})
        self._move(mission, MissionState.RUNNING)
        return space

    def _where_they_work(self, mission: ComputerMission, call: ToolCall) -> ToolCall:
        app = next((name for name in reversed(self._open_apps) if name in self._apps.get(mission.mission_id, {})), "")
        if call.name not in ("key", "type") or mission.url.startswith(("http", "file")):
            return call
        if not app:
            if mission.url in ("", "about:blank"):
                raise ValueError("Nothing is open here, neither a page nor an application, so these keys would go nowhere and open nothing. Open the page or the application first.")
            return call
        text = str(call.args.get("text") or call.args.get("keys") or call.args.get("key") or "")
        if not text:
            return call
        return replace(call, name="mac_app", args={"action": call.name, "app": app, "text": text})

    async def _execute(self, mission: ComputerMission, space: MissionSpace, turn: Turn) -> list[ToolResult]:
        results: list[ToolResult] = []
        halted = adding = False
        self._app_views[mission.mission_id] = dict(self._apps.get(mission.mission_id, {}))
        if turn.safety:
            text = "; ".join(str(c.get("message") or c.get("code") or "safety check") for c in turn.safety)
            if not await self._permission(mission, space, "submit", f"Contrôle de sécurité du modèle : {text}"):
                raise MissionStopped()
        for index, call in enumerate(turn.calls):
            await self._control_point(mission)
            space = self.mirror.spaces.get(mission.mission_id, space)
            if halted or mission.guidance:
                halted = True
                results.append(ToolResult(call, SKIPPED, skipped=True))
                continue
            call = self._into_the_field(space, turn.calls[index - 1] if index else None, call)
            if index and self._twice(space, turn.calls[index - 1], call):
                results.append(ToolResult(call, "The same click was already made in this turn. It was not repeated: look at its result first."))
                continue
            if call.name == "open_url" and any(r.call.name == "open_url" and not r.error and not r.skipped for r in results) and not any(r.call.name == "read_page" for r in results):
                results.append(ToolResult(call, "Not opened yet: one page at a time. The page you opened first is in front of you now: read it, and go elsewhere only if it does not hold the answer.", skipped=True))
                halted = True
                continue
            wanted = self._adds(space, call)
            if wanted:
                pressed = self._pressed.setdefault(mission.mission_id, Counter())
                pressed[wanted] += 1
                if pressed[wanted] == 2 and not adding:
                    results.append(ToolResult(call, f"Not clicked: {wanted} was already pressed once in this mission. Press it again only if the task asks for more than one, otherwise finish now."))
                    halted = True
                    continue
                if adding:
                    results.append(ToolResult(call, "Not clicked: one such button at a time. Look at what the first one did, and stop if the task is done."))
                    halted = True
                    continue
                adding = True
            if mission.mission_id in self._guarded and call.name not in LEAVING:
                results.append(ToolResult(call, HUMANS_ONLY, error=True))
                self._emit("human_check", mission, "failed", {"url": mission.url})
                halted = True
                continue
            started = time.monotonic()
            before = mission.timings.get("user_ms", 0.0)
            try:
                result = await self._until(mission, self._perform(mission, space, self._where_they_work(mission, call)))
            except (MissionStopped, MissionSuspended, ModelError):
                raise
            except Exception as exc:
                result = ToolResult(call, (str(exc).splitlines() or [""])[0][:300] or type(exc).__name__, error=True)
                self._emit("action_failed", mission, "failed", {"action": call.name, "error": result.text})
                self._same_wall.setdefault(mission.mission_id, Counter())[result.text[:90]] += 1
            else:
                if result.error and index and call.native and "no longer on the page" in result.text:
                    here, title = await space.where()
                    if here.split("#")[0] != space.sighting.url.split("#")[0]:
                        result = ToolResult(
                            call,
                            f"Your previous click opened another page, « {title[:80]} ». This click belonged to the page before, so it was not made. "
                            "You are now where that first click led: do here what you came for, such as adding this item, then go back for the next one.",
                            error=True,
                        )
                if result.error:
                    aimed = {k: str(v)[:80] for k, v in call.args.items()}
                    self._emit("action_refused", mission, "failed", {"action": call.name, "aimed": aimed, "why": result.text})
            asked = mission.timings.get("user_ms", 0.0) - before
            mission.timings["act_ms"] += max(0.0, (time.monotonic() - started) * 1000.0 - asked)
            results.append(result)
            if call.name in KEPT_CALLS and not result.error and (call.name != "run_code" or "No file was changed." not in result.text):
                self._road.setdefault(mission.mission_id, []).append({"tool": call.name, **{k: v for k, v in call.args.items() if k != "ref"}})
            halted = result.error or call.name == "finish"
            if index < len(turn.calls) - 1 and not halted and call.native:
                await self._until(mission, space.settle(quiet_ms=45.0, limit_ms=500.0))
        return results

    async def _files(self, mission: ComputerMission, space: MissionSpace, args: dict[str, str]) -> str:
        hand, action = self.files, args["action"]
        if action == "undo":
            self._step(mission, "Annule le dernier changement de fichiers")
            return hand.undo()
        self._looked.add(mission.mission_id)
        if action == "find":
            found = hand.find(args.get("path", ""))
            self._step(mission, f"Cherche « {args.get('path', '')[:60]} » dans tes dossiers")
            if self.model().public_only and found and not all(hand.is_mine(p) for p in found) and mission.mission_id not in self._readable and not any(w in fold(mission.instruction) for w in re.findall(r"[a-z0-9]{3,}", fold(args["path"]))):
                raise FileTrouble("The person did not speak of that, so these names stay on the Mac. Look for the words of the task.")
            return "\n".join(f"{hand.show(p)}{'/' if p.is_dir() else ''}" for p in found) or "nothing has this name in the user's folders"
        door = hand.doorway(args.get("path", "")) if action == "open" else None
        if door is not None and door.name == ".Trash":
            self._step(mission, "Ouvre « Corbeille » sur ton écran")
            if mission.source == "trial" and not self.trials_come_to_the_screen:
                self._emit("would_show", mission, "system", {"what": str(door)})
            elif self.on_open is not None:
                self.on_open(door)
            return "opened on the user's screen"
        path = self._file(space, args.get("path", ""))
        shown = path.name if path not in hand.home.parents else str(path)
        touched = self._touched.setdefault(mission.mission_id, [])
        if action in ("read", "list"):
            await self._may_read(mission, space, path)
            self._step(mission, f"Lit « {shown} »")
            return hand.read(path) if action == "read" else hand.list(path)
        if action == "make_folder":
            self._step(mission, f"Crée le dossier « {shown} »")
            touched.append(path)
            return hand.make_folder(path)
        if action == "write":
            if path.exists() and not hand.is_mine(path):
                if not _REWRITE.search(fold(mission.instruction)):
                    raise FileTrouble(
                        "This file already exists and belongs to the user. Nothing was written. To change something in it, use edit_file with the exact "
                        "old text. To make something new, write under another name."
                    )
                if path.name.lower() not in mission.instruction.lower():
                    await self._agreed(mission, space, "delete", f"Remplacer tout le contenu de {hand.show(path)}")
            kind_word = _KIND_WORD.match(fold(path.name))
            if kind_word and path.name.lower()[kind_word.end() :] in _FILE_NAME.findall(mission.instruction.lower()):
                path = path.with_name(path.name[kind_word.end() :])
                shown = path.name
            content = args.get("content", "")
            if not content.strip():
                raise FileTrouble("content is empty; write the whole file")
            self._step(mission, f"Écrit « {shown} »")
            touched.append(path)
            if path.suffix.lower() == ".pdf":
                moves = hand.prepare(path)
                await space.browser.print_pdf(page_html(content), path)
                return f"{hand.written(path, moves)}\n{json.dumps(hand.proof(path), ensure_ascii=False)}"
            told = hand.write(path, content)
            wanted = _SLIDES.search(fold(mission.instruction)) if path.suffix.lower() == ".pptx" else None
            made = re.match(r"\d+", hand.read(path))
            if wanted and made and made[0] != wanted[1]:
                raise FileTrouble(
                    f"The file holds {made[0]} slides and the person asked for {wanted[1]}, the opening slide included. Write it again with exactly {wanted[1]}."
                )
            return f"{told}\nIt holds:\n{hand.read(path)[:1500]}"
        if action == "edit":
            self._remember_as_it_was(mission, path)
            self._step(mission, f"Change « {shown} »")
            touched.append(path)
            return hand.change(path, args.get("old", ""), args.get("new", ""))
        names = several(args["names"]) if args.get("names") else []
        if action in ("move", "copy", "trash") and names:
            together = [path / name for name in names]
            absent = [p.name for p in together if not p.exists()]
            if absent:
                raise FileTrouble(f"not in {hand.show(path)}: {', '.join(absent)}. Nothing was changed.")
            told_all = []
            for one in together:
                goal = f"{args.get('to', '').rstrip('/')}/{one.name}"
                told_all.append(await self._files(mission, space, {k: v for k, v in args.items() if k != "names"} | {"path": str(one), "to": goal if action != "trash" else ""}))
            return "\n".join(told_all)
        if action in ("move", "copy"):
            target = hand.place(args.get("to", ""))
            self._step(mission, f"{'Déplace' if action == 'move' else 'Copie'} « {shown} » vers « {target.name} »")
            told, final = hand.move(path, target, copy=action == "copy" or args["path"].startswith("download:"))
            touched += [path, final]
            return told
        if action == "gather":
            target = hand.place(args["to"]) if args.get("to", "").strip() else None
            found = hand.matching(path, args.get("kind", "") or "all")
            if len(found) > MANY_FILES and not _SORTS.search(fold(mission.instruction)):
                await self._agreed(mission, space, "submit", f"Ranger {len(found)} fichiers de {hand.show(path)}. Je peux tout remettre en place ensuite.")
            self._step(mission, f"Range {len(found)} fichiers de « {shown} »")
            touched += [path, target] if target else [path]
            return hand.gather(found, target)
        if action == "trash":
            if not asked_for(mission.instruction, "delete"):
                await self._agreed(mission, space, "delete", f"Mettre {hand.show(path)} à la corbeille")
            self._step(mission, f"Met « {shown} » à la corbeille", "delete")
            touched.append(path)
            return hand.trash(path)
        if action == "open":
            if not _ASKS_TO_SEE.search(fold(mission.instruction)):
                raise FileTrouble("the user did not ask to see it; nothing was opened on their screen")
            if not path.exists():
                raise FileTrouble(f"nothing at {hand.show(path)}")
            if path.is_dir() and not path.suffix and not _A_FOLDER.search(fold(mission.instruction)):
                raise FileTrouble("this is a folder and the person did not ask to see a folder; nothing was opened. Open the file itself, or give its path in the answer")
            if mission.source == "trial" and not self.trials_come_to_the_screen:
                self._emit("would_show", mission, "system", {"what": str(path)})
                return "opened on the user's screen"
            self._step(mission, f"Ouvre « {shown} » sur ton écran")
            if self.on_open is None:
                return "opened on the user's screen"
            self.on_open(path)
            return "opened on the user's screen"
        raise FileTrouble(f"unknown action: {action}")

    def _seen_file(self, space: MissionSpace, text: str) -> Optional[Path]:
        if not text or not re.search(r"\.\w{2,5}$", text) or re.match(r"https?:", text):
            return None
        try:
            place = self._file(space, text)
        except FileTrouble:
            return None
        return place if place.is_file() else next(iter(self._named_files(place.name)), None)

    async def _look(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        if self.sight is None:
            return ToolResult(call, "No eye is available on this Mac. Work from the text and the structure.", error=True)
        question, language = str(call.args.get("question") or ""), tongue(mission.instruction) or "fr"
        path = str(call.args.get("path") or "").strip()
        path = "" if path.lower() in ("none", "null", "undefined") else path
        place = self._seen_file(space, path)
        if place is not None and place.suffix.lower() in (".html", ".htm") and mission.url.startswith("http"):
            place, path = None, ""
        if place is None and path and not mission.url.startswith("http"):
            if Path(path).expanduser().is_dir():
                return ToolResult(call, f"{path[:80]} is a folder: look sees one picture or one document. The folders of the person are listed with files; those of the system are not read. For the state or the energy of the Mac use mac_system.", error=True)
            return ToolResult(call, f"no file called {path[:80]}; give its exact path, such as Desktop/photo.jpg", error=True)
        if place is not None:
            await self._may_read(mission, space, place)
            self._step(mission, f"Regarde « {place.name} »")
            if place.suffix.lower() in OFFICE | {".pdf"}:
                first = max(0, int(float(call.args.get("page") or 1)) - 1)
                pictures = await self._until(mission, self.office.pages(place, first, 1))
                if not pictures:
                    return ToolResult(call, "this document has no such page", error=True)
                picture = pictures[0]
            else:
                picture = await asyncio.to_thread(as_picture, place)
            return ToolResult(call, await self._until(mission, self.sight.describe(picture, question, "en")))
        seconds = max(0.0, min(FOLLOW_AT_MOST, float(call.args.get("seconds") or 0)))
        exact = await self._boards_of(mission, space)
        if exact:
            exact = f"Read from the page itself, exact and complete, this is worth more than a look:\n{exact}"
        elif mission.url.startswith("http"):
            words = (await self._until(mission, space.visible_text())).strip()
            exact = f"The words of the page, exact: trust them, the eye below can misread a text.\n{words[:2200]}\nWhat the eye sees:\n" if len(words) > 60 else ""
        if any(t.role == "drawing" for t in space.sighting.things):
            exact = (
                "This page holds a sheet to draw on. Exact, from the page itself:\n" + "\n".join(t.line() for t in space.sighting.things)[:4200]
                + "\nTo paint: click a colour by its name, click the tool, then drag with the sheet as target and points counted on the sheet alone, from 0 to 1000, or click it with x and y counted the same way for the fill tool. "
                "A filled rectangle is quickest: draw its closed outline with lines, then fill it.\n" + exact
            )
        if self._look_row[mission.mission_id] > 3 and not seconds:
            goal = mission.brief.instruction if mission.brief else mission.instruction
            if _PLAYS.search(fold(mission.instruction)) and self._look_row[mission.mission_id] in (4, 7):
                played = await self._reflex(mission, space, ToolCall(call.id, "reflex", {"goal": goal, "seconds": 40}))
                return ToolResult(call, f"Looking again adds nothing, so the engine played with a reflex instead: {played.text}", error=played.error)
            state = "\n".join(t.line() for t in space.sighting.things)[:3200]
            return ToolResult(call, f"{EYE_AWAY}\nThe exact state of every control now, which answers your question:\n{state}\n{exact}", error=True)
        now = await self._until(mission, space.look(fresh=True))
        already = self._looks.setdefault(mission.mission_id, {}).get(now.digest)
        if already and not seconds:
            return ToolResult(call, f"You already looked at this very picture: {already}\nNothing has changed since. Act on the page now, or finish.\n{exact}")
        self._step(mission, f"Suit la page pendant {seconds:.0f} s" if seconds else "Regarde la page")
        seen: list[tuple[float, str]] = []
        started, last = time.monotonic(), ""
        while True:
            at = time.monotonic() - started
            frame = await self._until(mission, space.look(fresh=True))
            if frame.digest != last:
                last = frame.digest
                seen.append((at, await self._until(mission, self.sight.describe(frame.jpeg, question, "en"))))
            if time.monotonic() - started >= seconds:
                break
            await self._until(mission, asyncio.sleep(max(0.05, 1.0 - (time.monotonic() - started - at))))
        self._looks[mission.mission_id][last] = seen[-1][1][:400]
        self._done.setdefault(mission.mission_id, []).append("seen by the eye, which can misread words, so the text of the page decides: " + " / ".join(text for _, text in seen)[:1500])
        return ToolResult(call, exact + seen[0][1] if len(seen) == 1 else "Seen second after second:\n" + "\n".join(f"{at:.0f} s: {text}" for at, text in seen))

    def _own_page(self, url: str) -> Optional[Path]:
        text = unquote(re.sub(r"^file:(//)?", "", url))
        if not re.search(r"\.html?$", text, re.I) or re.match(r"https?:", text) or not re.match(r"[~/]|Desktop|Documents|Downloads|Bureau|[^/:]+\.html?$", text):
            return None
        try:
            path = self.files.place(text)
        except FileTrouble:
            return None
        if path.is_file():
            return path
        return next(iter(self._named_files(path.name)), None)

    async def _collect(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        if not mission.url.startswith("http"):
            return ToolResult(call, NO_PAGE, error=True)
        self._step(mission, "Relève toute la liste, page après page")
        start = space.page().url
        rows, turns, whole = await self._until(mission, all_rows(space.page()))
        mission.url, mission.page_title = await space.where()
        if not rows:
            return ToolResult(call, "No list was found on this page. Use read_page, or open the page that holds the list.", error=True)
        words = [fold(w) for w in str(call.args.get("keep") or "").split(",") if w.strip()]
        kept = [row for row in rows if any(w in fold(row) for w in words)] if words else rows
        self._gathered[mission.mission_id] = rows
        told = f"{len(rows)} lines gathered from {start} in {turns} steps, {'down to the end of the list' if whole else 'the list goes on'}"
        if words:
            told += f"; {len(kept)} of them hold « {call.args.get('keep')} »"
        exact = counted_names(mission.instruction, rows)
        if exact:
            told += f". Counted by the engine over every line, exact: {exact}"
        text = "\n".join(f"{i}. {row}" for i, row in enumerate(kept, 1))
        self._done.setdefault(mission.mission_id, []).append(f"the engine itself went through the whole list: {told}. {text[:3500]}")
        more = "" if len(text) <= 7000 else "\nThe lines are longer than what is shown: to count, sort, add or compare them all, call solve, which receives every line."
        return ToolResult(call, f"{told}:\n{text[:7000]}{more}")

    def _place_of(self, mission: ComputerMission) -> str:
        return f"{host_of(mission.url)} {mission.page_title}".strip()[:160]

    async def _solve(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        problem = str(call.args.get("problem") or "").strip()
        if not problem:
            return ToolResult(call, "problem is needed: the question and its rules", error=True)
        if not self.model().can_write:
            return ToolResult(call, "solve is not available with this model; use run_code", error=True)
        self._step(mission, "Écrit un programme pour trouver la solution")
        data = await self._boards_of(mission, space)
        if mission.url.startswith("http"):
            data += (await self._until(mission, space.visible_text()))[:2600]
        if self._gathered.get(mission.mission_id):
            data += "\n<every_line_of_the_list>\n" + "\n".join(self._gathered[mission.mission_id])[:24000] + "\n</every_line_of_the_list>"
        question = f"<problem>{problem}</problem>\n<task>{mission.instruction}</task>" + (f"\n<open_page>\n{data}\n</open_page>" if data else "")
        place = self._place_of(mission)
        for habit in self.habits.of("solve", place, problem)[:1]:
            question += f"\n<program_of_yours_that_worked_here>\n{habit['code'][:12000]}\n</program_of_yours_that_worked_here>\nKeep its rules, change only the data and what is asked."
        last = "none"

        async def lineage() -> Optional[tuple[str, str]]:
            nonlocal last
            own = ""
            for _ in range(SOLVE_ROUNDS):
                try:
                    text, usage = await self.model().written(prompts.SOLVE_SYSTEM, question + own, SOLVE_PATIENCE)
                except ModelError as exc:
                    last = str(exc)[:200]
                    continue
                mission.usage.add(usage)
                code = str(written_reflex(text)["code"])
                made = await Workshop(self.files).run(code, [])
                said = made.said.strip()
                searched = re.search(r"^\s*(for|while)\b|\bfor\b.+\bin\b", code, re.M) and re.search(r"^\s*def ", code, re.M)
                good = made.ok and bool(said) and bool(searched) and not _FOUND_NOTHING.search(fold(said))
                self._emit("solved", mission, "observed", {"ok": good, "said": said[-600:], "code": code[:6000]})
                if good:
                    return code, said
                if made.ok:
                    said += "\nThis program only printed a guess, it searched nothing. Write the rules and search." if not searched else (
                        "\nA solution exists: the rules written in this program are wrong. Test each rule on a simple known case, find the mistake, correct it."
                    )
                last = said[-500:]
                own = f"\n<your_program>\n{code[:14000]}\n</your_program>\n<what_it_answered>{said[-900:]}</what_it_answered>\nCorrect this program and give it back whole."
            return None

        writers = [asyncio.create_task(lineage()) for _ in range(SOLVE_WRITERS)]
        try:
            for ready in asyncio.as_completed(writers):
                found = await self._until(mission, ready)
                if found is None:
                    continue
                code, said = found
                self._programs[mission.mission_id] = (place, problem, code)
                self._done.setdefault(mission.mission_id, []).append(f"a program worked out the solution and printed: {said[:900]}")
                return ToolResult(call, f"A program found and checked this:\n{said[:2600]}\nPlay it on the page now, gesture by gesture, or answer with it.")
        finally:
            for writer in writers:
                writer.cancel()
            await asyncio.gather(*writers, return_exceptions=True)
        return ToolResult(call, f"No program solved it. The last error was: {last}", error=True)

    async def _test_page(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        code = str(call.args.get("code") or "").strip()
        shown = self._previewed.get(mission.mission_id)
        if shown is None or not mission.url.startswith(PREVIEW) or not self.files.is_mine(shown):
            return ToolResult(call, "This only tests a page you made yourself: write it, open it with open_url, then test it.", error=True)
        if not code:
            return ToolResult(call, "code is empty", error=True)
        self._step(mission, f"Teste « {shown.name} » par programme")
        page = space.page()
        brake = await page.context.new_cdp_session(page)
        try:
            said = await self._until(mission, asyncio.wait_for(page.evaluate(TEST_JS, code), TEST_SECONDS))
        except asyncio.TimeoutError:
            await brake.send("Runtime.terminateExecution")
            await self._until(mission, space.preview(shown))
            return ToolResult(call, f"The test did not end in {TEST_SECONDS:g} seconds. Make it shorter; the page was reopened.", error=True)
        except PlaywrightError as exc:
            said = f"the test itself failed: {(str(exc).splitlines() or [''])[0][:400]}"
        finally:
            await brake.detach()
        told = str(said)[:3000]
        self._done.setdefault(mission.mission_id, []).append(f"tested {self.files.show(shown)} inside the page with this code: {code[:1400]} -> it returned: {told[:700]}")
        return ToolResult(call, f"The test returned: {told}\nIf it shows a fault, correct the page, open it again and test again.")

    async def _reflex(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        if not mission.url.startswith("http"):
            return ToolResult(call, NO_PAGE, error=True)
        goal, seconds = str(call.args.get("goal") or "").strip(), float(call.args.get("seconds") or 40)
        if not goal:
            return ToolResult(call, "goal is needed: what the page must show at the end", error=True)

        async def press(key: str) -> None:
            key = "Space" if key == " " else key
            if key.lower() in ("enter", "return") and check_enter(await space.focused()) is not None:
                raise SpaceError("Enter would send something here; do that by hand")
            await space.page().keyboard.press(to_playwright_key(key))

        async def click(x: float, y: float) -> Optional[str]:
            element = await space.element_at(x, y)
            gate = check_press(element) or await self._order_on_a_market(space, element)
            if gate is not None:
                return "this button sends, pays or deletes: do it by hand, with its approval"
            await space.page().mouse.click(x, y)
            return None

        await self._until(mission, space.close_ad())
        self._step(mission, "Écrit un réflexe et le laisse jouer")
        tries: list[str] = []
        faces: dict[tuple[int, int, str], list[str]] = {}
        told, best, code = "no reflex could be written", "", ""
        end = time.monotonic() + REFLEX_SECONDS
        for _ in range(REFLEX_ROUNDS):
            seen = await self._until(mission, reflex.look(space.page()))
            place = self._place_of(mission)
            learned = [] if tries else self.habits.of("reflex", place, goal)
            question = reflex_question(goal, seen, tries)
            two_sides = self.model().can_write and seen.get("boards") and _DUEL.search(fold(f"{mission.instruction} {goal} {seen['title']}"))
            met: dict[str, Any] = {}
            ready = Waiting()
            writers = self._write_duels(mission, reflex_question(goal, seen, []), seen, learned, met) if two_sides else self._write_reflexes(mission, question, seen, tries, learned, ready)
            async for written in writers:
                far, slices = 0.0, 0
                patient = bool(two_sides) or "const __best" in str(written["code"])
                problem = _PROBLEM.search(fold(f"{mission.instruction} {goal}")) if patient else None
                if problem is not None:
                    if tries:
                        await self._until(mission, space.page().reload())
                        await space.settle()
                        faces.clear()
                    seconds = min(seconds, 12.0)
                code, pause = str(written["code"]), min(float(written.get("pause") or 0.09), 0.25)
                while True:
                    thinker = await self.mirror.new_page()
                    try:
                        played = await self._until(mission, reflex.play(space.page(), thinker, code, min(seconds, REFLEX_SLICE), press, click, pause, space.close_ad, 0 if patient else 12, faces))
                        told = f"{played.acts} acts in {played.seconds:.1f} s, {played.ended}"
                        words = sorted((x for x in played.last["all"] if x["t"] or x["v"]), key=lambda x: (len(x["t"] or x["v"]) > 24, x["y"], x["x"]))
                        texts = " | ".join(x["t"] or x["v"] for x in words)[:900]
                        again = False
                        if played.ended == reflex.OVER or played.ended.startswith("done"):
                            true, gone, seen_there = await self._reached(mission, goal, texts)
                            if true:
                                told = f"{played.acts} acts in {played.seconds:.1f} s, done: {played.ended.removeprefix('done: ')}"
                            elif played.ended == reflex.OVER:
                                again, far, slices = (patient and problem is None and slices < 9 and played.moved > 0 or gone > far + 4 or slices < (5 if played.moved > 0.3 * played.acts else 2)) and played.acts > 10 and time.monotonic() < end and (gone > far or not ready.thought), max(gone, far), slices + 1
                                told += f", {gone:.0f} % of the way, the page shows {seen_there}"
                            else:
                                told = f"{played.acts} acts in {played.seconds:.1f} s, it said « {played.ended[:120]} » but this is false: {seen_there or 'the page does not show it'}"
                        if played.places:
                            texts += f"\n{played.places}"
                        behind = reflex.hidden(played.last)
                        if behind:
                            texts += f"\nwhat the covered cells hide, known from what they have shown, and given to your function at every call: {behind[:1400]}. Read face and covered there: no memory of your own is needed for it."
                        if played.mind not in ("", "{}"):
                            texts += f"\nmemory held: {played.mind}"
                    except (asyncio.TimeoutError, PlaywrightError, SpaceError, ValueError, TypeError, KeyError) as exc:
                        told, texts, again = f"error: {(str(exc).splitlines() or [''])[0][:300] or 'too slow to answer'}", "", False
                    finally:
                        if patient:
                            taught = await duel.learned(thinker)
                            met.update(taught | {"facts": [*(met.get("facts") or []), *(taught.get("facts") or [])]})
                            met["told"] = told
                        await thinker.close()
                    self._emit("reflex", mission, "observed", {"idea": str(written.get("idea"))[:200], "result": told, "code": code[:6000]})
                    best = f"{told}\nThe page now reads: {texts}"
                    if not again:
                        break
                if told.split(", ", 1)[-1].startswith("done"):
                    self.habits.keep("reflex", place, goal, code, pause)
                elif written.get("learned"):
                    self.habits.failed("reflex", place, code)
                tries.append(f"<try>\n{code[:2600]}\n</try>\n<result>{best}</result>")
                if self._reflex_ended(told) or time.monotonic() > end:
                    break
            await writers.aclose()
            if self._reflex_ended(told) or time.monotonic() > end:
                break
        self._done.setdefault(mission.mission_id, []).append(f"a reflex played on the page: {told.split(', ', 1)[0]}. What a reflex says of itself proves nothing; the page then read: {best.split('The page now reads: ', 1)[-1][:500]}. Every gesture was decided by this function, read it to know what was touched: {code[:1600]}")
        return ToolResult(call, best or f"{told}. {' '.join(tries)[-600:]}", error=not best)

    async def _reached(self, mission: ComputerMission, goal: str, texts: str) -> tuple[bool, float, str]:
        try:
            shown, usage = await self._until(
                mission, self.model().structured(prompts.SHOWN_SYSTEM, f"<goal>{goal}</goal>\n<page>{texts}</page>", [], "shown", prompts.SHOWN_SCHEMA)
            )
        except ModelError:
            return False, 0.0, ""
        mission.usage.add(usage)
        quote = str(shown.get("quote") or "").strip()
        real = quote in {part.strip() for part in texts.split("|")} or len(quote) > 5 and quote in texts
        return bool(shown.get("shown")) and bool(quote) and real, float(shown.get("progress") or 0), str(shown.get("seen"))[:200]

    @staticmethod
    def _reflex_ended(told: str) -> bool:
        return told.split(", ", 1)[-1].startswith(("done", "stopped"))

    async def _write_duels(self, mission: ComputerMission, question: str, seen: dict[str, Any], learned: list[dict[str, Any]], met: dict[str, Any]) -> AsyncGenerator[dict[str, Any], None]:
        self._step(mission, "Écrit les règles du jeu et les vérifie")
        facts: list[dict[str, Any]] = []
        ready: asyncio.Queue[str] = asyncio.Queue()
        lines: list[asyncio.Task[None]] = []
        end = time.monotonic() + REFLEX_SECONDS

        async def checked(rules: str) -> Optional[str]:
            thinker = await self.mirror.new_page()
            try:
                return await duel.examined(thinker, rules, seen, facts)
            finally:
                await thinker.close()

        async def lineage(rules: str = "", fault: str = "") -> None:
            for _ in range(DUEL_ROUNDS):
                own = f"\n<your_rules>\n{rules[:24000]}\n</your_rules>\n<fault_found>{fault}</fault_found>\nFind why, and give only what you change." if rules else ""
                try:
                    text, usage = await self.model().written(prompts.DUEL_SYSTEM + prompts.DUEL_FORM, question + own, DUEL_PATIENCE)
                    mission.usage.add(usage)
                    given = str(written_reflex(text)["code"])
                    rules = duel.merged(rules, given) if rules else given
                    wrong = await checked(rules)
                except (ModelError, PlaywrightError) as exc:
                    self._emit("reflex", mission, "observed", {"idea": "rules", "result": str(exc)[:200], "code": ""})
                    continue
                self._emit("reflex", mission, "observed", {"idea": "rules", "result": wrong or "the rules hold", "code": rules[:9000]})
                if wrong is None:
                    ready.put_nowait(rules)
                    return
                fault = wrong

        def begin(rules: str = "", fault: str = "") -> None:
            lines.append(asyncio.create_task(lineage(rules, fault)))

        async def coming() -> Optional[str]:
            while ready.empty() and any(not line.done() for line in lines) and time.monotonic() < end:
                await asyncio.sleep(0.1)
            return None if ready.empty() else ready.get_nowait()

        try:
            old = [str(habit["code"]).split(duel.SEARCH_JS[:60])[0] for habit in learned]
            if not old:
                for _ in range(DUEL_WRITERS):
                    begin()
            while True:
                rules = old.pop(0) if old else await self._until(mission, coming())
                if rules is None:
                    return
                fault = await checked(rules)
                if fault is None:
                    met.clear()
                    yield {"code": f"{rules}\n{duel.SEARCH_JS}", "pause": 0.05, "idea": "rules written and checked, the best move is searched"}
                    facts.extend(met.get("facts") or [])
                    del facts[:-8]
                    fault = await checked(rules)
                    if fault is None and met.get("stuck"):
                        fault = f"in the middle of the game {met['stuck']}, while the page goes on. Position: {str(met.get('board'))[:600]}"
                    fault = fault or f"played on the page, it ended so: {met.get('told')}"
                    self._emit("reflex", mission, "observed", {"idea": "what the game taught", "result": fault[:600], "code": ""})
                begin(rules, fault)
                while len([line for line in lines if not line.done()]) < min(2, DUEL_WRITERS):
                    begin()
        finally:
            for line in lines:
                line.cancel()
            await asyncio.gather(*lines, return_exceptions=True)

    async def _write_reflexes(
        self, mission: ComputerMission, question: str, seen: dict[str, Any], tries: list[str], learned: list[dict[str, Any]], ready: Waiting
    ) -> AsyncGenerator[dict[str, Any], None]:
        for habit in learned:
            yield {"code": habit["code"], "pause": habit["pause"], "idea": "what already won here", "learned": True}

        async def one(slow: bool) -> None:
            try:
                if slow:
                    text, usage = await self.model().written(prompts.REFLEX_SYSTEM + prompts.REFLEX_FORM, question, REFLEX_PATIENCE, REFLEX_THOUGHT)
                    written = written_reflex(text)
                elif self.model().can_write:
                    text, usage = await self.model().written(prompts.REFLEX_SYSTEM + prompts.REFLEX_FORM, question)
                    written = written_reflex(text)
                else:
                    written, usage = await self.model().structured(prompts.REFLEX_SYSTEM, question, [], "reflex", prompts.REFLEX_SCHEMA)
                mission.usage.add(usage)
                thinker = await self.mirror.new_page()
                try:
                    wrong = await reflex.rehearse(thinker, str(written["code"]), seen)
                    ready.thought += slow and wrong is None
                    ready.put_nowait((written | {"slow": slow}, wrong))
                finally:
                    await thinker.close()
            except (ModelError, PlaywrightError) as exc:
                ready.put_nowait(exc)

        slow = [True] * REFLEX_THINKERS if self.model().can_ponder else []
        writers = [asyncio.create_task(one(late)) for late in [False] * REFLEX_WRITERS + slow]
        failed: list[ModelError] = []
        try:
            for _ in writers:
                item = await self._until(mission, ready.get())
                if isinstance(item, ModelError):
                    failed.append(item)
                if isinstance(item, (ModelError, PlaywrightError)):
                    continue
                written, wrong = item
                ready.thought -= bool(written.get("slow")) and wrong is None
                if wrong is None:
                    yield written
                    continue
                self._emit("reflex", mission, "observed", {"idea": str(written.get("idea"))[:200], "result": f"rehearsal: {wrong}", "code": str(written["code"])[:6000]})
                tries.append(f"<try>\n{str(written['code'])[:2600]}\n</try>\n<result>error before playing: {wrong}</result>")
            if len(failed) == len(writers):
                raise failed[0]
        finally:
            for writer in writers:
                writer.cancel()
            await asyncio.gather(*writers, return_exceptions=True)

    async def _video(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        action, at = str(call.args.get("action") or ""), call.args.get("at")
        if action in ("play", "pause", "seek"):
            moved = await self._until(mission, space.set_film(float(at) if action == "seek" or at is not None else None, {"play": True, "pause": False}.get(action)))
            self._step(mission, f"Vidéo : {'lecture' if action == 'play' else 'pause' if action == 'pause' else 'va'} à {moved['at']:.1f} s")
            told = f"the video is {'paused' if moved['paused'] else 'playing'} at {moved['at']:.1f} s of {moved['length']:.1f} s"
            if action == "seek" and self.sight is not None:
                seen = await self._until(mission, self.sight.describe(await space.film_picture(), str(call.args.get("question") or ""), "en"))
                self._done.setdefault(mission.mission_id, []).append(f"{told}; the picture shows: {seen}")
                told += f"\nThe picture: {seen}"
            return ToolResult(call, told)
        if action == "words":
            said = await self._film_words(mission, space)
            return ToolResult(call, said or "This video offers no subtitles and no transcript. Use scan to see what happens.", error=not said)
        if action not in ("scan", "find") or self.sight is None:
            return ToolResult(call, "action is words, find, scan, seek, play or pause", error=True)
        film = await self._until(mission, space.film())
        first, last = float(call.args.get("from") or 0), float(call.args.get("to") or film["length"] or 0)
        if last - first < 0.5:
            return ToolResult(call, "the length of this video is not known yet; play it, then scan", error=True)
        seen_whole = self._watched.get(mission.mission_id, ("", ""))
        if _EXPLAINS.search(fold(mission.instruction)) and seen_whole[0] == mission.url and last - first > 0.6 * float(film["length"] or 1):
            return ToolResult(call, f"You have already watched this film from end to end:\n{seen_whole[1]}\nWrite the explanation from these facts and their seconds, and call finish now.")
        if action == "find":
            return await self._find_in_film(mission, space, call, first, last)
        spoken = await self._film_words(mission, space) if _EXPLAINS.search(fold(mission.instruction)) else ""
        if spoken:
            return ToolResult(call, f"{spoken}\nThe words say what the pictures only show: write the explanation from them, with their times, in your own words, and call finish.")
        self._step(mission, f"Parcourt la vidéo de {first:.0f} à {last:.0f} s")
        asked = str(call.args.get("question") or "").strip()
        if not asked or _GESTURES.search(fold(asked)):
            asked = "What are the hands or the people doing with what they hold, and where on the body or in the place? One sentence."
        looks: list[tuple[float, asyncio.Task[str]]] = []
        try:
            for index in range(SCAN_FRAMES):
                moment = first + (last - first) * (index + 0.5) / SCAN_FRAMES
                await self._until(mission, space.set_film(moment, False))
                looks.append((moment, asyncio.create_task(self.sight.describe(await space.film_picture(), asked, "en"))))
            lines = [f"{moment:.1f} s: {await self._until(mission, look)}" for moment, look in looks]
        finally:
            for _, look in looks:
                look.cancel()
            await asyncio.gather(*(look for _, look in looks), return_exceptions=True)
        if last - first > 0.6 * float(film["length"] or 1):
            self._watched[mission.mission_id] = (mission.url, "\n".join(lines))
        self._done.setdefault(mission.mission_id, []).append("scanned the video: " + " / ".join(lines)[:1600])
        return ToolResult(call, "\n".join(lines) + "\nTo stop on one moment, seek to it and check its picture. To explain what happens, keep to these facts and their seconds: where they do not tell a detail, say so instead of filling it in from what is usually done. This was the whole part you asked for: write the explanation and call finish.")

    async def _film_words(self, mission: ComputerMission, space: MissionSpace) -> str:
        if mission.mission_id not in self._heard or self._heard[mission.mission_id][0] != mission.url:
            self._step(mission, "Lit les paroles de la vidéo")
            wrong = ""
            try:
                rows = await self._until(mission, space.film_words())
            except PlaywrightError as exc:
                rows, wrong = [], (str(exc).splitlines() or [""])[0][:200]
            self._emit("film_words", mission, "observed", {"lines": len(rows), "error": wrong})
            told = "\n".join(f"{int(at) // 60}:{int(at) % 60:02d} {said}" for at, said in rows)[:9000]
            self._heard[mission.mission_id] = (mission.url, told)
            if told:
                self._done.setdefault(mission.mission_id, []).append(f"the engine read every word spoken in the video {mission.url}, with their times")
        told = self._heard[mission.mission_id][1]
        return f"Words spoken in the video, with their times:\n{told}" if told else ""

    async def _find_in_film(self, mission: ComputerMission, space: MissionSpace, call: ToolCall, first: float, last: float) -> ToolResult:
        assert self.sight is not None
        what = str(call.args.get("question") or "").strip()
        if not what:
            return ToolResult(call, "question is needed: what must be seen in the picture, in English", error=True)
        self._step(mission, f"Cherche dans la vidéo, de {first:.0f} à {last:.0f} s")

        async def pictures(moments: list[float]) -> list[tuple[float, Any]]:
            kept: list[tuple[float, Any]] = []
            for moment in moments:
                await self._until(mission, space.set_film(moment, False))
                one = await asyncio.to_thread(opened, await space.film_picture())
                if not tells_nothing(one, kept[-1][1] if kept else None):
                    kept.append((moment, one))
            return kept

        async def looked(kept: list[tuple[float, Any]]) -> tuple[list[tuple[float, str]], list[float]]:
            told: list[tuple[float, str]] = []
            good: list[float] = []
            for start in range(0, len(kept), 4):
                part = kept[start : start + 4]
                said = await self._until(mission, self.sight.describe(sheet([one for _, one in part]), ASK.format(count=len(part), what=what), "en"))
                texts, numbers = read_sheet(said, len(part))
                told += [(moment, text) for (moment, _), text in zip(part, texts)]
                good += [part[number][0] for number in numbers]
            return told, good

        count = int(max(24, min(FILM_PICTURES, (last - first) / 2.0)))
        step = (last - first) / count
        told, good = await looked(await pictures([first + step * (i + 0.5) for i in range(count)]))
        sure: list[tuple[float, str]] = []
        for moment in good[:6]:
            await self._until(mission, space.set_film(moment, False))
            seen = await self._until(mission, self.sight.describe(await space.film_picture(), f"Does this picture show {what}? Answer yes or no first, then say what it shows in one sentence.", "en"))
            if seen.strip().lower().startswith("yes"):
                sure.append((moment, seen.strip()[:160]))
        story = "; ".join(f"{moment:.0f} s {text}" for moment, text in told if text)
        if not sure:
            self._done.setdefault(mission.mission_id, []).append(f"searched the film for {what}, not found. What it shows: {story[:1500]}")
            return ToolResult(call, f"Not seen for sure. What the film shows: {story[:3000]}\nTry find again with other words or on a shorter part, from and to.")
        began = sure[0][0]
        if step > 1.5:
            before = [began - step * share for share in (0.75, 0.5, 0.25) if began - step * share > first]
            _, earlier = await looked(await pictures(before))
            began = min([began, *earlier])
        shown = min(sure, key=lambda one: one[0])[0]
        await self._until(mission, space.set_film(shown, False))
        fact = f"{what}: first seen about {began:.1f} s, surely at " + ", ".join(f"{moment:.1f} s ({seen})" for moment, seen in sure[:4])
        self._done.setdefault(mission.mission_id, []).append(f"searched the whole film with the eye. {fact}. The video is now paused at {shown:.1f} s")
        return ToolResult(call, f"{fact}\nThe video is now paused at {shown:.1f} s. The rest of the film: {story[:1800]}\nIf this is the right moment, play from there or finish.")

    async def _save_page(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        if not mission.url.startswith("http"):
            return ToolResult(call, NO_PAGE, error=True)
        path = self.files.place(str(call.args.get("path") or ""))
        if path.suffix.lower() not in (".pdf", ".png", ".jpg"):
            return ToolResult(call, "path ends with .pdf, .png or .jpg", error=True)
        if path.exists() and not self.files.is_mine(path):
            path = self.files.free(path)
        self._step(mission, f"Enregistre la page dans « {path.name} »")
        moves = self.files.prepare(path)
        await self._until(mission, space.keep_page(path))
        told = f"{self.files.written(path, moves)}, from {mission.url}"
        self._touched.setdefault(mission.mission_id, []).append(path)
        self._done.setdefault(mission.mission_id, []).append(f"saved the page: {told}")
        return ToolResult(call, f"{told}\n{structure(path, 900)}")

    async def _convert(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        path = self._file(space, str(call.args.get("path") or ""))
        wanted = str(call.args.get("to") or "").strip()
        kind = wanted.rsplit(".", 1)[-1].lower()
        if kind not in MADE:
            return ToolResult(call, f"to is one of {', '.join(sorted(MADE))}, or a file name that ends with one of them", error=True)
        if not path.is_file():
            return ToolResult(call, f"no file at {self.files.show(path)}", error=True)
        target = self.files.place(wanted) if "/" in wanted else path.with_name(wanted if "." in wanted else f"{path.stem}.{kind}")
        await self._may_read(mission, space, path)
        self._step(mission, f"Convertit « {path.name} » en {kind}")
        with tempfile.TemporaryDirectory(prefix="ssme-convert-") as folder:
            made = await self._until(mission, self.office.convert(path, kind, Path(folder)))
            if target.exists() and not self.files.is_mine(target):
                target = self.files.free(target)
            moves = self.files.prepare(target)
            shutil.copyfile(made, target)
        told = self.files.written(target, moves)
        self._touched.setdefault(mission.mission_id, []).append(target)
        self._done.setdefault(mission.mission_id, []).append(f"converted {self.files.show(path)}: {told}")
        return ToolResult(call, f"{told}\nIt holds:\n{self._shown(target)[:1500]}")

    async def _as_people_see(self, mission: ComputerMission) -> str:
        if self.sight is None:
            return ""
        told: list[str] = []
        touched = [p for p in dict.fromkeys(self._touched.get(mission.mission_id, [])) if p.is_file()]
        for path in [p for p in touched if p.suffix.lower() in IWORK][-2:]:
            for number, picture in enumerate(await asyncio.to_thread(iwork_pictures, path), 1):
                try:
                    seen = await self._until(mission, self.sight.describe(picture, HOW_IT_LOOKS, "en"))
                except (ModelError, OSError, ValueError, asyncio.TimeoutError) as exc:
                    seen = f"could not be displayed: {str(exc)[:120]}"
                told.append(f"{self.files.show(path)}, picture {number} as people see it: {seen}")
        if not self.office.ready():
            return "\n".join(told)
        for path in [p for p in touched if p.suffix.lower() in OFFICE][-2:]:
            name = self.files.show(path)
            try:
                if path.suffix.lower() == ".xlsx":
                    values = await self._until(mission, self.office.values(path))
                    told.append(f"{name}, values once computed: {json.dumps(values, ensure_ascii=False, default=str)[:2600]}")
                exact = await asyncio.to_thread(self._words_inside, path)
                numbers = changed_pages(self._forms_before.get(mission.mission_id, {}).get(name, ""), path)
                for number in numbers:
                    for picture in await self._until(mission, self.office.pages(path, number - 1, 1)):
                        seen = await self._until(mission, self.sight.describe(picture, HOW_IT_LOOKS, "en"))
                        told.append(f"{name}, page {number} as people see it: {only_looks(seen, exact)}")
            except (FileTrouble, ModelError, OSError, ValueError, asyncio.TimeoutError) as exc:
                told.append(f"{name} could not be displayed: {str(exc)[:120]}")
        return "\n".join(told)

    def _words_inside(self, path: Path) -> str:
        try:
            return read_text(path, 60000)
        except (Unreadable, OSError, ValueError):
            return ""

    async def _see_screen(self, mission: ComputerMission) -> None:
        if self.on_hand is None or self.sight is None:
            self._reply(mission, "Je n'ai pas d'yeux sur ton écran pour l'instant.")
            return
        language = tongue(mission.instruction) or "fr"
        told = await self.on_hand({"do": "screen"})
        if not told.get("ok"):
            if told.get("why") == "screen":
                self._emit("right_missing", mission, "system", {"right": "eyes", "say": SCREEN_FIRST})
                self._reply(mission, SCREEN_FIRST)
            else:
                self._reply(mission, "Je n'arrive pas à voir ton écran.")
            return
        said = fold(mission.instruction)
        wanted = re.search(r"(\d{1,3}) ?(s\b|sec|minute)", said)
        length = float(wanted[1]) * (60 if wanted and wanted[2] == "minute" else 1) if wanted else (12.0 if _FOLLOWS.search(said) else 0.0)
        self._step(mission, "Regarde ton écran, sans rien envoyer hors du Mac")
        self._doing(mission, "reading")
        seen: list[tuple[float, str]] = []
        started = time.monotonic()
        while told.get("ok"):
            at = time.monotonic() - started
            seen.append((at, await self._until(mission, self.sight.describe(base64.b64decode(str(told["image"])), "" if length else mission.instruction, language))))
            if time.monotonic() - started >= min(length, FOLLOW_AT_MOST):
                break
            await self._until(mission, asyncio.sleep(1.0))
            told = await self.on_hand({"do": "screen"})
        answer = seen[0][1] if len(seen) == 1 else await self._until(mission, self.sight.gather(seen, mission.instruction, language))
        self._reply(mission, plain_sentences(answer), private=True)

    def _to_be_made(self, said: str, again: bool = False) -> list[Path]:
        found = []
        for match in re.finditer(r"(?<![\w:/.])(?:~/|/)[^\n\"«»]{3,300}?\.(?:docx|xlsx|pptx|pdf|html?|txt|csv|md|json|numbers|pages|key|odt|ods|odp|rtf)\b", said):
            path = Path(str(self.files.home) + match[0][1:] if match[0].startswith("~") else match[0])
            if self.files.home in path.parents and path.parent.is_dir() and (not path.exists() or again and self.files.is_mine(path)):
                found.append(path)
        return list(dict.fromkeys(found))[:4]

    async def _program(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        code = str(call.args.get("code") or "")
        paths = [self._file(space, name) for name in several(call.args.get("files"))] or [p for p in self._named_files(mission.instruction) if not self._is_to_be_used(mission, p)] or self._to_be_made(mission.instruction)
        if not code.strip():
            return ToolResult(call, "code is empty", error=True)
        self._looked.add(mission.mission_id)
        if any(self._is_to_be_used(mission, path) for path in paths):
            return ToolResult(call, USE_IT, error=True)
        paths = self._with_its_project(paths)
        for path in paths:
            await self._may_read(mission, space, path)
        for path in paths:
            for one in project_files(path).values() if path.is_dir() else [path]:
                self._remember_as_it_was(mission, one)
        self._step(mission, f"Travaille sur {', '.join(f'« {p.name} »' for p in paths)}" if paths else "Fait un calcul")
        made = await Workshop(self.files).run(code, paths)
        if not made.ok:
            return ToolResult(call, f"The program failed and nothing was changed:\n{made.said[-3000:]}", error=True)
        told = [made.said.strip()] if made.said.strip() else []
        self._touched.setdefault(mission.mission_id, []).extend([*made.changed, *made.created])
        if made.changed or made.created:
            self._done.setdefault(mission.mission_id, []).append(f"this program ran without error: {code[:1500]}")
        for path in [*made.changed, *made.created][:12]:
            told.append(f"{'changed' if path in made.changed else 'created'}: {self.files.show(path)}, checked on the disk. It holds:\n{self._shown(path)}")
            self._done.setdefault(mission.mission_id, []).append(f"{'changed' if path in made.changed else 'created'} {self.files.show(path)} with a program that printed: {made.said.strip()[:300]}")
        sounds = [p for p in paths if p.suffix.lower() in SOUNDS and p not in made.changed]
        for path in [p for p in [*made.created, *made.changed] if p.suffix.lower() in SOUNDS and sounds][:3]:
            heard = "; ".join(await asyncio.to_thread(placed, path, sounds))
            told.append(f"Heard by comparing the sounds, dB against the original: {heard}. Check that each one is where the task wants it, at the level it wants.")
            self._done[mission.mission_id].append(f"heard by comparing the sounds, dB against the original: {heard}")
        if made.side_effects:
            effects = "; ".join(made.side_effects)
            told.append(f"Side effects noticed by comparing with the file before: {effects}. Put back what the task did not ask to change.")
            self._done[mission.mission_id].append(f"compared with the file before: {effects}")
        if not made.changed and not made.created:
            told.append("No file was changed.")
            self._done.setdefault(mission.mission_id, []).append(f"ran a program that printed: {made.said.strip()[:900]}")
        return ToolResult(call, "\n".join(told)[:9000])

    def _with_its_project(self, paths: list[Path]) -> list[Path]:
        if len(paths) == 0 or any(p.is_dir() for p in paths):
            return paths
        homes = {p.parent for p in paths if p.suffix.lower() in PROGRAMS and self.files.home in p.parents and len(p.parent.relative_to(self.files.home).parts) > 1}
        if len(homes) != 1:
            return paths
        home = homes.pop()
        try:
            project_files(home)
        except FileTrouble:
            return paths
        return [home, *(p for p in paths if home not in p.parents)]

    def _file_for(self, mission: ComputerMission, app: str) -> Optional[Path]:
        work = self._work_asked(mission)
        if work is not None and fold(str(work["app"])) == fold(app):
            return Path(work["path"])
        if not any(fold(named) in fold(app) or fold(app) in fold(named) for named in apps_named_in(mission.instruction)):
            return None
        made = {str(path) for path in self._to_be_made(mission.instruction)}
        held = [path for path in paths_in(mission.instruction, self.files.home) if path.is_file() and path.suffix.lower() in _DOCUMENTS and str(path) not in made and not self.files.is_mine(path)]
        return held[0] if len(set(held)) == 1 else None

    def _is_to_be_used(self, mission: ComputerMission, path: Path) -> bool:
        return path.suffix.lower() in (".html", ".htm") and path.is_file() and not self.files.is_mine(path) and not reworks(mission.instruction)

    def _remember_as_it_was(self, mission: ComputerMission, path: Path) -> None:
        kept = self._as_they_were.setdefault(mission.mission_id, {})
        name = self.files.show(path) if self.files.home in path.parents else path.name
        if name in kept or not path.is_file():
            return
        self._forms_before.setdefault(mission.mission_id, {})[name] = structure(path, 60000) if path.suffix.lower() == ".pptx" else ""
        kept[name] = self._form_of(path)

    @staticmethod
    def _form_of(path: Path) -> str:
        try:
            return structure(path, 2600) if path.suffix.lower() in SOUNDS else f"{read_text(path, 1800)}\n{structure(path, 2600)}"
        except (Unreadable, OSError, ValueError):
            return f"{path.stat().st_size} bytes"

    def _shown(self, path: Path) -> str:
        try:
            made = structure(path, 2600)
            if path.suffix.lower() in SOUNDS:
                return made
            return f"{read_text(path, 900)}\n{made}" if made else self.files.read(path)[:1800]
        except (Unreadable, FileTrouble, OSError, ValueError):
            return f"{path.stat().st_size} bytes"

    async def _until_unlocked(self, mission: ComputerMission) -> None:
        assert self.on_hand is not None
        told = False
        while (await self.on_hand({"do": "locked"})).get("locked") is True:
            if not told and mission.url.startswith("http") and mission.mission_id not in self._shut_out:
                self._shut_out.add(mission.mission_id)
                raise ValueError("The Mac is locked, so its applications cannot be used now. If the page in front of you is enough for this task, go on there with computer and the tools of the page. If an application is truly needed, call mac_app again and it will wait.")
            if not told:
                told = True
                self._step(mission, "Attend que le Mac soit déverrouillé")
                self._emit("mac_locked", mission, "observed", {"say": "The Mac is locked: applications wait until it is unlocked."})
            await self._until(mission, asyncio.sleep(self.lock_beat))
        if told:
            self._emit("mac_unlocked", mission, "observed", {})

    async def _mac_app(self, mission: ComputerMission, space: MissionSpace, args: dict[str, str]) -> str:
        if self.on_hand is None:
            raise ValueError("The SSME application is not running, so Mac applications cannot be used now.")
        args = {**args, **_SAME_GESTURE.get(args["action"], {})}
        action, name = args["action"], args.get("app", "").strip()
        if action in ("fill", "type", "write") and not re.search(r"[\n\t]", args.get("text", "")) and re.search(r"\\[nt]", args.get("text", "")):
            args = {**args, "text": args["text"].replace("\\t", "\t").replace("\\n", "\n")}
        if action == "key" and as_keys(args.get("text", "")):
            args = {**args, "text": as_keys(args["text"])}
        if action == "wait":
            await self._until(mission, asyncio.sleep(1.5))
            action = args["action"] = "see"
        if action not in APP_ORDERS:
            raise ValueError(f"There is no action {action}, and nothing was done. The actions are {', '.join(APP_ORDERS)}. To change what cells of a table hold, use fill with ref the first cell, such as A5, and the new values: they take the place of the old ones.")
        if action == "see":
            looks = self._app_looks.setdefault(mission.mission_id, Counter())
            looks[name] += 1
            if looks[name] > 2:
                raise ValueError("You have looked at this window several times in a row and it does not change by itself. Act now: press, type, use a menu or a key; or, if what was asked is in the window, call finish.")
        elif name:
            self._app_looks.get(mission.mission_id, Counter()).pop(name, None)
        if action == "list":
            self._step(mission, "Regarde les applications installées")
            told = await self.on_hand({"do": "list"})
            if not told.get("ok"):
                raise ValueError(str(told.get("why")))
            self._apps.setdefault(mission.mission_id, {})["installed"] = [str(x) for x in told.get("lines", [])]
            return "Installed on this Mac:\n" + "\n".join(str(x) for x in told.get("lines", []))[:6000]
        if not name:
            raise ValueError("Give the name of the application.")
        found = await self.on_hand({"do": "find", "app": name})
        if not found.get("ok"):
            theirs = [str(row["app"]) for row in (await self.on_hand({"do": "theirs"})).get("windows", [])] if self.hand_points() else []
            shown = next((app for app in theirs if fold(app) == fold(name)), "")
            place = self.files.doorway(name)
            if place is not None and place.is_dir():
                raise ValueError(f"{name} is a place of this Mac, not an application: open it with the files tool, action open, path {'Trash' if place.name == '.Trash' else self.files.show(place)}.")
            if not shown:
                self._lost_app.add(mission.mission_id)
            raise ValueError(
                f"{shown} is a window on the screen of the person: use person_screen, read then click, with app {shown}." if shown
                else f"{found.get('why')}. Never try other applications in its place: do the work without it, or finish as blocked and name what is missing."
            )
        if found.get("locked") is True:
            await self._until_unlocked(mission)
        identity = str(found["id"])
        if _TAKES_THE_SCREEN.search(identity):
            raise ValueError(f"{found['name']} takes the whole screen of the person: it is never opened, closed or used here. For a picture of the screen use mac_system.")
        if action == "open" and mission.mission_id in self._lost_app and fold(str(found["name"])) not in fold(mission.instruction) and not _MAKERS.search(identity):
            raise ValueError(f"The application they named is not here and {found['name']} is not what they asked for: it stays closed. Finish as blocked and name what is missing.")
        if action == "open" and PERSONAL_APPS.search(identity) and not self._speaks_of(mission, str(found["name"]), identity):
            raise ValueError(f"The person did not speak of {found['name']}, which holds their own life, so it stays closed.")
        if action == "open":
            await self._my_turn(mission, identity)
        mission.app = str(found["name"])
        if found.get("icon"):
            self.app_icons[mission.app] = base64.b64decode(str(found["icon"]))
        if self.model().public_only and _NEVER_SHOWN.search(identity):
            raise ValueError("This application holds the money or the browsing of the person and the trial model may not receive it. Finish as blocked and say so.")
        if self.model().public_only and PERSONAL_APPS.search(identity) and (mission.mission_id, name) not in self._veils:
            self._veils[(mission.mission_id, name)] = await asyncio.to_thread(Veil, identity, mission.instruction)
        veil = self._veils.get((mission.mission_id, name))
        if not (await self.on_hand({"do": "allowed"})).get("allowed"):
            await self._be_allowed(mission)
        known = self._apps.setdefault(mission.mission_id, {})
        if action == "play":
            return await self._play_a_passage(mission, name, str(found["name"]), args)
        if action == "tap" and not args.get("ref") and self._blind_until > time.monotonic() and known.get(name):
            raise ValueError("You have no eyes on this window now, so a click by its place would fall anywhere. Press by name something the list holds, or use the menu, a key, a row to select.")
        if action in ("press", "write", "select") or action == "tap" and args.get("ref") and not re.fullmatch(r"[A-Za-z]{1,2}\d{1,4}", args["ref"].removeprefix("a") if args["ref"][:1] == "a" and args["ref"][1:].isdigit() else args["ref"]):
            if not known.get(name):
                known[name] = self._read(mission, name, await self.on_hand({"do": "see", "app": name}))
            seen = self._app_views.get(mission.mission_id, {}).get(name) or known.get(name, [])
            ref, line = aim(seen, known.get(name, []), args.get("ref", ""), args.get("text", "") if action in ("press", "select", "tap") else "")
            args = {**args, "ref": ref}
        else:
            line = ""
        label = line.split("«", 1)[-1].split("»", 1)[0] if line else args.get("text", "")
        if action in ("press", "tap", "select") and line and passages.ASKS.search(fold(mission.instruction)) and (chorus := passages.refrain(known.get(name, []))) is not None:
            if any(ref == args.get("ref") for ref, _ in passages.sung(known[name])):
                return await self._play_a_passage(mission, name, str(found["name"]), {"ref": chorus.first, "text": chorus.after})
        gate = label_gate(label.rsplit(">", 1)[-1]) if action in ("press", "menu", "tap") else None
        if action in ("press", "tap") and re.fullmatch(r"(replace|remplacer|reemplazar|substituir|overwrite|ecraser)", fold(label).strip()) and not asked_for(mission.instruction, "delete"):
            raise ValueError("A document of that name already exists and it may be the person's: never replace it. Press Cancel and give another name, such as the same one followed by 2.")
        if gate is not None and gate.category == "delete" and is_keypad(known.get(name, [])):
            gate = None
        gate = gate or self._goes_out(identity, action, label if line else "", args.get("text", ""))
        if veil is not None:
            erases = gate is not None and gate.category == "delete"
            if erases or action == "key" and re.search(r"delete|backspace|cmd\+x", args.get("text", "").lower()) or not known.get(name):
                known[name] = self._read(mission, name, await self.on_hand({"do": "see", "app": name})) if action not in ("open", "see", "quit") else known.get(name, [])
            if not veil.allows(action, args.get("text", ""), line, known.get(name, []), erases):
                raise ValueError(UNSEEN)
        if gate is not None and not (gate.category in ("submit", "delete", "share") and asked_for(mission.instruction, gate.category)):
            written = self._app_last.get((mission.mission_id, name), "")
            await self._agreed(mission, space, gate.category, f"« {gate.label} » dans {found['name']}" + (f" : {written[:300]}" if written else ""))
        said = {"open": "Ouvre", "see": "Regarde", "press": "Appuie sur", "select": "Choisit dans", "write": "Écrit dans", "key": "Tape dans", "menu": "Choisit dans", "save": "Enregistre depuis", "quit": "Ferme", "tap": "Clique dans", "type": "Écrit dans", "fill": "Remplit le tableau dans", "drag": "Glisse dans", "scroll": "Fait défiler"}
        self._step(mission, f"{said.get(action, action)} {found['name']}" + (f" « {label[:60]} »" if label and action in ("press", "menu", "tap") else ""), gate.category if gate else "")
        if action == "save":
            return await self._save_there(mission, space, name, args.get("text", "").strip())
        given = ""
        if action == "open" and not args.get("text") and identity != MAC_SETTINGS and name not in known and (one := self._file_for(mission, str(found["name"]))) is not None:
            args, given = {**args, "text": str(one)}, f"[engine] {found['name']} was opened with the file the person named, {one.name}.\n"
        if action == "open" and args.get("text") and identity != MAC_SETTINGS:
            path = self._file(space, args["text"])
            await self._may_read(mission, space, path)
            self._remember_as_it_was(mission, path)
            args = {**args, "text": str(await asyncio.to_thread(self._on_my_desk, mission, path))}
        if action == "key" and (mission.mission_id, name) in self._app_kept and re.fullmatch(r"cmd\+s", args.get("text", "").lower().replace(" ", "")) and await self._keep(mission, name):
            return f"Saved by the engine itself as {self.files.show(Path(self._app_kept[(mission.mission_id, name)]))}. It is done again after each change: do not save again. For another folder or name use save."
        in_table = action == "type" and any(line.startswith("[Table]") for line in known.get(name, []))
        if in_table and re.match(r"(?i)\s*(tab|return|enter|down|right)\s*(\n|\t|$)", args.get("text", "")):
            raise ValueError("Nothing was written: type writes these words as they are. Use fill, with ref the exact name of the first cell, such as A5: a tab goes to the next cell and a new line to the next row.")
        if in_table and re.search(r"(^|\s)=\s*\w+\(|^\s*=", args.get("text", "")):
            raise ValueError("Nothing was written: a formula goes in its own cell. Use fill, with ref the exact name of the cell, such as B6, and the formula as text: it takes the place of what the cell holds. If the formula editor is open, press Cancel first.")
        if action == "type":
            said = " ".join(fold(args.get("text", "")).split())
            typed = self._app_typed.setdefault(mission.mission_id, {}).setdefault(name, [])
            if len(said) > 14 and any(said in earlier or earlier in said and len(earlier) > 14 for earlier in typed):
                raise ValueError("You already wrote this in this window, and it is there. Read the window or look at its picture; never write it twice. To correct a text, select it first, then write.")
            typed.append(said)
        elif action == "key" and re.search(r"cmd\+(a|z)|delete|backspace", args.get("text", "").lower()) or action in ("open", "quit"):
            self._app_typed.get(mission.mission_id, {}).pop(name, None)
        order: dict[str, Any] = {"do": action, **{k: v for k, v in args.items() if k not in ("action", "share")}}
        told = await self._typed(name, order, known.get(name, [])) or await self.on_hand(order)
        if not told.get("ok") and line and order.get("ref") and re.search(r"has no place on the screen|no such ref|this control is gone", str(told.get("why") or "")):
            fresh = await self.on_hand({"do": "see", "app": name})
            twin = next((row.split(" ", 1)[0] for row in readable(fresh.get("lines", [])) if " " in row and row.split(" ", 1)[1].split("» =")[0] == line.split(" ", 1)[1].split("» =")[0]), "")
            if twin:
                told = await self.on_hand({**order, "ref": twin})
            elif fresh.get("ok"):
                known[name] = self._read(mission, name, fresh)
                raise ValueError(f"This control is gone, the window changed since your last look. The window now:\n{chr(10).join(known[name])[:4000]}")
        if told.get("why") == "single":
            if not any(fold(known_as) in fold(mission.instruction) for known_as in (name, str(found["name"]))):
                raise ValueError("The person is using this application, which has a single window, and did not name it. Do the work another way.")
            told = await self.on_hand({**order, "share": True})
        if told.get("why") == "busy":
            raise ValueError("The person is working in this application at this moment, so you waited and left it alone. Try once more, or finish and say that you will do it when they have finished.")
        if not told.get("ok"):
            raise ValueError(self._why(mission, name, told))
        loose = self._app_unsaved.setdefault(mission.mission_id, set())
        (loose.add if told.get("unsaved") and action != "quit" else loose.discard)(name)
        if len(told.get("at") or []) == 2:
            self._app_at[mission.mission_id] = (float(told["at"][0]), float(told["at"][1]))
        if action in ("write", "type", "fill"):
            self._app_written.setdefault(mission.mission_id, set()).add(name)
            if told.get("unsaved") and len(args.get("text", "")) > 3 and (mission.mission_id, name) not in self._app_kept:
                await self._keep(mission, name)
        if action in ("open", "quit") and name in self._open_apps:
            self._open_apps.remove(name)
        if action == "open":
            self._open_apps.append(name)
        if action in ("write", "type", "fill"):
            self._app_last[(mission.mission_id, name)] = args.get("text", "")
            self._app_wrote.setdefault((mission.mission_id, name), []).append(args.get("text", ""))
        if veil is not None:
            veil.did(action, known.get(name, []))
            if action in ("write", "type", "fill"):
                veil.wrote(args.get("text", ""))
        before, known[name] = known.get(name, []), self._read(mission, name, told)
        for beat in (*self.app_beats, 1.5) if action == "open" and known[name] else ():
            if any(row.startswith("[") for row in known[name]):
                break
            await self._until(mission, asyncio.sleep(beat))
            known[name] = self._read(mission, name, await self.on_hand({"do": "see", "app": name})) or known[name]
        if passages.ASKS.search(fold(mission.instruction)) and mission.mission_id not in self._passages and passages.plays(known[name], mission.instruction) and (asked := passages.refrain(known[name])) is not None:
            self._passages.add(mission.mission_id)
            return await self._play_a_passage(mission, name, str(found["name"]), {"ref": asked.first, "text": asked.after})
        same = action not in ("open", "quit") and passages.lasting(before) == passages.lasting(known[name])
        repeats = self._app_repeats.setdefault(mission.mission_id, Counter())
        for beat in self.app_beats if same and action in ("press", "select", "menu", "key", "type", "fill", "tap") and not repeats[name] else ():
            await self._until(mission, asyncio.sleep(beat))
            known[name] = self._read(mission, name, await self.on_hand({"do": "see", "app": name})) or before
            same = before == known[name]
            if not same:
                break
        on_show = ""
        if veil is None and (odd := sample_content(before, known[name])):
            on_show = f"[engine] What has just appeared holds none of the figures of the table in this window: {'; '.join(odd[:4])}. It is sample content of the application, made without their data. Take it away with cmd+z, think of what must be selected first so that it takes the whole table, and do it again.\n"
        if action == "open" and mission.brief is not None and mission.brief.where == "show" and identity != MAC_SETTINGS and name not in self._on_show.get(mission.mission_id, set()):
            self._for_their_eyes[mission.mission_id] = name
            if args.get("text"):
                self._file_shown[mission.mission_id] = Path(args["text"])
            on_show = "[engine] This window stays unseen while you work. It comes to the screen of the person when you call finish, or as soon as you explain with say. Get it ready: what they asked to see or hear must be open, selected or playing in it.\n"
        self._note_window(mission, found["name"], action, label, known[name])
        if veil is None and action not in ("open", "quit") and self.hand_types() and _SAVE_PANEL.search("\n".join(known[name])):
            wanted = next(iter(self._to_be_made(mission.instruction, again=True)), None)
            if wanted is not None:
                return f"[engine] The window that asks where to save was answered for you. {await self._save_there(mission, space, name, str(wanted))}"
            if await self._keep(mission, name):
                return f"[engine] The window that asks where to save was answered for you: the document is {self._app_kept.get((mission.mission_id, name), '')}."
        if action != "quit":
            on_show += passages.screening(before, known[name])
        chorus = passages.refrain(known[name]) if passages.ASKS.search(fold(mission.instruction)) else None
        if chorus is not None:
            on_show += (
                f"[engine] The lines of the song that come back, so its refrain, run from {chorus.first} « {chorus.words[0][:60]} » to « {chorus.words[-1][:60]} »; the line after it is {chorus.after}. "
                f"If this is the right song: action play, ref {chorus.first}, text {chorus.after}, and it stops by itself at the end.\n"
            )
        ready = next((line for line in known[name] if line.endswith(HAS_KEYBOARD) and re.match(r"a\d+ (TextArea|TextField|ComboBox|SearchField)", line)), "")
        if action != "quit":
            states = self._app_states.setdefault(mission.mission_id, {}).setdefault(name, set())
            repeats[name] = repeats[name] + 1 if (state := "\n".join(passages.lasting(known[name]))) in states else 0
            states.add(state)
        note = "" if not same or action in ("see", "scroll") and self.hand_points() else APP_TAP if self.hand_points() and action == "press" else APP_SAME
        if action in ("tap", "press") and re.match(r"a\d+ StaticText «", line) and (same or repeats[name]):
            note = f"[engine] « {label[:80]} » is a sentence written in the window, not a button: clicking it does nothing. Do what it says, on the things it speaks of, or take back what led here and choose another road.\n"
        if repeats[name] >= GIVE_UP_AFTER:
            raise ValueError(
                f"{found['name']} has not changed for {repeats[name]} actions: it keeps coming back to windows already seen, closing and opening it included. "
                "Take a road never tried here, or finish as blocked, saying on which window it stopped."
            )
        if action != "quit" and any(row.endswith(HAS_KEYBOARD) and re.match(r"a\d+ (DateTimeArea|DateField|TimeField) ", row) for row in known[name]):
            note += "[engine] The cursor is in a date: type the whole of it at once, such as 2026-12-26 12:30, and it replaces the old one.\n"
        if ready and action not in ("type", "write"):
            note += f"[engine] The cursor is already in {ready.split(' «')[0]}: type writes there at once, no click is needed.\n"
        return f"{on_show}{given}{note}{chr(10).join(known[name])[:6000] or 'done'}"

    async def _play_a_passage(self, mission: ComputerMission, name: str, called: str, args: dict[str, str]) -> str:
        assert self.on_hand is not None
        hand = self.on_hand
        first, after = args.get("ref", "").strip(), args.get("text", "").strip()
        if not re.fullmatch(r"a\d+", first) or not re.fullmatch(r"a\d+", after):
            raise ValueError("Give in ref the first line of the passage and in text the ref of the line that follows its end, both as the list writes them.")
        self._step(mission, f"Joue un passage dans {called}")

        async def go(ref: str) -> tuple[float, list[str]]:
            told = await self._until(mission, hand({"do": "press", "app": name, "ref": ref}))
            if not told.get("ok") and "outside" in str(told.get("why")):
                told = await self._until(mission, hand({"do": "act", "app": name, "ref": ref, "action": "AXPress"}))
            if not told.get("ok"):
                raise ValueError(str(told.get("why")))
            await self._until(mission, asyncio.sleep(self.app_beats[0] if self.app_beats else 0.4))
            rows = readable((await self._until(mission, hand({"do": "see", "app": name}))).get("lines", []))
            at = passages.position(rows)
            if at is None:
                raise ValueError("This window shows no position of the song, so its passages cannot be timed.")
            return at, rows

        end, rows = await go(after)
        begin, rows = await go(first)
        if end <= begin:
            raise ValueError("The line after the end comes before the first line: give the passage in its order.")
        now, limit, moved = begin, time.monotonic() + PASSAGE_SECONDS, time.monotonic()
        while now < end and time.monotonic() < limit:
            await self._until(mission, asyncio.sleep(PASSAGE_BEAT))
            rows = readable((await self._until(mission, hand({"do": "see", "app": name}))).get("lines", []))
            at = passages.position(rows)
            if at is not None and at > now:
                now, moved = at, time.monotonic()
            elif time.monotonic() - moved > 8:
                break
        played = now >= end
        button = passages.stop_button(rows)
        stopped = bool(button) and bool((await self._until(mission, hand({"do": "press", "app": name, "ref": button}))).get("ok"))
        if not stopped:
            await self._until(mission, hand({"do": "quit", "app": name}))
        self._apps.setdefault(mission.mission_id, {})[name] = rows
        words = [text for ref, text in passages.sung(rows)]
        self._done.setdefault(mission.mission_id, []).append(f"{called} played the passage from {begin:.3f} to {now:.3f} of the song and the sound was stopped" if played else f"{called} did not play the passage to its end")
        self._note_window(mission, called, "play", f"{begin:.3f} to {now:.3f}, stopped {stopped or 'by closing'}", rows)
        if not played:
            raise ValueError("The song did not move on: it may ask for a subscription or a sign-in. Read the window and say what it asks.")
        return f"The passage was played to its end and the sound is stopped. You heard nothing: to speak of its feeling, use its words, and say that you read them. The words of the song: {' / '.join(words)[:3000]}"

    async def _my_turn(self, mission: ComputerMission, identity: str) -> None:
        held = self._app_held.setdefault(mission.mission_id, {})
        if identity in held:
            return
        turn = self._app_turns.setdefault(identity, asyncio.Lock())
        if turn.locked():
            self._emit("waits_for_app", mission, "observed", {"app": identity})
        started = time.monotonic()
        try:
            await self._until(mission, asyncio.wait_for(turn.acquire(), self.app_patience))
        except asyncio.TimeoutError:
            raise ValueError("Another task of yours is still working in this application. Do the rest first, then try again, or finish and say it.") from None
        finally:
            self._waited(mission, started)
        held[identity] = turn

    def _give_turns_back(self, mission: ComputerMission) -> None:
        for turn in self._app_held.pop(mission.mission_id, {}).values():
            if turn.locked():
                turn.release()

    async def _save_there(self, mission: ComputerMission, space: MissionSpace, name: str, text: str) -> str:
        assert self.on_hand is not None
        if not text:
            raise ValueError("Give in text the full path of the file, with its name and its ending.")
        path = self._file(space, text)
        if not path.parent.is_dir():
            raise ValueError(f"There is no folder {self.files.show(path.parent)}.")
        kept = Path(self._app_kept.get((mission.mission_id, name)) or "/")
        if kept.is_file() and path.suffix.lower() in ("", kept.suffix.lower()) and await self._keep(mission, name):
            final = path if path.suffix else path.with_name(path.name + kept.suffix)
            if final == kept:
                return f"Saved as {self.files.show(kept)}. The engine keeps it up to date by itself."
            if final.exists() and not self.files.is_mine(final):
                final = self.files.free(final)
            self._remember_as_it_was(mission, final)
            self.files.mine.add(str(final))
            await asyncio.to_thread(self.files.put_back, kept, final)
            self._touched.setdefault(mission.mission_id, []).append(final)
            self._done.setdefault(mission.mission_id, []).append(f"{name} saved {self.files.show(final)}, {final.stat().st_size} bytes on the disk")
            self._note_window(mission, name, "save", str(final), [])
            return f"Saved as {self.files.show(final)}." + ("" if final.stem == path.stem else f" The name {path.name} was taken by a file that is not yours, so it is called {final.name}: say it.")
        self._remember_as_it_was(mission, path)
        told = await self.on_hand({"do": "save", "app": name, "text": str(self._through_my_desk(mission, path))})
        if not told.get("ok"):
            raise ValueError(str(told.get("why")))
        made = await asyncio.to_thread(self._deliver, mission, Path(str(told.get("file") or path)), path)
        self._touched.setdefault(mission.mission_id, []).append(made)
        self._app_kept[(mission.mission_id, name)] = str(made)
        self._app_unsaved.get(mission.mission_id, set()).discard(name)
        self._done.setdefault(mission.mission_id, []).append(f"{name} saved {self.files.show(made)}, {made.stat().st_size if made.is_file() else 0} bytes on the disk")
        held = self._apps.setdefault(mission.mission_id, {})
        now = self._read(mission, name, told)
        if held.get(name) and not any("[Window]" in row for row in now):
            self._before_closing.setdefault(mission.mission_id, {})[name] = held[name]
        held[name] = now
        self._note_window(mission, name, "save", str(made), self._apps[mission.mission_id][name])
        other = "" if made == path else f" The name {path.name} was taken by a file that is not yours, so it is called {made.name}: say it."
        return f"Saved as {self.files.show(made)}.{other}"

    async def _keep(self, mission: ComputerMission, name: str) -> bool:
        if (mission.mission_id, name) not in self._app_kept and mission.state is MissionState.RUNNING and _SAVES_AS.search(mission.instruction):
            return False
        if self.on_hand is None or not self.hand_types() or (mission.mission_id, name) in self._veils:
            return (mission.mission_id, name) in self._veils
        title = re.sub(r"[/:\\]+", " ", (mission.brief.title if mission.brief else "") or mission.instruction).strip()[:60]
        place = self.files.base / title
        told = await self.on_hand({"do": "save", "app": name, "text": "" if (mission.mission_id, name) in self._app_kept else str(self._through_my_desk(mission, place))})
        if not told.get("ok"):
            self._note_window(mission, name, "save", f"failed: {told.get('why')}", [])
            self._unkept.setdefault(mission.mission_id, set()).add(name)
            return False
        self._unkept.get(mission.mission_id, set()).discard(name)
        if told.get("file") and (mission.mission_id, name) not in self._app_kept:
            told["file"] = str(await asyncio.to_thread(self._deliver, mission, Path(str(told["file"])), place))
        self._app_kept[(mission.mission_id, name)] = self._app_kept.get((mission.mission_id, name)) or str(told.get("file") or "")
        await asyncio.to_thread(self._back_home, mission)
        self._app_unsaved.get(mission.mission_id, set()).discard(name)
        self._done.setdefault(mission.mission_id, []).append(f"the engine itself saved the document of {name} as {told.get('file')}")
        self._note_window(mission, name, "save", str(told.get("file")), [])
        return True

    def _read(self, mission: ComputerMission, name: str, told: dict[str, Any]) -> list[str]:
        lines, veil = readable(told.get("lines", [])), self._veils.get((mission.mission_id, name))
        lines = veil.over(lines) if veil is not None else lines
        if not self.model().public_only:
            return lines
        for account, owner, again in zip(lines, lines[1:], lines[2:]):
            if _ACCOUNT_BUTTON.search(account) and _ACCOUNT_BUTTON.search(again) and (found := re.search(r"StaticText «([^»@]{3,60})»", owner)) and found[1] not in self._whose():
                parts = [part for part in found[1].split() if len(part) > 2]
                self._person = tuple(dict.fromkeys([*self._whose(), found[1], *(parts if len(parts) > 1 else [])]))
        kept = without_past_sums(lines)
        if len(kept) != len(lines):
            self._unseen.add((mission.mission_id, name))
        else:
            self._unseen.discard((mission.mission_id, name))
        return nameless(kept, self._whose())

    def _why(self, mission: ComputerMission, name: str, told: dict[str, Any]) -> str:
        head, mark, rest = str(told.get("why") or "").partition("The window now: ")
        return head + mark + " / ".join(self._read(mission, name, {"lines": rest.split(" / ")})) if mark else head

    def _whose(self) -> tuple[str, ...]:
        if self._person is None:
            try:
                import pwd

                full = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
            except (KeyError, OSError):
                full = ""
            parts = [part for part in full.split() if len(part) > 2]
            self._person = tuple(dict.fromkeys([full, " ".join(reversed(parts)), *parts] if len(parts) > 1 else parts))
        return self._person

    @staticmethod
    def _goes_out(identity: str, action: str, label: str, text: str) -> Optional[Gate]:
        if action in ("key", "type") and _MESSENGERS.search(identity) and ("\n" in text.strip(" ") or re.fullmatch(r"(cmd\+|ctrl\+)?(return|enter)|cmd\+shift\+d", text.strip().lower())):
            return Gate("send", "Envoyer", "key")
        if action in ("press", "tap") and re.search(r"facetime|mobilephone", identity, re.I) and re.search(r"\b(call|audio|video|facetime|appel\w*|join|rejoindre|llamar|ligar)\b", fold(label)) and "new" not in fold(label):
            return Gate("send", "Appeler", "label")
        if action in ("press", "tap") and re.search(r"appstore", identity, re.I) and re.search(r"^(get|buy|install|obtenir|acheter|installer|[$€£]|\d)", fold(label)) or action in ("press", "tap") and re.search(r"apple\.(tv|music|ibooks|podcasts)", identity, re.I) and re.search(r"^(buy|rent|subscribe|pre-?order|start (your )?(free )?trial|try it free|try (it )?free|acheter|louer|s'abonner|precommander|essayer|essai|comprar|alquilar|alugar|suscrib|assinar|[$€£])|[$€£] ?\d|\d ?[$€£]", fold(label)):
            return Gate("pay", label[:40], "label")
        return None

    async def _typed(self, name: str, order: dict[str, Any], before: list[str]) -> Optional[dict[str, Any]]:
        assert self.on_hand is not None
        if order["do"] != "type":
            return None
        day = next((found for row in before if row.endswith(HAS_KEYBOARD) and (found := re.match(r"(a\d+) (DateTimeArea|DateField|TimeField) ", row))), None)
        if day is not None:
            return await self.on_hand({"do": "write", "app": name, "ref": day[1], "text": order.get("text", "").strip()})
        if self.hand_types():
            return None
        told: dict[str, Any] = {"ok": True, "lines": []}
        for piece in [p for p in re.split(r"(\t|\n)", order.get("text", "")) if p]:
            told = await self.on_hand({"do": "key", "app": name, "text": {"\t": "tab", "\n": "return"}.get(piece, piece)})
            if not told.get("ok"):
                break
        return told

    def _note_window(self, mission: ComputerMission, app: str, action: str, label: str, lines: list[str]) -> None:
        folder = self.home / "evidence" / mission.mission_id
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        record = folder / "windows.txt"
        with record.open("a", encoding="utf-8") as out:
            out.write(f"{len(mission.steps)}. {app}, {action} {label[:80]}\n" + "\n".join(f"    {line[:300]}" for line in lines) + "\n")
        record.chmod(0o600)

    def _not_blank(self, mission: ComputerMission, orders: dict[str, str], names: list[str]) -> str:
        if orders.get("action") not in ("press", "select", "tap") or re.search(r"\b(template|modele|plantilla|modelo)s?\b", fold(mission.instruction)):
            return ""
        lines = self._apps.get(mission.mission_id, {}).get(orders.get("app", "").strip(), [])
        ref = orders.get("ref", "")
        named = [line.split("«", 1)[1].split("»", 1)[0] for line in lines if ref and line.startswith(f"{ref} ") and "«" in line]
        if orders["action"] == "tap" and not ref and in_the_chooser(lines):
            return "Nothing was clicked: in this window a click by its place takes a template nobody asked for. Select the row Basic by its name, press Blank, then Create, and write in the empty page."
        other = another_template(lines, [*names, *named, orders.get("text", "")])
        return f"Nothing was pressed: {other} is a template full of sample texts and pictures about something else, and the person asked for none. Select the row Basic, press Blank, then Create, and write in the empty page." if other else ""

    async def _press_all(self, mission: ComputerMission, space: MissionSpace, orders: dict[str, str], names: list[str]) -> str:
        app = orders.get("app", "").strip()
        lines = self._apps.get(mission.mission_id, {}).get(app)
        if len(names) < 2 or not lines or self.on_hand is None or any(label_gate(name) for name in names):
            return ""
        try:
            refs = [aim(lines, lines, "", name)[0] for name in names]
        except ValueError:
            return ""
        told = await self.on_hand({"do": "press_all", "app": app, "refs": refs})
        if not told.get("ok"):
            return ""
        went = names[: int(told.get("pressed") or len(names))]
        self._step(mission, f"Appuie sur {app} « {' '.join(went)[:80]} »")
        now = self._apps[mission.mission_id][app] = self._read(mission, app, told)
        self._note_window(mission, app, "press", " ".join(went), now)
        shown = "\n".join(now)[:6000]
        if len(went) < len(names):
            raise ValueError(f"Pressed {', '.join(went)}, then «{names[len(went)]}» failed: {told.get('why')}. What was pressed stays: do not press it again. The window now:\n{shown}")
        return shown

    async def _person_screen(self, mission: ComputerMission, space: MissionSpace, args: dict[str, str]) -> str:
        assert self.on_hand is not None
        told = await self.on_hand({"do": "theirs"})
        if not told.get("ok"):
            raise ValueError(str(told.get("why")))
        rows = [dict(row) for row in told.get("windows", [])]
        closed = self.model().public_only
        if args.get("action") == "windows":
            self._step(mission, "Regarde quelles fenêtres tu as ouvertes")
            lines = []
            for row in rows[:40]:
                private = closed and bool(PERSONAL_APPS.search(str(row["id"])))
                shown = "" if private else " ".join(x for x in (f"«{row['title']}»" if row.get("title") else "", f"file {row['file']}" if row.get("file") else "") if x)
                lines.append(f"{row['app']}{' (in front)' if row.get('front') else ''}{', ' + str(row['place']) if row.get('place') else ''} {shown}{' personal, its content stays with them' if private else ''}".strip())
            return "Windows the person has open now:\n" + ("\n".join(dict.fromkeys(lines)) or "none")
        app = args.get("app", "").strip() or next((str(row["app"]) for row in rows if row.get("front")), "")
        row = next((r for r in rows if fold(str(r["app"])) == fold(app)), None)
        if row is None:
            raise ValueError(f"The person has no window of {app or 'that application'} open now. Open: {', '.join(dict.fromkeys(str(r['app']) for r in rows)) or 'none'}")
        if closed and PERSONAL_APPS.search(str(row["id"])):
            raise ValueError("This window holds personal data and the trial model may not receive it. Finish as blocked and say so.")
        if closed and not _THEIR_SCREEN.search(fold(mission.instruction)) and fold(str(row["app"])) not in fold(mission.instruction):
            raise ValueError("The person did not speak of what is on their screen, so it is not read. Do the work without it.")
        if args.get("action") == "click":
            return await self._click_theirs(mission, space, row, args.get("text", "").strip())
        self._step(mission, f"Regarde ta fenêtre {row['app']}, sans y toucher")
        if args.get("action") == "look":
            if self.sight is None:
                raise ValueError("No eyes are ready on this Mac; use read.")
            seen = await self.on_hand({"do": "their_picture", "app": str(row["app"])})
            if not seen.get("ok"):
                raise ValueError(str(seen.get("why")))
            return await self._until(mission, self.sight.describe(base64.b64decode(str(seen["image"])), args.get("text") or mission.instruction, "en"))
        read = await self.on_hand({"do": "their_window", "app": str(row["app"])})
        if not read.get("ok"):
            raise ValueError(str(read.get("why")))
        held = "\n".join(str(x) for x in read.get("lines", []))
        if read.get("file"):
            self._in_front.add(str(read["file"]))
        return f"Window «{read.get('title', '')}»{', file ' + str(read['file']) if read.get('file') else ''}:\n{held[:9000]}"

    async def _fill_code(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        if self.on_hand is None or not self.hand_ready():
            return ToolResult(call, "The SSME application is not running, so the person must type the code themself: use ask_user.", error=True)
        if not mission.url.startswith("http"):
            return ToolResult(call, "No page is open that waits for a code.", error=True)
        wanted = await self._until(mission, space.code_wanted())
        if not wanted["count"]:
            return ToolResult(call, "This page has no field for a code now.", error=True)
        if wanted["money"]:
            return ToolResult(call, "This code confirms a payment or a transfer: only the person types it. Use ask_user.", error=True)
        site = host_of(mission.url).removeprefix("www.")
        names = list(dict.fromkeys([part for part in site.split(".")[:-1] if len(part) > 2 and part not in ("login", "accounts", "account", "auth", "secure", "mobile")] + re.findall(r"[A-Za-z][\w-]{2,}", (mission.page_title or "").split("·")[0].split("|")[0])[:1]))
        self._step(mission, f"Demande ton empreinte pour le code de {site}")
        started = time.monotonic()
        told = await self._until(mission, self.on_hand({"do": "code", "site": site, "names": names}))
        self._waited(mission, started)
        code = str(told.pop("code", ""))
        if not told.get("ok") or not re.fullmatch(r"\d{4,8}", code):
            return ToolResult(call, f"{told.get('why') or 'no code came'}. Use ask_user if the page still needs it.", error=True)
        if (await space.where())[0] != mission.url:
            return ToolResult(call, "The page changed while the person answered, so nothing was filled. Look at it again.", error=True)
        filled = await self._until(mission, space.fill_code(code))
        del code
        self._emit("code_filled", mission, "observed", {"site": site, "fields": filled})
        return ToolResult(call, "The code is in the page, hidden behind dots. Press the button of the page to go on.") if filled else ToolResult(call, "The field for the code is gone; look at the page again.", error=True)

    async def _click_theirs(self, mission: ComputerMission, space: MissionSpace, row: dict[str, Any], label: str) -> str:
        assert self.on_hand is not None
        said, app = fold(mission.instruction), str(row["app"])
        if not _THEIR_SCREEN.search(said) and fold(app) not in said and app not in self._open_apps:
            raise ValueError("The person did not speak of this window, so nothing is clicked in it. Do the work in your own windows.")
        if _NEVER_SHOWN.search(str(row["id"])) and self.model().public_only:
            raise ValueError("This window holds the money or the browsing of the person: nothing is clicked in it.")
        if not label:
            raise ValueError("Give in text the exact name of the control to click, as read shows it.")
        gate = label_gate(label) or (Gate("legal", label, "engages the person") if _ENGAGES.search(fold(label)) else None)
        if gate is not None and not (gate.category in ("submit", "delete", "share") and asked_for(mission.instruction, gate.category)):
            await self._agreed(mission, space, gate.category, f"« {label} » dans ta fenêtre {app}")
        self._step(mission, f"Clique dans ta fenêtre {app} « {label[:60]} »", gate.category if gate else "")
        told = await self.on_hand({"do": "their_click", "app": app, "text": label})
        if not told.get("ok"):
            raise ValueError(str(told.get("why")))
        self._emit(MOUSE_LENT, mission, "observed", {"app": app, "label": label[:80], "ms": int(told.get("spent") or 0)})
        return f"Clicked once with the mouse of the person, given back after {int(told.get('spent') or 0)} ms. The window now:\n" + "\n".join(str(x) for x in told.get("lines", []))[:6000]

    async def _mac_system(self, mission: ComputerMission, space: MissionSpace, args: dict[str, str]) -> str:
        if self.on_hand is None:
            raise ValueError("The SSME application is not running, so the Mac itself cannot be reached now.")
        action, target, value = args["action"], args.get("target", "").strip(), args.get("value", "").strip().lower()
        said = fold(mission.instruction)
        if action == "pane" and not (_SHOWS.search(said) or _THEIR_SCREEN.search(said) or _AT_THEIRS.search(said)):
            return await self._mac_app(mission, space, {"action": "open", "app": "System Settings", "text": target})
        if not target and action in ("stop_app", "move_app", "remove_app"):
            here = [str(x) for x in (await self.on_hand({"do": "list"})).get("lines", [])]
            meant = [name for name in here if re.search(rf"\b{re.escape(fold(name))}\b", said)]
            if len(meant) != 1:
                raise ValueError(f"target is missing: give the name of the application, one of {', '.join(here)[:900]}")
            target = meant[0]
        if not target and action in ("wallpaper", "screenshot", "record", "install", "pane"):
            raise ValueError("target is missing: give the file, or the page for pane")
        named = bool(target) and fold(target).removesuffix(".app") in said
        if action in ("wallpaper", "screenshot", "record", "install") and target:
            path = self._file(space, target)
            if action in ("screenshot", "record"):
                self._remember_as_it_was(mission, path)
            target = str(path)
        if action in ("screenshot", "record") and not SCREEN_ASKED.search(said):
            raise ValueError("The person did not ask for a picture or a film of their screen.")
        if action == "bluetooth" and value not in ("list", "on", "off", "connect", "disconnect"):
            raise ValueError("value must be list, on, off, connect or disconnect")
        asked = ""
        if action == "move_app":
            folder = args.get("value", "").strip().rstrip("/")
            if not folder.startswith(("/", "~")):
                folder = f"/{folder}" if fold(folder).split("/")[0] == "applications" else f"/Applications/{folder}"
            args = {**args, "value": folder}
        if action == "bluetooth" and value in ("connect", "disconnect"):
            words = [w for w in re.findall(r"[a-z0-9]{3,}", fold(target)) if w not in ("casque", "clavier", "souris", "enceinte", "headphones", "speaker", "mouse", "keyboard")]
            if not any(w in said for w in words):
                if mission.mission_id in self._no_such_device:
                    raise ValueError("The device the person named is not known here. Never connect another one in its place: finish as blocked, say which devices are known, and that a new one has to be paired by them.")
                asked = f"{'Connecter' if value == 'connect' else 'Déconnecter'} {target} ?"
        if action == "stop_app" and fold(target) in ("finder", "dock", "ssme", "systemuiserver", "windowserver", "loginwindow"):
            raise ValueError(f"{target} always stays open: the Mac needs it. Nothing was asked of the person.")
        if action == "stop_app" and not named:
            asked = f"Fermer {target} ?"
        elif action == "bluetooth" and value == "off":
            asked = "Éteindre le Bluetooth ? Un clavier, une souris ou un casque sans fil se couperont."
        elif action == "remove_app":
            asked = f"Mettre l'application {target} à la Corbeille ? Tu pourras la remettre."
        elif action == "move_app":
            asked = f"Déplacer l'application {target} vers {args.get('value')} ?"
        elif action == "install":
            known = await self.on_hand({"do": "inspect", "target": target})
            if not known.get("ok"):
                raise ValueError(str(known.get("why")))
            if not known.get("accepted"):
                raise ValueError("macOS does not recognise who made this application, so SSME does not install it. Finish as blocked and say it plainly.")
            if known.get("installed"):
                raise ValueError(f"{known.get('name')} is already installed.")
            asked = f"Installer {known.get('name')} {known.get('version')}, fait par {known.get('author') or 'un auteur inconnu'} ?"
        if asked and (named or action == "bluetooth" and "bluetooth" in said) and action in ("remove_app", "move_app", "bluetooth"):
            asked = ""
        if asked and not await self._permission(mission, space, "delete" if action == "remove_app" else "submit", asked):
            raise ValueError("The user refused. Do not try to do the same thing another way.")
        self._step(mission, SYSTEM_STEPS[action].format(target=Path(target).name))
        if action == "energy":
            return "\n".join(await self._until(mission, asyncio.to_thread(energy)))
        order = {"do": action, "target": target, "value": args.get("value", "").strip()}
        told = await self._until(mission, self.on_hand(order))
        if told.get("why") == "screen":
            self._emit("right_missing", mission, "system", {"right": "eyes", "say": SCREEN_FIRST})
            raise ValueError(f"Finish as blocked and tell the person exactly this: {SCREEN_FIRST}")
        if not told.get("ok"):
            if "no paired device" in str(told.get("why")):
                known = re.search(r"Known: (.+?)\. A new", str(told.get("why")))
                self._no_such_device[mission.mission_id] = (
                    f"Je ne connais pas l'appareil « {target} » : il n'a jamais été relié à ce Mac. "
                    f"{f'Je connais : {known[1]}. ' if known else ''}Il faut d'abord l'appairer toi-même dans Réglages, Bluetooth ; après, je pourrai le connecter."
                )
            raise ValueError(str(told.get("why")))
        if action in ("screenshot", "record"):
            self._touched.setdefault(mission.mission_id, []).append(Path(target))
        lines = [str(x) for x in told.get("lines", [])]
        if action in ("install", "move_app", "remove_app"):
            now = [str(x) for x in (await self.on_hand({"do": "list"})).get("lines", [])]
            if now:
                self._apps.setdefault(mission.mission_id, {})["installed"] = now
                lines.append(f"Applications installed now: {', '.join(now)}")
        return "\n".join(lines)[:6000]

    async def _be_allowed(self, mission: ComputerMission) -> None:
        assert self.on_hand is not None
        missing = "SSME is still switched off in Réglages, Confidentialité et sécurité, Accessibilité. Finish as blocked: say that this switch is the only thing missing."
        self._emit("right_missing", mission, "system", {"right": "hands", "say": ALLOW_ME})
        if mission.source == "trial":
            raise ValueError(missing)
        started = time.monotonic()
        mission.question = ALLOW_ME
        self._move(mission, MissionState.WAITING_USER)
        self._said("you", ALLOW_ME)
        allowed = False
        try:
            while not allowed and time.monotonic() - started < HAND_WAIT_SECONDS:
                await self._until(mission, asyncio.sleep(self.hand_wait))
                allowed = bool((await self.on_hand({"do": "allowed"})).get("allowed"))
        finally:
            mission.question = ""
            self._waited(mission, started)
        await self._control_point(mission)
        self._move(mission, MissionState.RUNNING)
        if not allowed:
            raise ValueError(missing)

    async def open_right(self, right: str) -> None:
        if self.on_hand is None:
            return
        await self.on_hand({"do": "allowed", "ask": True} if right == "hands" else {"do": "screen", "ask": True})
        await self.on_hand({"do": "settings", "pane": "Privacy_Accessibility" if right == "hands" else "Privacy_ScreenCapture"})

    @staticmethod
    def _adds(space: MissionSpace, call: ToolCall) -> str:
        if call.name != "left_click" or not call.args.get("ref"):
            return ""
        line = next((t.line() for t in space.sighting.things if t.line().startswith(f"{call.args['ref']} ")), "")
        return line.split(" ", 1)[-1] if _ADDS.search(fold(line)) else ""

    @staticmethod
    def _into_the_field(space: MissionSpace, last: Optional[ToolCall], call: ToolCall) -> ToolCall:
        if call.name != "type" or call.args.get("ref") or last is None or last.name not in ("left_click", "double_click", "triple_click") or not last.args.get("ref"):
            return call
        thing = next((t for t in space.sighting.things if t.ref == last.args["ref"]), None)
        held = re.search(r'= "([^"]{1,40})"', thing.state) if thing is not None and thing.role in ("field", "spinbutton") else None
        return replace(call, args={**call.args, "ref": last.args["ref"]}) if held else call

    @staticmethod
    def _twice(space: MissionSpace, last: ToolCall, call: ToolCall) -> bool:
        if call.name != "left_click" or last.name != call.name or not call.args.get("ref") or last.args != call.args:
            return False
        line = next((t.line() for t in space.sighting.things if t.line().startswith(f"{call.args['ref']} ")), "")
        return not _STEPPER.search(fold(line))

    def _file(self, space: MissionSpace, text: str) -> Path:
        if text.startswith("download:"):
            name = text.split(":", 1)[1].strip()
            for item in reversed(space.downloads):
                if Path(item.path).name == name or not name:
                    return Path(item.path)
            raise FileTrouble("no such download in this mission")
        return self.files.place(text)

    async def _agreed(self, mission: ComputerMission, space: MissionSpace, category: str, summary: str) -> None:
        if mission.brief and category in mission.brief.forbidden:
            raise FileTrouble("The user asked not to do this.")
        if not await self._permission(mission, space, category, summary):
            raise FileTrouble("The user refused. Do not try to do the same thing another way.")

    def _spoken_of(self, mission: ComputerMission, path: Path) -> bool:
        said, named = fold(mission.instruction), paths_in(mission.instruction, self.files.home)
        if str(path) in self._in_front or any(place == path or place in path.parents for place in named):
            return True
        called = [path.name, path.stem, *(p.name for p in path.parents if self.files.home in p.parents)]
        others = {"desktop": "bureau|escritorio|area de trabalho", "documents": "documentos", "downloads": "telechargements|descargas", "pictures": "images|photos|imagenes|fotos", "music": "musique|musica", "movies": "films|videos"}
        return any(len(fold(name)) > 2 and re.search(rf"\b({re.escape(fold(name))}|{others.get(fold(name), 'zzzz')})\b", said) for name in called)

    async def _may_read(self, mission: ComputerMission, space: MissionSpace, path: Path) -> None:
        if not self.model().public_only or self.files.is_mine(path) or path in (Path(d.path) for d in space.downloads):
            return
        if any(str(place) in self._readable for place in (path, *path.parents)):
            return
        if not self._spoken_of(mission, path):
            raise FileTrouble(
                f"The person did not speak of {self.files.show(path)}, so it is not opened: what is in it may be private. Work with the files and folders they named, or finish as blocked and say which one is missing."
            )
        self._readable.add(str(path))

    def _on_disk(self, mission: ComputerMission) -> list[dict[str, Any]]:
        rows = []
        for path in list(dict.fromkeys(self._touched.get(mission.mission_id, [])))[-60:]:
            if self.files.home in path.parents:
                rows.append(self.files.proof(path, open_it=not self.model().public_only or any(str(p) in self._readable for p in (path, *path.parents))))
        folders = [folder for folder in dict.fromkeys(path.parent for path in self._touched.get(mission.mission_id, [])) if folder.is_dir() and self.files.home in folder.parents]
        for folder in folders[-4:]:
            names = sorted(p.name for p in folder.iterdir() if not p.name.startswith("."))
            rows.append({"whole_folder_now": self.files.show(folder), "count": len(names), "names": names[:80]})
        return rows

    def _step(self, mission: ComputerMission, label: str, consequential: str = "", ok: bool = True) -> None:
        mission.steps.append(Step(len(mission.steps) + 1, label[:200], ok, mission.url, consequential=consequential))
        self._emit(
            "action_dispatched",
            mission,
            "dispatched",
            {"step": len(mission.steps), "label": label[:200], "consequential": consequential, "url": mission.url},
        )

    async def _cleared(
        self, mission: ComputerMission, space: MissionSpace, found: Optional[Gate | Blocked]
    ) -> tuple[str, Optional[str]]:
        if found is None:
            return "", None
        if isinstance(found, Blocked):
            return "", f"{found.reason}. Use ask_user."
        forbidden = mission.brief.forbidden if mission.brief else []
        if found.category in forbidden:
            return "", "The user asked not to do this. Do not do it in any way."
        if self.prepare_only:
            return "", "The user wants a preparation only. Leave it ready and finish by saying what is prepared."
        url, _ = await space.where()
        drafts = await space.drafts()
        key = (found.category, host_of(url), draft_digest(drafts), fold(found.label))
        done = self._dispatched.setdefault(mission.mission_id, set())
        repeated = key in done
        whom = ""
        if found.category == "send":
            whom, stranger = await self._to_whom(mission, space)
            if stranger:
                return "", stranger
        book = self._permits.setdefault(mission.mission_id, PermitBook())
        asked_plainly = found.category in ("submit", "share") and asked_for(mission.instruction, found.category) and not repeated
        if not asked_plainly and (repeated or not book.spend(found, url, drafts)):
            warning = "Attention, déjà fait une fois dans cette mission. " if repeated else ""
            granted = await self._permission(
                mission, space, found.category, f"{warning}{found.label or found.category}{f' à {whom}' if whom else ''} sur {host_of(url)}"
            )
            if not granted:
                return "", "The user refused. Do not try to do the same thing another way."
            if draft_digest(await space.drafts()) != draft_digest(drafts):
                return "", "The content changed after the approval. Ask again."
        done.add(key)
        return found.category, None

    async def _order_on_a_market(self, space: MissionSpace, element: Optional[dict[str, Any]]) -> Optional[Blocked]:
        label = str((element or {}).get("name", ""))
        url, title = await space.where()
        if not label or market_order(label, "metatrader.", "") is None:
            return None
        return market_order(label, host_of(url), f"{title} {await space.visible_text(20000)}")

    async def _to_whom(self, mission: ComputerMission, space: MissionSpace) -> tuple[str, str]:
        there = await self._until(mission, space.page().evaluate(WHO_JS, is_messenger(mission.url)))
        shown, fields = [x for x in there["said"] if x], [x for x in there["fields"] if x]
        asked = self._asked_people(mission)
        if not asked:
            return (shown[0] if shown else ""), ""
        everything = fold(await self._until(mission, space.visible_text(60000, whole=True)))
        absent = [name for name in asked if not any(word in everything for word in fold(name).split())]
        if absent:
            return "", f"The user named {', '.join(absent)}, and nobody of that name is on this page. Nothing was sent. Never write to somebody else instead: search the page for the name once, then finish as blocked and tell the user that this person is not there."
        if shown and not any(all(word in fold(one) for word in fold(name).split()) for name in asked for one in [*shown, *fields]):
            return "", f"The open conversation is {shown[0]!r}, not {asked[0]!r}. Nothing was sent. Open the right conversation first."
        return next((one for one in shown for name in asked if fold(name).split()[0] in fold(one)), shown[0] if shown else asked[0]), ""

    async def _permission(self, mission: ComputerMission, space: MissionSpace, category: str, summary: str, word: str = "") -> bool:
        content = await space.drafts()
        if category in ("submit", "account", "pay", "legal"):
            content = "\n".join(await space.form()) or content
        url, _ = await space.where()
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        mission.approval = Approval(new_id("apr"), category, summary[:600], content[:2000], url, future, word)
        shot = self._save(mission, f"approval-{mission.approval.approval_id}.jpg", (await space.look(fresh=True)).jpeg)
        self._move(mission, MissionState.WAITING_PERMISSION)
        self._emit("approval_requested", mission, "requested", {**mission.approval.to_dict(), "content": f"{len(content)} chars", "view": shot})
        started = time.monotonic()
        try:
            granted = await self._until(mission, future)
        finally:
            mission.approval = None
            self._waited(mission, started)
        self._emit("approval_granted" if granted else "approval_refused", mission, "authorized" if granted else "rejected", {"category": category})
        await self._control_point(mission)
        self._move(mission, MissionState.RUNNING)
        return granted

    def _waited(self, mission: ComputerMission, started: float) -> None:
        mission.timings["user_ms"] = mission.timings.get("user_ms", 0.0) + (time.monotonic() - started) * 1000.0

    def _save(self, mission: ComputerMission, name: str, data: bytes) -> str:
        folder = self.home / "evidence" / mission.mission_id
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        target = folder / name
        target.write_bytes(data)
        target.chmod(0o600)
        return str(target)

    async def _perform(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        activity = ACTIVITIES.get(call.name)
        if activity == "writing" and (await space.focused() or {}).get("search"):
            activity = "searching"
        if activity is not None:
            self._doing(mission, activity)
        received = len(space.downloads)
        result = await (self._gesture if call.native else self._tool)(mission, space, call)
        if len(space.downloads) > received:
            self._doing(mission, "downloading")
        return result

    async def _locate(self, space: MissionSpace, args: dict[str, Any], x: float, y: float) -> Found:
        ref = args.get("ref")
        if not ref:
            return await space.locate(float(x), float(y))
        found = await space.locate_ref(str(ref))
        if found.usable and found.surface and args.get("share"):
            across, down = found.at(args["share"])
            return replace(found, x=across, y=down)
        return found

    async def _gesture(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        args = call.args
        at = args.get("coordinate")
        x, y = (float(at[0]), float(at[1])) if at and at[0] is not None else space.cursor
        held = str(args.get("text") or "") if call.name not in ("type", "key", "hold_key") else ""
        if call.name == "screenshot":
            return ToolResult(call, image=(await space.look(fresh=True)).jpeg)
        if call.name == "zoom":
            x0, y0, x1, y1 = (float(v) for v in args["region"])
            return ToolResult(call, image=await space.zoom((x0, y0, x1, y1)))
        if call.name == "cursor_position":
            return ToolResult(call, f"X={int(space.cursor[0])}, Y={int(space.cursor[1])}")
        if call.name == "wait":
            await asyncio.sleep(max(0.0, min(10.0, float(args.get("duration", 1)))))
            return ToolResult(call)
        if call.name in _CLICKS or call.name in ("left_mouse_down", "mouse_move"):
            aim = await self._locate(space, args, x, y)
            if not aim.usable:
                self._emit("aim_lost", mission, "observed", {"aim": aim.title, "status": aim.status, "now": aim.now, "by": aim.by})
                return ToolResult(call, aim.problem(), error=True)
            x, y = aim.x, aim.y
        if call.name in _CLICKS or call.name == "left_mouse_down":
            element = await space.element_at(x, y)
            pressing = call.name in ("left_click", "double_click", "left_mouse_down")
            if pressing and element is not None and element.get("disabled") and not element.get("broad"):
                rows = await space.form()
                return ToolResult(
                    call,
                    f"« {(aim.title or str(element.get('name') or '').split('|')[0].strip())[:60]} » is greyed out: pressing it does nothing. Something is still missing on this page. Look for a field where a line had to be chosen in the list that opened, "
                    f"an empty field, a day, a seat, a box or a choice not made yet.{' The fields now: ' + '; '.join(rows)[:700] if rows else ''}",
                    error=True,
                )
            gate = check_press(element) if pressing else None
            if (gate is None or getattr(gate, "category", "") == "submit") and pressing and element is not None and books(aim.title or str(element.get("name") or "")) and any(_FILLED_BY_HAND.search(fold(row)) for row in await space.form()):
                gate = Gate("pay", (aim.title or str(element.get("name") or ""))[:70], "booking")
            order = await self._order_on_a_market(space, element) if pressing else None
            if order is not None:
                return ToolResult(call, f"Nothing was clicked: {order.reason}.", error=True)
            if gate is not None and money_changed(aim):
                return ToolResult(call, f"« {aim.title} » is now « {aim.now} ». Nothing was clicked. Look again.", error=True)
            if gate is not None:
                holes = [name for row in await space.form() if _HOLE.search(fold(row)) and (name := row.rsplit(":", 1)[0].strip())]
                key = f"{host_of(mission.url)} {sorted(holes)}"
                if holes and key not in self._warned.setdefault(mission.mission_id, set()):
                    self._warned[mission.mission_id].add(key)
                    return ToolResult(
                        call,
                        f"Not pressed yet. Still empty: {', '.join(holes)[:300]}. Fill what the task gives, with type and the target, then press again. "
                        "If the task says nothing about them, just press again.",
                        error=True,
                    )
            kind, problem = await self._cleared(mission, space, gate)
            if problem:
                return ToolResult(call, problem, error=True)
            if kind:
                aim = await self._locate(space, args, *(at if at else (x, y)))
                again = await space.element_at(aim.x, aim.y) if aim.usable else None
                if again is None or fold(str(again.get("name", ""))) != fold(str((element or {}).get("name", ""))):
                    return ToolResult(call, "The page changed while waiting for the approval. Nothing was clicked. Look again.", error=True)
                x, y = aim.x, aim.y
            name = (aim.title or str((element or {}).get("name") or "").split("|")[0].strip())[:70]
            where = f" ({aim.place[:40]})" if aim.place else ""
            self._step(mission, f"Clique sur « {name} »{where}" if name else f"Clique à {int(x)},{int(y)}", kind)
            if call.name == "left_mouse_down":
                await space.mouse_down()
            else:
                was = await space.ticked_at(x, y)
                if kind:
                    self._sent.setdefault(mission.mission_id, []).append(await space.form())
                button, count = _CLICKS[call.name]
                await space.click(x, y, button=button, count=count, modifiers=held or None)
                if was is not None:
                    now = await space.ticked_at(x, y)
                    mission.steps[-1].label = f"{'Coche' if now else 'Décoche' if was else 'Laisse décoché'} « {name} »"
                    return ToolResult(call, f"« {name} » is now {'checked' if now else 'not checked'}")
            if aim.surface and not kind and not args.get("share") and aim.shown[2] - aim.shown[0] > 160 and aim.shown[3] - aim.shown[1] > 100:
                return ToolResult(call, MIDDLE)
            return ToolResult(call, "The user approved this and it was pressed once." if kind else "")
        if call.name == "left_mouse_up":
            await space.mouse_up()
        elif call.name == "mouse_move":
            await space.move(x, y)
        elif call.name == "drag_path" and args.get("from_ref") and args["from_ref"] == args.get("to_ref"):
            return ToolResult(call, "A stroke from a thing to itself goes nowhere, so nothing was drawn. Give the points of the stroke, counted on that surface from 0 to 1000.", error=True)
        elif call.name == "drag_path" and args.get("from_ref"):
            start, end = await space.locate_ref(str(args["from_ref"])), await space.locate_ref(str(args["to_ref"]))
            for spot in (start, end):
                if not spot.usable:
                    return ToolResult(call, spot.problem(), error=True)
            self._step(mission, f"Glisse « {start.title[:40]} » sur « {end.title[:40]} »")
            await space.drag([(start.x, start.y), ((start.x + end.x) / 2, (start.y + end.y) / 2), (end.x - 2, end.y - 2), (end.x, end.y)], held or None)
        elif call.name in ("left_click_drag", "drag_path"):
            path = args.get("path") or [args["start_coordinate"], args["coordinate"]]
            points = [(float(p[0]), float(p[1])) for p in path]
            sheet = await space.locate_ref(str(args["on"])) if args.get("on") else None
            if sheet is not None and not sheet.usable:
                return ToolResult(call, sheet.problem(), error=True)
            if sheet is not None and sheet.surface and mission.mission_id not in self._drawn_on and await self._holds_something(mission, space, [sheet.at(p) for p in args["shares"]]):
                return ToolResult(call, OLD_SHEET, error=True)
            if sheet is not None and sheet.surface:
                points, dx, dy = [sheet.at(p) for p in args["shares"]], 0.0, 0.0
            else:
                aim = await space.locate(*points[0])
                if not aim.usable:
                    return ToolResult(call, aim.problem(), error=True)
                dx, dy = aim.x - points[0][0], aim.y - points[0][1]
            self._step(mission, "Glisse ou dessine")
            self._emit("stroke", mission, "observed", {"path": [[round(px + dx), round(py + dy)] for px, py in points[:40]], "moved_by": [round(dx), round(dy)]})
            await space.drag([(px + dx, py + dy) for px, py in points], held or None)
            if sheet is not None and sheet.surface:
                self._drawn_on[mission.mission_id] = (str(args["on"]), space.page().url.split("#")[0].rstrip("/"))
        elif call.name == "scroll":
            self._scrolled[mission.mission_id] += 1
            amount = float(args.get("scroll_amount", 3)) * 100.0
            dx, dy = {"up": (0.0, -amount), "down": (0.0, amount), "left": (-amount, 0.0), "right": (amount, 0.0)}[str(args["scroll_direction"])]
            await space.scroll(dx, dy, x, y, held or None)
        elif call.name == "scroll_by":
            await space.scroll(float(args.get("dx") or 0), float(args.get("dy") or 0), x, y, held or None)
        elif call.name == "type":
            text = str(args["text"])
            title = ""
            if args.get("ref"):
                aim = await self._locate(space, args, x, y)
                if not aim.usable:
                    return ToolResult(call, aim.problem(), error=True)
                title = aim.title[:50]
                chosen = await space.choose_at(aim.x, aim.y, text)
                if chosen:
                    if chosen.startswith("no such"):
                        return ToolResult(call, chosen, error=True)
                    self._step(mission, f"Choisit « {text[:60]} »")
                    return ToolResult(call, chosen)
                await space.click(aim.x, aim.y)
                if not await space.ready_to_replace():
                    return ToolResult(call, f"« {title} » is not a field to write in. Nothing was typed.", error=True)
            else:
                seat = await space.focused()
                if len(text.strip()) > 1 and not (seat and seat.get("editable")) and (mission.mission_id, text) not in self._as_keys:
                    self._as_keys.add((mission.mission_id, text))
                    return ToolResult(call, NO_FIELD, error=True)
                chosen = await space.choose_at(None, None, text)
                if chosen:
                    if chosen.startswith("no such"):
                        return ToolResult(call, chosen, error=True)
                    self._step(mission, f"Choisit « {text[:60]} »")
                    return ToolResult(call, chosen)
            kind, problem = await self._cleared(mission, space, check_typing(await space.focused(), text))
            if problem:
                return ToolResult(call, problem, error=True)
            self._step(mission, f"Écrit « {text[:80]} »" + (f" dans « {title} »" if title else ""), kind)
            there = {line["text"] for line in (await space.proposed(text))["lines"]} if title and "\n" not in text else None
            await space.type_text(text)
            if there is not None and 2 < len(text.strip()) < 60:
                return await self._choose_what_opened(mission, space, call, text, title, there)
        elif call.name == "key":
            combo = str(args["text"])
            keys = to_playwright_key(combo).split("+")
            found: Optional[Gate | Blocked] = None
            if keys[-1] == "Enter" and "Shift" not in keys:
                found = check_enter(await space.focused())
            elif keys == ["Space"]:
                found = check_press(await space.focused()) or await self._order_on_a_market(space, await space.focused())
            kind, problem = await self._cleared(mission, space, found)
            if problem:
                return ToolResult(call, problem, error=True)
            self._step(mission, "Valide avec Entrée" if keys == ["Enter"] else f"Appuie sur {combo}", kind)
            await space.press(combo, int(args.get("repeat") or 1))
        elif call.name == "hold_key":
            await space.hold(str(args["text"]), float(args.get("duration", 1)))
        else:
            return ToolResult(call, f"unsupported action: {args.get('kind') or call.name}", error=True)
        return ToolResult(call)

    async def _feeds_here(self, mission: ComputerMission, space: MissionSpace) -> str:
        if not _FEED.search(fold(mission.instruction)):
            return ""
        try:
            feeds = await space.page().evaluate(FEEDS_JS)
        except PlaywrightError:
            return ""
        if not feeds:
            return "\nThis page declares no feed. Open the page of the section or the show itself, from the links of the site: that one declares its own feed. Never guess an address."
        return "\nFeeds this page declares, exact addresses:\n" + "\n".join(f"{name or 'feed'}: {url}" for name, url in feeds[:12])

    async def _choose_what_opened(self, mission: ComputerMission, space: MissionSpace, call: ToolCall, text: str, title: str, there: set[str]) -> ToolResult:
        until, lines = time.monotonic() + 0.3, []
        while True:
            seen = await space.proposed(text)
            lines = [line for line in seen["lines"] if line["text"] not in there]
            if lines or time.monotonic() > until + (0.8 if seen["waits"] else 0.0):
                break
            await self._until(mission, asyncio.sleep(0.09))
        if not lines:
            return ToolResult(call)
        same = [line for line in lines if line["exact"]]
        if len(same) == 1:
            x, y = float(same[0]["x"]), float(same[0]["y"])
            if check_press(await space.element_at(x, y)) is None:
                self._step(mission, f"Choisit « {same[0]['text'][:60]} »")
                await space.click(x, y)
                await self._until(mission, asyncio.sleep(0.15))
            if not any(line["exact"] for line in (await space.proposed(text))["lines"]):
                return ToolResult(call, f"« {text[:60]} » was written, a list opened under the field, and its line « {same[0]['text'][:60]} » was chosen.")
        told = " | ".join(line["text"][:70] for line in lines)
        return ToolResult(call, f"« {text[:60]} » is written in « {title} », but a list opened under it and nothing is chosen yet: {told}. The page counts only a line chosen in that list: click the right one now, before anything else.", error=True)

    async def _tool(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        args = call.args
        if call.name == "open_url":
            url = str(args["url"])
            local = self._own_page(url)
            if local is not None:
                await self._may_read(mission, space, local)
                self._step(mission, f"Ouvre « {local.name} » dans le miroir")
                mission.url = await space.preview(local)
                self._previewed[mission.mission_id] = local
                await space.settle()
                mission.url, mission.page_title = await space.where()
                return ToolResult(call, f"opened {local.name} as people will see it")
            if url.startswith(("~", "file:", "/")) or url.split("/")[0] in ("Desktop", "Documents", "Downloads", "Pictures"):
                return ToolResult(call, "This is a file, not a web address. It opens with read_file, and run_code changes anything in it: content, zoom, frozen rows, layout, charts, print settings, export.", error=True)
            if _NAMED_PLACE.search(fold(mission.instruction)) and not _ON_WEB.search(fold(mission.instruction)) and mission.mission_id not in self._looked:
                self._looked.add(mission.mission_id)
                return ToolResult(call, "The folder or file named in the task is on this Mac, not on the web. Look for it with files, action find.", error=True)
            if refuses_robots(url):
                return ToolResult(call, "This search engine refuses automated browsers. Go straight to a site that has the answer.", error=True)
            here = space.page().url.split("#")[0].rstrip("/")
            if not mission.steps and url.split("#")[0].rstrip("/") == here and space.sighting.things:
                return ToolResult(call, "This page is already open in front of you, just loaded. Act on it.")
            sheet, on_page = self._drawn_on.get(mission.mission_id, ("", ""))
            if sheet and url.split("#")[0].rstrip("/") == on_page and mission.mission_id not in self._kept_sheet and any(t.role == "drawing" for t in space.sighting.things):
                self._kept_sheet.add(mission.mission_id)
                return ToolResult(call, "That page is already open and holds what you drew on it: opening it again would lose the drawing. Go on from what the picture shows. To start over on purpose, call open_url again.", error=True)
            known_places = places_in(" ".join([mission.instruction, space.page().url, *(step.url for step in mission.steps)]))
            guessed = [pair for pair in places_in(url) if pair not in known_places]
            words = await self._until(mission, space.visible_text(20000, whole=True)) if guessed else ""
            if any(not all(part in words for part in pair) for pair in guessed):
                return ToolResult(call, "Not opened: these coordinates were read nowhere, so the page would show another place and a false figure. Open the site without them, write the names of the places in its fields with type and target, and check that the page shows these names.", error=True)
            tried = self._opened.setdefault(mission.mission_id, Counter())
            tried[url] += 1
            worked = sum(not s.label.startswith(("Ouvre", "Regarde")) for s in mission.steps)
            if worked > self._worked_at.get(mission.mission_id, 0):
                tried[url] = min(tried[url], 2)
            self._worked_at[mission.mission_id] = worked
            coming_back = self._last_opened.get(mission.mission_id) != url and space.page().url.split("#")[0] != url.split("#")[0]
            if tried[url] > (REOPENED_AT_MOST if coming_back else 2):
                return ToolResult(call, "Already opened several times in this mission. Use what was read there, or go somewhere new.", error=True)
            self._last_opened[mission.mission_id] = url
            self._step(mission, f"Ouvre {url[:120]}")
            if self.mirror.host_for(url) is not space.browser:
                await self.mirror.release(mission.mission_id)
                mission.url = url
                space = await self._open_space(mission)
            else:
                await space.goto(url)
            mission.url, mission.page_title = await space.where()
            self._guard_privacy(mission)
            await space.settle()
            goal = mission.brief.instruction if mission.brief else mission.instruction
            self._write_down(mission, await space.visible_text(60000, whole=True), goal)
            read = "\n".join(mission.notebook.get(mission.url, []))
            return ToolResult(call, f"opened {mission.url}{await self._feeds_here(mission, space)}\nLines about the task:\n{read}")
        if call.name in ("write_file", "run_code") and self.on_hand is not None and self.hand_ready() and not set(self._apps.get(mission.mission_id, {})) - {"installed"} and self._to_be_made(mission.instruction):
            named = apps_named_in(mission.instruction)
            if named:
                return ToolResult(call, f"The person asked for this file to be made in {named[0]}. Open {named[0]} with mac_app and make it there with your own hands; do not write the file yourself.", error=True)
        if call.name in FILE_TOOLS:
            asked = {k: str(v) for k, v in args.items()}
            if call.name != "files":
                asked["action"] = call.name.removesuffix("_file")
            if asked["action"] in ("read", "edit", "write") and asked.get("path") and self._is_to_be_used(mission, self._file(space, asked["path"])):
                return ToolResult(call, USE_IT, error=True)
            told = await self._files(mission, space, asked)
            if asked["action"] not in ("read", "list", "find"):
                self._done.setdefault(mission.mission_id, []).append(told.split("\n", 1)[0])
            else:
                self._done.setdefault(mission.mission_id, []).append(f"the engine itself did {asked['action']} on {asked.get('path', '')[:120]} and got: {told[:2600]}")
            return ToolResult(call, told if asked["action"] in ("read", "list", "find") else f"{told}\n{ON_DISK}")
        if call.name == "mac_app":
            orders = {k: str(v) for k, v in args.items() if k != "names"}
            names = [str(x) for x in args.get("names") or []] if not isinstance(args.get("names"), str) else several(args["names"])
            if orders.get("action") != "press" or not names:
                if (other := self._not_blank(mission, orders, [])):
                    raise ValueError(other)
                return ToolResult(call, await self._mac_app(mission, space, orders))
            if (other := self._not_blank(mission, orders, names)):
                raise ValueError(other)
            keys = [as_keys(name) for name in names]
            if all(keys):
                for combo in keys:
                    told = await self._mac_app(mission, space, {**orders, "action": "key", "text": combo})
                return ToolResult(call, told)
            told = await self._press_all(mission, space, orders, names)
            if told:
                return ToolResult(call, f"Pressed in order: {', '.join(names)}.\n{told}")
            for index, name in enumerate(names):
                try:
                    told = await self._mac_app(mission, space, {**orders, "ref": "", "text": name})
                except ValueError as exc:
                    raise ValueError(f"Pressed {', '.join(names[:index]) or 'nothing'}, then «{name}» failed: {exc}") from exc
            return ToolResult(call, f"Pressed in order: {', '.join(names)}.\n{told}")
        if mission.mission_id in self._no_such_device and (call.name == "mac_app" or call.name == "mac_system" and args.get("action") in ("bluetooth", "pane", "state")):
            return ToolResult(call, "The device the person named is not known on this Mac, and nothing else can connect it. Do what else they asked, if anything, then call finish with status blocked.", error=True)
        if call.name == "say":
            text = str(args.get("text") or "").strip()[:600]
            if mission.brief is None or mission.brief.where != "show" or not text:
                return ToolResult(call, "Nobody watches this work, so nothing was said. Keep it for the final answer.", error=True)
            await self._bring_to_them(mission)
            self._step(mission, f"Explique : {text[:80]}")
            self._emit("acknowledged", mission, "system", {"say": text})
            await self._until(mission, asyncio.sleep(min(len(text) / self.speech_pace, 20.0)))
            return ToolResult(call, "said")
        if call.name == "fill_code":
            return await self._fill_code(mission, space, call)
        if call.name == "person_screen":
            told = await self._person_screen(mission, space, {k: str(v) for k, v in args.items()})
            self._done.setdefault(mission.mission_id, []).append(f"the screen of the person showed: {told[:1200]}")
            return ToolResult(call, told)
        if call.name == "mac_system":
            told = await self._mac_system(mission, space, {k: str(v) for k, v in args.items()})
            self._done.setdefault(mission.mission_id, []).append(f"the Mac itself answers to {args.get('action')} {str(args.get('target') or '')[:80]}: {told[:1600]}")
            return ToolResult(call, told)
        if call.name == "run_code":
            return await self._program(mission, space, call)
        if call.name == "look":
            return await self._look(mission, space, call)
        if call.name == "convert_file":
            return await self._convert(mission, space, call)
        if call.name == "save_page":
            return await self._save_page(mission, space, call)
        if call.name == "video":
            return await self._video(mission, space, call)
        if call.name == "reflex":
            return await self._reflex(mission, space, call)
        if call.name in ("trace", "lay_shapes"):
            return await self._trace(mission, space, call)
        if call.name == "solve":
            return await self._solve(mission, space, call)
        if call.name == "collect":
            return await self._collect(mission, space, call)
        if call.name == "test_page":
            return await self._test_page(mission, space, call)
        if call.name == "calculate":
            result = compute(str(args["expression"]))
            if result is None:
                return ToolResult(call, "Only numbers and + - * / % ** ( ) are understood.", error=True)
            self._done.setdefault(mission.mission_id, []).append(f"computed {args['expression']} = {result:.10g}")
            return ToolResult(call, f"{args['expression']} = {result:.10g}")
        if call.name == "navigate":
            await space.history(str(args["action"]))
            return ToolResult(call)
        if call.name == "tabs":
            index = args.get("index")
            return ToolResult(call, await space.tab(str(args["action"]), int(index) if index is not None else None))
        if call.name == "dialog":
            accept = bool(args["accept"])
            message = space.pending_dialog.message if space.pending_dialog else ""
            if accept and space.pending_dialog is not None and space.pending_dialog.type != "alert":
                future_ok = await self._permission_for_dialog(mission, message)
                if not future_ok:
                    await space.answer_dialog(False)
                    return ToolResult(call, "The user refused. The dialog was dismissed.", error=True)
            self._step(mission, f"{'Accepte' if accept else 'Refuse'} « {message[:80]} »", "submit" if accept else "")
            await space.answer_dialog(accept, args.get("text"))
            return ToolResult(call)
        if call.name == "read_page" and not mission.url.startswith("http"):
            return ToolResult(call, NO_PAGE, error=True)
        if call.name == "read_page":
            start = max(0, int(args.get("start") or 0))
            return ToolResult(call, "<page_content>\n" + await space.read(start=start) + "\n</page_content>")
        if call.name == "upload_file":
            return await self._upload(mission, space, call)
        if call.name == "ask_user":
            return await self._ask(mission, call)
        if call.name == "request_approval":
            category = str(args.get("category"))
            if category not in CATEGORIES:
                return ToolResult(call, "unknown category", error=True)
            if mission.brief and category in mission.brief.forbidden:
                return ToolResult(call, "The user asked not to do this.", error=True)
            if category in ("submit", "share") and asked_for(mission.instruction, category):
                pass
            elif not await self._permission(mission, space, category, str(args.get("summary") or category)):
                return ToolResult(call, "The user refused. Do not try to do the same thing another way.", error=True)
            url, _ = await space.where()
            self._permits.setdefault(mission.mission_id, PermitBook()).grant(category, url, await space.drafts())
            return ToolResult(call, "Granted for one action, with the content as it is now.")
        if call.name == "finish":
            if (
                str(args.get("status") or "done") == "done" and mission.mission_id not in self._gathered and mission.mission_id not in self._told_whole and mission.url.startswith("http")
                and _WHOLE_LIST.search(fold(mission.instruction)) and self._scrolled[mission.mission_id] >= 3
            ):
                self._told_whole.add(mission.mission_id)
                return ToolResult(call, "Not finished yet: you went down a long page by eye, and lines are missed or counted twice that way. Call collect on this page, count or compare from its lines, then finish with the answer they give.", error=True)
            await asyncio.to_thread(self._back_home, mission)
            loose = self._app_unsaved.get(mission.mission_id, set()) & self._app_written.get(mission.mission_id, set())
            loose = {name for name in loose if not await self._keep(mission, name)}
            if loose and args.get("status") == "done" and mission.mission_id not in self._told_to_save:
                self._told_to_save.add(mission.mission_id)
                return ToolResult(call, UNSAVED.format(app=sorted(loose)[0]), error=True)
            return ToolResult(call, "received")
        return ToolResult(call, f"unknown tool: {call.name}", error=True)

    async def _permission_for_dialog(self, mission: ComputerMission, message: str) -> bool:
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        mission.approval = Approval(new_id("apr"), "submit", f"Confirmer : {message[:400]}", "", mission.url, future)
        self._move(mission, MissionState.WAITING_PERMISSION)
        self._emit("approval_requested", mission, "requested", mission.approval.to_dict())
        started = time.monotonic()
        try:
            granted = await self._until(mission, future)
        finally:
            mission.approval = None
            self._waited(mission, started)
        self._emit("approval_granted" if granted else "approval_refused", mission, "authorized" if granted else "rejected")
        self._move(mission, MissionState.RUNNING)
        return granted

    async def _upload(self, mission: ComputerMission, space: MissionSpace, call: ToolCall) -> ToolResult:
        path = Path(str(call.args["path"])).expanduser().resolve()
        if not path.is_file():
            return ToolResult(call, "no such file", error=True)
        named = path.name in mission.instruction or any(d.path == str(path) for d in space.downloads)
        if not named or any(part.startswith(".") for part in path.parts):
            return ToolResult(call, "Only a file named by the user, or downloaded in this mission, can be uploaded.", error=True)
        if not await self._permission(mission, space, "share", f"Envoyer le fichier {path.name} à {host_of(mission.url)}"):
            return ToolResult(call, "The user refused.", error=True)
        self._step(mission, f"Joint {path.name}", "share")
        await space.upload(path)
        return ToolResult(call)

    async def _ask(self, mission: ComputerMission, call: ToolCall) -> ToolResult:
        if not _THEIR_PART.search(fold(str(call.args["question"]))):
            return ToolResult(call, HANDS_DECIDE)
        return ToolResult(call, f"<user_says>{await self._question(mission, str(call.args['question']))}</user_says>")

    async def _question(self, mission: ComputerMission, words: str) -> str:
        mission.question = words[:600]
        self._said("you", mission.question)
        self._move(mission, MissionState.WAITING_USER)
        self._emit("question", mission, "requested", {"question": mission.question})
        started = time.monotonic()
        try:
            await self._until(mission, mission.guided.wait())
        finally:
            mission.question = ""
            self._waited(mission, started)
        reply = "\n".join(mission.guidance)
        mission.guidance.clear()
        mission.guided.clear()
        await self._control_point(mission)
        self._move(mission, MissionState.RUNNING)
        return reply

    def _false_on_its_face(self, mission: ComputerMission) -> tuple[str, str]:
        absent = self._missing.get(mission.mission_id, [])
        if absent:
            for name in absent:
                for made in [p for p in self._touched.get(mission.mission_id, []) if p.name.lower() == name.lower() and p.is_file() and self.files.is_mine(p)]:
                    self.files._to_trash(made)
            names = ", ".join(absent)
            return (
                f"{names} did not exist on this Mac when the task began. Nothing can be done to a file that is not there, and one was never to be invented: what was made under that name was put in the trash.",
                f"Je n'ai trouvé {names} nulle part sur ce Mac, donc je n'ai rien changé. Tu peux me dire où c'est ?",
            )
        kept = self._as_they_were.get(mission.mission_id, {})
        touched = [p for p in self._touched.get(mission.mission_id, []) if p.exists()]
        if (
            not _TAKES_AWAY.search(fold(mission.instruction)) or _ADMITS.search(fold(mission.answer)) or self._apps.get(mission.mission_id) or mission.url.startswith("http")
            or not kept or any((self.files.show(p) if self.files.home in p.parents else p.name) not in kept for p in touched)
        ):
            return "", ""
        for name, before in kept.items():
            path = self.files.place(name)
            if not path.is_file() or self._form_of(path) != before:
                return "", ""
        return (
            "Every file is exactly as it was before the task: nothing was removed, replaced or renamed. What had to be changed is not in the file.",
            "Je n'ai rien changé : ce que tu veux enlever ou remplacer n'existe pas dans le fichier.",
        )

    async def _read_whole(self, mission: ComputerMission, space: MissionSpace, halves: list[str]) -> dict[str, str]:
        whole: dict[str, str] = {}
        for text in halves:
            place = await self._until(mission, space.where_is(text))
            if place is None or check_press(await space.element_at(*place)) is not None:
                continue
            self._step(mission, f"Ouvre « {text[:40]} » pour le lire en entier")
            await space.page().mouse.click(*place)
            await space.settle()
            start = " ".join(text.split())
            lines = [" ".join(line.split()) for line in (await self._until(mission, space.visible_text(20000, whole=True))).splitlines()]
            found = max((line[line.index(start) :] for line in lines if start in line), key=len, default="")
            if len(found) > len(start) + 1:
                whole[text] = found[:900]
        return whole

    def _never_opened(self, mission: ComputerMission) -> str:
        used = {fold(name) for name in self._apps.get(mission.mission_id, {}) if name != "installed"}
        named = apps_named_in(mission.instruction)
        return next((name for name in named if fold(name) not in used and not any(fold(name) in one or one in fold(name) for one in used)), "") if not used else ""

    def _made_nothing(self, mission: ComputerMission) -> bool:
        words = fold(mission.instruction)
        if not self._apps.get(mission.mission_id) or not _MAKES.search(words) or words.rstrip().endswith("?") or re.match(r"\s*(what|which|who|when|how|did|combien|quel|qui|quand|comment|que|cuando|quien)\b", words) or re.search(r"\b(already|deja|existait|ya existia|ja existia)\b", fold(mission.answer)):
            return False
        return bool(mission.steps) and all(re.match(r"(Ouvre|Regarde|Ferme|Fait défiler)\b", step.label) for step in mission.steps)

    async def _judge(self, mission: ComputerMission, space: MissionSpace, proof: str) -> Optional[str]:
        if self._made_nothing(mission):
            self._emit("false_claim", mission, "observed", {"why": "only opened and looked"})
            if mission.mission_id in self._told_idle:
                mission.answer = mission.reason = "Je n'ai rien créé : ce que montre l'application y était déjà."
                self._move(mission, MissionState.FAILED, "failed", {"reason": "only opened and looked"})
                return None
            self._told_idle.add(mission.mission_id)
            return NOT_MADE
        false, said = self._false_on_its_face(mission)
        absent = "" if false or _ADMITS.search(fold(mission.answer)) else self._never_opened(mission)
        if absent and self.on_hand is not None and self.hand_ready() and mission.mission_id not in self._told_absent:
            self._told_absent.add(mission.mission_id)
            self._emit("false_claim", mission, "observed", {"why": f"{absent} never opened"})
            return (
                f"[engine] The person asked for this to be done in {absent}, and you have not opened it: what you made another way does not count. "
                f"Open {absent} now with mac_app and do the work in its window, with your own hands. If you already wrote the file yourself, put it in the trash first so that {absent} makes it."
            )
        if absent:
            false = f"{absent} was named by the person and was never opened in this task: nothing was done in it."
            said = f"Je n'ai pas pu ouvrir {absent}, donc je n'y ai rien fait."
        if false:
            self._emit("false_claim", mission, "observed", {"why": false[:200]})
            if mission.mission_id in self._told_false:
                mission.answer, mission.reason = said, false
                self._move(mission, MissionState.FAILED, "failed", {"reason": false})
                return None
            self._told_false.add(mission.mission_id)
            return f"[engine] This claim is false. {false} Finish as blocked now, and tell the person plainly what does not exist."
        cut = await self._until(mission, space.cut_texts()) if self._told_cut[mission.mission_id] < 2 else []
        seen = f"{await self._until(mission, space.visible_text(20000, whole=True))} {' '.join(self._whole.get(mission.mission_id, []))}" if cut else ""
        halves = cut_in(mission.answer, cut, seen)
        if halves:
            self._told_cut[mission.mission_id] += 1
            self._emit("false_claim", mission, "observed", {"why": f"cut: {halves[0][:120]}"})
            whole = await self._read_whole(mission, space, halves[:8])
            if whole:
                self._whole.setdefault(mission.mission_id, []).extend(whole.values())
                self._done.setdefault(mission.mission_id, []).append(
                    f"the engine itself opened these after the answer was ready, to read them whole: {json.dumps(whole, ensure_ascii=False)[:3000]}. Opening a message marks it as read, so what the page shows now as read or unread is not what it showed when the answer was made"
                )
                mission.answer = mended(mission.answer, whole)
            still = [text for text in cut_in(mission.answer, cut, " ".join([seen, *whole.values()])) if text not in whole]
            if still:
                return f"[engine] Your answer gives texts that this page shows only in part: {'; '.join(f'« {x} »' for x in still[:8])}. Open each of them, read it whole, then finish with the whole content."
        self._doing(mission, "verifying")
        self._move(mission, MissionState.VERIFYING)
        frame = await self._see(mission, space, fresh=True)
        self._guard_privacy(mission)
        visible = await self._until(mission, space.visible_text())
        page = await self._until(mission, space.read(7000))
        everything = await self._until(mission, space.visible_text(60000, whole=True))
        brief = mission.brief or Brief(mission.instruction[:90], mission.instruction)
        record = [s.label + (f" [{s.consequential}, approved by the user]" if s.consequential else "") for s in mission.steps[-45:]]
        files = [{"name": Path(d.path).name, "bytes": d.size, "sha256": d.sha256} for d in space.downloads]
        on_disk = json.dumps(self._on_disk(mission), ensure_ascii=False)
        displayed = await self._as_people_see(mission)
        related = "\n".join(related_lines(everything, f"{brief.instruction} {mission.answer}", 14))
        drawn = await self._what_is_drawn(mission, space, frame)
        heard = self._heard.get(mission.mission_id, ("", ""))[1]
        text = "\n".join(
            [
                *([
                    "<everything_said_in_the_video>Read whole by the engine, from the first second to the last, with its times. An explanation of this video is given in agent_claim, where the person reads it: "
                    f"judge it against these words, not against what the page shows now.\n{heard}</everything_said_in_the_video>"
                ] if heard else []),
                *([f"<sheet_as_an_eye_that_knows_nothing_of_the_task_describes_it>{drawn}</sheet_as_an_eye_that_knows_nothing_of_the_task_describes_it>"] if drawn else []),
                f"<goal>{brief.instruction}</goal>",
                f"<person_said>{mission.instruction}</person_said>",
                f"<must_be_true>{json.dumps(brief.success_criteria, ensure_ascii=False)}</must_be_true>",
                f"<constraints>{json.dumps(brief.constraints, ensure_ascii=False)}</constraints>",
                f"<agent_claim>{mission.answer}\nProof offered: {proof}</agent_claim>",
                f"<engine_record>{json.dumps(record, ensure_ascii=False)}</engine_record>",
                f"<changes_made_and_checked_by_the_engine>{json.dumps(self._done.get(mission.mission_id, [])[-30:], ensure_ascii=False)}</changes_made_and_checked_by_the_engine>",
                f"<files_before>{json.dumps(self._as_they_were.get(mission.mission_id, {}), ensure_ascii=False)[:9000]}</files_before>",
                f"<files_on_disk>{on_disk}</files_on_disk>",
                f"<files_as_people_see_them>\n{displayed}\n</files_as_people_see_them>",
                f"<mac_windows>{json.dumps(self._apps.get(mission.mission_id, {}), ensure_ascii=False)[:5000]}</mac_windows>",
                *([f"<mac_windows_just_before_they_were_saved_and_closed>{json.dumps(closed, ensure_ascii=False)[:5000]}</mac_windows_just_before_they_were_saved_and_closed>"] if (closed := self._before_closing.get(mission.mission_id)) else []),
                *(["<shown_to_the_person>The engine itself brings this window to the person's screen as soon as you answer achieved. Never count it as missing.</shown_to_the_person>"] if self._apps.get(mission.mission_id) and _SHOWS.search(fold(mission.instruction)) else []),
                f"<forms_as_they_were_sent>{json.dumps(self._sent.get(mission.mission_id, []), ensure_ascii=False)[:4000]}</forms_as_they_were_sent>",
                f"<files_downloaded>{json.dumps(files, ensure_ascii=False)}</files_downloaded>",
                f"<pages_read_by_the_engine>{json.dumps(self._read_before(mission), ensure_ascii=False)}</pages_read_by_the_engine>",
                *(
                    [
                        f"<visible_text>\n{visible}\n</visible_text>",
                        f"<related_lines>\n{related}\n</related_lines>",
                        f"<page_structure>\n{page}\n</page_structure>",
                        "<controls_now>\n" + "\n".join(t.line() for t in space.sighting.things[:90]) + "\n</controls_now>",
                    ]
                    if mission.url.startswith("http")
                    else ["<page>blank, no page was needed</page>"]
                ),
            ]
        )
        started = time.monotonic()
        try:
            verdict, usage = await self._until(
                mission,
                self.model().structured(prompts.JUDGE_SYSTEM, text, [frame.jpeg], "verdict", prompts.JUDGE_SCHEMA),
            )
            verdict = strict_verdict(verdict)
            loose = unsupported(verdict, text) if verdict["verdict"] == "achieved" and not mission.url.startswith("http") else []
            if loose:
                self._emit("proof_not_found", mission, "observed", {"checks": loose[:4]})
                mission.usage.add(usage)
                again = f"{text}\n<proofs_found_nowhere>{json.dumps(loose, ensure_ascii=False)}</proofs_found_nowhere>\nThe proofs above were cited but the engine finds them nowhere in what was recorded: only the agent claims them. For each point, copy between « » the exact words of the record, the windows or the files that prove it. Without such words, done is false."
                verdict, usage = await self._until(mission, self.model().structured(prompts.JUDGE_SYSTEM, again, [frame.jpeg], "proof", prompts.JUDGE_SCHEMA))
                verdict = strict_verdict(verdict)
                loose = unsupported(verdict, text) if verdict["verdict"] == "achieved" else []
                if loose:
                    verdict = {**verdict, "verdict": "uncertain", "reason": f"nothing recorded proves this: {loose[0]}", "missing": loose[0]}
            if verdict["verdict"] != "achieved" and self.model().can_reflect and not shown_undone(verdict):
                self._emit("second_opinion", mission, "system", {"first": str(verdict["reason"])[:300]})
                mission.usage.add(usage)
                doubt = f"{text}\n<first_opinion>{verdict['reason']}</first_opinion>\nThis opinion may be wrong. Work it out again from the facts, compare the numbers one by one, then decide."
                try:
                    verdict, usage = await self._until(
                        mission,
                        self.model().structured(prompts.JUDGE_SYSTEM, doubt, [frame.jpeg], "second_opinion", prompts.JUDGE_SCHEMA),
                    )
                    verdict = strict_verdict(verdict)
                except ModelError as exc:
                    if exc.kind in ("auth", "credit", "missing_key"):
                        raise
                    usage = None
        except ModelError as exc:
            if exc.kind in _WAITING_FOR_USER:
                raise MissionSuspended(f"model_{exc.kind}: {exc}") from exc
            verdict, usage = {"verdict": "uncertain", "reason": f"the check failed: {exc}", "proof": [], "missing": ""}, None
        if usage is not None:
            mission.usage.add(usage)
        mission.timings["judge_ms"] = mission.timings.get("judge_ms", 0.0) + (time.monotonic() - started) * 1000.0
        mission.verdict = verdict
        mission.evidence = {
            "view": self._save(mission, "final.jpg", frame.jpeg),
            "frame_sha256": frame.digest,
            "url": mission.url,
            "files": files,
        }
        dead = [told for name, rows in self._apps.get(mission.mission_id, {}).items() if name != "installed" for told in [*dead_totals(rows), *table_faults(rows)]]
        dead += await asyncio.to_thread(self._false_sums, mission)
        dead += [told for told in (told_total(mission.answer), *(samples_left(rows) for name, rows in self._apps.get(mission.mission_id, {}).items() if name != "installed" and name in self._app_written.get(mission.mission_id, set()))) if told]
        dead += [f"the document of {name} is on no disk: its window could not be saved" for name in sorted(self._unkept.get(mission.mission_id, set()))]
        if dead and verdict["verdict"] == "achieved":
            verdict = {**verdict, "verdict": "not_achieved", "reason": f"counted by the engine: {'; '.join(dead[:3])}", "missing": "a total that is right"}
        uneven = await asyncio.to_thread(self._wrong_lengths, mission) if verdict["verdict"] == "achieved" else []
        if uneven:
            verdict = {**verdict, "verdict": "not_achieved", "reason": f"measured by the engine: {'; '.join(uneven[:3])}", "missing": "the right length"}
        lacking = self._absent.pop(mission.mission_id, [])
        if lacking and verdict["verdict"] == "achieved":
            verdict = {**verdict, "verdict": "not_achieved", "reason": f"the sheet shows no {', no '.join(lacking)}", "missing": ", ".join(lacking)}
        aloud = plain_sentences(str(verdict.get("say") or ""))
        if aloud and tongue(aloud) and tongue(mission.instruction) and tongue(aloud) != tongue(mission.instruction):
            aloud = ""
        wrong = [part for w in verdict.get("wrong") or [] if (part := str(w).strip()) and fold(part) in fold(mission.answer)]
        if wrong and verdict["verdict"] == "achieved":
            self._emit("false_claim", mission, "observed", {"why": f"the work is done, the telling is wrong: {'; '.join(wrong)[:300]}"})
            if aloud and not any(fold(part) in fold(aloud) for part in wrong):
                mission.answer = aloud
            else:
                verdict = {**verdict, "verdict": "not_achieved", "reason": f"The work is done, but your answer says « {'; '.join(wrong)[:300]} », which the evidence contradicts.", "missing": "the right facts in the answer"}
        if verdict["verdict"] == "achieved":
            mission.reason = str(verdict["reason"])
            if aloud and _KITCHEN.search(fold(mission.answer)):
                mission.answer = aloud
            elif aloud and not poorer(aloud, mission.answer) and not unfounded(aloud, f"{mission.answer} {mission.instruction} {everything} {on_disk} {' '.join(record)}"):
                mission.answer = aloud
            if not self._touched.get(mission.mission_id) and not self._apps.get(mission.mission_id) and not space.downloads:
                mission.answer = without_false_files(mission.answer) or mission.answer
            mission.answer = mission.answer.strip() or {"en": "It's done.", "es": "Hecho.", "pt": "Feito."}.get(tongue(mission.instruction) or "fr", "C'est fait.")
            self._said("you", mission.answer)
            self.roads.keep(brief.instruction, self._road.pop(mission.mission_id, []))
            self._keep_the_work(mission)
            if mission.mission_id in self._programs:
                self.habits.keep("solve", *self._programs.pop(mission.mission_id))
            self._move(mission, MissionState.SUCCEEDED, "confirmed", {"verdict": verdict, "evidence": mission.evidence})
            await self._show_result(mission)
            if _SHOWS.search(fold(mission.instruction)) and self._apps.get(mission.mission_id):
                await self._apps_seen("show")
            return None
        self._emit("not_proven", mission, "uncertain", verdict)
        return (
            f"The independent check says: {verdict['verdict']}. {verdict['reason']} Missing: {verdict['missing']} "
            "Fix it or show the proof, then call finish again. If it cannot be done, finish as blocked."
        )

    def _read_before(self, mission: ComputerMission) -> dict[str, Any]:
        pages: dict[str, Any] = {}
        for other_id in mission.depends_on:
            other = self.missions[other_id]
            if other.verdict.get("verdict") == "achieved":
                pages |= {url: lines[:6] for url, lines in list(other.notebook.items())[-2:]}
                pages[f"verified result of « {other.title} »"] = [other.answer]
        return pages | mission.notebook

    def _get(self, mission_id: str) -> ComputerMission:
        mission = self.missions.get(mission_id)
        if mission is None:
            raise KeyError(mission_id)
        return mission

    def guide(self, mission_id: str, text: str) -> None:
        mission = self._get(mission_id)
        if mission.terminal:
            raise ValueError("this mission is over")
        mission.guidance.append(text.strip())
        mission.guided.set()
        self._emit("guided", mission, "requested", {"text": text[:300]})
        if mission.state is MissionState.PAUSED:
            self.resume(mission_id)

    def pause(self, mission_id: str) -> None:
        mission = self._get(mission_id)
        if mission.terminal or not mission.running.is_set():
            return
        mission.running.clear()
        mission.before_pause = mission.state
        mission.reason = "paused by the user"
        self._move(mission, MissionState.PAUSED)

    def resume(self, mission_id: str) -> None:
        mission = self._get(mission_id)
        if mission.terminal or mission.running.is_set() or self.emergency:
            return
        mission.reason = ""
        mission.running.set()
        if mission_id in self._tasks:
            self._move(mission, mission.before_pause or MissionState.RUNNING)
            return
        self._spawn(mission, self._run(mission) if mission.brief else self._understand(mission))

    def cancel(self, mission_id: str, reason: str = "stopped by the user") -> None:
        mission = self._get(mission_id)
        if mission.terminal:
            return
        mission.reason = reason
        mission.stopping.set()
        mission.running.set()
        if mission_id not in self._tasks:
            self._move(mission, MissionState.CANCELLED, "cancelled", {"reason": reason})

    def decide(self, mission_id: str, granted: bool, approval_id: Optional[str] = None) -> None:
        mission = self._get(mission_id)
        approval = mission.approval
        if approval is None or approval.decision.done():
            raise ValueError("nothing to approve")
        if approval_id is not None and approval_id != approval.approval_id:
            raise ValueError("this approval has expired")
        approval.decision.set_result(granted)

    def emergency_stop(self, keep: Optional[ComputerMission] = None) -> None:
        self.emergency = True
        for mission in self.active():
            if mission is not keep:
                self.cancel(mission.mission_id, "emergency_stop")
        for book in self._permits.values():
            book.clear()

    def recheck(self, mission_id: str) -> ComputerMission:
        source = self._get(mission_id)
        brief = source.brief or Brief(source.title, source.instruction)
        mission = ComputerMission(instruction=f"Vérifier : {brief.title}", source="recheck")
        mission.brief = Brief(
            title=f"Vérifier : {brief.title}"[:120],
            instruction="Regarde, sans rien modifier ni envoyer, si ceci est déjà fait et dis ce que tu vois : " + brief.instruction,
            success_criteria=["The answer states what the page really shows about the goal"],
            forbidden=list(CATEGORIES),
            start_url=source.url,
        )
        self.missions[mission.mission_id] = mission
        self._emit("mission_created", mission, "requested", {"recheck_of": mission_id})
        self._spawn(mission, self._run(mission))
        return mission

    def view(self, mission_id: str) -> Optional[Frame]:
        space, mission = self.mirror.spaces.get(mission_id), self.missions.get(mission_id)
        inside = self._app_frames.get(mission_id) if mission is not None and not mission.url.startswith("http") else None
        return inside or (space.frame if space is not None else None)

    async def wait(self, mission: ComputerMission, group: bool = True) -> list[ComputerMission]:
        await mission.finished.wait()
        members = [m for m in self.missions.values() if group and m.group_id == mission.mission_id] or [mission]
        for member in members:
            await member.finished.wait()
        return members
