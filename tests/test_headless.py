"""Testes de integração sem interface (precisam de PySide6; levam alguns segundos cada)."""
import unittest

try:
    from tests.headless import World, QPointF
except ImportError:                                   # sem PySide6: pula
    World = None


@unittest.skipIf(World is None, "PySide6 não instalado")
class HeadlessTests(unittest.TestCase):
    def test_web_is_built_in_a_corner_at_default_scale(self):
        w = World(seed=1)
        self.assertTrue(w.run(400, w.web_ready), "a teia não terminou de ser tecida (aranha travada?)")
        web = w.spider.webs[0]
        done = sum(1 for f in web.fibers if f.progress >= 1 and not f.broken and not f.retired)
        self.assertGreater(done, 200)
        self.assertEqual(len(web.anchors), 3)

    def test_cursor_stuck_to_the_screen_edges_can_be_captured(self):
        w = World(seed=1)
        self.assertTrue(w.run(400, w.web_ready))
        a = w.app
        for x, y in ((400, 3), (3, 320)):
            w.cursor = QPointF(x, y)
            a.M.update(pos=QPointF(x, y), moved=w.t, armed=True)
            seen = {"owner": False}

            def captured():
                seen["owner"] = seen["owner"] or a.M["owner"] is w.spider
                return seen["owner"] and a.M["owner"] is None and w.spider.real.phase in ("idle", "work")
            self.assertTrue(w.run(150, captured), f"cursor em ({x}, {y}) não foi capturado")
            w.run(20)

    def test_legs_only_land_on_silk_or_edges(self):
        w = World(seed=1)
        in_air = feet = 0

        def probe():
            nonlocal in_air, feet
            sp = w.spider
            if sp.real.phase in ("work", "fall", "rise", "swing", "reinforce", "descend", "climbback"):
                return False
            for leg in sp.legs:
                if leg.manip <= .08 and leg.t is None and leg.lift < .2:
                    feet += 1
                    if sp.real.foot_support(leg.foot, 2.0) is None and sp.foot_contact(leg.foot, 2.0) is None:
                        in_air += 1
            return False
        w.run(160, probe)
        self.assertGreater(feet, 100)
        self.assertEqual(in_air, 0, "há patas apoiadas no ar")

    def test_moth_is_wrapped_eaten_cut_and_falls_off_screen(self):
        w = World(seed=1, moths=True)
        self.assertTrue(w.moths, "assets/moth ou o pacote desk_spider/ não foram carregados")
        self.assertTrue(w.run(400, w.web_ready, wiggle=True))
        a, sp = w.app, w.spider
        for m in list(a.MOTHS):
            m.done = True
        w.run(1, wiggle=True)
        web = sp.webs[0]
        broken_before = sum(1 for f in web.fibers if f.broken and not f.retired and f.kind != "cocoon")
        a.spawn_moth()
        states = []

        def watch():
            for m in a.MOTHS:
                if not states or states[-1] != m.state:
                    states.append(m.state)
            return not a.MOTHS and len(states) > 4
        self.assertTrue(w.run(260, watch, wiggle=True), f"ciclo não terminou: {states}")
        for expected in ("stuck", "wrapping", "cocoon", "feeding", "cutting"):
            self.assertIn(expected, states)
        self.assertEqual(len(web._prey), 0, "sobrou casulo na teia")
        broken_after = sum(1 for f in web.fibers if f.broken and not f.retired and f.kind != "cocoon")
        self.assertEqual(broken_after, broken_before, "os cortes danificaram a própria teia")


if __name__ == "__main__":
    unittest.main()
