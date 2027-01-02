#!/usr/bin/env python3
"""Desk Spider — aranha animada para a área de trabalho.

Requisito: pip install PySide6
Uso: python desk_spider_app.py [quantidade] [tamanho de 0.3 a 1.5]
Botão direito na aranha ou no ícone da bandeja abre o menu.
Segure o botão do meio e arraste para cortar fios, inclusive durante a tecelagem.
O botão de corte pode ser alterado nas configurações. Arraste um fio com
o botão esquerdo para tensioná-lo. O modo de edição captura os cliques na
área retangular da teia e pode ser ativado pelo menu da bandeja.
Fora do Windows, ative o modo de edição para receber os botões sobre a teia.
O modo realista é opcional em Configurações. A aranha usa as bordas e os
fios como apoio, explora com seda temporária e reforça os fios antes de
transportar o cursor. O botão de corte também corta os fios exploratórios.

A aparência lembra uma aranha-saltadora. A teia orbicular é inspirada
em aranhas tecedeiras. Saltadoras em geral não constroem teias de captura.
Construção: https://pmc.ncbi.nlm.nih.gov/articles/PMC8612999/
Saltadoras: https://ask.ifas.ufl.edu/publication/IN309
Geometria e reparos de teias orbiculares:
https://britishspiders.org.uk/orb-webs
https://www.sciencedirect.com/science/article/pii/S0003347215000780
Exploração e pontes de seda: https://pmc.ncbi.nlm.nih.gov/articles/PMC3202572/
Fios de segurança: https://australian.museum/learn/animals/spiders/silk-the-spiders-success-story/

Mariposas (presas): aparecem com você ausente; o menu tem "Soltar uma mariposa". Presas na teia são
envolvidas em casulo de fios reais, comidas (casulo murcho) e o casulo é cortado e cai da tela.
A camada cognitiva (pasta desk_spider/) e os sprites (assets/moth/) são opcionais.
"""
import math
import side_view

"""
[NOTA DE REVISÃO v4 - MARGEM CORPORAL E TRANSPORTE DO CURSOR]
Diagnóstico:
- Limites anteriores usavam margem fixa de 8 px, insuficiente para o corpo da
  aranha (abdômen até ~47*s para trás, garra até ~30*s à frente e patas).
- Em escalas maiores ou junto às bordas, o corpo saía da tela e prejudicava
  a consistência do transporte do cursor.

Modificações aplicadas e motivo:
- RealMotion._body_margin() e Spider._body_margin(): margem dinâmica
  max(18.0, 48.0 * s) para acompanhar a escala real do corpo.
- RealMotion.center(), move_fall() e move_swing(): clamps de borda passam a
  usar _body_margin() em vez de 8 px.
- Spider.walk_point() e Spider.move_body_normal(): walk_point deixou de ser
  @staticmethod para respeitar _body_margin() também no modo normal.
- Spider.pull_cursor(): alvo (grip_point) e cursor final (tether_pos/next_cursor)
  são limitados à área útil com margem de 4 px.

Resultado esperado:
- Corpo e abdômen ficam contidos na área visível com recuo natural nas bordas.
- Quedas, balanços e pousos não encaixam o centro fora da tela.
- Transporte do cursor até a teia/âncora fica mais estável em diferentes escalas.

[NOTA DE REVISÃO v5 - FISICA REALISTA DA TECELAGEM E DRAGLINE CONTÍNUO]
Melhorias aplicadas:
1. Seda em catenária (folga + gravidade) durante a tecelagem:
   - Em Web.paintEvent(), fios em andamento (0 < progress < 1) passam a ser
     desenhados como curva quadrática (quadTo) com barriga proporcional ao
     comprimento livre e à gravidade até o instante da fixação.
2. Reação física ao fixar cada novo fio:
   - Em Web.advance(), ao completar um fio, goal_length começa ligeiramente
     menor que actual (0.94 para raios/moldura, 0.96 para captura) e o nó b
     recebe um micro-impulso na direção do fio, criando tensão orgânica.
3. Biomecânica de fixação com o 4º par de patas:
   - Em Spider.think_normal() e Spider.step_legs(), ao concluir um fio de
     captura ou raio, há uma micro-pausa (0.14s-0.24s) e uma pata traseira
     (leg.k == 3) recua rapidamente até a fiandeira/nó recém-criado.
4. Distinção visual e física entre seda seca e seda de captura:
   - Web.AXIAL["capture"] ajustado para maior elasticidade (48000).
   - Web.paintEvent() desenha micro-gotículas translúcidas espaçadas ao longo
     dos fios de captura concluídos.
5. Dragline (fio de segurança) contínuo e sujeito a ruptura por estiramento:
   - RealMotion mantém self.dragline (um Probe leve ligado ao último apoio
     válido) enquanto a aranha está no modo realista (fora de queda livre/drag).
   - O fio é atualizado continuamente para a fiandeira da aranha, suporta
     limites de estiramento e se parte automaticamente se muito esticado
     (com base em max_dragline_stretch), respeitando o comportamento padrão.

[NOTA DE REVISÃO v6 - REFINAMENTO BIOLOGICO DA TECELAGEM E DRAGLINE ACOPLADO]
Melhorias aplicadas sobre as ressalvas da v5:
1. Remoção da espiral auxiliar por setor, apenas após concluir a captura:
   - Em Web.current(), o estado "trim" continua sendo ativado somente quando
     len(self.capture_nodes) >= len(self.capture_options).
   - Em Web.next_trim(), os fios auxiliares pendentes são priorizados por setor
     (ângulo radial em relação ao hub, percorrendo de fora para dentro e de forma
     contígua por proximidade da aranha).
2. Acoplamento do dragline com os nós de borda da teia:
   - Em RealMotion._sync_dragline(), ao escolher a âncora ou sincronizar o
     dragline, o sistema verifica se o ponto está ligado a um nó/fio de teia
     (ou borda) e aplica um leve micro-impulso de tensão (dragline_pull) no nó
     de borda/apoio quando o fio estica além de 85% da folga, acoplando
     fisicamente o fio de segurança à malha elástica.
3. Escolha biomecânica da pata traseira mais próxima do lado ativo:
   - Em Spider.step_legs(), o gesto de rear_fix_until deixa de fixar self.legs[3]
     e passa a selecionar a pata traseira (k == 3) do lado mais próximo da
     fiandeira/fio ativo (self.hand_target ou self.target).
"""
import random
import sys
import time
import argparse
import heapq
import json
from pathlib import Path

from dataclasses import dataclass

from PySide6.QtCore import Qt, QPoint, QPointF, QRect, QRectF, QTimer, QSettings
from PySide6.QtGui import (QPainter, QPainterPath, QColor, QPen, QCursor, QGuiApplication, QIcon,
                           QPixmap, QRadialGradient, QLinearGradient, QBrush, QPolygonF)
from PySide6.QtWidgets import (QPushButton, QHBoxLayout, QApplication, QWidget, QMenu, QSystemTrayIcon,
                               QDialog, QFormLayout, QDialogButtonBox, QDoubleSpinBox,
                               QCheckBox, QVBoxLayout, QLabel, QComboBox, QToolTip)

ESCALA = 0.5            # tamanho: 0.3 = minúscula, 1.0 = grandona
IDLE_MOUSE = 10.0       # segundos de mouse parado até ela puxar o cursor
THREAD_V = 100          # velocidade de soltar fio (px/s)
DEFAULT_GRAVITY = 500.0
PENDULUM_PUMP = 0.9      # força do "impulso" da aranha ao balançar
ANCHOR_STRAIN = 0.05      # extensão que faz a aranha dobrar (reforçar) um fio de âncora
WATCHDOG_S = 6.0        # segundos sem progresso até o antitravamento agir
try:                                   # camada cognitiva (pasta desk_spider/ ao lado deste arquivo)
    from desk_spider import (CognitiveAdvisor, IntentKind, OutcomeStatus, ActionOutcome, WebSignal,
                             FlySnapshot, MothsManager, MothsConfig)
    COGNITION_AVAILABLE = True
except ImportError:                    # sem o pacote, mantém o sorteio antigo de comportamentos
    COGNITION_AVAILABLE = False
SIZE = 200
SPIDERS = []
WEBS = []
UI_OPEN = 0
EDIT_MODE = False
CFG = {"haul": True, "scale": ESCALA, "web_scale": 1.0, "idle_seconds": IDLE_MOUSE,
       "thread_speed": THREAD_V, "web_reaction": True, "gravity": DEFAULT_GRAVITY,
       "cut_button": "middle", "cocoon": True, "realistic": False}
M = {"pos": QPointF(), "moved": 0.0, "owner": None, "armed": True}
SPEED = {"hunt": 190, "wander": 110, "curious": 140, "flee": 330, "home": 220, "rest_go": 105,
         "weave": 90, "haul_go": 230,
         "haul": 140, "inspect": 105, "cocoon": 90}
FREE = ("idle", "wander", "curious", "sleep")

# Anatomia: 4 pares de pernas saindo do cefalotórax (x = frente, y = lado).
# Par 1 aponta pra frente, par 4 pra trás; os joelhos sempre dobram pra fora.
HIPS = ((14, 9), (8, 11), (2, 11), (-4, 9))     # onde a perna nasce
ANG = (20, 60, 105, 150)                        # direção do pé a partir do quadril
DIST = (44, 46, 48, 52)                         # alcance do pé em repouso
LEN = (0.95, 0.9, 0.95, 1.08)                   # comprimento relativo de cada par
HEIGHT_PROJECTION = 0.9
FEMUR, TIBIA = 31, 42


def system_idle_seconds():
    """Inatividade global do Windows (mouse + teclado); em outros sistemas, None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
        user32.GetLastInputInfo.restype = ctypes.c_bool
        kernel32.GetTickCount.restype = ctypes.c_uint
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        elapsed_ms = (int(kernel32.GetTickCount()) - int(info.dwTime)) & 0xFFFFFFFF
        return max(0.0, elapsed_ms / 1000.0)
    except (AttributeError, OSError, ValueError):
        return None


def wrap(a):
    return (a + math.pi) % math.tau - math.pi


def dist(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def lerp(a, b, t):
    return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)


def along(a, d, n):
    return QPointF(a.x() + d.x() * n, a.y() + d.y() * n)


def rot(x, y, h):
    c, s = math.cos(h), math.sin(h)
    return QPointF(x * c - y * s, x * s + y * c)


AREA = {}
AREA_MIN = 300


def area(sc):
    r = QRect(sc.geometry())
    left, top, right, bottom = AREA.get(sc.name(), (0, 0, 0, 0))
    a = r.adjusted(left, top, -right, -bottom)
    ok = a.width() >= min(AREA_MIN, r.width()) and a.height() >= min(AREA_MIN, r.height())
    return a if ok else r


def bounds():
    r = None
    for sc in QGuiApplication.screens():
        r = area(sc) if r is None else r.united(area(sc))
    return r


def cursor_pos():
    return QPointF(QCursor.pos())


def set_cursor(pt):
    QCursor.setPos(int(pt.x()), int(pt.y()))


def track_mouse(now, cur):
    if dist(cur, M["pos"]) > 2:
        M["pos"], M["moved"] = QPointF(cur), now
        M["armed"] = True


_button_state = None
if sys.platform == "win32":
    try:
        import ctypes
        _button_state = ctypes.WinDLL("user32").GetAsyncKeyState
        _button_state.argtypes = [ctypes.c_int]
        _button_state.restype = ctypes.c_short
    except (AttributeError, OSError):
        _button_state = None


def mouse_buttons():
    """Lê somente os três botões do mouse para o corte e a tração."""
    if _button_state is not None:
        return {name: bool(_button_state(code) & 0x8000)
                for name, code in (("left", 1), ("right", 2), ("middle", 4))}
    buttons = QApplication.mouseButtons()
    return {"left": bool(buttons & Qt.LeftButton), "right": bool(buttons & Qt.RightButton),
            "middle": bool(buttons & Qt.MiddleButton)}


def nearest_on_segment(p, a, b):
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 < 1e-9 else max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / length2))
    return QPointF(a.x() + t * dx, a.y() + t * dy)


@dataclass
class SilkNode:
    rest_x: float
    rest_y: float
    x: float
    y: float
    fixed: bool = False
    active: bool = False
    vx: float = 0.0
    vy: float = 0.0
    ax: float = 0.0
    ay: float = 0.0
    supported: bool = False
    inv_mass: float = 20.0
    base_inv_mass: float = 20.0


@dataclass
class Fiber:
    a: int
    b: int
    kind: str
    length: float
    progress: float = 0.0
    reverse: bool = False
    broken: bool = False
    pause: bool = False
    stage: int = 0
    bond: float = 0.0
    pull: float = 1.0
    design_length: float = 0.0
    goal_length: float = 0.0
    bond_seconds: float = 1.4
    opacity: float = 1.0
    temporary: bool = False
    retired: bool = False
    replaces: int | None = None
    return_completed: bool = False
    keep_source: bool = False
    trimming: bool = False
    trim_progress: float = 0.0
    doubled: bool = False
    prey: int = 0                  # id do casulo de presa a que o fio pertence (0 = nenhum)
    strut: bool = False            # escora do corpo do casulo: mantém a forma (a presa dentro)


@dataclass
class LooseFiber:
    parent: int
    base: int
    tip: SilkNode
    length: float


@dataclass
class Cocoon:
    center: QPointF
    pin: int
    nodes: list
    fibers: list
    anchors: tuple = ()
    dissolve_at: float | None = None


@dataclass
class PreyWrap:
    """Casulo de presa feito de fios reais de captura, preso à teia por laços."""
    id: int
    center: QPointF
    angle: float
    nodes: list
    ring: list
    fibers: list
    ties: list
    steps: list
    total: int = 0
    slot: float = 0.0          # quantos fios já foram lançados (fracionário)
    cover: float = 0.0         # 0..1: quanta seda já cobre a presa
    shrink: float = 0.0        # 0..1: casulo murcho (presa consumida)
    node_mass: float = 0.0
    cut: int = 0               # laços já cortados pela aranha
    state: str = "wrapping"    # wrapping | hanging | falling


def wrap_angle(a):
    return (a + math.pi) % math.tau - math.pi


def segment_distance(ax, ay, bx, by, cx, cy, dx, dy):
    """Distância entre segmentos e posição no primeiro segmento."""
    ux, uy, vx, vy = bx - ax, by - ay, dx - cx, dy - cy
    cross = ux * vy - uy * vx
    if abs(cross) > 1e-9:
        t = ((cx - ax) * vy - (cy - ay) * vx) / cross
        s = ((cx - ax) * uy - (cy - ay) * ux) / cross
        if 0 <= t <= 1 and 0 <= s <= 1:
            return 0.0, t

    def project(px, py, x, y, ux, uy):
        d = ux * ux + uy * uy
        return 0.0 if d < 1e-9 else bounded(((px - x) * ux + (py - y) * uy) / d, 0, 1)

    candidates = []
    for px, py in ((cx, cy), (dx, dy)):
        t = project(px, py, ax, ay, ux, uy)
        candidates.append((math.hypot(ax + t * ux - px, ay + t * uy - py), t))
    for t, px, py in ((0.0, ax, ay), (1.0, bx, by)):
        s = project(px, py, cx, cy, vx, vy)
        candidates.append((math.hypot(cx + s * vx - px, cy + s * vy - py), t))
    return min(candidates)


class Web(QWidget):
    """Rede de nós e fios elásticos, presa às bordas da área útil do monitor."""
    N, AUX_TURNS, CAPTURE_TURNS = 16, 2, 6
    SOLVER_ITERATIONS = 6
    DAMPING = 5.0          # amortecimento da seda no ar (1/s): maior = movimento mais suave
    SPEED_LIMIT = 260      # velocidade máxima dos nós apoiados (px/s)
    AXIAL = {"anchor": 195000, "frame": 172500, "radius": 150000,
             "support": 105000, "capture": 48000, "hub": 150000, "cocoon": 45000}
    DENSITY = {"anchor": 1.25, "frame": 1.2, "radius": 1.0,
               "support": .55, "capture": .18, "hub": 1.0, "cocoon": .25}
    PRESTRAIN = {"anchor": 1.0, "frame": 1.1, "radius": .9,
                 "support": .6, "capture": .25, "hub": .8, "cocoon": .08}

    def __init__(self, geo, corner, origin, spider_scale=ESCALA):
        super().__init__()
        self.corner, self.origin = corner, QPointF(origin)
        self.spider_scale = spider_scale
        self.screen_rect = QRect(geo)
        self.key = (geo.x(), geo.y(), corner)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                            Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        sx = 1 if corner in (0, 2) else -1
        sy = 1 if corner in (0, 1) else -1
        cx = geo.left() if sx > 0 else geo.right()
        cy = geo.top() if sy > 0 else geo.bottom()
        # O tamanho depende da aranha e da preferência, nunca da distância
        # percorrida até o canto. A moldura fica dentro de um triângulo.
        scale = bounded(spider_scale / ESCALA, .6, 3.0) * CFG["web_scale"]
        width = min(geo.width(), max(72, round(240 * scale)))
        height = min(geo.height(), max(55, round(170 * scale)))
        left = geo.left() if sx > 0 else geo.right() - width + 1
        top = geo.top() if sy > 0 else geo.bottom() - height + 1
        self.base_rect = QRect(left, top, width, height)
        self.setGeometry(self.base_rect)
        self.nodes, self.fibers, self.plan, self.loose = [], [], [], []
        self._cocoons = {}
        self._junctions = {}
        self._free_cocoon_nodes, self._free_cocoon_fibers = [], []
        self._prey, self._prey_counter = {}, 0
        w, h = width - 1, height - 1
        perimeter = w + h + math.hypot(w, h)
        self.N = int(bounded(round(perimeter / 44), 8, 32))
        self.CAPTURE_TURNS = int(bounded(round(min(w, h) / 34), 2, 14))
        hx, hy = .27 * w, .27 * h
        seed_radius = max(2.0, min(12.0, min(w, h) * .045))

        def point(x, y):
            return cx + sx * x, cy + sy * y

        def node(x, y, fixed=False):
            i = len(self.nodes)
            x, y = point(x, y)
            self.nodes.append(SilkNode(x, y, x, y, fixed=fixed, active=fixed))
            return i

        def add(a, b, kind, stage, pause=False):
            na, nb = self.nodes[a], self.nodes[b]
            length = math.hypot(nb.rest_x - na.rest_x, nb.rest_y - na.rest_y)
            if length < 0.1:
                return None
            pull = 1.0
            if kind == "anchor":
                fixed, free = (na, nb) if na.fixed else (nb, na)
                vertical = (free.rest_y - fixed.rest_y) / length
                pull = bounded(1.25 + 1.8 * vertical, .20, 3.2)
            i = len(self.fibers)
            self.fibers.append(Fiber(a, b, kind, length, pause=pause, stage=stage,
                                     pull=pull, design_length=length))
            self.plan.append((i, False))
            return i

        # Os três vértices tocam as duas bordas que formam este canto.
        # A diagonal e os cruzamentos internos são nós móveis da própria teia.
        corners = [(0, 0), (w, 0), (0, h)]
        first_div = max(2, round(self.N * w / perimeter))
        diagonal_div = max(2, round(self.N * math.hypot(w, h) / perimeter))
        if self.N - first_div - diagonal_div < 2:
            diagonal_div = self.N - first_div - 2
        divisions = (first_div, diagonal_div, self.N - first_div - diagonal_div)
        rng = random.Random(random.random())       # cada teia é única
        spiral_phase = rng.uniform(0, math.tau)
        positions = []
        for i, divisions_on_edge in enumerate(divisions):
            ax, ay = corners[i]
            bx, by = corners[(i + 1) % 3]
            for j in range(divisions_on_edge):
                t = j / divisions_on_edge
                if j:                                  # raios nunca são perfeitamente regulares
                    t += rng.uniform(-.2, .2) / divisions_on_edge
                positions.append((ax + (bx - ax) * t, ay + (by - ay) * t))
        anchor_slots = (0, divisions[0], divisions[0] + divisions[1])
        outer = [node(x, y, i in anchor_slots) for i, (x, y) in enumerate(positions)]
        self.hub_id = node(hx, hy)
        self.anchors = [outer[i] for i in anchor_slots]
        ordered = sorted(anchor_slots, key=lambda i: math.hypot(
            self.nodes[outer[i]].x - origin.x(), self.nodes[outer[i]].y - origin.y()))
        ranks = {slot: rank for rank, slot in enumerate(ordered)}
        frame_edges = []
        for i in range(self.N):
            j = (i + 1) % self.N
            anchor_slot = i if i in ranks else j if j in ranks else None
            if anchor_slot is None:
                edge = add(outer[i], outer[j], "frame", 8)
            else:
                other = j if anchor_slot == i else i
                edge = add(outer[anchor_slot], outer[other], "anchor", ranks[anchor_slot] * 2, True)
            frame_edges.append((edge, self.fibers[edge].a != outer[i]))
        self._line_lookup = {}
        start = 0
        for count_on_side in divisions:
            run = frame_edges[start:start + count_on_side]
            for pos, (edge, _rev) in enumerate(run):
                self._line_lookup[edge] = (run, pos, None)
            start += count_on_side

        # A espiral ocupa uma área oval dentro da moldura poligonal.
        tier_count = int(bounded(round(min(w, h) / 45), 2, 8))
        tiers = tuple(i / tier_count for i in range(tier_count + 1))
        count = self.N * self.CAPTURE_TURNS
        extent = []
        for x, y in positions:
            dx, dy = x - hx, y - hy
            length = math.hypot(dx, dy)
            ux, uy = dx / length, dy / length
            ry = (.27 if sy * dy < 0 else .35) * h
            oval = 1 / math.sqrt((ux / (.32*w))**2 + (uy / ry)**2)
            start = min(.08 * length, seed_radius)
            extent.append(round(bounded((oval - start) / (length - start), .50, .95), 6))
        slots = []
        fractions = [set(tiers) | {extent[i]} for i in range(self.N)]
        for j in range(count + 1):
            spoke = j % self.N
            wave = .035 * math.sin(math.tau * 2.3 * j / count + spiral_phase) * min(1.0, j / self.N)
            nominal = extent[spoke] * (1.0 - j / count) * (1.0 + wave)
            values = {round(bounded(nominal + offset, 0, 1), 6)
                      for offset in (-.20 / self.CAPTURE_TURNS, 0, .20 / self.CAPTURE_TURNS)}
            if j in (0, count):
                values = {round(nominal, 6)}
            fractions[spoke].update(values)
            slots.append((spoke, nominal, sorted(values)))
        radial, seed = [], []
        for i, (x, y) in enumerate(positions):
            dx, dy = x - hx, y - hy
            length = math.hypot(dx, dy)
            t0 = min(.08, seed_radius / max(1, length))
            seed.append(node(hx + dx*t0, hy + dy*t0))
            mapping = {0.0: seed[i], 1.0: outer[i]}
            # Opções muito próximas usam o mesmo nó para evitar fios minúsculos.
            kept = set(tiers)
            span = length * (1 - t0)
            preferred = [nominal for spoke, nominal, _ in slots if spoke == i]
            for f in preferred + sorted(fractions[i] - kept):
                if min(abs(f - k) * span for k in kept) >= 7:
                    kept.add(f)
            for f in sorted(kept - {0.0, 1.0}):
                t = t0 + (1 - t0) * f
                mapping[f] = node(hx + dx*t, hy + dy*t)
            for f in fractions[i] - kept:
                mapping[f] = mapping[min(kept, key=lambda k: abs(f - k))]
            radial.append(mapping)
            run = [(add(self.hub_id, seed[i], "radius", 10), False)]
            values = sorted(kept)
            for a, b in zip(values, values[1:]):
                run.append((add(mapping[a], mapping[b], "radius", 10), False))
            for pos, (edge, _rev) in enumerate(run):
                self._line_lookup[edge] = (run, pos, i)
        for i in range(self.N):
            add(seed[i], seed[(i + 1) % self.N], "support", 13)
        self._auxiliary = set()
        for level, f in enumerate(tiers[1:-1], 1):
            for i in range(self.N):
                if i % 3 == int(f * 10) % 3:
                    edge = add(radial[i][f], radial[(i + 1) % self.N][f], "support", 13 + level)
                    if edge is not None:
                        self._auxiliary.add(edge)

        hub_y = self.nodes[self.hub_id].y
        self._base_pretension = .02 + .05 * bounded(
            (hub_y - geo.top() - .30 * geo.height()) / max(1, .45 * geo.height()), 0, 1)

        self.scaffold_count = len(self.fibers)

        def van_der_corput(k):
            v, d = 0.0, .5
            while k:
                if k & 1:
                    v += d
                k >>= 1
                d *= .5
            return v
        # 0, N/2, N/4, 3N/4, ...: cada raio novo cai no maior vão entre os já lançados.
        self._radius_rank = {spoke: r for r, spoke in
                             enumerate(sorted(range(self.N), key=van_der_corput))}
        self.capture_options = [[radial[i][f] for f in values] for i, _nominal, values in slots]
        self.capture_nominal = [nominal for _i, nominal, _v in slots]
        self.capture_spokes = [i for i, _nominal, _v in slots]
        self.capture_outer = outer
        self.capture_seed = seed
        self.capture_entry = [radial[i][extent[i]] for i in range(self.N)]
        self.capture_extent = extent
        self.capture_nodes = []
        self.capture_edge = None
        self.build_index = 0
        self.repair_queue = set()
        self._selected = None
        self._linear_steps, self._radius_laid, self._return_steps = [], [], []
        self._trim_pending = set()
        self.job = "build"
        self.repair_after = 0.0
        self.next_inspect = 0.0
        self.hanging = {}               # presas penduradas: id -> (ponto, massa)
        self.revision = 0
        self._cut_previous = None
        self._tug_down = False
        self._tug = None
        self._cursor = QPointF()
        self._next_paint, self._next_view = 0.0, 0.0
        self._paint_dirty, self._paint_positions = True, ()
        self._load = {}
        self._contact_grid, self._contact_age = None, 0.0
        self._working_silk = None
        self._graph_dirty = True
        self._links, self._adj, self._supported = [], [], set()
        self._sleeping, self._still = False, 0.0
        WEBS.append(self)

    @property
    def hub(self):
        n = self.nodes[self.hub_id]
        return QPointF(n.x, n.y) if n.active else QPointF(n.rest_x, n.rest_y)

    def position(self, index):
        n = self.nodes[index]
        return QPointF(n.x, n.y)

    def catch_node(self):
        """Ponto de seda realmente ligado à borda, próximo do centro da teia."""
        self.rebuild_graph()
        temporary = {i for c in self._cocoons.values() for i in c.nodes}
        candidates = [i for i in self._supported if i not in temporary and self._adj[i]]
        if not candidates:
            return None
        r = self.screen_rect
        margin = min(65, r.width() * .20, r.height() * .20)
        interior = [i for i in candidates if r.left() + margin <= self.nodes[i].x <= r.right() - margin
                    and r.top() + margin <= self.nodes[i].y <= r.bottom() - margin]
        candidates = interior or candidates
        hub = self.hub
        return min(candidates, key=lambda i: dist(self.position(i), hub)
                   + (12 if len(self._adj[i]) < 2 else 0))

    def catch_point(self):
        i = self.catch_node()
        return None if i is None else self.position(i)

    def rest_node(self, origin, central=False):
        self.rebuild_graph()
        temporary = {i for c in self._cocoons.values() for i in c.nodes}
        choices = [i for i in self._supported if i not in temporary and self._adj[i]
                   and self.nodes[i].active and not self.nodes[i].fixed]
        if not choices:
            return None
        hub = self.hub
        return min(choices, key=lambda i: (
            (1.0 if central else .18) * dist(self.position(i), hub)
            + (0.15 if central else 1.0) * dist(self.position(i), origin)
            + (14 if len(self._adj[i]) < 2 else 0)))

    def make_cocoon(self, center, scale):
        """Prende o casulo a pontos reais de fios próximos da rede."""
        self.rebuild_graph()
        r = self.screen_rect
        size = bounded(scale / .5, .75, 1.5)
        rx, ry = 15 * size, 21 * size
        reach = max(24, 43 * size)
        candidates = []
        for i in self._link_ids:
            f = self.fibers[i]
            if f.kind == "cocoon" or f.temporary or f.trimming or f.a not in self._supported:
                continue
            a, b = self.position(f.a), self.position(f.b)
            point = nearest_on_segment(center, a, b)
            if dist(point, center) <= reach:
                candidates.append((i, a, b))
        if len(candidates) < 2:
            return []
        chosen = []
        for k in range(3):
            direction = math.tau * k / 3
            target = center + QPointF(rx * math.cos(direction), ry * math.sin(direction))
            available = []
            for i, a, b in candidates:
                point = nearest_on_segment(target, a, b)
                if dist(point, center) > reach:
                    continue
                if any(i == old[0] or dist(point, old[2]) < max(5, 7 * size) for old in chosen):
                    continue
                dx, dy = b.x() - a.x(), b.y() - a.y()
                t = bounded(((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) /
                            max(.001, dx * dx + dy * dy), 0, 1)
                available.append((i, t, point))
            if not available:
                continue
            best = min(available, key=lambda c: dist(c[2], target))
            if dist(best[2], target) <= reach:
                chosen.append(best)
        if len(chosen) < 2:
            return []
        owned = []
        def new_node(x, y, fixed=False):
            x, y = bounded(x, r.left(), r.right()), bounded(y, r.top(), r.bottom())
            n = SilkNode(x, y, x, y, fixed=fixed, active=fixed)
            if self._free_cocoon_nodes:
                i = self._free_cocoon_nodes.pop()
                self.nodes[i] = n
            else:
                i = len(self.nodes)
                self.nodes.append(n)
            owned.append(i)
            return i
        def attachment(candidate):
            i, t, p = candidate
            f = self.fibers[i]
            if t < .04:
                return f.a
            if t > .96:
                return f.b
            j = new_node(p.x(), p.y())
            self.nodes[j].active = True
            self._junctions[j] = (i, t)
            return j
        def add(a, b):
            na, nb = self.nodes[a], self.nodes[b]
            length = max(.1, math.hypot(na.x - nb.x, na.y - nb.y))
            f = Fiber(a, b, "cocoon", length, stage=14)
            if self._free_cocoon_fibers:
                i = self._free_cocoon_fibers.pop()
                self.fibers[i] = f
            else:
                i = len(self.fibers)
                self.fibers.append(f)
            steps.append((i, False))
        angle = 0.0
        pin = new_node(center.x(), center.y(), True)
        ring = [new_node(center.x() + rx * math.cos(angle + math.tau * j / 12),
                         center.y() + ry * math.sin(angle + math.tau * j / 12))
                for j in range(12)]
        steps = []
        for k, candidate in enumerate(chosen):
            add(attachment(candidate), ring[(k * 4) % 12])
        for a, b in zip(ring, ring[1:] + ring[:1]):
            add(a, b)
        for j in (0, 3, 6, 9):
            add(pin, ring[j])
        previous = ring[0]
        for j in range(1, 23):
            t = j / 22
            a = angle + math.tau * 1.8 * t
            radius = .82 - .66 * t
            nxt = new_node(center.x() + rx * radius * math.cos(a),
                           center.y() + ry * radius * math.sin(a))
            add(previous, nxt)
            previous = nxt
        for a, b in ((2, 8), (5, 11), (7, 1), (10, 4)):
            add(ring[a], ring[b])
        self._cocoons[pin] = Cocoon(QPointF(center), pin, owned, [i for i, _ in steps],
                                    anchors=tuple(i for i, _t, _p in chosen))
        self.changed()
        return steps

    # ---------- casulo de presa (fios reais) ----------
    def _prey_node(self, x, y, owned, active=False):
        r = self.screen_rect
        x, y = bounded(x, r.left(), r.right()), bounded(y, r.top(), r.bottom())
        n = SilkNode(x, y, x, y, fixed=False, active=active)
        if self._free_cocoon_nodes:
            i = self._free_cocoon_nodes.pop()
            self.nodes[i] = n
        else:
            i = len(self.nodes)
            self.nodes.append(n)
        owned.append(i)
        return i

    def make_prey_cocoon(self, center, angle, size, hit):
        """Embrulho de presa com fios reais (tipo captura): laços presos à teia + anéis + voltas de seda."""
        self.rebuild_graph()
        rx, ry = 25 * size, 11 * size
        ties_at = []
        if hit is not None:
            i, t = hit
            f = self.fibers[i]
            if not (f.broken or f.retired or f.progress < 1 or f.a not in self._supported):
                a, b = self.position(f.a), self.position(f.b)
                dt = (rx + 7) / max(1.0, dist(a, b))
                for tt in (t - dt, t + dt):
                    tt = bounded(tt, 0.0, 1.0)
                    ties_at.append((i, tt, lerp(a, b, tt)))
        if len(ties_at) < 2:
            return None
        # terceiro laço: outro fio próximo, para estabilizar (opcional)
        best = None
        for i in self._link_ids:
            f = self.fibers[i]
            if f.kind == "cocoon" or f.temporary or f.trimming or f.a not in self._supported or i == hit[0]:
                continue
            a, b = self.position(f.a), self.position(f.b)
            point = nearest_on_segment(center, a, b)
            d = dist(point, center)
            if d < 48 * size and (best is None or d < best[0]):
                dx, dy = b.x() - a.x(), b.y() - a.y()
                tt = bounded(((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / max(.001, dx * dx + dy * dy), 0, 1)
                best = (d, i, tt, point)
        if best is not None:
            ties_at.append((best[1], best[2], best[3]))
        self._prey_counter += 1
        wid = self._prey_counter
        owned, steps = [], []
        ca, sa = math.cos(angle), math.sin(angle)

        def ep(u, v):
            return QPointF(center.x() + u * ca - v * sa, center.y() + u * sa + v * ca)

        def attachment(candidate):
            i, t, p = candidate
            f = self.fibers[i]
            if t < .04:
                return f.a
            if t > .96:
                return f.b
            j = self._prey_node(p.x(), p.y(), owned, True)
            self._junctions[j] = (i, t)
            return j

        def add(a, b, strut=False):
            na, nb = self.nodes[a], self.nodes[b]
            f = Fiber(a, b, "cocoon", max(.1, math.hypot(na.x - nb.x, na.y - nb.y)), stage=14)
            f.prey = wid
            f.strut = strut
            if self._free_cocoon_fibers:
                k = self._free_cocoon_fibers.pop()
                self.fibers[k] = f
            else:
                k = len(self.fibers)
                self.fibers.append(f)
            steps.append((k, False))
            return k

        ring = []
        for j in range(12):
            th = math.tau * j / 12
            q = ep(rx * math.cos(th), ry * math.sin(th))
            ring.append(self._prey_node(q.x(), q.y(), owned))
        ties = []
        for k, cand in enumerate(ties_at):
            point = cand[2]
            u = (point.x() - center.x()) * ca + (point.y() - center.y()) * sa     # lado do eixo maior
            v = -(point.x() - center.x()) * sa + (point.y() - center.y()) * ca
            th = math.atan2(v / max(ry, 1), u / max(rx, 1))
            j = min(range(12), key=lambda m: abs(wrap_angle(math.tau * m / 12 - th)))
            ties.append(add(attachment(cand), ring[j]))
        for a, b in zip(ring, ring[1:] + ring[:1]):
            add(a, b, True)                                 # o anel é o corpo da presa: não desaba
        previous = ring[0]
        for j in range(1, 23):
            t = j / 22
            th = math.tau * 1.8 * t
            radius = .82 - .66 * t
            q = ep(rx * radius * math.cos(th), ry * radius * math.sin(th))
            nxt = self._prey_node(q.x(), q.y(), owned)
            add(previous, nxt)
            previous = nxt
        for a, b in ((0, 6), (3, 9), (2, 8), (5, 11), (1, 7), (4, 10)):
            add(ring[a], ring[b], True)                     # travessas internas mantêm o volume
        wrap = PreyWrap(wid, QPointF(center), angle, owned, ring, [k for k, _ in steps], ties, steps, total=len(steps),
                        node_mass=0.0)
        self._prey[wid] = wrap
        self.changed()
        return wrap

    def prey_center(self, wrap):
        xs = [self.nodes[i].x for i in wrap.ring]
        ys = [self.nodes[i].y for i in wrap.ring]
        return QPointF(sum(xs) / len(xs), sum(ys) / len(ys))

    def lay_prey(self, wrap, amount):
        """Lança os fios do casulo em sequência; devolve onde está a ponta da seda (para as patas)."""
        wrap.slot = min(float(wrap.total), wrap.slot + amount)
        done_before = sum(1 for i, _ in wrap.steps if self.fibers[i].progress >= 1)
        for k, (i, _r) in enumerate(wrap.steps):
            f = self.fibers[i]
            f.progress = bounded(wrap.slot - k, 0.0, 1.0)
            if f.progress >= 1:
                self.nodes[f.a].active = self.nodes[f.b].active = True
        if sum(1 for i, _ in wrap.steps if self.fibers[i].progress >= 1) != done_before:
            self.changed()
        wrap.cover = wrap.slot / max(1, wrap.total)
        if wrap.slot >= wrap.total:
            wrap.state = "hanging"
            return self.prey_center(wrap)
        k = int(wrap.slot)
        f = self.fibers[wrap.steps[k][0]]
        a, b = self.nodes[f.a], self.nodes[f.b]
        frac = wrap.slot - k
        return QPointF(a.x + (b.x - a.x) * frac, a.y + (b.y - a.y) * frac)

    def prey_mass(self, wrap, factor):
        mass = 0.11 * factor * (1.0 - .6 * wrap.shrink)
        if abs(mass - wrap.node_mass) > .004:
            wrap.node_mass = mass
            self._graph_dirty = True
            self.wake()

    def shrivel_prey(self, wrap, shrink):
        """Presa consumida: o casulo contrai e fica murcho (fios do corpo encurtam; laços ficam)."""
        wrap.shrink = bounded(shrink, 0.0, 1.0)
        ties = set(wrap.ties)
        for i in wrap.fibers:
            if i in ties:
                continue
            f = self.fibers[i]
            f.goal_length = max(.5, f.length * (1 - .5 * wrap.shrink))
        self.prey_mass(wrap, 1.0)
        self.wake()
        self._paint_dirty = True

    def cut_prey_tie(self, wrap, now):
        """A aranha corta um laço (o lado da teia fica limpo); o resto segue com o casulo. None = acabaram."""
        while wrap.cut < len(wrap.ties):
            i = wrap.ties[wrap.cut]
            wrap.cut += 1
            f = self.fibers[i]
            if f.broken or f.retired:
                continue
            old = f.a
            n = self.nodes[old]
            point = QPointF(n.x, n.y)
            tip = self._prey_node(n.x, n.y, wrap.nodes, True)
            self.nodes[tip].vx, self.nodes[tip].vy = random.uniform(-40, 40), random.uniform(-70, -20)   # estala
            f.a = tip
            if old in self._junctions:
                self._junctions.pop(old, None)
                n.active = False
                n.vx = n.vy = 0.0
                self._load.pop(old, None)
                if old in wrap.nodes:
                    wrap.nodes.remove(old)
                self._free_cocoon_nodes.append(old)
            if wrap.cut >= len(wrap.ties):
                wrap.state = "falling"
            self.changed()
            return point
        wrap.state = "falling"
        return None

    def update_prey(self, now):
        for wid, wrap in list(self._prey.items()):
            if wrap.state == "hanging" and all(self.fibers[i].broken or self.fibers[i].retired or
                                               self.nodes[self.fibers[i].a].active is False for i in wrap.ties):
                wrap.state = "falling"                      # o fio que o segurava se foi
            if wrap.state != "falling":
                continue
            if any(self.nodes[i].active for i in wrap.ring):
                continue
            for i in wrap.fibers:                           # saiu da margem da tela: tudo se desfaz
                f = self.fibers[i]
                f.broken, f.progress = True, 0.0
                self._free_cocoon_fibers.append(i)
            for i in wrap.nodes:
                n = self.nodes[i]
                n.active = n.fixed = False
                n.vx = n.vy = 0.0
                self._junctions.pop(i, None)
                self._load.pop(i, None)
                if i not in self._free_cocoon_nodes:
                    self._free_cocoon_nodes.append(i)
            del self._prey[wid]
            self.changed()

    def cocoon_active(self, steps):
        return bool(steps) and any(c.fibers[0] == steps[0][0] and c.dissolve_at is None
                                   for c in self._cocoons.values())

    def stop_cocoon(self, steps, now):
        # Um casulo terminado permanece até o cursor se mover.
        indices = {i for i, _ in steps}
        for c in self._cocoons.values():
            if indices.intersection(c.fibers) and any(
                    self.fibers[i].progress < 1 for i in c.fibers):
                self.dissolve_cocoon(c, now)

    def dissolve_cocoon(self, c, now):
        if c.dissolve_at is None:
            c.dissolve_at = now
            self.nodes[c.pin].fixed = False
            self.changed()

    def update_cocoons(self, now, cursor):
        for pin, c in list(self._cocoons.items()):
            lost = any(self.fibers[i].broken or self.fibers[i].retired or
                       self.fibers[i].trimming or self.fibers[i].progress < 1
                       for i in c.anchors)
            if c.dissolve_at is None and (dist(cursor, c.center) > 1.5 or lost):
                self.dissolve_cocoon(c, now)
            if c.dissolve_at is None:
                continue
            opacity = max(0.0, 1 - (now - c.dissolve_at) / .40)
            for i in c.fibers:
                self.fibers[i].opacity = opacity
            self._paint_dirty = True
            self.wake()
            if opacity > 0:
                continue
            for i in c.fibers:
                f = self.fibers[i]
                f.broken, f.progress = True, 0.0
                self._free_cocoon_fibers.append(i)
            if self._tug and self._tug[0] in c.fibers:
                self._tug = None
            for i in c.nodes:
                n = self.nodes[i]
                n.active = n.fixed = False
                n.vx = n.vy = 0.0
                self._junctions.pop(i, None)
                self._load.pop(i, None)
                self._free_cocoon_nodes.append(i)
            del self._cocoons[pin]
            self.changed()

    def wake(self):
        self._sleeping, self._still = False, 0.0

    def changed(self):
        self.revision += 1
        self._selected = None
        self._graph_dirty = True
        self._contact_grid = None
        self._paint_dirty = True
        self.wake()
        self.update()

    def activate(self, index, source=None):
        n = self.nodes[index]
        if n.active:
            return
        if source is not None and self.nodes[source].active and not n.fixed:
            s = self.nodes[source]
            p = self.projected_end(index, source)
            n.x, n.y = p.x(), p.y()
            speed = math.hypot(s.vx, s.vy)
            scale = min(1.0, 60 / speed) if speed else 1.0
            n.vx, n.vy = s.vx * scale, s.vy * scale
        else:
            n.x, n.y, n.vx, n.vy = n.rest_x, n.rest_y, 0.0, 0.0
        n.active = True

    def projected_end(self, index, source):
        n = self.nodes[index]
        if n.active or n.fixed:
            return QPointF(n.x, n.y)
        r = self.screen_rect
        return QPointF(bounded(n.rest_x, r.left(), r.right()),
                       bounded(n.rest_y, r.top(), r.bottom()))

    def travel_costs(self, origin):
        """Distâncias pelos fios existentes até os pontos de apoio."""
        self.rebuild_graph()
        connected = [i for i in self._supported if self._adj[i]]
        if not connected:
            return {}
        start = min(connected, key=lambda i: math.hypot(
            self.nodes[i].x - origin.x(), self.nodes[i].y - origin.y()))
        n = self.nodes[start]
        costs = {start: math.hypot(n.x - origin.x(), n.y - origin.y())}
        queue = [(costs[start], start)]
        while queue:
            cost, i = heapq.heappop(queue)
            if cost > costs[i]:
                continue
            a = self.nodes[i]
            for j in self._adj[i]:
                b = self.nodes[j]
                d = cost + math.hypot(b.x - a.x, b.y - a.y)
                if d < costs.get(j, float("inf")):
                    costs[j] = d
                    heapq.heappush(queue, (d, j))
        return costs

    def choose_capture(self, nodes=None):
        """Escolhe o próximo ponto da radial pela distância à volta anterior."""
        nodes = self.capture_nodes if nodes is None else nodes
        j = len(nodes)
        if j >= len(self.capture_options):
            return None
        spoke = self.capture_spokes[j]
        outer = self.nodes[self.capture_outer[spoke]]
        seed = self.nodes[self.capture_seed[spoke]]
        gap = (math.hypot(outer.x - seed.x, outer.y - seed.y)
               * self.capture_extent[spoke] / self.CAPTURE_TURNS)
        previous_turn = (nodes[j - self.N] if j >= self.N
                         else self.capture_entry[spoke])
        reference = self.nodes[previous_turn]
        source = self.nodes[nodes[-1]]
        target_gap = gap if j >= self.N else gap * j / self.N
        choices = [i for i in self.capture_options[j] if i in self._supported]
        if not choices:
            return None
        def score(i):
            n = self.nodes[i]
            spacing = math.hypot(n.x - reference.x, n.y - reference.y)
            step = math.hypot(n.x - source.x, n.y - source.y)
            return abs(spacing - target_gap) * 1.5 + step * .12
        return min(choices, key=score)

    def schedule_line(self, index, reverse):
        """Continua pelo mesmo lado ou raio, independentemente dos nós de corte."""
        run, pos, spoke = self._line_lookup[index]
        forward = reverse == run[pos][1]
        self._linear_steps = (list(run[pos + 1:]) if forward else
                              [(i, not r) for i, r in reversed(run[:pos])])
        if spoke is not None:
            self.fibers[index].temporary = True
            self.fibers[index].keep_source = spoke % 4 == 0

    def next_linear(self):
        while self._linear_steps:
            index, reverse = self._linear_steps.pop(0)
            f = self.fibers[index]
            start = f.b if reverse else f.a
            if f.broken or f.retired or f.progress >= 1 or start not in self._supported:
                # Uma interrupção deixa os fios já colocados presos à rede.
                self._linear_steps.clear()
                for i, _ in self._radius_laid:
                    self.fibers[i].temporary = False
                self._radius_laid.clear()
                return None
            if f.kind == "radius":
                f.temporary = True
                # A preferência vem do raio inteiro, inclusive quando o percurso foi invertido.
                f.keep_source = self._line_lookup[index][2] % 4 == 0
            self._selected = (index, reverse)
            return self._selected
        return None

    def next_return(self):
        while self._return_steps:
            source, reverse = self._return_steps.pop(0)
            old = self.fibers[source]
            if old.broken or old.retired:
                continue
            a, b = (old.b, old.a) if reverse else (old.a, old.b)
            length = max(.1, dist(self.position(a), self.position(b)))
            index = len(self.fibers)
            self.fibers.append(Fiber(a, b, "radius", length, stage=10,
                                     design_length=old.design_length, replaces=source,
                                     keep_source=old.keep_source))
            self._selected = (index, False)
            return self._selected
        return None

    def following_endpoint(self, index, reverse):
        """Ponto seguinte do mesmo percurso, usado para antecipar a passada."""
        f = self.fibers[index]
        end = f.a if reverse else f.b
        if f.kind == "capture" and index == self.capture_edge and not reverse:
            next_node = self.choose_capture(self.capture_nodes + [end])
            return None if next_node is None else self.position(next_node)
        if self._linear_steps:
            i, r = self._linear_steps[0]
        elif f.replaces is not None and self._return_steps:
            i, r = self._return_steps[0]
        else:
            return None
        following = self.fibers[i]
        start, finish = (following.b, following.a) if r else (following.a, following.b)
        if start != end or following.broken or following.retired:
            return None
        return self.position(finish)

    def removable_support(self, index):
        """Só remove seda auxiliar se os apoios e os nós continuarem conectados."""
        f = self.fibers[index]
        if f.broken or f.retired or f.progress < 1:
            return False
        a, b = self.nodes[f.a], self.nodes[f.b]
        if math.hypot(a.x - b.x, a.y - b.y) > max(f.length, 1) * 1.12:
            return False
        if any(not self.nodes[i].fixed and len(self._adj[i]) < 3 for i in (f.a, f.b)):
            return False
        adjacency = [[] for _ in self.nodes]
        for link in self._links:
            if link is not f:
                adjacency[link.a].append(link.b)
                adjacency[link.b].append(link.a)
        reached, stack = set(self.anchors), list(self.anchors)
        while stack:
            for i in adjacency[stack.pop()]:
                if i not in reached:
                    reached.add(i)
                    stack.append(i)
        return all(i in reached for i in self._supported if self.nodes[i].active
                   and i not in {c.pin for c in self._cocoons.values()})

    def next_trim(self, origin):
        self.rebuild_graph()
        hub = self.hub
        def sector_key(i):
            f = self.fibers[i]
            pa, pb = self.position(f.a), self.position(f.b)
            mid = lerp(pa, pb, 0.5)
            ang = math.atan2(mid.y() - hub.y(), mid.x() - hub.x())
            sector = int(((ang + math.pi) / math.tau) * max(4, self.N // 2))
            radial_dist = dist(mid, hub)
            near = min(dist(origin, pa), dist(origin, pb))
            # Prioriza setor contíguo, de fora para dentro, depois proximidade.
            return (sector, -round(radial_dist / 12.0), near)
        while self._trim_pending:
            index = min(self._trim_pending, key=sector_key)
            self._trim_pending.remove(index)
            if not self.removable_support(index):
                continue
            f = self.fibers[index]
            f.reverse = dist(origin, self.position(f.b)) < dist(origin, self.position(f.a))
            f.trimming, f.trim_progress = True, 0.0
            self._selected = (index, f.reverse)
            return self._selected
        self.job = None
        return None

    def current(self, origin=None):
        """Prioriza apoios próximos e pouco tensionados antes de abrir a próxima área."""
        origin = self.origin if origin is None else origin
        while self.job:
            if self._selected is not None:
                i, reverse = self._selected
                f = self.fibers[i]
                if f.trimming or f.progress < 1 and (not f.broken or self.job == "repair" and i in self.repair_queue):
                    return i, f.reverse if f.progress > 0 else reverse
                self._selected = None
            if self.job == "trim":
                return self.next_trim(origin)
            if self.job == "build":
                self.rebuild_graph()
                step = self.next_linear()
                if step is not None:
                    return step
                step = self.next_return()
                if step is not None:
                    return step
            if self.job == "repair":
                pending = [i for i in self.repair_queue
                           if self.fibers[i].broken or 0 < self.fibers[i].progress < 1]
                if not pending:
                    self.repair_queue.clear()
                    self.job = "build"
                    continue
            else:
                pending = [i for i in range(self.scaffold_count)
                           if not self.fibers[i].broken and self.fibers[i].progress < 1]
                if not pending:
                    if any(f.broken and not f.retired for f in self.fibers[:self.scaffold_count]):
                        self.job = None
                        self._graph_dirty = True
                        return None
                    if not self.capture_nodes:
                        self.capture_nodes = [self.capture_entry[0]]
                    if self.capture_edge is not None:
                        f = self.fibers[self.capture_edge]
                        if f.broken:
                            self.job = None
                            self._graph_dirty = True
                            return None
                        if f.progress < 1:
                            self._selected = (self.capture_edge, False)
                            return self._selected
                        self.capture_nodes.append(f.b)
                        self.capture_edge = None
                    if len(self.capture_nodes) >= len(self.capture_options):
                        self.job = "trim"
                        self._trim_pending = set(self._auxiliary)
                        continue
                    self.rebuild_graph()
                    target = self.choose_capture()
                    if target is None:
                        self.job = None
                        self._graph_dirty = True
                        return None
                    start = self.capture_nodes[-1]
                    a, b = self.nodes[start], self.nodes[target]
                    length = max(1.0, math.hypot(b.x - a.x, b.y - a.y))
                    i = len(self.fibers)
                    self.fibers.append(Fiber(start, target, "capture", length,
                                             pause=len(self.capture_nodes) % self.N == 0, stage=13))
                    self.plan.append((i, False))
                    self.capture_edge = i
                    self._selected = (i, False)
                    return self._selected

            self.rebuild_graph()
            costs = self.travel_costs(origin)
            priority = {"anchor": 0, "frame": 1, "radius": 2, "support": 3, "capture": 4, "hub": 5, "cocoon": 6}
            choices = []
            for i in pending:
                f = self.fibers[i]
                if f.progress > 0 and not f.broken:
                    self._selected = (i, f.reverse)
                    return self._selected
                for reverse, a, b in ((False, f.a, f.b), (True, f.b, f.a)):
                    if a not in self._supported:
                        continue
                    na, nb = self.nodes[a], self.nodes[b]
                    travel = costs.get(a, math.hypot(na.x - origin.x(), na.y - origin.y()))
                    if nb.active:
                        length = math.hypot(nb.x - na.x, nb.y - na.y)
                    else:
                        length = math.hypot(nb.rest_x - na.rest_x, nb.rest_y - na.rest_y)
                    strain = max(0.0, length / max(f.length, 1) - 1.05)
                    closes = 12 if b in self._supported else 0
                    weak = max(0, 3 - len(self._adj[b])) if b in self._supported else 0
                    anchor_bonus = 0.0
                    if CFG.get("realistic") and f.kind in ("anchor", "frame"):
                        anchor_bonus = 45.0 if len(self.intact_anchors()) < 3 else 15.0
                    score = .65 * travel + .15 * length + 100 * strain - closes - 2 * weak - anchor_bonus
                    stage = priority[f.kind] if self.job == "repair" else f.stage
                    if self.job == "build" and f.kind == "radius" and i in self._line_lookup:
                        stage += .0005 * self._radius_rank[self._line_lookup[i][2]]
                    choices.append((stage, score, i, reverse))
            if not choices:
                self.job = None
                self._graph_dirty = True
                return None
            _stage, _score, i, reverse = min(choices)
            if self.job == "build" and i in self._line_lookup:
                self.schedule_line(i, reverse)
            self._selected = (i, reverse)
            return self._selected
        return None

    def endpoints(self, index):
        f = self.fibers[index]
        if f.broken or f.retired or f.progress <= 0:
            return None
        if f.trimming:
            a, b = (f.b, f.a) if f.reverse else (f.a, f.b)
            return lerp(self.position(a), self.position(b), f.trim_progress), self.position(b)
        if f.progress >= 1:
            return self.position(f.a), self.position(f.b)
        a, b = (f.b, f.a) if f.reverse else (f.a, f.b)
        start = self.position(a)
        if self._working_silk and self._working_silk[0] == index:
            return start, QPointF(self._working_silk[1])
        return start, lerp(start, self.projected_end(b, a), f.progress)

    def set_working_silk(self, index=None, point=None):
        previous = self._working_silk
        self._working_silk = None if index is None else (index, QPointF(point))
        if previous is not None or self._working_silk is not None:
            self._paint_dirty = True
            if self._sleeping:
                self.update()

    def advance_at(self, index, reverse, spinneret, tolerance=18.0):
        """Deposita seda conforme a fiandeira percorre fisicamente o segmento."""
        f = self.fibers[index]
        a, b = (f.b, f.a) if reverse else (f.a, f.b)
        start = self.position(a)
        end = self.projected_end(b, a)
        dx, dy = end.x() - start.x(), end.y() - start.y()
        length_sq = dx * dx + dy * dy
        if length_sq < 1e-8:
            return False
        length = math.sqrt(length_sq)
        px, py = spinneret.x() - start.x(), spinneret.y() - start.y()
        along = (px * dx + py * dy) / length_sq
        lateral = abs(px * dy - py * dx) / length
        if lateral > tolerance:
            return False
        current = f.trim_progress if f.trimming else f.progress
        target_progress = bounded(along, current, 1.0)
        # Não salta trechos: a fiandeira precisa percorrer fisicamente cada parte.
        if (target_progress - current) * length > tolerance:
            return False
        if (1.0 - target_progress) * length <= 1.5:
            return self.advance(index, reverse, length)
        if target_progress <= current + 1e-5:
            return False
        return self.advance(index, reverse, (target_progress - current) * length)

    def step_target(self, index, reverse):
        f = self.fibers[index]
        a, b = (f.b, f.a) if reverse else (f.a, f.b)
        start = self.position(a)
        if f.trimming:
            return a, start, lerp(start, self.position(b), f.trim_progress)
        if f.progress > 0 and not f.broken:
            return a, start, lerp(start, self.projected_end(b, a), f.progress)
        return a, start, start

    def advance(self, index, reverse, amount):
        f = self.fibers[index]
        a, b = (f.b, f.a) if reverse else (f.a, f.b)
        if f.trimming:
            length = max(1.0, dist(self.position(a), self.position(b)))
            f.trim_progress = min(1.0, f.trim_progress + amount / length)
            if f.trim_progress >= 1:
                f.trimming, f.retired = False, True
                self._selected = None
                self.changed()
                return True
            self._paint_dirty = True
            self.wake()
            return False
        if f.broken:
            f.broken, f.progress, f.bond = False, 0.0, 0.0
            self.loose = [l for l in self.loose if l.parent != index]
            self.changed()
        self.activate(a)
        f.reverse = reverse
        length = max(1.0, dist(self.position(a), self.projected_end(b, a)))
        starting = f.progress == 0
        f.progress = min(1.0, f.progress + amount / length)
        if f.progress >= 1:
            self.activate(b, a)
            actual = dist(self.position(a), self.position(b))
            # A ligação começa na posição atual e aplica um leve encurtamento/puxão orgânico.
            f.length = max(0.1, actual)
            pull_factor = 0.94 if f.kind in ("anchor", "frame", "radius") else (0.96 if f.kind == "capture" else 1.0)
            base_goal = (min(f.length, f.design_length)
                         if f.design_length and f.kind in ("anchor", "frame", "radius", "support")
                         else f.length)
            f.goal_length = max(0.1, base_goal * pull_factor)
            na, nb = self.nodes[a], self.nodes[b]
            if not nb.fixed and actual > 1.0:
                ux, uy = (na.x - nb.x) / actual, (na.y - nb.y) / actual
                kick = 9.0 if f.kind in ("radius", "frame", "anchor") else 5.0
                nb.vx += ux * kick
                nb.vy += uy * kick
            mismatch = (f.length - f.goal_length) / max(5, f.goal_length)
            f.bond_seconds = 1.1 + min(4.5, 1.4 * mismatch)
            f.bond = 0.0
            if f.replaces is not None:
                old = self.fibers[f.replaces]
                old.temporary = False
                if not f.keep_source:
                    old.retired = True
                f.return_completed = True
            elif f.temporary and f.kind == "radius":
                self._radius_laid.append((index, reverse))
                if not self._linear_steps:
                    self._return_steps = [(i, not r) for i, r in reversed(self._radius_laid)]
                    self._radius_laid.clear()
            self.build_index += 1
            self.changed()
            self._selected = None
            return True
        if starting:
            self.ensure_view()
        self._paint_dirty = True
        self.wake()
        return False

    def intact_anchors(self):
        """Retorna os índices de âncoras fixas, suportadas e conectadas à rede."""
        self.rebuild_graph()
        return [i for i in self.anchors
                if self.nodes[i].fixed and i in self._supported and self._adj[i]]

    def has_triple_anchor(self, node_id=None):
        """Garante pelo menos 3 âncoras válidas e conectadas (exigido sob peso do mouse)."""
        anchors = self.intact_anchors()
        if len(anchors) < 3:
            return False
        if node_id is None:
            return True
        if node_id not in self._supported:
            return False
        reached = 0
        for a in anchors:
            seen = {a}
            stack = [a]
            while stack:
                cur = stack.pop()
                for nxt in self._adj[cur]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            if node_id in seen:
                reached += 1
        return reached >= 3

    def apply_haul_load(self, point, load_force, now, node=None):
        """Aplica o peso do mouse na teia; rompe fios se < 3 âncoras ou tração excessiva."""
        if not self.has_triple_anchor(self.hub_id if node is None else node):
            self.rupture_under_load(point, load_force, now)
            return False
        hit = self.contact_at(point, 28)
        if hit is None:
            return True
        idx, t, _ = hit
        f = self.fibers[idx]
        a, b = self.nodes[f.a], self.nodes[f.b]
        cur_len = max(1.0, math.hypot(b.x - a.x, b.y - a.y))
        stretch = cur_len / max(f.length, 1.0)
        if stretch > 1.38 or load_force > 1800:
            self.rupture_under_load(point, load_force, now)
            return False
        for node, share in ((a, 1 - t), (b, t)):
            if not node.fixed:
                node.vy += min(90, load_force * 0.04 * node.inv_mass) * share
        self.wake()
        return True

    def rupture_under_load(self, point, load_force, now):
        """Rompe, no ponto da carga, os (até 3) fios mais esticados que seguram o mouse."""
        ranked = []
        for i, f in enumerate(self.fibers):
            if f.broken or f.retired or f.progress < 1 or f.kind == "cocoon":
                continue
            a, b = self.nodes[f.a], self.nodes[f.b]
            pa, pb = QPointF(a.x, a.y), QPointF(b.x, b.y)
            near = nearest_on_segment(point, pa, pb)
            if dist(near, point) > 60:
                continue
            stretch = dist(pa, pb) / max(f.length, 1.0)
            ranked.append((stretch + 1.0 / (1.0 + dist(near, point)), i, near, pa, pb))
        ranked.sort(key=lambda r: -r[0])
        for _score, idx, near, pa, pb in ranked[:3]:
            seg = max(1.0, dist(pa, pb))
            self.break_at(idx, dist(pa, near) / seg, now)
        self.repair_after = now + 4.0
        self.changed()

    def inspect_structure(self, now):
        """Inspeção da estrutura: com a teia pronta e assentada, dobra o fio de âncora mais
        esticado (o que carrega a carga), reduzindo a tensão e a queda."""
        if self.job is not None or not self._sleeping or now < self.next_inspect or self.damaged():
            return
        self.next_inspect = now + 12.0
        if sum(1 for f in self.fibers if f.doubled and f.broken is False and not f.retired) >= 8:
            return                                      # reforço demais deixaria a teia pesada
        worst = None
        for i, f in enumerate(self.fibers):
            if f.kind not in ("anchor", "frame") or f.doubled or f.broken or f.retired or f.progress < 1:
                continue
            a, b = self.nodes[f.a], self.nodes[f.b]
            ext = math.hypot(a.x - b.x, a.y - b.y) / max(f.length, 1.0) - 1.0
            limit = ANCHOR_STRAIN if f.kind == "anchor" else ANCHOR_STRAIN + .015
            if ext > limit and (worst is None or ext > worst[0]):
                worst = (ext, i)
        if worst is None:
            return
        f = self.fibers[worst[1]]
        f.doubled = True
        self.fibers.append(Fiber(f.a, f.b, f.kind, f.length, broken=True, doubled=True, stage=f.stage,
                                 pull=f.pull, design_length=f.design_length, goal_length=f.goal_length))
        self.plan.append((len(self.fibers) - 1, False))
        self.repair_after = now
        self.changed()

    def break_at(self, index, t, now):
        """Parte um fio num ponto: as duas metades chicoteiam como num corte."""
        f = self.fibers[index]
        points = self.endpoints(index)
        if f.broken or f.retired or points is None:
            return False
        a, b = points
        t = bounded(t, 0.04, 0.96)
        split, length = lerp(a, b, t), dist(a, b)
        for base, size in ((f.a, length * t), (f.b, length * (1 - t))):
            if size < 2:
                continue
            n = self.nodes[base]
            tip = SilkNode(split.x(), split.y(), split.x(), split.y(),
                           active=True, vx=n.vx, vy=n.vy)
            self.loose.append(LooseFiber(index, base, tip, max(0.1, math.hypot(n.x - tip.x, n.y - tip.y))))
        f.broken, f.progress = True, 0.0
        if self._tug and self._tug[0] == index:
            self._tug = None
        self.repair_after = now + 4
        self.changed()
        return True

    def damaged(self):
        return any(f.broken and not f.retired and f.kind != "cocoon" for f in self.fibers)

    def begin_repair(self, origin):
        if self.job == "repair":
            return True
        self._linear_steps.clear()
        self._radius_laid.clear()
        self._return_steps.clear()
        self._trim_pending.clear()
        for f in self.fibers:
            f.temporary = False
            if f.trimming:
                f.trimming, f.trim_progress = False, 0.0
            if f.replaces is not None and not f.return_completed:
                f.retired, f.broken, f.progress, f.replaces = True, False, 0.0, None
        self.repair_queue = {i for i, f in enumerate(self.fibers)
                             if f.broken and not f.retired and f.kind != "cocoon"}
        if not self.repair_queue:
            return False
        self.job, self._selected = "repair", None
        self._graph_dirty = True
        self.wake()
        return True

    def rebuild_graph(self):
        if not self._graph_dirty:
            return
        self._link_ids = [i for i, f in enumerate(self.fibers) if f.progress >= 1 and not f.broken and not f.retired]
        self._links = [self.fibers[i] for i in self._link_ids]
        self._contact_grid = None
        self._adj = [[] for _ in self.nodes]
        # A massa depende do comprimento e do tipo de seda, não da quantidade
        # de pontos usados para desenhar um mesmo fio.
        mass = [.05] * len(self.nodes)
        for f in self._links:
            self._adj[f.a].append(f.b)
            self._adj[f.b].append(f.a)
            half_mass = f.length * self.DENSITY[f.kind] / 64
            mass[f.a] += half_mass
            mass[f.b] += half_mass
        for j, (index, _t) in self._junctions.items():
            f = self.fibers[index]
            if f.broken or f.retired or f.progress < 1:
                continue
            for endpoint in (f.a, f.b):
                self._adj[j].append(endpoint)
                self._adj[endpoint].append(j)
        for l in self.loose:
            half_mass = l.length * self.DENSITY[self.fibers[l.parent].kind] / 64
            mass[l.base] += half_mass
            l.tip.base_inv_mass = l.tip.inv_mass = 1 / max(.05, half_mass)
        for wrap in self._prey.values():                 # a presa embrulhada pesa nos nós do casulo
            for i in wrap.ring:
                mass[i] += wrap.node_mass
        supported = set(self.anchors) | {pin for pin, c in self._cocoons.items()
                                         if c.dissolve_at is None}
        stack = list(supported)
        while stack:
            for n in self._adj[stack.pop()]:
                if n not in supported:
                    supported.add(n)
                    stack.append(n)
        self._supported = supported
        for i, n in enumerate(self.nodes):
            n.supported = i in supported
            n.base_inv_mass = 0.0 if n.fixed else 1 / mass[i]
            n.inv_mass = n.base_inv_mass
        self._graph_dirty = False

    def route(self, pos, target):
        """Caminho pelos fios existentes até o próximo ponto de tecelagem."""
        self.rebuild_graph()
        if target >= len(self.nodes) or not self.nodes[target].active:
            return [target]
        candidates = [i for i, n in enumerate(self.nodes) if n.active and self._adj[i]]
        if not candidates:
            return [target]
        start = min(candidates, key=lambda i: math.hypot(self.nodes[i].x - pos.x(), self.nodes[i].y - pos.y()))
        queue, costs, previous = [(0.0, start)], {start: 0.0}, {}
        while queue:
            cost, i = heapq.heappop(queue)
            if cost > costs[i]:
                continue
            if i == target:
                path = [i]
                while i != start:
                    i = previous[i]
                    path.append(i)
                return list(reversed(path))
            a = self.nodes[i]
            for j in self._adj[i]:
                b = self.nodes[j]
                d = cost + math.hypot(b.x - a.x, b.y - a.y)
                if d < costs.get(j, float("inf")):
                    costs[j], previous[j] = d, i
                    heapq.heappush(queue, (d, j))
        return [target]

    def cut(self, previous, cursor, now, radius=6):
        ax, ay, bx, by = previous.x(), previous.y(), cursor.x(), cursor.y()
        hits = []
        for i, f in enumerate(self.fibers):
            points = self.endpoints(i)
            if points is None:
                continue
            a, b = points
            if (max(a.x(), b.x()) + radius < min(ax, bx) or
                    min(a.x(), b.x()) - radius > max(ax, bx) or
                    max(a.y(), b.y()) + radius < min(ay, by) or
                    min(a.y(), b.y()) - radius > max(ay, by)):
                continue
            distance, t = segment_distance(a.x(), a.y(), b.x(), b.y(), ax, ay, bx, by)
            if distance <= radius:
                hits.append((i, t, a, b))
        if not hits:
            return False
        for i, t, a, b in hits:
            f = self.fibers[i]
            if f.trimming:
                f.trimming, f.retired = False, True
                continue
            if f.kind == "cocoon":
                for c in self._cocoons.values():
                    if i in c.fibers:
                        self.dissolve_cocoon(c, now)
                        break
                continue
            if self.job == "repair":
                self.repair_queue.discard(i)
            t = bounded(t, 0.04, 0.96)
            split = lerp(a, b, t)
            length = dist(a, b)
            first, second = (f.b, f.a) if f.reverse and f.progress < 1 else (f.a, f.b)
            for base, size in ((first, length * t), (second, length * (1 - t))):
                if base == second and f.progress < 1 or size < 2:
                    continue
                n = self.nodes[base]
                tip = SilkNode(split.x(), split.y(), split.x(), split.y(),
                               active=True, vx=n.vx, vy=n.vy)
                self.loose.append(LooseFiber(i, base, tip, max(0.1, math.hypot(n.x - tip.x, n.y - tip.y))))
            f.broken, f.progress = True, 0.0
            if self._tug and self._tug[0] == i:
                self._tug = None
        self.repair_after = now + 4
        self.changed()
        return True

    def pick(self, cursor, radius=8):
        best = None
        for i, f in enumerate(self.fibers):
            if f.broken or f.retired or f.progress < 1 or f.kind == "cocoon" and f.opacity < 1:
                continue
            a, b = self.nodes[f.a], self.nodes[f.b]
            d, t = segment_distance(a.x, a.y, b.x, b.y, cursor.x(), cursor.y(), cursor.x(), cursor.y())
            if d < radius:
                best, radius = (i, t), d
        return best

    def interact(self, now, cursor, buttons):
        self._cursor = QPointF(cursor)
        self.update_cocoons(now, cursor)
        self.update_prey(now)
        cut_down = buttons.get(CFG["cut_button"], False) and not UI_OPEN
        if cut_down:
            previous = self._cut_previous or cursor
            self.cut(previous, cursor, now)
            self._cut_previous = QPointF(cursor)
        else:
            self._cut_previous = None
        tug_down = (buttons.get("left", False) and CFG["cut_button"] != "left"
                    and CFG["web_reaction"] and not UI_OPEN)
        if tug_down and not self._tug_down:
            self._tug = self.pick(cursor)
        if not tug_down:
            self._tug = None
        if self._tug:
            self.wake()
        self._tug_down = tug_down

    def contact_at(self, point, radius):
        """Encontra um fio próximo de um pé ou da ponta de uma pata."""
        self.rebuild_graph()
        pad = math.ceil(radius) + 3
        if not self.geometry().adjusted(-pad, -pad, pad, pad).contains(point.toPoint()):
            return None
        cell = 32
        if self._contact_grid is None:
            grid = {}
            for i in self._link_ids:
                f = self.fibers[i]
                if f.kind == "cocoon" or f.trimming or f.a not in self._supported:
                    continue
                a, b = self.nodes[f.a], self.nodes[f.b]
                for x in range(math.floor(min(a.x, b.x) / cell), math.floor(max(a.x, b.x) / cell) + 1):
                    for y in range(math.floor(min(a.y, b.y) / cell), math.floor(max(a.y, b.y) / cell) + 1):
                        grid.setdefault((x, y), []).append(i)
            self._contact_grid = grid
        px, py = point.x(), point.y()
        best, result, seen = radius * radius, None, set()
        for x in range(math.floor((px - radius) / cell), math.floor((px + radius) / cell) + 1):
            for y in range(math.floor((py - radius) / cell), math.floor((py + radius) / cell) + 1):
                for i in self._contact_grid.get((x, y), ()):
                    if i in seen:
                        continue
                    seen.add(i)
                    f = self.fibers[i]
                    if f.broken or f.retired or f.trimming or f.progress < 1:
                        continue
                    a, b = self.nodes[f.a], self.nodes[f.b]
                    dx, dy = b.x - a.x, b.y - a.y
                    d2 = dx * dx + dy * dy
                    t = bounded(((px - a.x) * dx + (py - a.y) * dy) / d2, 0, 1) if d2 else 0
                    distance2 = (px - a.x - t * dx) ** 2 + (py - a.y - t * dy) ** 2
                    if distance2 < best:
                        best, result = distance2, (i, t, distance2)
        return result

    def contact_point(self, index, t):
        f = self.fibers[index]
        if f.broken or f.retired or f.trimming or f.progress < 1 or f.kind == "cocoon":
            return None
        return lerp(self.position(f.a), self.position(f.b), t)

    def footfall(self, index, t, weight, velocity):
        """Aplica um impulso curto somente aos nós do fio pisado."""
        f = self.fibers[index]
        if f.broken or f.retired or f.trimming:
            return
        for i, share in ((f.a, 1 - t), (f.b, t)):
            n = self.nodes[i]
            if not n.fixed:
                n.vy += min(45, weight * 3 * n.inv_mass) * share
                n.vx += bounded(-velocity.x() * .06, -8, 8) * share
        self.wake()

    def tug_by_paw(self, point, direction, radius, dt):
        contact = self.contact_at(point, radius)
        if contact is None:
            return
        i, t, _ = contact
        f = self.fibers[i]
        for j, share in ((f.a, 1 - t), (f.b, t)):
            n = self.nodes[j]
            if not n.fixed:
                n.vx += bounded(direction.x() * 22, -45, 45) * dt * share
                n.vy += bounded(direction.y() * 22, -45, 45) * dt * share
        self.wake()

    def set_load(self, point, weight, radius, dt):
        self.set_load_points([] if point is None else [point], weight, radius, dt)

    def set_load_points(self, points, weight, radius, dt):
        """Distribui o peso pelos fios sob as patas em apoio."""
        self.rebuild_graph()
        target = {}
        for point in points:
            contact = self.contact_at(point, radius)
            if contact is None:
                continue
            index, t, distance2 = contact
            f = self.fibers[index]
            amount = weight / len(points) * (1 - math.sqrt(distance2) / radius) ** 2
            target[f.a] = target.get(f.a, 0) + amount * (1 - t)
            target[f.b] = target.get(f.b, 0) + amount * t
        for point, mass in self.hanging.values():
            contact = self.contact_at(point, 8)
            if contact is None:
                continue
            index, t, distance2 = contact
            f = self.fibers[index]
            amount = mass * (1 - math.sqrt(distance2) / 8) ** 2
            target[f.a] = target.get(f.a, 0) + amount * (1 - t)
            target[f.b] = target.get(f.b, 0) + amount * t
        blend = 1 - math.exp(-8 * dt)
        updated = {}
        change = 0.0
        for i in self._load.keys() | target.keys():
            old = self._load.get(i, 0)
            value = old + (target.get(i, 0) - old) * blend
            change += abs(value - old)
            if value > .001 and self.nodes[i].active and self.nodes[i].supported:
                updated[i] = value
        self._load = updated
        if change > .001:
            self.wake()

    def physics(self, dt, now):
        self._contact_age += dt
        if self._contact_age >= .05:
            self._contact_grid, self._contact_age = None, 0.0
        if self._sleeping:
            return
        self.rebuild_graph()
        steps = max(1, math.ceil(min(dt, .04) / .020))
        step = min(dt, .04) / steps
        if step <= 0:
            return
        damping = math.exp(-self.DAMPING * step)
        free_damping = math.exp(-.6 * step)
        moving = [n for n in self.nodes if n.active and not n.fixed] + [l.tip for l in self.loose]
        prestress = bounded(self._base_pretension * math.sqrt(CFG["gravity"] / 55), .008, .09)
        max_speed = 0.0
        for _ in range(steps):
            for n in moving:
                n.ax, n.ay = 0.0, CFG["gravity"]
            for i, mass in self._load.items():
                n = self.nodes[i]
                if not n.fixed and n.active:
                    n.ay += CFG["gravity"] * mass * n.inv_mass
            if self._tug:
                i, t = self._tug
                f = self.fibers[i]
                if not f.broken:
                    a, b = self.nodes[f.a], self.nodes[f.b]
                    x, y = a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t
                    vx, vy = a.vx * (1 - t) + b.vx * t, a.vy * (1 - t) + b.vy * t
                    fx, fy = (self._cursor.x() - x) * 100 - vx * 8, (self._cursor.y() - y) * 100 - vy * 8
                    mag = math.hypot(fx, fy)
                    if mag > 900:
                        fx, fy = fx * 900 / mag, fy * 900 / mag
                    for n, weight in ((a, 1 - t), (b, t)):
                        if not n.fixed:
                            n.ax += fx * weight
                            n.ay += fy * weight
            previous = [(n.x, n.y) for n in moving]
            for n in moving:
                drag = damping if n.supported else free_damping
                acceleration = math.hypot(n.ax, n.ay)
                scale = min(1.0, 1200 / acceleration) if acceleration else 1.0
                n.vx = n.vx * drag + n.ax * scale * step
                n.vy = n.vy * drag + n.ay * scale * step
                n.x += n.vx * step
                n.y += n.vy * step

            # Cada fio resiste à extensão. A tensão entra aos poucos depois
            # da ligação, inclusive nos fios que foram reparados.
            constraints = []
            for f in self._links:
                f.bond = min(1.0, f.bond + step / f.bond_seconds)
                strength = f.bond * f.bond * (3 - 2 * f.bond)
                if f.kind == "cocoon":
                    strength *= f.opacity
                if f.temporary:
                    strength *= .65
                if f.trimming:
                    strength *= 1 - .9 * f.trim_progress
                strain = prestress * self.PRESTRAIN[f.kind] * f.pull * strength
                a, b = self.nodes[f.a], self.nodes[f.b]
                goal = f.goal_length or f.length
                rest = (f.length + (goal - f.length) * strength) / (1 + strain)
                compliance = f.length / (self.AXIAL[f.kind] * max(.01, strength) * step * step)
                constraints.append((a, b, rest, compliance, a.inv_mass + b.inv_mass, f.strut))
            for l in self.loose:
                a, b = self.nodes[l.base], l.tip
                compliance = l.length / (75000 * step * step)
                constraints.append((a, b, l.length, compliance, a.inv_mass + b.inv_mass, False))
            impulses = [0.0] * len(constraints)
            for _iteration in range(self.SOLVER_ITERATIONS):
                for j, (a, b, rest, compliance, weight, strut) in enumerate(constraints):
                    if weight <= 0:
                        continue
                    dx, dy = b.x - a.x, b.y - a.y
                    length = math.sqrt(dx * dx + dy * dy)
                    if length < 1e-8 or (length <= rest and impulses[j] == 0 and not strut):
                        continue
                    change = (rest - length - compliance * impulses[j]) / (weight + compliance)
                    impulse = impulses[j] + change if strut else min(0.0, impulses[j] + change)
                    change, impulses[j] = impulse - impulses[j], impulse
                    cx, cy = dx * change / length, dy * change / length
                    a.x -= a.inv_mass * cx
                    a.y -= a.inv_mass * cy
                    b.x += b.inv_mass * cx
                    b.y += b.inv_mass * cy
                for j, (index, t) in self._junctions.items():
                    f = self.fibers[index]
                    if f.broken or f.retired or f.progress < 1:
                        continue
                    n, a, b = self.nodes[j], self.nodes[f.a], self.nodes[f.b]
                    weight = n.inv_mass + (1 - t)**2 * a.inv_mass + t**2 * b.inv_mass
                    if weight <= 0:
                        continue
                    dx = (n.x - ((1 - t) * a.x + t * b.x)) / weight
                    dy = (n.y - ((1 - t) * a.y + t * b.y)) / weight
                    n.x -= n.inv_mass * dx
                    n.y -= n.inv_mass * dy
                    a.x += (1 - t) * a.inv_mass * dx
                    a.y += (1 - t) * a.inv_mass * dy
                    b.x += t * b.inv_mass * dx
                    b.y += t * b.inv_mass * dy
            for n, (old_x, old_y) in zip(moving, previous):
                if n.supported:
                    r = self.screen_rect
                    n.x = bounded(n.x, r.left(), r.right())
                    n.y = bounded(n.y, r.top(), r.bottom())
                n.vx, n.vy = (n.x - old_x) / step, (n.y - old_y) / step
                speed = math.hypot(n.vx, n.vy)
                limit = self.SPEED_LIMIT if n.supported else 1600
                if speed > limit:
                    n.vx, n.vy = n.vx * limit / speed, n.vy * limit / speed
                max_speed = max(max_speed, min(speed, limit))
        bottom = self.screen_rect.bottom() + 60
        fallen = {i for i, n in enumerate(self.nodes) if n.active and not n.fixed and n.y > bottom}
        if fallen:
            for f in self.fibers:
                if not f.retired and (f.a in fallen or f.b in fallen) and (f.progress > 0 or f.broken):
                    f.broken, f.progress = True, 0.0
            for i in fallen:
                n = self.nodes[i]
                n.active = False
                n.x, n.y, n.vx, n.vy = n.rest_x, n.rest_y, 0.0, 0.0
            self.loose = [l for l in self.loose if l.base not in fallen]
            self.repair_after = now + 4
            self.changed()
        surviving = [l for l in self.loose if l.tip.y <= bottom]
        if len(surviving) != len(self.loose):
            self.loose = surviving
            self._graph_dirty = True
        settling = any(f.bond < 1 for f in self._links)
        self._still = self._still + dt if max_speed < .12 and not self._tug and not settling else 0.0
        if self._still > .6:
            self._sleeping = True
        if now >= self._next_view:
            self.ensure_view()
            self._next_view = now + .10
        if now >= self._next_paint:
            positions = tuple((n.x, n.y) for n in self.nodes if n.active)
            moved = (len(positions) != len(self._paint_positions) or any(
                (x - old_x)**2 + (y - old_y)**2 > .16
                for (x, y), (old_x, old_y) in zip(positions, self._paint_positions)))
            if self._paint_dirty or moved or self.loose:
                self.update()
                self._paint_positions = positions
                self._paint_dirty = False
            interval = 1 / 30
            self._next_paint = (self._next_paint + interval *
                                (1 + int((now - self._next_paint) / interval))
                                if self._next_paint else now + interval)

    def ensure_view(self):
        # Apoios ainda sem fio não precisam ampliar a janela transparente.
        points = []
        for i, f in enumerate(self.fibers):
            if f.broken or f.retired or f.progress <= 0:
                continue
            a, b = self.endpoints(i)
            points.extend(((a.x(), a.y()), (b.x(), b.y())))
        points.extend((l.tip.x, l.tip.y) for l in self.loose)
        if not points:
            return
        left = math.floor(min(p[0] for p in points)) - 24
        right = math.ceil(max(p[0] for p in points)) + 24
        top = math.floor(min(p[1] for p in points)) - 24
        bottom = math.ceil(max(p[1] for p in points)) + 24
        needed = QRect(QPoint(left, top), QPoint(right, bottom)).intersected(self.screen_rect)
        if not self.geometry().contains(needed):
            self.setGeometry(self.geometry().united(needed).intersected(self.screen_rect))

    def set_edit_mode(self, enabled):
        self.setWindowFlag(Qt.WindowTransparentForInput, not enabled)
        self.setMouseTracking(enabled)
        self.show()

    def dispose(self):
        if self in WEBS:
            WEBS.remove(self)
        self.close()
        self.deleteLater()

    def mousePressEvent(self, event):
        event.accept() if EDIT_MODE else event.ignore()

    def mouseMoveEvent(self, event):
        event.accept() if EDIT_MODE else event.ignore()

    def mouseReleaseEvent(self, event):
        event.accept() if EDIT_MODE else event.ignore()

    @staticmethod
    def _build_smooth_path(segments, ox, oy):
        """Encadeia segmentos conectados e suaviza os nós internos com curvas quadráticas (quadTo)."""
        path = QPainterPath()
        if not segments:
            return path
        def key(pt):
            return (round(pt[0], 1), round(pt[1], 1))
        adj = {}
        for idx, (a, b) in enumerate(segments):
            ka, kb = key(a), key(b)
            adj.setdefault(ka, []).append((idx, kb, b))
            adj.setdefault(kb, []).append((idx, ka, a))
        used = [False] * len(segments)
        chains = []
        for idx, (a, b) in enumerate(segments):
            if used[idx]:
                continue
            used[idx] = True
            pts = [a, b]
            # Avança a partir da extremidade direita
            cur_k = key(pts[-1])
            while len(adj.get(cur_k, ())) == 2:
                nxt = None
                for e_idx, nk, npt in adj[cur_k]:
                    if not used[e_idx]:
                        nxt = (e_idx, nk, npt)
                        break
                if nxt is None:
                    break
                used[nxt[0]] = True
                pts.append(nxt[2])
                cur_k = nxt[1]
            # Recua a partir da extremidade esquerda
            cur_k = key(pts[0])
            while len(adj.get(cur_k, ())) == 2:
                nxt = None
                for e_idx, nk, npt in adj[cur_k]:
                    if not used[e_idx]:
                        nxt = (e_idx, nk, npt)
                        break
                if nxt is None:
                    break
                used[nxt[0]] = True
                pts.insert(0, nxt[2])
                cur_k = nxt[1]
            chains.append(pts)
        for pts in chains:
            if len(pts) < 3:
                path.moveTo(pts[0][0] - ox, pts[0][1] - oy)
                for pt in pts[1:]:
                    path.lineTo(pt[0] - ox, pt[1] - oy)
            else:
                path.moveTo(pts[0][0] - ox, pts[0][1] - oy)
                mx = (pts[0][0] + pts[1][0]) * 0.5
                my = (pts[0][1] + pts[1][1]) * 0.5
                path.lineTo(mx - ox, my - oy)
                for i in range(1, len(pts) - 1):
                    pc = pts[i]
                    nx = (pc[0] + pts[i + 1][0]) * 0.5
                    ny = (pc[1] + pts[i + 1][1]) * 0.5
                    path.quadTo(pc[0] - ox, pc[1] - oy, nx - ox, ny - oy)
                path.lineTo(pts[-1][0] - ox, pts[-1][1] - oy)
        return path

    def paintEvent(self, event):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(event.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        ox, oy = self.x(), self.y()
        seg_main, seg_lines, seg_support = [], [], []
        seg_temp, seg_reinf, seg_capture, seg_cocoon = [], [], [], {}
        cap_items, drapes, degree = [], [], {}
        prey_segs, prey_partial = {}, []
        working_curves = []
        gscale = min(1.0, CFG["gravity"] / DEFAULT_GRAVITY)
        for i, f in enumerate(self.fibers):
            if f.broken or f.retired or f.progress <= 0:
                continue
            a, b = self.nodes[f.a], self.nodes[f.b]
            if f.trimming:
                start, end = (b, a) if f.reverse else (a, b)
                ax = start.x + (end.x - start.x) * f.trim_progress
                ay = start.y + (end.y - start.y) * f.trim_progress
                bx, by = end.x, end.y
            elif f.progress < 1:
                if f.reverse:
                    a, b = b, a
                if self._working_silk and self._working_silk[0] == i:
                    bx, by = self._working_silk[1].x(), self._working_silk[1].y()
                else:
                    bx = b.x if b.active else b.rest_x
                    by = b.y if b.active else b.rest_y
                    bx, by = a.x + (bx - a.x) * f.progress, a.y + (by - a.y) * f.progress
                ax, ay = a.x, a.y
                if f.prey:
                    prey_partial.append((f.prey, ax, ay, bx, by))
                    continue
                # Fio em construção apresenta folga/catenária antes de ser tensionado.
                working_curves.append((ax, ay, bx, by))
                continue
            else:
                bx, by = b.x, b.y
                ax, ay = a.x, a.y

            if f.progress >= 1 and not f.trimming and f.kind != "cocoon" and not f.temporary:
                degree[f.a] = degree.get(f.a, 0) + 1
                degree[f.b] = degree.get(f.b, 0) + 1
                span = math.hypot(bx - ax, by - ay)
                slack = (f.goal_length or f.length) - span
                if span > 14 and slack > .012 * span:
                    # Fio frouxo cai sob o próprio peso (parábola): folga vira flecha.
                    nx, ny = -(by - ay) / span, (bx - ax) / span
                    if ny < 0:
                        nx, ny = -nx, -ny
                    cap = (.035 * span + 1.0) if f.kind in ("anchor", "frame", "hub") else (.05 * span + 1.5)
                    sag = min(math.sqrt(.375 * span * slack), cap) * abs(ny) * gscale
                    if sag > .9:
                        drapes.append((f.kind, ax, ay, bx, by, nx * sag * 2, ny * sag * 2))
                        if f.kind == "capture":
                            cap_items.append((i, max(1, int((f.design_length or f.length) // 11)),
                                              ax, ay, bx, by, nx * sag * 2, ny * sag * 2))
                        continue

            seg = ((ax, ay), (bx, by))
            if f.kind == "cocoon" and f.prey:
                prey_segs.setdefault(f.prey, []).append((seg, i in self._prey[f.prey].ties if f.prey in self._prey else False))
                continue
            if f.kind == "cocoon":
                alpha = round(f.opacity * 8)
                if alpha <= 0:
                    continue
                seg_cocoon.setdefault(alpha, []).append(seg)
            elif f.temporary:
                seg_temp.append(seg)
            elif f.replaces is not None and f.keep_source:
                seg_reinf.append(seg)
            elif f.kind == "capture":
                seg_capture.append(seg)
                if f.progress >= 1 and not f.trimming:
                    cap_items.append((i, max(1, int((f.design_length or f.length) // 11)),
                                      ax, ay, bx, by, 0.0, 0.0))
            elif f.kind in ("anchor", "frame", "hub"):
                seg_main.append(seg)
            elif f.kind == "support":
                seg_support.append(seg)
            else:
                seg_lines.append(seg)
        for l in self.loose:
            a = self.nodes[l.base]
            seg_lines.append(((a.x, a.y), (l.tip.x, l.tip.y)))
        temporary = self._build_smooth_path(seg_temp, ox, oy)
        reinforced = self._build_smooth_path(seg_reinf, ox, oy)
        grad = QLinearGradient(0, 0, self.width(), self.height())      # luz vinda do canto superior esquerdo
        grad.setColorAt(0.0, QColor(255, 255, 255, 215))
        grad.setColorAt(1.0, QColor(205, 222, 245, 140))
        light = QBrush(grad)
        style = (Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        widths = {"main": (2.3, 1.3), "radius": (1.9, .95), "support": (1.5, .7), "capture": (1.7, .72)}
        p.setBrush(Qt.NoBrush)
        for key, segs in (("support", seg_support), ("radius", seg_lines), ("main", seg_main)):
            path = self._build_smooth_path(segs, ox, oy)
            shadow, main = widths[key]
            p.setPen(QPen(QColor(0, 0, 0, 34), shadow, *style))
            p.drawPath(path)
            p.setPen(QPen(light, main, *style))
            p.drawPath(path)
        for kind, ax, ay, bx, by, dx, dy in drapes:
            key = ("main" if kind in ("anchor", "frame", "hub") else
                   "capture" if kind == "capture" else "support" if kind == "support" else "radius")
            shadow, main = widths[key]
            path = QPainterPath(QPointF(ax - ox, ay - oy))
            path.quadTo((ax + bx) / 2 + dx - ox, (ay + by) / 2 + dy - oy, bx - ox, by - oy)
            p.setPen(QPen(QColor(0, 0, 0, 34), shadow, *style))
            p.drawPath(path)
            p.setPen(QPen(light, main, *style))
            p.drawPath(path)
        for path, color, width in ((temporary, QColor(230, 240, 250, 115), .7),
                                   (reinforced, QColor(255, 255, 255, 190), 1.35)):
            p.setPen(QPen(color, width, *style))
            p.drawPath(path)
        if seg_capture:
            cap_path = self._build_smooth_path(seg_capture, ox, oy)
            for color, width in ((QColor(0, 0, 0, 30), 1.6), (QColor(255, 255, 255, 170), 0.72)):
                p.setPen(QPen(color, width, *style))
                p.drawPath(cap_path)
        # Gotículas viscosas da espiral: posição e tamanho irregulares, mas estáveis (semente = fio).
        p.setPen(Qt.NoPen)
        for i, count, ax, ay, bx, by, cdx, cdy in cap_items:
            rnd = random.Random(i * 7919 + 13)
            for k in range(count):
                t = (k + rnd.uniform(.2, .8)) / count
                u = 1 - t
                gx = u * u * ax + 2 * u * t * ((ax + bx) / 2 + cdx) + t * t * bx - ox
                gy = u * u * ay + 2 * u * t * ((ay + by) / 2 + cdy) + t * t * by - oy
                r = rnd.choice((.62, .8, .95, 1.1, 1.4))
                p.setBrush(QColor(236, 244, 255, rnd.randint(105, 185)))
                p.drawEllipse(QPointF(gx, gy), r, r)
                if r > .9:
                    p.setBrush(QColor(255, 255, 255, 235))
                    p.drawEllipse(QPointF(gx - r * .3, gy - r * .3), r * .3, r * .3)
        # Nós de cola nos cruzamentos (hub, raios com espiral, quadro).
        for index, d in degree.items():
            n = self.nodes[index]
            if d < 3 or not n.active:
                continue
            r = min(1.9, 1.05 + .12 * (d - 3))
            p.setBrush(QColor(0, 0, 0, 30))
            p.drawEllipse(QPointF(n.x - ox, n.y - oy), r + .6, r + .6)
            p.setBrush(QColor(240, 246, 255, 215))
            p.drawEllipse(QPointF(n.x - ox, n.y - oy), r, r)
        if working_curves:
            p.setBrush(Qt.NoBrush)
            for ax, ay, bx, by in working_curves:
                span = math.hypot(bx - ax, by - ay)
                sag = min(22.0, span * 0.14 * (CFG["gravity"] / DEFAULT_GRAVITY))
                mx, my = (ax + bx) * 0.5 - ox, (ay + by) * 0.5 + sag - oy
                wpath = QPainterPath(QPointF(ax - ox, ay - oy))
                wpath.quadTo(mx, my, bx - ox, by - oy)
                for color, width in ((QColor(0, 0, 0, 38), 1.8), (QColor(255, 255, 255, 175), 0.85)):
                    p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.drawPath(wpath)
        for wid, wrap in self._prey.items():                     # casulos de presa: corpo de seda + fios de captura
            segs = prey_segs.get(wid, [])
            partial = [(a, b, c, d) for w2, a, b, c, d in prey_partial if w2 == wid]
            if not segs and not partial:
                continue
            k = wrap.shrink
            fill = QColor(int(244 - 80 * k), int(247 - 88 * k), int(253 - 100 * k))
            line = QColor(int(255 - 55 * k), int(255 - 63 * k), int(255 - 75 * k))
            ring = QPolygonF([QPointF(self.nodes[i].x - ox, self.nodes[i].y - oy) for i in wrap.ring])
            body = QPainterPath()
            body.addPolygon(ring)
            body.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, int(34 * wrap.cover)))
            p.drawPath(body.translated(1.2, 2.2))
            fill.setAlpha(int((228 - 40 * k) * wrap.cover))
            p.setBrush(fill)
            p.setPen(QPen(QColor(110, 120, 140, int(120 * wrap.cover)), .7))
            p.drawPath(body)
            if k > .05:                                              # rugas do casulo murcho
                rnd = random.Random(wid)
                p.setPen(QPen(QColor(90, 80, 70, int(120 * k)), .7))
                cx = sum(q.x() for q in ring) / max(1, ring.count())
                cy = sum(q.y() for q in ring) / max(1, ring.count())
                for _ in range(6):
                    q = ring.at(rnd.randrange(ring.count()))
                    r2 = ring.at(rnd.randrange(ring.count()))
                    p.drawLine(QPointF((q.x() + cx) / 2, (q.y() + cy) / 2), QPointF((r2.x() + cx) / 2, (r2.y() + cy) / 2))
            p.setBrush(Qt.NoBrush)
            for (seg, tie) in segs:
                (ax, ay), (bx, by) = seg
                p.setPen(QPen(QColor(0, 0, 0, 40), (2.4 if tie else 1.7), Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(ax - ox, ay - oy), QPointF(bx - ox, by - oy))
                line.setAlpha(235 if tie else int(225 - 50 * k))
                p.setPen(QPen(line, (1.5 if tie else 1.0 - .25 * k), Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(ax - ox, ay - oy), QPointF(bx - ox, by - oy))
            line.setAlpha(220)
            p.setPen(QPen(line, 1.0, Qt.SolidLine, Qt.RoundCap))
            for ax, ay, bx, by in partial:
                p.drawLine(QPointF(ax - ox, ay - oy), QPointF(bx - ox, by - oy))
        for alpha, segs in seg_cocoon.items():
            path = self._build_smooth_path(segs, ox, oy)
            for color, width in ((QColor(0, 0, 0, round(50 * alpha / 8)), 2.5),
                                 (QColor(255, 248, 230, round(210 * alpha / 8)), 1.35)):
                p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)


def bounded(value, low, high):
    return max(low, min(high, value))


def load_settings():
    store = QSettings("DeskSpider", "DeskSpider")
    for key, low, high in (("scale", 0.3, 1.5), ("idle_seconds", 1, 300),
                           ("thread_speed", 20, 180), ("web_scale", .55, 1.6),
                           ("gravity", 100, 1500)):
        try:
            value = float(store.value(key, CFG[key]))
            if key == "gravity" and store.contains(key) and not store.contains("gravity_model"):
                value *= DEFAULT_GRAVITY / 55
            if math.isfinite(value):
                CFG[key] = bounded(value, low, high)
        except (ValueError, TypeError):
            pass
    if not store.contains("gravity_model"):
        store.setValue("gravity", CFG["gravity"])
        store.setValue("gravity_model", 2)
    for key in ("haul", "web_reaction", "cocoon", "realistic"):
        CFG[key] = store.value(key, CFG[key], type=bool)
    button = store.value("cut_button", CFG["cut_button"], type=str)
    if button in ("left", "middle", "right"):
        CFG["cut_button"] = button


def save_settings():
    store = QSettings("DeskSpider", "DeskSpider")
    for key, value in CFG.items():
        store.setValue(key, value)
    store.setValue("gravity_model", 2)
    store.sync()


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações do Desk Spider")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        def number(low, high, step, decimals, value, suffix):
            box = QDoubleSpinBox(self)
            box.setRange(low, high)
            box.setSingleStep(step)
            box.setDecimals(decimals)
            box.setSuffix(suffix)
            box.setValue(value)
            return box

        self.scale = number(30, 150, 5, 0, CFG["scale"] * 100, " %")
        self.web_scale = number(55, 160, 5, 0, CFG["web_scale"] * 100, " %")
        self.idle = number(1, 300, 1, 0, CFG["idle_seconds"], " s")
        self.speed = number(20, 180, 5, 0, CFG["thread_speed"], " px/s")
        self.gravity = number(100, 1500, 50, 0, CFG["gravity"], " px/s²")
        self.cut_button = QComboBox(self)
        for label, value in (("Meio (roda)", "middle"), ("Direito", "right"), ("Esquerdo", "left")):
            self.cut_button.addItem(label, value)
        self.cut_button.setCurrentIndex(self.cut_button.findData(CFG["cut_button"]))
        form.addRow("Tamanho da aranha", self.scale)
        form.addRow("Tamanho da teia", self.web_scale)
        form.addRow("Mouse parado até puxar", self.idle)
        form.addRow("Velocidade de tecelagem", self.speed)
        form.addRow("Gravidade", self.gravity)
        form.addRow("Botão para cortar", self.cut_button)
        self.haul = QCheckBox("Permitir puxar o cursor")
        self.haul.setChecked(CFG["haul"])
        self.cocoon = QCheckBox("Tecer um mini casulo ao levar o cursor à teia")
        self.cocoon.setChecked(CFG["cocoon"])
        self.reaction = QCheckBox("Tensionar fios ao arrastar com o botão esquerdo")
        self.reaction.setChecked(CFG["web_reaction"])
        self.realistic = QCheckBox("Modo realista de locomoção e exploração")
        self.realistic.setChecked(CFG["realistic"])
        self.realistic.setToolTip("A aranha se apoia nas bordas e na seda, pode cair e reforça "
                                  "os fios exploratórios antes de transportar o cursor.")
        layout.addWidget(self.haul)
        layout.addWidget(self.cocoon)
        layout.addWidget(self.reaction)
        layout.addWidget(self.realistic)
        hint = QLabel("Segure o botão de corte e arraste sobre os fios, inclusive durante a tecelagem. "
                      "A tração usa o botão esquerdo quando ele não é o botão de corte. "
                      "O modo de edição, no menu da bandeja, captura cliques em toda a área retangular da teia.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        return {"scale": self.scale.value() / 100, "web_scale": self.web_scale.value() / 100,
                "idle_seconds": self.idle.value(),
                "thread_speed": self.speed.value(), "haul": self.haul.isChecked(),
                "web_reaction": self.reaction.isChecked(), "gravity": self.gravity.value(),
                "cut_button": self.cut_button.currentData(), "cocoon": self.cocoon.isChecked(),
                "realistic": self.realistic.isChecked()}


def open_settings(parent=None):
    dialog = SettingsDialog(parent)
    begin_ui()
    try:
        result = dialog.exec()
    finally:
        end_ui()
    if result == QDialog.Accepted:
        old_scale, old_realistic = CFG["scale"], CFG["realistic"]
        CFG.update(dialog.values())
        for spider in SPIDERS:
            spider.set_scale(spider.s * CFG["scale"] / old_scale)
            if old_realistic != CFG["realistic"]:
                spider.real.reset(time.perf_counter())
        for web in WEBS:
            web.wake()
        save_settings()


def begin_ui():
    global UI_OPEN
    UI_OPEN += 1


def end_ui():
    global UI_OPEN
    UI_OPEN = max(0, UI_OPEN - 1)
    if UI_OPEN == 0:
        M["moved"] = time.perf_counter()


def guard_menu(menu):
    menu.aboutToShow.connect(begin_ui)
    menu.aboutToHide.connect(end_ui)


def set_edit_mode(enabled):
    global EDIT_MODE
    EDIT_MODE = bool(enabled)
    for web in WEBS:
        web.set_edit_mode(EDIT_MODE)
    for spider in SPIDERS:
        spider.raise_()


def add_edit_action(menu):
    action = menu.addAction("Modo de edição de teias")
    action.setCheckable(True)
    action.setChecked(EDIT_MODE)
    action.toggled.connect(set_edit_mode)


# Locomoção apoiada e fios exploratórios.

@dataclass(eq=False)
class Grip:
    kind: str
    owner: object = None
    index: int = 0
    t: float = 0.0
    xy: QPointF | None = None

    def key(self):
        if self.kind == "edge":
            return ("edge", round(self.xy.x(), 3), round(self.xy.y(), 3))
        return (self.kind, id(self.owner), self.index, round(self.t, 6))

    def point(self):
        if self.kind == "edge":
            return QPointF(self.xy)
        if self.kind == "node":
            return self.owner.position(self.index)
        if self.kind == "fiber":
            f = self.owner.fibers[self.index]
            return lerp(self.owner.position(f.a), self.owner.position(f.b), self.t)
        return self.owner.point(self.t)

    def valid(self):
        if self.kind == "edge":
            return True
        if self.kind == "probe":
            return self.owner.valid()
        w = self.owner
        if w not in WEBS:
            return False
        w.rebuild_graph()
        if self.kind == "node":
            return self.index in w._supported
        f = w.fibers[self.index]
        return (not f.broken and not f.retired and not f.trimming and f.progress >= 1
                and f.kind != "cocoon" and f.a in w._supported)


def node_grip(web, index):
    return Grip("node", web, index)


def fiber_grip(web, index, t):
    f = web.fibers[index]
    if t < .00001:
        return node_grip(web, f.a)
    if t > .99999:
        return node_grip(web, f.b)
    return Grip("fiber", web, index, t)


def edge_grip(point):
    return Grip("edge", xy=QPointF(point))


def probe_grip(probe, t):
    return Grip("probe", probe, t=t)


def screen_corners(r):
    return [QPointF(p) for p in (r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft())]


def nearest_edge(point, r):
    corners = screen_corners(r)
    options = [nearest_on_segment(point, a, b) for a, b in
               zip(corners, corners[1:] + corners[:1])]
    return edge_grip(min(options, key=lambda p: dist(point, p)))


PROBES = []


@dataclass(eq=False)
class Probe:
    start: Grip
    tip: QPointF
    screen: QRect
    last_used: float
    length: float = 1.0
    velocity: QPointF = None
    strong: bool = False
    active: bool = True
    broken: bool = False
    reinforced: float = 0.0
    end: Grip | None = None
    draw_tip: QPointF | None = None
    dragline: bool = False        # fio de segurança: nunca serve de apoio

    def valid(self):
        return not self.broken and self.start.valid() and (self.end is None or self.end.valid())

    def touch(self, now):
        self.last_used = now

    def point(self, t):
        a = self.start.point()
        b = self.end.point() if self.end is not None else self.tip
        p = lerp(a, b, t)
        if self.end is not None:
            p.setY(p.y() + min(20, self.length * .025) * 4 * t * (1 - t))
        return p

    def advance(self, dt, now):
        if not self.valid():
            self.broken = True
            return
        if self.active:
            self.touch(now)
        elif now - self.last_used > (30 if self.strong else 8):
            self.broken = True
        elif self.end is None:
            v = self.velocity or QPointF()
            a = self.start.point()
            v = QPointF(v.x() * math.exp(-.45 * dt),
                        (v.y() + CFG["gravity"] * dt) * math.exp(-.25 * dt))
            p = self.tip + v * dt
            d = p - a
            size = math.hypot(d.x(), d.y())
            if size > self.length and size > 0:
                u = d * (1 / size)
                p = a + u * self.length
                outward = max(0, v.x() * u.x() + v.y() * u.y())
                v -= u * outward
            self.tip, self.velocity, self.draw_tip = p, v, None

    def accepts_load(self, cargo=False):
        if cargo and not self.strong:
            self.broken = True
            return False
        return self.valid()

    def opacity(self, now):
        if self.active:
            return 1.0
        ttl = 30 if self.strong else 8
        return bounded((ttl - (now - self.last_used)) / 2, 0, 1)



# =============================================================================
# Mariposa (presa). Sprites em assets/moth/ (atlas.json + frames/*.png, recortados do sprite sheet).
# =============================================================================
MOTH_DIR = Path(__file__).resolve().parent / "assets" / "moth"
MOTH_FPS = {"voo_asas_batendo": 16, "voo_asas_abertas": 10, "pouso": 10, "repouso_asas_fechadas": 2.5,
            "decolagem": 13, "alerta": 11, "morte_desaparecimento": 6}
MOTH_SCALE = 0.5
MOTHS = []
MOTH = {"mgr": None, "sprites": None, "timer": None, "last": 0.0}


class MothSprites:
    """Quadros da mariposa, com cache por escala e espelhamento (os sprites olham para a direita)."""

    def __init__(self, folder):
        with open(folder / "atlas.json", encoding="utf-8") as fh:
            atlas = json.load(fh)
        self.raw = {name: [QPixmap(str(folder / "frames" / f["file"])) for f in frames]
                    for name, frames in atlas.items()}
        self.cache = {}

    def count(self, name):
        return len(self.raw[name])

    def get(self, name, index, scale, flip):
        key = (name, index, round(scale, 2), flip)
        pm = self.cache.get(key)
        if pm is None:
            src = self.raw[name][index % len(self.raw[name])]
            img = src.toImage()
            if flip:
                img = img.flipped(Qt.Horizontal) if hasattr(img, "flipped") else img.mirrored(True, False)
            pm = QPixmap.fromImage(img).scaledToWidth(max(4, int(src.width() * scale)), Qt.SmoothTransformation)
            self.cache[key] = pm
        return pm


def find_moth(moth_id):
    return next((m for m in MOTHS if m.id == moth_id), None)


class Moth(QWidget):
    """Mariposa: voa de forma errática, pousa nas bordas, fica presa na teia e é caçada pela aranha."""
    SIZE = 170

    def __init__(self, moth_id, pos, expires_at, sprites, scale):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                            Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(self.SIZE, self.SIZE)
        now = time.perf_counter()
        self.id, self.sprites, self.scale, self.expires_at = moth_id, sprites, scale, expires_at
        self.p = QPointF(pos[0], pos[1])
        b = bounds()
        self.heading = math.atan2(b.center().y() - self.p.y(), b.center().x() - self.p.x()) + random.uniform(-.5, .5)
        self.phase = random.uniform(0, math.tau)
        self.state, self.anim, self.loop, self.frame_t, self.anim_done = "fly", "voo_asas_batendo", True, random.random(), False
        self.flip, self.alpha, self.done = math.cos(self.heading) < 0, 1.0, False
        self.target, self.retarget, self.land_at = None, 0.0, now + random.uniform(7, 16)
        self.rest_until, self.alerted, self.web_hit, self.stuck_at, self.state_at = 0.0, False, None, 0.0, now
        self.avoid_web_until = 0.0      # depois de escapar de uma teia, evita teias por um tempo
        self.wrap_s, self.wrap_started, self.wrapper, self.cocoon_until = 7.5, 0.0, None, 0.0
        self.cocoon_angle, self.seed, self.progress = 0.0, random.randrange(1 << 30), 0.0
        self.work_s, self.eaten, self.load_web = 7.5, 0.0, None
        self.wrap, self.web, self.hand, self.vy = None, None, QPointF(self.p), 0.0
        self.cut_next, self.cut_count, self.dry_at, self.last_shrink = 0.0, 0, 0.0, 0.0

    # ---------- estado ----------
    def set_anim(self, name, loop=True):
        if name != self.anim or loop != self.loop:
            self.anim, self.loop, self.frame_t, self.anim_done = name, loop, 0.0, False

    def goto(self, state, anim, loop, now):
        self.state, self.state_at = state, now
        self.set_anim(anim, loop)

    def huntable(self):
        if self.done:
            return False
        age = time.perf_counter() - self.state_at
        if self.state == "cocoon":                       # estoque: a aranha volta para comer
            return age > 12.0
        if self.state == "shriveled":                    # casulo murcho: a aranha volta para cortá-lo
            return age > 2.0
        return self.state in ("stuck", "rest")

    def hand_point(self):
        return self.hand

    def update_load(self):
        """O peso da presa (e depois do casulo) puxa o fio onde ela está pendurada."""
        if self.wrap is not None:                        # fios reais do casulo carregam a massa
            self.release_load()
            return
        mass = {"stuck": 3.0, "wrapping": 3.0 + 6.0 * self.progress,
                "cocoon": 9.0 * (1 - .7 * self.eaten), "feeding": 9.0 * (1 - .7 * self.eaten)}.get(self.state, 0.0)
        hit = self.web_hit
        if hit is not None and mass > 0 and hit[0].fibers[hit[1]].progress >= 1:
            self.load_web = hit[0]
            hit[0].hanging[self.id] = (QPointF(self.p), mass)
        else:
            self.release_load()

    def release_load(self):
        if self.load_web is not None:
            self.load_web.hanging.pop(self.id, None)
            self.load_web = None

    def grip(self):
        """Apoio que a aranha usa para chegar até a presa (fio onde está presa ou a borda onde pousou)."""
        if self.state in ("stuck", "cocoon", "shriveled") and self.web_hit is not None:
            w, i, t = self.web_hit
            f = w.fibers[i]
            return None if f.broken or f.retired or f.progress < 1 else fiber_grip(w, i, t)
        if self.state in ("rest", "cocoon", "shriveled"):
            return nearest_edge(self.p, RealMotion.screen_at(self.p))
        return None

    def kill(self, now, mgr):
        if self.state in ("dying", "leave") or self.done:
            return False
        if self.web_hit is not None:
            mgr.unpin(self.id, 1.0, now)
        mgr.mark_captured(self.id)
        self.web_hit = None
        self.goto("dying", "morte_desaparecimento", False, now)
        return True

    def begin_wrap(self, now, spider, mgr):
        """A aranha alcançou a presa: ela é envolvida por fios reais de captura (casulo)."""
        if self.state not in ("stuck", "rest") or self.done:
            return False
        mgr.mark_captured(self.id)
        self.wrapper, self.progress, self.wrap_started = spider, 0.0, now
        self.wrap_s = random.uniform(6.5, 8.5)
        self.work_s, self.hand, self.wrap, self.web, self.cocoon_angle = self.wrap_s, QPointF(self.p), None, None, 0.0
        if self.web_hit is not None:
            w, i, t = self.web_hit
            f = w.fibers[i]
            a, b = w.position(f.a), w.position(f.b)
            self.cocoon_angle = math.atan2(b.y() - a.y(), b.x() - a.x())
            wrap = w.make_prey_cocoon(self.p, self.cocoon_angle, self.scale / .5, (i, t))
            if wrap is not None:
                self.wrap, self.web = wrap, w
                w.prey_mass(wrap, .2)
                self.release_load()
        self.goto("wrapping", "alerta", True, now)
        return True

    def begin_feed(self, now, spider):
        """A aranha volta e consome a presa: o casulo vai ficando murcho."""
        if self.state != "cocoon" or self.eaten >= 1.0:
            return False
        self.wrapper, self.work_s = spider, max(2.0, 9.0 * (1.0 - self.eaten))
        self.goto("feeding", "repouso_asas_fechadas", False, now)
        return True

    def begin_cut(self, now, spider):
        """Casulo murcho: a aranha corta os laços para despachá-lo."""
        if self.state != "shriveled":
            return False
        self.wrapper, self.work_s, self.cut_next, self.cut_count = spider, 6.0, now + 1.0, 0
        self.goto("cutting", "repouso_asas_fechadas", False, now)
        return True

    def begin_leave(self, now):
        if self.state in ("dying", "leave", "stuck", "wrapping", "cocoon", "eaten", "drop", "feeding",
                          "shriveled", "cutting", "falling"):
            return
        self.goto("leave", "voo_asas_batendo", True, now)

    # ---------- quadro a quadro ----------
    def threat(self, radius):
        for sp in SPIDERS:
            if sp.state != "drag" and dist(sp.p, self.p) < radius:
                return sp
        return None

    def pick_target(self):
        b = bounds()
        if WEBS and time.perf_counter() > self.avoid_web_until and random.random() < .6:   # mariposas se enrolam em teias
            w = random.choice(WEBS)
            hub = w.position(w.hub_id)
            return QPointF(hub.x() + random.uniform(-60, 60), hub.y() + random.uniform(-60, 60))
        return QPointF(random.uniform(b.left() + 60, b.right() - 60), random.uniform(b.top() + 60, b.bottom() - 60))

    def steer(self, goal, speed, dt, turn=2.4):
        want = math.atan2(goal.y() - self.p.y(), goal.x() - self.p.x())
        diff = wrap(want - self.heading)
        self.heading += bounded(diff, -turn * dt, turn * dt)
        self.p = self.p + rot(speed * dt, 0, self.heading)
        self.flip = math.cos(self.heading) < 0

    def clamp(self):
        b, m = bounds(), 18
        self.p = QPointF(bounded(self.p.x(), b.left() + m, b.right() - m), bounded(self.p.y(), b.top() + m, b.bottom() - m))

    def tick(self, now, dt, mgr):
        self.frame_t += dt
        st = self.state
        if st == "fly":
            self.step_fly(now, dt, mgr)
        elif st == "approach":
            self.steer(self.target, 70, dt, 3.0)
            self.p = QPointF(self.p.x(), self.p.y() + math.sin(now * 9 + self.phase) * 10 * dt)
            if dist(self.p, self.target) < 7:
                self.p = QPointF(self.target)
                self.goto("landing", "pouso", False, now)
        elif st == "landing":
            if self.anim_done:
                self.goto("rest", "repouso_asas_fechadas", True, now)
                self.rest_until, self.alerted = now + random.uniform(7, 18), False
        elif st == "rest":
            sp = self.threat(85)
            if sp is None:
                self.alerted = False
            elif not self.alerted:
                self.alerted = True
                if random.random() < .65:                  # às vezes não percebe a aranha
                    self.goto("alert", "alerta", False, now)
            if st == "rest" and self.state == "rest" and now > self.rest_until:
                self.goto("takeoff", "decolagem", False, now)
        elif st == "alert":
            if self.anim_done:
                self.goto("takeoff", "decolagem", False, now)
        elif st == "takeoff":
            self.p = QPointF(self.p.x(), self.p.y() - 14 * dt)
            if self.anim_done:
                self.state, self.land_at, self.target = "fly", now + random.uniform(9, 20), None
                self.set_anim("voo_asas_batendo", True)
        elif st == "stuck":
            self.step_stuck(now, dt, mgr)
        elif st in ("wrapping", "cocoon", "feeding", "shriveled", "cutting", "falling"):
            self.step_wrapped(now, dt)
        elif st == "drop":                                    # sem fio: cai e só some ao sair da margem da tela
            self.vy += 520 * dt
            self.p = QPointF(self.p.x(), self.p.y() + self.vy * dt)
            if self.p.y() > bounds().bottom() + 70:
                self.done = True
        elif st == "dying":
            if self.anim_done:
                self.done = True
        elif st == "leave":
            self.steer(QPointF(self.p.x() + 80, self.p.y() - 600), 220, dt, 1.0)
            self.alpha = max(0.0, self.alpha - dt / 1.4)
            if self.alpha <= 0:
                self.done = True
        self.update_load()
        if st not in ("dying", "leave", "wrapping", "cocoon", "eaten", "drop", "feeding", "shriveled", "cutting", "falling"):
            self.clamp()
            mgr.set_state(self.id, (self.p.x(), self.p.y()))
        count = self.sprites.count(self.anim)
        idx = int(self.frame_t * MOTH_FPS[self.anim])
        if not self.loop and idx >= count:
            self.anim_done = True
        self.move(int(self.p.x() - self.SIZE / 2), int(self.p.y() - self.SIZE / 2))
        self.update()

    def step_fly(self, now, dt, mgr):
        if self.target is None or dist(self.p, self.target) < 30 or now > self.retarget:
            self.target = self.pick_target()
            self.retarget = now + random.uniform(3, 7)
        wobble = math.sin(now * 3.1 + self.phase) * .9
        self.heading += wobble * dt
        speed = 85 + 28 * math.sin(now * 2.3 + self.phase)
        self.steer(self.target, speed, dt)
        self.p = QPointF(self.p.x(), self.p.y() + math.sin(now * 11 + self.phase) * 16 * dt)   # revoada
        if now > self.land_at and WEBS and random.random() < .5:
            self.land_at = now + random.uniform(6, 12)           # desta vez prefere seguir rumo à teia
        elif now > self.land_at:
            b = RealMotion.screen_at(self.p)
            edge = nearest_edge(self.p, b).point()
            inward = QPointF(b.center().x() - edge.x(), b.center().y() - edge.y())
            n = math.hypot(inward.x(), inward.y()) or 1.0
            self.target = edge + QPointF(inward.x() / n * 24, inward.y() / n * 24)
            self.state, self.state_at = "approach", now
        for w in (WEBS if now > self.avoid_web_until else ()):   # esbarrou num fio: fica preso
            hit = w.contact_at(self.p, 5)
            if hit is not None and random.random() < .9:
                self.stick(now, w, hit[0], hit[1], mgr)
                return

    def step_wrapped(self, now, dt):
        """Ciclo do casulo: enrolar -> pendurado -> comida (murcha) -> aranha corta os laços -> cai da tela."""
        st, web, wrap = self.state, self.web, self.wrap
        if wrap is not None:
            if wrap.id not in web._prey:                       # os fios saíram da tela: terminou
                self.done = True
                return
            self.p = web.prey_center(wrap)
        elif self.web_hit is not None:
            w, i, t = self.web_hit
            f = w.fibers[i]
            if f.broken or f.retired or f.progress < 1:        # o fio sumiu: o embrulho cai
                self.web_hit, self.vy = None, 0.0
                self.goto("drop", self.anim, self.loop, now)
                return
            self.p = lerp(w.position(f.a), w.position(f.b), t)
        if st == "wrapping":
            if wrap is not None:
                self.hand = web.lay_prey(wrap, dt * wrap.total / self.wrap_s)
                self.progress = wrap.cover
                web.prey_mass(wrap, .2 + .8 * self.progress)
            else:
                self.progress = min(1.0, (now - self.wrap_started) / self.wrap_s)
                self.hand = QPointF(self.p)
                shake = (1.0 - self.progress) * 1.3
                self.p = self.p + QPointF(math.sin(now * 23) * shake, math.cos(now * 19) * shake * .8)
            self.frame_t -= dt * self.progress                # as batidas ficam cada vez mais lentas
            if self.progress >= 1.0 or self.wrapper is None:
                self.progress, self.wrapper = 1.0, None
                self.dry_at = now + 90.0                      # sem ninguém por perto, seca sozinho
                self.goto("cocoon", "repouso_asas_fechadas", False, now)
        elif st == "cocoon":
            if now > self.dry_at:
                self.eaten = min(1.0, self.eaten + dt / 30.0)
                self.apply_shrink(web, wrap)
                if self.eaten >= 1.0:
                    self.goto("shriveled", "repouso_asas_fechadas", False, now)
        elif st == "feeding":
            sp = self.wrapper
            if sp is None or sp.state != "wrap":               # ela foi interrompida: o resto fica
                self.wrapper = None
                self.goto("cocoon", "repouso_asas_fechadas", False, now)
                self.state_at = now - 12.0
                return
            self.hand = QPointF(self.p)
            self.eaten = min(1.0, self.eaten + dt / 9.0)
            self.apply_shrink(web, wrap)
            if self.eaten >= 1.0:                              # consumida: casulo murcho; segue direto para cortar
                self.goto("shriveled", "repouso_asas_fechadas", False, now)
                self.begin_cut(now, sp)
        elif st == "shriveled":
            self.hand = QPointF(self.p)
        elif st == "cutting":
            sp = self.wrapper
            if sp is None or sp.state != "wrap":               # interrompida: volta a ficar pendurado, murcho
                self.wrapper = None
                self.goto("shriveled", "repouso_asas_fechadas", False, now)
                return
            if now >= self.cut_next:
                if wrap is not None:
                    point = web.cut_prey_tie(wrap, now)
                    if point is None:
                        self.wrapper = None
                        self.goto("falling", "repouso_asas_fechadas", False, now)
                    else:
                        self.hand, self.cut_next = point, now + 1.5
                else:                                          # sem fios reais (pousada na borda): solta da parede
                    self.cut_count += 1
                    self.hand, self.cut_next = QPointF(self.p), now + 1.3
                    if self.cut_count >= 2:
                        self.wrapper, self.vy = None, 0.0
                        self.goto("drop", self.anim, self.loop, now)
        else:                                                  # falling: os fios caem; some só ao sair da margem
            self.hand = QPointF(self.p)

    def apply_shrink(self, web, wrap):
        if wrap is not None and abs(self.eaten - self.last_shrink) > .03:
            self.last_shrink = self.eaten
            web.shrivel_prey(wrap, self.eaten)

    def draw_cocoon(self, p, progress):
        """Casulo desenhado só quando a presa está numa borda (sem fios de teia por perto)."""
        c = self.SIZE / 2
        ref = self.sprites.get("repouso_asas_fechadas", 0, self.scale, False)
        shrink = 1.0 - .5 * self.eaten
        a = max(13.0, ref.width() * .66) * (.5 + .5 * progress) * shrink
        b = max(7.5, ref.width() * .27) * (.55 + .45 * progress) * shrink
        p.save()
        p.translate(c, c)
        p.rotate(math.degrees(self.cocoon_angle))
        body = QPainterPath()
        body.moveTo(-a, 0)
        body.cubicTo(-a * .55, -b * 1.3, a * .45, -b * 1.35, a, 0)
        body.cubicTo(a * .45, b * 1.25, -a * .6, b * 1.3, -a, 0)
        k = progress
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int(42 * k)))
        p.drawPath(body.translated(1.5, 2.8))
        g = QLinearGradient(0, -b, 0, b)
        g.setColorAt(0.0, QColor(252, 252, 255, int(242 * k)))
        g.setColorAt(1.0, QColor(168, 180, 202, int(242 * k)))
        p.setBrush(g)
        p.setPen(QPen(QColor(125, 138, 160, int(115 * k)), .7))
        p.drawPath(body)
        if self.eaten > 0:                                    # murcho: escurece e enruga
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(110, 96, 82, int(110 * self.eaten)))
            p.drawPath(body)
        rnd = random.Random(self.seed)
        for _ in range(int(5 + 22 * k)):
            x = rnd.uniform(-a * .88, a * .88)
            h = b * 1.25 * math.sqrt(max(.04, 1 - (x / a) ** 2))
            skew = rnd.uniform(-a * .32, a * .32)
            strand = QPainterPath(QPointF(x, -h))
            strand.quadTo(x + skew * .6 + rnd.uniform(-2, 2), rnd.uniform(-b * .2, b * .2), x + skew, h)
            p.setPen(QPen(QColor(255, 255, 255, int(rnd.randint(120, 225) * k)), rnd.choice((.6, .75, .9, 1.1))))
            p.drawPath(strand)
        p.restore()

    def stick(self, now, web, index, t, mgr):
        self.web_hit, self.stuck_at = (web, index, t), now
        mgr.pin(self.id)
        self.goto("stuck", "alerta", True, now)

    def step_stuck(self, now, dt, mgr):
        w, i, t = self.web_hit
        f = w.fibers[i]
        if f.broken or f.retired or f.progress < 1:          # o fio se foi: solta e voa
            mgr.unpin(self.id, 15.0, now)
            self.web_hit = None
            self.goto("takeoff", "decolagem", False, now)
            return
        base = lerp(w.position(f.a), w.position(f.b), t)
        self.p = base + QPointF(math.sin(now * 23) * 1.3, math.cos(now * 19) * 1.0)
        if int(now * 2) != int((now - dt) * 2):               # debate-se e balança a teia
            n = w.nodes[f.a]
            n.vx += random.uniform(-14, 14)
            n.vy += random.uniform(-14, 14)
            if hasattr(w, "wake"):
                w.wake()
        if now - self.stuck_at > 26:                          # ninguém veio: ela se solta e rompe o fio
            w.break_at(i, t, now)
            mgr.unpin(self.id, 15.0, now)
            self.web_hit, self.avoid_web_until = None, now + 25.0
            self.goto("takeoff", "decolagem", False, now)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(self.alpha)
        count = self.sprites.count(self.anim)
        idx = int(self.frame_t * MOTH_FPS[self.anim])
        idx = idx % count if self.loop else min(idx, count - 1)
        if self.state in ("wrapping", "cocoon", "feeding", "shriveled", "cutting", "falling"):
            if self.wrapper is not None and self.state in ("wrapping", "feeding", "cutting"):   # seda lançada pela aranha
                end = self.wrapper.spinneret_pos() - QPointF(self.x(), self.y())
                tip = self.hand - QPointF(self.x(), self.y())
                p.setPen(QPen(QColor(255, 255, 255, 200), .9))
                for k in range(2):
                    off = math.sin(time.perf_counter() * 7 + k * 2.1) * 3
                    p.drawLine(QPointF(end.x() + off, end.y() - off), tip)
            if self.wrap is not None:
                if self.state == "wrapping" and self.progress < .78:    # a presa some sob os fios reais
                    p.setOpacity(self.alpha * (1.0 - self.progress / .78))
                    pm = self.sprites.get(self.anim, idx, self.scale, self.flip)
                    p.drawPixmap(int(self.SIZE / 2 - pm.width() / 2), int(self.SIZE / 2 - pm.height() / 2), pm)
                return
            hide = (0.12 + 0.88 * (1.0 - self.progress)) if self.state == "wrapping" else 0.0
            p.setOpacity(self.alpha * hide)
            pm = self.sprites.get(self.anim, idx if self.state == "wrapping" else 0, self.scale, self.flip)
            p.drawPixmap(int(self.SIZE / 2 - pm.width() / 2), int(self.SIZE / 2 - pm.height() / 2), pm)
            p.setOpacity(self.alpha)
            self.draw_cocoon(p, self.progress)
            return
        if self.state == "drop":
            self.draw_cocoon(p, 1.0)
            return
        pm = self.sprites.get(self.anim, idx, self.scale, self.flip)
        p.drawPixmap(int(self.SIZE / 2 - pm.width() / 2), int(self.SIZE / 2 - pm.height() / 2), pm)

def edge_spawn():
    b = bounds()
    e = random.randrange(4)
    if e == 0:
        return (b.left() + 6.0, random.uniform(b.top() + 60, b.bottom() - 60))
    if e == 1:
        return (b.right() - 6.0, random.uniform(b.top() + 60, b.bottom() - 60))
    if e == 2:
        return (random.uniform(b.left() + 60, b.right() - 60), b.top() + 6.0)
    return (random.uniform(b.left() + 60, b.right() - 60), b.bottom() - 6.0)


def moth_step(now, dt):
    mgr, sprites = MOTH["mgr"], MOTH["sprites"]
    if mgr is None:
        return
    idle = system_idle_seconds()
    if idle is None:
        idle = max(0.0, now - M["moved"])
    snaps = mgr.update(now, dt, idle)
    live = {sn.fly_id for sn in snaps}
    known = {m.id for m in MOTHS}
    for sn in snaps:
        if sn.fly_id not in known:
            m = Moth(sn.fly_id, sn.pos, sn.expires_at or now + 60, sprites, MOTH_SCALE * random.uniform(.85, 1.15))
            MOTHS.append(m)
            m.show()
    for m in list(MOTHS):
        if m.id not in live and m.state not in ("dying", "leave"):
            m.begin_leave(now)
        m.tick(now, dt, mgr)
        if m.done:
            m.release_load()
            MOTHS.remove(m)
            m.close()
            m.deleteLater()


def spawn_moth():
    mgr = MOTH["mgr"]
    if mgr is not None:
        mgr.spawn_now(time.perf_counter())


def setup_moths():
    if not COGNITION_AVAILABLE or not (MOTH_DIR / "atlas.json").exists():
        return False
    MOTH["sprites"] = MothSprites(MOTH_DIR)
    b = bounds()
    cfg = MothsConfig(window_s=60.0, max_flies=2, max_per_idle_window=4, spawn_interval_s=10.0, fly_ttl_s=70.0,
                      disperse_duration_s=1.5, bounds=(float(b.left()), float(b.top()), float(b.right()), float(b.bottom())),
                      margin_px=24.0)
    MOTH["mgr"] = MothsManager(cfg)
    MOTH["mgr"].spawn_provider = edge_spawn
    return True


class ProbeLayer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                            Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.items = []
        self.now = 0.0

    def sync(self, items, screen, now):
        self.items, self.now = items, now
        if not items:
            self.hide()
            return
        if self.geometry() != screen:
            self.setGeometry(screen)
        if not self.isVisible():
            self.show()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(-self.geometry().x(), -self.geometry().y())
        for probe in self.items:
            if not probe.valid():
                continue
            alpha = probe.opacity(self.now)
            def stroke(lo, hi, width, opacity):
                path = QPainterPath(probe.point(lo))
                for j in range(1, 13):
                    t = lo + (hi - lo) * j / 12
                    q = probe.draw_tip if t == 1 and probe.draw_tip is not None else probe.point(t)
                    path.lineTo(q)
                p.setPen(QPen(QColor(232, 236, 238, round(190 * alpha * opacity)),
                              width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)
            stroke(0, 1, 1.6 if probe.strong else .8, 1 if probe.strong else .7)
            if not probe.strong and probe.reinforced > 0:
                stroke(1 - probe.reinforced, 1, 1.7, 1)


class GripGraph:
    """Rotas contínuas por bordas, fios da rede e fios exploratórios."""
    def __init__(self, screen, light=True):
        self.screen, self.light = screen, light
        self.refs, self.edges = {}, {}
        self.corners = [edge_grip(p) for p in screen_corners(screen)]
        for c in self.corners:
            self.add(c)
        for a, b in zip(self.corners, self.corners[1:] + self.corners[:1]):
            self.link(a, b)
        for w in WEBS:
            if w.screen_rect != screen:
                continue
            w.rebuild_graph()
            for i in w._link_ids:
                f = w.fibers[i]
                if f.kind == "cocoon" or f.trimming or f.a not in w._supported:
                    continue
                a, b = node_grip(w, f.a), node_grip(w, f.b)
                self.link(a, b)
            for i in w.anchors:
                a = node_grip(w, i)
                if a.valid():
                    self.link(a, nearest_edge(a.point(), screen))
        for probe in PROBES:
            if (probe.dragline or probe.screen != screen or not probe.valid() or
                    not light and not probe.strong):
                continue
            parts = [probe_grip(probe, j / 8) for j in range(9)]
            self.link(probe.start, parts[0])
            for a, b in zip(parts, parts[1:]):
                self.link(a, b)
            if probe.end is not None:
                self.link(parts[-1], probe.end)

    def add(self, a):
        k = a.key()
        if k in self.refs:
            return k
        self.refs[k], self.edges[k] = a, {}
        if a.kind == "edge":
            p = a.point()
            for c, d in zip(self.corners, self.corners[1:] + self.corners[:1]):
                if dist(p, nearest_on_segment(p, c.point(), d.point())) < .01:
                    self.link(a, c)
                    self.link(a, d)
        elif a.kind == "fiber":
            f = a.owner.fibers[a.index]
            self.link(a, node_grip(a.owner, f.a))
            self.link(a, node_grip(a.owner, f.b))
        return k

    def link(self, a, b):
        ka, kb = self.add(a), self.add(b)
        if ka != kb:
            length = max(.001, dist(a.point(), b.point()))
            self.edges[ka][kb] = length
            self.edges[kb][ka] = length

    def insert(self, a):
        k = a.key()
        if k in self.refs:
            return k
        self.add(a)
        if a.kind == "edge":
            p = a.point()
            for c, d in zip(self.corners, self.corners[1:] + self.corners[:1]):
                if dist(p, nearest_on_segment(p, c.point(), d.point())) < .01:
                    self.link(a, c)
                    self.link(a, d)
        elif a.kind == "fiber":
            f = a.owner.fibers[a.index]
            self.link(a, node_grip(a.owner, f.a))
            self.link(a, node_grip(a.owner, f.b))
        elif a.kind == "probe" and (self.light or a.owner.strong):
            low = math.floor(a.t * 8) / 8
            high = min(1, low + 1 / 8)
            for t in (low, high):
                self.link(a, probe_grip(a.owner, t))
        return k

    def route(self, start, goal):
        if start is None or goal is None or not start.valid() or not goal.valid():
            return None
        if not self.light and any(g.kind == "probe" and not g.owner.strong for g in (start, goal)):
            return None
        first, last = self.insert(start), self.insert(goal)
        queue, costs, prev = [(0, first)], {first: 0}, {}
        while queue:
            cost, key = heapq.heappop(queue)
            if cost > costs[key]:
                continue
            if key == last:
                path = [self.refs[key]]
                while key != first:
                    key = prev[key]
                    path.append(self.refs[key])
                return list(reversed(path))
            for other, weight in self.edges[key].items():
                d = cost + weight
                if d < costs.get(other, float("inf")):
                    costs[other], prev[other] = d, key
                    heapq.heappush(queue, (d, other))
        return None


class PendulumState:
    """Integrador de pêndulo explícito para balanço com ou sem carga (cursor)."""
    def __init__(self, pivot: QPointF, length: float, theta: float = 0.0, omega: float = 0.0):
        self.pivot = QPointF(pivot)
        self.length = max(12.0, float(length))
        self.theta = float(theta)
        self.omega = float(omega)

    def sync_from_point(self, point: QPointF):
        dx = point.x() - self.pivot.x()
        dy = point.y() - self.pivot.y()
        self.length = max(12.0, math.hypot(dx, dy))
        self.theta = math.atan2(dx, max(1e-3, dy))

    def step(self, dt: float, gravity: float, cargo_mass: float = 0.0,
             drive_torque: float = 0.0, damping: float = 0.35) -> QPointF:
        effective_g = gravity * (1.0 + 0.35 * cargo_mass)
        alpha = (-(effective_g / self.length) * math.sin(self.theta)
                 - damping * self.omega + drive_torque)
        self.omega += alpha * dt
        self.theta = wrap(self.theta + self.omega * dt)
        return QPointF(self.pivot.x() + self.length * math.sin(self.theta),
                       self.pivot.y() + self.length * math.cos(self.theta))


class RealMotion:
    """Controla o apoio, a queda, a exploração e o transporte de uma aranha."""
    def __init__(self, spider):
        self.sp = spider
        self.probes = []
        self.layer = None
        self.phase, self.pose = "check", "walk"
        self.screen = self.screen_at(spider.p)
        self.path, self.goal, self.action = [], None, None
        self.rope, self.aim, self.work_web = None, None, None
        self.dragline = None
        self.delivery = None
        self.survey_goal = None
        self.v, self.t = QPointF(), 0.0
        self.next_plan, self.started = 0.0, 0.0
        self.fear_until, self.fear_cool = 0.0, 0.0
        self.sleep_duration = None
        self.carrying = False
        self.cut_previous = None
        self.next_layer = 0.0
        self.pendulum = None
        self.dragline = None
        self.dragline_max_stretch = 1.65
        self.arrest = None
        self.attach = None
        self.watch_until = 0.0

    def tol(self, extra=0.0):
        """Folga máxima entre o centro do corpo e o fio/borda que a segura."""
        return 10 + 3 * self.sp.s + extra

    def hold(self, dt):
        """Parada, ela fica presa ao apoio e acompanha o fio quando ele balança."""
        sp = self.sp
        g = self.attach
        if g is None or not g.valid() or dist(sp.p, self.center(g)) > self.tol(8):
            g = self.attach = self.support(sp.p, self.tol())
        if g is not None:
            sp.p = lerp(sp.p, self.center(g), min(1.0, 12 * dt))

    @staticmethod
    def screen_at(point):
        sc = QGuiApplication.screenAt(point.toPoint()) or QGuiApplication.primaryScreen()
        return area(sc)

    def _body_margin(self):
        return max(18.0, 48.0 * self.sp.s)

    def center(self, grip):
        p, r = grip.point(), self.screen
        m = self._body_margin()
        return QPointF(bounded(p.x(), r.left() + m, r.right() - m),
                       bounded(p.y(), r.top() + m, r.bottom() - m))

    def body_point(self, p):
        """Ponto mais próximo de p onde o centro do corpo pode ficar (respeita a margem das bordas)."""
        r, m = self.screen, self._body_margin()
        return QPointF(bounded(p.x(), r.left() + m, r.right() - m),
                       bounded(p.y(), r.top() + m, r.bottom() - m))

    def support(self, p, radius=14, light=True):
        candidates = [nearest_edge(p, self.screen)]
        for w in WEBS:
            if w.screen_rect != self.screen:
                continue
            hit = w.contact_at(p, radius + 1)
            if hit is not None:
                i, t, _ = hit
                candidates.append(fiber_grip(w, i, t))
        for probe in PROBES:
            if (probe.dragline or probe.screen != self.screen or not probe.valid() or
                    not light and not probe.strong):
                continue
            best = None
            for j in range(8):
                a, b = probe.point(j / 8), probe.point((j + 1) / 8)
                q = nearest_on_segment(p, a, b)
                d = dist(p, q)
                if best is None or d < best[0]:
                    dx, dy = b.x() - a.x(), b.y() - a.y()
                    u = bounded(((q.x() - a.x()) * dx + (q.y() - a.y()) * dy) /
                                max(.001, dx * dx + dy * dy), 0, 1)
                    best = (d, (j + u) / 8)
            if best and best[0] <= radius:
                candidates.append(probe_grip(probe, best[1]))
        best = min(candidates, key=lambda g: dist(p, self.center(g)))
        return best if dist(p, self.center(best)) <= radius else None

    def foot_support(self, p, radius):
        """Ponto de seda ou borda realmente tocável por uma pata (distância até o fio, sem margem de corpo)."""
        best, best_d = None, radius
        edge = nearest_edge(p, self.screen)
        d = dist(p, edge.point())
        if d <= best_d:
            best, best_d = edge, d
        for w in WEBS:
            if w.screen_rect != self.screen:
                continue
            hit = w.contact_at(p, radius)
            if hit is not None:
                i, t, _ = hit
                g = fiber_grip(w, i, t)
                d = dist(p, g.point())
                if d <= best_d:
                    best, best_d = g, d
        for probe in PROBES:
            if probe.dragline or probe.screen != self.screen or not probe.valid():
                continue
            for j in range(17):
                q = probe.point(j / 16)
                d = dist(p, q)
                if d <= best_d:
                    best, best_d = probe_grip(probe, j / 16), d
        return best

    def tangent(self, grip):
        """Direção (unitária) da linha de apoio: borda, fio da teia ou corda."""
        if grip.kind == "edge":
            p, r = grip.point(), self.screen
            vertical = abs(p.x() - r.left()) < 1.5 or abs(p.x() - r.right()) < 1.5
            return QPointF(0, 1) if vertical else QPointF(1, 0)
        if grip.kind == "fiber":
            w = grip.owner
            f = w.fibers[grip.index]
            a, b = w.position(f.a), w.position(f.b)
        elif grip.kind == "probe":
            a, b = grip.owner.point(max(0.0, grip.t - .06)), grip.owner.point(min(1.0, grip.t + .06))
        else:
            return None
        n = dist(a, b)
        return None if n < 1e-3 else QPointF((b.x() - a.x()) / n, (b.y() - a.y()) / n)

    def ideal_foot(self, leg, destination, lead, heading):
        """Numa linha de apoio, as 8 patas se distribuem ao longo dela (frente à frente, trás atrás)."""
        g, s = self.attach, self.sp.s
        if g is None or self.phase == "work" or not g.valid():
            return destination
        tan = self.tangent(g)
        if tan is None:
            return destination
        fwd = rot(1, 0, heading)
        if tan.x() * fwd.x() + tan.y() * fwd.y() < 0:
            tan = QPointF(-tan.x(), -tan.y())
        offset = (30, 12, -9, -27)[leg.k] * s + (2.5 if leg.side > 0 else -2.5) * s
        offset += lead.x() * tan.x() + lead.y() * tan.y()
        return g.point() + tan * offset

    def leg_target(self, leg, ideal):
        """Alvo de pouso: só em seda ou borda que a pata alcance. Sem alvo, a pata não pousa."""
        sp, s = self.sp, self.sp.s
        r = self.screen
        ideal = QPointF(bounded(ideal.x(), r.left(), r.right()), bounded(ideal.y(), r.top(), r.bottom()))
        hip = sp.hip_pos(leg) + sp.pose_shift
        dz = sp.body_height * s * HEIGHT_PROJECTION
        full = (FEMUR + TIBIA) * s * LEN[leg.k] * .95
        reach = math.sqrt(max(1.0, full * full - dz * dz))
        for radius in (7 + 7 * s, 14 + 12 * s, 24 + 20 * s):
            grip = self.foot_support(ideal, radius)
            if grip is not None and dist(hip, grip.point()) <= reach:
                return grip
        return None

    def own_contact(self, p, radius=16):
        best = None
        for w in self.sp.webs:
            hit = w.contact_at(p, radius)
            if hit is not None and (best is None or hit[2] < best[0]):
                i, t, d = hit
                if not w.fibers[i].temporary:
                    best = d, fiber_grip(w, i, t)
        return None if best is None else best[1]

    def cocoon_support(self, p, radius=20):
        # Durante a construção, os fios já presos do casulo também servem de apoio.
        w = self.sp.cocoon_web
        if w not in self.sp.webs:
            return False
        for c in w._cocoons.values():
            if c.dissolve_at is not None or w.fibers[c.fibers[0]].progress < 1:
                continue
            for i in c.fibers:
                ends = w.endpoints(i)
                if ends is not None and dist(p, nearest_on_segment(p, *ends)) <= radius:
                    return True
        return False

    def home(self):
        options = []
        for w in self.sp.webs:
            i = w.catch_node()
            if i is not None:
                options.append((dist(self.sp.p, w.position(i)), node_grip(w, i)))
        return min(options, key=lambda x: x[0])[1] if options else None

    def phase_to(self, phase, now, visual=None):
        self.phase, self.started = phase, now
        if visual is None:
            visual = {"check": "real_idle", "idle": "real_idle", "travel": "real_walk",
                      "fall": "real_fall", "rise": "real_rise", "swing": "real_swing",
                      "reinforce": "real_reinforce", "descend": "real_descend",
                      "climbback": "real_descend", "settle": "real_carry",
                      "sleep": "sleep"}.get(phase, "real_idle")
        if self.sp.state != visual:
            self.sp.go(visual, now, 1e9)

    def _is_edge_wrap(self, prev_cur, cur):
        r = self.screen
        jump_y = abs(cur.y() - prev_cur.y()) > r.height() * 0.65
        crossed_vertical = (prev_cur.y() <= r.top() + 8 and cur.y() >= r.bottom() - 8) or (
            prev_cur.y() >= r.bottom() - 8 and cur.y() <= r.top() + 8
        )
        return jump_y and crossed_vertical

    def guard_haul_cursor(self, prev_cur, cur):
        if not self.carrying:
            return True
        if self._is_edge_wrap(prev_cur, cur):
            # Reancora após o salto da borda superior em vez de soltar o mouse
            self.sp.cset = QPointF(cur)
            self.sp.tether_pos = QPointF(cur)
            M["pos"] = QPointF(cur)
            return True
        return dist(cur, self.sp.cset) <= 12

    def reset(self, now):
        if M["owner"] is self.sp:
            M["owner"], M["moved"], M["armed"] = None, now, False
        self.carrying = False
        self.path, self.goal, self.action, self.aim, self.rope = [], None, None, None, None
        self.delivery, self.work_web = None, None
        self.survey_goal = None
        self.sleep_duration = None
        self.v, self.t, self.pose = QPointF(), 0.0, "walk"
        self.screen = self.screen_at(self.sp.p)
        self.next_plan = now + .5
        self.cut_previous = None
        for p in self.probes:
            p.broken = True
            if p in PROBES:
                PROBES.remove(p)
        self.probes.clear()
        if self.layer is not None:
            self.layer.close()
            self.layer.deleteLater()
            self.layer = None
        self.phase = "check"
        if self.sp.state != "drag":
            self.sp.go("idle", now, .3)

    def dispose(self):
        self.reset(time.perf_counter())

    def fall(self, now, velocity=None):
        if self.rope is not None:
            self.rope.active = False
            self.rope.draw_tip = None
            self.rope.velocity = QPointF(velocity or self.v)
        self.rope = None
        self.pendulum = None
        self.path, self.action, self.goal = [], None, None
        self.v = QPointF(velocity or self.sp.vel)
        self.pose = "fall"
        self.arrest = None
        dl = self.dragline
        if dl is not None and dl.valid() and not dl.broken:
            a = dl.start.point()
            if a.y() < self.sp.p.y() - 4:                      # fio preso acima: ele segura a queda
                slack = (34 + 46 * random.random()) * max(.6, self.sp.s / .5)
                self.arrest = (dl, max(dl.length, dist(a, self.sp.p)) + slack)
        self.phase_to("fall", now)

    def catch_on_dragline(self, dl, anchor, length, now):
        """O fio estica, para a queda e a aranha passa a balançar como pêndulo."""
        sp = self.sp
        self.arrest, self.dragline = None, None
        dl.active, dl.strong, dl.length = True, False, length
        self.rope, self.probe_kind, self.aim = dl, "recover", None
        self.max_rope, self.t = length, length
        pd = PendulumState(anchor, length)
        pd.sync_from_point(sp.p)
        pd.length = length
        tangent = QPointF(math.cos(pd.theta), -math.sin(pd.theta))
        pd.omega = bounded((self.v.x() * tangent.x() + self.v.y() * tangent.y()) / length, -6.0, 6.0)
        self.pendulum = pd
        self.v = QPointF()
        self.phase_to("swing", now)

    def release_mouse(self, now, delivered=False):
        if M["owner"] is self.sp:
            # Entregue: espera o usuário mexer. Interrompida: tenta de novo depois do tempo parado.
            M["owner"], M["moved"], M["armed"] = None, now, not delivered
        self.carrying = False
        self.sp.cool = now + 2

    def cancel(self, now):
        self.sp.cog_report(OutcomeStatus.INTERRUPTED if COGNITION_AVAILABLE else None)
        self.release_mouse(now)
        self.sleep_duration = None
        if self.rope is not None:
            self.rope.active = False
            self.rope.draw_tip = None
            self.rope.velocity = QPointF(self.v)
            self.rope = None
        self.aim = None
        self.path, self.goal, self.action = [], None, None
        if self.support(self.sp.p, 18) is None:
            self.fall(now)
        else:
            self.phase_to("idle", now)
            self.next_plan = now + .8

    def startle(self, now):
        self.fear_until, self.fear_cool = now + 2, now + 2.5
        self.cancel(now)
        if self.phase not in ("fall", "rise"):
            self.phase_to("idle", now)
            self.next_plan = now
            self.choose_plan(now, self.sp.cur)

    def request_sleep(self, now, duration):
        home = self.home()
        if home is None:
            return
        if self.rope is not None or self.carrying:
            self.cancel(now)
        if self.travel(home, "sleep", now):
            self.sleep_duration = duration

    def travel(self, goal, action, now, light=True):
        start = self.support(self.sp.p, 18, light)
        if start is None or goal is None:
            return False
        path = GripGraph(self.screen, light).route(start, goal)
        if path is None:
            return False
        self.path, self.goal, self.action = path, goal, action
        self.phase_to("travel", now)
        return True

    def start_probe(self, target, kind, now):
        anchor = self.support(self.sp.p, 18, False)
        if anchor is None:
            self.cancel(now)
            return
        self.aim = QPointF(target)
        self.probe_kind = kind
        probe = Probe(anchor, QPointF(self.sp.p), QRect(self.screen), now,
                      velocity=QPointF(self.sp.vel))
        PROBES.append(probe)
        self.probes.append(probe)
        self.rope = probe
        self.pendulum = None
        self.v, self.t = QPointF(), 0.0
        self.max_rope = min(math.hypot(self.screen.width(), self.screen.height()) + 24,
                            max(20, dist(anchor.point(), target) + 24))
        self.phase_to("swing", now)

    def capture_anchor(self, cur):
        r = self.screen
        if not r.contains(cur.toPoint()):
            return None
        options = [edge_grip(QPointF(cur.x(), r.top()))]
        for w in WEBS:
            if w.screen_rect != r:
                continue
            w.rebuild_graph()
            for i in w.anchors + [w.hub_id]:
                g = node_grip(w, i)
                if g.valid() and g.point().y() <= cur.y() + 8:
                    options.append(g)
        # O fio parte de cima do destino e precisa permitir uma descida com gravidade.
        options = [g for g in options if
                   abs(g.point().x() - cur.x()) <= max(25, .3 * (cur.y() - g.point().y()))]
        if not options:
            return None
        return min(options, key=lambda g: dist(self.sp.p, g.point()) + .9 * dist(g.point(), cur))

    def plan_bridge(self, now):
        r, sp = self.screen, self.sp
        goals = [edge_grip(QPointF(bounded(sp.p.x() + random.uniform(-120, 120),
                                          r.left(), r.right()), r.bottom()))]
        for w in WEBS:
            if w.screen_rect == r:
                g = node_grip(w, w.hub_id)
                if g.valid():
                    goals.append(g)
        random.shuffle(goals)
        for goal in goals:
            anchor = self.capture_anchor(goal.point())
            if anchor is None or dist(anchor.point(), goal.point()) < 60:
                continue
            if self.travel(anchor, "explore_bridge", now):
                self.survey_goal = goal
                return True
        return False

    def has_capture_triple_anchor(self):
        """Exige ao menos uma teia na tela atual com 3 âncoras intactas para captura/transporte."""
        return any(
            w.screen_rect == self.screen and w.has_triple_anchor(w.hub_id)
            for w in WEBS
        )

    def choose_plan(self, now, cur):
        sp = self.sp
        home = self.home()
        if now < self.fear_until:
            if home is not None and self.travel(home, "home", now):
                return
            self.fear_until = 0
        if not sp.webs:
            self.work_web = None
            r = self.screen
            occupied = {w.key for w in WEBS}
            corners = [edge_grip(p) for i, p in enumerate(
                [r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()])
                if (r.x(), r.y(), i) not in occupied]
            for g in sorted(corners, key=lambda x: dist(sp.p, x.point())):
                if self.travel(g, "build", now):
                    return
        else:
            for w in sp.webs:
                if w.damaged() and now >= w.repair_after and not w.job:
                    w.begin_repair(sp.p)
                if w.job:
                    for i in sorted(w.anchors, key=lambda j: dist(sp.p, w.position(j))):
                        self.work_web = w
                        if self.travel(node_grip(w, i), "build", now):
                            return
            if (home is not None and CFG["haul"] and M["armed"] and M["owner"] is None
                    and now - M["moved"] >= CFG["idle_seconds"] and now >= sp.cool
                    and not UI_OPEN and not EDIT_MODE and self.has_capture_triple_anchor()):
                direct = self.support(self.body_point(cur), 15, False) if self.screen.contains(cur.toPoint()) else None
                self.aim = QPointF(cur)
                if direct is not None and self.travel(direct, "capture", now, False):
                    return
                anchor = self.capture_anchor(cur)
                if anchor is not None and self.travel(anchor, "explore_mouse", now, False):
                    return
                self.aim = None
            if self.cognitive_leisure(now, cur, home):
                return
            if sp.cognition is None and home is not None and random.random() < .24:
                if self.travel(home, "sleep", now):
                    return
        # Uma ponte leve pode ligar um apoio elevado a outro apoio da tela ou da rede.
        if sp.cognition is None and home is not None and random.random() < .18:
            if self.plan_bridge(now):
                return
            anchor = self.support(sp.p, 18, False)
            if anchor is not None and self.center(anchor).y() < self.screen.bottom() - 70:
                target = sp.p + QPointF(random.choice((-1, 1)) * random.uniform(35, 100),
                                        random.uniform(65, 140))
                target.setX(bounded(target.x(), self.screen.left() + 10, self.screen.right() - 10))
                target.setY(bounded(target.y(), self.screen.top() + 10, self.screen.bottom() - 10))
                self.start_probe(target, "survey", now)
                return
        choices = [edge_grip(p) for p in screen_corners(self.screen)]
        if home is not None:
            choices.append(home)
        random.shuffle(choices)
        for goal in choices:
            if dist(sp.p, self.center(goal)) > 35 and self.travel(goal, "idle", now):
                return
        self.next_plan = now + random.uniform(1.0, 2.5)

    def cognitive_leisure(self, now, cur, home):
        """Tempo livre: a cognição propõe (dormir, observar o cursor, explorar, fugir) e o
        planejador nativo executa pelos apoios reais."""
        sp = self.sp
        if sp.cognition is None:
            return False
        intent = sp.cognition.choose(now, (sp.p.x(), sp.p.y()))
        kind = intent.kind
        if kind == IntentKind.IDLE_OBSERVE:
            self.next_plan = now + bounded(intent.ttl_s, .8, 3.0)
            return True
        if kind == IntentKind.FLEE_TO:
            sp.cog_begin(intent, now)
            sp.cog_report(OutcomeStatus.INTERRUPTED, "threat")
            self.startle(now)
            return True
        if kind == IntentKind.REST_AT and home is not None:
            sp.cog_begin(intent, now)
            if self.travel(home, "sleep", now):
                return True
        elif kind == IntentKind.HUNT_FLY:
            moth = find_moth(intent.target_id)
            grip = moth.grip() if moth is not None and moth.huntable() else None
            sp.cog_begin(intent, now)
            if grip is not None and self.travel(grip, "hunt", now):
                sp.hunt_id = intent.target_id
                return True
        elif kind == IntentKind.INVESTIGATE and self.screen.contains(cur.toPoint()):
            goal = self.support(self.body_point(cur), 600, True)
            sp.cog_begin(intent, now)
            if goal is not None and dist(sp.p, self.center(goal)) > 30 and self.travel(goal, "watch", now):
                return True
        elif kind == IntentKind.EXPLORE_CELL and intent.target_pos is not None:
            sp.cog_begin(intent, now)
            if home is not None and random.random() < .35 and self.plan_bridge(now):
                return True
            goal = self.support(self.body_point(QPointF(*intent.target_pos)), 700, True)
            if goal is not None and dist(sp.p, self.center(goal)) > 35 and self.travel(goal, "idle", now):
                return True
        sp.cog_active = None
        return False

    def grab(self, now, cur):
        if M["owner"] not in (None, self.sp) or not CFG["haul"] or not self.has_capture_triple_anchor():
            self.cancel(now)
            return
        home = self.home()
        if home is None:
            self.cancel(now)
            return
        support = self.support(self.sp.p, 12) if self.rope is None else None
        if support is not None and support.kind == "probe" and not support.owner.accepts_load(cargo=True):
            self.release_mouse(now)
            self.fall(now)
            return
        if self.rope is not None and not self.rope.accepts_load(cargo=True):
            self.fall(now)
            return
        self.carrying = True
        self.delivery = home
        M["owner"] = self.sp
        self.sp.cset, self.sp.tether_pos = QPointF(cur), QPointF(cur)
        if self.rope is not None:
            self.rope.active = False
            self.rope.draw_tip = None
            self.rope = None
        if not self.travel(home, "deliver", now, False):
            self.cancel(now)

    def can_reach(self, grip):
        if grip is None or not grip.valid():
            return False
        start = self.support(self.sp.p, self.tol(6), True)
        return start is not None and GripGraph(self.screen, True).route(start, grip) is not None

    def arrived(self, now, cur):
        action = self.action
        self.path, self.action, self.goal = [], None, None
        if action == "hunt":
            moth = find_moth(self.sp.hunt_id)
            if self.sp.hunt_kill(moth, now):
                self.phase_to("work", now, visual="wrap")     # trabalha a seda parada no fio
                self.sp.go("wrap", now, moth.work_s + .5)
            else:
                self.next_plan = now + 3.5
                self.phase_to("idle", now)
            return
        if action in ("idle", "watch", "sleep", "explore_bridge"):
            self.sp.cog_report(OutcomeStatus.SUCCESS if COGNITION_AVAILABLE else None)
        if action == "watch":
            self.watch_until = now + 5.0
        if action == "build":
            w, self.work_web = self.work_web, None
            ok = self.sp.start_weave(now, w is None, w)
            if ok:
                self.phase = "work"
                return
        elif action == "explore_mouse":
            if self.aim is not None:
                self.start_probe(self.aim, "mouse", now)
                return
        elif action == "explore_bridge":
            if self.survey_goal is not None and self.survey_goal.valid():
                self.start_probe(self.survey_goal.point(), "bridge", now)
                return
        elif action == "capture":
            if self.aim is not None and dist(cur, self.aim) < 7:
                self.grab(now, cur)
                return
        elif action == "deliver":
            self.phase_to("settle", now)
            return
        elif action == "sleep":
            self.phase_to("sleep", now)
            self.sleep_until = now + (self.sleep_duration or random.uniform(8, 18))
            self.sleep_duration = None
            self.sp.home_web = None
            return
        self.phase_to("idle", now)
        self.next_plan = now + random.uniform(.5, 1.5)

    def think(self, now, dt, cur, cspeed):
        sp = self.sp
        if sp.state == "drag":
            return
        if self.screen_at(sp.p) != self.screen and self.phase not in ("fall", "rise"):
            self.reset(now)
        # Ações iniciadas pelo menu também precisam chegar ao ponto de apoio.
        if sp.state == "weave" and self.phase != "work":
            w = sp.web
            sp.go("real_idle", now, 1)
            if w in sp.webs:
                self.work_web = w
                anchors = sorted(w.anchors, key=lambda i: dist(sp.p, w.position(i)))
                if any(self.travel(node_grip(w, i), "build", now) for i in anchors):
                    pass
                else:
                    self.fall(now)
        # Uma passagem rápida do mouse também assusta quando atravessa a aranha.
        closest = nearest_on_segment(sp.p, sp.cursor_previous, cur)
        if (not UI_OPEN and not EDIT_MODE and cspeed > 950 and now >= self.fear_cool
                and dist(sp.p, closest) < max(85, 190 * sp.s)):
            self.startle(now)
        if self.carrying and (UI_OPEN or EDIT_MODE or not CFG["haul"] or not self.has_capture_triple_anchor() or not self.guard_haul_cursor(sp.cursor_previous, cur)):
            self.cancel(now)
        mouse_intent = (self.action in ("capture", "explore_mouse") or
                        self.phase in ("swing", "reinforce", "descend") and
                        getattr(self, "probe_kind", "") == "mouse")
        if (self.aim is not None and not self.carrying and mouse_intent and
                (dist(cur, self.aim) > 6 or not CFG["haul"])):
            self.cancel(now)
        if (self.phase == "swing" and getattr(self, "probe_kind", "") == "bridge"
                and (self.survey_goal is None or not self.survey_goal.valid())):
            self.cancel(now)
        if self.phase == "check":
            if self.support(sp.p, self.tol()) is None:
                self.fall(now, sp.vel)
            else:
                self.phase_to("idle", now)
        elif self.phase == "work":
            if sp.state in ("weave", "cocoon", "wrap"):
                sp.think_normal(now, dt, cur, 0)
            else:
                self.phase_to("idle", now)
                self.next_plan = now + 1
        elif self.phase == "sleep":
            if self.own_contact(sp.p, max(14, 20 * sp.s)) is None or now >= self.sleep_until:
                self.phase_to("idle", now)
                self.next_plan = now + .5
        elif self.phase == "idle" and now >= self.next_plan and not UI_OPEN:
            if self.support(sp.p, self.tol()) is None:
                self.fall(now)
            else:
                self.choose_plan(now, cur)
        elif self.phase == "travel":
            if any(not g.valid() for g in self.path) or self.goal is not None and not self.goal.valid():
                self.cancel(now)
            elif not self.path:
                self.arrived(now, cur)
        elif self.phase == "rise" and now - self.started > .65:
            self.phase_to("idle", now)
            self.next_plan = now + .15
        elif self.phase in ("swing", "reinforce", "descend", "climbback"):
            if self.rope is None or not self.rope.valid():
                self.fall(now, self.v)
            elif now - self.started > max(12, self.max_rope / 65 + 8):
                self.cancel(now)
        elif self.phase == "settle":
            if not self.carrying:
                self.cancel(now)
        if PROBES and self.phase not in ("swing", "reinforce", "descend", "climbback", "fall"):
            grip = self.support(sp.p, 12)
            if grip is not None and grip.kind == "probe":
                grip.owner.touch(now)
        self.update_probes(now, dt)

    def _sync_dragline(self, now):
        sp = self.sp
        if self.phase in ("swing", "reinforce", "descend", "climbback"):
            return
        if sp.state == "drag":
            if self.dragline is not None:
                self.dragline.broken = True
                self.dragline = None
            return
        # Quase sempre carrega o fio de segurança ligado ao último apoio válido.
        if self.dragline is None or not self.dragline.valid():
            anchor = self.support(sp.p, 22, True)
            if anchor is not None:
                tip = sp.spinneret_pos()
                dl = Probe(anchor, QPointF(tip), QRect(self.screen), now,
                           length=max(12.0, dist(anchor.point(), tip)),
                           velocity=QPointF(sp.vel), strong=False, active=True)
                dl.draw_tip = QPointF(tip)
                dl.dragline = True
                PROBES.append(dl)
                self.probes.append(dl)
                self.dragline = dl
            return
        dl = self.dragline
        tip = sp.spinneret_pos()
        anchor_pt = dl.start.point()
        cur_dist = dist(anchor_pt, tip)
        # Se a aranha está apoiada e andou além da folga, solta seda até o limite.
        if self.phase != "fall" and cur_dist > dl.length:
            dl.length = min(max(dl.length, 320.0), cur_dist)
        # Se esticar demais (ex.: queda forte ou afastamento brusco), o dragline parte.
        max_allowed = max(dl.length * self.dragline_max_stretch, 220.0 * max(0.6, sp.s / 0.5))
        if cur_dist > max_allowed:
            dl.broken = True
            self.dragline = None
            return
        # Acopla a tensão do dragline ao nó de borda/apoio da teia quando esticado.
        if cur_dist > dl.length * 0.85 and dl.start.kind in ("node", "fiber"):
            w = dl.start.owner
            if w in WEBS:
                ratio = bounded((cur_dist - dl.length * 0.85) / max(10.0, dl.length * 0.15), 0.0, 1.0)
                ux = (tip.x() - anchor_pt.x()) / max(1.0, cur_dist)
                uy = (tip.y() - anchor_pt.y()) / max(1.0, cur_dist)
                impulse = 14.0 * ratio
                if dl.start.kind == "node":
                    n = w.nodes[dl.start.index]
                    if not n.fixed:
                        n.vx += ux * impulse * n.inv_mass * 0.15
                        n.vy += uy * impulse * n.inv_mass * 0.15
                else:
                    f = w.fibers[dl.start.index]
                    for ni, share in ((f.a, 1.0 - dl.start.t), (f.b, dl.start.t)):
                        n = w.nodes[ni]
                        if not n.fixed:
                            n.vx += ux * impulse * share * n.inv_mass * 0.15
                            n.vy += uy * impulse * share * n.inv_mass * 0.15
                w.wake()
        dl.tip = QPointF(tip)
        dl.draw_tip = QPointF(tip)
        dl.touch(now)

    def update_probes(self, now, dt):
        self._sync_dragline(now)
        for w in self.sp.webs:
            w.inspect_structure(now)
        buttons = mouse_buttons()
        cut = buttons.get(CFG["cut_button"], False) and not UI_OPEN
        cur = cursor_pos()
        previous = self.cut_previous or cur
        for p in list(self.probes):
            if cut and p.valid():
                for j in range(8):
                    a, b = p.point(j / 8), p.point((j + 1) / 8)
                    d, _ = segment_distance(a.x(), a.y(), b.x(), b.y(),
                                            previous.x(), previous.y(), cur.x(), cur.y())
                    if d <= 5:
                        p.broken = True
                        break
            p.advance(dt, now)
            if p.broken:
                self.probes.remove(p)
                if p in PROBES:
                    PROBES.remove(p)
        self.cut_previous = QPointF(cur) if cut else None
        if self.probes and self.layer is None:
            self.layer = ProbeLayer()
        if self.layer is not None and now >= self.next_layer:
            self.layer.sync(self.probes, self.screen, now)
            if self.probes:
                self.sp.raise_()
            self.next_layer = now + .033

    def face(self, angle, dt, rate=8):
        sp = self.sp
        desired = bounded(wrap(angle - sp.h) * 9, -rate, rate)
        sp.turn_rate += bounded(desired - sp.turn_rate, -35 * dt, 35 * dt)
        sp.h = wrap(sp.h + sp.turn_rate * dt)

    def place(self, point, dt):
        sp = self.sp
        delta = point - sp.p
        sp.p = QPointF(point)
        sp.vel = delta * (1 / max(dt, .001))
        sp.speed = math.hypot(sp.vel.x(), sp.vel.y())

    def supported_pose(self):
        near = self.support(self.sp.p, self.tol())
        if near is not None and near.kind == "edge":
            p = near.point()
            if abs(p.x() - self.screen.left()) < 1 or abs(p.x() - self.screen.right()) < 1:
                return "side"
        if near is not None and near.kind == "fiber":
            f = near.owner.fibers[near.index]
            a, b = near.owner.position(f.a), near.owner.position(f.b)
            if abs(b.y() - a.y()) > 1.5 * abs(b.x() - a.x()):
                return "cling"
            return "hang"
        return "hang" if near is not None and near.kind == "probe" else "walk"

    def move_path(self, dt):
        sp = self.sp
        speed = 220 if self.action == "home" or time.perf_counter() < self.fear_until else 125
        sp.drive += bounded(speed - sp.drive, -300 * dt, 260 * dt)
        budget = sp.drive * dt * bounded(sp.planted_count() / 5.0, .35, 1.0)
        while self.path:
            grip = self.path[0]
            point = self.center(grip)
            delta = point - sp.p
            length = math.hypot(delta.x(), delta.y())
            if grip.kind == "probe":
                grip.owner.touch(time.perf_counter())
            if length <= max(.5, budget):
                self.place(point, dt)
                budget = max(0, budget - length)
                self.path.pop(0)
                continue
            if length > .001:
                self.face(math.atan2(delta.y(), delta.x()), dt)
                self.place(sp.p + delta * (budget / length), dt)
            break
        if not self.path:
            sp.drive = 0.0
        self.attach = self.support(sp.p, self.tol(6))
        self.pose = self.supported_pose()
        if sp.vel.y() > abs(sp.vel.x()) * 1.5:
            sp.state = "real_descend"
        elif self.pose in ("side", "cling"):
            sp.state = "real_side"
        else:
            sp.state = "real_carry" if self.carrying else "real_walk"
        sp.target = self.center(self.path[0]) if self.path else QPointF(sp.p)
        if self.carrying and sp.speed > .01:
            sp.pull_cursor(dt)

    def move_fall(self, dt, now):
        sp, r = self.sp, self.screen
        self.pose = "fall"
        self.v = QPointF(self.v.x() * math.exp(-.2 * dt),
                         min(1200, self.v.y() + CFG["gravity"] * dt))
        old, end = QPointF(sp.p), sp.p + self.v * dt
        if self.arrest is not None:
            dl, limit = self.arrest
            if not dl.valid() or dl.broken:
                self.arrest = None
            else:
                a = dl.start.point()
                if dist(a, end) >= limit:
                    self.catch_on_dragline(dl, a, limit, now)
                    return
        steps = max(1, math.ceil(dist(old, end) / 4))
        m = self._body_margin()
        for j in range(1, steps + 1):
            q = lerp(old, end, j / steps)
            q.setX(bounded(q.x(), r.left() + m, r.right() - m))
            grip = self.support(q, 5)
            if grip is not None:
                self.place(self.center(grip), dt)
                self.v = QPointF()
                self.pose = "rise"
                self.phase_to("rise", now)
                return
            if q.y() >= r.bottom() - m:
                self.place(QPointF(q.x(), r.bottom() - m), dt)
                self.v = QPointF()
                self.pose = "rise"
                self.phase_to("rise", now)
                return
        end.setX(bounded(end.x(), r.left() + m, r.right() - m))
        self.place(end, dt)
        sp.h = wrap(sp.h + dt * (2.4 if self.v.x() >= 0 else -2.4))
        sp.drive = 0.0

    def move_swing(self, dt, now):
        """Balanço de pêndulo: a aranha solta seda até a distância do alvo e se impulsiona
        em fase com a velocidade, ganhando amplitude até a bolha passar pelo alvo."""
        sp, rope = self.sp, self.rope
        if rope is None:
            return
        self.pose = "hang"
        if self.probe_kind == "bridge" and self.survey_goal is not None:
            self.aim = self.center(self.survey_goal)
        anchor = rope.start.point()
        g, m, r = CFG["gravity"], self._body_margin(), self.screen
        recover = self.probe_kind == "recover" or self.aim is None
        tgt = None if self.aim is None else self.body_point(self.aim)   # alvo na faixa da borda: o corpo para na margem
        if recover:
            reach, need, side = self.max_rope, 0.0, 0
        else:
            d = tgt - anchor
            reach = max(14.0, math.hypot(d.x(), d.y()))
            side = 1 if d.x() >= 0 else -1
            need = min(1.40, math.atan2(abs(d.x()), max(1.0, d.y())) + .14)
        self.t = min(reach, self.t + 190 * dt)
        length = max(10.0, self.t)
        rope.length = length
        if self.pendulum is None:
            self.pendulum = PendulumState(anchor, length, theta=math.copysign(.10, side or 1))
        pd = self.pendulum
        pd.pivot, pd.length = QPointF(anchor), length
        cargo = 1.0 if self.carrying else 0.0
        g_eff = g * (1 + .35 * cargo)
        energy = pd.length * pd.omega ** 2 / (2 * g_eff) + 1 - math.cos(pd.theta)
        amplitude = math.acos(bounded(1 - energy, -1.0, 1.0))
        torque = 0.0
        if not recover and amplitude < need:
            direction = (1 if pd.omega > 0 else -1) if abs(pd.omega) > .06 else side
            torque = direction * PENDULUM_PUMP * g_eff / length
        point = pd.step(dt, g, cargo_mass=cargo, drive_torque=torque, damping=.9 if recover else .10)
        wall = QPointF(bounded(point.x(), r.left() + m, r.right() - m),
                       bounded(point.y(), r.top() + m, r.bottom() - m))
        if abs(wall.x() - point.x()) > .01 or abs(wall.y() - point.y()) > .01:
            pd.omega *= -.35                                       # bateu na parede: quica
            pd.theta = math.atan2(wall.x() - anchor.x(), max(1e-3, wall.y() - anchor.y()))
            point = wall
        old = QPointF(sp.p)
        self.place(point, dt)
        self.v = QPointF(sp.vel)
        rope.tip, rope.draw_tip = QPointF(sp.p), sp.spinneret_pos()
        rope.touch(now)
        self.face(math.atan2(anchor.y() - sp.p.y(), anchor.x() - sp.p.x()), dt, 5)
        if recover:                                                # amorteceu: sobe pelo fio
            if now - self.started > 3.2 or now - self.started > 1.6 and abs(pd.omega) < .9:
                self.t, self.pendulum = 1.0, None
                self.phase_to("climbback", now)
            return
        closest = nearest_on_segment(tgt, old, sp.p)
        if dist(closest, tgt) < max(11, 15 * sp.s):
            self.place(tgt, dt)
            rope.tip, rope.draw_tip = QPointF(sp.p), sp.spinneret_pos()
            self.t, self.pendulum = 1.0, None
            self.v = QPointF()
            if self.probe_kind == "bridge" and self.survey_goal and self.survey_goal.valid():
                rope.end = self.survey_goal
                rope.length = dist(rope.start.point(), rope.end.point())
                rope.active, rope.draw_tip = False, None
                rope.touch(now)
                self.rope, self.aim, self.survey_goal = None, None, None
                self.phase_to("idle", now)
                self.next_plan = now + .5
            elif self.probe_kind == "mouse":
                self.phase_to("reinforce", now)
            else:
                self.phase_to("climbback", now)
        elif sp.p.y() >= r.bottom() - 8 and dist(sp.p, tgt) > 20:
            self.t, self.pendulum = 1.0, None
            self.phase_to("climbback", now)

    def move_rope(self, dt, now):
        sp, rope = self.sp, self.rope
        if rope is None:
            return
        self.pose = "hang"
        length = max(1, dist(rope.start.point(), rope.tip))
        direction = 1 if self.phase == "descend" else -1
        self.t = bounded(self.t + direction * 155 * dt / length, 0, 1)
        self.place(self.body_point(rope.point(self.t)), dt)   # no fim da corda, fica dentro da margem
        rope.touch(now)
        self.face(math.atan2(rope.start.point().y() - sp.p.y(),
                             rope.start.point().x() - sp.p.x()) + (math.pi if direction > 0 else 0), dt)
        if self.phase == "reinforce":
            rope.reinforced = 1 - self.t
            if self.t <= 0:
                if getattr(self, "probe_kind", "") == "mouse" and not self.has_capture_triple_anchor():
                    rope.active, rope.draw_tip = False, None
                    self.rope, self.aim = None, None
                    self.phase_to("idle", now)
                    self.next_plan = now + 1
                    return
                rope.strong, rope.reinforced = True, 1.0
                self.phase_to("descend", now)
        elif self.phase == "descend" and self.t >= 1:
            self.grab(now, self.aim)
        elif self.phase == "climbback" and self.t <= 0:
            rope.active, rope.draw_tip = False, None
            self.rope, self.aim = None, None
            self.phase_to("idle", now)
            self.next_plan = now + 1

    def move_work(self, dt):
        # Aproxima-se de cada junção sem circular ao redor de pontos próximos.
        sp = self.sp
        target = sp.walk_point(sp.target)
        delta = target - sp.p
        distance = math.hypot(delta.x(), delta.y())
        if distance < .4:
            sp.drive, sp.speed, sp.vel = 0.0, 0.0, QPointF()
            return
        angle = math.atan2(delta.y(), delta.x())
        laying = sp.lay_heading if sp.state == "weave" else None
        facing = angle if laying is None else laying
        if laying is None and sp.steer_hint is not None and distance < 16:
            hint = sp.steer_hint - target
            if math.hypot(hint.x(), hint.y()) > 2:
                facing = math.atan2(delta.y() + hint.y() * .16, delta.x() + hint.x() * .16)
        self.face(facing, dt)
        top = min(95 * math.sqrt(sp.s / .5), max(45, CFG["thread_speed"] * 1.6))
        align = 1.0 if laying is not None else max(.15, math.cos(wrap(angle - sp.h)))
        desired = min(top, distance * 6) * align
        sp.drive += bounded(desired - sp.drive, -320 * dt, 200 * dt)
        step = delta * min(1, sp.drive * dt / distance)
        allowed = sp.supported_motion(step)
        if math.hypot(allowed.x(), allowed.y()) < math.hypot(step.x(), step.y()) * .15:
            # Modo realista estrito: não avança no ar sem apoio real em teia ou borda.
            if self.support(sp.p + step * .35, 16) is not None:
                allowed = step * .35
            else:
                allowed = QPointF()
        self.place(sp.p + allowed, dt)

    def settle(self, dt, now):
        sp = self.sp
        dest = self.delivery
        if dest is None or not dest.valid():
            self.cancel(now)
            return
        self.pose = "walk"
        target = dest.point()
        delta = target - sp.cset
        length = math.hypot(delta.x(), delta.y())
        if length > 1.5:
            p = sp.cset + delta * min(1, 230 * dt / length)
            p = QPointF(int(p.x()), int(p.y()))
            set_cursor(p)
            sp.cset, sp.tether_pos, M["pos"] = p, QPointF(p), QPointF(p)
            return
        center = QPointF(sp.cset)
        self.release_mouse(now, delivered=True)
        self.aim = None
        self.phase_to("idle", now)
        self.next_plan = now + 2
        if CFG["cocoon"] and dest.owner in sp.webs:
            steps = dest.owner.make_cocoon(center, sp.s)
            if steps:
                sp.cocoon_web, sp.cocoon_steps = dest.owner, steps
                sp.cocoon_center, sp.cocoon_index = center, 0
                sp.go("cocoon", now, 90)
                self.phase = "work"

    def move(self, dt, cur):
        sp, now = self.sp, time.perf_counter()
        if sp.state == "drag":
            sp.move_body_normal(dt, cur)
            self.phase = "check"
            return
        if self.phase == "fall":
            self.move_fall(dt, now)
        elif self.phase == "rise":
            self.pose = "rise"
            sp.drive, sp.speed, sp.vel = 0.0, 0.0, QPointF()
            sp.h = wrap(sp.h + wrap(-sp.h) * min(1, dt * 4))
        elif self.phase == "travel":
            self.move_path(dt)
        elif self.phase == "swing":
            self.move_swing(dt, now)
        elif self.phase in ("reinforce", "descend", "climbback"):
            self.move_rope(dt, now)
        elif self.phase == "settle":
            self.settle(dt, now)
        elif self.phase == "work":
            self.pose = self.supported_pose()
            self.move_work(dt)
            if (self.support(sp.p, 20) is None and not sp.active_silk and
                    not (sp.state == "cocoon" and self.cocoon_support(sp.p))):
                sp.go("idle", now, 1)
                self.fall(now, sp.vel)
        else:
            self.pose = self.supported_pose()
            sp.drive, sp.speed, sp.vel = 0.0, 0.0, QPointF()
            self.hold(dt)
            if now < self.watch_until and not self.carrying:           # curiosa: acompanha o cursor com o olhar
                to = cur - sp.p
                self.face(math.atan2(to.y(), to.x()), dt, 3)
            if self.phase == "sleep":
                for p in self.probes:
                    if p.active:
                        p.touch(now)

        if self.carrying:
            g = self.support(sp.p, 26)
            if g is not None and g.kind in ("fiber", "node"):      # a carga vale para a teia onde ela está
                w = g.owner
                node = w.fibers[g.index].a if g.kind == "fiber" else g.index
                load_force = max(250.0, sp.speed * 4.0)
                if not w.apply_haul_load(sp.cset, load_force, now, node):
                    self.release_mouse(now)
                    self.fall(now)


class Leg:
    def __init__(self, side, k):
        self.side, self.k = side, k
        hx, hy = HIPS[k]
        a = math.radians(ANG[k])
        self.hip = (hx, side * hy)
        self.rest = (hx + DIST[k] * math.cos(a), side * (hy + DIST[k] * math.sin(a)))
        self.group = (k + (side > 0)) % 2              # marcha alternada
        self.foot, self.src, self.dst = QPointF(), QPointF(), QPointF()
        self.t = None
        self.lift = 0.0
        self.duration = 0.12
        self.lost = False
        self.contact = None
        self.grip = None
        self.manip = 0.0


class Spider(QWidget):
    def __init__(self, scale=ESCALA):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                            Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.s = scale
        self.half = SIZE * scale / 2 + 32
        self.resize(round(self.half * 2), round(self.half * 2))
        self.p = self.random_point()
        self.h = random.uniform(-math.pi, math.pi)
        self.speed, self.drive, self.fold, self.phase = 0.0, 0.0, 1.0, 0.0
        self.body_height = 22.0
        self.pose_shift = QPointF()
        self.vel, self.slide = QPointF(0, 0), QPointF(0, 0)
        self.state, self.until, self.cool = "idle", time.perf_counter() + 1, 0.0
        self.target = QPointF(self.p)
        self.drag_off, self.cset = QPointF(0, 0), QPointF(0, 0)
        self.cur = cursor_pos()
        self.cursor_previous = QPointF(self.cur)
        self.web, self.pause = None, 0.0
        self.webs = []
        self.weave_route, self.route_key = [], None
        self.weave_last_end = None
        self.active_silk, self.hand_web, self.hand_target = None, None, None
        self.home_web, self.home_node, self.home_sleep = None, None, 0.0
        self.sleep_offset = QPointF()
        self.fear_cool, self.fear_started, self.fear_origin = 0.0, 0.0, QPointF()
        self.tether_pos = QPointF()
        self.haul_dir, self.haul_goal = QPointF(), QPointF()
        self.haul_anchor = None
        self.cocoon_web, self.cocoon_steps, self.cocoon_index = None, [], 0
        self.cocoon_center = QPointF()
        self.steer_hint = None
        self.side_edge, self.side_mix = None, 0.0
        self.side_turn = self.side_goal = -1.0
        self.lay_heading = None
        self.gaze = QPointF()
        self.inspect_point, self.inspect_arrived, self.inspect_web = QPointF(), None, None
        self.turn_rate, self.last_step_group = 0.0, 1
        self.rear_fix_until = 0.0
        self.wd_mark, self.wd_since, self.wd_level = None, 0.0, 0
        self.hunt_id, self.wrap_id, self.reach_cache = None, None, {}
        self.cog_active, self.cog_web_cache = None, (0.0, WebSignal() if COGNITION_AVAILABLE else None)
        self.cognition_rest_check_at, self.cognition_rest_cache = 0.0, None
        self.cognition = (CognitiveAdvisor(mouse_state=M, valid_position=self.cognitive_position_valid,
                                           web_signal=self.cognitive_web_signal,
                                           system_idle_provider=system_idle_seconds,
                                           route_checker=self.cognitive_route_ok)
                          if COGNITION_AVAILABLE else None)
        self.legs = [Leg(side, k) for side in (1, -1) for k in range(4)]
        for leg in self.legs:
            leg.foot = self.rest_pos(leg)
        self.real = RealMotion(self)
        self.last = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    # ---------- geometria ----------
    def set_scale(self, scale):
        self.s = bounded(scale, 0.27, 1.65)
        self.half = SIZE * self.s / 2 + 32
        self.resize(round(self.half * 2), round(self.half * 2))
        for leg in self.legs:
            leg.foot = self.rest_pos(leg)
            leg.t, leg.lift, leg.contact, leg.grip, leg.manip = None, 0.0, None, None, 0.0
        self.move(round(self.p.x() - self.half), round(self.p.y() - self.half))
        self.update()

    def rest_pos(self, leg):
        hx, hy = leg.hip
        x = hx + (leg.rest[0] - hx) * self.fold
        y = hy + (leg.rest[1] - hy) * self.fold
        return self.p + rot(x * self.s, y * self.s, self.h)

    def hip_pos(self, leg):
        return self.p + rot(leg.hip[0] * self.s, leg.hip[1] * self.s, self.h)

    def random_point(self):
        b = random.choice(QGuiApplication.screens()).availableGeometry()
        mx, my = min(60, b.width() / 4), min(60, b.height() / 4)
        return QPointF(random.uniform(b.left() + mx, b.right() - mx),
                       random.uniform(b.top() + my, b.bottom() - my))

    def go(self, state, now, dur):
        if self.state == "cocoon" and state != "cocoon":
            if self.cocoon_web in WEBS:
                self.cocoon_web.stop_cocoon(self.cocoon_steps, now)
            self.cocoon_web, self.cocoon_steps, self.cocoon_index = None, [], 0
        if self.state in ("haul_go", "haul") and state not in ("haul_go", "haul") and M["owner"] is self:
            M["owner"] = None
            if self.state == "haul":
                M["moved"], M["armed"] = now, False
                self.cool = now + 1
        self.state, self.until = state, now + dur

    def body_pos(self):
        return self.p + QPointF(0, -self.body_height * self.s * HEIGHT_PROJECTION) + self.pose_shift

    def grip_point(self):
        return self.body_pos() + rot(30 * self.s, 0, self.h)

    def spinneret_pos(self):
        return self.body_pos() + rot(-47 * self.s, 0, self.h)

    def aim_forelegs(self, web, tip):
        forward = rot(1, 0, self.h)
        ahead = self.p + forward * (34 * self.s)
        if dist(tip, ahead) < max(5, 12 * self.s):
            return QPointF(tip)
        contact = web.contact_at(ahead, max(6, 14 * self.s))
        if contact is not None:
            index, t, _ = contact
            point = web.contact_point(index, t)
            if point is not None:
                delta = point - self.p
                if delta.x() * forward.x() + delta.y() * forward.y() > 5 * self.s:
                    return point
        return ahead

    def home_site(self, central=False, allow_anchor=False):
        options = []
        for web in self.webs:
            index = web.rest_node(self.p, central)
            if index is None and allow_anchor and web.job:
                index = min(web.anchors, key=lambda i: dist(self.p, web.position(i)))
            if index is not None:
                options.append((dist(self.p, web.position(index)), web, index))
        return min(options, key=lambda item: item[0])[1:] if options else (None, None)

    def home_valid(self):
        if self.home_web not in self.webs or self.home_node is None:
            return False
        self.home_web.rebuild_graph()
        return (self.home_node in self.home_web._supported and
                (bool(self.home_web._adj[self.home_node]) or
                 self.home_web.nodes[self.home_node].fixed and bool(self.home_web.job)))

    def request_sleep(self, now, duration):
        if CFG["realistic"]:
            return self.real.request_sleep(now, duration)
        self.home_web, self.home_node = self.home_site(central=True)
        self.home_sleep = duration
        if self.home_web is None:
            if not self.webs:
                self.start_weave(now, True)
            else:
                self.go("idle", now, 2)
            return
        self.go("rest_go", now, self.travel_timeout(dist(self.p, self.home_web.position(self.home_node))))

    def startle(self, now, cursor):
        if self.cognition is not None:
            self.cog_report(OutcomeStatus.INTERRUPTED, "threat")
        if CFG["realistic"]:
            return self.real.startle(now)
        if not self.webs:
            self.start_weave(now, True)
        self.home_web, self.home_node = self.home_site(allow_anchor=True)
        self.home_sleep = 0.0
        self.fear_started, self.fear_origin = now, QPointF(cursor)
        self.fear_cool = now + 2.2
        self.go("flee", now, 1.15)

    def arrive_home(self, now):
        if self.home_sleep and self.home_valid() and self.cognition is not None:
            self.cog_report(OutcomeStatus.SUCCESS)
        if self.home_sleep and self.home_valid():
            self.sleep_offset = self.p - self.home_web.position(self.home_node)
            self.drive = 0.0
            self.go("sleep", now, self.home_sleep)
        elif self.home_valid() and self.home_web.job:
            self.start_weave(now, False, self.home_web)
        else:
            self.go("idle", now, .8)

    def _body_margin(self):
        # Margem proporcional à escala evita recorte do abdômen/patas na borda.
        return max(18.0, 48.0 * self.s)

    def walk_point(self, point):
        r = bounds()
        m = self._body_margin()
        if self.state == "weave" and self.lay_heading is not None:
            m = min(m, 32 * self.s)   # encosta mais na borda para a fiandeira alcançar o canto
        return QPointF(bounded(point.x(), r.left() + m, r.right() - m),
                       bounded(point.y(), r.top() + m, r.bottom() - m))

    def lay_pose(self, start, end, tip):
        """Corpo e direção que põem a fiandeira um pouco adiante da ponta, sem sair da tela."""
        dx, dy = end.x() - start.x(), end.y() - start.y()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return QPointF(tip), self.h
        step = min(10.0, dist(tip, end))
        aim = tip + QPointF(dx, dy) * (step / length)
        travel = math.atan2(dy, dx)
        best = None
        for k in range(24):
            h = wrap(travel + k * math.tau / 24)
            body = aim + rot(47 * self.s, 0, h) - (self.body_pos() - self.p)
            off = dist(body, self.walk_point(body))
            # Prefere caber na tela, depois girar pouco em relação ao corpo atual.
            cost = (off > .5, off if off > .5 else abs(wrap(h - self.h)) + .5 * abs(wrap(h - travel)))
            if best is None or cost < best[0]:
                best = cost, body, h
        return best[1], best[2]

    def walk_distance(self, point):
        return dist(self.p, self.walk_point(point))

    def leg_geometry(self, leg):
        """Cinemática inversa em 3D. O joelho dobra para cima e para fora."""
        s, m = self.s, LEN[leg.k]
        hip = self.hip_pos(leg) + self.pose_shift
        hx, hy, hz = hip.x(), hip.y(), self.body_height * s * 0.85
        fx, fy, fz = leg.foot.x(), leg.foot.y(), leg.lift * 13 * s
        dx, dy, dz = fx - hx, fy - hy, fz - hz
        d = max(math.sqrt(dx * dx + dy * dy + dz * dz), 1e-6)
        ux, uy, uz = dx / d, dy / d, dz / d
        l1, l2 = FEMUR * s * m, TIBIA * s * m
        along_leg = bounded((l1 * l1 - l2 * l2 + d * d) / (2 * d), -l1, l1)
        bend = math.sqrt(max(0.0, l1 * l1 - along_leg * along_leg))
        angle = math.radians(ANG[leg.k])
        outward = rot(math.cos(angle), leg.side * math.sin(angle), self.h)
        px, py, pz = outward.x() * 0.4, outward.y() * 0.4, 1.0
        dot = px * ux + py * uy + pz * uz
        px, py, pz = px - dot * ux, py - dot * uy, pz - dot * uz
        length = math.sqrt(px * px + py * py + pz * pz) or 1.0
        kx = hx + ux * along_leg + px / length * bend
        ky = hy + uy * along_leg + py / length * bend
        kz = hz + uz * along_leg + pz / length * bend
        return (hx, hy, hz), (kx, ky, kz), (fx, fy, fz)

    @staticmethod
    def project_leg(points):
        return tuple(QPointF(x, y - z * HEIGHT_PROJECTION) for x, y, z in points)

    def leg_joints(self, leg):
        return self.project_leg(self.leg_geometry(leg))

    def supported_motion(self, delta):
        """Limita o corpo pelo alcance dos pés que estão plantados."""
        a = delta.x() ** 2 + delta.y() ** 2
        if a < 1e-12 or self.state == "drag":
            return delta
        if CFG["realistic"] and self.real.phase == "work":
            # Um pé no limite precisa levantar antes que o corpo possa avançar.
            release = []
            for leg in self.legs:
                if leg.manip > .15 or leg.t is not None and leg.t >= 0:
                    continue
                hip = self.hip_pos(leg)
                dx = leg.foot.x() - hip.x() - delta.x()
                dy = leg.foot.y() - hip.y() - delta.y()
                reach = (FEMUR + TIBIA) * self.s * LEN[leg.k] * .97
                excess = dx * dx + dy * dy + (self.body_height * self.s * .85) ** 2 - reach ** 2
                if excess > 0:
                    release.append((excess, leg))
            for _excess, leg in sorted(release, key=lambda item: item[0], reverse=True)[:3]:
                leg.src = QPointF(leg.foot)
                leg.dst = self.rest_pos(leg) + delta * min(5, 6 / math.sqrt(a))
                leg.t, leg.duration, leg.contact, leg.grip = 0.0, .12, None, None
        fraction = 1.0
        for leg in self.legs:
            if leg.manip > .15 or leg.t is not None and leg.t >= 0:
                continue
            hip = self.hip_pos(leg)
            dx, dy = leg.foot.x() - hip.x(), leg.foot.y() - hip.y()
            dz = self.body_height * self.s * 0.85
            limit = (FEMUR + TIBIA) * self.s * LEN[leg.k] * 0.97
            c = dx * dx + dy * dy + dz * dz - limit * limit
            dot = dx * delta.x() + dy * delta.y()
            if a - 2 * dot + c <= 0:
                continue
            if c > 0:
                fraction = min(fraction, 1.0 if a - 2 * dot < 0 else 0.0)
            else:
                root = (dot + math.sqrt(max(0.0, dot * dot - a * c))) / a
                fraction = min(fraction, bounded(root, 0, 1))
        return QPointF(delta.x() * fraction, delta.y() * fraction)

    # ---------- teia ----------
    def start_weave(self, now, new, web=None, notify=False):
        if CFG["realistic"] and self.real.carrying:
            self.real.cancel(now)
        if M["owner"] is self:
            self.end_haul(now)
        if new or not self.webs:
            sc = QGuiApplication.screenAt(self.p.toPoint()) or QGuiApplication.primaryScreen()
            geo = sc.geometry()
            corners = (geo.topLeft(), geo.topRight(), geo.bottomLeft(), geo.bottomRight())
            occupied = {w.key for w in WEBS}
            free = [i for i in range(4) if (geo.x(), geo.y(), i) not in occupied]
            if not free:
                if notify:
                    QToolTip.showText(QCursor.pos(), "Os quatro cantos deste monitor já têm teias.")
                self.go("idle", now, 5)
                return False
            corner = min(free, key=lambda i: dist(self.p, QPointF(corners[i])))
            web = Web(geo, corner, self.p, self.s)
            self.webs.append(web)
            if EDIT_MODE:
                web.set_edit_mode(True)
            else:
                web.show()
            self.raise_()
        self.web = web or self.web
        if self.web is None:
            return False
        if self.web.job is None and self.web.damaged():
            self.web.begin_repair(self.p)
        if self.web.job is None:
            return False
        self.pause = 0.0
        self.weave_route, self.route_key = [], None
        self.weave_last_end = None
        self.go("weave", now, 1e9)
        return True

    def repair_nearest(self, now):
        damaged = [w for w in self.webs if w.damaged()]
        if not damaged:
            QToolTip.showText(QCursor.pos(), "Esta aranha não tem fios danificados.")
            return
        web = min(damaged, key=lambda w: dist(self.p, w.hub))
        if web.begin_repair(self.p):
            self.start_weave(now, False, web)

    def restart_nearest(self, now):
        if not self.webs:
            self.start_weave(now, True, notify=True)
            return
        old = min(self.webs, key=lambda w: dist(self.p, w.hub))
        geo, corner, origin = QRect(old.screen_rect), old.corner, QPointF(old.origin)
        if M["owner"] is self:
            self.end_haul(now)
        self.webs.remove(old)
        if self.web is old:
            self.web = None
        old.dispose()
        web = Web(geo, corner, origin, self.s)
        self.webs.append(web)
        if EDIT_MODE:
            web.set_edit_mode(True)
        else:
            web.show()
        self.raise_()
        self.start_weave(now, False, web)

    def end_haul(self, now, rearm=False):
        if CFG["realistic"] and self.real.carrying:
            self.real.cancel(now)
            return
        if M["owner"] is self:
            M["owner"] = None
        M["moved"], M["armed"] = now, rearm
        self.cool = now + 1
        self.go("idle", now, 4)

    def travel_timeout(self, distance):
        speed = max(20.0, 55.0 * math.sqrt(self.s / 0.5))
        return max(30.0, 10.0 + 2.0 * distance / speed)

    # ---------- comportamento ----------
    def think(self, now, dt, cur, cspeed):
        if CFG["realistic"]:
            return self.real.think(now, dt, cur, cspeed)
        return self.think_normal(now, dt, cur, cspeed)

    def think_normal(self, now, dt, cur, cspeed):
        st = self.state
        self.steer_hint = None
        self.active_silk, self.hand_web, self.hand_target = None, None, None
        if st == "drag":
            return
        d = dist(cur, self.p)
        idle = now - M["moved"]
        free = st in FREE
        if (not CFG["realistic"] and st not in ("flee", "home", "rest_go") and not UI_OPEN and not EDIT_MODE
                and now >= self.fear_cool and cspeed > 950):
            closest = nearest_on_segment(self.p, self.cursor_previous, cur)
            if min(d, dist(self.p, closest)) < max(85, 190 * self.s):
                return self.startle(now, closest)
        if (not CFG["realistic"] and (free or st in ("weave", "inspect")) and M["owner"] is None and not UI_OPEN):
            cutting = any(w._cut_previous is not None for w in self.webs)
            if not cutting:
                ready = [w for w in self.webs if w.damaged() and now >= w.repair_after
                         and (w.job != "repair" or w is not self.web)]
                if ready:
                    w = min(ready, key=lambda item: dist(self.p, item.hub))
                    if w.begin_repair(self.p):
                        self.start_weave(now, False, w)
                        return
        if (not CFG["realistic"] and (free or st in ("weave", "inspect")) and not UI_OPEN and not EDIT_MODE and CFG["haul"]
                and M["armed"] and idle >= CFG["idle_seconds"] and now > self.cool
                and M["owner"] is None):
            if self.web is None:
                self.start_weave(now, True)
            destination = self.web.catch_point() if self.web is not None else None
            if destination is not None:
                self.go("haul_go", now, self.travel_timeout(d))
                M["owner"] = self
                return
        if st == "sleep":
            if not self.home_valid() or self.home_web.contact_at(self.p, max(10, 14 * self.s)) is None:
                self.request_sleep(now, max(2, self.until - now))
            elif now > self.until:
                self.go("idle", now, 0.5)
            else:
                place = self.home_web.position(self.home_node)
                desired = place + self.sleep_offset
                if dist(self.p, desired) < 25:
                    self.p = lerp(self.p, desired, 1 - math.exp(-8 * dt))
        elif st in ("home", "rest_go"):
            if not self.home_valid():
                self.home_web, self.home_node = self.home_site(central=bool(self.home_sleep), allow_anchor=not self.home_sleep)
            if self.home_web is None:
                return self.go("idle", now, 1)
            self.target = self.home_web.position(self.home_node)
            if self.walk_distance(self.target) < max(6, 8 * self.s):
                self.arrive_home(now)
            elif now > self.until:
                self.go("idle", now, 1)
        elif st == "idle":
            if now > self.until:
                for w in self.webs:
                    if w.damaged() and now >= w.repair_after and w.job != "repair":
                        w.begin_repair(self.p)
                    if w.job:
                        return self.start_weave(now, False, w)
                if not self.webs:
                    return self.start_weave(now, True)
                if self.cognition is not None:
                    return self.cog_execute_normal(now, cur, self.cognition.choose(now, (self.p.x(), self.p.y())))
                r = random.random()
                if r < 0.55:
                    self.target = self.random_point()
                    self.go("wander", now, 14)
                elif r < 0.75:
                    self.go("curious", now, random.uniform(5, 9))
                elif r < 0.85:
                    self.request_sleep(now, random.uniform(8, 18))
                else:
                    self.go("idle", now, random.uniform(0.8, 2.5))
        elif st == "wrap":
            m = find_moth(self.wrap_id)
            if m is None or m.state not in ("wrapping", "feeding", "cutting"):
                self.go("idle", now, 3.5)
            else:
                self.until = now + 1.0                        # fica enquanto houver trabalho com a presa
                self.hand_target = QPointF(m.hand_point())    # patas dianteiras trabalham a seda
                self.target = QPointF(self.p)
                to = m.p - self.p
                want = math.atan2(to.y(), to.x()) + .55 * math.sin(now * 2.2)
                self.h += wrap(want - self.h) * min(1.0, dt * 4)
        elif st == "hunt":
            m = find_moth(self.hunt_id)
            if m is None or not m.huntable() or now > self.until:
                self.cog_report(OutcomeStatus.FAILED if self.cognition is not None else None)
                self.go("idle", now, 1.0)
            else:
                self.target = QPointF(m.p)
                if dist(self.p, m.p) < max(40, 70 * self.s):
                    if self.hunt_kill(m, now):
                        self.go("wrap", now, m.work_s + .5)
                    else:
                        self.go("idle", now, 4.0)
        elif st == "wander":
            if dist(self.p, self.target) < 20 or now > self.until:
                if self.cognition is not None:
                    self.cog_report(OutcomeStatus.SUCCESS if dist(self.p, self.target) < 20
                                    else OutcomeStatus.EXPIRED)
                self.go("idle", now, random.uniform(0.6, 3))
            elif random.random() < 0.004:
                self.go("idle", now, random.uniform(0.3, 1.0))
        elif st == "curious":
            self.target = QPointF(cur)
            if now > self.until:
                if self.cognition is not None:
                    self.cog_report(OutcomeStatus.SUCCESS)
                self.go("idle", now, 1)
        elif st == "inspect":
            self.target = QPointF(self.inspect_point)
            if self.inspect_web in self.webs:
                self.hand_web = self.inspect_web
                self.hand_target = self.aim_forelegs(self.inspect_web, self.inspect_point)
            if dist(self.p, self.inspect_point) < 20:
                if self.inspect_arrived is None:
                    self.inspect_arrived = now
                elif now - self.inspect_arrived > 1.2:
                    self.go("idle", now, 1)
            elif now > self.until:
                self.go("idle", now, 1)
        elif st == "flee":
            if not self.home_valid():
                self.home_web, self.home_node = self.home_site(allow_anchor=True)
            if now - self.fear_started < .22 or self.home_web is None:
                v = self.p - self.fear_origin
                n = math.hypot(v.x(), v.y()) or 1.0
                self.target = self.p + QPointF(v.x() / n * 150, v.y() / n * 150)
            else:
                self.target = self.home_web.position(self.home_node)
                if self.walk_distance(self.target) < max(6, 8 * self.s):
                    return self.arrive_home(now)
            if now > self.until:
                if self.home_web is not None:
                    self.go("home", now, self.travel_timeout(dist(self.p, self.target)))
                else:
                    self.go("idle", now, .8)
        elif st == "weave":
            self.lay_heading = None
            w = self.web
            if w is None:
                return self.go("idle", now, 1)
            if w.damaged() and now >= w.repair_after and w.job in ("build", "trim"):
                w.begin_repair(self.p)
                self.weave_route, self.route_key = [], None
            current = w.current(self.p)
            if current is None:
                return self.go("idle", now, 2)
            index, reverse = current
            f = w.fibers[index]
            start_id, start, tip = w.step_target(index, reverse)
            following = w.following_endpoint(index, reverse)
            continuing = self.weave_last_end == start_id
            if now < self.pause:
                self.target = QPointF(self.p)
            elif ((f.progress == 0 or f.trimming and f.trim_progress == 0)
                  and not continuing and self.walk_distance(start) > 14):
                key = (id(w), index, reverse, w.revision)
                if self.route_key != key:
                    self.weave_route = w.route(self.p, start_id)
                    self.route_key = key
                while self.weave_route and self.walk_distance(w.position(self.weave_route[0])) < 13:
                    self.weave_route.pop(0)
                self.target = w.position(self.weave_route[0]) if self.weave_route else start
                if len(self.weave_route) > 1:
                    self.steer_hint = w.position(self.weave_route[1])
            else:
                end = w.projected_end(f.a if reverse else f.b, start_id)
                self.target, self.lay_heading = self.lay_pose(start, end, tip)
                self.hand_web, self.hand_target = w, self.aim_forelegs(w, tip)
                if f.progress > 0:
                    self.steer_hint = following if following is not None else end
                complete = w.advance_at(index, reverse, self.spinneret_pos())
                if complete:
                    self.route_key = None
                    self.weave_last_end = f.a if reverse else f.b
                    self.rear_fix_until = now + random.uniform(0.14, 0.24)
                    if f.pause and following is None:
                        self.pause = now + random.uniform(0.25, 0.55)
                if 0 < f.progress < 1 and not f.trimming:
                    self.active_silk = w, index
        elif st == "haul_go":
            if (UI_OPEN or EDIT_MODE or not CFG["haul"] or now > self.until or idle < CFG["idle_seconds"] - 0.5
                    or M["owner"] not in (None, self) or self.web is None):
                if now > self.until:
                    M["armed"] = False
                self.go("idle", now, 1)
            else:
                self.target = cur + QPointF(0, self.body_height * self.s * HEIGHT_PROJECTION)
                if dist(self.grip_point(), cur) < max(7, 11 * self.s) or d < 13:
                    anchor = self.web.catch_node()
                    if anchor is None:
                        self.end_haul(now, rearm=True)
                        return
                    self.haul_anchor = anchor
                    M["owner"], self.cset = self, QPointF(cur)
                    self.tether_pos = QPointF(cur)
                    to = self.web.position(anchor) - cur
                    length = math.hypot(to.x(), to.y()) or 1.0
                    self.haul_dir = QPointF(to.x() / length, to.y() / length)
                    self.go("haul", now, self.travel_timeout(length))
        elif st == "haul":
            moved = dist(cur, self.cset) > 4
            if UI_OPEN or EDIT_MODE or not CFG["haul"] or self.web is None or now > self.until or moved:
                self.end_haul(now, rearm=moved)
            else:
                w = self.web
                self.hand_web, self.hand_target = w, QPointF(cur)
                w.rebuild_graph()
                if self.haul_anchor not in w._supported:
                    self.haul_anchor = w.catch_node()
                if self.haul_anchor is None:
                    self.end_haul(now, rearm=True)
                    return
                destination = w.position(self.haul_anchor)
                if dist(destination, self.cset) < 12:
                    center = QPointF(self.cset)
                    self.end_haul(now)
                    if CFG["cocoon"]:
                        self.cocoon_web = w
                        self.cocoon_center = center
                        self.cocoon_steps = w.make_cocoon(center, self.s)
                        self.cocoon_index = 0
                        if self.cocoon_steps:
                            self.route_key = None
                            self.go("cocoon", now, 60)
                else:
                    reach = 30 * self.s
                    self.haul_goal = destination + self.haul_dir * reach + QPointF(
                        0, self.body_height * self.s * HEIGHT_PROJECTION)
                    self.target = QPointF(self.haul_goal)
        elif st == "cocoon":
            w = self.cocoon_web
            if (w not in WEBS or not w.cocoon_active(self.cocoon_steps)
                    or UI_OPEN or EDIT_MODE or dist(cur, self.cocoon_center) > 1.5
                    or now > self.until or self.cocoon_index >= len(self.cocoon_steps)):
                self.go("idle", now, 2)
                return
            index, reverse = self.cocoon_steps[self.cocoon_index]
            f = w.fibers[index]
            if f.broken:
                self.go("idle", now, 2)
                return
            start_id, start, tip = w.step_target(index, reverse)
            if f.progress == 0 and self.walk_distance(start) > 14:
                key = (id(w), index, w.revision)
                if self.route_key != key:
                    self.weave_route = w.route(self.p, start_id)
                    self.route_key = key
                while self.weave_route and self.walk_distance(w.position(self.weave_route[0])) < 13:
                    self.weave_route.pop(0)
                self.target = w.position(self.weave_route[0]) if self.weave_route else start
                if len(self.weave_route) > 1:
                    self.steer_hint = w.position(self.weave_route[1])
            else:
                self.target = tip
                self.hand_web, self.hand_target = w, self.aim_forelegs(w, tip)
                if f.progress > 0:
                    self.steer_hint = w.projected_end(f.a if reverse else f.b, start_id)
                if self.walk_distance(tip) < 26:
                    if w.advance(index, reverse, max(110, CFG["thread_speed"]) * dt):
                        self.cocoon_index += 1
                        self.route_key = None
                    else:
                        _, _, self.target = w.step_target(index, reverse)
                if 0 < f.progress < 1:
                    self.active_silk = w, index

    def move_body(self, dt, cur):
        if CFG["realistic"]:
            return self.real.move(dt, cur)
        return self.move_body_normal(dt, cur)

    def move_body_normal(self, dt, cur):
        st, s = self.state, self.s
        if st == "drag":
            new = cur + self.drag_off
            self.vel = QPointF((new.x() - self.p.x()) / max(dt, 1e-3),
                               (new.y() - self.p.y()) / max(dt, 1e-3))
            self.p, self.speed, self.drive = new, 0.0, 0.0
            self.turn_rate = 0.0
            self.h += math.sin(self.phase * 3) * dt * 1.5
            return
        b = bounds()
        want = 0.0
        turn_goal = 0.0
        travel = None
        if st in SPEED:
            target = self.walk_point(self.target)
            if self.steer_hint is not None:
                distance_to_target = dist(self.p, target)
                onward = self.steer_hint - target
                length = math.hypot(onward.x(), onward.y())
                if length > 1e-4 and distance_to_target < 18:
                    target += onward * (min(9 * (1 - distance_to_target / 18), length * .45) / length)
            to = target - self.p
            distance = math.hypot(to.x(), to.y())
            if st == "haul":
                diff = wrap(math.atan2(-self.haul_dir.y(), -self.haul_dir.x()) - self.h)
            else:
                diff = 0.0 if distance < 2 else wrap(math.atan2(to.y(), to.x()) - self.h)
            rate = 10 if st in ("flee", "home", "haul_go") else 6.5
            turn_goal = bounded(diff * 8, -rate, rate)
            base = SPEED[st]
            if st == "weave":
                base = max(base, CFG["thread_speed"] * 1.6)
            if st not in ("flee", "home"):
                base = min(base, max(45, 95 * math.sqrt(s / .5)))
            if st in ("haul", "inspect", "wander", "weave", "cocoon", "home", "rest_go"):
                base = min(base, distance * 5)
            if st == "curious" and dist(cur, self.p) < 60:
                base = 0
            if st == "haul":
                want = base * max(.2, math.cos(diff) ** 2)
                travel = to * (1 / distance) if distance > 1e-4 else QPointF()
            else:
                want = base * max(0.0, math.cos(diff)) ** 2 if distance >= 2 else 0.0
        angular_acc = 35 * dt
        self.turn_rate += bounded(turn_goal - self.turn_rate, -angular_acc, angular_acc)
        self.h = wrap(self.h + self.turn_rate * dt)
        acceleration = (200 if want > self.drive else 320) * math.sqrt(s / .5) * dt
        self.drive += bounded(want - self.drive, -acceleration, acceleration)
        k = math.exp(-5 * dt)
        self.slide = QPointF(self.slide.x() * k, self.slide.y() * k)
        wanted_vel = (travel * self.drive if travel is not None else rot(self.drive, 0, self.h)) + self.slide
        delta = self.supported_motion(QPointF(wanted_vel.x() * dt, wanted_vel.y() * dt))
        raw = self.p + delta
        m = self._body_margin()
        x = min(max(raw.x(), b.left() + m), b.right() - m)
        y = min(max(raw.y(), b.top() + m), b.bottom() - m)
        if (x, y) != (raw.x(), raw.y()):
            delta = QPointF(x - self.p.x(), y - self.p.y())
            if st in ("wander", "flee"):
                self.target = self.random_point()
        self.p = QPointF(x, y)
        self.vel = delta * (1 / max(dt, 1e-4))
        self.speed = math.hypot(self.vel.x(), self.vel.y())

    def pull_cursor(self, dt):
        r = bounds()
        target = self.grip_point()
        # Mantém alvo e cursor dentro da tela durante o arraste.
        target = QPointF(bounded(target.x(), r.left() + 4, r.right() - 4),
                         bounded(target.y(), r.top() + 4, r.bottom() - 4))
        delta = target - self.tether_pos
        distance = math.hypot(delta.x(), delta.y())
        if distance > 0:
            self.tether_pos += delta * min(1.0, 260 * dt / distance)
        next_cursor = QPointF(int(bounded(self.tether_pos.x(), r.left() + 4, r.right() - 4)),
                              int(bounded(self.tether_pos.y(), r.top() + 4, r.bottom() - 4)))
        if next_cursor != self.cset:
            set_cursor(next_cursor)
        self.cset = next_cursor
        self.cur = QPointF(self.cset)
        M["pos"] = QPointF(self.cset)

    def foot_contact(self, point, radius):
        best = None
        for web in self.webs:
            contact = web.contact_at(point, radius)
            if contact is not None and (best is None or contact[2] < best[3]):
                index, t, distance2 = contact
                best = web, index, t, distance2
        return None if best is None else best[:3]

    def planted_count(self):
        return sum(1 for l in self.legs if not l.lost and (l.t is None or l.t < 0) and l.manip <= .08)

    def plant_foot(self, leg, impact=False):
        if CFG["realistic"]:
            grip = self.real.foot_support(leg.foot, max(5, 8 * self.s + 2))
            leg.grip = grip
            if grip is not None:
                leg.foot = grip.point()
                if grip.kind == "probe":
                    grip.owner.touch(time.perf_counter())
        contact = self.foot_contact(leg.foot, max(4, 8 * self.s + 2))
        leg.contact = contact
        if CFG["realistic"]:
            leg.lost = leg.grip is None and contact is None      # pata no ar: sem seda nem borda
        if contact is None:
            return
        web, index, t = contact
        point = web.contact_point(index, t)
        if point is not None:
            leg.foot = point
            if impact:
                velocity = (leg.dst - leg.src) * (1 / max(.05, leg.duration))
                web.footfall(index, t, bounded(6 * (self.s / .5) ** 2, 1, 45), velocity)

    def step_legs(self, dt):
        s = self.s
        shift = QPointF()
        if CFG["realistic"]:
            lift = self.body_height * s * HEIGHT_PROJECTION
            pose, g = self.real.pose, self.real.attach
            g = g if g is not None and g.valid() else None
            if g is not None and g.kind == "edge" and pose in ("walk", "side"):
                # Na borda ela se encosta nela (o apoio fica ao alcance das patas).
                out = g.point() - self.p
                n = math.hypot(out.x(), out.y()) or 1.0
                shift = QPointF(out.x() / n * .55 * lift, out.y() / n * .55 * lift)
                if pose == "side":
                    shift += QPointF(0, .75 * lift)
            elif g is not None and pose in ("hang", "cling"):
                # Pendurada/agarrada: o corpo fica ao lado do fio (embaixo dele), nunca ao longo dele.
                tan = self.real.tangent(g)
                if tan is not None:
                    n = QPointF(-tan.y(), tan.x())
                    if abs(tan.y()) > .8:
                        n = QPointF(1 if self.p.x() < self.real.screen.center().x() else -1, 0)
                    elif n.y() < 0:
                        n = QPointF(-n.x(), -n.y())
                    k = (1.7 if pose == "hang" else 1.25) * lift
                    shift = QPointF(n.x() * k, n.y() * k)
                else:
                    shift = QPointF(0, 1.7 * lift)
        self.pose_shift = lerp(self.pose_shift, shift, 1 - math.exp(-9 * dt))
        if CFG["realistic"] and self.real.phase in ("fall", "rise", "swing", "reinforce",
                                                   "descend", "climbback"):
            phase = self.real.phase
            target_fold = .56 if phase in ("fall", "rise") else .82
            if phase == "rise":
                target_fold = .56 + .44 * bounded(
                    (time.perf_counter() - self.real.started) / .65, 0, 1)
            self.fold += (target_fold - self.fold) * min(1, dt * 9)
            height = (12 if phase == "fall" else
                      9 + 13 * bounded((time.perf_counter() - self.real.started) / .65, 0, 1)
                      if phase == "rise" else 16)
            self.body_height += (height - self.body_height) * min(1, dt * 8)
            for leg in self.legs:
                goal = self.rest_pos(leg)
                if phase == "fall":
                    wave = math.sin(self.phase * 12 + leg.k * 1.8 + leg.side)
                    goal += rot(wave * 10 * s, leg.side * 8 * s, self.h)
                elif phase in ("swing", "reinforce", "descend", "climbback") and self.real.rope:
                    if leg.k < 2:
                        t = bounded(self.real.t + (leg.k * .04 - .025), 0, 1)
                        q = self.real.rope.point(t)
                        hip = self.hip_pos(leg)
                        d = dist(hip, q)
                        limit = (FEMUR + TIBIA) * s * LEN[leg.k] * .85
                        if d > limit:
                            q = hip + (q - hip) * (limit / d)
                        goal = q + rot(0, leg.side * 2 * s, self.h)
                leg.foot = lerp(leg.foot, goal, min(1, dt * 12))
                leg.t, leg.contact, leg.grip, leg.manip = None, None, None, 0.0
                leg.lift = .5 if phase == "fall" else .18
            return
        self.fold += ((0.5 if self.state == "sleep" else 1.0) - self.fold) * min(1.0, dt * 4)
        height = 9 if self.state == "sleep" else 17 if self.state == "drag" else 19 if self.state == "weave" else 22
        self.body_height += (height - self.body_height) * min(1.0, dt * 5)
        if self.state == "drag":
            for leg in self.legs:
                rest = self.rest_pos(leg)
                w = math.sin(self.phase * 9 + leg.group * 2 + leg.rest[0]) * 12 * s
                leg.foot = lerp(leg.foot, QPointF(rest.x() + w, rest.y() - w * 0.6), min(1.0, dt * 10))
                leg.t, leg.lift, leg.contact, leg.manip = None, 0.6, None, 0.0
            return

        reach = self.hand_target is not None and dist(self.p, self.hand_target) < 70 * s + 10
        for leg in self.legs:
            desired = float(reach and leg.k == 0)
            leg.manip += (desired - leg.manip) * min(1.0, dt * 14)
            if leg.manip > .08:
                leg.t, leg.contact = None, None
                continue
            if leg.t is None or leg.t < 0:
                if CFG["realistic"] and leg.grip is not None:
                    if leg.grip.valid():
                        leg.foot = leg.grip.point()
                        if leg.grip.kind == "probe":
                            leg.grip.owner.touch(time.perf_counter())
                    else:
                        leg.grip = None
                if leg.contact is not None:
                    web, index, t = leg.contact
                    point = web.contact_point(index, t) if web in self.webs else None
                    if point is None:
                        leg.contact = None
                    else:
                        leg.foot = point
                if leg.contact is None and (not CFG["realistic"] or leg.grip is None):
                    self.plant_foot(leg)
        walking = [leg for leg in self.legs if leg.manip <= .08]

        # Os pés em apoio não acompanham o corpo. Só mudam de lugar na passada.
        active = any(leg.t is not None for leg in walking)
        if not active:
            errors = [max((dist(leg.foot, self.rest_pos(leg)) if not leg.lost else 9 * s
                           for leg in walking if leg.group == g), default=0)
                      for g in (0, 1)]
            threshold = 5 * s
            if max(errors) > threshold:
                alternate = 1 - self.last_step_group
                group = alternate if errors[alternate] > threshold * 0.5 else errors.index(max(errors))
                self.last_step_group = group
                dur = bounded(0.105 * math.sqrt(s / 0.5), 0.07, 0.17)
                for leg in walking:
                    if leg.group != group:
                        continue
                    hx, hy = leg.hip
                    x = (hx + (leg.rest[0] - hx) * self.fold) * s
                    y = (hy + (leg.rest[1] - hy) * self.fold) * s
                    lead = (self.vel * (dur * 0.8) if self.state == "haul"
                            else rot(self.drive * dur * 0.8, 0, self.h))
                    limit, length = 24 * s, math.hypot(lead.x(), lead.y())
                    if length > limit:
                        lead = QPointF(lead.x() * limit / length, lead.y() * limit / length)
                    heading = self.h + self.turn_rate * dur * 0.55
                    destination = self.p + lead + rot(x, y, heading)
                    if CFG["realistic"]:
                        r = self.real.screen
                        destination = QPointF(bounded(destination.x(), r.left(), r.right()),
                                              bounded(destination.y(), r.top(), r.bottom()))
                        grip = self.real.leg_target(
                            leg, self.real.ideal_foot(leg, destination, lead, heading))
                        if grip is None:                          # nada para segurar ao alcance
                            leg.lost = True
                            continue
                        destination = grip.point()
                    leg.src, leg.dst = QPointF(leg.foot), destination
                    leg.grip = None
                    leg.duration = dur
                    leg.t = -0.055 * ((leg.k + (leg.side > 0)) % 3)
        for leg in walking:
            if leg.t is None:
                if CFG["realistic"] and leg.lost:                 # procurando onde segurar
                    leg.foot = lerp(leg.foot, self.rest_pos(leg), min(1.0, dt * 6))
                    leg.lift = max(leg.lift, .35)
                else:
                    leg.lift = max(0.0, leg.lift - dt * 12)
                continue
            leg.t += dt / leg.duration
            if leg.t < 0:
                leg.lift = 0.0
                continue
            leg.contact = None
            if leg.t >= 1:
                leg.foot, leg.t, leg.lift = leg.dst, None, 0.0
                self.plant_foot(leg, impact=True)
            else:
                e = leg.t * leg.t * (3 - 2 * leg.t)
                leg.foot = lerp(leg.src, leg.dst, e)
                leg.lift = math.sin(math.pi * leg.t) ** 0.85

        now_t = time.perf_counter()
        if now_t < self.rear_fix_until:
            # Gesto biomecânico: pata traseira (4º par) do lado ativo recua para colar/testar a seda.
            rear_legs = [lg for lg in self.legs if lg.k == 3]
            ref = self.hand_target if self.hand_target is not None else self.target
            rear = min(rear_legs, key=lambda lg: dist(self.hip_pos(lg), ref)) if rear_legs else self.legs[3]
            goal = self.spinneret_pos() + rot(4 * s, rear.side * 3 * s, self.h)
            rear.foot = lerp(rear.foot, goal, min(1.0, dt * 18))
            rear.lift = 0.25
        for leg in self.legs:
            if leg.manip <= .08:
                continue
            hip = self.hip_pos(leg)
            if reach:
                pulse = math.sin(self.phase * 11 + leg.side * math.pi / 2)
                goal = self.hand_target + rot(-(3 + 3 * pulse) * s, leg.side * 3 * s, self.h)
                dx, dy = goal.x() - hip.x(), goal.y() - hip.y()
                length = math.hypot(dx, dy)
                dz = self.body_height * s * .85
                limit = math.sqrt(max(1, ((FEMUR + TIBIA) * s * LEN[0] * .94) ** 2 - dz ** 2))
                if length > limit:
                    goal = hip + QPointF(dx * limit / length, dy * limit / length)
                leg.foot = lerp(leg.foot, goal, min(1.0, dt * 20))
                leg.lift = .12 + .08 * max(0, pulse)
                if (self.hand_web is not None and pulse > 0
                        and dist(leg.foot, self.hand_target) < max(5, 10 * s)):
                    pull = rot(-1, leg.side * .3, self.h) * (leg.manip * pulse)
                    self.hand_web.tug_by_paw(self.hand_target, pull, max(4, 7 * s), dt)
            else:
                leg.foot = lerp(leg.foot, self.rest_pos(leg), min(1.0, dt * 14))
                leg.lift *= max(0.0, 1 - dt * 12)

    def cognitive_position_valid(self, pos):
        point = QPoint(round(pos[0]), round(pos[1]))
        return any(sc.availableGeometry().contains(point) for sc in QGuiApplication.screens())

    def cognitive_web_signal(self):
        """Sinal somente-leitura da teia para a cognição (atualiza a cada 1 s)."""
        now = time.perf_counter()
        if now - self.cog_web_cache[0] < 1.0:
            return self.cog_web_cache[1]
        if not self.webs:
            signal = WebSignal()
        else:
            total = broken = 0
            strain = 0.0
            for w in self.webs:
                for f in w.fibers:
                    if not f.retired and not f.doubled:
                        total += 1
                        broken += 1 if f.broken else 0
                    if f.kind in ("anchor", "frame") and f.progress >= 1 and not f.broken and not f.retired:
                        a, b = w.nodes[f.a], w.nodes[f.b]
                        strain = max(strain, math.hypot(a.x - b.x, a.y - b.y) / max(f.length, 1.0) - 1.0)
            signal = WebSignal(integrity=1.0 - broken / max(1, total), tension_delta=max(0.0, strain),
                               anchor_available=any(bool(w.anchors) for w in self.webs))
        self.cog_web_cache = (now, signal)
        return signal

    def cognitive_route_ok(self, spider_pos, prey_pos):
        """A presa só é alcançável se houver um apoio real (fio ou borda) até onde ela está."""
        now = time.perf_counter()
        for m in MOTHS:
            if m.huntable() and abs(m.p.x() - prey_pos[0]) < 3 and abs(m.p.y() - prey_pos[1]) < 3:
                break
        else:
            return False
        if not CFG["realistic"]:
            return True
        hit = self.reach_cache.get(m.id)
        if hit is None or now - hit[0] > 1.0:
            grip = m.grip()
            hit = (now, grip is not None and self.real.can_reach(grip))
            self.reach_cache[m.id] = hit
        return hit[1]

    def huntable_snapshots(self):
        now = time.perf_counter()
        return [FlySnapshot(m.id, (m.p.x(), m.p.y()), m.expires_at if m.state != "cocoon" else now + 30.0,
                            "pinned" if m.state in ("stuck", "cocoon") else "active")
                for m in MOTHS if m.huntable()]

    def hunt_kill(self, moth, now):
        """A aranha alcança a presa: a mariposa morre (animação) e a aranha se alimenta."""
        ok = moth is not None and moth.huntable() and dist(self.p, moth.p) < max(46, 84 * self.s)
        if ok:
            if moth.state == "cocoon":
                moth.begin_feed(now, self)
            elif moth.state == "shriveled":
                moth.begin_cut(now, self)
            else:
                moth.begin_wrap(now, self, MOTH["mgr"])
            self.wrap_id = moth.id
            self.cog_report(OutcomeStatus.SUCCESS)
        else:
            self.cog_report(OutcomeStatus.FAILED)
        self.hunt_id = None
        return ok

    def cog_begin(self, intent, now):
        self.cog_active = (intent.kind, intent.target_pos, now)

    def cog_report(self, status, cause=""):
        """Devolve à cognição o resultado do que ela propôs (é assim que a memória aprende)."""
        if self.cognition is None or self.cog_active is None:
            return
        kind = self.cog_active[0]
        self.cog_active = None
        self.cognition.record_outcome(ActionOutcome(
            intent_kind=kind, status=status, pos=(self.p.x(), self.p.y()),
            timestamp=time.perf_counter(), cause=cause))

    def cog_execute_normal(self, now, cur, intent):
        """Modo normal: traduz a intenção nos estados nativos (a cognição só propõe)."""
        self.cog_begin(intent, now)
        kind = intent.kind
        if kind == IntentKind.FLEE_TO:
            self.startle(now, cur)
        elif kind == IntentKind.INVESTIGATE:
            target = intent.target_pos or (cur.x(), cur.y())
            self.target = self.walk_point(QPointF(*target))
            self.go("curious", now, max(3.0, intent.ttl_s))
        elif kind == IntentKind.EXPLORE_CELL:
            target = intent.target_pos or (self.p.x(), self.p.y())
            self.target = self.walk_point(QPointF(*target))
            self.go("wander", now, max(6.0, min(14.0, intent.ttl_s * 2)))
        elif kind == IntentKind.REST_AT:
            self.request_sleep(now, random.uniform(8, 18))
        elif kind == IntentKind.HUNT_FLY and find_moth(intent.target_id) is not None:
            self.hunt_id = intent.target_id
            self.go("hunt", now, 14)
        elif kind in (IntentKind.REPAIR_WEB, IntentKind.BUILD_WEB, IntentKind.STALK_CURSOR, IntentKind.HUNT_FLY):
            self.cog_active = None             # reparo/construção já têm rotina própria; caça não é ativada
            self.target = self.random_point()
            self.go("wander", now, 14)
        else:
            self.cog_active = None
            self.go("idle", now, max(0.8, min(3.0, intent.ttl_s)))

    def watchdog(self, now):
        """Rede de segurança: sem nenhum progresso por WATCHDOG_S, replaneja em 3 etapas."""
        busy = self.state in ("weave", "cocoon", "inspect", "home", "rest_go", "haul_go", "haul", "hunt")
        if CFG["realistic"]:
            busy = busy or self.real.phase in ("travel", "work", "swing", "reinforce", "descend",
                                               "climbback", "settle")
        if not busy or self.state in ("drag", "wrap") or now < self.pause or now < self.rear_fix_until:
            self.wd_mark, self.wd_since, self.wd_level = None, now, 0
            return
        w, silk = self.web, 0
        if self.active_silk is not None:
            wb, idx = self.active_silk
            silk = round(wb.fibers[idx].progress * 40) if idx < len(wb.fibers) else 0
        mark = (round(self.p.x() / 5), round(self.p.y() / 5), self.state,
                self.real.phase if CFG["realistic"] else "", getattr(w, "build_index", -1),
                silk, self.cocoon_index, len(self.real.path), len(self.weave_route))
        if mark != self.wd_mark:
            self.wd_mark, self.wd_since, self.wd_level = mark, now, 0
            return
        if now - self.wd_since < WATCHDOG_S:
            return
        self.wd_since = now
        level, self.wd_level = self.wd_level, self.wd_level + 1
        if level == 0:                      # 1) limpa rota, dica de direção e fio de segurança
            self.route_key, self.weave_route, self.steer_hint = None, [], None
            self.weave_last_end, self.hand_target = None, None
            if self.real.dragline is not None:
                self.real.dragline.broken, self.real.dragline = True, None
        elif level == 1:                    # 2) abandona o plano atual
            self.active_silk = None
            if CFG["realistic"]:
                self.real.cancel(now)
            else:
                self.go("idle", now, 1.5)
        else:                               # 3) sai do canto: puxa para dentro da tela e recomeça
            c = bounds().center()
            self.p = self.walk_point(lerp(self.p, QPointF(c), .25))
            self.wd_level = 0
            if CFG["realistic"]:
                self.real.reset(now)
            else:
                self.go("idle", now, 1.5)

    def tick(self):
        now = time.perf_counter()
        dt = min(now - self.last, 0.05)
        self.last = now
        cur = cursor_pos()
        cspeed = dist(cur, self.cur) / max(dt, 1e-3)
        self.cursor_previous = QPointF(self.cur)
        self.cur = cur
        track_mouse(now, cur)
        self.phase += dt
        buttons = mouse_buttons()
        if self.state == "drag":
            buttons = dict.fromkeys(buttons, False)
        feet = [leg.foot for leg in self.legs if leg.manip <= .08
                and (leg.t is None or leg.t < 0) and leg.lift < .2] if self.state != "drag" else []
        for web in self.webs:
            web.interact(now, cur, buttons)
            web.set_load_points(feet, bounded(6 * (self.s / .5) ** 2, 1, 45),
                                max(3, 8 * self.s + 2), dt)
            web.physics(dt, now)
            if web._tug and self.state in (*FREE, "inspect") and M["owner"] is None:
                i, t = web._tug
                f = web.fibers[i]
                self.inspect_point = lerp(web.position(f.a), web.position(f.b), t)
                self.inspect_web = web
                self.inspect_arrived = None
                self.go("inspect", now, 6)
        if self.cognition is not None:
            if self.cog_active is not None and now - self.cog_active[2] > 60.0:
                self.cog_report(OutcomeStatus.EXPIRED)
            if now >= self.cognition_rest_check_at:
                site = self.home_site(central=True)
                self.cognition_rest_cache = None
                if site[0] is not None:
                    point = site[0].position(site[1])
                    self.cognition_rest_cache = (point.x(), point.y())
                self.cognition_rest_check_at = now + 2.0
            self.cognition.observe(now=now, spider_pos=(self.p.x(), self.p.y()), cursor_pos=(cur.x(), cur.y()),
                                   cursor_speed=cspeed, sound_level=0.0, rest_spot=self.cognition_rest_cache,
                                   active_flies=self.huntable_snapshots())
            if CFG["realistic"] and self.real.action == "hunt":
                m = find_moth(self.hunt_id)
                if m is None or not m.huntable():
                    self.real.cancel(now)
        self.think(now, dt, cur, cspeed)
        self.move_body(dt, cur)
        if self.state == "haul":
            self.pull_cursor(dt)
        look = self.target if self.state in ("weave", "inspect", "cocoon", "flee", "home", "rest_go") else cur
        direction = rot(look.x() - self.p.x(), look.y() - self.p.y(), -self.h)
        length = math.hypot(direction.x(), direction.y())
        if length > 1:
            direction = QPointF(direction.x() / max(80, length), direction.y() / max(80, length))
        else:
            direction = QPointF()
        self.gaze = lerp(self.gaze, direction, min(1.0, dt * 6))
        self.step_legs(dt)
        for web in self.webs:
            if self.active_silk and self.active_silk[0] is web:
                web.set_working_silk(self.active_silk[1], self.spinneret_pos())
            else:
                web.set_working_silk()
        self.watchdog(now)
        self.side_screen = RealMotion.screen_at(self.p)
        side_view.update(self, self.side_screen, dt)
        self.move(int(self.p.x() - self.half), int(self.p.y() - self.half))
        self.update()

    def delete(self):
        """Remove a aranha (e a teia dela) da tela."""
        self.real.dispose()
        if M["owner"] is self:
            M["owner"], M["moved"] = None, time.perf_counter()
        self.timer.stop()
        for web in self.webs:
            web.dispose()
        self.webs.clear()
        self.web = None
        if self in SPIDERS:
            SPIDERS.remove(self)
        self.close()
        self.deleteLater()

    # ---------- desenho ----------
    def draw_legs(self, p, joints, off, col=None):
        s = self.s
        cap = (Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        for leg, (hip, knee, foot) in joints:
            w = 1.25 if leg.k == 0 else 1.0                           # primeiro par mais robusto
            h, k, f = hip - off, knee - off, foot - off
            p.setPen(QPen(col or QColor(40, 30, 25), 7.0 * s * w, *cap))
            p.drawLine(h, k)
            p.setPen(QPen(col or QColor(58, 44, 35), 5.0 * s * w, *cap))
            p.drawLine(k, f)
            if col is None:
                p.setPen(QPen(QColor(150, 120, 90, 70), 1.3 * s, *cap))   # brilho dos pelos
                p.drawLine(h, k)
                p.drawLine(k, f)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(69, 51, 39))
                p.drawEllipse(k, 3.0 * s * w, 2.7 * s * w)
                p.setPen(QPen(QColor(20, 15, 12), 3.2 * s * w, *cap))     # ponta (tarso) escura
                p.drawLine(lerp(k, f, 0.7), f)

    def draw_body(self, p, body, shadow=False):
        s = self.s
        cap = (Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.save()
        p.translate(body)
        p.rotate(math.degrees(self.h))
        if CFG["realistic"] and self.real.pose in ("side", "hang", "cling"):
            p.scale(1, .78)
        p.setPen(Qt.NoPen)
        carapace = QRectF(-10 * s, -14 * s, 30 * s, 28 * s)
        if shadow:
            p.setBrush(Qt.black)
            p.drawEllipse(QPointF(-23 * s, 0), 22 * s, 17 * s)
            p.drawRoundedRect(carapace, 10 * s, 10 * s)
            p.restore()
            return
        g = QRadialGradient(QPointF(-24 * s, -4 * s), 26 * s)        # abdômen marrom peludo
        g.setColorAt(0, QColor(112, 90, 70))
        g.setColorAt(0.6, QColor(62, 47, 38))
        g.setColorAt(1, QColor(24, 18, 15))
        p.setBrush(g)
        p.drawEllipse(QPointF(-23 * s, 0), 22 * s, 17 * s)
        p.setPen(QPen(QColor(176, 150, 118, 95), 2.2 * s, *cap))     # faixas claras de pelo
        for sd in (-1, 1):
            p.drawLine(QPointF(-8 * s, sd * 7 * s), QPointF(-34 * s, sd * 5 * s))
        p.setPen(QPen(QColor(20, 14, 11, 200), 2.4 * s, *cap))       # chevrons escuros
        for x, w in ((-12, 6.5), (-20, 6), (-28, 4.5)):
            p.drawLine(QPointF((x + 4) * s, 0), QPointF((x - 3) * s, -w * s))
            p.drawLine(QPointF((x + 4) * s, 0), QPointF((x - 3) * s, w * s))
        p.setPen(QPen(QColor(170, 145, 112, 80), 1.4 * s))           # franja de pelos na borda
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(-23 * s, 0), 22 * s, 17 * s)
        p.setPen(QPen(QColor(65, 48, 37), 2.5 * s, *cap))
        for side in (-1, 1):
            p.drawLine(QPointF(-42 * s, side * 2 * s), QPointF(-47 * s, side * 2.5 * s))
        g2 = QRadialGradient(QPointF(10 * s, 0), 22 * s)             # cefalotórax
        g2.setColorAt(0, QColor(78, 60, 48))
        g2.setColorAt(1, QColor(22, 16, 14))
        p.setPen(Qt.NoPen)
        p.setBrush(g2)
        p.drawRoundedRect(carapace, 10 * s, 10 * s)
        p.setBrush(QColor(170, 145, 112, 55))                        # tufos de pelo atrás dos olhos
        for sd in (-1, 1):
            p.drawEllipse(QPointF(-3 * s, sd * 8 * s), 5 * s, 4 * s)
        p.setPen(QPen(QColor(170, 145, 112, 70), 1.3 * s))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(carapace, 10 * s, 10 * s)
        p.setPen(Qt.NoPen)
        for sd in (-1, 1):                                           # quelíceras escuras
            p.setBrush(QColor(26, 18, 15))
            p.drawEllipse(QPointF(25 * s, sd * 3.4 * s), 3.4 * s, 3 * s)
            p.setBrush(QColor(120, 92, 68, 110))
            p.drawEllipse(QPointF(25.5 * s, sd * 3 * s - 0.8 * s), 1.1 * s, 0.8 * s)
        for sd in (-1, 1):                                           # pedipalpos que mexem
            wig = 0 if self.state == "sleep" else math.sin(self.phase * 7 + sd) * 1.6 * s
            tip = QPointF(30 * s, sd * 6.5 * s + wig)
            p.setPen(QPen(QColor(150, 124, 96), 2.8 * s, *cap))
            p.drawLine(QPointF(21 * s, sd * 8 * s), tip)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(196, 176, 146))
            p.drawEllipse(tip, 1.9 * s, 1.9 * s)
        awake = self.state != "sleep"

        def eye(x, y, r):
            c = QPointF(x * s, y * s)
            if awake:
                p.setBrush(QColor(70, 46, 28))                       # íris marrom
                p.drawEllipse(c, r * s, r * s)
                pupil = c + QPointF(self.gaze.x() * r * .18 * s, self.gaze.y() * r * .18 * s)
                p.setBrush(QColor(5, 5, 8))
                p.drawEllipse(pupil, r * .78 * s, r * .78 * s)
                p.setBrush(QColor(255, 255, 255, 120))               # reflexo discreto
                p.drawEllipse(pupil + QPointF(-r * .3 * s, -r * .35 * s), r * .2 * s, r * .2 * s)
            else:
                p.setBrush(QColor(24, 18, 16))
                p.drawEllipse(c, r * s, r * s)
        for sd in (-1, 1):                                           # 8 olhos: 2 enormes na frente
            eye(19, sd * 4.6, 5)
            eye(14.5, sd * 11, 2.7)
            eye(7, sd * 10.5, 3.2)
            eye(12, sd * 6.8, 1.1)
        p.restore()

    def paintEvent(self, _):
        s = self.s
        geometry = [(leg, self.leg_geometry(leg)) for leg in self.legs]
        joints = [(leg, self.project_leg(points)) for leg, points in geometry]
        shadows = [(leg, tuple(QPointF(x + z * 0.22, y + z * 0.15) for x, y, z in points))
                   for leg, points in geometry]
        off = QPointF(self.p.x() - self.half, self.p.y() - self.half)
        body = self.body_pos() - off
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        if self.side_edge:
            side_view.draw_side(self, p, off, self.side_screen, self.side_edge, FEMUR, TIBIA, LEN)
            return
        p.save()
        p.setOpacity(0.20)
        self.draw_legs(p, shadows, off, QColor(0, 0, 0))
        height = self.body_height * s
        self.draw_body(p, self.p + QPointF(height * 0.22, height * 0.15) - off, shadow=True)
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        for leg in self.legs:
            if leg.lift < 0.12:
                p.drawEllipse(leg.foot - off, 3.2 * s, 1.6 * s)
        if (self.state == "haul" or CFG["realistic"] and self.real.carrying or
                self.state == "haul_go" and dist(self.grip_point(), self.cur) < 28):
            tip = (self.cset if self.state == "haul" or self.real.carrying else self.cur) - off
            p.setPen(QPen(QColor(245, 245, 245, 210), max(1.0, 1.5 * s),
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(self.spinneret_pos() - off, tip)
        far = [(leg, pts) for leg, pts in joints if leg.foot.y() < self.p.y()]
        near = [(leg, pts) for leg, pts in joints if leg.foot.y() >= self.p.y()]
        self.draw_legs(p, far, off)
        self.draw_body(p, body)
        self.draw_legs(p, near, off)

    # ---------- mouse ----------
    def hit(self, gpos):
        pos = QPointF(gpos)
        if dist(pos, self.body_pos()) < max(16, 40 * self.s):
            return True
        for leg in self.legs:
            hip, knee, foot = self.leg_joints(leg)
            if any(dist(pos, nearest_on_segment(pos, a, b)) < max(4, 5 * self.s)
                   for a, b in ((hip, knee), (knee, foot))):
                return True
        return False

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.hit(e.globalPosition()):
            if CFG["realistic"]:
                self.real.reset(time.perf_counter())
            if M["owner"] is self:
                M["owner"], M["moved"] = None, time.perf_counter()
            self.drag_off = self.p - QPointF(e.globalPosition())
            self.go("drag", time.perf_counter(), 1e9)
        else:
            e.ignore()

    def mouseReleaseEvent(self, e):
        if self.state == "drag":
            v = QPointF(self.vel.x() * 0.4, self.vel.y() * 0.4)
            n = math.hypot(v.x(), v.y())
            if n > 900:
                v = QPointF(v.x() / n * 900, v.y() / n * 900)
            self.slide = v
            now = time.perf_counter()
            if CFG["realistic"]:
                self.go("idle", now, 1)
                self.real.fear_until = now + 2
                self.real.fall(now, v)
            else:
                self.startle(now, QPointF(e.globalPosition()))

    def contextMenuEvent(self, e):
        if not self.hit(e.globalPos()):
            e.ignore()
            return
        now = time.perf_counter
        m = QMenu(self)
        guard_menu(m)
        m.addAction("Criar nova teia neste monitor", lambda: self.start_weave(now(), True, notify=True))
        m.addAction("Reparar teia danificada mais próxima", lambda: self.repair_nearest(now()))
        m.addAction("Recomeçar teia mais próxima", lambda: self.restart_nearest(now()))
        m.addAction("Dormir", lambda: self.request_sleep(now(), 15))
        m.addAction("Assustar", lambda: self.startle(now(), cursor_pos()))
        a = m.addAction("Puxar o mouse para a teia")
        a.setCheckable(True)
        a.setChecked(CFG["haul"])
        a.toggled.connect(lambda v: (CFG.update(haul=v), save_settings()))
        add_edit_action(m)
        m.addAction("Configurações…", lambda: open_settings(self))
        m.addSeparator()
        m.addAction("Nova aranha", add_spider)
        if MOTH["mgr"] is not None:
            m.addAction("Soltar uma mariposa", spawn_moth)
        m.addAction("Excluir esta aranha", self.delete)
        m.addAction("Sair", QApplication.quit)
        m.exec(e.globalPos())


def add_spider(_checked=False):
    sp = Spider(CFG["scale"] * random.uniform(0.9, 1.1))
    SPIDERS.append(sp)
    sp.show()


def delete_one():
    if SPIDERS:
        SPIDERS[-1].delete()



def load_area():
    store = QSettings("DeskSpider", "DeskSpider")
    for sc in QGuiApplication.screens():
        raw = str(store.value("area/" + sc.name().replace("/", "_"), ""))
        try:
            values = tuple(max(0, int(v)) for v in raw.split(","))
        except ValueError:
            continue
        if len(values) == 4:
            AREA[sc.name()] = values


def save_area():
    store = QSettings("DeskSpider", "DeskSpider")
    for name, values in AREA.items():
        store.setValue("area/" + name.replace("/", "_"), ",".join(map(str, values)))
    store.sync()


AREA_EDITORS = []


class AreaEditor(QWidget):
    """Editor de margens por monitor; arraste as bordas e salve ou cancele."""
    GRAB = 28

    def __init__(self, sc):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.sc, self.drag, self.hover = sc, "", ""
        self.setGeometry(sc.geometry())
        self.full = QRect(0, 0, sc.geometry().width(), sc.geometry().height())
        self.sel = area(sc).translated(-sc.geometry().topLeft())
        box = QWidget(self)
        row = QHBoxLayout(box)
        for label, action in (("Salvar", lambda: close_area_editors(True)),
                              ("Tela inteira", self.reset),
                              ("Cancelar", lambda: close_area_editors(False))):
            button = QPushButton(label, box)
            button.clicked.connect(action)
            row.addWidget(button)
        box.adjustSize()
        box.move((self.full.width() - box.width()) // 2, self.full.height() // 2 + 30)

    def reset(self):
        self.sel = QRect(self.full)
        self.update()

    def margins(self):
        sel, full = self.sel, self.full
        return (sel.left(), sel.top(), full.right() - sel.right(), full.bottom() - sel.bottom())

    def hit(self, p):
        sel, g, found = self.sel, self.GRAB, ""
        if abs(p.x() - sel.left()) <= g:
            found += "l"
        elif abs(p.x() - sel.right()) <= g:
            found += "r"
        if abs(p.y() - sel.top()) <= g:
            found += "t"
        elif abs(p.y() - sel.bottom()) <= g:
            found += "b"
        return found

    def mousePressEvent(self, e):
        self.drag = self.hit(e.position().toPoint())

    def mouseReleaseEvent(self, e):
        self.drag = ""

    def mouseMoveEvent(self, e):
        p, sel, full = e.position().toPoint(), QRect(self.sel), self.full
        if self.drag:
            w, h = min(AREA_MIN, full.width()), min(AREA_MIN, full.height())
            if "l" in self.drag:
                sel.setLeft(max(0, min(p.x(), sel.right() - w + 1)))
            if "r" in self.drag:
                sel.setRight(min(full.right(), max(p.x(), sel.left() + w - 1)))
            if "t" in self.drag:
                sel.setTop(max(0, min(p.y(), sel.bottom() - h + 1)))
            if "b" in self.drag:
                sel.setBottom(min(full.bottom(), max(p.y(), sel.top() + h - 1)))
            self.sel = sel
        self.hover = self.drag or self.hit(p)
        cursors = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor,
                   "b": Qt.SizeVerCursor, "lt": Qt.SizeFDiagCursor, "rb": Qt.SizeFDiagCursor,
                   "rt": Qt.SizeBDiagCursor, "lb": Qt.SizeBDiagCursor}
        self.setCursor(cursors.get(self.hover, Qt.ArrowCursor))
        self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            close_area_editors(True)
        elif e.key() == Qt.Key_Escape:
            close_area_editors(False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 90))
        sel = self.sel.adjusted(2, 2, -2, -2)
        sides = {"l": (sel.topLeft(), sel.bottomLeft()), "r": (sel.topRight(), sel.bottomRight()),
                 "t": (sel.topLeft(), sel.topRight()), "b": (sel.bottomLeft(), sel.bottomRight())}
        for key, (a, b) in sides.items():
            color = QColor(255, 196, 40) if key in self.hover else QColor(40, 220, 255)
            for width, alpha in ((22, 40), (12, 90), (4, 255)):
                color.setAlpha(alpha)
                p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, b)
        p.setPen(QColor(255, 255, 255))
        p.drawText(self.rect().adjusted(0, -40, 0, -40), Qt.AlignCenter,
                   f"{self.sc.name()} · {self.sel.width()} x {self.sel.height()}\\n"
                   "Arraste as bordas. Enter salva, Esc cancela.\\n"
                   "Ao salvar, as aranhas e teias recomeçam.")


def open_area_editor():
    if AREA_EDITORS:
        return
    for sc in QGuiApplication.screens():
        editor = AreaEditor(sc)
        AREA_EDITORS.append(editor)
        editor.show()
        editor.raise_()
    if AREA_EDITORS:
        AREA_EDITORS[0].activateWindow()


def close_area_editors(save):
    changed = False
    for editor in AREA_EDITORS:
        if save:
            new = editor.margins()
            changed |= new != AREA.get(editor.sc.name(), (0, 0, 0, 0))
            AREA[editor.sc.name()] = new
        editor.close()
        editor.deleteLater()
    AREA_EDITORS.clear()
    if changed:
        save_area()
        QTimer.singleShot(0, restart_spiders)


def restart_spiders():
    count = len(SPIDERS)
    for spider in list(SPIDERS):
        spider.delete()
    SPIDERS.clear()
    for _ in range(count):
        add_spider()


def main():
    parser = argparse.ArgumentParser(description="Aranhas animadas na área de trabalho.")
    parser.add_argument("quantidade", nargs="?", type=int, default=1)
    parser.add_argument("tamanho", nargs="?", type=float,
                        help="escala de 0.3 a 1.5 para esta execução")
    args = parser.parse_args()
    if args.quantidade < 1:
        parser.error("a quantidade deve ser pelo menos 1")
    if args.tamanho is not None and not 0.3 <= args.tamanho <= 1.5:
        parser.error("o tamanho deve estar entre 0.3 e 1.5")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    load_settings()
    load_area()
    if args.tamanho is not None:
        CFG["scale"] = args.tamanho
    M["pos"], M["moved"] = cursor_pos(), time.perf_counter()
    initial_idle = system_idle_seconds()
    if initial_idle is not None:
        M["moved"] = max(0.0, M["moved"] - initial_idle)

    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor(30, 24, 22))
    q.drawEllipse(7, 12, 18, 14)
    q.drawRoundedRect(10, 4, 12, 12, 4, 4)
    q.setBrush(QColor(255, 255, 255))
    q.drawEllipse(12, 7, 3, 3)
    q.drawEllipse(17, 7, 3, 3)
    q.end()
    tray = QSystemTrayIcon(QIcon(pm))
    menu = QMenu()
    guard_menu(menu)
    menu.addAction("Nova aranha", add_spider)
    menu.addAction("Configurações…", lambda: open_settings())
    menu.addAction("Ajustar área da tela…", open_area_editor)
    add_edit_action(menu)
    menu.addAction("Soltar uma mariposa", spawn_moth)
    menu.addAction("Excluir uma aranha", delete_one)
    menu.addAction("Sair", app.quit)
    tray.setContextMenu(menu)
    tray.setToolTip("Desk Spider")
    tray.show()

    if setup_moths():
        MOTH["last"] = time.perf_counter()

        def _moth_tick():
            t = time.perf_counter()
            moth_step(t, min(0.05, t - MOTH["last"]))
            MOTH["last"] = t
        MOTH["timer"] = QTimer()
        MOTH["timer"].timeout.connect(_moth_tick)
        MOTH["timer"].start(16)
    for _ in range(args.quantidade):
        add_spider()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
