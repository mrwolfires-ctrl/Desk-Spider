from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Optional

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
    Vec2,
)


@dataclass(frozen=True)
class DecisionConfig:
    hysteresis_margin: float = 0.20
    threat_preempt_threshold: float = 0.65
    flee_distance_px: float = 240.0


class DecisionSystem:
    """Compara candidatos por contexto, aplica cooldowns, TTL e histerese."""

    def __init__(self, config: DecisionConfig = DecisionConfig()) -> None:
        self._cfg = config
        self._cooldowns_until: Dict[IntentKind, float] = {}
        self._active_intent: Optional[Intent] = None
        self._active_expires_at: float = 0.0

    @property
    def active_intent(self) -> Optional[Intent]:
        return self._active_intent

    def clear_active(self) -> None:
        """Libera o plano após o host assumir sua execução."""
        self._active_intent = None
        self._active_expires_at = 0.0

    def notify_outcome(self, outcome: ActionOutcome) -> None:
        base_cd = self._base_cooldown(outcome.intent_kind)
        if outcome.status == OutcomeStatus.FAILED:
            base_cd *= 1.5
        self._cooldowns_until[outcome.intent_kind] = outcome.timestamp + base_cd
        if self._active_intent is not None and self._active_intent.kind == outcome.intent_kind:
            self._active_intent = None

    def decide(
        self,
        percept: Percept,
        memory: MemorySnapshot,
        motivation: MotivationScores,
        active_intent: Optional[Intent] = None,
    ) -> Intent:
        now = percept.now
        if active_intent is not None and active_intent != self._active_intent:
            self._active_intent = active_intent
            self._active_expires_at = now + active_intent.ttl_s
        current = self._active_intent

        if current is not None and now >= self._active_expires_at:
            self._cooldowns_until[current.kind] = now + self._base_cooldown(current.kind)
            current = None

        candidates = self._build_candidates(percept, memory, motivation)
        best = max(candidates, key=lambda c: c.priority)

        if (
            best.kind == IntentKind.FLEE_TO
            and percept.disturbance_score >= self._cfg.threat_preempt_threshold
            and (current is None or current.kind != IntentKind.FLEE_TO)
        ):
            return self._commit(best, now)

        if current is not None:
            if current.kind == IntentKind.STALK_CURSOR:
                still_present = any(
                    prey.kind == PreyKind.CURSOR and prey.reachable
                    and prey.prey_id == current.target_id
                    for prey in percept.prey_candidates
                )
                if not percept.mouse_capture_ready or not still_present:
                    current = None
            elif current.kind == IntentKind.HUNT_FLY:
                still_present = any(
                    prey.kind == PreyKind.FLY and prey.reachable
                    and prey.prey_id == current.target_id
                    for prey in percept.prey_candidates
                )
                if not still_present:
                    current = None
            elif current.kind == IntentKind.FLEE_TO and percept.disturbance_score < 0.18:
                current = None
            if current is None:
                self._active_intent = None
                self._active_expires_at = 0.0

        if current is not None:
            current_score = self._score_for_kind(current.kind, candidates, current.priority)
            if not current.interruptible and best.kind != IntentKind.FLEE_TO:
                return current
            if best.kind == current.kind:
                # A target change is a new plan, even when the intent category is equal.
                target_changed = (
                    current.target_id != best.target_id
                    or (current.target_pos is None) != (best.target_pos is None)
                    or (current.target_pos is not None and best.target_pos is not None
                        and self._distance(current.target_pos, best.target_pos) > 70.0)
                )
                if not target_changed:
                    return current
                return self._commit(best, now)
            if best.priority < current_score + self._cfg.hysteresis_margin:
                return current

        return self._commit(best, now)

    def _commit(self, intent: Intent, now: float) -> Intent:
        self._active_intent = intent
        self._active_expires_at = now + intent.ttl_s
        return intent

    def _is_on_cooldown(self, kind: IntentKind, now: float) -> bool:
        if kind == IntentKind.IDLE_OBSERVE:
            return False
        return now < self._cooldowns_until.get(kind, 0.0)

    def _score_for_kind(
        self, kind: IntentKind, candidates: list[Intent], fallback: float
    ) -> float:
        for c in candidates:
            if c.kind == kind:
                return c.priority
        return fallback

    def _build_candidates(
        self,
        percept: Percept,
        memory: MemorySnapshot,
        motivation: MotivationScores,
    ) -> list[Intent]:
        now = percept.now
        scores = motivation.scores
        candidates: list[Intent] = []

        # Memory informs caution, but only a current stimulus may trigger flight.
        sec = scores.get(Drive.SECURITY, 0.0)
        if percept.disturbance_score >= 0.18 and sec > 0.15 and not self._is_on_cooldown(IntentKind.FLEE_TO, now):
            candidates.append(
                Intent(
                    kind=IntentKind.FLEE_TO,
                    drive=Drive.SECURITY,
                    target_pos=self._compute_flee_target(percept, memory),
                    priority=min(1.0, sec + percept.disturbance_score * 0.25),
                    ttl_s=3.2,
                    cooldown_s=2.0,
                    interruptible=False,
                )
            )

        hunt = scores.get(Drive.HUNT, 0.0)
        cursor_prey = self._find_prey(percept, PreyKind.CURSOR, only_reachable=True)
        if cursor_prey is not None and not self._is_on_cooldown(IntentKind.STALK_CURSOR, now):
            candidates.append(
                Intent(
                    kind=IntentKind.STALK_CURSOR,
                    drive=Drive.HUNT,
                    target_pos=cursor_prey.pos,
                    target_id=cursor_prey.prey_id,
                    priority=hunt * (0.85 + 0.15 * memory.hunt_success_ema),
                    ttl_s=6.0,
                    cooldown_s=3.0,
                    interruptible=True,
                )
            )

        fly_prey = self._find_prey(percept, PreyKind.FLY, only_reachable=True)
        if (
            fly_prey is not None
            and not self._is_on_cooldown(IntentKind.HUNT_FLY, now)
        ):
            candidates.append(
                Intent(
                    kind=IntentKind.HUNT_FLY,
                    drive=Drive.HUNT,
                    target_pos=fly_prey.pos,
                    target_id=fly_prey.prey_id,
                    priority=hunt * (0.80 + 0.20 * memory.hunt_success_ema),
                    ttl_s=8.0,
                    cooldown_s=4.0,
                    interruptible=True,
                )
            )

        maint = scores.get(Drive.MAINTENANCE, 0.0)
        if percept.web.integrity is not None and percept.web.integrity < 0.85 and not self._is_on_cooldown(IntentKind.REPAIR_WEB, now):
            candidates.append(
                Intent(
                    kind=IntentKind.REPAIR_WEB,
                    drive=Drive.MAINTENANCE,
                    priority=maint,
                    ttl_s=7.0,
                    cooldown_s=5.0,
                    interruptible=True,
                )
            )

        build = scores.get(Drive.CONSTRUCTION, 0.0)
        if (
            percept.web.anchor_available is True
            and percept.web.integrity is not None
            and percept.web.integrity < 0.35
            and not self._is_on_cooldown(IntentKind.BUILD_WEB, now)
        ):
            candidates.append(
                Intent(
                    kind=IntentKind.BUILD_WEB,
                    drive=Drive.CONSTRUCTION,
                    priority=build,
                    ttl_s=10.0,
                    cooldown_s=8.0,
                    interruptible=True,
                )
            )

        cur = scores.get(Drive.CURIOSITY, 0.0)
        if cur > 0.20 and not self._is_on_cooldown(IntentKind.INVESTIGATE, now):
            candidates.append(
                Intent(
                    kind=IntentKind.INVESTIGATE,
                    drive=Drive.CURIOSITY,
                    target_pos=percept.cursor_pos,
                    priority=cur,
                    ttl_s=4.0,
                    cooldown_s=4.0,
                    interruptible=True,
                )
            )

        exp = scores.get(Drive.EXPLORATION, 0.0)
        if memory.least_visited_cell is not None and not self._is_on_cooldown(IntentKind.EXPLORE_CELL, now):
            candidates.append(
                Intent(
                    kind=IntentKind.EXPLORE_CELL,
                    drive=Drive.EXPLORATION,
                    target_pos=memory.least_visited_cell,
                    priority=exp,
                    ttl_s=5.0,
                    cooldown_s=3.0,
                    interruptible=True,
                )
            )

        rest = scores.get(Drive.REST, 0.0)
        if memory.preferred_rest_spot is not None and not self._is_on_cooldown(IntentKind.REST_AT, now):
            candidates.append(
                Intent(
                    kind=IntentKind.REST_AT,
                    drive=Drive.REST,
                    target_pos=memory.preferred_rest_spot,
                    priority=rest,
                    ttl_s=12.0,
                    cooldown_s=6.0,
                    interruptible=True,
                )
            )

        candidates.append(
            Intent(
                kind=IntentKind.IDLE_OBSERVE,
                drive=None,
                target_pos=percept.spider_pos,
                priority=motivation.stillness_bias,
                ttl_s=5.0,
                cooldown_s=0.5,
                interruptible=True,
            )
        )
        return candidates

    @staticmethod
    def _find_prey(
        percept: Percept, kind: PreyKind, only_reachable: bool = False
    ) -> Optional[PreyCandidate]:
        matches = [
            p for p in percept.prey_candidates
            if p.kind == kind and (not only_reachable or p.reachable)
        ]
        if not matches:
            return None
        sx, sy = percept.spider_pos
        return min(matches, key=lambda p: (p.pos[0] - sx) ** 2 + (p.pos[1] - sy) ** 2)

    def _compute_flee_target(self, percept: Percept, memory: MemorySnapshot) -> Vec2:
        sx, sy = percept.spider_pos
        ref = percept.cursor_pos
        dx, dy = sx - ref[0], sy - ref[1]
        norm = (dx * dx + dy * dy) ** 0.5
        if norm < 1e-5:
            return (sx + self._cfg.flee_distance_px, sy)
        return (
            sx + (dx / norm) * self._cfg.flee_distance_px,
            sy + (dy / norm) * self._cfg.flee_distance_px,
        )

    @staticmethod
    def _distance(a: Vec2, b: Vec2) -> float:
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

    @staticmethod
    def _base_cooldown(kind: IntentKind) -> float:
        table = {
            IntentKind.FLEE_TO: 2.0,
            IntentKind.STALK_CURSOR: 3.0,
            IntentKind.HUNT_FLY: 4.0,
            IntentKind.REPAIR_WEB: 5.0,
            IntentKind.BUILD_WEB: 8.0,
            IntentKind.INVESTIGATE: 4.0,
            IntentKind.EXPLORE_CELL: 3.0,
            IntentKind.REST_AT: 6.0,
            IntentKind.IDLE_OBSERVE: 0.5,
        }
        return table.get(kind, 2.0)
