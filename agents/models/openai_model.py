from __future__ import annotations

import asyncio
import base64
import json
from typing import Any, Optional

import httpx

from agents.models.base import (
    ComputerModel,
    Conversation,
    ModelError,
    ToolCall,
    ToolResult,
    Turn,
    Usage,
)

DEFAULT_MODEL = "gpt-6.2-sol"
ENDPOINT = "https://api.openai.com/v1/responses"
POINTER_MOVE = "mouse_move"
_BUTTONS = {"left": "left_click", "right": "right_click", "wheel": "middle_click", "middle": "middle_click"}


def _data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.standard_b64encode(jpeg).decode("ascii")


def _held(action: dict[str, Any]) -> dict[str, Any]:
    keys = [str(k) for k in action.get("keys") or []]
    return {"text": "+".join(keys)} if keys else {}


def _action_to_call(call_id: str, action: dict[str, Any]) -> ToolCall:
    kind = str(action.get("type", ""))
    at = [action.get("x"), action.get("y")]
    if kind == "click":
        name = _BUTTONS.get(str(action.get("button", "left")), "unsupported")
        return ToolCall(call_id, name, {"coordinate": at, **_held(action)}, True)
    if kind == "double_click":
        return ToolCall(call_id, "double_click", {"coordinate": at, **_held(action)}, True)
    if kind == "move":
        return ToolCall(call_id, POINTER_MOVE, {"coordinate": at}, True)
    if kind == "drag":
        path = [[p["x"], p["y"]] if isinstance(p, dict) else list(p) for p in action.get("path") or []]
        return ToolCall(call_id, "drag_path", {"path": path, **_held(action)}, True)
    if kind == "scroll":
        return ToolCall(
            call_id,
            "scroll_by",
            {"coordinate": at, "dx": action.get("scroll_x", 0), "dy": action.get("scroll_y", 0), **_held(action)},
            True,
        )
    if kind == "keypress":
        return ToolCall(call_id, "key", {"text": "+".join(str(k) for k in action.get("keys") or [])}, True)
    if kind == "type":
        return ToolCall(call_id, "type", {"text": str(action.get("text", ""))}, True)
    if kind == "wait":
        return ToolCall(call_id, "wait", {"duration": 1}, True)
    if kind == "screenshot":
        return ToolCall(call_id, "screenshot", {}, True)
    return ToolCall(call_id, "unsupported", {"kind": kind}, True)


class OpenAIConversation(Conversation):
    def __init__(self, owner: "OpenAIModel", system: str, tools: list[dict[str, Any]]) -> None:
        self._owner = owner
        self._system = system
        self._tools: list[dict[str, Any]] = [{"type": "computer"}]
        self._tools += [{"type": "function", "strict": False, **t} for t in tools]
        self._previous: Optional[str] = None
        self._safety: dict[str, list[dict[str, Any]]] = {}

    async def open(self, text: str, image: bytes) -> Turn:
        return await self._send(
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": text},
                        {"type": "input_image", "image_url": _data_url(image), "detail": "original"},
                    ],
                }
            ]
        )

    async def reply(self, results: list[ToolResult], notes: list[str], image: bytes) -> Turn:
        items: list[dict[str, Any]] = []
        extra = list(notes)
        done: set[str] = set()
        for result in results:
            call = result.call
            if call.native:
                if result.error:
                    extra.append(f"{call.name} failed: {result.text}")
                elif result.skipped:
                    extra.append(f"{call.name} was not executed")
                if call.id in done:
                    continue
                done.add(call.id)
                item: dict[str, Any] = {
                    "type": "computer_call_output",
                    "call_id": call.id,
                    "output": {
                        "type": "computer_screenshot",
                        "image_url": _data_url(image),
                        "detail": "original",
                    },
                }
                if self._safety.get(call.id):
                    item["acknowledged_safety_checks"] = self._safety.pop(call.id)
                items.append(item)
            else:
                prefix = "ERROR: " if result.error or result.skipped else ""
                items.append(
                    {"type": "function_call_output", "call_id": call.id, "output": prefix + result.text}
                )
        content: list[dict[str, Any]] = []
        if extra:
            content.append({"type": "input_text", "text": "\n".join(extra)})
        if not done:
            content.append({"type": "input_image", "image_url": _data_url(image), "detail": "original"})
        if content:
            items.append({"role": "user", "content": content})
        return await self._send(items)

    async def _send(self, items: list[dict[str, Any]]) -> Turn:
        body: dict[str, Any] = {
            "model": self._owner.model_id,
            "instructions": self._system,
            "tools": self._tools,
            "input": items,
            "reasoning": {"effort": self._owner.effort},
        }
        if self._previous:
            body["previous_response_id"] = self._previous
        data = await self._owner.post(body)
        self._previous = data.get("id") or self._previous
        turn = Turn(usage=_usage(data.get("usage") or {}))
        texts: list[str] = []
        for item in data.get("output") or []:
            kind = item.get("type")
            if kind == "computer_call":
                checks = item.get("pending_safety_checks") or []
                if checks:
                    self._safety[item["call_id"]] = checks
                    turn.safety.extend(checks)
                actions = item.get("actions") or ([item["action"]] if item.get("action") else [])
                turn.calls.extend(_action_to_call(item["call_id"], a) for a in actions)
            elif kind == "function_call":
                try:
                    args = json.loads(item.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                turn.calls.append(ToolCall(item["call_id"], str(item.get("name")), args, False))
            elif kind == "message":
                for part in item.get("content") or []:
                    if part.get("type") == "refusal":
                        raise ModelError("refusal", "the model declined this request")
                    texts.append(str(part.get("text") or ""))
        turn.text = "\n".join(t for t in texts if t).strip()
        return turn


def _usage(raw: dict[str, Any]) -> Usage:
    cached = int((raw.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    return Usage(
        input=int(raw.get("input_tokens") or 0) - cached,
        output=int(raw.get("output_tokens") or 0),
        cache_read=cached,
        calls=1,
    )


class OpenAIModel(ComputerModel):
    provider = "openai"

    def __init__(self, api_key: str, model_id: Optional[str], effort: str) -> None:
        self.model_id = model_id or DEFAULT_MODEL
        self.effort = effort
        self._http = httpx.AsyncClient(
            timeout=120.0, headers={"Authorization": f"Bearer {api_key}"}
        )

    def conversation(self, system: str, tools: list[dict[str, Any]]) -> Conversation:
        return OpenAIConversation(self, system, tools)

    async def post(self, body: dict[str, Any]) -> dict[str, Any]:
        last = ModelError("network", "the model provider cannot be reached")
        for attempt in range(4):
            try:
                response = await self._http.post(ENDPOINT, json=body)
            except httpx.HTTPError:
                last = ModelError("network", "the model provider cannot be reached")
            else:
                if response.status_code < 400:
                    return response.json()
                try:
                    detail = str((response.json().get("error") or {}).get("message") or "")[:400]
                except ValueError:
                    detail = ""
                if response.status_code in (401, 403):
                    raise ModelError("auth", "the API key was refused")
                if response.status_code == 429:
                    last = ModelError("rate", detail or "the model provider is rate limiting")
                    if "quota" in detail.lower():
                        raise ModelError("credit", detail)
                elif response.status_code >= 500:
                    last = ModelError("server", detail or "the model provider failed")
                else:
                    raise ModelError("request", detail or f"HTTP {response.status_code}")
            await asyncio.sleep(0.6 * 2**attempt)
        raise last

    async def structured(
        self, system: str, text: str, images: list[bytes], name: str, schema: dict[str, Any]
    ) -> tuple[dict[str, Any], Usage]:
        content: list[dict[str, Any]] = [{"type": "input_text", "text": text}]
        content += [
            {"type": "input_image", "image_url": _data_url(i), "detail": "original"} for i in images
        ]
        data = await self.post(
            {
                "model": self.model_id,
                "instructions": system,
                "input": [{"role": "user", "content": content}],
                "reasoning": {"effort": "low"},
                "store": False,
                "text": {
                    "format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}
                },
            }
        )
        body = "".join(
            str(part.get("text") or "")
            for item in data.get("output") or []
            if item.get("type") == "message"
            for part in item.get("content") or []
        )
        try:
            return json.loads(body), _usage(data.get("usage") or {})
        except json.JSONDecodeError as exc:
            raise ModelError("structured", f"no usable {name}") from exc

    async def aclose(self) -> None:
        await self._http.aclose()
