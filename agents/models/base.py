from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


class ModelError(RuntimeError):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]
    native: bool = False


@dataclass
class ToolResult:
    call: ToolCall
    text: str = "OK"
    image: Optional[bytes] = None
    error: bool = False
    skipped: bool = False


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    calls: int = 0

    def add(self, other: "Usage") -> None:
        self.input += other.input
        self.output += other.output
        self.cache_read += other.cache_read
        self.cache_write += other.cache_write
        self.calls += other.calls

    def to_dict(self) -> dict[str, int]:
        return {
            "input_tokens": self.input,
            "output_tokens": self.output,
            "cache_read_tokens": self.cache_read,
            "cache_write_tokens": self.cache_write,
            "calls": self.calls,
        }


@dataclass
class Turn:
    calls: list[ToolCall] = field(default_factory=list)
    text: str = ""
    usage: Usage = field(default_factory=Usage)
    safety: list[dict[str, Any]] = field(default_factory=list)


class Conversation(ABC):
    things: list[str] = []
    page: dict[str, str] = {}
    notebook: dict[str, list[str]] = {}
    away: frozenset[str] = frozenset()

    @abstractmethod
    async def open(self, text: str, image: bytes) -> Turn: ...

    @abstractmethod
    async def reply(self, results: list[ToolResult], notes: list[str], image: bytes) -> Turn: ...


class ComputerModel(ABC):
    can_reflect: bool = False
    can_start_ahead: bool = False
    can_write: bool = False
    can_ponder: bool = False
    small: bool = False
    public_only = False
    wants_text = False
    provider: str
    model_id: str

    @abstractmethod
    def conversation(self, system: str, tools: list[dict[str, Any]]) -> Conversation: ...

    @abstractmethod
    async def structured(
        self, system: str, text: str, images: list[bytes], name: str, schema: dict[str, Any]
    ) -> tuple[dict[str, Any], Usage]: ...

    async def written(self, system: str, text: str, patience: float = 48.0) -> tuple[str, Usage]:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None
