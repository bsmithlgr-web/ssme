from __future__ import annotations

import asyncio
from dataclasses import dataclass
import time
from typing import Any, Optional

from core.missions.models import (
    ConflictKind,
    HandleLease,
    Permission,
    TargetBinding,
    new_id,
)


class ConflictDetectionEngine:
    @staticmethod
    def classify(
        modes_a: dict[str, str], modes_b: dict[str, str]
    ) -> tuple[ConflictKind, list[str]]:
        shared = sorted(set(modes_a.keys()) & set(modes_b.keys()))
        if not shared:
            return ConflictKind.FREE, []
        exclusive_keys = [
            k
            for k in shared
            if modes_a[k].lower() == "write" or modes_b[k].lower() == "write"
        ]
        if exclusive_keys:
            return ConflictKind.EXCLUSIVE, exclusive_keys
        return ConflictKind.COORDINATED, shared


@dataclass
class _ActiveLease:
    handle: HandleLease
    resource_modes: dict[str, str]


@dataclass
class _Waiter:
    waiter_id: int
    mission_id: str
    priority: int
    urgency: int
    enqueued_at: float
    resource_modes: dict[str, str]

    def effective_priority(self, now_monotonic: float) -> int:
        wait_sec = max(0.0, now_monotonic - self.enqueued_at)
        return self.priority * 10 + self.urgency + int(wait_sec * 5)


class TransactionArbiter:
    def __init__(self, default_lease_sec: float = 15.0) -> None:
        self.default_lease_sec = float(default_lease_sec)
        self._cond = asyncio.Condition()
        self._active: dict[str, _ActiveLease] = {}
        self._waiters: list[_Waiter] = []
        self._waiter_seq: int = 0

        self._fencing_counter: int = 0
        self._global_epoch: int = 1
        self._surface_epochs: dict[str, int] = {}
        self._resource_write_tokens: dict[str, int] = {}
        self._handle_write_keys: dict[str, tuple[str, ...]] = {}
        self._released_handles: set[str] = set()

        self.conflict_waits: int = 0
        self.conflicts_detected: int = 0
        self.stale_token_rejections: int = 0

    @property
    def global_epoch(self) -> int:
        return self._global_epoch

    @property
    def fencing_counter(self) -> int:
        return self._fencing_counter

    def bump_epoch(self) -> int:
        self._global_epoch += 1
        return self._global_epoch

    def advance_epoch(self, surface_id: str) -> int:
        self._fencing_counter += 1
        self._surface_epochs[surface_id] = self._fencing_counter
        return self._fencing_counter

    def _reap_expired_unlocked(self, now_monotonic: float) -> list[str]:
        expired_ids = [
            hid
            for hid, entry in self._active.items()
            if entry.handle.is_expired(now_monotonic)
        ]
        for hid in expired_ids:
            self._active.pop(hid, None)
            self._released_handles.add(hid)
        return expired_ids

    def reap_expired(self, now_monotonic: Optional[float] = None) -> list[str]:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        return self._reap_expired_unlocked(now)

    def _conflicts_with_active(self, resource_modes: dict[str, str]) -> bool:
        for entry in self._active.values():
            kind, _ = ConflictDetectionEngine.classify(resource_modes, entry.resource_modes)
            if kind == ConflictKind.EXCLUSIVE:
                return True
        return False

    def _can_acquire_unlocked(self, waiter: _Waiter, now_monotonic: float) -> bool:
        if self._conflicts_with_active(waiter.resource_modes):
            return False

        my_score = (waiter.effective_priority(now_monotonic), -waiter.waiter_id)
        for other in self._waiters:
            if other.waiter_id == waiter.waiter_id:
                continue
            kind, _ = ConflictDetectionEngine.classify(
                waiter.resource_modes, other.resource_modes
            )
            if kind != ConflictKind.EXCLUSIVE:
                continue
            other_score = (other.effective_priority(now_monotonic), -other.waiter_id)
            if other_score > my_score:
                return False
        return True

    async def acquire(
        self,
        mission_id: str,
        surface_id: str,
        resource_modes: dict[str, str],
        target_binding: TargetBinding,
        allowed_permissions: set[Permission],
        conflict_kind: ConflictKind = ConflictKind.EXCLUSIVE,
        priority: int = 5,
        urgency: int = 5,
        lease_sec: Optional[float] = None,
        timeout_sec: float = 30.0,
    ) -> HandleLease:
        canonical_modes = {k: resource_modes[k].lower() for k in sorted(resource_modes.keys())}
        ttl = self.default_lease_sec if lease_sec is None else float(lease_sec)
        deadline = time.monotonic() + float(timeout_sec)

        async with self._cond:
            now = time.monotonic()
            self._reap_expired_unlocked(now)
            self._waiter_seq += 1
            waiter = _Waiter(
                waiter_id=self._waiter_seq,
                mission_id=mission_id,
                priority=int(priority),
                urgency=int(urgency),
                enqueued_at=now,
                resource_modes=canonical_modes,
            )
            self._waiters.append(waiter)
            waited_for_conflict = False
            try:
                while True:
                    now = time.monotonic()
                    if self._reap_expired_unlocked(now):
                        self._cond.notify_all()
                    if self._can_acquire_unlocked(waiter, now):
                        break

                    if not waited_for_conflict:
                        waited_for_conflict = True
                        self.conflicts_detected += 1
                        self.conflict_waits += 1

                    remaining = deadline - now
                    if remaining <= 0:
                        raise TimeoutError(
                            f"Arbitration timeout for mission {mission_id} on keys {list(canonical_modes.keys())}"
                        )
                    try:
                        await asyncio.wait_for(
                            self._cond.wait(), timeout=min(0.05, remaining)
                        )
                    except asyncio.TimeoutError:
                        continue

                acquired_at = time.monotonic()
                self._fencing_counter += 1
                token = self._fencing_counter
                handle = HandleLease(
                    handle_id=new_id("hdl"),
                    fencing_token=token,
                    epoch=self._global_epoch,
                    mission_id=mission_id,
                    surface_id=surface_id,
                    conflict_kind=conflict_kind,
                    allowed_permissions=set(allowed_permissions),
                    target_binding=target_binding,
                    acquired_at=acquired_at,
                    expires_at=acquired_at + ttl,
                )

                write_keys = tuple(
                    k for k, m in canonical_modes.items() if m == "write"
                )
                if conflict_kind == ConflictKind.EXCLUSIVE or write_keys:
                    for key in write_keys:
                        self._resource_write_tokens[key] = token
                    if target_binding.resource_id in canonical_modes and (
                        canonical_modes[target_binding.resource_id] == "write"
                        or conflict_kind == ConflictKind.EXCLUSIVE
                    ):
                        self._resource_write_tokens[target_binding.resource_id] = token
                    elif conflict_kind == ConflictKind.EXCLUSIVE and not write_keys:
                        self._resource_write_tokens[target_binding.resource_id] = token
                    self._handle_write_keys[handle.handle_id] = write_keys

                self._active[handle.handle_id] = _ActiveLease(
                    handle=handle,
                    resource_modes=canonical_modes,
                )
                return handle
            finally:
                if waiter in self._waiters:
                    self._waiters.remove(waiter)
                self._cond.notify_all()

    async def release(self, handle_or_id: HandleLease | str) -> bool:
        handle_id = (
            handle_or_id.handle_id
            if isinstance(handle_or_id, HandleLease)
            else str(handle_or_id)
        )
        async with self._cond:
            existed = self._active.pop(handle_id, None) is not None
            self._released_handles.add(handle_id)
            self._cond.notify_all()
            return existed

    def validate_token(
        self, handle: HandleLease, now_monotonic: Optional[float] = None
    ) -> tuple[bool, str]:
        now = time.monotonic() if now_monotonic is None else now_monotonic

        if handle.is_expired(now):
            self.stale_token_rejections += 1
            return False, "lease_expired"

        if handle.epoch < self._global_epoch:
            self.stale_token_rejections += 1
            return (
                False,
                f"stale_global_epoch:{handle.epoch}<{self._global_epoch}",
            )

        surface_min = self._surface_epochs.get(handle.surface_id, 0)
        if handle.fencing_token < surface_min:
            self.stale_token_rejections += 1
            return (
                False,
                f"stale_surface_token:{handle.fencing_token}<{surface_min}",
            )

        if handle.conflict_kind == ConflictKind.EXCLUSIVE:
            res_id = handle.target_binding.resource_id
            latest_res_token = self._resource_write_tokens.get(res_id, 0)
            if handle.fencing_token < latest_res_token:
                self.stale_token_rejections += 1
                return (
                    False,
                    f"stale_resource_write_token:{res_id}:{handle.fencing_token}<{latest_res_token}",
                )
            for key in self._handle_write_keys.get(handle.handle_id, ()):
                latest_key_token = self._resource_write_tokens.get(key, 0)
                if handle.fencing_token < latest_key_token:
                    self.stale_token_rejections += 1
                    return (
                        False,
                        f"stale_write_key_token:{key}:{handle.fencing_token}<{latest_key_token}",
                    )

        if handle.handle_id in self._released_handles:
            self.stale_token_rejections += 1
            return False, "stale_lease_released"

        return True, "valid"

    def active_leases_snapshot(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        self._reap_expired_unlocked(now)
        snapshot: list[dict[str, Any]] = []
        for entry in self._active.values():
            h = entry.handle
            snapshot.append(
                {
                    "handle_id": h.handle_id,
                    "mission_id": h.mission_id,
                    "surface_id": h.surface_id,
                    "resource_id": h.target_binding.resource_id,
                    "conflict_kind": h.conflict_kind.value,
                    "fencing_token": h.fencing_token,
                    "epoch": h.epoch,
                    "remaining_sec": round(max(0.0, h.expires_at - now), 3),
                    "resource_modes": dict(entry.resource_modes),
                }
            )
        return snapshot

    def metrics(self) -> dict[str, Any]:
        leases = self.active_leases_snapshot()
        return {
            "global_epoch": self._global_epoch,
            "fencing_counter": self._fencing_counter,
            "conflict_waits": self.conflict_waits,
            "conflicts_detected": self.conflicts_detected,
            "stale_token_rejections": self.stale_token_rejections,
            "active_lease_count": len(leases),
            "active_leases": leases,
            "waiting_count": len(self._waiters),
        }
