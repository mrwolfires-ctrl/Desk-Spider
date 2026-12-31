import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from desk_spider import (
    ActionOutcome,
    DecisionSystem,
    FliesManager,
    GlobalIdleTracker,
    IntentKind,
    Memory,
    Motivation,
    OutcomeStatus,
    Perception,
)


class FakeLegacy:
    def __init__(self, pos=(100.0, 100.0)):
        self._pos = pos

    def spider_pos(self):
        return self._pos

    def move_to(self, pos, dt):
        self._pos = pos
        return True

    def observe(self, dt):
        pass

    def stalk_cursor(self, target_id, dt):
        return None

    def hunt_fly(self, target_id, dt):
        return None


class DeskSpiderTests(unittest.TestCase):
    def test_cursor_capture_respects_idle_mouse(self):
        mouse = {"moved": 0.0, "x": 120.0, "y": 120.0}
        tracker = GlobalIdleTracker(mouse)
        perception = Perception(mouse, tracker)

        p_early = perception.sense(now=5.0, spider_pos=(100.0, 100.0))
        self.assertFalse(p_early.mouse_capture_ready)

        p_ready = perception.sense(now=11.0, spider_pos=(100.0, 100.0))
        self.assertTrue(p_ready.mouse_capture_ready)
        self.assertTrue(any(c.kind.value == "cursor" for c in p_ready.prey_candidates))

    def test_flies_window_opens_at_60s_and_disperses(self):
        mouse = {"moved": 0.0, "x": 500.0, "y": 500.0}
        tracker = GlobalIdleTracker(mouse)
        flies = FliesManager(seed=42)
        perception = Perception(mouse, tracker)
        tracker.tick(now=0.0, sound_level=0.0)

        snaps_early = flies.update(now=30.0, dt=1.0, system_idle_s=30.0)
        self.assertEqual(len(snaps_early), 0)

        snaps_open = flies.update(now=65.0, dt=1.0, system_idle_s=65.0)
        self.assertGreater(len(snaps_open), 0)

        p_open = perception.sense(now=65.0, spider_pos=(500.0, 500.0), active_flies=snaps_open)
        self.assertTrue(p_open.flies_window_open)

        # Usuário volta a mover o mouse -> dispersa
        mouse["moved"] = 66.0
        idle_after = tracker.tick(now=66.0, sound_level=0.0)
        self.assertEqual(idle_after, 0.0)
        flies.update(now=66.0, dt=0.1, system_idle_s=idle_after)

    def test_decision_flee_and_memory_update(self):
        mouse = {"moved": 100.0, "x": 105.0, "y": 105.0}
        tracker = GlobalIdleTracker(mouse)
        perception = Perception(mouse, tracker)
        memory = Memory()
        motivation = Motivation()
        decision = DecisionSystem()

        percept = perception.sense(now=100.5, spider_pos=(100.0, 100.0), external_shock=0.95)
        memory.record_percept(percept)
        snap = memory.snapshot(100.5, (100.0, 100.0))
        scores = motivation.evaluate(percept, snap)
        intent = decision.decide(percept, snap, scores)
        self.assertEqual(intent.kind, IntentKind.FLEE_TO)

        outcome = ActionOutcome(
            intent_kind=IntentKind.FLEE_TO,
            status=OutcomeStatus.SUCCESS,
            pos=(300.0, 300.0),
            timestamp=101.0,
        )
        memory.record_outcome(outcome)
        decision.notify_outcome(outcome)


    def test_stationary_frames_do_not_inflate_spatial_visits(self):
        mouse = {"moved": 0.0, "x": 100.0, "y": 100.0}
        tracker = GlobalIdleTracker(mouse)
        perception = Perception(mouse, tracker)
        memory = Memory()
        for t in range(1, 31):
            percept = perception.sense(now=float(t), spider_pos=(100.0, 100.0))
            memory.record_percept(percept)
        snap = memory.snapshot(30.0, (100.0, 100.0))
        self.assertEqual(snap.current_cell_visits, 1)

    def test_sustained_threat_is_one_learning_event(self):
        mouse = {"moved": 0.0, "x": 100.0, "y": 100.0}
        tracker = GlobalIdleTracker(mouse)
        perception = Perception(mouse, tracker)
        memory = Memory()
        for t in range(1, 8):
            percept = perception.sense(
                now=float(t), spider_pos=(100.0, 100.0), external_shock=0.9
            )
            memory.record_percept(percept)
        snap = memory.snapshot(7.0, (100.0, 100.0))
        self.assertAlmostEqual(snap.traits.caution, 0.53, delta=0.005)   # +0.03 menos a habituação no intervalo

    def test_normal_interruption_does_not_teach_fear(self):
        memory = Memory()
        before = memory.snapshot(0.0, (100.0, 100.0)).traits.caution
        memory.record_outcome(ActionOutcome(
            intent_kind=IntentKind.INVESTIGATE,
            status=OutcomeStatus.INTERRUPTED,
            pos=(100.0, 100.0),
            timestamp=1.0,
            reason="user_returned",
            cause="user_activity",
        ))
        after = memory.snapshot(1.0, (100.0, 100.0)).traits.caution
        self.assertEqual(before, after)

    def test_memory_does_not_choose_unreachable_cells(self):
        memory = Memory(valid_position=lambda pos: 0 <= pos[0] <= 300 and 0 <= pos[1] <= 300)
        mouse = {"moved": 0.0, "x": 100.0, "y": 100.0}
        tracker = GlobalIdleTracker(mouse)
        percept = Perception(mouse, tracker).sense(now=1.0, spider_pos=(100.0, 100.0))
        memory.record_percept(percept)
        snap = memory.snapshot(1.0, (100.0, 100.0))
        self.assertIsNotNone(snap.least_visited_cell)
        self.assertTrue(0 <= snap.least_visited_cell[0] <= 300)
        self.assertTrue(0 <= snap.least_visited_cell[1] <= 300)

    def test_web_is_unknown_without_bridge(self):
        mouse = {"moved": 0.0, "x": 100.0, "y": 100.0}
        tracker = GlobalIdleTracker(mouse)
        percept = Perception(mouse, tracker).sense(now=1.0, spider_pos=(100.0, 100.0))
        self.assertIsNone(percept.web.integrity)
        scores = Motivation().evaluate(percept, Memory().snapshot(1.0, (100.0, 100.0)))
        self.assertEqual(scores.scores.get(__import__("desk_spider").Drive.MAINTENANCE), 0.0)

    def test_proximity_alone_does_not_claim_route_reachability(self):
        mouse = {"moved": 0.0, "x": 110.0, "y": 110.0}
        tracker = GlobalIdleTracker(mouse)
        percept = Perception(mouse, tracker).sense(now=11.0, spider_pos=(100.0, 100.0))
        cursor = next(c for c in percept.prey_candidates if c.kind.value == "cursor")
        self.assertFalse(cursor.reachable)
        self.assertLess(cursor.distance_px, 260.0)

    def test_key_and_sound_activity_reset_idle_with_debounce(self):
        mouse = {"moved": 0.0}
        tracker = GlobalIdleTracker(mouse)
        self.assertEqual(tracker.tick(0.0), 0.0)
        tracker.notify_key_event(10.0)
        self.assertEqual(tracker.tick(15.0), 5.0)
        tracker.tick(16.0, sound_level=0.8)
        tracker.tick(16.4, sound_level=0.8)
        self.assertAlmostEqual(tracker.tick(17.0, sound_level=0.8), 0.6, places=2)

    def test_flies_do_not_respawn_immediately_and_are_capped_per_window(self):
        from desk_spider import FliesConfig
        manager = FliesManager(
            config=FliesConfig(max_flies=1, max_per_idle_window=1,
                               spawn_interval_s=5.0, fly_ttl_s=2.0),
            seed=3,
        )
        first = manager.update(now=60.0, dt=0.1, system_idle_s=60.0)
        self.assertEqual(len(first), 1)
        manager.update(now=63.0, dt=0.1, system_idle_s=63.0)
        later = manager.update(now=90.0, dt=0.1, system_idle_s=90.0)
        self.assertEqual(len(later), 0)

    def test_dispersing_flies_remain_visible_in_snapshots(self):
        manager = FliesManager(seed=4)
        manager.update(now=60.0, dt=0.1, system_idle_s=60.0)
        snapshots = manager.update(now=61.0, dt=0.1, system_idle_s=0.0)
        self.assertTrue(any(s.state == "dispersing" for s in snapshots))

    def test_missing_web_bridge_does_not_fake_success(self):
        legacy = FakeLegacy()
        behavior = __import__("desk_spider").BehaviorSystem(legacy, web_actions=None)
        from desk_spider import Intent, Drive
        outcome = behavior.step(0.1, Intent(
            kind=IntentKind.REPAIR_WEB, drive=Drive.MAINTENANCE, ttl_s=2.0
        ), now=1.0)
        self.assertEqual(outcome.status, OutcomeStatus.FAILED)

    def test_stale_threat_memory_does_not_trigger_repeated_flight(self):
        mouse = {"moved": 0.0, "x": 100.0, "y": 100.0}
        tracker = GlobalIdleTracker(mouse)
        perception = Perception(mouse, tracker)
        memory = Memory()
        decision = DecisionSystem()
        motivation = Motivation()
        p1 = perception.sense(now=1.0, spider_pos=(100.0, 100.0), external_shock=0.95)
        memory.record_percept(p1)
        s1 = memory.snapshot(1.0, (100.0, 100.0))
        self.assertEqual(decision.decide(p1, s1, motivation.evaluate(p1, s1)).kind, IntentKind.FLEE_TO)
        p2 = perception.sense(now=30.0, spider_pos=(100.0, 100.0), external_shock=0.0)
        memory.record_percept(p2)
        s2 = memory.snapshot(30.0, (100.0, 100.0))
        intent = decision.decide(p2, s2, motivation.evaluate(p2, s2))
        self.assertNotEqual(intent.kind, IntentKind.FLEE_TO)


    def test_behavior_restarts_timer_when_target_changes(self):
        from desk_spider import BehaviorSystem, Intent
        class PendingLegacy(FakeLegacy):
            def stalk_cursor(self, target_id, dt, target_pos=None):
                return None
        behavior = BehaviorSystem(PendingLegacy())
        first = Intent(IntentKind.STALK_CURSOR, None, target_pos=(120.0, 120.0),
                       target_id="cursor_a", ttl_s=1.0)
        second = Intent(IntentKind.STALK_CURSOR, None, target_pos=(220.0, 220.0),
                        target_id="cursor_b", ttl_s=1.0)
        self.assertIsNone(behavior.step(0.6, first, now=1.0))
        outcome = behavior.step(0.6, second, now=1.6)
        self.assertIsNone(outcome)

    def test_flee_intent_ends_when_current_threat_ends(self):
        mouse = {"moved": 0.0, "x": 100.0, "y": 100.0}
        tracker = GlobalIdleTracker(mouse)
        perception = Perception(mouse, tracker)
        memory = Memory()
        motivation = Motivation()
        decision = DecisionSystem()
        p1 = perception.sense(now=1.0, spider_pos=(100.0, 100.0), external_shock=0.95)
        memory.record_percept(p1)
        s1 = memory.snapshot(1.0, (100.0, 100.0))
        self.assertEqual(decision.decide(p1, s1, motivation.evaluate(p1, s1)).kind, IntentKind.FLEE_TO)
        p2 = perception.sense(now=3.0, spider_pos=(100.0, 100.0), external_shock=0.0)
        memory.record_percept(p2)
        s2 = memory.snapshot(3.0, (100.0, 100.0))
        self.assertNotEqual(decision.decide(p2, s2, motivation.evaluate(p2, s2)).kind, IntentKind.FLEE_TO)


class CognitionRefinementTests(unittest.TestCase):
    """Fadiga, habituação e descanso proporcional ao cansaço (v10)."""

    @staticmethod
    def percept(now, pos, **kw):
        from desk_spider import Percept, WebSignal
        base = dict(now=now, spider_pos=pos, cursor_pos=(0.0, 0.0), cursor_speed=0.0, mouse_idle_s=1.0,
                    mouse_capture_ready=False, system_idle_s=0.0, flies_window_open=False, sound_level=0.0,
                    disturbance_score=0.0, web=WebSignal())
        base.update(kw)
        return Percept(**base)

    def test_walking_tires_and_standing_still_recovers(self):
        mem = Memory()
        for i in range(60):
            mem.record_percept(self.percept(i * 0.5, (i * 100.0, 0.0)))
        tired = mem.snapshot(30.0, (5900.0, 0.0)).fatigue
        self.assertGreater(tired, 0.8)
        for i in range(200):
            mem.record_percept(self.percept(30.0 + i * 0.5, (5900.0, 0.0)))
        self.assertLess(mem.snapshot(130.0, (5900.0, 0.0)).fatigue, tired - 0.5)

    def test_rested_spider_prefers_exploring_and_tired_spider_prefers_resting(self):
        from desk_spider import Drive
        mem, mot = Memory(), Motivation()
        fresh = mot.evaluate(self.percept(0.0, (50.0, 50.0)), mem.snapshot(0.0, (50.0, 50.0)))
        self.assertGreater(fresh.scores[Drive.EXPLORATION], fresh.scores[Drive.REST])
        for i in range(60):
            mem.record_percept(self.percept(i * 0.5, (i * 100.0, 0.0)))
        tired = mot.evaluate(self.percept(30.0, (5900.0, 0.0)), mem.snapshot(30.0, (5900.0, 0.0)))
        self.assertGreater(tired.scores[Drive.REST], tired.scores[Drive.EXPLORATION])

    def test_caution_fades_without_new_threats(self):
        mem = Memory()
        mem.record_percept(self.percept(0.0, (0.0, 0.0), disturbance_score=1.0))
        raised = mem.snapshot(0.0, (0.0, 0.0)).traits.caution
        for i in range(1, 400):
            mem.record_percept(self.percept(i * 5.0, (0.0, 0.0)))
        self.assertLess(mem.snapshot(2000.0, (0.0, 0.0)).traits.caution, raised)

    def test_caution_saturates_softly_under_constant_threats(self):
        mem = Memory()
        for i in range(200):
            mem.record_percept(self.percept(i * 4.0, (0.0, 0.0), disturbance_score=1.0))
            mem.record_percept(self.percept(i * 4.0 + 2.0, (0.0, 0.0)))
        self.assertLess(mem.snapshot(800.0, (0.0, 0.0)).traits.caution, 0.99)


class MothTests(unittest.TestCase):
    """Presas controladas pelo script (mariposas): spawn manual, presas na teia e caça fora da janela."""

    @staticmethod
    def manager(**kw):
        from desk_spider import MothsManager, MothsConfig
        cfg = dict(window_s=60.0, max_flies=2, max_per_idle_window=4, spawn_interval_s=5.0, fly_ttl_s=10.0,
                   disperse_duration_s=1.0, bounds=(0.0, 0.0, 800.0, 600.0), margin_px=20.0)
        cfg.update(kw)
        return MothsManager(MothsConfig(**cfg), seed=7)

    def test_manual_spawn_ignores_idle_window_and_dispersal(self):
        mgr = self.manager()
        fly_id = mgr.spawn_now(0.0)
        snaps = mgr.update(0.1, 0.1, 0.0)            # usuário ativo: sem janela, sem dispersão
        self.assertEqual([s.fly_id for s in snaps], [fly_id])
        snaps = mgr.update(5.0, 4.9, 0.0)
        self.assertEqual([s.fly_id for s in snaps], [fly_id])

    def test_spawn_provider_chooses_position(self):
        mgr = self.manager()
        mgr.spawn_provider = lambda: (100.0, 300.0)
        mgr.spawn_now(0.0)
        self.assertEqual(mgr.update(0.0, 0.0, 0.0)[0].pos, (100.0, 300.0))

    def test_driven_moth_keeps_the_position_given_by_the_script(self):
        mgr = self.manager()
        fly_id = mgr.spawn_now(0.0)
        mgr.set_state(fly_id, (123.0, 234.0))
        for i in range(1, 10):
            snaps = mgr.update(i * 0.1, 0.1, 0.0)
        self.assertEqual(snaps[0].pos, (123.0, 234.0))

    def test_pinned_moth_survives_ttl_and_unpin_restores_expiry(self):
        mgr = self.manager(fly_ttl_s=3.0)
        fly_id = mgr.spawn_now(0.0)
        mgr.pin(fly_id)
        self.assertEqual(len(mgr.update(30.0, 30.0, 0.0)), 1)       # presa na teia não expira
        mgr.unpin(fly_id, ttl_s=2.0, now=30.0)
        self.assertEqual(len(mgr.update(33.0, 3.0, 0.0)), 0)        # solta: volta a expirar

    def test_capture_removes_the_moth(self):
        mgr = self.manager()
        fly_id = mgr.spawn_now(0.0)
        self.assertTrue(mgr.mark_captured(fly_id))
        self.assertEqual(mgr.update(0.2, 0.2, 0.0), [])

    def test_reachable_prey_is_hunted_even_when_the_idle_window_is_closed(self):
        from desk_spider import CognitiveAdvisor, FlySnapshot, IntentKind, WebSignal
        adv = CognitiveAdvisor(mouse_state={"moved": 0.0}, valid_position=lambda p: True,
                               web_signal=lambda: WebSignal(), route_checker=lambda a, b: True)
        adv.observe(now=10.0, spider_pos=(100.0, 100.0), cursor_pos=(500.0, 500.0), cursor_speed=0.0,
                    sound_level=0.0, rest_spot=None,
                    active_flies=[FlySnapshot("fly_1", (160.0, 120.0), 99.0, "pinned")])
        self.assertEqual(adv.choose(10.0, (100.0, 100.0)).kind, IntentKind.HUNT_MOTH)

    def test_unreachable_prey_is_ignored(self):
        from desk_spider import CognitiveAdvisor, FlySnapshot, IntentKind, WebSignal
        adv = CognitiveAdvisor(mouse_state={"moved": 0.0}, valid_position=lambda p: True,
                               web_signal=lambda: WebSignal(), route_checker=lambda a, b: False)
        adv.observe(now=10.0, spider_pos=(100.0, 100.0), cursor_pos=(500.0, 500.0), cursor_speed=0.0,
                    sound_level=0.0, rest_spot=None,
                    active_flies=[FlySnapshot("fly_1", (160.0, 120.0), 99.0, "pinned")])
        self.assertNotEqual(adv.choose(10.0, (100.0, 100.0)).kind, IntentKind.HUNT_MOTH)


if __name__ == "__main__":
    unittest.main()
