from __future__ import annotations

import re
from typing import Any

from core.computer_use.places import known_place
from core.computer_use.reading import plain

SEARCH = "https://duckduckgo.com/"
SYSTEM = """You sort what a person says to a computer-use engine that works in an invisible browser. The words may come from speech recognition.

intent
- missions: something to do or to look up in an application or on the web.
- guide: a correction or an answer for a mission that is running or waiting in the facts.
- pause, resume, cancel: control of missions.
- show: wants to see a mission that is already in the facts. hide: no longer wants to see it.
- draw: a drawing on the person's own screen. erase: remove that drawing.
- answer: a question about what the engine did, is doing or found. Use only the facts.

goals: for missions only, one entry for each separate result the person wants, complete, in the person's own language, with every name, word and number they said. Steps toward one result stay in one entry.
reply: one short sentence in the person's language."""
SCHEMA: dict[str, Any] = {
    "type": "object",
    "fields": [
        ["intent", {"enum": ["missions", "guide", "pause", "resume", "cancel", "show", "hide", "draw", "erase", "answer"]}],
        ["goals", {"type": "array", "items": {"type": "string"}, "max": 5}],
        ["watch", {"type": "boolean", "description": "true only when the person asks to watch the work"}],
        ["reply", {"type": "string"}],
    ],
}
_BANS = {
    "send": r"envoi|envoy|send",
    "publish": r"publi|poste|post",
    "pay": r"pai|pay|achet|achat|buy|commande",
    "delete": r"supprim|effac|delete|resili",
    "share": r"partag|share",
    "legal": r"accepte|cookie",
}


def speak(said: str) -> str:
    english = len(re.findall(r"\b(the|and|what|how|is|of|to|my|please|find|open|write|show)\b", said.lower()))
    french = len(re.findall(r"\b(le|la|les|des|un|une|et|est|que|quel|quelle|dans|sur|pour|mon|ma|moi|tu|cherche|ajoute|écris)\b", said.lower()))
    return "Answer in English." if english > french else "Réponds en français."


def question(facts: list[dict[str, Any]], said: str) -> str:
    live = [f for f in facts if f["state"] not in ("SUCCEEDED", "FAILED", "UNCERTAIN", "CANCELLED")]
    rows = [f"- {f['title']} ({f['state'].lower()})" + (f", waits for: {f['waiting_question']}" if f["waiting_question"] else "") for f in live]
    return "Missions running now:\n" + ("\n".join(rows) or "none") + f"\n\nThe person says:\n{said}\n\n{speak(said)}"


def report(facts: list[dict[str, Any]], said: str) -> str:
    rows = [f"- {f['title']}: {f['state'].lower()}. {f['result'] or f['why_it_stopped']}"[:420] for f in facts[-8:]]
    return "Facts:\n" + ("\n".join(rows) or "No mission yet.") + f"\n\nThe person asks:\n{said}\n\n{speak(said)}"


def place_of(goal: str, said: str) -> str:
    return known_place(goal, said) or SEARCH


def banned(said: str) -> list[str]:
    low = plain(said)
    out = []
    for kind, stem in _BANS.items():
        if re.search(rf"\b(?:ne|n'|sans|surtout pas|jamais|do not|don't|without)\s*(?:\w+\s+){{0,3}}?(?:{stem})", low):
            out.append(kind)
    return out


def assemble(value: dict[str, Any], said: str) -> dict[str, Any]:
    goals = [str(g).strip() for g in value["goals"] if str(g).strip()] or [said]
    if len(goals) == 1:
        goals = [said]
    intent = str(value["intent"])
    forbidden = banned(said)
    rows = [
        {
            "title": goal[:80],
            "instruction": goal,
            "success_criteria": [goal],
            "constraints": [said] if forbidden else [],
            "forbidden": forbidden,
            "resource": "",
            "start_url": place_of(goal, said),
            "visible": bool(value["watch"]),
            "depends_on": [],
        }
        for goal in goals
    ]
    return {
        "intent": intent,
        "reply": str(value["reply"]),
        "target_ids": [],
        "guidance": said if intent == "guide" else "",
        "missions": rows if intent == "missions" else [],
    }
