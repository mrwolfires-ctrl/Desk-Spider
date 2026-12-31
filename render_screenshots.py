"""Gera as imagens do README (docs/*.png) a partir de uma simulação sem janelas.

Uso:  python tools/render_screenshots.py
Precisa de PySide6; leva ~1 min (tece a teia e acompanha uma mariposa até virar casulo).
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tests.headless import World, QPointF                      # noqa: E402
from PySide6.QtCore import Qt                                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter             # noqa: E402

OUT = os.path.join(ROOT, "docs")
os.makedirs(OUT, exist_ok=True)
w = World(seed=1, scale=0.5, moths=True)
a, sp = w.app, w.spider


def compose(with_spider=True):
    img = QImage(a.bounds().width(), a.bounds().height(), QImage.Format_ARGB32)
    img.fill(QColor(30, 34, 44))
    q = QPainter(img)
    for web in sp.webs:
        q.drawPixmap(web.x(), web.y(), web.grab())
    if with_spider:
        q.drawPixmap(sp.x(), sp.y(), sp.grab())
    for m in a.MOTHS:
        q.drawPixmap(m.x(), m.y(), m.grab())
    q.end()
    return img


def save(name, img, center, half=(110, 80), scale=4):
    cx, cy = int(center.x()), int(center.y())
    crop = img.copy(max(0, cx - half[0]), max(0, cy - half[1]), half[0] * 2, half[1] * 2)
    crop.scaled(crop.width() * scale, crop.height() * scale, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(
        os.path.join(OUT, name))
    print("salvo", name)


w.run(400, w.web_ready, wiggle=True)
web = sp.webs[0]
save("teia.png", compose(False), web.position(web.hub_id), (130, 110), 3)
for m in list(a.MOTHS):
    m.done = True
w.run(1, wiggle=True)
a.spawn_moth()
shots = set()


def watch():
    for m in a.MOTHS:
        if m.state == "wrapping" and "enrolando" not in shots and m.progress > .55:
            save("casulo_enrolando.png", compose(), m.p, (70, 50), 6); shots.add("enrolando")
        if m.state == "cocoon" and "casulo" not in shots and w.t - m.state_at > 3:
            save("casulo_pronto.png", compose(), m.p, (70, 50), 6); shots.add("casulo")
        if m.state == "feeding" and "murcho" not in shots and m.eaten > .8:
            save("casulo_murcho.png", compose(), m.p, (70, 50), 6); shots.add("murcho")
    return len(shots) == 3


w.run(240, watch, wiggle=True)
