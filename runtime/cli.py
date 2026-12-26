from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from core.computer_use.reading import tongue
from core.computer_use.tongues import told as told_in
from runtime.version import VERSION

DEFAULT_PORT = 8765
ENDINGS = {"SUCCEEDED": 0, "UNCERTAIN": 2, "FAILED": 1, "CANCELLED": 1}


def home() -> Path:
    return Path(os.environ.get("SSME_HOME", "~/.ssme")).expanduser()


def port() -> int:
    return int(os.environ.get("SSME_PORT", DEFAULT_PORT))


class Daemon:
    def __init__(self) -> None:
        from runtime.server.daemon import local_token

        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{port()}",
            headers={"x-ssme-token": local_token(home())},
            timeout=30.0,
            trust_env=False,
        )

    def alive(self) -> bool:
        try:
            return self.http.get("/").json().get("name") == "ssme"
        except (httpx.HTTPError, ValueError):
            return False

    def start(self) -> None:
        if self.alive():
            return
        log = home() / "daemon.log"
        home().mkdir(parents=True, exist_ok=True)
        with log.open("ab") as out:
            subprocess.Popen(
                [sys.executable, "-m", "runtime.cli", "serve"],
                stdout=out,
                stderr=out,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
                cwd=Path(__file__).resolve().parents[1],
            )
        for _ in range(120):
            if self.alive():
                return
            time.sleep(0.25)
        raise SystemExit(f"The engine does not start. Details: {log}")

    def get(self, path: str) -> Any:
        return self._read(self.http.get(path))

    def post(self, path: str, body: Optional[dict[str, Any]] = None) -> Any:
        return self._read(self.http.post(path, json=body))

    def _read(self, response: httpx.Response) -> Any:
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise SystemExit(f"Refused ({response.status_code}): {detail}")
        return response.json()


def serve() -> int:
    import uvicorn

    from agents.models.registry import build_model
    from core.computer_use.engine import ComputerUseEngine
    from runtime.server.daemon import create_app, local_token, nvidia_speech

    engine = ComputerUseEngine(home(), build_model)
    uvicorn.run(
        create_app(engine, local_token(home()), nvidia_speech()), host="127.0.0.1", port=port(), log_level="warning", access_log=False
    )
    return 0


def run(daemon: Daemon, text: str, as_json: bool) -> int:
    first = daemon.post("/api/intent", {"text": text, "source": "cli"})["mission_id"]
    told: dict[str, int] = {}
    asked: set[str] = set()
    while True:
        everything = daemon.get("/api/missions")
        group = [m for m in everything if m["mission_id"] == first or m["group_id"] == first]
        for mission in group:
            seen = told.get(mission["mission_id"], 0)
            for step in mission["steps"][seen:]:
                print(f"  {told_in(step['label'], tongue(text) or 'en')}", file=sys.stderr)
            told[mission["mission_id"]] = len(mission["steps"])
            handle_wait(daemon, mission, asked)
        if group and all(m["state"] in ENDINGS for m in group):
            break
        stuck = [m for m in group if m["state"] == "PAUSED" and str(m["reason"]).startswith("model_")]
        if stuck:
            print(f"Paused: {stuck[0]['reason']}", file=sys.stderr)
            return 3
        time.sleep(0.3)
    if as_json:
        print(json.dumps(group, ensure_ascii=False, indent=2))
    else:
        for mission in group:
            print(f"[{mission['state']}] {mission['title']}\n{mission['answer'] or mission['reason']}")
    return max(ENDINGS[m["state"]] for m in group)


def handle_wait(daemon: Daemon, mission: dict[str, Any], asked: set[str]) -> None:
    approval = mission["approval"]
    base = f"/api/missions/{mission['mission_id']}"
    if approval and approval["approval_id"] not in asked:
        asked.add(approval["approval_id"])
        print(f"\nYour approval is needed: {approval['summary']}\n{approval['content']}", file=sys.stderr)
        if sys.stdin.isatty():
            print("Do you accept? [yes/no] ", end="", file=sys.stderr, flush=True)
            yes = sys.stdin.readline().strip().lower() in ("oui", "o", "yes", "y")
            daemon.post(f"{base}/{'approve' if yes else 'reject'}", {"approval_id": approval["approval_id"]})
    question = mission["question"]
    key = f"{mission['mission_id']}:{question}"
    if question and key not in asked:
        asked.add(key)
        print(f"\nQuestion: {question}", file=sys.stderr)
        if sys.stdin.isatty():
            print("> ", end="", file=sys.stderr, flush=True)
            daemon.post(f"{base}/guide", {"text": sys.stdin.readline().strip() or "Continue."})


def keep(provider: str, value: str) -> bool:
    from agents.models.registry import _from_keychain, keychain_service

    if sys.platform.startswith("linux"):
        words = ["secret-tool", "store", "--label", "SSME", "service", keychain_service(provider), "account", getpass.getuser()]
        if shutil.which(words[0]) is None:
            return False
        subprocess.run(words, input=value, text=True, capture_output=True, check=False)
        return _from_keychain(provider) == value
    order = f'add-generic-password -U -a "{getpass.getuser()}" -s "{keychain_service(provider)}" -w "{value}"\n'
    subprocess.run(["/usr/bin/security", "-i"], input=order, text=True, capture_output=True, check=False)
    return _from_keychain(provider) == value


def ask_in_window(provider: str) -> str:
    text = (
        f"Paste your {provider.capitalize()} key here with Cmd+V, then click Save. "
        "You may paste a whole message: only the keys are kept, in the keychain of your Mac."
    )
    script = (
        f'display dialog "{text}" default answer "" with title "SSME" buttons {{"Cancel", "Save"}} '
        'default button "Save" cancel button "Cancel" with icon note giving up after 900'
    )
    done = subprocess.run(
        ["/usr/bin/osascript", "-e", "activate", "-e", script, "-e", "text returned of result"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else ""


def keys_in(provider: str, text: str) -> list[str]:
    if provider == "nvidia":
        return list(dict.fromkeys(re.findall(r"nvapi-[A-Za-z0-9_-]{30,}", text)))
    value = text.strip()
    clean = len(value) >= 20 and not any(c.isspace() or c in "\"'\\" for c in value)
    return [value] if clean else []


def store_key(provider: str, window: bool) -> int:
    if window:
        pasted = ask_in_window(provider)
    else:
        pasted = getpass.getpass(f"Paste your {provider} key, then Return (nothing is shown): ")
    found = keys_in(provider, pasted)
    if not found:
        print("No key was recognised. Nothing was saved.")
        return 1
    names = [provider, *(f"{provider}.voice{n}" for n in range(1, len(found)))]
    if not all(keep(name, value) for name, value in zip(names, found)):
        print("The keychain did not keep the key.")
        return 1
    print(f"{len(found)} key(s) saved in the keychain.")
    return tune(None) if provider == "nvidia" else check_model()


def tune(only: Optional[str]) -> int:
    import asyncio

    from agents.models.base import ModelError
    from agents.models.calibration import calibrate
    from agents.models.registry import _find_key

    key, _ = _find_key("nvidia")
    if not key:
        print("No NVIDIA key. Add one with: ./ssme key nvidia")
        return 1
    print("Looking at which models answer; each one then clicks 6 targets.", flush=True)
    try:
        best = asyncio.run(calibrate(key, home(), lambda line: print(line, flush=True), only))
    except ModelError as exc:
        print(f"NVIDIA refuses ({exc.kind}): {exc}")
        return 1
    if best is None:
        print("No model is precise enough.")
        return 1
    print(f"Chosen: {best.model}, {best.hits}/{best.tries} targets, {best.pace:.1f} s an answer.")
    daemon = Daemon()
    if daemon.alive():
        daemon.post("/api/model/reload")
    return 0


def check_model() -> int:
    import asyncio

    from agents.models.base import ModelError
    from agents.models.registry import build_model

    schema = {
        "type": "object",
        "properties": {"ready": {"type": "boolean"}},
        "required": ["ready"],
        "additionalProperties": False,
    }

    async def ask() -> str:
        model = build_model()
        try:
            data, usage = await model.structured("Answer with ready set to true.", "Ready?", [], "check", schema)
            return f"{model.provider} · {model.model_id} : {data} ({usage.to_dict()})"
        finally:
            await model.aclose()

    try:
        print(asyncio.run(ask()))
    except ModelError as exc:
        print(f"The model does not answer ({exc.kind}): {exc}")
        return 1
    return 0


def update(wanted: bool) -> int:
    from runtime.updates import UpdateTrouble, install, latest

    try:
        release = latest()
        if not release.newer:
            print(f"SSME {VERSION} is up to date.")
            return 0
        print(f"SSME {release.version} is out; you have {VERSION}.\n{release.notes}\n{release.page}")
        if wanted:
            print(f"Updated, {install(release)}. Now run ./install.sh to finish.")
        else:
            print("Install it with: ./ssme update --install")
    except UpdateTrouble as exc:
        print(exc)
        return 1
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="ssme", description="Computer-use engine working in an invisible mirror world.")
    sub = root.add_subparsers(dest="command", required=True)
    order = sub.add_parser("run", help="give a task and follow it")
    order.add_argument("text", nargs="+")
    order.add_argument("--json", action="store_true")
    for name, text in (
        ("serve", "run the engine in this terminal"),
        ("start", "run the engine in the background"),
        ("stop", "stop the engine"),
        ("status", "list the tasks"),
        ("hide", "hide the view, the work goes on"),
        ("emergency", "stop everything now"),
        ("check", "check the model key with one small real call"),
    ):
        sub.add_parser(name, help=text)
    for name in ("pause", "resume", "cancel", "show", "take-over", "give-back"):
        sub.add_parser(name).add_argument("mission_id")
    guide = sub.add_parser("guide", help="correct a task or answer it")
    guide.add_argument("mission_id")
    guide.add_argument("text", nargs="+")
    sub.add_parser("open", help="open a site in the mirror so that you sign in yourself").add_argument("url")
    sub.add_parser("tune", help="measure the NVIDIA models and keep the best").add_argument("model", nargs="?")
    key = sub.add_parser("key", help="save the model key in the keychain")
    key.add_argument("provider", nargs="?", choices=("nvidia", "anthropic", "openai"), default="nvidia")
    news = sub.add_parser("update", help="look for a new version")
    news.add_argument("--install", action="store_true", help="install it, only on a clean git copy")
    sub.add_parser("version", help="say which version this is")
    key.add_argument("--window", action="store_true", help="ask for the key in a small window")
    return root


def main(argv: Optional[list[str]] = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "serve":
        return serve()
    if args.command == "version":
        print(VERSION)
        return 0
    if args.command == "update":
        return update(args.install)
    if args.command == "key":
        return store_key(args.provider, args.window)
    if args.command == "check":
        return check_model()
    if args.command == "tune":
        return tune(args.model)
    daemon = Daemon()
    if args.command == "stop":
        if daemon.alive():
            daemon.post("/api/quit")
        return 0
    daemon.start()
    if args.command == "start":
        print(f"Engine ready on 127.0.0.1:{port()}")
    elif args.command == "run":
        return run(daemon, " ".join(args.text), args.json)
    elif args.command == "status":
        missions = daemon.get("/api/missions")
        if not missions:
            print('No task yet. Give one with: ./ssme run "..."')
        for mission in missions:
            print(f"{mission['mission_id']}  {mission['state']:<18} {mission['title']}")
    elif args.command == "hide":
        daemon.post("/api/hide")
    elif args.command == "emergency":
        daemon.post("/api/emergency-stop")
    elif args.command == "guide":
        daemon.post(f"/api/missions/{args.mission_id}/guide", {"text": " ".join(args.text)})
    elif args.command == "open":
        mission = daemon.post("/api/open", {"url": args.url})
        print(f"Open in the mirror: {mission['mission_id']}. Sign in there, then give the hand back.")
    else:
        daemon.post(f"/api/missions/{args.mission_id}/{args.command}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
