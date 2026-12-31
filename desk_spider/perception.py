from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping, Optional, Protocol

from .contracts import (
    Percept,
    PreyCandidate,
    PreyKind,
    Vec2,
    WebSignal,
)

IDLE_MOUSE_DEFAULT = 10.0
FLIES_IDLE_WINDOW_S = 60.0


class IdleTrackerProtocol(Protocol):
    """Rastreador externo de inatividade global (mouse + teclado + som)."""
    def tick(self, now: float, sound_level: float = 0.0) -> float: ...


class WebBridgeProtocol(Protocol):
    """Leitura somente-leitura da ponte de tecelagem (sem mutação)."""
    def get_signal(self) -> WebSignal: ...


@dataclass(frozen=True)
class FlySnapshot:
    fly_id: str
    pos: Vec2
    expires_at: Optional[float] = None
    state: str = "active"


class Perception:
    """Adapta fontes existentes (M['moved'], IDLE_MOUSE, ambiente e teia) em Percept."""

    def __init__(
        self,
        mouse_state: Mapping[str, float],
        idle_tracker: IdleTrackerProtocol,
        web_bridge: Optional[WebBridgeProtocol] = None,
        idle_mouse_s: float = IDLE_MOUSE_DEFAULT,
        flies_window_s: float = FLIES_IDLE_WINDOW_S,
        reach_radius_cursor: float = 260.0,
        reach_radius_fly: float = 320.0,
        disturbance_decay_per_s: float = 0.65,
        route_checker: Optional[Callable[[Vec2, Vec2], bool]] = None,
    ) -> None:
        self._mouse_state = mouse_state
        self._idle_tracker = idle_tracker
        self._web_bridge = web_bridge
        self._idle_mouse_s = idle_mouse_s
        self._flies_window_s = flies_window_s
        self._reach_radius_cursor = reach_radius_cursor
        self._reach_radius_fly = reach_radius_fly
        self._disturbance_decay_per_s = disturbance_decay_per_s
        self._route_checker = route_checker

        self._prev_cursor_pos: Optional[Vec2] = None
        self._prev_now: Optional[float] = None
        self._disturbance_score: float = 0.0

    def sense(
        self,
        now: float,
        spider_pos: Vec2,
        cursor_pos: Optional[Vec2] = None,
        sound_level: float = 0.0,
        active_flies: Iterable[FlySnapshot] = (),
        external_shock: float = 0.0,
    ) -> Percept:
        effective_cursor: Vec2 = (
            cursor_pos
            if cursor_pos is not None
            else (float(self._mouse_state.get("x", spider_pos[0])), float(self._mouse_state.get("y", spider_pos[1])))
        )
        dt = max(0.0, now - self._prev_now) if self._prev_now is not None else 0.0
        cursor_speed = self._compute_cursor_speed(effective_cursor, dt)

        # Fonte única do cursor: preserva M["moved"] e IDLE_MOUSE sem duplicar relógio.
        last_moved = float(self._mouse_state.get("moved", now))
        mouse_idle_s = max(0.0, now - last_moved)
        mouse_capture_ready = mouse_idle_s >= self._idle_mouse_s

        clamped_sound = max(0.0, min(1.0, float(sound_level)))
        system_idle_s = max(0.0, float(self._idle_tracker.tick(now, clamped_sound)))
        flies_window_open = system_idle_s >= self._flies_window_s

        self._update_disturbance(dt, cursor_speed, clamped_sound, external_shock)

        web_signal = (
            self._web_bridge.get_signal()
            if self._web_bridge is not None
            else WebSignal()
        )

        candidates = self._build_prey_candidates(
            spider_pos=spider_pos,
            cursor_pos=effective_cursor,
            mouse_capture_ready=mouse_capture_ready,
            flies_window_open=flies_window_open,
            active_flies=active_flies,
            route_checker=self._route_checker,
        )

        self._prev_cursor_pos = effective_cursor
        self._prev_now = now

        return Percept(
            now=now,
            spider_pos=spider_pos,
            cursor_pos=effective_cursor,
            cursor_speed=cursor_speed,
            mouse_idle_s=mouse_idle_s,
            mouse_capture_ready=mouse_capture_ready,
            system_idle_s=system_idle_s,
            flies_window_open=flies_window_open,
            sound_level=clamped_sound,
            disturbance_score=self._disturbance_score,
            web=web_signal,
            prey_candidates=tuple(candidates),
        )

    def _compute_cursor_speed(self, cursor_pos: Vec2, dt: float) -> float:
        if self._prev_cursor_pos is None or dt <= 1e-6:
            return 0.0
        dx = cursor_pos[0] - self._prev_cursor_pos[0]
        dy = cursor_pos[1] - self._prev_cursor_pos[1]
        return ((dx * dx + dy * dy) ** 0.5) / dt

    def _update_disturbance(
        self,
        dt: float,
        cursor_speed: float,
        sound_level: float,
        external_shock: float,
    ) -> None:
        self._disturbance_score = max(0.0, self._disturbance_score - self._disturbance_decay_per_s * dt)
        speed_spike = max(0.0, (cursor_speed - 1400.0) / 2600.0)
        sound_spike = max(0.0, (sound_level - 0.75) * 1.4)
        spike = max(speed_spike, sound_spike, max(0.0, external_shock))
        self._disturbance_score = min(1.0, max(self._disturbance_score, spike))

    def _build_prey_candidates(
        self,
        spider_pos: Vec2,
        cursor_pos: Vec2,
        mouse_capture_ready: bool,
        flies_window_open: bool,
        active_flies: Iterable[FlySnapshot],
        route_checker: Optional[Callable[[Vec2, Vec2], bool]],
    ) -> list[PreyCandidate]:
        candidates: list[PreyCandidate] = []

        if mouse_capture_ready:
            dist_cursor = self._distance(spider_pos, cursor_pos)
            candidates.append(
                PreyCandidate(
                    prey_id="cursor",
                    kind=PreyKind.CURSOR,
                    pos=cursor_pos,
                    reachable=bool(route_checker and dist_cursor <= self._reach_radius_cursor and route_checker(spider_pos, cursor_pos)),
                    distance_px=dist_cursor,
                )
            )

        if True:
            for fly in active_flies:
                dist_fly = self._distance(spider_pos, fly.pos)
                candidates.append(
                    PreyCandidate(
                        prey_id=fly.fly_id,
                        kind=PreyKind.FLY,
                        pos=fly.pos,
                        reachable=bool(route_checker and dist_fly <= self._reach_radius_fly and route_checker(spider_pos, fly.pos)),
                    distance_px=dist_fly,
                        expires_at=fly.expires_at,
                    )
                )

        return candidates

    @staticmethod
    def _distance(a: Vec2, b: Vec2) -> float:
        dx = a[0] - b[0]
        dy = a[1] - b[1]
        return (dx * dx + dy * dy) ** 0.5
