from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

from .contracts import ActionOutcome, IntentKind, MemorySnapshot, OutcomeStatus, Percept, TraitBounds, Vec2


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True)
class MemoryConfig:
    cell_size_px: float = 160.0
    ema_alpha: float = 0.25
    trait_learning_rate: float = 0.03
    threat_memory_ttl_s: float = 25.0
    threat_event_cooldown_s: float = 2.0
    fatigue_px: float = 5000.0            # caminhada que leva da energia total ao cansaço total
    fatigue_recovery_per_s: float = 0.02  # parada, recupera isto por segundo
    trait_decay_tau_s: float = 900.0      # habituação: traços voltam a 0.5 com esta constante de tempo
    caution_gain_boost: float = 2.0       # ganho de cautela cai perto do teto (saturação suave)


class Memory:
    """Memória por eventos/transições, não por frame; aprendizado causal e limitado."""

    def __init__(
        self,
        config: MemoryConfig = MemoryConfig(),
        valid_position: Optional[Callable[[Vec2], bool]] = None,
    ) -> None:
        self._cfg = config
        self._valid_position = valid_position or (lambda _pos: True)
        self._cell_visits: Dict[Tuple[int, int], int] = {}
        self._rest_scores: Dict[Tuple[int, int], float] = {}
        self._last_cell: Optional[Tuple[int, int]] = None
        self._last_threat_pos: Optional[Vec2] = None
        self._last_threat_at: Optional[float] = None
        self._last_threat_learned_at: Optional[float] = None
        self._threat_active = False
        self._hunt_success_ema: float = 0.5
        self._recent_failures: int = 0
        self._traits = TraitBounds()
        self._fatigue = 0.0
        self._last_pos: Optional[Vec2] = None
        self._last_seen_at: Optional[float] = None

    def _cell_of(self, pos: Vec2) -> Tuple[int, int]:
        s = max(1.0, self._cfg.cell_size_px)
        return (int(pos[0] // s), int(pos[1] // s))

    def _cell_center(self, cell: Tuple[int, int]) -> Vec2:
        s = max(1.0, self._cfg.cell_size_px)
        return ((cell[0] + 0.5) * s, (cell[1] + 0.5) * s)

    def _advance_internal_state(self, percept: Percept) -> None:
        """Fadiga e habituação evoluem com o tempo (limitadas, para pausas não apagarem nada)."""
        if self._last_seen_at is not None and self._last_pos is not None:
            dt = max(0.0, min(5.0, percept.now - self._last_seen_at))
            moved = math.hypot(percept.spider_pos[0] - self._last_pos[0],
                               percept.spider_pos[1] - self._last_pos[1])
            if moved > 0.5:
                self._fatigue = _clamp(self._fatigue + moved / max(1.0, self._cfg.fatigue_px))
            else:
                self._fatigue = _clamp(self._fatigue - dt * self._cfg.fatigue_recovery_per_s)
            k = 1.0 - math.exp(-dt / max(1.0, self._cfg.trait_decay_tau_s))
            t = self._traits
            self._traits = TraitBounds(
                caution=t.caution + (0.5 - t.caution) * k,
                curiosity_bias=t.curiosity_bias + (0.5 - t.curiosity_bias) * k,
                exploration_bias=t.exploration_bias + (0.5 - t.exploration_bias) * k,
                persistence=t.persistence + (0.5 - t.persistence) * k,
            )
        self._last_seen_at, self._last_pos = percept.now, percept.spider_pos

    def record_percept(self, percept: Percept) -> None:
        self._advance_internal_state(percept)
        cell = self._cell_of(percept.spider_pos)
        if cell != self._last_cell:
            self._cell_visits[cell] = self._cell_visits.get(cell, 0) + 1
            self._last_cell = cell

        threat_now = percept.disturbance_score >= 0.65
        if threat_now and not self._threat_active:
            self._last_threat_pos = percept.cursor_pos
            self._last_threat_at = percept.now
            cooldown_ok = (
                self._last_threat_learned_at is None
                or percept.now - self._last_threat_learned_at >= self._cfg.threat_event_cooldown_s
            )
            if cooldown_ok:
                self._traits = TraitBounds(
                    caution=_clamp(self._traits.caution + self._cfg.trait_learning_rate
                                   * self._cfg.caution_gain_boost * (1.0 - self._traits.caution)),
                    curiosity_bias=self._traits.curiosity_bias,
                    exploration_bias=self._traits.exploration_bias,
                    persistence=self._traits.persistence,
                )
                self._last_threat_learned_at = percept.now
        elif threat_now:
            # Update location/time without repeatedly learning from every frame.
            self._last_threat_pos = percept.cursor_pos
            self._last_threat_at = percept.now
        self._threat_active = threat_now

    def remember_rest_spot(self, pos: Vec2, strength: float = 1.0) -> None:
        if self._valid_position(pos):
            cell = self._cell_of(pos)
            self._rest_scores[cell] = max(self._rest_scores.get(cell, 0.0), max(0.0, strength))

    def record_outcome(self, outcome: ActionOutcome) -> None:
        cell = self._cell_of(outcome.pos)
        lr = self._cfg.trait_learning_rate

        if outcome.intent_kind in (IntentKind.STALK_CURSOR, IntentKind.HUNT_FLY):
            # Only a completed attempt updates hunting skill. Interruptions and expiry
            # are not automatically equivalent to a failed capture.
            if outcome.status in (OutcomeStatus.SUCCESS, OutcomeStatus.FAILED):
                success = 1.0 if outcome.status == OutcomeStatus.SUCCESS else 0.0
                a = self._cfg.ema_alpha
                self._hunt_success_ema = _clamp((1.0 - a) * self._hunt_success_ema + a * success)
                self._recent_failures = 0 if success else min(8, self._recent_failures + 1)

        if outcome.intent_kind == IntentKind.REST_AT and outcome.status == OutcomeStatus.SUCCESS:
            self._rest_scores[cell] = self._rest_scores.get(cell, 0.0) + 1.0
            self._fatigue = _clamp(self._fatigue - 0.25)
        if outcome.intent_kind == IntentKind.HUNT_FLY and outcome.status == OutcomeStatus.SUCCESS:
            self._fatigue = _clamp(self._fatigue - 0.35)       # alimentou-se

        if outcome.intent_kind == IntentKind.EXPLORE_CELL and outcome.status == OutcomeStatus.SUCCESS:
            self._traits = TraitBounds(
                caution=self._traits.caution,
                curiosity_bias=self._traits.curiosity_bias,
                exploration_bias=_clamp(self._traits.exploration_bias + lr * 0.5),
                persistence=self._traits.persistence,
            )

        if outcome.intent_kind == IntentKind.INVESTIGATE and outcome.status == OutcomeStatus.SUCCESS:
            self._traits = TraitBounds(
                caution=self._traits.caution,
                curiosity_bias=_clamp(self._traits.curiosity_bias + lr * 0.5),
                exploration_bias=self._traits.exploration_bias,
                persistence=self._traits.persistence,
            )

        # Only interruptions explicitly caused by a threat teach caution.
        if outcome.status == OutcomeStatus.INTERRUPTED and outcome.cause == "threat":
            self._traits = TraitBounds(
                caution=_clamp(self._traits.caution + lr * 0.25),
                curiosity_bias=self._traits.curiosity_bias,
                exploration_bias=self._traits.exploration_bias,
                persistence=_clamp(self._traits.persistence - lr * 0.1),
            )

    def snapshot(self, now: float, spider_pos: Vec2) -> MemorySnapshot:
        cell = self._cell_of(spider_pos)
        current_visits = self._cell_visits.get(cell, 0)

        # Search only a local neighborhood around the current cell. Unvisited
        # cells are valid candidates too; never pick a remote/off-screen cell.
        neighborhood = [
            (cell[0] + dx, cell[1] + dy)
            for dx in range(-2, 3) for dy in range(-2, 3)
            if (dx, dy) != (0, 0)
        ]
        valid_cells = [
            (key, self._cell_visits.get(key, 0)) for key in neighborhood
            if self._valid_position(self._cell_center(key))
        ]
        least_cell: Optional[Vec2] = None
        if valid_cells:
            min_cell = min(valid_cells, key=lambda kv: (kv[1], kv[0]))[0]
            least_cell = self._cell_center(min_cell)

        preferred_rest: Optional[Vec2] = None
        valid_rest = [(k, v) for k, v in self._rest_scores.items()
                      if self._valid_position(self._cell_center(k))]
        if valid_rest:
            best_rest = max(valid_rest, key=lambda kv: (kv[1], kv[0]))[0]
            preferred_rest = self._cell_center(best_rest)

        threat_pos: Optional[Vec2] = None
        threat_age: Optional[float] = None
        if self._last_threat_pos is not None and self._last_threat_at is not None:
            age = max(0.0, now - self._last_threat_at)
            if age <= self._cfg.threat_memory_ttl_s:
                threat_pos, threat_age = self._last_threat_pos, age

        return MemorySnapshot(
            now=now, current_cell_visits=current_visits,
            least_visited_cell=least_cell, preferred_rest_spot=preferred_rest,
            last_threat_pos=threat_pos, last_threat_age_s=threat_age,
            hunt_success_ema=self._hunt_success_ema,
            recent_failures=self._recent_failures, traits=self._traits,
            fatigue=self._fatigue,
        )
