from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Optional

from core.missions.models import new_id, utc_now_iso

VALID_CATEGORIES: frozenset[str] = frozenset(
    {
        "requested",
        "observed",
        "decided",
        "authorized",
        "dispatched",
        "confirmed",
        "uncertain",
        "rejected",
        "failed",
        "recovered",
        "cancelled",
        "system",
    }
)

_SENSITIVE_EXACT_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "api_key",
        "apikey",
        "access_token",
        "refresh_token",
        "auth_token",
        "bearer_token",
        "session_token",
        "csrf_token",
        "id_token",
        "oauth_token",
        "token",
        "cookie",
        "cookies",
        "authorization",
        "private_key",
        "client_secret",
        "signing_key",
        "x-api-key",
    }
)

_SENSITIVE_KEY_SUFFIXES: tuple[str, ...] = (
    "_password",
    "_passwd",
    "_secret",
    "_api_key",
    "_apikey",
    "_cookie",
    "_private_key",
    "_access_token",
    "_refresh_token",
    "_auth_token",
)

_AUTHORIZATION_RE = re.compile(
    r"(?i)\bAuthorization\s*:\s*(?:Bearer\s+|Basic\s+|Token\s+)?[^\r\n,;\"'}\]]+"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_SK_TOKEN_RE = re.compile(r"\bsk-[A-Za-z0-9._-]{4,}")
_KV_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|password|passwd|secret|client_secret|access_token|refresh_token|auth_token|token|cookie)\s*(=)\s*[^\s,;\"'&}\]]+"
)
_KV_COLON_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|password|passwd|secret|client_secret|cookie)\s*(:)\s*[^\s,;\"'&}\]]+"
)


def stable_digest(obj: Any) -> str:
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _redact_string(value: str) -> str:
    text = _AUTHORIZATION_RE.sub("Authorization: [REDACTED]", value)
    text = _BEARER_RE.sub("[REDACTED]", text)
    text = _SK_TOKEN_RE.sub("[REDACTED]", text)
    text = _KV_SECRET_RE.sub(r"\1\2[REDACTED]", text)
    text = _KV_COLON_SECRET_RE.sub(r"\1\2 [REDACTED]", text)
    return text


def _is_sensitive_key(key: str) -> bool:
    lowered = key.strip().lower()
    if lowered in _SENSITIVE_EXACT_KEYS:
        return True
    return lowered.endswith(_SENSITIVE_KEY_SUFFIXES)


def redact_secrets(data: Any) -> Any:
    if isinstance(data, str):
        return _redact_string(data)
    if isinstance(data, dict):
        redacted: dict[Any, Any] = {}
        for k, v in data.items():
            key_str = str(k)
            if _is_sensitive_key(key_str):
                if isinstance(v, dict):
                    redacted[k] = {sub_k: "[REDACTED]" for sub_k in v}
                elif v is not None and v != "":
                    redacted[k] = "[REDACTED]"
                else:
                    redacted[k] = v
            else:
                redacted[k] = redact_secrets(v)
        return redacted
    if isinstance(data, list):
        return [redact_secrets(item) for item in data]
    if isinstance(data, tuple):
        return [redact_secrets(item) for item in data]
    if isinstance(data, set):
        return sorted(redact_secrets(item) for item in data)
    return data


def _compute_entry_hash(
    seq: int,
    event_id: str,
    timestamp: str,
    mission_id: str,
    event_type: str,
    category: str,
    payload_json: str,
    prev_hash: str,
) -> str:
    envelope = (
        f"{seq}|{event_id}|{timestamp}|{mission_id}|"
        f"{event_type}|{category}|{payload_json}|{prev_hash}"
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


class CausalJournal:
    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._closed = False
        self._init_schema()
        self._last_seq, self._last_hash = self._load_tail()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS journal_events (
                    seq INTEGER PRIMARY KEY,
                    event_id TEXT NOT NULL UNIQUE,
                    timestamp TEXT NOT NULL,
                    mission_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    category TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_journal_mission
                    ON journal_events(mission_id, seq);
                CREATE INDEX IF NOT EXISTS idx_journal_category
                    ON journal_events(category, seq);

                CREATE TABLE IF NOT EXISTS mission_checkpoints (
                    mission_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    lane_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def _load_tail(self) -> tuple[int, str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT seq, entry_hash FROM journal_events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return 0, "GENESIS"
            return int(row["seq"]), str(row["entry_hash"])

    def record(
        self,
        mission_id: str,
        event_type: str,
        category: str,
        payload: Optional[dict[str, Any]] = None,
        event_id: Optional[str] = None,
        timestamp: Optional[str] = None,
    ) -> dict[str, Any]:
        if category not in VALID_CATEGORIES:
            raise ValueError(
                f"Invalid journal category '{category}'. Expected one of: {sorted(VALID_CATEGORIES)}"
            )
        eid = event_id or new_id("evt")
        ts = timestamp or utc_now_iso()
        redacted_payload = redact_secrets(payload or {})
        payload_json = json.dumps(
            redacted_payload, sort_keys=True, separators=(",", ":"), default=str
        )

        with self._lock:
            seq = self._last_seq + 1
            prev_hash = self._last_hash
            entry_hash = _compute_entry_hash(
                seq=seq,
                event_id=eid,
                timestamp=ts,
                mission_id=mission_id,
                event_type=event_type,
                category=category,
                payload_json=payload_json,
                prev_hash=prev_hash,
            )
            self._conn.execute(
                """
                INSERT INTO journal_events (
                    seq, event_id, timestamp, mission_id,
                    event_type, category, payload_json, prev_hash, entry_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    seq,
                    eid,
                    ts,
                    mission_id,
                    event_type,
                    category,
                    payload_json,
                    prev_hash,
                    entry_hash,
                ),
            )
            self._conn.commit()
            self._last_seq = seq
            self._last_hash = entry_hash

        return {
            "seq": seq,
            "event_id": eid,
            "timestamp": ts,
            "mission_id": mission_id,
            "event_type": event_type,
            "category": category,
            "payload": redacted_payload,
            "payload_json": payload_json,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
        }

    append = record

    def verify_chain(self) -> tuple[bool, Optional[str]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT seq, event_id, timestamp, mission_id,
                       event_type, category, payload_json, prev_hash, entry_hash
                FROM journal_events
                ORDER BY seq ASC
                """
            ).fetchall()

        expected_prev = "GENESIS"
        expected_seq = 1
        for row in rows:
            seq = int(row["seq"])
            event_id = str(row["event_id"])
            if seq != expected_seq:
                return (
                    False,
                    f"Sequence gap or deletion detected: expected seq={expected_seq}, got seq={seq}",
                )
            if str(row["prev_hash"]) != expected_prev:
                return (
                    False,
                    f"Broken prev_hash link at seq={seq} ({event_id}): "
                    f"expected {expected_prev}, got {row['prev_hash']}",
                )
            recomputed = _compute_entry_hash(
                seq=seq,
                event_id=event_id,
                timestamp=str(row["timestamp"]),
                mission_id=str(row["mission_id"]),
                event_type=str(row["event_type"]),
                category=str(row["category"]),
                payload_json=str(row["payload_json"]),
                prev_hash=str(row["prev_hash"]),
            )
            if recomputed != str(row["entry_hash"]):
                return (
                    False,
                    f"Tampered entry_hash at seq={seq} ({event_id}): "
                    f"expected {recomputed}, got {row['entry_hash']}",
                )
            expected_prev = str(row["entry_hash"])
            expected_seq += 1

        return True, None

    def query(
        self,
        mission_id: Optional[str] = None,
        category: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if mission_id is not None:
            clauses.append("mission_id = ?")
            params.append(mission_id)
        if category is not None:
            clauses.append("category = ?")
            params.append(category)
        if event_type is not None:
            clauses.append("event_type = ?")
            params.append(event_type)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            f"SELECT seq, event_id, timestamp, mission_id, event_type, category, "
            f"payload_json, prev_hash, entry_hash "
            f"FROM journal_events {where} ORDER BY seq ASC LIMIT ? OFFSET ?"
        )
        params.extend([limit, offset])

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "seq": int(row["seq"]),
                    "event_id": str(row["event_id"]),
                    "timestamp": str(row["timestamp"]),
                    "mission_id": str(row["mission_id"]),
                    "event_type": str(row["event_type"]),
                    "category": str(row["category"]),
                    "payload": json.loads(str(row["payload_json"])),
                    "payload_json": str(row["payload_json"]),
                    "prev_hash": str(row["prev_hash"]),
                    "entry_hash": str(row["entry_hash"]),
                }
            )
        return results

    def events_for_mission(self, mission_id: str, limit: int = 500) -> list[dict[str, Any]]:
        return self.query(mission_id=mission_id, limit=limit)

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT seq, event_id, timestamp, mission_id, event_type, category,
                       payload_json, prev_hash, entry_hash
                FROM journal_events
                ORDER BY seq DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in reversed(rows):
            items.append(
                {
                    "seq": int(row["seq"]),
                    "event_id": str(row["event_id"]),
                    "timestamp": str(row["timestamp"]),
                    "mission_id": str(row["mission_id"]),
                    "event_type": str(row["event_type"]),
                    "category": str(row["category"]),
                    "payload": json.loads(str(row["payload_json"])),
                    "payload_json": str(row["payload_json"]),
                    "prev_hash": str(row["prev_hash"]),
                    "entry_hash": str(row["entry_hash"]),
                }
            )
        return items

    def count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM journal_events").fetchone()
            return int(row["cnt"]) if row else 0

    def save_checkpoint(
        self, mission_id: str, lane_dict: dict[str, Any], status: str
    ) -> None:
        redacted = redact_secrets(lane_dict)
        lane_json = json.dumps(redacted, sort_keys=True, separators=(",", ":"), default=str)
        updated_at = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO mission_checkpoints (mission_id, status, lane_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(mission_id) DO UPDATE SET
                    status = excluded.status,
                    lane_json = excluded.lane_json,
                    updated_at = excluded.updated_at
                """,
                (mission_id, status, lane_json, updated_at),
            )
            self._conn.commit()

    def load_checkpoint(self, mission_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT mission_id, status, lane_json, updated_at
                FROM mission_checkpoints
                WHERE mission_id = ?
                """,
                (mission_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "mission_id": str(row["mission_id"]),
            "status": str(row["status"]),
            "lane": json.loads(str(row["lane_json"])),
            "updated_at": str(row["updated_at"]),
        }

    def list_checkpoints(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT mission_id, status, lane_json, updated_at FROM mission_checkpoints ORDER BY updated_at DESC"
            ).fetchall()
        return [
            {
                "mission_id": str(r["mission_id"]),
                "status": str(r["status"]),
                "lane": json.loads(str(r["lane_json"])),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True
