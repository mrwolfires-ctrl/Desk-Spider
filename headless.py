"""Mundo de teste sem janelas reais: relógio e mouse falsos, Qt em modo offscreen."""
import importlib
import math
import os
import random
import sys
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPointF            # noqa: E402
from PySide6.QtWidgets import QApplication    # noqa: E402

APP = QApplication.instance() or QApplication([])


class World:
    """Uma aranha (modo realista) num 'monitor' falso, avançando em passos de 1/30 s simulados."""

    def __init__(self, seed=1, scale=0.5, moths=False):
        random.seed(seed)
        self.app = importlib.reload(importlib.import_module("desk_spider_app"))
        self.t = 1000.0
        self.cursor = QPointF(400, 400)
        a = self.app
        a.time = types.SimpleNamespace(perf_counter=lambda: self.t)
        a.cursor_pos = lambda: QPointF(self.cursor)
        a.set_cursor = lambda p: setattr(self, "cursor", QPointF(int(p.x()), int(p.y())))
        a.mouse_buttons = lambda: {"left": False, "right": False, "middle": False}
        a.CFG["realistic"] = True
        a.M.update(pos=QPointF(self.cursor), moved=self.t, owner=None, armed=True)
        self.spider = a.Spider(scale)
        self.spider.timer.stop()
        a.SPIDERS.append(self.spider)
        self.spider.show()
        self.moths = bool(moths) and a.setup_moths()

    def wiggle(self):
        """Mouse se mexendo de leve: a aranha não considera o cursor parado."""
        self.cursor = QPointF(400 + 30 * math.sin(self.t), 400)
        self.app.M.update(pos=QPointF(self.cursor), moved=self.t)

    def run(self, seconds, until=None, wiggle=False):
        for i in range(int(seconds * 30)):
            self.t += 1 / 30
            self.spider.tick()
            if self.moths:
                self.app.moth_step(self.t, 1 / 30)
            if wiggle:
                self.wiggle()
            if i % 30 == 0:
                APP.processEvents()
            if until is not None and until():
                return True
        return False

    def web_ready(self):
        sp = self.spider
        return bool(sp.webs) and all(w.job is None for w in sp.webs) and sp.real.phase in ("idle", "sleep")
