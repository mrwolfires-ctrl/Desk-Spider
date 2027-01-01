import unittest

from tests.headless import World, QPointF


class DeposicaoTests(unittest.TestCase):
    def setUp(self):
        w = World(seed=1)
        self.assertTrue(w.run(120, until=lambda: bool(w.spider.webs) and w.spider.webs[0].job is not None, wiggle=True))
        self.web = w.spider.webs[0]

        def comprimento(i):
            f = self.web.fibers[i]
            d = self.web.projected_end(f.b, f.a) - self.web.position(f.a)
            return (d.x() ** 2 + d.y() ** 2) ** .5

        self.i = max(range(len(self.web.fibers)), key=comprimento)
        self.f = f = self.web.fibers[self.i]
        self.start = self.web.position(f.a)
        self.end = self.web.projected_end(f.b, f.a)
        self.length = comprimento(self.i)
        self.assertGreater(self.length, 40)
        f.progress, f.broken, f.trimming, f.retired = 0.0, False, False, False

    def ponto(self, px):
        return self.start + (self.end - self.start) * (px / self.length)

    def test_fiandeira_adiante_nao_pula_trecho(self):
        self.assertFalse(self.web.advance_at(self.i, False, self.ponto(35)))
        self.assertEqual(self.f.progress, 0.0)

    def test_recolhimento_e_gradual(self):
        self.f.progress, self.f.trimming, self.f.trim_progress = 1.0, True, 0.0
        self.web.advance_at(self.i, False, self.ponto(5))
        self.assertTrue(0.0 < self.f.trim_progress < 0.5)
