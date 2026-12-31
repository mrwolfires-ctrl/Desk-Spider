from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, List, Optional, Tuple
import math
import random

from .contracts import Vec2
from .perception import FlySnapshot


class FlyLifecycleState(str, Enum):
    SPAWNED = "spawned"
    ACTIVE = "active"
    CAPTURED = "captured"
    EXPIRED = "expired"
    DISPERSING = "dispersing"
    DESPAWNED = "despawned"


@dataclass
class FlyEntity:
    fly_id: str
    pos: Vec2
    vel: Vec2
    spawned_at: float
    expires_at: float
    state: FlyLifecycleState = FlyLifecycleState.SPAWNED
    dispersing_until: Optional[float] = None
    driven: bool = False      # o script controla a posição (voo, pouso...)
    pinned: bool = False      # presa na teia: não expira nem se dispersa
    sticky: bool = False      # solta manualmente: ignora a dispersão por atividade do usuário


@dataclass(frozen=True)
class FliesConfig:
    window_s: float = 60.0
    max_flies: int = 3
    max_per_idle_window: int = 3
    spawn_interval_s: float = 5.0
    fly_ttl_s: float = 18.0
    disperse_duration_s: float = 1.2
    bounds: Tuple[float, float, float, float] = (0.0, 0.0, 1280.0, 720.0)
    margin_px: float = 48.0


class FliesManager:  # também exportada como MothsManager
    """Ciclo de moscas em ondas limitadas; atividade dispersa e encerra a janela."""

    def __init__(self, config: FliesConfig = FliesConfig(), seed: Optional[int] = None) -> None:
        self._cfg = config
        self._rng = random.Random(seed)
        self._flies: Dict[str, FlyEntity] = {}
        self._counter = 0
        self._window_started_at: Optional[float] = None
        self._next_spawn_at: Optional[float] = None
        self._spawned_in_window = 0
        # Quem desenha as presas pode escolher onde elas nascem (ex.: bordas da tela).
        self.spawn_provider: Optional[Callable[[], Vec2]] = None

    def update(self, now: float, dt: float, system_idle_s: float) -> List[FlySnapshot]:
        window_open = system_idle_s >= self._cfg.window_s
        if not window_open:
            self._trigger_dispersal(now)
            self._window_started_at = None
            self._next_spawn_at = None
            self._spawned_in_window = 0
        else:
            if self._window_started_at is None:
                self._window_started_at = now
                self._next_spawn_at = now
            active_count = sum(
                1 for f in self._flies.values()
                if f.state in (FlyLifecycleState.SPAWNED, FlyLifecycleState.ACTIVE)
            )
            if (active_count < self._cfg.max_flies
                    and self._spawned_in_window < self._cfg.max_per_idle_window
                    and self._next_spawn_at is not None and now >= self._next_spawn_at):
                self._spawn_fly(now)
                self._spawned_in_window += 1
                self._next_spawn_at = now + self._cfg.spawn_interval_s

        to_remove: List[str] = []
        snapshots: List[FlySnapshot] = []
        for fly_id, fly in list(self._flies.items()):
            if fly.state == FlyLifecycleState.SPAWNED:
                fly.state = FlyLifecycleState.ACTIVE
            if fly.state == FlyLifecycleState.ACTIVE:
                if now >= fly.expires_at and not fly.pinned:
                    fly.state = FlyLifecycleState.EXPIRED
                    to_remove.append(fly_id)
                    continue
                if fly.driven:
                    snapshots.append(FlySnapshot(fly_id, fly.pos, fly.expires_at, "pinned" if fly.pinned else fly.state.value))
                    continue
                nx = fly.pos[0] + fly.vel[0] * max(0.0, dt)
                ny = fly.pos[1] + fly.vel[1] * max(0.0, dt)
                x0, y0, x1, y1 = self._cfg.bounds
                if nx < x0 + self._cfg.margin_px or nx > x1 - self._cfg.margin_px:
                    fly.vel = (-fly.vel[0], fly.vel[1])
                    nx = max(x0 + self._cfg.margin_px, min(x1 - self._cfg.margin_px, nx))
                if ny < y0 + self._cfg.margin_px or ny > y1 - self._cfg.margin_px:
                    fly.vel = (fly.vel[0], -fly.vel[1])
                    ny = max(y0 + self._cfg.margin_px, min(y1 - self._cfg.margin_px, ny))
                fly.pos = (nx, ny)
                snapshots.append(FlySnapshot(fly_id, fly.pos, fly.expires_at, fly.state.value))
            elif fly.state == FlyLifecycleState.DISPERSING:
                fly.pos = (fly.pos[0] + fly.vel[0] * 2.2 * max(0.0, dt),
                           fly.pos[1] - 180.0 * max(0.0, dt))
                if fly.dispersing_until is not None and now >= fly.dispersing_until:
                    fly.state = FlyLifecycleState.DESPAWNED
                    to_remove.append(fly_id)
                else:
                    snapshots.append(FlySnapshot(fly_id, fly.pos, fly.dispersing_until, fly.state.value))

        for fly_id in to_remove:
            self._flies.pop(fly_id, None)
        return snapshots

    def mark_captured(self, fly_id: str) -> bool:
        fly = self._flies.get(fly_id)
        if fly is None or fly.state not in (FlyLifecycleState.SPAWNED, FlyLifecycleState.ACTIVE):
            return False
        fly.state = FlyLifecycleState.CAPTURED
        self._flies.pop(fly_id, None)
        return True

    def set_state(self, fly_id: str, pos: Vec2, vel: Optional[Vec2] = None) -> None:
        fly = self._flies.get(fly_id)
        if fly is not None:
            fly.driven, fly.pos = True, pos
            if vel is not None:
                fly.vel = vel

    def pin(self, fly_id: str) -> None:
        fly = self._flies.get(fly_id)
        if fly is not None:
            fly.pinned = True

    def unpin(self, fly_id: str, ttl_s: float = 12.0, now: float = 0.0) -> None:
        fly = self._flies.get(fly_id)
        if fly is not None:
            fly.pinned = False
            fly.expires_at = max(fly.expires_at, now + ttl_s)

    def release(self, fly_id: str) -> None:
        """Remove sem contar como captura (a presa foi embora)."""
        self._flies.pop(fly_id, None)

    def spawn_now(self, now: float) -> Optional[str]:
        """Solta uma presa agora, mesmo fora da janela de inatividade (menu de teste)."""
        self._spawn_fly(now)
        fly_id = f"fly_{self._counter}"
        self._flies[fly_id].sticky = True
        return fly_id

    def _trigger_dispersal(self, now: float) -> None:
        for fly in self._flies.values():
            if fly.pinned or fly.sticky:
                continue
            if fly.state in (FlyLifecycleState.SPAWNED, FlyLifecycleState.ACTIVE):
                fly.state = FlyLifecycleState.DISPERSING
                fly.dispersing_until = now + self._cfg.disperse_duration_s

    def _spawn_fly(self, now: float) -> None:
        self._counter += 1
        fly_id = f"fly_{self._counter}"
        x0, y0, x1, y1 = self._cfg.bounds
        m = self._cfg.margin_px
        pos = (
            self._rng.uniform(x0 + m, max(x0 + m + 1.0, x1 - m)),
            self._rng.uniform(y0 + m, max(y0 + m + 1.0, y1 - m)),
        )
        if self.spawn_provider is not None:
            pos = self.spawn_provider()
        angle = self._rng.uniform(0.0, math.tau)
        speed = self._rng.uniform(35.0, 95.0)
        vel = (speed * math.cos(angle), speed * math.sin(angle))
        self._flies[fly_id] = FlyEntity(
            fly_id, pos, vel, now, now + self._cfg.fly_ttl_s, FlyLifecycleState.SPAWNED
        )


MothsManager = FliesManager
MothsConfig = FliesConfig
