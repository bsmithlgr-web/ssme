from __future__ import annotations

import asyncio
import hmac
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Optional
from urllib.parse import urlparse

import psutil
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agents.models.local_model import LocalModel
from agents.models.registry import _find_key, available_models
from core.computer_use.page_veil import is_messenger
from core.computer_use.engine import ALLOW_ME, ComputerUseEngine
from core.computer_use.mission import ComputerMission, MissionState
from core.computer_use.policy import host_of
from core.computer_use.reading import tongue
from core.computer_use.tongues import LANGUAGES, told
from core.missions.models import new_id, utc_now_iso
from runtime.mirror import Frame
from runtime.speech import NvidiaSpeech
from runtime.server.icons import AppIcon, read_icon, small_view

LIVE_FRAMES_PER_SECOND = 12.0
OVAL_FRAMES_PER_SECOND = 4.0
FILLERS = ("Voyons…", "Alors…", "Hmm, une seconde.", "Attends, je regarde…")
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "testserver"})
OVAL_MODES = frozenset({"presence", "listening", "activity", "multiprojection", "inspection", "creation", "discretion"})
PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
_KINDS = (
    ("messaging", ("whatsapp", "messenger", "slack", "telegram", "discord", "mail", "outlook", "instagram")),
    ("document", ("docs.", "notion", "office", "sheets", "slides", "wikipedia")),
    ("creative", ("canva", "figma", "excalidraw", "tldraw", "photopea")),
    ("crm", ("hubspot", "salesforce", "pipedrive")),
)
_LABELS = {
    "web.whatsapp.com": "WhatsApp",
    "mail.google.com": "Gmail",
    "docs.google.com": "Google Docs",
    "www.canva.com": "Canva",
    "excalidraw.com": "Excalidraw",
}
_CARD_STATUS = {
    MissionState.SUCCEEDED: "CONFIRMED",
    MissionState.WAITING_PERMISSION: "APPROVAL_REQUIRED",
    MissionState.WAITING_USER: "WAITING_USER",
    MissionState.PAUSED: "PAUSED",
    MissionState.UNCERTAIN: "UNCERTAIN",
    MissionState.FAILED: "FAILED",
    MissionState.CANCELLED: "CANCELLED",
}
_REASONS = {"this page is no longer open": "Rien n'est ouvert dans le miroir."}
_STATE_WORDS = {
    MissionState.CREATED: "Se prépare",
    MissionState.UNDERSTANDING: "Comprend ta demande",
    MissionState.WAITING_RESOURCE: "Attend son tour",
    MissionState.OBSERVING: "Regarde la page",
    MissionState.PLANNING: "Réfléchit",
    MissionState.VERIFYING: "Vérifie",
    MissionState.PAUSED: "En pause",
    MissionState.CANCELLED: "Arrêté",
}
ONLY_WRITES = (
    "Sur {app}, je peux écrire à quelqu'un, mais pas lire tes messages avec la clé d'essai NVIDIA : ils passeraient chez eux. "
    "Dis-moi à qui écrire et quoi, ou installe la clé d'un autre fournisseur."
)
PRIVATE = (
    "Je n'ouvre pas {app} avec la clé d'essai NVIDIA : tes messages passeraient chez eux, et leurs conditions l'interdisent. "
    "Il me faut une clé d'un autre fournisseur."
)
_PAUSE_REASONS = {
    "model_missing_key": "Il me manque la clé du modèle. Installe-la avec « ssme key », puis dis « reprends ».",
    "model_auth": "Le modèle refuse la clé installée. Vérifie-la avec « ssme key » : je garde ton travail en pause et je reprends tout seul dès qu'elle marche.",
    "model_credit": "Le modèle n'a plus de jetons. Je garde ton travail en pause et je reprends tout seul dès qu'ils reviennent.",
    "model_network": "Je n'arrive pas à joindre le modèle. Je suis en pause, et je reprends tout seul dès qu'il répond.",
    "model_rate": "Le modèle est saturé. Je suis en pause, et je reprends tout seul dans un instant.",
    "model_server": "Le modèle est en panne. Dis « reprends » dans un instant.",
}


def local_token(home: Path) -> str:
    path = home / "token"
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if len(value) >= 32:
            return value
    home.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(32)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(value)
    path.chmod(0o600)
    return value


def spoken(text: str, limit: int = 300) -> str:
    clean = re.sub(r"\s+", " ", re.sub(r"https?://\S+", "", text)).strip()
    if len(clean) <= limit:
        return clean
    out = ""
    for sentence in re.split(r"(?<=[.!?…])\s+", clean):
        if out and len(out) + len(sentence) > limit:
            break
        out = f"{out} {sentence}".strip()
        if len(out) > limit:
            return out[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "."
    return out


def language_of(text: str) -> str:
    english = len(re.findall(r"\b(the|and|is|are|you|your|it|to|of|with)\b", text.lower()))
    french = len(re.findall(r"\b(le|la|les|des|un|une|et|est|tu|je|ton|ta|pour|dans|c'est|j'ai)\b", text.lower()))
    return "en" if english > french else "fr"


def open_for_user(path: Path) -> None:
    if os.environ.get("SSME_SCREEN", "").lower() == "off":
        return
    if sys.platform == "win32":
        os.startfile(path)
        return
    opener = "/usr/bin/open" if sys.platform == "darwin" else shutil.which("xdg-open")
    if opener:
        subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=False)


def open_page_for_user(url: str) -> bool:
    if urlparse(url).scheme not in ("http", "https"):
        return False
    if os.environ.get("SSME_SCREEN", "").lower() == "off":
        return True
    if sys.platform == "win32":
        os.startfile(url)
        return True
    opener = "/usr/bin/open" if sys.platform == "darwin" else shutil.which("xdg-open")
    return bool(opener) and subprocess.run([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=20).returncode == 0


def app_of(url: str) -> tuple[str, str]:
    host = host_of(url)
    if not host:
        return "Web", "web"
    kind = next((name for name, marks in _KINDS if any(m in host for m in marks)), "web")
    label = _LABELS.get(host)
    if label is None:
        parts = [p for p in host.split(".") if p not in ("www", "app", "web")]
        label = parts[-2].capitalize() if len(parts) >= 2 else host
    return label, kind


class LanguageBody(BaseModel):
    language: str


class IntentBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    source: str = "text"
    wait: bool = False


class DecisionBody(BaseModel):
    approval_id: str
    op_kind: str = ""


class TextBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class ModeBody(BaseModel):
    mode: str


class EnabledBody(BaseModel):
    enabled: bool


class UrlBody(BaseModel):
    url: str


class Client:
    def __init__(self, socket: WebSocket) -> None:
        self.socket = socket
        self.messages: list[dict[str, Any]] = []
        self.frame: Optional[dict[str, Any]] = None
        self.wake = asyncio.Event()
        self.points = self.types = False

    def push(self, message: dict[str, Any]) -> None:
        self.messages.append(message)
        if len(self.messages) > 400:
            del self.messages[:200]
        self.wake.set()

    def push_frame(self, message: Optional[dict[str, Any]]) -> None:
        self.frame = message
        self.wake.set()

    async def pump(self) -> None:
        while True:
            await self.wake.wait()
            self.wake.clear()
            pending, self.messages = self.messages, []
            for message in pending:
                await self.socket.send_json(message)
            frame, self.frame = self.frame, None
            if frame is not None:
                await self.socket.send_json(frame)


class Hub:
    def __init__(self, engine: ComputerUseEngine) -> None:
        self.engine = engine
        self.clients: list[Client] = []
        self.language = self._chosen()
        self._rights_told: set[str] = set()
        self.mode: Optional[str] = None
        self.avatar_visible = True
        self.drawn: list[dict[str, Any]] = []
        self.live_sent = 0
        self._live_at = 0.0
        self._late: Optional[asyncio.TimerHandle] = None
        self._status: Optional[asyncio.TimerHandle] = None
        self._memory = (0.0, 0.0)
        self._after = ("calm", 0.0)
        self._filler = -1
        self.oval_open = False
        self.oval_sent = 0
        self._oval_at = 0.0
        self._icons: dict[str, Optional[AppIcon]] = {}
        self._jobs: set[asyncio.Task[None]] = set()
        engine.listen(self._event)
        engine.on_frame = self._frame
        engine.on_view = self._view
        engine.on_open = self.paper
        engine.on_open_page = open_page_for_user
        engine.on_hand = self.hand
        engine.hand_ready = lambda: bool(self.clients)
        engine.hand_points = lambda: any(client.points for client in self.clients)
        engine.hand_types = lambda: any(client.types for client in self.clients)
        self.hands: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._papers: set[asyncio.Task[None]] = set()
        engine.on_draw = self._drawing

    def paper(self, path: Path) -> None:
        if os.environ.get("SSME_SCREEN", "").lower() == "off":
            return
        if path.is_dir() and not path.suffix or not any(client.points for client in self.clients):
            open_for_user(path)
            return
        self._papers.add(task := asyncio.get_running_loop().create_task(self._to_the_mirror(path)))
        task.add_done_callback(self._papers.discard)

    async def _to_the_mirror(self, path: Path) -> None:
        if not (await self.hand({"do": "paper", "text": str(path)})).get("ok"):
            open_for_user(path)

    def broadcast(self, message: dict[str, Any]) -> None:
        for client in self.clients:
            client.push(message)

    def status_soon(self) -> None:
        if self._status is None:
            self._status = asyncio.get_running_loop().call_later(0.08, self._status_now)

    def _status_now(self) -> None:
        self._status = None
        self.broadcast({"type": "status", "data": self.status()})

    def focus(self) -> Optional[ComputerMission]:
        live = [m for m in self.engine.active() if m.mission_id in self.engine.mirror.spaces]
        waiting = [m for m in live if m.approval is not None and m.source != "trial"]
        return (waiting or live[::-1] or [None])[0]

    def _oval_frame(self, mission: ComputerMission, frame: Frame, now: bool = False) -> None:
        if not self.oval_open or not self.clients or mission is not self.focus():
            return
        if not now and time.monotonic() - self._oval_at < 1.0 / OVAL_FRAMES_PER_SECOND:
            return
        self._oval_at = time.monotonic()
        self.oval_sent += 1
        self.broadcast({"type": "oval_frame", "data": {"mission_id": mission.mission_id, "image_b64": small_view(frame.jpeg)}})

    def open_oval(self, opened: bool) -> None:
        self.oval_open = opened
        mission = self.focus()
        frame = self.engine.view(mission.mission_id) if mission else None
        if mission is not None and frame is not None:
            self._oval_frame(mission, frame, now=True)

    def _want_icon(self, mission: ComputerMission) -> None:
        host = host_of(mission.url)
        space = self.engine.mirror.spaces.get(mission.mission_id)
        if not host or space is None or host in self._icons:
            return
        self._icons[host] = None

        async def fetch() -> None:
            raw = await space.icon()
            self._icons[host] = read_icon(raw) if raw else None
            self.status_soon()

        job = asyncio.ensure_future(fetch())
        self._jobs.add(job)
        job.add_done_callback(self._finish_job)

    def _finish_job(self, job: "asyncio.Task[None]") -> None:
        self._jobs.discard(job)
        if not job.cancelled():
            job.exception()

    def _frame(self, mission: ComputerMission, frame: Frame) -> None:
        self._oval_frame(mission, frame)
        if mission.mission_id != self.engine.shown or not self.clients:
            return
        wait = self._live_at + 1.0 / LIVE_FRAMES_PER_SECOND - time.monotonic()
        if wait <= 0:
            self._send_live(mission, frame)
        elif self._late is None:
            self._late = asyncio.get_running_loop().call_later(wait, self._send_latest)

    def _send_latest(self) -> None:
        self._late = None
        mission = self.engine.missions.get(self.engine.shown or "")
        frame = self.engine.view(mission.mission_id) if mission else None
        if mission is not None and frame is not None:
            self._send_live(mission, frame)

    def _send_live(self, mission: ComputerMission, frame: Frame) -> None:
        self._live_at = time.monotonic()
        self.live_sent += 1
        message = {
            "type": "live_view",
            "data": {
                "visible": True,
                "mission_id": mission.mission_id,
                "title": mission.title,
                "app_label": app_of(mission.url)[0],
                "url": mission.url,
                "state": mission.state.value,
                "in_user_hands": self.engine.in_user_hands(mission.mission_id),
                "full": self.engine.wide,
                "image_b64": frame.base64(),
            },
        }
        for client in self.clients:
            client.push_frame(message)

    @staticmethod
    def patience(order: dict[str, Any]) -> float:
        if order.get("do") == "record":
            found = re.fullmatch(r"\d{1,3}(\.\d+)?", str(order.get("value") or ""))
            return 25.0 + min(float(found[0]) if found else 10.0, 120.0)
        return {"install": 180.0, "inspect": 120.0, "bluetooth": 25.0, "code": 100.0, "save": 45.0, "open": 30.0, "quit": 40.0}.get(str(order.get("do")), 15.0)

    async def hand(self, order: dict[str, Any]) -> dict[str, Any]:
        if not self.clients:
            return {"ok": False, "why": "the SSME application is not running"}
        name = new_id("hnd")
        waiting: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self.hands[name] = waiting
        self.broadcast({"type": "hand", "id": name, "data": order})
        try:
            return await asyncio.wait_for(waiting, self.patience(order))
        except asyncio.TimeoutError:
            return {"ok": False, "why": "the application did not answer"}
        finally:
            self.hands.pop(name, None)

    def _view(self, mission: Optional[ComputerMission]) -> None:
        if mission is None:
            for client in self.clients:
                client.push_frame(None)
                client.push({"type": "live_view", "data": {"visible": False}})
        else:
            self._send_latest()
        self.status_soon()

    def _drawing(self, drawing: dict[str, Any]) -> None:
        self.drawn = ([] if drawing["clear"] else self.drawn) + drawing["shapes"]
        self.broadcast({"type": "draw", "data": drawing})

    def _event(self, kind: str, mission: ComputerMission, data: dict[str, Any]) -> None:
        self._want_icon(mission)
        if kind == "activity":
            self.status_soon()
            return
        self._feel(kind, mission)
        if kind == "mission_created" and self.mode in ("discretion", "presence"):
            self.mode = None
        if kind == "mission_created" and mission.source == "voice":
            asyncio.get_running_loop().call_later(1.5, self._think_aloud, mission)
        if kind == "acknowledged" and mission.source not in ("cli", "watch", "trial"):
            self.broadcast({"type": "say", "data": {"text": spoken(self._words(mission, str(data["say"])), 160)}})
        elif kind == "approval_requested" and mission.approval is not None and mission.source != "trial":
            self.broadcast({"type": "approval_prompt", "data": self._approval(mission)})
        elif kind == "right_missing" and mission.source not in ("trial", "watch") and data["right"] not in self._rights_told:
            self._rights_told.add(str(data["right"]))
            self._notify(mission, "warning", "SSME", str(data["say"]), f"RIGHT_{str(data['right']).upper()}")
        elif kind == "question" and mission.question != ALLOW_ME:
            self._notify(mission, "warning", app_of(mission.url)[0] if mission.url.startswith("http") else "SSME", mission.question, "SIGN_IN")
        elif kind == "state:SUCCEEDED":
            talk = mission.verdict.get("kind") == "reply"
            self._notify(
                mission,
                "info" if talk else "success",
                "SSME" if talk else mission.title,
                mission.answer,
                "INFO" if talk else "CONFIRMED",
            )
        elif kind == "state:UNCERTAIN":
            words = mission.answer or "Je ne suis pas sûr d'avoir réussi."
            self._notify(mission, "warning", mission.title, words, "UNCERTAIN")
        elif kind == "state:FAILED":
            words = mission.answer or "Je n'ai pas réussi. Tu veux que je réessaie ?"
            if mission.reason.startswith("model_private"):
                place = mission.url or (mission.brief.start_url if mission.brief else "")
                words = (ONLY_WRITES if is_messenger(place) else PRIVATE).format(app=app_of(place)[0])
            self._notify(mission, "error", mission.title, words, "FAILED")
        elif kind == "state:PAUSED":
            text = next((v for k, v in _PAUSE_REASONS.items() if mission.reason.startswith(k + ":")), "")
            if text:
                self._notify(mission, "warning", mission.title, text, "PAUSED")
        if mission.mission_id == self.engine.shown and kind.startswith(("state:", "user_", "shown")):
            self._send_latest()
        self.status_soon()

    def _feel(self, kind: str, mission: ComputerMission) -> None:
        if mission.verdict.get("kind") == "reply":
            mood = "love" if mission.activity == "love" else "speaking"
        else:
            mood = {"state:SUCCEEDED": "success", "state:UNCERTAIN": "uncertain", "state:FAILED": "failed"}.get(kind, "")
        if mood and kind.startswith("state:"):
            self._after = (mood, time.monotonic())
            for wait in (5.1, 9.1):
                asyncio.get_running_loop().call_later(wait, self.status_soon)

    def activity(self, live: list[ComputerMission]) -> str:
        if self.engine.emergency:
            return "frozen"
        if any(m.approval is not None for m in live):
            return "approval"
        if any(self.engine.in_user_hands(m.mission_id) for m in live):
            return "protecting"
        if any(m.state is MissionState.WAITING_USER for m in live):
            return "needsYou"
        mood, at = self._after
        age = time.monotonic() - at
        if mood != "calm" and age < (5.0 if not live else 2.5):
            return mood
        moving = [m for m in live if m.state is not MissionState.PAUSED]
        if moving:
            latest = moving[-1].activity
            return "busy" if len(moving) > 1 and latest == "thinking" else latest
        if live:
            return "paused"
        return "proud" if mood == "success" and age < 9.0 else "calm"

    def _think_aloud(self, mission: ComputerMission) -> None:
        if mission.state is MissionState.UNDERSTANDING:
            self._filler = (self._filler + 1) % len(FILLERS)
            self.broadcast({"type": "say", "data": {"text": FILLERS[self._filler]}})

    def _chosen(self) -> str:
        try:
            kept = str(json.loads((self.engine.home / "settings.json").read_text(encoding="utf-8")).get("language"))
        except (OSError, ValueError, AttributeError):
            kept = ""
        return kept if kept in LANGUAGES else "en"

    def choose(self, language: str) -> None:
        self.language = language
        record = self.engine.home / "settings.json"
        record.write_text(json.dumps({"language": language}), encoding="utf-8")
        record.chmod(0o600)
        self.status_soon()

    def _label(self, french: str) -> str:
        return told(french, self.language)

    def _words(self, mission: ComputerMission, french: str) -> str:
        return told(french, tongue(mission.instruction) or self.language)

    def _notify(self, mission: ComputerMission, level: str, title: str, body: str, status: str) -> None:
        if mission.source in ("watch", "trial"):
            return
        title, body = self._label(title), self._words(mission, body)
        self.broadcast(
            {
                "type": "notification",
                "data": {
                    "id": new_id("ntf"),
                    "level": level,
                    "title": title,
                    "body": body[:1200],
                    "speak": "" if mission.source in ("cli", "trial") else spoken(body),
                    "mission_id": mission.mission_id,
                    "status": status,
                    "evidence_digest": mission.evidence.get("frame_sha256"),
                    "timestamp": utc_now_iso(),
                },
            }
        )

    def _approval(self, mission: ComputerMission) -> dict[str, Any]:
        approval = mission.approval
        assert approval is not None
        return {
            "mission_id": mission.mission_id,
            "approval_id": approval.approval_id,
            "objective": self._words(mission, approval.summary),
            "op_kind": approval.word or approval.category,
            "target_resource": host_of(approval.url) or mission.app,
            "payload_preview": approval.content[:600],
            "speak": "" if mission.source in ("cli", "trial") else spoken(self._words(mission, approval.summary), 160),
        }

    def memory_mb(self) -> float:
        at, value = self._memory
        if time.monotonic() - at > 5.0:
            value = 0.0
            root = psutil.Process()
            for process in [root, *root.children(recursive=True)]:
                try:
                    value += process.memory_info().rss / 1048576.0
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            self._memory = (time.monotonic(), value)
        return round(value, 1)

    def oval_mode(self, live: list[ComputerMission]) -> str:
        if self.mode is not None:
            return self.mode
        if self.engine.shown:
            return "activity"
        return "presence" if not live else "activity" if len(live) == 1 else "multiprojection"

    def _card(self, mission: ComputerMission, with_image: bool) -> dict[str, Any]:
        label, kind = app_of(mission.url or (mission.brief.start_url if mission.brief else ""))
        if mission.app and not host_of(mission.url):
            label, kind = mission.app, "native_os"
        steps = [self._label(s.label) for s in mission.steps]
        waiting = self._words(mission, mission.approval.summary if mission.approval else mission.question)
        summary = waiting or (mission.answer if mission.terminal else "") or (steps[-1] if steps else self._label(_STATE_WORDS.get(mission.state, "Au travail")))
        criteria = mission.brief.success_criteria if mission.brief else []
        card: dict[str, Any] = {
            "id": mission.mission_id,
            "projection_id": mission.mission_id,
            "mission_id": mission.mission_id,
            "app_id": f"app:{host_of(mission.url) or mission.app.lower() or 'web'}",
            "app_kind": kind,
            "app_label": label,
            "object_title": mission.title,
            "title": mission.title,
            "resource_id": mission.brief.resource if mission.brief else "",
            "status": _CARD_STATUS.get(mission.state, "ACTIVE"),
            "execution_mode": "EXCLUSIVE" if mission.brief and mission.brief.resource else "PARALLEL_DISTINCT",
            "summary": summary[:300],
            "preview_lines": steps[-3:],
            "completed_steps": steps[-6:],
            "pending_steps": [] if mission.terminal else criteria[:4],
            "stale": False,
            "proof_confirmed": mission.verdict.get("verdict") == "achieved",
        }
        if mission.evidence.get("frame_sha256"):
            card["evidence_digest"] = mission.evidence["frame_sha256"]
        icon = self._icons.get(host_of(mission.url))
        if icon is None and label in self.engine.app_icons and label == mission.app:
            icon = self._icons[f"app:{label}"] = self._icons.get(f"app:{label}") or read_icon(self.engine.app_icons[label])
        if icon is not None:
            card |= {"app_icon_b64": icon.png_b64, "tint": icon.tint}
        frame = self.engine.view(mission.mission_id) if with_image else None
        if frame is not None:
            card["image_b64"] = frame.base64()
        return card

    def _creation(self, missions: list[ComputerMission]) -> Optional[dict[str, Any]]:
        for mission in reversed(missions):
            for item in reversed(mission.evidence.get("files") or []):
                path = self.engine.mirror.downloads_dir / mission.mission_id / item["name"]
                if path.suffix.lower() in PICTURES and path.is_file():
                    return {**self._card(mission, False), "artifact_path": str(path), "preview_png_path": str(path), "artifact_kind": "image"}
        return None

    def status(self) -> dict[str, Any]:
        everything = [m for m in self.engine.missions.values() if m.verdict.get("kind") != "reply"]
        live = [m for m in everything if not m.terminal]
        ended = [m for m in everything if m.terminal][-6:]
        waiting = [m for m in live if m.approval is not None and m.source != "trial"]
        mode = self.oval_mode(live)
        images = mode == "inspection"
        cards = [self._card(m, images) for m in (live + ended[::-1])[:8]]
        frames = sum(s.stats.frames for s in self.engine.mirror.spaces.values())
        if self.engine.emergency:
            state, emotion = "EMERGENCY_STOP", "frozen_stop"
        elif waiting:
            state, emotion = "APPROVAL_REQUIRED", "concerned"
        elif any(m.state is MissionState.WAITING_USER for m in live):
            state, emotion = "EXECUTING", "curious"
        elif live:
            state, emotion = "EXECUTING", "focused"
        elif ended and ended[-1].state is MissionState.UNCERTAIN:
            state, emotion = "UNCERTAIN", "hesitation"
        else:
            state, emotion = "IDLE", "calm"
        return {
            "engine": {
                "state": state,
                "safe_mode": True,
                "dry_run": self.engine.prepare_only,
                "backend": "mirror_chromium",
                "planner_mode": self.model_name(),
                "emergency_stopped": self.engine.emergency,
                "active_missions": len(live),
            },
            "metrics": {"ram_mb": self.memory_mb(), "screencast_frames": frames},
            "active_lanes": [
                {
                    "mission_id": m.mission_id,
                    "lane_id": m.group_id or m.mission_id,
                    "objective": m.title,
                    "state": m.state.value,
                    "target_resource": app_of(m.url)[0],
                    "surface_id": "mirror",
                    "reason": m.reason or (m.steps[-1].label if m.steps else ""),
                }
                for m in live
            ],
            "pending_approvals": [self._approval(m) for m in waiting],
            "results": [
                {
                    "mission_id": m.mission_id,
                    "status": _CARD_STATUS[m.state],
                    "objective": m.title,
                    "reason": m.reason,
                    "evidence_digest": m.evidence.get("frame_sha256"),
                    "target_resource": app_of(m.url)[0],
                    "uncertain_ops": [s.label for s in m.steps if s.consequential] if m.state is MissionState.UNCERTAIN else [],
                }
                for m in ended[::-1]
            ],
            "world_mirror": {
                "mode": mode,
                "active_presences": [
                    {
                        "app_id": card["app_id"],
                        "display_name": card["app_label"],
                        "kind": card["app_kind"],
                        "surface_id": card["mission_id"],
                        "session_status": "connected",
                        "object_count": 1,
                    }
                    for card in cards
                    if card["mission_id"] in self.engine.mirror.spaces
                ],
                "projections": cards,
                "latest_creation": self._creation(ended),
                "channels": {
                    "active_channels": len(self.engine.mirror.spaces),
                    "total_allocated": self.engine.limits.max_missions,
                    "physical_cursor_hijacks": 0,
                },
            },
            "avatar_behavior": {
                "emotion": emotion,
                "intensity": 0.8 if live else 0.4,
                "vocal_tone": "calm",
                "oval_mode": mode,
                "split_droplets": len(live) if len(live) > 1 else 0,
                "visible": self.avatar_visible,
                "reason": f"{len(live)} mission(s)",
                "activity": self.activity(live),
            },
        }

    def model_name(self) -> str:
        model = self.engine._model
        return f"{model.provider}:{model.model_id}" if model is not None else "not connected"


def nvidia_speech() -> Optional[NvidiaSpeech]:
    key, _ = _find_key("nvidia")
    return NvidiaSpeech(key) if key else None


def create_app(engine: ComputerUseEngine, token: str, speech: Optional[NvidiaSpeech] = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await engine.start()
        app.state.hub = Hub(engine)
        eye = LocalModel() if LocalModel.possible() else None
        engine.eye = eye.name if eye is not None else None
        engine.sight = eye
        if speech is not None:
            await speech.start()
        try:
            yield
        finally:
            if speech is not None:
                await speech.stop()
            await engine.stop()
            if eye is not None:
                await eye.aclose()

    app = FastAPI(title="SSME", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def trusted(headers: Any) -> bool:
        host = str(headers.get("host") or "").rsplit(":", 1)[0]
        given = str(headers.get("x-ssme-token") or "")
        return host in LOCAL_HOSTS and "origin" not in headers and hmac.compare_digest(given.encode(), token.encode())

    async def guard(request: Request) -> None:
        if not trusted(request.headers):
            raise HTTPException(401, "local token required")

    def hub() -> Hub:
        return app.state.hub  # type: ignore[no-any-return]

    def known(mission_id: str) -> ComputerMission:
        mission = engine.missions.get(mission_id)
        if mission is None:
            raise HTTPException(404, "unknown mission")
        return mission

    def attempt(work: Any, *args: Any) -> Any:
        try:
            return work(*args)
        except ValueError as exc:
            raise HTTPException(409, told(_REASONS.get(str(exc), str(exc)), app.state.hub.language)) from exc

    lock = [Depends(guard)]

    @app.get("/")
    async def alive() -> dict[str, Any]:
        return {"name": "ssme", "ready": True}

    @app.get("/api/status", dependencies=lock)
    async def status() -> dict[str, Any]:
        return hub().status()

    @app.get("/api/model", dependencies=lock)
    async def model() -> dict[str, Any]:
        choices = await asyncio.to_thread(available_models)
        return {"active": hub().model_name(), "keys": [{"provider": c.provider, "source": c.source} for c in choices]}

    @app.post("/api/model/reload", dependencies=lock)
    async def reload_model() -> dict[str, Any]:
        await engine.reload_model()
        return await model()

    @app.post("/api/intent", dependencies=lock)
    async def intent(body: IntentBody) -> dict[str, Any]:
        mission = attempt(engine.submit, body.text, body.source)
        members = await engine.wait(mission) if body.wait else [mission]
        return {"mission_id": mission.mission_id, "missions": [m.to_dict() for m in members]}

    app.post("/api/missions", dependencies=lock)(intent)

    @app.get("/api/missions", dependencies=lock)
    async def missions() -> list[dict[str, Any]]:
        return [m.to_dict() for m in engine.missions.values()]

    @app.get("/api/missions/{mission_id}", dependencies=lock)
    async def one(mission_id: str) -> dict[str, Any]:
        return known(mission_id).to_dict()

    @app.get("/api/missions/{mission_id}/events", dependencies=lock)
    async def events(mission_id: str, offset: int = Query(0, ge=0)) -> list[dict[str, Any]]:
        known(mission_id)
        return engine.journal.query(mission_id=mission_id, limit=500, offset=offset)

    @app.get("/api/missions/{mission_id}/view", dependencies=lock)
    async def view(mission_id: str) -> Response:
        known(mission_id)
        frame = engine.view(mission_id)
        if frame is None:
            raise HTTPException(404, "this page is no longer open")
        return Response(frame.jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/missions/{mission_id}/approve", dependencies=lock)
    async def approve(mission_id: str, body: DecisionBody) -> dict[str, Any]:
        known(mission_id)
        attempt(engine.decide, mission_id, True, body.approval_id)
        return {"ok": True}

    @app.post("/api/missions/{mission_id}/reject", dependencies=lock)
    async def reject(mission_id: str, body: DecisionBody) -> dict[str, Any]:
        known(mission_id)
        attempt(engine.decide, mission_id, False, body.approval_id)
        return {"ok": True}

    @app.post("/api/missions/{mission_id}/guide", dependencies=lock)
    async def guide(mission_id: str, body: TextBody) -> dict[str, Any]:
        known(mission_id)
        attempt(engine.guide, mission_id, body.text)
        return {"ok": True}

    @app.post("/api/missions/{mission_id}/{verb}", dependencies=lock)
    async def control(mission_id: str, verb: str) -> dict[str, Any]:
        mission = known(mission_id)
        verbs = {
            "pause": engine.pause,
            "resume": engine.resume,
            "cancel": engine.cancel,
            "show": engine.show,
            "take-over": engine.take_over,
            "give-back": engine.give_back,
        }
        if verb == "reconcile":
            return attempt(engine.recheck, mission_id).to_dict()  # type: ignore[no-any-return]
        if verb not in verbs:
            raise HTTPException(404, "unknown action")
        if verb == "show" and await engine.show_app(mission_id):
            return {"ok": True, "mission_id": mission_id}
        attempt(verbs[verb], mission_id)
        return {"ok": True, "state": mission.state.value}

    @app.post("/api/hide", dependencies=lock)
    async def hide() -> dict[str, Any]:
        return {"ok": engine.hide()}

    @app.post("/api/open", dependencies=lock)
    async def open_for_user(body: UrlBody) -> dict[str, Any]:
        if urlparse(body.url).scheme not in ("http", "https"):
            raise HTTPException(422, "only web addresses open here")
        return engine.open_for_user(body.url).to_dict()

    @app.post("/api/quit", dependencies=lock)
    async def leave() -> dict[str, Any]:
        asyncio.get_running_loop().call_later(0.2, os.kill, os.getpid(), signal.SIGTERM)
        return {"ok": True}

    @app.post("/api/emergency-stop", dependencies=lock)
    async def emergency() -> dict[str, Any]:
        engine.emergency_stop()
        hub().status_soon()
        return {"ok": True}

    @app.post("/api/resume", dependencies=lock)
    async def resume_all() -> dict[str, Any]:
        engine.emergency = False
        hub().status_soon()
        return {"ok": True}

    @app.post("/api/rights/{right}", dependencies=lock)
    async def right(right: str) -> dict[str, Any]:
        if right not in ("hands", "eyes"):
            raise HTTPException(404, "unknown right")
        await engine.open_right(right)
        return {"ok": True}

    @app.post("/api/language", dependencies=lock)
    async def language(body: LanguageBody) -> dict[str, Any]:
        if body.language not in LANGUAGES:
            raise HTTPException(422, "unknown language")
        hub().choose(body.language)
        return {"ok": True, "language": body.language}

    @app.post("/api/dry-run", dependencies=lock)
    async def prepare_only(body: EnabledBody) -> dict[str, Any]:
        engine.prepare_only = body.enabled
        hub().status_soon()
        return {"ok": True, "enabled": engine.prepare_only}

    @app.post("/api/oval/mode", dependencies=lock)
    async def oval(body: ModeBody) -> dict[str, Any]:
        if body.mode not in OVAL_MODES:
            raise HTTPException(422, "unknown mode")
        hub().mode = body.mode if body.mode in ("inspection", "discretion", "presence") else None
        hub().status_soon()
        return {"ok": True}

    @app.get("/api/voice", dependencies=lock)
    async def voice() -> dict[str, Any]:
        return speech.report() if speech is not None else {"speaks": "mac", "hears": "mac", "speakers": [], "ears": []}

    @app.post("/api/voice/speak", dependencies=lock)
    async def speak(body: TextBody) -> Response:
        if speech is None or not speech.speaks:
            return Response(status_code=204)
        parts = speech.say(body.text, language_of(body.text))
        first = await anext(parts, None)
        if first is None:
            return Response(status_code=204)

        async def sound() -> AsyncIterator[bytes]:
            yield first
            async for part in parts:
                yield part

        return StreamingResponse(sound(), media_type="audio/L16;rate=24000;channels=1")

    @app.websocket("/voice")
    async def hear(socket: WebSocket) -> None:
        if not trusted(socket.headers) or speech is None or not speech.hears:
            await socket.close(code=4404)
            return
        await socket.accept()
        heard: asyncio.Queue[Optional[bytes]] = asyncio.Queue()

        async def sound() -> AsyncIterator[bytes]:
            while (part := await heard.get()) is not None:
                yield part

        async def tell() -> None:
            async for text, final in speech.hear(sound()):
                await socket.send_json({"text": text, "final": final})
            await socket.send_json({"text": "", "final": True, "end": True})

        teller = asyncio.ensure_future(tell())
        try:
            while True:
                message = await socket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("bytes"):
                    heard.put_nowait(message["bytes"])
                elif message.get("text") == "end":
                    heard.put_nowait(None)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            heard.put_nowait(None)
            teller.cancel()
            await asyncio.gather(teller, return_exceptions=True)

    @app.post("/api/barge-in", dependencies=lock)
    async def barge_in() -> dict[str, Any]:
        return {"ok": True, "interrupted_mission_ids": []}

    @app.get("/api/peek", dependencies=lock)
    async def peek() -> Response:
        live = [m.mission_id for m in engine.active() if m.mission_id in engine.mirror.spaces]
        chosen = engine.shown or (live[-1] if live else "")
        if not chosen:
            raise HTTPException(404, "nothing is open")
        return await view(chosen)

    @app.get("/api/artifacts/preview", dependencies=lock)
    async def artifact(path: str) -> Response:
        target = Path(path).resolve()
        roots = (engine.mirror.downloads_dir.resolve(), (engine.home / "evidence").resolve())
        kind = PICTURES.get(target.suffix.lower())
        if kind is None or not any(target.is_relative_to(r) for r in roots) or not target.is_file():
            raise HTTPException(404, "no such picture")
        return Response(target.read_bytes(), media_type=kind)

    @app.websocket("/ws")
    async def live(socket: WebSocket) -> None:
        if not trusted(socket.headers):
            await socket.close(code=4401)
            return
        await socket.accept()
        client = Client(socket)
        center = hub()
        center.clients.append(client)
        client.push({"type": "status", "data": center.status()})
        pump = asyncio.ensure_future(client.pump())
        client.push({"type": "draw", "data": {"clear": True, "shapes": center.drawn}})
        if engine.shown:
            center._send_latest()
        else:
            client.push({"type": "live_view", "data": {"visible": False}})
        try:
            while True:
                await receive(center, client, await socket.receive_json())
        except (WebSocketDisconnect, RuntimeError, ValueError):
            pass
        finally:
            center.clients.remove(client)
            pump.cancel()

    async def receive(center: Hub, client: Client, message: Any) -> None:
        if not isinstance(message, dict):
            return
        kind = message.get("type")
        if kind == "status":
            client.push({"type": "status", "data": center.status()})
        elif kind == "intent" and str(message.get("text") or "").strip():
            engine.submit(str(message["text"]), str(message.get("source") or "text"))
        elif kind == "barge_in":
            client.push({"type": "barge_in_ack", "data": {"latency_ms": 0.0, "interrupted_mission_ids": []}})
        elif kind == "hand_ready":
            client.points, client.types = bool(message.get("pointer")), bool(message.get("types"))
        elif kind == "avatar_visibility":
            center.avatar_visible = bool(message.get("visible"))
        elif kind == "oval_mode" and message.get("mode") in OVAL_MODES:
            center.mode = message["mode"] if message["mode"] in ("inspection", "discretion", "presence") else None
            center.status_soon()
        elif kind == "oval_open":
            center.open_oval(bool(message.get("open")))
        elif kind == "hand_done":
            waiting = center.hands.pop(str(message.get("id")), None)
            if waiting is not None and not waiting.done():
                waiting.set_result(message.get("data") if isinstance(message.get("data"), dict) else {})
        elif kind == "user_input" and isinstance(message.get("event"), dict):
            try:
                await engine.user_input(str(message.get("mission_id")), message["event"])
            except Exception as exc:
                client.push({"type": "input_refused", "data": {"reason": str(exc)[:200]}})

    return app
