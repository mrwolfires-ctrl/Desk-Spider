from __future__ import annotations
from typing import Optional, Protocol
import inspect

from .contracts import ActionOutcome, Intent, IntentKind, OutcomeStatus, Vec2


class LegacyBridgeProtocol(Protocol):
    """Ponte para mecânicas existentes (física, locomoção, animações, captura)."""
    def spider_pos(self) -> Vec2: ...
    def move_to(self, pos: Vec2, dt: float) -> bool: ...
    def observe(self, dt: float) -> None: ...
    def stalk_cursor(self, target_id: Optional[str], dt: float,
                     target_pos: Optional[Vec2] = None) -> Optional[bool]: ...
    def hunt_fly(self, target_id: Optional[str], dt: float,
                 target_pos: Optional[Vec2] = None) -> Optional[bool]: ...


class WebActionBridgeProtocol(Protocol):
    """API pública da tecelagem (trabalho do Claude) — sem mutação direta de nós/fios."""
    def request_repair(self, dt: float) -> Optional[bool]: ...
    def request_build(self, dt: float) -> Optional[bool]: ...


class BehaviorSystem:
    """Traduz Intent em comandos para as mecânicas existentes e emite ActionOutcome."""

    def __init__(
        self,
        legacy: LegacyBridgeProtocol,
        web_actions: Optional[WebActionBridgeProtocol] = None,
    ) -> None:
        self._legacy = legacy
        self._web_actions = web_actions
        self._current_intent: Optional[Intent] = None
        self._elapsed_s: float = 0.0

    def step(self, dt: float, intent: Intent, now: float) -> Optional[ActionOutcome]:
        if self._current_intent is None or self._intent_identity(self._current_intent) != self._intent_identity(intent):
            self._current_intent = intent
            self._elapsed_s = 0.0

        self._elapsed_s += max(0.0, dt)
        pos = self._legacy.spider_pos()

        if intent.kind == IntentKind.IDLE_OBSERVE:
            self._legacy.observe(dt)
            if self._elapsed_s >= intent.ttl_s:
                return self._finish(OutcomeStatus.SUCCESS, pos, now, intent)
            return None

        if intent.kind in (IntentKind.FLEE_TO, IntentKind.INVESTIGATE, IntentKind.EXPLORE_CELL, IntentKind.REST_AT):
            target = intent.target_pos or pos
            arrived = self._legacy.move_to(target, dt)
            if arrived:
                return self._finish(OutcomeStatus.SUCCESS, self._legacy.spider_pos(), now, intent)
            if self._elapsed_s >= intent.ttl_s:
                return self._finish(OutcomeStatus.EXPIRED, self._legacy.spider_pos(), now, intent)
            return None

        if intent.kind == IntentKind.STALK_CURSOR:
            result = self._call_target_action("stalk_cursor", intent, dt)
            if result is True:
                return self._finish(OutcomeStatus.SUCCESS, self._legacy.spider_pos(), now, intent)
            if result is False:
                return self._finish(OutcomeStatus.FAILED, self._legacy.spider_pos(), now, intent)
            if self._elapsed_s >= intent.ttl_s:
                return self._finish(OutcomeStatus.EXPIRED, self._legacy.spider_pos(), now, intent)
            return None

        if intent.kind == IntentKind.HUNT_FLY:
            result = self._call_target_action("hunt_fly", intent, dt)
            if result is True:
                return self._finish(OutcomeStatus.SUCCESS, self._legacy.spider_pos(), now, intent)
            if result is False:
                return self._finish(OutcomeStatus.FAILED, self._legacy.spider_pos(), now, intent)
            if self._elapsed_s >= intent.ttl_s:
                return self._finish(OutcomeStatus.EXPIRED, self._legacy.spider_pos(), now, intent)
            return None

        if intent.kind == IntentKind.REPAIR_WEB:
            res = self._web_actions.request_repair(dt) if self._web_actions else False
            if res is True:
                return self._finish(OutcomeStatus.SUCCESS, pos, now, intent)
            if res is False:
                return self._finish(OutcomeStatus.FAILED, pos, now, intent)
            if self._elapsed_s >= intent.ttl_s:
                return self._finish(OutcomeStatus.EXPIRED, pos, now, intent)
            return None

        if intent.kind == IntentKind.BUILD_WEB:
            res = self._web_actions.request_build(dt) if self._web_actions else False
            if res is True:
                return self._finish(OutcomeStatus.SUCCESS, pos, now, intent)
            if res is False:
                return self._finish(OutcomeStatus.FAILED, pos, now, intent)
            if self._elapsed_s >= intent.ttl_s:
                return self._finish(OutcomeStatus.EXPIRED, pos, now, intent)
            return None

        return None

    @staticmethod
    def _intent_identity(intent: Intent):
        return (intent.kind, intent.target_id, intent.target_pos)

    def _call_target_action(self, method_name: str, intent: Intent, dt: float):
        method = getattr(self._legacy, method_name)
        parameters = inspect.signature(method).parameters
        if len(parameters) >= 3:
            return method(intent.target_id, dt, intent.target_pos)
        return method(intent.target_id, dt)

    def interrupt(self, reason: str, now: float, cause: str = "") -> Optional[ActionOutcome]:
        if self._current_intent is None:
            return None
        intent = self._current_intent
        pos = self._legacy.spider_pos()
        self._current_intent = None
        self._elapsed_s = 0.0
        return ActionOutcome(
            intent_kind=intent.kind,
            status=OutcomeStatus.INTERRUPTED,
            pos=pos,
            timestamp=now,
            target_id=intent.target_id,
            reason=reason,
            cause=cause,
        )

    def _finish(
        self,
        status: OutcomeStatus,
        pos: Vec2,
        now: float,
        intent: Intent,
    ) -> ActionOutcome:
        self._current_intent = None
        self._elapsed_s = 0.0
        return ActionOutcome(
            intent_kind=intent.kind,
            status=status,
            pos=pos,
            timestamp=now,
            target_id=intent.target_id,
        )
