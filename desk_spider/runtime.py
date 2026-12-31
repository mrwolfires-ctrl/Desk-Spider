from __future__ import annotations
from typing import Callable, Iterable, Optional

from .contracts import Intent, Vec2, WebSignal
from .decision import DecisionSystem
from .idle_tracker import GlobalIdleTracker
from .memory import Memory
from .motivation import Motivation
from .perception import Perception, FlySnapshot


class _ReadOnlyWebBridge:
    def __init__(self, provider: Callable[[], WebSignal]):
        self._provider = provider

    def get_signal(self) -> WebSignal:
        return self._provider()


class CognitiveAdvisor:
    """Orquestra cognição e entrega intenções; nunca move a aranha diretamente."""

    def __init__(
        self,
        mouse_state,
        valid_position: Callable[[Vec2], bool],
        web_signal: Callable[[], WebSignal],
        system_idle_provider: Optional[Callable[[], Optional[float]]] = None,
        route_checker: Optional[Callable[[Vec2, Vec2], bool]] = None,
        reach_radius_fly: float = 4000.0,
    ) -> None:
        self.idle_tracker = GlobalIdleTracker(mouse_state)
        self.memory = Memory(valid_position=valid_position)
        self.motivation = Motivation()
        self.decision = DecisionSystem()
        self.perception = Perception(
            mouse_state=mouse_state,
            idle_tracker=self.idle_tracker,
            web_bridge=_ReadOnlyWebBridge(web_signal),
            # Reachability is intentionally unknown until the host supplies a
            # real route checker. Distance alone never authorizes a hunt.
            route_checker=route_checker,
            reach_radius_fly=reach_radius_fly,
        )
        self._system_idle_provider = system_idle_provider
        self._last_percept = None

    def observe(
        self,
        now: float,
        spider_pos: Vec2,
        cursor_pos: Vec2,
        cursor_speed: float,
        sound_level: float = 0.0,
        active_flies: Iterable[FlySnapshot] = (),
        external_shock: float = 0.0,
        rest_spot: Optional[Vec2] = None,
    ):
        if self._system_idle_provider is not None:
            idle_s = self._system_idle_provider()
            if idle_s is not None:
                self.idle_tracker.sync_external_activity(now - max(0.0, idle_s))

        percept = self.perception.sense(
            now=now,
            spider_pos=spider_pos,
            cursor_pos=cursor_pos,
            sound_level=sound_level,
            active_flies=active_flies,
            external_shock=external_shock,
        )
        self._last_percept = percept
        self.memory.record_percept(percept)
        if rest_spot is not None:
            self.memory.remember_rest_spot(rest_spot)
        return percept

    def choose(self, now: float, spider_pos: Vec2) -> Intent:
        if self._last_percept is None:
            raise RuntimeError("observe() precisa ser chamado antes de choose().")
        snapshot = self.memory.snapshot(now, spider_pos)
        scores = self.motivation.evaluate(self._last_percept, snapshot)
        intent = self.decision.decide(self._last_percept, snapshot, scores)
        # The host consumes this one-shot proposal and owns its execution lifecycle.
        self.decision.clear_active()
        return intent

    def record_outcome(self, outcome) -> None:
        self.memory.record_outcome(outcome)
        self.decision.notify_outcome(outcome)
