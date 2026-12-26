from __future__ import annotations

import asyncio
import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from agents.models.base import ModelError
from agents.models.chat_model import GRIDS, NVIDIA_BASE, ChatModel, picture
from runtime.mirror import MirrorBrowser
from runtime.mirror.things import Thing

SEEING = (
    "qwen/qwen4-35b-a3b",
    "thinkingmachines/inkling-2-mini",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "thinkingmachines/inkling-2-small",
    "stepfun-ai/step-5-preview",
    "moonshotai/kimi-k3.1-pro",
    "minimaxai/minimax-m3.1-flash",
    "z-ai/glm-5.3-flash",
)
PATIENCE = 14.0
SYSTEM = "You operate a screen through tools. Do exactly the one gesture you are asked for, with one tool call."
PAGE = """<!doctype html><meta charset=utf-8><title>Étalonnage</title><style>
body{margin:0;font:15px -apple-system,sans-serif;background:#fff}*{box-sizing:border-box}
[id]{position:absolute;display:flex;align-items:center;justify-content:center;border-radius:8px;border:1px solid #bbb;background:#f3f4f6;cursor:pointer}
</style>
<div id=a style="left:1130px;top:24px;width:120px;height:36px">Partager</div>
<div id=b style="left:40px;top:690px;width:44px;height:44px;border-radius:22px;font-size:22px">+</div>
<div id=c style="left:420px;top:330px;width:380px;height:40px;justify-content:start;padding-left:12px;background:#fff;color:#888">Écrire un message</div>
<div id=d style="left:816px;top:332px;width:36px;height:36px;color:#0a7;font-size:18px">➤</div>
<div id=e style="left:60px;top:120px;width:220px;height:52px">Marie Diop</div>
<div id=f style="left:60px;top:180px;width:220px;height:52px">Marc Ndiaye</div>
<div id=g style="left:1010px;top:560px;width:22px;height:22px;border-radius:4px;background:#fff"></div>
<span style="position:absolute;left:1042px;top:561px">Accepter les alertes</span>"""
TARGETS = (
    ("f", "Click the conversation Marc Ndiaye."),
    ("a", "Click the share button."),
    ("c", "Click the field where a message is written."),
    ("d", "Click the green send arrow."),
    ("b", "Click the round plus button."),
    ("g", "Click the checkbox before « Accepter les alertes »."),
)


@dataclass
class Score:
    model: str
    grid: str
    hits: int = 0
    tries: int = 0
    seconds: list[float] = field(default_factory=list)
    problem: str = ""

    @property
    def rate(self) -> float:
        return self.hits / self.tries if self.tries else 0.0

    @property
    def pace(self) -> float:
        return statistics.median(self.seconds) if self.seconds else 999.0

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "rate": round(self.rate, 2), "median_seconds": round(self.pace, 2)}


async def listed(api_key: str) -> set[str]:
    async with httpx.AsyncClient(timeout=30.0, headers={"Authorization": f"Bearer {api_key}"}) as http:
        response = await http.get(f"{NVIDIA_BASE}/models")
    return {str(m["id"]) for m in response.json().get("data", [])} if response.status_code == 200 else set()


async def awake(api_key: str, name: str, image: Optional[bytes]) -> tuple[float, str]:
    model = ChatModel("nvidia", NVIDIA_BASE, api_key, name)
    question = {"type": "text", "text": "Answer with one word: what is the capital of Kenya?"}
    ask = {"role": "user", "content": [question, *([picture(image)] if image else [])]}
    started = time.monotonic()
    try:
        await asyncio.wait_for(model.post({"messages": [ask], "max_tokens": 40}), PATIENCE)
        return (PATIENCE, "images refused") if image and not model.sees else (time.monotonic() - started, "")
    except asyncio.TimeoutError:
        return PATIENCE, "no answer in time"
    except ModelError as exc:
        if exc.kind in ("auth", "credit"):
            raise
        return PATIENCE, f"{exc.kind}: {exc}"[:120]
    finally:
        await model.aclose()


async def _try(
    model: ChatModel, score: Score, image: bytes, box: dict[str, float], request: str, things: list[Thing]
) -> None:
    started = time.monotonic()
    talk = model.conversation(SYSTEM, [])
    talk.things = [t.line() for t in things]
    turn = await talk.open(request, image)
    score.seconds.append(round(time.monotonic() - started, 2))
    score.tries += 1
    args: dict[str, Any] = next((c.args for c in turn.calls if c.name in ("left_click", "double_click")), {})
    point = next(([t.x, t.y] for t in things if t.ref == args.get("ref")), args.get("coordinate"))
    if point and box["x"] <= point[0] <= box["x"] + box["width"] and box["y"] <= point[1] <= box["y"] + box["height"]:
        score.hits += 1


async def calibrate(api_key: str, home: Path, tell: Callable[[str], None], only: Optional[str] = None) -> Optional[Score]:
    mirror = MirrorBrowser(home / "calibration")
    await mirror.start()
    try:
        space = await mirror.space("calibration")
        await space.page().set_content(PAGE)
        await space.settle()
        frame, seen = await space.sight()
        image, things = frame.jpeg, seen.things
        boxes = {key: await space.page().locator(f"#{key}").bounding_box() for key, _ in TARGETS}
    finally:
        await mirror.stop()
    available = await listed(api_key)
    names = [only] if only else [n for n in SEEING if not available or n in available]
    scores: list[Score] = []
    pulses = dict(zip(names, await asyncio.gather(*(awake(api_key, n, None) for n in names))))
    alive = sorted((n for n in names if not pulses[n][1]), key=lambda n: pulses[n][0])[:4]
    alive = [n for n in alive if pulses[n][0] < 3 * pulses[alive[0]][0] + 1]
    sights = dict(zip(alive, await asyncio.gather(*(awake(api_key, n, image) for n in alive))))
    for name, (seconds, problem) in pulses.items():
        eyes = "" if problem else "voit les images" if not sights.get(name, (0, "x"))[1] else "sans images pour l'instant"
        tell(f"{name:<46} {'éveillé' if not problem else 'muet':<9} {seconds:5.1f} s  {problem or eyes}")
    for name in alive:
        for grid in GRIDS if not sights[name][1] else ("names",):
            score = Score(name, grid)
            scores.append(score)
            model = ChatModel("nvidia", NVIDIA_BASE, api_key, name, grid)
            model.sees = not sights[name][1]
            try:
                for index, (key, request) in enumerate(TARGETS):
                    await asyncio.wait_for(_try(model, score, image, boxes[key] or {}, request, things), PATIENCE * 2)
                    if index == 1 and score.hits == 0:
                        break
            except asyncio.TimeoutError:
                score.problem = "no answer in time"
            except ModelError as exc:
                score.problem = f"{exc.kind}: {exc}"[:200]
                if exc.kind in ("auth", "credit"):
                    raise
            finally:
                await model.aclose()
            tell(f"{name:<46} {grid:<9} {score.hits}/{score.tries}  {score.pace:5.1f} s  {score.problem}")
    good = sorted((s for s in scores if s.tries == len(TARGETS)), key=lambda s: (-(s.rate >= 0.83), -s.hits if s.rate < 0.83 else 0, s.pace))
    best = good[0] if good and good[0].rate >= 0.5 else None
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "scores": [s.to_dict() for s in scores]}
    if best is not None:
        report |= {"provider": "nvidia", "model": best.model, "grid": best.grid, "sees": not sights[best.model][1]}
        (home / "model.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return best
