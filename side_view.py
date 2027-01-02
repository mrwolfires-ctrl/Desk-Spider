"""Vista de perfil da aranha quando ela anda nas bordas laterais (só o desenho; a física não muda).

Coordenadas em unidades de s: +x é a cabeça, +y vai em direção à superfície."""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QRadialGradient, QTransform

GROUND = 24
TURN_SECONDS = 0.7
ENTER_SECONDS = 0.3
HIPS = ((13, 10), (7, 11), (0, 11), (-6, 10))


def draw_body_side(p, s):
    P = lambda x, y: QPointF(x * s, y * s)
    cap = (Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    def pen(color, width):
        p.setPen(QPen(color, width * s, *cap))
        p.setBrush(Qt.NoBrush)

    def fill(brush):
        p.setPen(Qt.NoPen)
        p.setBrush(brush)

    abdomen = QPainterPath(P(-6, 2))
    abdomen.cubicTo(P(-8, -14), P(-26, -20), P(-37, -14))
    abdomen.cubicTo(P(-48, -8), P(-47, 8), P(-36, 12))
    abdomen.cubicTo(P(-24, 16), P(-8, 13), P(-6, 2))
    g = QRadialGradient(P(-26, -10), 28 * s)
    for stop, rgb in ((0, (112, 90, 70)), (.6, (62, 47, 38)), (1, (24, 18, 15))):
        g.setColorAt(stop, QColor(*rgb))
    for y in (2, 7):
        pen(QColor(65, 48, 37), 2.5)
        p.drawLine(P(-43, y), P(-49, y + 2))
    fill(g)
    p.drawPath(abdomen)
    pen(QColor(176, 150, 118, 95), 2.2)
    p.drawPolyline([P(-11, -8), P(-22, -11), P(-36, -8)])
    pen(QColor(20, 14, 11, 200), 2.4)
    for x, y in ((-15, -13), (-24, -15), (-33, -12)):
        p.drawPolyline([P(x - 3, y), P(x + 2, y + 2), P(x - 2, y + 6)])
    pen(QColor(170, 145, 112, 80), 1.4)
    p.drawPath(abdomen)

    head = QPainterPath(P(-9, 3))
    head.cubicTo(P(-9, -5), P(0, -6), P(6, -10))
    head.cubicTo(P(13, -15), P(23, -12), P(23, -3))
    head.cubicTo(P(23, 7), P(15, 10), P(5, 10))
    head.cubicTo(P(-3, 10), P(-9, 9), P(-9, 3))
    g2 = QRadialGradient(P(10, -6), 22 * s)
    g2.setColorAt(0, QColor(78, 60, 48))
    g2.setColorAt(1, QColor(22, 16, 14))
    fill(g2)
    p.drawPath(head)
    fill(QColor(170, 145, 112, 55))
    p.drawEllipse(P(-2, -1), 5 * s, 4 * s)
    pen(QColor(170, 145, 112, 70), 1.3)
    p.drawPath(head)
    fill(QColor(26, 18, 15))
    p.drawEllipse(P(22, 5), 3.4 * s, 4.5 * s)
    for x, y, r in ((20.5, -5, 4.8), (14, -9.5, 2.7), (7, -8, 3.0), (11.5, -6, 1.1)):
        fill(QColor(70, 46, 28))
        p.drawEllipse(P(x, y), r * s, r * s)
        fill(QColor(5, 5, 8))
        p.drawEllipse(P(x + r * .1, y), r * .78 * s, r * .78 * s)
        fill(QColor(255, 255, 255, 120))
        p.drawEllipse(P(x - r * .2, y - r * .35), r * .2 * s, r * .2 * s)


def draw_pedipalp(p, s):
    P = lambda x, y: QPointF(x * s, y * s)
    p.setPen(QPen(QColor(150, 124, 96), 2.8 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(P(19, 7), P(28, 9))
    p.drawLine(P(28, 9), P(31, 15))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(196, 176, 146))
    p.drawEllipse(P(31, 15), 1.9 * s, 1.9 * s)


def side_edge(sp, screen):
    if sp.state in ("weave", "haul", "haul_go"):
        return None
    if not getattr(sp, "side_edge", None) and abs(math.cos(sp.h)) > .6:
        return None
    margin = sp._body_margin()
    slack = (16 if getattr(sp, "side_edge", None) else 6) * sp.s
    for sign, gap in ((-1, sp.p.x() - screen.left()), (1, screen.right() - sp.p.x())):
        if gap <= margin + slack:
            return sign
    return None


def turn_scale(sp):
    turn = getattr(sp, "side_turn", -1.0)
    return math.copysign(max(.25, abs(math.sin(turn * math.pi / 2))),
                         turn or getattr(sp, "side_goal", -1.0))


def update(sp, screen, dt):
    before = getattr(sp, "side_edge", None)
    sp.side_edge = side_edge(sp, screen)
    if not sp.side_edge:
        sp.side_mix = 0.0
        return
    if not before:
        sp.side_turn = sp.side_goal = 1.0 if math.sin(sp.h) > 0 else -1.0
        sp.side_mix = 0.0
    sp.side_mix = min(1.0, sp.side_mix + dt / ENTER_SECONDS)
    step_turn(sp, dt)


def step_turn(sp, dt):
    vertical = math.sin(sp.h)
    if abs(vertical) > .3:
        sp.side_goal = 1.0 if vertical > 0 else -1.0
    goal = getattr(sp, "side_goal", -1.0)
    now = getattr(sp, "side_turn", goal)
    step = 2.0 * dt / TURN_SECONDS
    sp.side_turn = now + max(-step, min(step, goal - now))
    return turn_scale(sp)


def side_joints(sp, femur, tibia, lengths, facing, edge_x=None, sign=1):
    s = sp.s
    out = []
    for leg in sp.legs:
        if leg.lost:
            continue
        far = leg.side < 0
        hx, hy = HIPS[leg.k]
        hip = QPointF((hx - 4 * far) * facing * s, (hy - 7 * far) * s)
        l1, l2 = femur * lengths[leg.k] * s, tibia * lengths[leg.k] * s
        gap = 0.0
        if edge_x is not None:
            gap = max(0.0, (edge_x - leg.foot.x()) * sign - 3 * s)
        fy = max(0.0, (GROUND - 12 * leg.lift) * s - gap)
        along = leg.foot.y() - sp.p.y()
        reach = math.sqrt(max(0.0, (l1 + l2 - 1) ** 2 - (fy - hip.y()) ** 2))
        foot = QPointF(min(max(along, hip.x() - reach), hip.x() + reach), fy)
        d = foot - hip
        length = max(math.hypot(d.x(), d.y()), abs(l1 - l2) + 1)
        a = (l1 * l1 - l2 * l2 + length * length) / (2 * length)
        h = math.sqrt(max(0.0, l1 * l1 - a * a))
        u = d / length
        n = QPointF(u.y(), -u.x())
        if n.y() > 0:
            n = -n
        out.append((leg, (hip, hip + u * a + n * h, foot)))
    return out


def draw_side(sp, p, off, screen, sign, femur, tibia, lengths):
    s = sp.s
    edge_x = screen.right() if sign > 0 else screen.left()
    edge = edge_x - off.x()
    facing = turn_scale(sp)
    p.save()
    mix = getattr(sp, "side_mix", 1.0)
    x = sp.p.x() - off.x()
    x += (edge - sign * GROUND * s - x) * mix
    p.setTransform(QTransform(0, 1, sign, 0, x, sp.p.y() - off.y()), True)
    joints = side_joints(sp, femur, tibia, lengths, facing, edge_x, sign)
    sp.draw_legs(p, [j for j in joints if j[0].side < 0], QPointF(0, 0), QColor(36, 27, 22))
    p.save()
    p.scale(facing, 1)
    draw_body_side(p, s)
    p.restore()
    sp.draw_legs(p, [j for j in joints if j[0].side > 0], QPointF(0, 0))
    p.scale(facing, 1)
    draw_pedipalp(p, s)
    p.restore()
