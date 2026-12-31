from __future__ import annotations
from dataclasses import dataclass

from .contracts import Drive, MemorySnapshot, MotivationScores, Percept, PreyKind


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True)
class MotivationConfig:
    base_curiosity: float = 0.25
    base_exploration: float = 0.25
    base_rest: float = 0.30
    base_stillness: float = 0.08


class Motivation:
    """Calcula pesos dinâmicos dos 7 drives e o viés legítimo de não-ação."""

    def __init__(self, config: MotivationConfig = MotivationConfig()) -> None:
        self._cfg = config

    def evaluate(self, percept: Percept, memory: MemorySnapshot) -> MotivationScores:
        traits = memory.traits

        # 1. Segurança: susto atual + cautela emergente + ameaça recente
        threat_decay = 0.0
        if memory.last_threat_age_s is not None:
            threat_decay = max(0.0, 1.0 - (memory.last_threat_age_s / 25.0)) * 0.08
        security = _clamp(percept.disturbance_score * (0.7 + 0.6 * traits.caution) + threat_decay)

        # 2. Caça: condicionada a presas alcançáveis e penalizada por falhas recentes
        has_reachable_prey = any(p.reachable for p in percept.prey_candidates)
        has_fly = any(p.kind == PreyKind.FLY and p.reachable for p in percept.prey_candidates)
        failure_penalty = min(0.65, memory.recent_failures * 0.18)
        hunt = 0.0
        if has_reachable_prey:
            base_hunt = 0.72 if has_fly else 0.62
            hunt = _clamp((base_hunt + 0.2 * memory.hunt_success_ema) * (1.0 - failure_penalty))

        # 3. Manutenção e Construção (sinais de teia; sem mutação direta)
        web_known = percept.web.integrity is not None
        web_damage = _clamp(1.0 - percept.web.integrity) if web_known else 0.0
        tension = abs(percept.web.tension_delta or 0.0)
        maintenance = _clamp(web_damage * 0.9 + tension * 0.4) if web_known else 0.0
        construction = _clamp(
            (0.75 if (percept.web.anchor_available is True and web_known
                      and percept.web.integrity is not None and percept.web.integrity < 0.35) else 0.0)
            + (0.15 * traits.persistence if percept.web.anchor_available is True else 0.0)
        )

        # 4. Curiosidade, Exploração e Repouso
        # Curiosity is stimulus-driven, not a permanent urge to chase the pointer.
        stimulus = _clamp(percept.cursor_speed / 600.0 + percept.sound_level * 0.8)
        curiosity = _clamp(
            self._cfg.base_curiosity * (0.25 + traits.curiosity_bias) * (0.5 + stimulus)
        )
        visit_factor = _clamp(1.0 - min(1.0, memory.current_cell_visits / 12.0))
        exploration = _clamp(self._cfg.base_exploration * (0.4 + traits.exploration_bias) * (0.4 + 0.6 * visit_factor))
        # Descanso acompanha o cansaço: com energia sobrando, explorar vence dormir.
        rest = _clamp(self._cfg.base_rest * (0.30 + 1.40 * memory.fatigue)
                      + (0.20 * memory.fatigue if percept.system_idle_s >= 20.0 else 0.0))
        exploration = _clamp(exploration * (1.20 - 0.55 * memory.fatigue))

        scores = {
            Drive.SECURITY: security,
            Drive.HUNT: hunt,
            Drive.MAINTENANCE: maintenance,
            Drive.CONSTRUCTION: construction,
            Drive.CURIOSITY: curiosity,
            Drive.EXPLORATION: exploration,
            Drive.REST: rest,
        }

        # Viés de não-ação: garante hesitação, observação e pausa como escolha válida
        stillness_bias = _clamp(
            self._cfg.base_stillness
            + (0.12 if not has_reachable_prey and percept.disturbance_score < 0.3 else 0.0)
            - security * 0.35
        )

        return MotivationScores(scores=scores, stillness_bias=stillness_bias)
