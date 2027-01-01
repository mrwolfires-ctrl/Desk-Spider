import math
import unittest

from PySide6.QtCore import QRect
from tests.headless import World, QPointF
import side_view

TELA = QRect(0, 0, 800, 800)


class PerfilTests(unittest.TestCase):
    def setUp(self):
        self.w = World(seed=1)
        self.sp = self.w.spider
        self.sp.state, self.sp.h = "idle", -math.pi / 2

    def test_entra_e_sai_com_folga(self):
        sp = self.sp
        margin = sp._body_margin()
        sp.p = QPointF(TELA.right() - margin - 10 * sp.s, 400)
        sp.side_edge = None
        self.assertIsNone(side_view.side_edge(sp, TELA))
        sp.side_edge = 1
        self.assertEqual(side_view.side_edge(sp, TELA), 1)
        sp.state = "weave"
        self.assertIsNone(side_view.side_edge(sp, TELA))

    def test_pata_perdida_nao_e_desenhada_e_comprimento_respeitado(self):
        sp, app = self.sp, self.w.app
        sp.legs[0].lost = True
        joints = side_view.side_joints(sp, app.FEMUR, app.TIBIA, app.LEN, -1.0)
        self.assertEqual(len(joints), 7)
        for leg, (hip, knee, _) in joints:
            delta = knee - hip
            self.assertAlmostEqual(math.hypot(delta.x(), delta.y()),
                                   app.FEMUR * app.LEN[leg.k] * sp.s, delta=.5)

    def test_meia_volta_e_gradual(self):
        sp = self.sp
        sp.side_turn = sp.side_goal = -1.0
        sp.h = math.pi / 2
        values = []
        for _ in range(60):
            side_view.step_turn(sp, 1 / 60)
            values.append(sp.side_turn)
        self.assertEqual(values[-1], 1.0)
        self.assertTrue(all(0 <= b - a < .1 for a, b in zip(values, values[1:])))

    def test_estado_muda_no_tick_e_entrada_desliza(self):
        sp = self.sp
        sp.p = QPointF(TELA.right() - sp._body_margin(), 400)
        sp.side_edge = None
        side_view.update(sp, TELA, .05)
        self.assertEqual(sp.side_edge, 1)
        self.assertTrue(0 < sp.side_mix < 1)
        for _ in range(20):
            side_view.update(sp, TELA, .05)
        self.assertEqual(sp.side_mix, 1.0)
