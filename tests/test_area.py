import unittest

from tests.headless import World


class AreaTests(unittest.TestCase):
    def test_margens_salvas_limitam_a_area(self):
        w = World(seed=1)
        app = w.app
        sc = app.QGuiApplication.screens()[0]
        full = sc.geometry()
        app.AREA[sc.name()] = (40, 30, 20, 10)
        try:
            self.assertEqual(app.bounds(), full.adjusted(40, 30, -20, -10))
            app.AREA[sc.name()] = (full.width(), 0, 0, 0)
            self.assertEqual(app.area(sc), full)
        finally:
            app.AREA.clear()

    def test_apoios_e_perfil_usam_a_area_ajustada(self):
        w = World(seed=1)
        app = w.app
        sc = app.QGuiApplication.screens()[0]
        app.AREA[sc.name()] = (40, 30, 20, 10)
        try:
            self.assertEqual(app.RealMotion.screen_at(w.spider.p), app.area(sc))
        finally:
            app.AREA.clear()
