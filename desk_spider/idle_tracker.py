from __future__ import annotations
from dataclasses import dataclass
from typing import Mapping, Optional


@dataclass(frozen=True)
class IdleConfig:
    mouse_idle_threshold_s: float = 10.0
    flies_window_threshold_s: float = 60.0
    sound_wake_threshold: float = 0.55
    sound_debounce_s: float = 0.35
    key_debounce_s: float = 0.05


class GlobalIdleTracker:
    """Combina timestamps de mouse/teclado e eventos de som já processados.

    Não acessa microfone nem instala hooks. A aplicação deve encaminhar eventos
    globais de teclado/som se realmente os possuir; sem isso, só conta mouse.
    """

    def __init__(self, mouse_state: Mapping[str, float], config: IdleConfig = IdleConfig()) -> None:
        self._mouse_state = mouse_state
        self._cfg = config
        self._last_activity_at: Optional[float] = None
        self._last_key_at: Optional[float] = None
        self._sound_above_since: Optional[float] = None
        self._sound_episode_recorded = False
        self._last_now: float = 0.0

    @property
    def system_idle_s(self) -> float:
        if self._last_activity_at is None:
            return 0.0
        return max(0.0, self._last_now - self._last_activity_at)

    def mouse_idle_s(self, now: float) -> float:
        return max(0.0, now - float(self._mouse_state.get("moved", now)))

    def is_mouse_capture_ready(self, now: float) -> bool:
        return self.mouse_idle_s(now) >= self._cfg.mouse_idle_threshold_s

    def is_flies_window_open(self, now: float) -> bool:
        return self.idle_s(now) >= self._cfg.flies_window_threshold_s

    def notify_activity(self, now: float, source: str = "external") -> None:
        self._last_now = now
        self._last_activity_at = now
        if source == "sound":
            self._sound_episode_recorded = True

    def sync_external_activity(self, last_activity_at: float) -> None:
        """Sincroniza o timestamp de um provedor global (ex.: GetLastInputInfo)."""
        if self._last_activity_at is None or last_activity_at > self._last_activity_at:
            self._last_activity_at = last_activity_at

    def notify_key_event(self, now: float) -> None:
        self._last_now = now
        if self._last_key_at is None or now - self._last_key_at >= self._cfg.key_debounce_s:
            self._last_activity_at = now
            self._last_key_at = now

    def idle_s(self, now: float) -> float:
        return self.tick(now, sound_level=0.0)

    def tick(self, now: float, sound_level: float = 0.0) -> float:
        self._last_now = now
        if self._last_activity_at is None:
            self._last_activity_at = now

        mouse_moved_at = float(self._mouse_state.get("moved", self._last_activity_at))
        if mouse_moved_at > self._last_activity_at:
            self._last_activity_at = mouse_moved_at

        level = max(0.0, min(1.0, float(sound_level)))
        if level >= self._cfg.sound_wake_threshold:
            if self._sound_above_since is None:
                self._sound_above_since = now
                self._sound_episode_recorded = False
            elif (not self._sound_episode_recorded
                  and now - self._sound_above_since >= self._cfg.sound_debounce_s):
                self.notify_activity(now, source="sound")
        else:
            self._sound_above_since = None
            self._sound_episode_recorded = False

        return max(0.0, now - self._last_activity_at)
