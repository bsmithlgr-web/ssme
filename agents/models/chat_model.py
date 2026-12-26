from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from collections import deque
from typing import Any

import httpx

from agents.models.base import ComputerModel, Conversation, ModelError, ToolCall, ToolResult, Turn, Usage

NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
VIEW = (1280, 800)
KEPT_IMAGES = 2
REQUESTS_PER_MINUTE = 38
POINTER_MOVE = "mouse_move"
GRIDS = {
    "pixel": "x and y are pixels in the image, which is 1280 wide and 800 high.",
    "thousand": "x and y go from 0 to 1000: x is the share of the image width, y the share of its height, times 1000.",
    "names": "Aim with target, a reference such as e12 from the list of things on the page. Only for a point that is in no listed thing, use x and y, "
    "from 0 to 1000, as shares of the image width and height times 1000. type with a target fills that field and replaces what it holds; for a list "
    "of choices, text is the choice, and there is nothing to click. Never type without a target unless you just clicked the field. drag with target and to_target moves one "
    "listed thing onto another; drag with points, a list of [x, y] from 0 to 1000, draws one stroke with the button held. On a drawing surface or a map, "
    "always give the surface as target and count x, y or points on that surface alone: 0,0 is its top left corner, 1000,1000 its bottom right corner.",
}
LISTED = 140
PAGE_TEXT = 3500
SEEING_SECONDS = 25.0
DARK_SECONDS = 45.0
DARK_AT_MOST = 600.0
ANSWER_SECONDS = (14.0, 24.0, 45.0)
SECOND_ASK_SECONDS = 4.5
REFLECT_SECONDS = 26.0
REFLECTING = ("second_opinion",)
LONG_ANSWERS = {"drawing": 48.0, "reflex": 48.0}
BLIND = "You cannot see the image right now. Rely on the list of things and on the text of the page."
_POINTED = {"left_click", "double_click", "triple_click", "right_click", "middle_click", POINTER_MOVE, "drag", "scroll"}
ALIASES = {
    "click": "left_click",
    "press": "key",
    "press_key": "key",
    "keypress": "key",
    "write": "type",
    "input": "type",
    "move": POINTER_MOVE,
    "hover": POINTER_MOVE,
    "drag_and_drop": "drag",
}
SPOKEN = frozenset({*ALIASES, *_POINTED, "type", "key", "wait"})
_THOUGHT = re.compile(r"<think>.*?(</think>|$)", re.S)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def thinking_option(model_id: str, thinking: bool, budget: int = 0) -> dict[str, Any]:
    if model_id.startswith("thinkingmachines/"):
        return {"reasoning_effort": "high" if thinking else "low"}
    return {"chat_template_kwargs": {"enable_thinking": thinking}, **({"reasoning_budget": budget} if thinking and budget and "nemotron" in model_id else {})}


def computer_tool(grid: str) -> dict[str, Any]:
    number = {"type": "number"}
    return {
        "type": "function",
        "function": {
            "name": "computer",
            "description": "Act on the screen. Actions run in order and stop at the first failure. " + GRIDS[grid],
            "parameters": {
                "type": "object",
                "properties": {
                    "actions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "action": {
                                    "type": "string",
                                    "enum": sorted(_POINTED | {"type", "key", "wait", "screenshot"}),
                                },
                                **({"target": {"type": "string", "description": "Reference from the list, such as e12."}} if grid == "names" else {}),
                                "x": number,
                                "y": number,
                                **({"to_target": {"type": "string", "description": "For drag: where to drop."}} if grid == "names" else {}),
                                "points": {"type": "array", "items": {"type": "array", "items": number}},
                                "to_x": number,
                                "to_y": number,
                                "text": {"type": "string", "description": "Text for type, or keys such as Return or ctrl+a for key."},
                                "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                                "amount": {"type": "integer", "description": "Scroll steps, 1 to 10."},
                                "seconds": number,
                            },
                            "required": ["action"],
                        },
                    }
                },
                "required": ["actions"],
            },
        },
    }


def to_view(x: Any, y: Any, grid: str) -> list[float]:
    left, top = float(x), float(y)
    if grid != "pixel":
        left, top = left / 1000.0 * VIEW[0], top / 1000.0 * VIEW[1]
    return [min(max(left, 0.0), VIEW[0] - 1.0), min(max(top, 0.0), VIEW[1] - 1.0)]


def to_call(call_id: str, action: dict[str, Any], grid: str) -> ToolCall:
    kind = str(action.get("action", "")).strip().lower()
    kind = ALIASES.get(kind, kind)
    args: dict[str, Any] = {}
    target = str(action.get("target") or "").strip()
    if kind in (_POINTED - {"drag"}) | {"type"} and target:
        args["ref"] = target
        if kind in _POINTED - {"scroll"} and all(isinstance(action.get(k), (int, float)) for k in ("x", "y")):
            args["share"] = [float(action["x"]), float(action["y"])]
    elif kind in _POINTED and action.get("x") is not None and action.get("y") is not None:
        args["coordinate"] = to_view(action["x"], action["y"], grid)
    if kind == "drag" and isinstance(action.get("points"), list) and len(action["points"]) > 1:
        try:
            points = action["points"][:400]
            on = {"on": target, "shares": [[float(p[0]), float(p[1])] for p in points]} if target else {}
            return ToolCall(call_id, "drag_path", {"path": [to_view(p[0], p[1], grid) for p in points], **on}, True)
        except (TypeError, ValueError, IndexError):
            return ToolCall(call_id, "unsupported", {"kind": "points are pairs of numbers"}, True)
    if kind == "drag" and target and str(action.get("to_target") or "").strip():
        return ToolCall(call_id, "drag_path", {"from_ref": target, "to_ref": str(action["to_target"]).strip()}, True)
    if kind == "drag":
        if "coordinate" not in args or action.get("to_x") is None or action.get("to_y") is None:
            return ToolCall(call_id, "unsupported", {"kind": "drag without two points"}, True)
        path = [args["coordinate"], to_view(action["to_x"], action["to_y"], grid)]
        return ToolCall(call_id, "drag_path", {"path": path}, True)
    if kind == "scroll":
        args["scroll_direction"] = str(action.get("direction") or "down")
        args["scroll_amount"] = min(max(int(action.get("amount") or 3), 1), 10)
    elif kind in ("type", "key"):
        args["text"] = str(action.get("text") or "")
    elif kind == "wait":
        args["duration"] = float(action.get("seconds") or 1)
    elif kind == "unsupported":
        args["kind"] = str(action.get("kind") or "")
    elif kind in _POINTED and "coordinate" not in args and "ref" not in args:
        return ToolCall(call_id, "unsupported", {"kind": f"{kind} without a target"}, True)
    return ToolCall(call_id, kind or "unsupported", args, True)


def shape(value: Any) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{str(k)[:20]}: {type(v).__name__}" for k, v in list(value.items())[:8]) + "}"
    if isinstance(value, list):
        return f"a list of {len(value)}"
    return type(value).__name__


def whole_part(text: str) -> list[dict[str, Any]]:
    read, found, at = json.JSONDecoder(), [], text.find("{")
    while at >= 0:
        try:
            one, end = read.raw_decode(text, at)
        except json.JSONDecodeError:
            break
        found.append(one)
        at = text.find("{", end)
    told = {"action": "unsupported", "kind": "the actions after this point could not be read: send them again as a list"}
    return [*gestures(found), told] if found and at >= 0 else gestures(found)


def gestures(given: Any) -> list[dict[str, Any]]:
    if isinstance(given, str):
        try:
            return gestures(json.loads(given))
        except json.JSONDecodeError:
            return whole_part(given)
    if isinstance(given, list):
        return [one for item in given if isinstance(item, (dict, str)) for one in gestures(item)]
    if not isinstance(given, dict):
        return []
    if given.get("action"):
        return [given]
    if given.get("actions"):
        return gestures(given["actions"])
    return [{**given, "action": "drag"}] if isinstance(given.get("points"), list) else []


def matches(value: Any, schema: dict[str, Any]) -> bool:
    kind = schema.get("type")
    if kind == "object":
        return isinstance(value, dict) and all(
            key in value and matches(value[key], schema["properties"][key]) for key in schema.get("required", [])
        )
    if kind == "array":
        return isinstance(value, list) and all(matches(item, schema["items"]) for item in value)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind in ("number", "integer"):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "string":
        return isinstance(value, str) and ("enum" not in schema or value in schema["enum"])
    return True


def parse_json(text: str) -> Any:
    clean = _FENCE.sub("", _THOUGHT.sub("", text).strip()).strip()
    start, end = clean.find("{"), clean.rfind("}")
    return json.loads(clean[start : end + 1] if start >= 0 else clean)


def picture(jpeg: bytes) -> dict[str, Any]:
    data = base64.standard_b64encode(jpeg).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}}


class ChatConversation(Conversation):
    def __init__(self, owner: "ChatModel", system: str, tools: list[dict[str, Any]]) -> None:
        self._owner = owner
        self._tools = [computer_tool(owner.grid), *({"type": "function", "function": tool} for tool in tools)]
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": f"{system}\n\nUse the computer tool for every gesture. {GRIDS[owner.grid]}"}
        ]

    async def open(self, text: str, image: bytes) -> Turn:
        self.messages.append({"role": "user", "content": [{"type": "text", "text": text}, *self._listed(), picture(image)]})
        return await self._send()

    def _listed(self) -> list[dict[str, Any]]:
        if self._owner.grid != "names" or not self.things:
            return []
        listed = "<things>\n" + "\n".join(self.things[:LISTED]) + "\n</things>"
        if self.page:
            listed += f"\n<page title={json.dumps(self.page['title'], ensure_ascii=False)} url={json.dumps(self.page['url'][:200])}>\n{self.page['text'][:PAGE_TEXT]}\n</page>"
            listed += f"\n<lines_about_the_task>\n{self.page['near'][:2600]}\n</lines_about_the_task>"
        if self.notebook:
            listed += "\n<read_on_other_pages>" + json.dumps(self.notebook, ensure_ascii=False)[:3000] + "</read_on_other_pages>"
        return [{"type": "text", "text": listed}]

    async def reply(self, results: list[ToolResult], notes: list[str], image: bytes) -> Turn:
        told: dict[str, list[str]] = {}
        extra = list(notes)
        for result in results:
            line = result.text or "OK"
            if result.error:
                line = f"ERROR: {line}"
            elif result.skipped:
                line = "not executed"
            told.setdefault(result.call.id, []).append(f"{result.call.name}: {line}")
        for call_id, lines in told.items():
            self.messages.append({"role": "tool", "tool_call_id": call_id, "content": "\n".join(lines)})
        extra.append("The screen now:")
        self.messages.append({"role": "user", "content": [{"type": "text", "text": "\n".join(extra)}, *self._listed(), picture(image)]})
        self._forget_old_images()
        return await self._send()

    def _forget_old_images(self) -> None:
        seen = 0
        for message in reversed(self.messages):
            if message["role"] != "user" or isinstance(message["content"], str):
                continue
            seen += 1
            if seen > 1:
                message["content"] = [p for p in message["content"] if not str(p.get("text", "")).startswith("<things>")]
            if seen > KEPT_IMAGES:
                words = [part["text"] for part in message["content"] if part["type"] == "text"]
                message["content"] = "\n".join([*words, "[older view removed]"])

    async def _send(self) -> Turn:
        tools = [t for t in self._tools if t["function"]["name"] not in self.away]
        data = await self._owner.post({"messages": self.messages, "tools": tools, "tool_choice": "auto", "max_tokens": 4096})
        message = data["choices"][0]["message"]
        turn = Turn(usage=usage_of(data), text=_THOUGHT.sub("", str(message.get("content") or "")).strip())
        kept: dict[str, Any] = {"role": "assistant", "content": turn.text}
        calls = message.get("tool_calls") or []
        if calls:
            kept["tool_calls"] = [
                {"id": c["id"], "type": "function", "function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"] or "{}"}}
                for c in calls
            ]
        self.messages.append(kept)
        for call in calls:
            turn.calls.extend(self._read(call))
        return turn

    def _read(self, call: dict[str, Any]) -> list[ToolCall]:
        name = str(call["function"]["name"])
        try:
            args = json.loads(call["function"]["arguments"] or "{}")
        except json.JSONDecodeError:
            return [ToolCall(call["id"], "unsupported", {"kind": f"{name} with broken arguments"}, True)]
        if name in SPOKEN and isinstance(args, dict):
            target = next((str(args[k]) for k in ("target", "ref", "element", "id") if args.get(k)), "")
            return [to_call(call["id"], {**args, "action": name, "target": target}, self._owner.grid)]
        if name != "computer":
            return [ToolCall(call["id"], name, args if isinstance(args, dict) else {}, False)]
        actions = gestures(args)
        if not actions:
            return [ToolCall(call["id"], "unsupported", {"kind": f"computer needs actions, a list of gestures such as {{\"action\": \"left_click\", \"target\": \"e12\"}}; it received {shape(args)}"}, True)]
        return [to_call(call["id"], action, self._owner.grid) for action in actions]


def usage_of(data: dict[str, Any]) -> Usage:
    raw = data.get("usage") or {}
    return Usage(input=int(raw.get("prompt_tokens") or 0), output=int(raw.get("completion_tokens") or 0), calls=1)


class ChatModel(ComputerModel):
    can_reflect = True
    can_start_ahead = True
    can_write = True
    can_ponder = True

    public_only = True

    def __init__(self, provider: str, base: str, api_key: str, model_id: str, grid: str = "thousand", thinking: bool = False) -> None:
        self.provider = provider
        self.model_id = model_id
        self.grid = grid
        self.thinking = thinking
        self.wants_text = grid == "names"
        self._can_see = True
        self._dark_until = 0.0
        self._outages = 0
        self._template = True
        self._schema_mode = True
        self._sent: deque[float] = deque()
        self._http = httpx.AsyncClient(base_url=base, timeout=180.0, headers={"Authorization": f"Bearer {api_key}"})

    @property
    def sees(self) -> bool:
        return self._can_see and time.monotonic() >= self._dark_until

    @sees.setter
    def sees(self, able: bool) -> None:
        self._can_see = able

    def _lose_sight(self) -> None:
        self._outages += 1
        self._dark_until = time.monotonic() + min(DARK_AT_MOST, DARK_SECONDS * 2 ** (self._outages - 1))

    def conversation(self, system: str, tools: list[dict[str, Any]]) -> Conversation:
        return ChatConversation(self, system, tools)

    def _strip(self, body: dict[str, Any]) -> dict[str, Any]:
        messages = []
        for message in body["messages"]:
            content = message["content"]
            if isinstance(content, list):
                content = "\n".join(part["text"] for part in content if part["type"] == "text")
            messages.append({**message, "content": content})
        messages[0] = {**messages[0], "content": f"{messages[0]['content']}\n\n{BLIND}"} if messages[0]["role"] == "system" else messages[0]
        return {**body, "messages": messages}

    @staticmethod
    def _shows(body: dict[str, Any]) -> bool:
        return any(isinstance(m["content"], list) and any(p["type"] == "image_url" for p in m["content"]) for m in body["messages"])

    async def _pace(self) -> None:
        while True:
            now = time.monotonic()
            while self._sent and now - self._sent[0] > 60.0:
                self._sent.popleft()
            if len(self._sent) < REQUESTS_PER_MINUTE:
                self._sent.append(now)
                return
            await asyncio.sleep(60.0 - (now - self._sent[0]) + 0.05)

    async def _first_answer(self, payload: dict[str, Any], limit: float) -> httpx.Response:
        def ask() -> asyncio.Task[httpx.Response]:
            return asyncio.create_task(self._http.post("/chat/completions", json=payload, timeout=limit))

        waiting = {ask()}
        try:
            done, _ = await asyncio.wait(waiting, timeout=SECOND_ASK_SECONDS)
            if not done and len(self._sent) < REQUESTS_PER_MINUTE - 4:
                self._sent.append(time.monotonic())
                waiting.add(ask())
            while True:
                done, pending = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
                good = [t for t in done if t.exception() is None and t.result().status_code < 400]
                if good or not pending:
                    return (good or list(done))[0].result()
                waiting = pending
        finally:
            for task in waiting:
                task.cancel()

    async def post(self, body: dict[str, Any]) -> dict[str, Any]:
        last = ModelError("network", "the model provider cannot be reached")
        for attempt in range(int(body.pop("attempts", 5))):
            await self._pace()
            looking = self.sees and self._shows(body)
            reflect = bool(body.get("reflect"))
            payload = {"model": self.model_id, "stream": False, **(body if looking else self._strip(body))}
            payload.pop("reflect", None)
            budget = int(payload.pop("budget", 0) or 0)
            patience = float(payload.pop("patience", 0.0) or 0.0)
            if self._template:
                payload |= thinking_option(self.model_id, self.thinking or reflect, budget)
            try:
                if looking:
                    response = await self._http.post("/chat/completions", json=payload, timeout=SEEING_SECONDS)
                else:
                    response = await self._first_answer(payload, patience or (REFLECT_SECONDS if reflect else ANSWER_SECONDS[min(attempt, 2)]))
            except httpx.TimeoutException:
                last = ModelError("network", "the model did not answer in time")
                if looking:
                    self._lose_sight()
                continue
            except httpx.HTTPError:
                last = ModelError("network", "the model provider cannot be reached")
                await asyncio.sleep(0.6 * 2**attempt)
                continue
            if response.status_code < 400:
                data = response.json()
                if data.get("choices"):
                    self._outages = 0 if looking else self._outages
                    return dict(data)
                last = ModelError("server", "the model sent an empty answer")
                continue
            detail = self._detail(response)
            if response.status_code in (401, 403):
                raise ModelError("auth", "the API key was refused")
            if response.status_code == 402 or "credit" in detail.lower():
                raise ModelError("credit", detail)
            if response.status_code == 429:
                last = ModelError("rate", detail or "the model provider is rate limiting")
                await asyncio.sleep(min(30.0, float(response.headers.get("retry-after") or 2.0 * 2**attempt)))
            elif response.status_code >= 500 and looking:
                self._lose_sight()
            elif response.status_code >= 500:
                last = ModelError("server", detail or "the model provider failed")
                await asyncio.sleep(0.6 * 2**attempt)
            elif self._template and response.status_code in (400, 422):
                self._template = False
            else:
                raise ModelError("request", detail or f"HTTP {response.status_code}")
        raise last

    @staticmethod
    def _detail(response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return ""
        found = data.get("detail") or data.get("error") or data.get("message") or ""
        return str(found.get("message") if isinstance(found, dict) else found)[:400]

    async def written(self, system: str, text: str, patience: float = 48.0, budget: int = 0) -> tuple[str, Usage]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
        thinking = {"reflect": True, "budget": budget} if budget else {}
        data = await self.post({"messages": messages, "max_tokens": 16384 if budget else 8192, "patience": patience, "attempts": 1, **thinking})
        return _THOUGHT.sub("", str(data["choices"][0]["message"].get("content") or "")), usage_of(data)

    async def structured(
        self, system: str, text: str, images: list[bytes], name: str, schema: dict[str, Any]
    ) -> tuple[dict[str, Any], Usage]:
        rule = "Answer with one JSON object that follows this JSON schema exactly, and nothing else:\n"
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": f"{system}\n\n{rule}{json.dumps(schema)}"},
            {"role": "user", "content": [{"type": "text", "text": text}, *map(picture, images)] if images else text},
        ]
        spent = Usage()
        strict = self._schema_mode and name not in REFLECTING
        for _ in range(3):
            body: dict[str, Any] = {"messages": messages, "max_tokens": 8192 if name in LONG_ANSWERS or name in REFLECTING else 2600, **({"reflect": True} if name in REFLECTING else {}), "patience": LONG_ANSWERS.get(name, 0.0)}
            if strict and self._schema_mode:
                body["attempts"] = 1 if name in LONG_ANSWERS else 2
                body["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}
            elif name in REFLECTING:
                body["attempts"] = 1
            try:
                data = await self.post(body)
            except ModelError as exc:
                if exc.kind == "network" and strict:
                    strict = False
                    continue
                if exc.kind != "request" or not self._schema_mode:
                    raise
                self._schema_mode = False
                continue
            spent.add(usage_of(data))
            answer = str(data["choices"][0]["message"].get("content") or "")
            try:
                value = parse_json(answer)
            except json.JSONDecodeError:
                value = None
            if matches(value, schema):
                return value, spent
            messages += [
                {"role": "assistant", "content": answer[:4000]},
                {"role": "user", "content": "That does not follow the schema. Send only the corrected JSON object, with every required field."},
            ]
        raise ModelError("structured", f"no usable {name}")

    async def aclose(self) -> None:
        await self._http.aclose()
