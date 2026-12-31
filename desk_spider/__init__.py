"""Desk Spider — Camada de inteligência comportamental (rascunho refinado)."""

from .contracts import (
    ActionOutcome,
    Drive,
    Intent,
    IntentKind,
    MemorySnapshot,
    MotivationScores,
    OutcomeStatus,
    Percept,
    PreyCandidate,
    PreyKind,
    TraitBounds,
    Vec2,
    WebSignal,
)
from .perception import Perception, FlySnapshot, IDLE_MOUSE_DEFAULT, FLIES_IDLE_WINDOW_S
from .memory import Memory, MemoryConfig
from .motivation import Motivation, MotivationConfig
from .decision import DecisionSystem, DecisionConfig
from .behavior import BehaviorSystem, LegacyBridgeProtocol, WebActionBridgeProtocol
from .idle_tracker import GlobalIdleTracker, IdleConfig
from .flies_manager import (FliesManager, FliesConfig, FlyEntity, FlyLifecycleState,
                            MothsManager, MothsConfig)
from .runtime import CognitiveAdvisor

__all__ = [
    "ActionOutcome",
    "BehaviorSystem",
    "DecisionConfig",
    "DecisionSystem",
    "CognitiveAdvisor",
    "Drive",
    "FLIES_IDLE_WINDOW_S",
    "FliesConfig",
    "FliesManager",
    "MothsManager",
    "MothsConfig",
    "FlyEntity",
    "FlyLifecycleState",
    "FlySnapshot",
    "GlobalIdleTracker",
    "IDLE_MOUSE_DEFAULT",
    "IdleConfig",
    "Intent",
    "IntentKind",
    "LegacyBridgeProtocol",
    "Memory",
    "MemoryConfig",
    "MemorySnapshot",
    "Motivation",
    "MotivationConfig",
    "MotivationScores",
    "OutcomeStatus",
    "Percept",
    "Perception",
    "PreyCandidate",
    "PreyKind",
    "TraitBounds",
    "Vec2",
    "WebActionBridgeProtocol",
    "WebSignal",
]
