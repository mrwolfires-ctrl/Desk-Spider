from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional, Protocol, Tuple, runtime_checkable

Vec2 = Tuple[float, float]


class Drive(str, Enum):
    SECURITY = "security"
    CURIOSITY = "curiosity"
    EXPLORATION = "exploration"
    REST = "rest"
    MAINTENANCE = "maintenance"
    HUNT = "hunt"
    CONSTRUCTION = "construction"


class IntentKind(str, Enum):
    IDLE_OBSERVE = "idle_observe"
    FLEE_TO = "flee_to"
    INVESTIGATE = "investigate"
    EXPLORE_CELL = "explore_cell"
    REST_AT = "rest_at"
    REPAIR_WEB = "repair_web"
    BUILD_WEB = "build_web"
    STALK_CURSOR = "stalk_cursor"
    HUNT_FLY = "hunt_fly"
    HUNT_MOTH = "hunt_fly"            # alias: a presa agora é a mariposa


class OutcomeStatus(str, Enum):
    SUCCESS = "success"
    INTERRUPTED = "interrupted"
    FAILED = "failed"
    EXPIRED = "expired"


class PreyKind(str, Enum):
    CURSOR = "cursor"
    FLY = "fly"
    MOTH = "fly"                      # alias: a presa agora é a mariposa


@dataclass(frozen=True)
class PreyCandidate:
    prey_id: str
    kind: PreyKind
    pos: Vec2
    reachable: bool
    expires_at: Optional[float] = None
    distance_px: Optional[float] = None
    state: str = "active"


@dataclass(frozen=True)
class WebSignal:
    # None means "not observed", never assume a perfect web when the bridge is absent.
    integrity: Optional[float] = None
    tension_delta: Optional[float] = None
    anchor_available: Optional[bool] = None


@dataclass(frozen=True)
class Percept:
    now: float
    spider_pos: Vec2
    cursor_pos: Vec2
    cursor_speed: float
    mouse_idle_s: float               # derivado de M["moved"]
    mouse_capture_ready: bool         # mouse_idle_s >= IDLE_MOUSE
    system_idle_s: float              # mouse + teclado + som (com debounce)
    flies_window_open: bool           # system_idle_s >= 60.0
    sound_level: float                # normalizado 0.0 .. 1.0
    disturbance_score: float          # susto recente [0.0 .. 1.0]
    web: WebSignal
    prey_candidates: Tuple[PreyCandidate, ...] = ()


@dataclass(frozen=True)
class TraitBounds:
    caution: float = 0.5              # [0.0, 1.0]
    curiosity_bias: float = 0.5       # [0.0, 1.0]
    exploration_bias: float = 0.5     # [0.0, 1.0]
    persistence: float = 0.5          # [0.0, 1.0]


@dataclass(frozen=True)
class MemorySnapshot:
    now: float
    current_cell_visits: int
    least_visited_cell: Optional[Vec2]
    preferred_rest_spot: Optional[Vec2]
    last_threat_pos: Optional[Vec2]
    last_threat_age_s: Optional[float]
    hunt_success_ema: float           # [0.0, 1.0]
    recent_failures: int
    traits: TraitBounds
    fatigue: float = 0.0              # [0.0, 1.0]: sobe andando, desce parada/dormindo


@dataclass(frozen=True)
class MotivationScores:
    scores: Dict[Drive, float]
    stillness_bias: float             # incentivo explícito a não trocar de estado


@dataclass(frozen=True)
class Intent:
    kind: IntentKind
    drive: Optional[Drive]
    target_pos: Optional[Vec2] = None
    target_id: Optional[str] = None
    priority: float = 0.0
    ttl_s: float = 4.0
    cooldown_s: float = 1.5
    interruptible: bool = True
    reason: str = ""


@dataclass(frozen=True)
class ActionOutcome:
    intent_kind: IntentKind
    status: OutcomeStatus
    pos: Vec2
    timestamp: float
    target_id: Optional[str] = None
    reason: str = ""
    cause: str = ""


@runtime_checkable
class PerceptionModule(Protocol):
    def sense(self, now: float, spider_pos: Vec2) -> Percept: ...


@runtime_checkable
class MemoryModule(Protocol):
    def record_percept(self, percept: Percept) -> None: ...
    def record_outcome(self, outcome: ActionOutcome) -> None: ...
    def snapshot(self, now: float, spider_pos: Vec2) -> MemorySnapshot: ...


@runtime_checkable
class MotivationModule(Protocol):
    def evaluate(self, percept: Percept, memory: MemorySnapshot) -> MotivationScores: ...


@runtime_checkable
class DecisionModule(Protocol):
    def decide(
        self,
        percept: Percept,
        memory: MemorySnapshot,
        motivation: MotivationScores,
        active_intent: Optional[Intent],
    ) -> Intent: ...


@runtime_checkable
class BehaviorModule(Protocol):
    def step(self, dt: float, intent: Intent) -> Optional[ActionOutcome]: ...
    def interrupt(self, reason: str) -> Optional[ActionOutcome]: ...
