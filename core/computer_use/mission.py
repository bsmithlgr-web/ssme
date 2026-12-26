from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from agents.models.base import Usage
from core.missions.models import new_id, utc_now_iso


class MissionState(str, Enum):
    CREATED = "CREATED"
    UNDERSTANDING = "UNDERSTANDING"
    WAITING_RESOURCE = "WAITING_RESOURCE"
    OBSERVING = "OBSERVING"
    PLANNING = "PLANNING"
    READY = "READY"
    RUNNING = "RUNNING"
    WAITING_PERMISSION = "WAITING_PERMISSION"
    WAITING_USER = "WAITING_USER"
    PAUSED = "PAUSED"
    VERIFYING = "VERIFYING"
    RECOVERING = "RECOVERING"
    SUCCEEDED = "SUCCEEDED"
    UNCERTAIN = "UNCERTAIN"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL = frozenset(
    {MissionState.SUCCEEDED, MissionState.UNCERTAIN, MissionState.FAILED, MissionState.CANCELLED}
)
_LIVE = frozenset(MissionState) - TERMINAL
_WORKING = frozenset(
    {
        MissionState.OBSERVING,
        MissionState.PLANNING,
        MissionState.READY,
        MissionState.RUNNING,
        MissionState.WAITING_PERMISSION,
        MissionState.WAITING_USER,
        MissionState.VERIFYING,
        MissionState.RECOVERING,
    }
)
_ENDINGS = frozenset({MissionState.FAILED, MissionState.CANCELLED})

ALLOWED: dict[MissionState, frozenset[MissionState]] = {
    MissionState.CREATED: frozenset({MissionState.UNDERSTANDING, MissionState.WAITING_RESOURCE, MissionState.PAUSED}) | _ENDINGS,
    MissionState.UNDERSTANDING: frozenset({MissionState.WAITING_RESOURCE, MissionState.SUCCEEDED, MissionState.PAUSED}) | _ENDINGS,
    MissionState.WAITING_RESOURCE: frozenset({MissionState.OBSERVING, MissionState.PAUSED}) | _ENDINGS,
    MissionState.OBSERVING: frozenset({MissionState.PLANNING, MissionState.READY, MissionState.PAUSED, MissionState.RECOVERING, MissionState.UNCERTAIN}) | _ENDINGS,
    MissionState.PLANNING: frozenset({MissionState.READY, MissionState.OBSERVING, MissionState.PAUSED, MissionState.RECOVERING, MissionState.UNCERTAIN}) | _ENDINGS,
    MissionState.READY: frozenset({MissionState.RUNNING, MissionState.OBSERVING, MissionState.PAUSED, MissionState.VERIFYING, MissionState.UNCERTAIN}) | _ENDINGS,
    MissionState.RUNNING: (_WORKING - {MissionState.PLANNING}) | {MissionState.PAUSED, MissionState.UNCERTAIN} | _ENDINGS,
    MissionState.WAITING_PERMISSION: frozenset({MissionState.RUNNING, MissionState.PAUSED}) | _ENDINGS,
    MissionState.WAITING_USER: frozenset({MissionState.RUNNING, MissionState.PAUSED}) | _ENDINGS,
    MissionState.PAUSED: _WORKING | {MissionState.WAITING_RESOURCE, MissionState.UNDERSTANDING, MissionState.UNCERTAIN} | _ENDINGS,
    MissionState.VERIFYING: frozenset({MissionState.SUCCEEDED, MissionState.UNCERTAIN, MissionState.OBSERVING, MissionState.PAUSED, MissionState.RUNNING}) | _ENDINGS,
    MissionState.RECOVERING: frozenset({MissionState.OBSERVING, MissionState.RUNNING, MissionState.PAUSED, MissionState.UNCERTAIN}) | _ENDINGS,
    **{state: frozenset() for state in TERMINAL},
}


class IllegalTransition(RuntimeError):
    pass


@dataclass
class Step:
    seq: int
    label: str
    ok: bool
    url: str
    at: str = field(default_factory=utc_now_iso)
    consequential: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class Approval:
    approval_id: str
    category: str
    summary: str
    content: str
    url: str
    decision: "asyncio.Future[bool]"
    word: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "category": self.category,
            "summary": self.summary,
            "content": self.content,
            "url": self.url,
            "created_at": self.created_at,
        }


@dataclass
class Brief:
    title: str
    instruction: str
    success_criteria: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)
    resource: str = ""
    start_url: str = ""
    visible: bool = False
    where: str = "mirror"

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Brief":
        return cls(**{name: value for name, value in data.items() if name in cls.__dataclass_fields__})


@dataclass
class ComputerMission:
    instruction: str
    source: str = "text"
    mission_id: str = field(default_factory=lambda: new_id("msn"))
    group_id: str = ""
    state: MissionState = MissionState.CREATED
    brief: Optional[Brief] = None
    depends_on: list[str] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    answer: str = ""
    reason: str = ""
    verdict: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage)
    url: str = ""
    page_title: str = ""
    app: str = ""
    question: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    finished_at: str = ""
    turns: int = 0
    restarted: bool = False
    activity: str = "thinking"
    notebook: dict[str, list[str]] = field(default_factory=dict)
    timings: dict[str, float] = field(default_factory=lambda: {"model_ms": 0.0, "act_ms": 0.0, "see_ms": 0.0})
    started_clock: float = field(default_factory=time.monotonic)
    guidance: list[str] = field(default_factory=list)
    approval: Optional[Approval] = None
    running: asyncio.Event = field(default_factory=asyncio.Event)
    stopping: asyncio.Event = field(default_factory=asyncio.Event)
    guided: asyncio.Event = field(default_factory=asyncio.Event)
    finished: asyncio.Event = field(default_factory=asyncio.Event)
    before_pause: Optional[MissionState] = None

    def __post_init__(self) -> None:
        self.running.set()

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL

    @property
    def title(self) -> str:
        return self.brief.title if self.brief and self.brief.title else self.instruction[:90]

    def move(self, state: MissionState) -> bool:
        if state is self.state:
            return False
        if state not in ALLOWED[self.state]:
            raise IllegalTransition(f"{self.state.value} -> {state.value}")
        self.state = state
        if state in TERMINAL:
            self.finished_at = utc_now_iso()
            self.finished.set()
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "mission_id": self.mission_id,
            "group_id": self.group_id,
            "title": self.title,
            "instruction": self.instruction,
            "state": self.state.value,
            "brief": self.brief.to_dict() if self.brief else None,
            "depends_on": list(self.depends_on),
            "steps": [s.to_dict() for s in self.steps],
            "answer": self.answer,
            "reason": self.reason,
            "verdict": self.verdict,
            "evidence": self.evidence,
            "notebook": self.notebook,
            "usage": self.usage.to_dict(),
            "timings": {k: round(v, 1) for k, v in self.timings.items()},
            "turns": self.turns,
            "url": self.url,
            "page_title": self.page_title,
            "question": self.question,
            "approval": self.approval.to_dict() if self.approval else None,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_checkpoint(cls, data: dict[str, Any]) -> "ComputerMission":
        mission = cls(
            instruction=str(data["instruction"]),
            mission_id=str(data["mission_id"]),
            group_id=str(data.get("group_id") or ""),
            depends_on=list(data.get("depends_on") or []),
            created_at=str(data.get("created_at") or utc_now_iso()),
        )
        mission.state = MissionState(str(data["state"]))
        mission.brief = Brief.from_dict(data["brief"]) if data.get("brief") else None
        mission.steps = [Step(**s) for s in data.get("steps") or []]
        mission.answer = str(data.get("answer") or "")
        mission.reason = str(data.get("reason") or "")
        mission.verdict = dict(data.get("verdict") or {})
        mission.evidence = dict(data.get("evidence") or {})
        mission.notebook = {str(k): list(v) for k, v in (data.get("notebook") or {}).items()}
        mission.url = str(data.get("url") or "")
        mission.page_title = str(data.get("page_title") or "")
        mission.finished_at = str(data.get("finished_at") or "")
        mission.turns = int(data.get("turns") or 0)
        if mission.terminal:
            mission.finished.set()
        return mission
