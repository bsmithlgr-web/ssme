from __future__ import annotations

import getpass
import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from agents.models.base import ComputerModel, ModelError
from agents.models.local_model import LocalModel

ENV_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "nvidia": "NVIDIA_API_KEY"}
NVIDIA_DEFAULT = "nvidia/nemotron-3.5-super-vl-120b-a12b"
EFFORTS = frozenset({"low", "medium", "high"})


@dataclass(frozen=True)
class ModelChoice:
    provider: str
    source: str


def keychain_service(provider: str) -> str:
    return f"ssme.{provider}"


def _from_keychain(provider: str) -> Optional[str]:
    asked = {
        "Darwin": ["/usr/bin/security", "find-generic-password", "-a", getpass.getuser(), "-s", keychain_service(provider), "-w"],
        "Linux": ["secret-tool", "lookup", "service", keychain_service(provider), "account", getpass.getuser()],
    }.get(platform.system())
    if asked is None or shutil.which(asked[0]) is None:
        return None
    done = subprocess.run(
        asked,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    value = done.stdout.strip()
    return value if done.returncode == 0 and value else None


def _find_key(provider: str) -> tuple[Optional[str], str]:
    value = os.environ.get(ENV_KEYS[provider], "").strip()
    if value:
        return value, "environment"
    value = _from_keychain(provider) or ""
    return (value, "keychain") if value else (None, "")


def saved_choice() -> dict[str, Any]:
    path = Path(os.environ.get("SSME_HOME", "~/.ssme")).expanduser() / "model.json"
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def available_models() -> list[ModelChoice]:
    wanted = os.environ.get("SSME_PROVIDER", "").strip().lower() or str(saved_choice().get("provider") or "")
    order = sorted(ENV_KEYS, key=lambda name: name != wanted)
    found = []
    for provider in order:
        key, source = _find_key(provider)
        if key:
            found.append(ModelChoice(provider, source))
    if LocalModel.possible() and wanted in ("", "apple"):
        found.insert(0 if wanted == "apple" else len(found), ModelChoice("apple", "on-device"))
    return found


def build_model() -> ComputerModel:
    choices = available_models()
    if not choices:
        raise ModelError("missing_key", "no model API key is installed")
    provider = choices[0].provider
    if provider == "apple":
        return LocalModel()
    key, _ = _find_key(provider)
    model_id = os.environ.get("SSME_MODEL", "").strip() or None
    effort = os.environ.get("SSME_EFFORT", "medium").strip().lower()
    if effort not in EFFORTS:
        raise ModelError("request", "SSME_EFFORT must be low, medium or high")
    if provider == "anthropic":
        from agents.models.anthropic_model import AnthropicModel

        return AnthropicModel(key, model_id, effort)
    if provider == "nvidia":
        from agents.models.chat_model import NVIDIA_BASE, ChatModel

        saved = saved_choice()
        chosen = model_id or str(saved.get("model") or NVIDIA_DEFAULT)
        grid = str(saved.get("grid") or "names") if chosen == saved.get("model") else "names"
        return ChatModel(provider, NVIDIA_BASE, str(key), chosen, grid, thinking=effort == "high")
    from agents.models.openai_model import OpenAIModel

    return OpenAIModel(str(key), model_id, effort)
