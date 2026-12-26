from __future__ import annotations

import base64
import json
from typing import Any, Optional

import anthropic

from agents.models.base import (
    ComputerModel,
    Conversation,
    ModelError,
    ToolCall,
    ToolResult,
    Turn,
    Usage,
)

DEFAULT_MODEL = "claude-opus-5-6"
TOOLSET = "computer"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
HALTED = "Not executed: an earlier computer action in this turn failed."


def _image(jpeg: bytes) -> dict[str, Any]:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": base64.standard_b64encode(jpeg).decode("ascii"),
        },
    }


def _usage(raw: Any) -> Usage:
    return Usage(
        input=int(getattr(raw, "input_tokens", 0) or 0),
        output=int(getattr(raw, "output_tokens", 0) or 0),
        cache_read=int(getattr(raw, "cache_read_input_tokens", 0) or 0),
        cache_write=int(getattr(raw, "cache_creation_input_tokens", 0) or 0),
        calls=1,
    )


def _translate(exc: anthropic.AnthropicError) -> ModelError:
    if isinstance(exc, anthropic.AuthenticationError):
        return ModelError("auth", "the API key was refused")
    if isinstance(exc, anthropic.PermissionDeniedError):
        return ModelError("auth", "the API key has no access to this model")
    if isinstance(exc, anthropic.RateLimitError):
        return ModelError("rate", "the model provider is rate limiting")
    if isinstance(exc, anthropic.BadRequestError):
        kind = "credit" if "credit balance" in str(exc) else "request"
        return ModelError(kind, str(exc.message)[:400])
    if isinstance(exc, anthropic.APIStatusError):
        return ModelError("server" if exc.status_code >= 500 else "request", str(exc.message)[:400])
    if isinstance(exc, anthropic.APIConnectionError):
        return ModelError("network", "the model provider cannot be reached")
    return ModelError("request", str(exc)[:400])


class AnthropicConversation(Conversation):
    def __init__(self, owner: "AnthropicModel", system: str, tools: list[dict[str, Any]]) -> None:
        self._owner = owner
        self._system = system
        self._tools: list[dict[str, Any]] = [{"type": "computer_toolset_20260801"}]
        self._tools += [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
            for t in tools
        ]
        self.messages: list[dict[str, Any]] = []

    async def open(self, text: str, image: bytes) -> Turn:
        self.messages.append(
            {"role": "user", "content": [{"type": "text", "text": text}, _image(image)]}
        )
        return await self._send()

    async def reply(self, results: list[ToolResult], notes: list[str], image: bytes) -> Turn:
        content: list[dict[str, Any]] = []
        for index, result in enumerate(results):
            body: list[dict[str, Any]] = []
            if result.skipped and result.call.native:
                body.append({"type": "text", "text": HALTED})
            elif result.image is None or result.error:
                body.append({"type": "text", "text": result.text or "OK"})
            if result.image is not None:
                body.append(_image(result.image))
            if index == len(results) - 1 and result.image is None:
                body.append(_image(image))
            block: dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": result.call.id,
                "content": body,
            }
            if result.call.native:
                block["toolset_name"] = TOOLSET
            if result.error or result.skipped:
                block["is_error"] = True
            content.append(block)
        if notes:
            content.append({"type": "text", "text": "\n".join(notes)})
        if not results:
            content.append(_image(image))
        self.messages.append({"role": "user", "content": content})
        return await self._send()

    async def _send(self) -> Turn:
        try:
            response = await self._owner.client.beta.messages.create(
                model=self._owner.model_id,
                max_tokens=16000,
                system=self._system,
                tools=self._tools,  # type: ignore[arg-type]
                messages=self.messages,  # type: ignore[arg-type]
                cache_control={"type": "ephemeral"},
                output_config={"effort": self._owner.effort},  # type: ignore[typeddict-item]
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.AnthropicError as exc:
            self.messages.pop()
            raise _translate(exc) from exc
        if response.stop_reason == "refusal":
            self.messages.pop()
            raise ModelError("refusal", "the model declined this request")
        self.messages.append({"role": "assistant", "content": response.content})
        turn = Turn(usage=_usage(response.usage))
        turn.text = "\n".join(b.text for b in response.content if b.type == "text").strip()
        if response.stop_reason == "tool_use":
            for block in response.content:
                if block.type == "tool_use":
                    native = getattr(block, "toolset_name", None) == TOOLSET
                    args = block.input if isinstance(block.input, dict) else {}
                    turn.calls.append(ToolCall(block.id, block.name, dict(args), native))
        elif any(b.type == "tool_use" for b in response.content):
            self.messages.pop()
            raise ModelError("truncated", f"the model stopped early: {response.stop_reason}")
        return turn


class AnthropicModel(ComputerModel):
    provider = "anthropic"

    def __init__(self, api_key: Optional[str], model_id: Optional[str], effort: str) -> None:
        self.model_id = model_id or DEFAULT_MODEL
        self.effort = effort
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=300.0, max_retries=3)

    def conversation(self, system: str, tools: list[dict[str, Any]]) -> Conversation:
        return AnthropicConversation(self, system, tools)

    async def structured(
        self, system: str, text: str, images: list[bytes], name: str, schema: dict[str, Any]
    ) -> tuple[dict[str, Any], Usage]:
        for _ in range(2):
            try:
                response = await self.client.beta.messages.create(
                    model=self.model_id,
                    max_tokens=16000,
                    system=system,
                    messages=[
                        {
                            "role": "user",
                            "content": [{"type": "text", "text": text}, *map(_image, images)],  # type: ignore[typeddict-item]
                        }
                    ],
                    output_config={
                        "effort": "low",
                        "format": {"type": "json_schema", "schema": schema},
                    },
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                )
            except anthropic.AnthropicError as exc:
                raise _translate(exc) from exc
            if response.stop_reason != "schema_enforcement_failed":
                break
        if response.stop_reason == "refusal":
            raise ModelError("refusal", "the model declined this request")
        if response.stop_reason != "end_turn":
            raise ModelError("structured", f"no usable {name}: {response.stop_reason}")
        body = next((b.text for b in reversed(response.content) if b.type == "text"), "")
        try:
            return json.loads(body), _usage(response.usage)
        except json.JSONDecodeError as exc:
            raise ModelError("structured", f"no usable {name}") from exc

    async def aclose(self) -> None:
        await self.client.close()
