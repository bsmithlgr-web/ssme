from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class ExecutionPhase(str, Enum):
    INTENT = "INTENT"
    UNDERSTAND = "UNDERSTAND"
    OBSERVE = "OBSERVE"
    PROJECT = "PROJECT"
    PREPARE = "PREPARE"
    CHECK = "CHECK"
    ARBITRATE = "ARBITRATE"
    AUTHORIZE = "AUTHORIZE"
    DISPATCH = "DISPATCH"
    VERIFY = "VERIFY"
    COMMIT = "COMMIT"
    LEARN = "LEARN"


class TransactionState(str, Enum):
    CREATED = "CREATED"
    OBSERVING = "OBSERVING"
    PREPARED = "PREPARED"
    WAITING_RESOURCE = "WAITING_RESOURCE"
    WAITING_CONFLICT = "WAITING_CONFLICT"
    AUTHORIZED = "AUTHORIZED"
    DISPATCHED = "DISPATCHED"
    VERIFYING = "VERIFYING"
    CONFIRMED = "CONFIRMED"
    UNCERTAIN = "UNCERTAIN"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    RECOVERING = "RECOVERING"
    CANCELLED = "CANCELLED"


class VerificationStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    NOT_CONFIRMED = "NOT_CONFIRMED"
    UNCERTAIN = "UNCERTAIN"
    FAILED = "FAILED"


class VerificationState(str, Enum):
    RECEIVED = "received"
    CORROBORATED = "corroborated"
    LIVE_VERIFIED = "live_verified"
    CONTRADICTED = "contradicted"
    UNKNOWN = "unknown"


class Permission(str, Enum):
    READ = "read"
    PREPARE = "prepare"
    EXECUTE = "execute"
    WRITE = "write"
    SEND = "send"
    PUBLISH = "publish"
    DELETE = "delete"
    PAY = "pay"
    ADMIN = "admin"


SENSITIVE_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.SEND,
        Permission.PUBLISH,
        Permission.DELETE,
        Permission.PAY,
        Permission.ADMIN,
    }
)


class EffectClass(str, Enum):
    PURE = "pure"
    IDEMPOTENT = "idempotent"
    COMPENSATABLE = "compensatable"
    IRREVERSIBLE = "irreversible"


class ConflictKind(str, Enum):
    FREE = "FREE"
    COORDINATED = "COORDINATED"
    EXCLUSIVE = "EXCLUSIVE"


class ParallelismKind(str, Enum):
    COGNITIVE = "cognitive"
    PREPARATORY = "preparatory"
    APPLICATIVE = "applicative"


@dataclass(frozen=True)
class CapabilityProfile:
    backend_name: str
    supports_parallel_reads: bool = True
    supports_parallel_writes_distinct_objects: bool = False
    supports_parallel_writes_same_object: bool = False
    supports_offscreen_dispatch: bool = True
    supports_dom_access: bool = True
    supports_accessibility_tree: bool = False
    supports_incremental_frame_diff: bool = False
    supports_real_browser: bool = False
    max_concurrent_targets: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TargetBinding:
    surface_id: str
    resource_id: str
    route: str
    display_identity: str
    app_id: str = "sandbox_web"
    expected_version: Optional[int] = None
    last_seen_digest: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Observation:
    obs_id: str
    mission_id: str
    resource_id: str
    observed_at: str
    source: str
    validity_scope: str
    freshness_policy_sec: float
    verification_state: VerificationState
    content: dict[str, Any]
    version: int
    digest: str
    untrusted_flags: list[str] = field(default_factory=list)
    ax_summary: Optional[dict[str, Any]] = None
    frame_hash: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["verification_state"] = self.verification_state.value
        return data


@dataclass
class StateProjection:
    projection_id: str
    mission_id: str
    target_resource: str
    app_id: str
    surface_id: str
    observed_state: dict[str, Any]
    version: int
    observed_at: str
    provenance: str
    digest: str
    detected_changes: list[str] = field(default_factory=list)
    completed_actions: list[str] = field(default_factory=list)
    remaining_actions: list[str] = field(default_factory=list)
    confidence: float = 1.0
    invalidation_conditions: list[str] = field(default_factory=list)
    verification_state: VerificationState = VerificationState.LIVE_VERIFIED
    freshness_policy_sec: float = 30.0
    untrusted_flags: list[str] = field(default_factory=list)
    suspended: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["verification_state"] = self.verification_state.value
        return data


@dataclass
class ActionOp:
    op_id: str
    kind: str
    target_resource: str
    payload: dict[str, Any] = field(default_factory=dict)
    required_permission: Permission = Permission.READ
    effect_class: EffectClass = EffectClass.PURE
    idempotency_key: Optional[str] = None
    is_write: bool = False
    expected_outcome: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["required_permission"] = self.required_permission.value
        data["effect_class"] = self.effect_class.value
        return data


@dataclass
class HandleLease:
    handle_id: str
    fencing_token: int
    epoch: int
    mission_id: str
    surface_id: str
    conflict_kind: ConflictKind
    allowed_permissions: set[Permission]
    target_binding: TargetBinding
    acquired_at: float
    expires_at: float
    quarantine_on_uncertainty: bool = True

    def is_expired(self, now_monotonic: float) -> bool:
        return now_monotonic >= self.expires_at


@dataclass
class EvidenceReceipt:
    receipt_id: str
    op_id: str
    verified_at: str
    proof_type: str
    status: VerificationStatus
    expected_outcome: str
    initial_digest: Optional[str]
    observed_version: Optional[int]
    observed_digest: Optional[str]
    confirmed: bool
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


@dataclass
class TransactionLane:
    lane_id: str
    mission_id: str
    target_binding: TargetBinding
    permission_scope: list[Permission]
    state_snapshot: dict[str, Any] = field(default_factory=dict)
    action_plan: list[ActionOp] = field(default_factory=list)
    conflict_set: list[str] = field(default_factory=list)
    evidence_ledger: list[EvidenceReceipt] = field(default_factory=list)
    recovery_state: dict[str, Any] = field(default_factory=dict)
    state: TransactionState = TransactionState.CREATED
    current_phase: ExecutionPhase = ExecutionPhase.INTENT
    state_history: list[str] = field(default_factory=lambda: [TransactionState.CREATED.value])
    phase_history: list[str] = field(default_factory=lambda: [ExecutionPhase.INTENT.value])
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "lane_id": self.lane_id,
            "mission_id": self.mission_id,
            "target_binding": self.target_binding.to_dict(),
            "permission_scope": [p.value for p in self.permission_scope],
            "state_snapshot": self.state_snapshot,
            "action_plan": [op.to_dict() for op in self.action_plan],
            "conflict_set": list(self.conflict_set),
            "evidence_ledger": [e.to_dict() for e in self.evidence_ledger],
            "recovery_state": self.recovery_state,
            "state": self.state.value,
            "current_phase": self.current_phase.value,
            "state_history": list(self.state_history),
            "phase_history": list(self.phase_history),
            "version": self.version,
        }


@dataclass
class Mission:
    mission_id: str
    objective: str
    target_app: str
    target_binding: TargetBinding
    operations: list[ActionOp]
    permissions: set[Permission]
    priority: int = 5
    urgency: int = 5
    mandate_id: str = "mandate_default"
    depends_on: list[str] = field(default_factory=list)
    freshness_sec: float = 30.0
    created_at: str = field(default_factory=utc_now_iso)
    status: TransactionState = TransactionState.CREATED
    cancel_requested: bool = False
    dry_run: Optional[bool] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class MissionResult:
    mission_id: str
    objective: str
    status: TransactionState
    verification_status: VerificationStatus
    confirmed: bool
    evidence: list[EvidenceReceipt]
    uncertain_ops: list[str]
    reason: str
    metrics: dict[str, Any]
    state_history: list[str]
    phase_history: list[str] = field(default_factory=list)
    output: dict[str, Any] = field(default_factory=dict)
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "mission_id": self.mission_id,
            "objective": self.objective,
            "status": self.status.value,
            "verification_status": self.verification_status.value,
            "confirmed": self.confirmed,
            "evidence": [e.to_dict() for e in self.evidence],
            "uncertain_ops": list(self.uncertain_ops),
            "reason": self.reason,
            "metrics": self.metrics,
            "state_history": list(self.state_history),
            "phase_history": list(self.phase_history),
            "output": self.output,
            "dry_run": self.dry_run,
        }
