"""
 Установка:   pip install PySide6
Запуск:      python new_year_snow_v5.py


ГОРЯЧИЕ КЛАВИШИ
  Q - выход                   P - пауза / продолжить
  C - убрать весь снег        F - насыпать сугробы сразу
  I - вкл/выкл мышиное управление снегом
  L - лёгкий снег   N - обычный   B - метель
  A - ветер влево   D - ветер вправо   S - штиль
  G - гирлянды вкл/выкл   M - режим гирлянд (мигают / волна / ровно)
  U - снегоуборщик вкл/выкл   T - следующий снегоуборщик   K - вызвать его сейчас
"""
import ctypes
import json
import math
import os
import random
import sys
import time
from ctypes import wintypes

if sys.platform != "win32":
    sys.exit("Скрипт работает только в Windows.")

# Работаем в физических пикселях, чтобы координаты Qt и окон Windows совпадали
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")

try:
    from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
    from PySide6.QtGui import (QAction, QActionGroup, QBrush, QColor, QIcon,
                               QLinearGradient, QPainter, QPainterPath, QPen,
                               QPixmap, QPolygonF, QRadialGradient, QRegion)
    from PySide6.QtWidgets import (QApplication, QFileDialog, QMenu,
                                   QSystemTrayIcon, QWidget)
except ImportError:
    sys.exit("Не найден PySide6. Установите его командой:  pip install PySide6")

# ============================== НАСТРОЙКИ ==============================
FPS = 40                     # кадров в секунду (на 2-3 мониторах можно поставить 30)
FLAKES_MAX = 420             # максимум снежинок (метель использует все)
FLAKE_MIN, FLAKE_MAX = 8, 18 # размер снежинок, px (при масштабе 100%)
SPEED_MIN, SPEED_MAX = 35, 95    # скорость падения, px/сек
SWAY = 22                    # покачивание снежинок

# погода: count - сколько снежинок, speed - множитель скорости,
# wind/gust - ветер и порывы (px/сек), sway - множитель покачивания
WEATHER = {
    "light":    dict(count=110,        speed=0.75, wind=10,  gust=8,  sway=1.0),
    "normal":   dict(count=210,        speed=1.0,  wind=24,  gust=18, sway=1.0),
    "blizzard": dict(count=FLAKES_MAX, speed=1.7,  wind=120, gust=70, sway=0.4),
}
START_WEATHER = "normal"
START_WIND_DIR = 1           # 1 = вправо, -1 = влево, 0 = штиль

MAX_DRIFT_TASKBAR = 42       # макс. высота сугроба на панели задач, px
MAX_DRIFT_WINDOW = 15        # макс. высота снега на окнах, px
GROWTH = 8.0                 # скорость роста сугробов (1 = очень медленно, 8 = быстро, 15 = почти сразу)
REPOSE_DEG = 35              # угол откоса: меньше = рассыпчатее
GRAVITY = 1100               # гравитация, px/сек^2
BOUNCE_SPEED = 260           # быстрее этого крошки отскакивают
SHED_SPEED = 90              # скорость окна, с которой с него начинает сыпаться снег
MAX_CRUMBS = 900             # лимит летящих крошек
REFRESH_EVERY = 1            # опрос окон раз в N кадров
DESKTOP_ONLY = True          # True: снег виден только на рабочем столе (окна его закрывают)
SNOWMAN_ANIM = True          # анимация появления снеговика

PLOW_ENABLED = True          # снегоуборщик включён
PLOW_KIND = "tractor"        # tractor / retro / snowmobile / penguin / random / custom
PLOW_TRIGGER = 0.5           # когда сугроб на панели задач заполнен на столько (0..1), выезжает уборщик
PLOW_COOLDOWN = 25           # пауза между выездами уборщика, сек
GARLANDS = True              # гирлянды на окнах включены
GARLAND_MODE = "twinkle"     # twinkle - мигают, wave - бегущая волна, steady - горят ровно
GARLAND_PALETTE = "color"    # color - разноцветные, warm - тёплые, cold - холодные
GARLAND_SPACING = 22         # расстояние между лампочками, px
GARLAND_WINDOWS = 8          # на скольких верхних окнах рисовать гирлянды
SAVE_SETTINGS = True         # запоминать выбор из меню в трее между запусками (он главнее настроек выше)

INTERACTIVE = True           # мышиное управление снегом включено при старте
SWEEP_SPEED = 220            # скорость курсора (px/сек), с которой он "смахивает" снег
SWEEP_RADIUS = 26            # радиус "варежки", px
CRUMBLE_SPEED = 220          # быстрее этого шар в руке начинает крошиться, px/сек
ROLL_PICKUP = 0.8            # как охотно катящийся шар собирает снег
ROLL_FRICTION = 1.6          # трение качения (больше = шары быстрее останавливаются)
BALL_MIN, BALL_MAX = 6, 44   # размеры шаров, px (при масштабе 100%)
MAX_BALLS = 14               # максимум свободных шаров
MAX_TOWERS = 8               # максимум снеговиков / башен
TOWER_KNOCK = 700            # скорость окна, при которой снеговик слетает, px/сек
TOWER_BREAK = 750            # скорость падения, при которой снеговик разбивается, px/сек

HOTKEYS = {                  # все работают вместе с Ctrl+Alt
    "quit": "Q", "pause": "P", "clear": "C", "fill": "F", "interact": "I",
    "light": "L", "normal": "N", "blizzard": "B",
    "wind_left": "A", "wind_right": "D", "calm": "S",
    "garlands": "G", "garland_mode": "M",
    "plow": "U", "plow_next": "T", "plow_now": "K",
}
# =======================================================================

# ------------------------- WinAPI -------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD]

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

TRAY_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
SKIP_CLASSES = {"Progman", "WorkerW"}


def ui_scale():
    try:
        return max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96.0)
    except Exception:
        return 1.0


def visible_frame(hwnd):
    """Реальные границы окна без невидимых рамок Windows 10/11."""
    r = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                    ctypes.byref(r), ctypes.sizeof(r)) != 0:
        if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
    return r.left, r.top, r.right, r.bottom


def scan_windows(own_pid):
    """
    wins  - обычные окна сверху вниз по Z-порядку: (hwnd, l, t, r, b)
    trays - панели задач: (hwnd, l, t, r, b, сколько окон из wins лежит выше неё)
    """
    wins, trays = [], []
    buf = ctypes.create_unicode_buffer(256)
    pid = wintypes.DWORD()
    cloaked = wintypes.DWORD()

    def callback(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            user32.GetClassNameW(hwnd, buf, 256)
            cls = buf.value

            if cls in TRAY_CLASSES:
                rc = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                    w, h = rc.right - rc.left, rc.bottom - rc.top
                    if w > h and h <= 200:
                        trays.append((hwnd, rc.left, rc.top, rc.right, rc.bottom, len(wins)))
                return True
            if cls in SKIP_CLASSES or user32.IsIconic(hwnd):
                return True

            cloaked.value = 0
            dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED,
                                         ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if cloaked.value:
                return True

            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == own_pid:
                return True
            if user32.GetWindowTextLengthW(hwnd) == 0:
                return True

            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
            if (ex & WS_EX_TOOLWINDOW) and not (ex & WS_EX_APPWINDOW):
                return True
            if ex & (WS_EX_NOACTIVATE | WS_EX_TRANSPARENT):
                return True

            rect = visible_frame(hwnd)
            if rect is None:
                return True
            l, t, r, b = rect
            if r - l < 60 or b - t < 30:
                return True
            wins.append((hwnd, l, t, r, b))
        except Exception:
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    return wins, trays


def subtract(intervals, a, b):
    """Вычесть отрезок [a, b) из списка отрезков."""
    out = []
    for x0, x1 in intervals:
        if b <= x0 or a >= x1:
            out.append((x0, x1))
            continue
        if a > x0:
            out.append((x0, a))
        if b < x1:
            out.append((b, x1))
    return out


# ------------------------- Спрайты снежинок -------------------------
def make_flake_sprite(size, design, alpha):
    """Рисуем шестилучевую снежинку в прозрачный QPixmap."""
    size = max(8, int(size))
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(size / 2, size / 2)
    R = size / 2 - 1.6
    lw = max(0.9, size / 15)
    s60, c60 = math.sin(math.radians(60)), math.cos(math.radians(60))

    def branch(frac, length):
        y = -R * frac
        L = R * length
        p.drawLine(QPointF(0, y), QPointF(s60 * L, y - c60 * L))
        p.drawLine(QPointF(0, y), QPointF(-s60 * L, y - c60 * L))

    def draw_arms():
        for i in range(6):
            p.save()
            p.rotate(i * 60)
            p.drawLine(QPointF(0, 0), QPointF(0, -R))
            if design == 0:
                branch(0.52, 0.38)
            elif design == 1:
                branch(0.38, 0.28)
                branch(0.68, 0.28)
            elif design == 2:
                branch(0.46, 0.26)
                p.drawLine(QPointF(-R * 0.2, -R * 0.92), QPointF(R * 0.2, -R * 0.92))
            else:
                branch(0.62, 0.32)
                p.drawLine(QPointF(0, -R * 0.3), QPointF(R * 0.12, -R * 0.38))
                p.drawLine(QPointF(0, -R * 0.3), QPointF(-R * 0.12, -R * 0.38))
            p.restore()

    p.setPen(QPen(QColor(120, 160, 215, int(170 * alpha)), lw + 1.5,
                  Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    draw_arms()
    p.setPen(QPen(QColor(255, 255, 255, int(255 * alpha)), lw,
                  Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    draw_arms()
    p.end()
    return pm


# ------------------------- Гирлянды и снегоуборщики: данные -------------------------
GARLAND_PALETTES = {
    "color": [(255, 80, 80), (255, 200, 70), (90, 225, 120), (100, 175, 255), (210, 120, 255)],
    "warm":  [(255, 196, 96), (255, 156, 64), (255, 224, 140)],
    "cold":  [(200, 230, 255), (140, 195, 255), (255, 255, 255)],
}
GARLAND_MODES = ("twinkle", "wave", "steady")
GARLAND_MODE_NAMES = {"twinkle": "Мигают", "wave": "Бегущая волна", "steady": "Горят ровно"}
GARLAND_PALETTE_NAMES = {"color": "Разноцветные", "warm": "Тёплые", "cold": "Холодные"}

# имя, скорость (px/сек), вынос отвала вперёд (ед.), длина машины (ед.)
# 1 ед. = 1 px при масштабе экрана 100%
PLOWS = {
    "tractor":    ("Трактор", 190, 65, 130),
    "retro":      ("Ретро-трактор", 130, 60, 120),
    "snowmobile": ("Снегоход", 330, 58, 110),
    "penguin":    ("Пингвин с лопатой", 95, 43, 70),
    "custom":     ("Своя картинка", 170, 40, 90),
}
PLOW_ORDER = ("tractor", "retro", "snowmobile", "penguin", "random")
WEATHER_NAMES = {"light": "Лёгкий снег", "normal": "Обычный снег", "blizzard": "Метель"}


def B(*c):
    """Кисть нужного цвета."""
    return QBrush(QColor(*c))


def poly(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def make_bulb_sprite(col, level, size):
    """Лампочка гирлянды: ореол + стеклянный "шарик". level 0..1 - яркость."""
    size = max(12, int(size))
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = size / 2
    grad = QRadialGradient(QPointF(c, c), c)
    grad.setColorAt(0.0, QColor(col[0], col[1], col[2], int(170 * level)))
    grad.setColorAt(0.45, QColor(col[0], col[1], col[2], int(70 * level)))
    grad.setColorAt(1.0, QColor(col[0], col[1], col[2], 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawEllipse(QPointF(c, c), c, c)
    k = 0.30 + 0.70 * level          # потухшая лампочка тёмная, горящая - яркая
    w = level * 0.55                 # у горящей к цвету примешивается белый "блик"
    core = QColor(*[int(col[i] * k * (1 - w) + 255 * w) for i in range(3)])
    p.setPen(QPen(QColor(0, 0, 0, 90), 0.7))
    p.setBrush(QBrush(core))
    p.drawEllipse(QPointF(c, c), size * 0.15, size * 0.17)
    p.end()
    return pm


class Plow:
    """Снегоуборщик, едущий вдоль панели задач."""
    __slots__ = ("key", "kind", "x", "dir", "speed", "front", "length",
                 "dist", "last_front", "puff_t")


class Puff:
    """Клуб дыма из трубы."""
    __slots__ = ("x", "y", "vx", "vy", "life", "max", "size", "key")


# ------------------------- Сугроб -------------------------
class Pile:
    """
    Высота снега по столбикам вдоль верхнего края окна/панели.
    Снег добавляется зёрнами: каждое зерно скатывается вниз по склону, пока не найдёт
    устойчивое место. Если зерно докатилось до края - оно осыпается вниз крошкой.
    """

    def __init__(self, app, width, max_h):
        self.app = app
        self.n = max(1, math.ceil(width / app.column))
        self.h = [0.0] * self.n
        self.max_h = max_h
        self.left = self.top = 0
        self.width = width
        self.prev = (0, 0, 0.0)     # где окно было в прошлый раз (для расчёта скорости)
        self.vel = (0.0, 0.0)       # скорость окна, px/сек
        self.path = None            # готовый QPainterPath (в координатах окна)
        self.sig = None
        self.dirty = True
        self.built_at = 0.0
        self.missing = 0

    def resize(self, width):
        n = max(1, math.ceil(width / self.app.column))
        if n > self.n:
            self.h.extend([0.0] * (n - self.n))
        elif n < self.n:
            del self.h[n:]
        if n != self.n:
            self.n = n
            self.dirty = True
        self.width = width

    def height_at(self, lx):
        """Высота снега в точке с локальной координатой lx (линейная интерполяция)."""
        h, n = self.h, self.n
        f = lx / self.app.column - 0.5
        i = math.floor(f)
        t = f - i
        a = h[min(max(i, 0), n - 1)]
        b = h[min(max(i + 1, 0), n - 1)]
        return a + (b - a) * t

    def drop(self, col, total):
        app, h, n = self.app, self.h, self.n
        slope, edge = app.slope, app.edge_slope
        grains = max(1, int(total / app.grain + 0.5))
        q = total / grains
        for _ in range(grains):
            c = min(max(col, 0), n - 1)
            spilled = False
            for _step in range(60):
                hc = h[c] + q
                moves = []
                if c > 0:
                    if hc - h[c - 1] > slope:
                        moves.append(-1)
                elif hc > edge:
                    moves.append(-2)
                if c < n - 1:
                    if hc - h[c + 1] > slope:
                        moves.append(1)
                elif hc > edge:
                    moves.append(2)
                if not moves:
                    break
                m = random.choice(moves)
                if m == -2 or m == 2:
                    app.spill(self, m < 0, h[c])
                    spilled = True
                    break
                c += m
            if not spilled and h[c] + q <= self.max_h:
                h[c] += q
        self.dirty = True

    def clear(self):
        self.h = [0.0] * self.n
        self.dirty = True


class Surface:
    __slots__ = ("key", "left", "top", "right", "visible", "pile", "vel", "occ")

    def __init__(self, key, left, top, right, visible, pile, vel, occ=()):
        self.key, self.left, self.top, self.right = key, left, top, right
        self.visible, self.pile, self.vel = visible, pile, vel
        self.occ = occ       # прямоугольники окон, лежащих выше этой поверхности

    def is_visible_at(self, x):
        for a, b in self.visible:
            if a <= x < b:
                return True
        return False


class Flake:
    __slots__ = ("x", "y", "vy", "phase", "freq", "sway", "idx", "design",
                 "angle", "spin", "half")


class Crumb:
    __slots__ = ("x", "y", "vx", "vy", "idx", "bounces")


class Sparkle:
    """Искорка-звёздочка (вспыхивает при появлении снеговика)."""
    __slots__ = ("x", "y", "vx", "vy", "life", "max", "size", "col")


class Ball:
    """Свободный снежный шар."""
    __slots__ = ("x", "y", "vx", "vy", "r", "ang", "held", "key")

    def __init__(self, x, y, r):
        self.x, self.y, self.r = x, y, r
        self.vx = self.vy = 0.0
        self.ang = 0.0
        self.held = False
        self.key = None      # на какой поверхности стоит (None = в воздухе)


class Tower:
    """Шары, поставленные друг на друга (2 шара - башенка, 3 шара - снеговик)."""
    __slots__ = ("x", "y", "vx", "vy", "radii", "key", "dx", "falling", "born")

    def __init__(self, x, y, radii, key, dx):
        self.x, self.y = x, y            # y - нижняя точка нижнего шара
        self.radii = radii               # радиусы снизу вверх
        self.key, self.dx = key, dx      # поверхность и смещение от её левого края
        self.vx = self.vy = 0.0
        self.falling = False
        self.born = -1.0                 # когда башня стала снеговиком (для анимации)

    def circles(self):
        """Центры и радиусы шаров снизу вверх: [(x, y, r), ...]."""
        r0 = self.radii[0]
        cy = self.y - r0
        out = [(self.x, cy, r0)]
        for i in range(1, len(self.radii)):
            cy -= (self.radii[i - 1] + self.radii[i]) * 0.82
            out.append((self.x, cy, self.radii[i]))
        return out


# ------------------------- Окно-оверлей -------------------------
class SnowOverlay(QWidget):
    def __init__(self):
        super().__init__()
        S = self.S = ui_scale()
        self.pid = os.getpid()

        # параметры, зависящие от масштаба экрана
        self.column = max(2, int(round(2 * S)))
        self.slope = math.tan(math.radians(REPOSE_DEG)) * self.column
        self.edge_slope = self.slope * 2.2
        self.grain = 0.45 * S
        self.crumb_r = [0.9 * S, 1.2 * S, 1.5 * S]
        self.crumb_amt = [0.4 * S, 0.55 * S, 0.7 * S]
        self.crumb_area = 5.0 * S * S
        self.max_drift_taskbar = MAX_DRIFT_TASKBAR * S
        self.max_drift_window = MAX_DRIFT_WINDOW * S

        # геометрия: все мониторы сразу
        self.vx = user32.GetSystemMetrics(76)
        self.vy = user32.GetSystemMetrics(77)
        self.vw = user32.GetSystemMetrics(78)
        self.vh = user32.GetSystemMetrics(79)

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool
                            | Qt.WindowType.WindowTransparentForInput
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setGeometry(self.vx, self.vy, self.vw, self.vh)

        # снежинки: спрайты 6 размеров x 4 узора
        self.n_sizes = 6
        self.sprites = []
        self.sizes = []
        for i in range(self.n_sizes):
            k = i / (self.n_sizes - 1)
            size = (FLAKE_MIN + (FLAKE_MAX - FLAKE_MIN) * k) * S
            self.sizes.append(size)
            alpha = 0.6 + 0.4 * k
            self.sprites.append([make_flake_sprite(size, d, alpha) for d in range(4)])

        # кисти и перья
        grad = QLinearGradient(0, -45 * S, 0, 2)
        grad.setColorAt(0.0, QColor(255, 255, 255))
        grad.setColorAt(1.0, QColor(226, 236, 250))
        self.pile_brush = QBrush(grad)
        self.pile_pen = QPen(QColor(170, 195, 226, 200), 1.0)
        self.crumb_pens_edge = [QPen(QColor(150, 180, 220, 190), 2 * r + 1.2,
                                     Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                                for r in self.crumb_r]
        self.crumb_pens = [QPen(QColor(255, 255, 255, 255), 2 * r,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                           for r in self.crumb_r]
        self.ball_pen = QPen(QColor(160, 186, 222, 230), 1.0)
        self.speck_brush = QBrush(QColor(200, 216, 240, 190))
        self.coal = QBrush(QColor(38, 40, 52))
        self.red = QBrush(QColor(206, 52, 56))
        self.white = QBrush(QColor(255, 255, 255))
        self.orange = QBrush(QColor(240, 130, 40))

        # состояние мира
        self.piles = {}
        self.surfaces = []
        self.surf_by_key = {}
        self.crumbs = []
        self.sparkles = []
        self.cover_rects = []            # окна, закрывающие рабочий стол (режим DESKTOP_ONLY)
        self.desk_region = None          # видимая часть рабочего стола
        self.balls = []
        self.towers = []
        self.held = None                 # шар в руке
        self.frame = 0
        self.t = 0.0
        self.last = time.perf_counter()
        self.prev_keys = set()
        self.paused = False
        self.interactive = INTERACTIVE
        self.capturing = False
        self.cur = None                  # прошлая позиция курсора
        self.cvx = self.cvy = 0.0        # сглаженная скорость курсора
        self.prev_pressed = False

        # настройки: сначала значения по умолчанию, поверх них - сохранённый выбор из меню
        cfg = self.load_settings()
        self.interactive = bool(cfg.get("interactive", INTERACTIVE))
        w = cfg.get("weather")
        self.weather_name = w if w in WEATHER else START_WEATHER
        wd = cfg.get("wind_dir")
        self.wind_dir = wd if wd in (-1, 0, 1) else START_WIND_DIR
        self.active = WEATHER[self.weather_name]["count"]
        self.plow_enabled = bool(cfg.get("plow_enabled", PLOW_ENABLED))
        self.plow_kind = cfg.get("plow_kind", PLOW_KIND)
        self.custom_path = ""
        self.custom_pix = None
        cp = cfg.get("custom_image", "")
        if cp and self.load_custom(cp):
            self.custom_path = cp
        if self.plow_kind not in PLOW_ORDER and not (
                self.plow_kind == "custom" and self.custom_pix is not None):
            self.plow_kind = "tractor"
        self.garlands_on = bool(cfg.get("garlands_on", GARLANDS))
        gm = cfg.get("garland_mode")
        self.garland_mode = gm if gm in GARLAND_MODES else GARLAND_MODE
        gp = cfg.get("garland_palette")
        self.garland_palette = gp if gp in GARLAND_PALETTES else GARLAND_PALETTE
        self.plows, self.puffs = [], []
        self.plow_cool = {}
        self.plow_check = 0.0
        self.plow_next_dir = 1
        self.garland_wins = []
        self.garland_cache = {}
        self.bulbs = {}                  # цвет -> 8 спрайтов лампочки разной яркости
        for pal in GARLAND_PALETTES.values():
            for col in pal:
                if col not in self.bulbs:
                    self.bulbs[col] = [make_bulb_sprite(col, 0.1 + 0.9 * i / 7, 22 * S)
                                       for i in range(8)]
        self.flakes = [self.new_flake(None, initial=True) for _ in range(FLAKES_MAX)]

        self.show()
        self.apply_styles()
        self.build_tray()

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(int(1000 / FPS))

    # ----- стили окна: "призрак" или "ловит мышь" -----
    def apply_styles(self):
        self.hwnd = int(self.winId())
        style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE,
                              style | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        self.capturing = False

    def set_capture(self, on):
        """on=True: окно ловит клики мыши. on=False: клики проходят сквозь него."""
        if on == self.capturing:
            return
        self.capturing = on
        style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        style = (style & ~WS_EX_TRANSPARENT) if on else (style | WS_EX_TRANSPARENT)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style)

    # ----- снежинки и крошки -----
    def new_flake(self, f=None, initial=False):
        S = self.S
        f = f or Flake()
        f.idx = min(self.n_sizes - 1, int((random.random() ** 1.7) * self.n_sizes))
        f.design = random.randrange(4)
        k = f.idx / (self.n_sizes - 1)
        f.vy = (SPEED_MIN + (SPEED_MAX - SPEED_MIN) * (0.7 * k + 0.3 * random.random())) * S
        f.phase = random.uniform(0, math.tau)
        f.freq = random.uniform(0.8, 2.0)
        f.sway = random.uniform(0.4, 1.0)
        f.angle = random.uniform(0, 360)
        f.spin = random.uniform(-70, 70)
        f.half = self.sizes[f.idx] / 2 * 0.55
        f.x = random.uniform(self.vx, self.vx + self.vw)
        f.y = (random.uniform(self.vy, self.vy + self.vh) if initial
               else self.vy - random.uniform(10, 120))
        return f

    def spawn_crumb(self, x, y, vx, vy, idx=None):
        if len(self.crumbs) >= MAX_CRUMBS:
            return
        c = Crumb()
        c.idx = random.randrange(3) if idx is None else idx
        c.x, c.y, c.vx, c.vy, c.bounces = x, y, vx, vy, 0
        self.crumbs.append(c)

    def spill(self, pile, left_side, height):
        """Зерно докатилось до края окна и упало вниз крошкой."""
        S = self.S
        x = pile.left - 1 if left_side else pile.left + pile.width + 1
        y = pile.top - height
        vx = (-1 if left_side else 1) * random.uniform(8, 45) * S
        self.spawn_crumb(x, y, vx, random.uniform(-25, 5) * S, random.randrange(2))

    def collapse(self, pile):
        """Окно исчезло - его сугроб рассыпается и падает."""
        S = self.S
        cols = [c for c, v in enumerate(pile.h) if v > 0.4]
        if not cols:
            return
        budget = min(150, int(sum(pile.h) / (0.45 * S)))
        for _ in range(budget):
            c = random.choice(cols)
            x = pile.left + c * self.column + random.uniform(0, self.column)
            y = pile.top - pile.h[c] * random.random()
            self.spawn_crumb(x, y, random.uniform(-40, 40) * S, random.uniform(-30, 10) * S)

    def shed_from_motion(self, pile, l, t, now):
        """Окно двигают - снег с него разлетается."""
        S = self.S
        pl, pt, pn = pile.prev
        dt = now - pn
        if dt < 0.012:
            return
        pile.prev = (l, t, now)
        vx, vy = (l - pl) / dt, (t - pt) / dt
        pile.vel = (vx, vy)
        speed = math.hypot(vx, vy)
        if speed <= SHED_SPEED * S:
            return
        expected = (speed - SHED_SPEED * S) * dt / (6 * S)
        n = int(expected) + (1 if random.random() < expected % 1 else 0)
        h = pile.h
        for _ in range(min(n, 20)):
            c = max((random.randrange(pile.n) for _ in range(3)), key=lambda i: h[i])
            idx = random.randrange(3)
            amt = self.crumb_amt[idx]
            if h[c] < amt + 0.3:
                continue
            h[c] -= amt
            pile.dirty = True
            x = l + c * self.column + random.uniform(0, self.column)
            y = t - h[c] - 1
            self.spawn_crumb(x, y,
                             vx * 0.5 + random.gauss(0, 55) * S,
                             vy * 0.5 - random.uniform(0, 90) * S, idx)

    # ----- окна и сугробы -----
    def refresh(self, now):
        wins, trays = scan_windows(self.pid)
        rects = [(l, t, r, b) for (_h, l, t, r, b) in wins]
        if DESKTOP_ONLY:
            self.cover_rects = rects + [(l, t, r, b) for (_h, l, t, r, b, _n) in trays]
        else:
            self.cover_rects = []

        # окна, на которых рисуем гирлянды (верхние по Z-порядку, не развёрнутые на весь экран)
        self.garland_wins = []
        if self.garlands_on:
            for i, (hwnd, l, t, r, b) in enumerate(wins):
                if len(self.garland_wins) >= GARLAND_WINDOWS:
                    break
                if r - l < 160 or b - t < 80 or user32.IsZoomed(hwnd):
                    continue
                self.garland_wins.append((hwnd, l, t, r, b, tuple(rects[:i])))
        live_g = {g[0] for g in self.garland_wins}
        for k in list(self.garland_cache):
            if k not in live_g:
                del self.garland_cache[k]

        candidates = []
        for i, (hwnd, l, t, r, b) in enumerate(wins):
            candidates.append((hwnd, l, t, r, i, self.max_drift_window, True))
        for hwnd, l, t, r, b, nocc in trays:
            candidates.append((("tray", hwnd), l, t, r, nocc, self.max_drift_taskbar, False))

        surfaces = []
        for key, l, t, r, nocc, max_h, movable in candidates:
            if r - l < 60:
                continue
            if t <= self.vy + 5 or t >= self.vy + self.vh - 4:
                continue

            visible = [(l, r)]
            for _h, ol, ot, orr, ob in wins[:nocc]:
                if ot <= t < ob:
                    visible = subtract(visible, ol, orr)
                    if not visible:
                        break

            pile = self.piles.get(key)
            if pile is None:
                pile = Pile(self, r - l, max_h)
                pile.prev = (l, t, now)
                self.piles[key] = pile
            else:
                pile.resize(r - l)
            pile.left, pile.top = l, t
            pile.missing = 0
            if movable:
                self.shed_from_motion(pile, l, t, now)

            sig = (r - l, tuple((a - l, b - l) for a, b in visible))
            occ = rects[:nocc] if DESKTOP_ONLY else ()
            surf = Surface(key, l, t, r, visible, pile, pile.vel, occ)
            surfaces.append(surf)
            if pile.sig != sig or (pile.dirty and now - pile.built_at > 0.07):
                pile.sig = sig
                pile.path = self.build_path(surf)
                pile.dirty = False
                pile.built_at = now

        live = {s.key for s in surfaces}
        for key, pile in list(self.piles.items()):
            if key in live:
                continue
            pile.missing += 1
            pile.path = None
            pile.sig = None
            if isinstance(key, tuple):          # панель задач просто ждём
                continue
            if not user32.IsWindow(key):        # окно закрыли
                self.collapse(pile)
                del self.piles[key]
            elif pile.missing >= 4:             # свернули / развернули / ушло на др. стол
                self.collapse(pile)
                del self.piles[key]
        self.surfaces = surfaces
        self.surf_by_key = {s.key: s for s in surfaces}
        self.desk_region = (self.clip_region(self.vx, self.vy, self.vx + self.vw,
                                             self.vy + self.vh, self.cover_rects)
                            if DESKTOP_ONLY else None)

    def build_path(self, s):
        """Контур сугроба в локальных координатах (0,0 = левый верхний угол окна)."""
        pile, col = s.pile, self.column
        h, n = pile.h, pile.n
        path = QPainterPath()
        for x0, x1 in s.visible:
            c0 = max(0, int((x0 - s.left) // col))
            c1 = min(n, int(math.ceil((x1 - s.left) / col)))
            if c1 <= c0 or max(h[c0:c1]) < 0.5:
                continue
            pts = []
            for c in range(c0, c1):
                a = h[c - 1] if c > 0 else h[c]
                b = h[c + 1] if c < n - 1 else h[c]
                hv = (a + 2 * h[c] + b) / 4
                x = min(max(s.left + c * col + col / 2, x0), x1) - s.left
                pts.append((x, -hv))
            path.moveTo(pts[0][0], 1.5)
            for x, y in pts:
                path.lineTo(x, y)
            path.lineTo(pts[-1][0], 1.5)
            path.closeSubpath()
        return path

    # ----- земля под ногами -----
    def ground_y(self, s, x, r=0.0):
        """Экранная Y верха снега на поверхности s около точки x (усреднено по ширине r)."""
        pile = s.pile
        lx = x - s.left
        if r > 1:
            hh = (pile.height_at(lx - r * 0.5) + pile.height_at(lx) + pile.height_at(lx + r * 0.5)) / 3
        else:
            hh = pile.height_at(lx)
        return s.top - hh

    def find_ground(self, x, bottom_old, tol, r=0.0):
        """Самая высокая поверхность, лежащая под объектом (низ которого был на bottom_old)."""
        best, best_y = None, None
        for s in self.surfaces:
            if x < s.left or x >= s.right or not s.is_visible_at(x):
                continue
            gy = self.ground_y(s, x, r)
            if gy >= bottom_old - tol and (best_y is None or gy < best_y):
                best, best_y = s, gy
        return best, best_y

    # ----- горячие клавиши -----
    @staticmethod
    def key_down(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def handle_hotkeys(self):
        """Возвращает True, если нужно прекратить работу."""
        if not (self.key_down(0x11) and self.key_down(0x12)):    # Ctrl + Alt
            self.prev_keys.clear()
            return False
        for name, ch in HOTKEYS.items():
            if not self.key_down(ord(ch)):
                self.prev_keys.discard(name)
                continue
            if name in self.prev_keys:
                continue
            self.prev_keys.add(name)
            if name == "quit":
                self.quit_app()
                return True
            elif name == "pause":
                self.set_paused(not self.paused)
            elif name == "clear":
                self.clear_all()
            elif name == "fill":
                self.fill_piles()
            elif name == "interact":
                self.set_interactive(not self.interactive)
            elif name in WEATHER:
                self.set_weather(name)
            elif name == "wind_left":
                self.set_wind(-1)
            elif name == "wind_right":
                self.set_wind(1)
            elif name == "calm":
                self.set_wind(0)
            elif name == "garlands":
                self.set_garlands(not self.garlands_on)
            elif name == "garland_mode":
                self.cycle_garland_mode()
            elif name == "plow":
                self.set_plow_enabled(not self.plow_enabled)
            elif name == "plow_next":
                self.next_plow_kind()
            elif name == "plow_now":
                self.call_plows()
        return False

    def set_weather(self, name):
        self.weather_name = name
        new = WEATHER[name]["count"]
        if new > self.active:
            for i in range(self.active, new):
                self.new_flake(self.flakes[i], initial=True)
        self.active = new
        self.after_change()

    def fill_piles(self):
        for p in self.piles.values():
            n = p.n
            target = p.max_h * 0.8
            p.h = [min(target, self.edge_slope * 0.6 + self.slope * min(c, n - 1 - c))
                   for c in range(n)]
            p.dirty = True

    # ----- мышь: смахивание, захват, перетаскивание -----
    # ----- что закрыто окнами (режим DESKTOP_ONLY) -----
    def clip_region(self, l, t, r, b, rects, always=False):
        """Область (l, t, r, b) без окон из rects. None - если окна её не задевают
        (при always=True вернёт область в любом случае)."""
        hit = [o for o in rects if o[0] < r and o[2] > l and o[1] < b and o[3] > t]
        if not hit and not always:
            return None
        reg = QRegion(int(l), int(t), int(r - l) + 1, int(b - t) + 1)
        for o in hit:
            reg = reg.subtracted(QRegion(int(o[0]), int(o[1]),
                                         int(o[2] - o[0]), int(o[3] - o[1])))
        return reg

    @staticmethod
    def covered(cx, cy, rects):
        for l, t, r, b in rects:
            if l <= cx < r and t <= cy < b:
                return True
        return False

    def occ_for(self, key):
        """Какие окна закрывают объект, стоящий на поверхности key (None - летит в воздухе)."""
        if key is not None:
            s = self.surf_by_key.get(key)
            if s is not None:
                return s.occ
        return self.cover_rects

    def object_clip(self, key, l, t, r, b):
        return self.clip_region(l, t, r, b, self.occ_for(key))

    def hit_test(self, cx, cy):
        S = self.S
        pad = 4 * S
        for b in self.balls:
            if b.held or math.hypot(cx - b.x, cy - b.y) > b.r + pad:
                continue
            if self.covered(cx, cy, self.occ_for(b.key)):
                continue
            return ("ball", b)
        for t in self.towers:
            key = None if t.falling else t.key
            for x, y, r in reversed(t.circles()):
                if math.hypot(cx - x, cy - y) <= r + pad:
                    if not self.covered(cx, cy, self.occ_for(key)):
                        return ("tower", t)
                    break
        for s in self.surfaces:
            if cx < s.left or cx >= s.right or not s.is_visible_at(cx):
                continue
            if self.covered(cx, cy, s.occ):
                continue
            h = s.pile.height_at(cx - s.left)
            if h < 1.5 * S:
                continue
            if s.top - h - 3 * S <= cy <= s.top + 5 * S:
                return ("pile", (s, cx))
        return None

    def handle_mouse(self, dt):
        S = self.S
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        cx, cy = float(pt.x), float(pt.y)
        if self.cur is None:
            self.cur = (cx, cy)
        ivx = (cx - self.cur[0]) / dt
        ivy = (cy - self.cur[1]) / dt
        self.cvx = self.cvx * 0.6 + ivx * 0.4
        self.cvy = self.cvy * 0.6 + ivy * 0.4
        self.cur = (cx, cy)
        pressed = self.key_down(0x01)           # левая кнопка мыши

        if not self.interactive:
            if self.held is not None:
                self.release()
            self.set_capture(False)
            self.prev_pressed = pressed
            return

        if self.held is None:
            target = self.hit_test(cx, cy)
            if pressed and not self.prev_pressed and target is not None:
                self.grab(target, cx, cy)
            elif not pressed:
                self.sweep(cx, cy, dt)
            self.set_capture(target is not None or self.held is not None)
        else:
            if pressed:
                self.drag(self.held, cx, cy, dt)
            else:
                self.release()
            self.set_capture(self.held is not None)
            self.setCursor(Qt.CursorShape.ClosedHandCursor if self.held is not None
                           else Qt.CursorShape.OpenHandCursor)
        self.prev_pressed = pressed

    def sweep(self, cx, cy, dt):
        """Варежка: быстрое движение курсора над сугробом сметает снег."""
        S = self.S
        speed = math.hypot(self.cvx, self.cvy)
        if speed < SWEEP_SPEED * S:
            return
        R = SWEEP_RADIUS * S
        col = self.column
        for s in self.surfaces:
            if cx < s.left - R or cx > s.right + R:
                continue
            if self.covered(cx, cy, s.occ):
                continue
            pile = s.pile
            h = pile.h
            c0 = max(0, int((cx - R - s.left) // col))
            c1 = min(pile.n, int((cx + R - s.left) // col) + 1)
            cols = [c for c in range(c0, c1)
                    if h[c] > 0.5 * S and cy + R >= s.top - h[c] and cy - R <= s.top + 6 * S]
            if not cols:
                continue
            budget = min(14, int(speed * dt / (4 * S)) + 1)
            for _ in range(budget):
                c = random.choice(cols)
                idx = random.randrange(3)
                amt = self.crumb_amt[idx]
                if h[c] < amt:
                    continue
                h[c] -= amt
                x = s.left + c * col + random.uniform(0, col)
                self.spawn_crumb(x, s.top - h[c],
                                 self.cvx * 0.5 + random.gauss(0, 60) * S,
                                 self.cvy * 0.5 - random.uniform(30, 100) * S, idx)
            pile.dirty = True

    def scoop(self, s, cx):
        """Вытягиваем комочек из сугроба. Возвращает его радиус или None."""
        S = self.S
        pile, col, h = s.pile, self.column, s.pile.h
        c0 = max(0, int((cx - 9 * S - s.left) // col))
        c1 = min(pile.n, int((cx + 9 * S - s.left) // col) + 1)
        avail = sum(h[c0:c1]) * col
        r0 = min(7 * S, math.sqrt(avail * 0.7 / math.pi))
        if r0 < 3 * S:
            return None
        f = min(1.0, math.pi * r0 * r0 / avail)
        for c in range(c0, c1):
            h[c] *= (1 - f)
        pile.dirty = True
        return r0

    def grab(self, target, cx, cy):
        kind, obj = target
        if kind == "ball":
            b = obj
        elif kind == "tower":
            t = obj
            x, y, r = t.circles()[-1]
            t.radii.pop()
            t.born = -1.0
            b = Ball(x, y, r)
            self.balls.append(b)
            if len(t.radii) == 1:               # осталась одна нижняя "башня" - это просто шар
                a = Ball(t.x, t.y - t.radii[0], t.radii[0])
                a.key = None if t.falling else t.key
                a.vy = t.vy
                self.balls.append(a)
                self.towers.remove(t)
        else:
            s, x = obj
            if len(self.balls) >= MAX_BALLS:
                return
            r0 = self.scoop(s, x)
            if r0 is None:
                return
            b = Ball(cx, cy, r0)
            self.balls.append(b)
        b.held = True
        b.key = None
        b.vx = b.vy = 0.0
        self.held = b

    def drag(self, b, cx, cy, dt):
        S = self.S
        k = min(1.0, 28 * dt)
        nx = b.x + (cx - b.x) * k
        ny = b.y + (cy - b.y) * k
        b.vx = (nx - b.x) / dt
        b.vy = (ny - b.y) / dt
        b.x, b.y = nx, ny
        b.ang += b.vx / max(b.r, 1.0) * dt

        speed = math.hypot(self.cvx, self.cvy)
        if speed > CRUMBLE_SPEED * S:           # быстро таскаем - шар крошится
            expected = (speed - CRUMBLE_SPEED * S) * dt / (9 * S)
            n = int(expected) + (1 if random.random() < expected % 1 else 0)
            self.shed_ball(b, min(n, 8))
        if speed > 40 * S:                      # тащим сквозь сугроб - собираем снег
            for s in self.surfaces:
                if b.x < s.left - b.r or b.x > s.right + b.r:
                    continue
                top_snow = s.top - s.pile.height_at(b.x - s.left)
                if b.y + b.r > top_snow + 2 * S and b.y - b.r < s.top + 6 * S:
                    self.collect(b, s, min(0.25, speed * dt / (b.r * 2.2)))
        if b.r < BALL_MIN * S * 0.5:            # весь рассыпался
            b.r = 0.0
            self.held = None

    def release(self):
        b = self.held
        self.held = None
        if b is None:
            return
        S = self.S
        b.held = False
        lim = 1800 * S
        b.vx = max(-lim, min(lim, self.cvx * 0.8))
        b.vy = max(-lim, min(lim, self.cvy * 0.8))
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def shed_ball(self, b, n):
        S = self.S
        for _ in range(n):
            a = random.uniform(0, math.tau)
            self.spawn_crumb(b.x + math.cos(a) * b.r, b.y + math.sin(a) * b.r,
                             self.cvx * 0.3 + random.gauss(0, 50) * S,
                             self.cvy * 0.3 - random.uniform(0, 40) * S)
            area = math.pi * b.r * b.r - self.crumb_area
            b.r = math.sqrt(max(0.0, area) / math.pi)

    def collect(self, b, s, f):
        """Шар собирает снег из сугроба s под собой (доля f от высоты в каждом столбике)."""
        S = self.S
        pile, col, h = s.pile, self.column, s.pile.h
        c0 = max(0, int((b.x - b.r * 0.6 - s.left) // col))
        c1 = min(pile.n, int((b.x + b.r * 0.6 - s.left) // col) + 1)
        got = 0.0
        for c in range(c0, c1):
            take = h[c] * f
            if take > 0.02:
                h[c] -= take
                got += take
        if got > 0:
            area = min(got * col * 0.7 * ROLL_PICKUP, math.pi * b.r * b.r * 0.12)
            b.r = min(BALL_MAX * S, math.sqrt(b.r * b.r + area / math.pi))
            pile.dirty = True

    # ----- физика шаров и снеговиков -----
    def roll(self, b, s, dt):
        """Шар стоит на поверхности s: скатывается по склону, трётся, собирает снег."""
        S = self.S
        g = GRAVITY * S
        d = max(3 * S, b.r * 0.5)
        gl = self.ground_y(s, b.x - d, b.r)
        gr = self.ground_y(s, b.x + d, b.r)
        slope = (gr - gl) / (2 * d)
        b.vx += g * 0.4 * slope / math.sqrt(1 + slope * slope) * dt
        sv = s.vel[0]
        rel = (b.vx - sv) * max(0.0, 1.0 - ROLL_FRICTION * dt)
        if abs(rel) < 10 * S and abs(slope) < 0.15:
            rel = 0.0
        b.vx = sv + rel
        b.ang += rel / max(b.r, 1.0) * dt
        if abs(rel) > 25 * S:
            self.collect(b, s, min(0.3, abs(rel) * dt / (b.r * 1.4)))

    def step_balls(self, dt):
        S = self.S
        g = GRAVITY * S
        limit = self.vy + self.vh + 150
        survivors = []
        for b in self.balls:
            if b.r <= 0:
                continue
            if b.held:
                survivors.append(b)
                continue
            old_bottom = b.y + b.r
            b.vy += g * dt
            b.x += b.vx * dt
            b.y += b.vy * dt

            s = gy = None
            if b.key is not None and b.vy > -40 * S:        # стоим на поверхности
                s0 = self.surf_by_key.get(b.key)
                if s0 is not None and s0.left <= b.x < s0.right and s0.is_visible_at(b.x):
                    g0 = self.ground_y(s0, b.x, b.r)
                    if b.y + b.r >= g0 - 14 * S:
                        s, gy = s0, g0
            if s is None:
                b.key = None
                s1, g1 = self.find_ground(b.x, old_bottom, 4 * S + abs(b.vy) * dt, b.r)
                if s1 is not None and b.y + b.r >= g1:
                    s, gy = s1, g1
            if s is not None:
                impact = b.vy
                fresh = b.key != s.key
                b.y = gy - b.r
                if fresh and impact > 220 * S:
                    b.vy = -impact * 0.22                   # отскок
                    b.key = None
                else:
                    b.vy = 0.0
                    b.key = s.key
                    self.roll(b, s, dt)

            self.collide_towers(b)
            if self.try_stack(b):
                continue
            if b.y - b.r > limit or b.x < self.vx - 300 or b.x > self.vx + self.vw + 300:
                continue
            survivors.append(b)
        self.balls = [b for b in survivors if b.r > 0]

    def collide_towers(self, b):
        for t in self.towers:
            for cx, cy, r in t.circles():
                dx, dy = b.x - cx, b.y - cy
                d = math.hypot(dx, dy)
                mind = b.r + r
                if 1e-3 < d < mind:
                    nx, ny = dx / d, dy / d
                    b.x, b.y = cx + nx * mind, cy + ny * mind
                    vn = b.vx * nx + b.vy * ny
                    if vn < 0:
                        b.vx -= 1.2 * vn * nx
                        b.vy -= 1.2 * vn * ny

    def can_stack(self, b, cx, cy, r):
        """Можно ли прилепить шар b сверху на шар (cx, cy, r)?"""
        S = self.S
        if b.r > r:
            return False
        dx, dy = b.x - cx, b.y - cy
        if math.hypot(dx, dy) > b.r + r + 3 * S:
            return False
        return dy < -0.5 * (b.r + r)

    def try_stack(self, b):
        """Снег липкий: шар, севший сверху на другой шар, прилипает - получается снеговик."""
        S = self.S
        if b.held or b.vy < -120 * S:
            return False
        for t in self.towers:
            if len(t.radii) >= 3:
                continue
            cx, cy, r = t.circles()[-1]
            if self.can_stack(b, cx, cy, r):
                t.radii.append(b.r)
                b.r = 0.0
                if len(t.radii) == 3:
                    self.celebrate(t)
                return True
        if len(self.towers) >= MAX_TOWERS:
            return False
        for a in self.balls:
            if a is b or a.r <= 0 or a.held or a.key is None:
                continue
            s = self.surf_by_key.get(a.key)
            if s is None or abs(a.vx - s.vel[0]) > 60 * S:
                continue
            if self.can_stack(b, a.x, a.y, a.r):
                t = Tower(a.x, a.y + a.r, [a.r, b.r], a.key, a.x - s.left)
                self.towers.append(t)
                a.r = 0.0
                b.r = 0.0
                return True
        return False

    def celebrate(self, t):
        """Снеговик готов: запускаем анимацию появления, снежную пыль и искорки."""
        S = self.S
        t.born = self.t
        circles = t.circles()
        x, y, r = circles[-1]
        for _ in range(16):
            a = random.uniform(0, math.tau)
            self.spawn_crumb(x + math.cos(a) * r, y + math.sin(a) * r,
                             math.cos(a) * 70 * S, math.sin(a) * 70 * S - 60 * S, 0)
        if not SNOWMAN_ANIM:
            return
        palette = ((255, 255, 255), (255, 232, 150), (190, 225, 255))
        for _ in range(26):
            cx, cy, cr = random.choice(circles)
            a = random.uniform(0, math.tau)
            d = cr * random.uniform(0.9, 1.5)
            sp = Sparkle()
            sp.x, sp.y = cx + math.cos(a) * d, cy + math.sin(a) * d
            v = random.uniform(30, 110) * S
            sp.vx, sp.vy = math.cos(a) * v, math.sin(a) * v - 40 * S
            sp.life = sp.max = random.uniform(0.8, 1.5)
            sp.size = random.uniform(3.0, 6.5) * S
            sp.col = random.choice(palette)
            self.sparkles.append(sp)

    def step_sparkles(self, dt):
        S = self.S
        alive = []
        for sp in self.sparkles:
            sp.life -= dt
            if sp.life <= 0:
                continue
            sp.vx *= max(0.0, 1.0 - 1.8 * dt)
            sp.vy = sp.vy * max(0.0, 1.0 - 1.2 * dt) + 90 * S * dt
            sp.x += sp.vx * dt
            sp.y += sp.vy * dt
            alive.append(sp)
        self.sparkles = alive

    def shatter(self, t):
        S = self.S
        total = sum(math.pi * r * r for r in t.radii)
        n = min(90, int(total / self.crumb_area))
        for cx, cy, r in t.circles():
            for _ in range(max(1, n * int(r) // max(1, int(sum(t.radii))))):
                a = random.uniform(0, math.tau)
                d = random.uniform(0, r)
                self.spawn_crumb(cx + math.cos(a) * d, cy + math.sin(a) * d,
                                 random.gauss(0, 120) * S, random.uniform(-200, 0) * S)

    def step_towers(self, dt):
        S = self.S
        g = GRAVITY * S
        limit = self.vy + self.vh + 200
        alive = []
        for t in self.towers:
            r0 = t.radii[0]
            if not t.falling:
                s = self.surf_by_key.get(t.key)
                x = s.left + t.dx if s is not None else 0.0
                if s is None or x < s.left + r0 * 0.3 or x > s.right - r0 * 0.3:
                    t.falling, t.vx, t.vy, t.key = True, 0.0, 0.0, None
                elif math.hypot(*s.vel) > TOWER_KNOCK * S:   # окно резко дёрнули - снеговик слетел
                    t.falling, t.vx, t.vy, t.key = True, s.vel[0] * 0.7, s.vel[1] * 0.7, None
                else:
                    t.x = x
                    t.y = self.ground_y(s, x, r0)
            if t.falling:
                old = t.y
                t.vy += g * dt
                t.x += t.vx * dt
                t.y += t.vy * dt
                s2, gy = self.find_ground(t.x, old, 4 * S + abs(t.vy) * dt, r0)
                if s2 is not None and t.y >= gy:
                    if t.vy > TOWER_BREAK * S:
                        self.shatter(t)
                        continue
                    t.falling = False
                    t.key = s2.key
                    t.dx = t.x - s2.left
                    t.y = gy
                    t.vx = t.vy = 0.0
                elif t.y - sum(t.radii) * 2 > limit:
                    continue
            alive.append(t)
        self.towers = alive

    # ----- настройки (запоминаются между запусками) -----
    def settings_file(self):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "NewYearSnow", "settings.json")

    def load_settings(self):
        if not SAVE_SETTINGS:
            return {}
        try:
            with open(self.settings_file(), "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_settings(self):
        if not SAVE_SETTINGS:
            return
        data = dict(interactive=self.interactive, weather=self.weather_name,
                    wind_dir=self.wind_dir, plow_enabled=self.plow_enabled,
                    plow_kind=self.plow_kind, custom_image=self.custom_path,
                    garlands_on=self.garlands_on, garland_mode=self.garland_mode,
                    garland_palette=self.garland_palette)
        try:
            path = self.settings_file()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def after_change(self):
        self.save_settings()
        self.sync_menu()

    # ----- переключатели (их вызывают и меню в трее, и горячие клавиши) -----
    def set_interactive(self, on):
        self.interactive = bool(on)
        self.after_change()

    def set_wind(self, direction):
        self.wind_dir = direction
        self.after_change()

    def set_plow_enabled(self, on):
        self.plow_enabled = bool(on)
        if not self.plow_enabled:
            self.plows = []
            self.puffs = []
        self.after_change()

    def set_plow_kind(self, kind):
        if kind == "custom" and self.custom_pix is None:
            kind = "tractor"
        self.plow_kind = kind
        self.after_change()

    def next_plow_kind(self):
        order = list(PLOW_ORDER) + (["custom"] if self.custom_pix is not None else [])
        i = order.index(self.plow_kind) if self.plow_kind in order else -1
        self.set_plow_kind(order[(i + 1) % len(order)])

    def load_custom(self, path):
        """Загружаем свою картинку для снегоуборщика. True - получилось."""
        try:
            pm = QPixmap(path)
            if pm.isNull():
                return False
            if pm.height() > 256:
                pm = pm.scaledToHeight(256, Qt.TransformationMode.SmoothTransformation)
            self.custom_pix = pm
            return True
        except Exception:
            return False

    def pick_custom_image(self):
        path, _flt = QFileDialog.getOpenFileName(
            None, "Выберите картинку для снегоуборщика", "",
            "Изображения (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if path:
            if self.load_custom(path):
                self.custom_path = path
                self.set_plow_kind("custom")
                return
            self.tray.showMessage("Новогодний снег", "Не удалось открыть эту картинку.")
        self.sync_menu()

    def set_garlands(self, on):
        self.garlands_on = bool(on)
        self.after_change()

    def set_garland_mode(self, mode):
        self.garland_mode = mode
        self.after_change()

    def cycle_garland_mode(self):
        i = GARLAND_MODES.index(self.garland_mode) if self.garland_mode in GARLAND_MODES else -1
        self.set_garland_mode(GARLAND_MODES[(i + 1) % len(GARLAND_MODES)])

    def set_garland_palette(self, pal):
        self.garland_palette = pal
        self.after_change()

    def set_paused(self, on):
        if on == self.paused:
            return
        self.paused = on
        if on:
            self.set_capture(False)
            self.hide()
        else:
            self.show()
            self.apply_styles()
            self.last = time.perf_counter()
        self.sync_menu()

    def clear_all(self):
        for p in self.piles.values():
            p.clear()
        self.balls, self.towers, self.held = [], [], None
        self.sparkles = []

    def quit_app(self):
        try:
            self.tray.hide()
        except Exception:
            pass
        QApplication.quit()

    # ----- значок в трее и меню настроек -----
    def make_icon(self):
        pm = QPixmap(64, 64)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(38, 70, 160)))
        p.drawEllipse(2, 2, 60, 60)
        p.drawPixmap(8, 8, make_flake_sprite(48, 1, 1.0))
        p.end()
        return QIcon(pm)

    def add_action(self, menu, text, key, slot, checkable=False, group=None):
        act = QAction(text, self)
        if checkable:
            act.setCheckable(True)
        if group is not None:
            group.addAction(act)
        act.triggered.connect(slot)
        menu.addAction(act)
        self.acts[key] = act
        return act

    def build_tray(self):
        self.acts = {}
        self.groups = []
        self.tray = QSystemTrayIcon(self.make_icon(), self)
        self.tray.setToolTip("Новогодний снег")
        m = self.menu = QMenu()

        # снегоуборщик
        self.add_action(m, "Снегоуборщик", "plow",
                        lambda checked=False: self.set_plow_enabled(checked), True)
        sub = m.addMenu("Кто убирает снег")
        grp = QActionGroup(self)
        self.groups.append(grp)
        for k in PLOW_ORDER:
            name = PLOWS[k][0] if k in PLOWS else "Случайный"
            self.add_action(sub, name, "kind:" + k,
                            lambda checked=False, kk=k: self.set_plow_kind(kk), True, grp)
        self.add_action(sub, "Своя картинка…", "kind:custom",
                        lambda checked=False: self.pick_custom_image(), True, grp)
        self.add_action(m, "Вызвать снегоуборщик сейчас", "plow_now",
                        lambda checked=False: self.call_plows())
        m.addSeparator()

        # гирлянды
        self.add_action(m, "Гирлянды на окнах", "garlands",
                        lambda checked=False: self.set_garlands(checked), True)
        sub = m.addMenu("Режим гирлянд")
        grp = QActionGroup(self)
        self.groups.append(grp)
        for k in GARLAND_MODES:
            self.add_action(sub, GARLAND_MODE_NAMES[k], "gmode:" + k,
                            lambda checked=False, kk=k: self.set_garland_mode(kk), True, grp)
        sub = m.addMenu("Цвет гирлянд")
        grp = QActionGroup(self)
        self.groups.append(grp)
        for k, name in GARLAND_PALETTE_NAMES.items():
            self.add_action(sub, name, "gpal:" + k,
                            lambda checked=False, kk=k: self.set_garland_palette(kk), True, grp)
        m.addSeparator()

        # погода и ветер
        sub = m.addMenu("Погода")
        grp = QActionGroup(self)
        self.groups.append(grp)
        for k, name in WEATHER_NAMES.items():
            self.add_action(sub, name, "weather:" + k,
                            lambda checked=False, kk=k: self.set_weather(kk), True, grp)
        sub = m.addMenu("Ветер")
        grp = QActionGroup(self)
        self.groups.append(grp)
        for d, name in ((-1, "Влево"), (0, "Штиль"), (1, "Вправо")):
            self.add_action(sub, name, "wind:%d" % d,
                            lambda checked=False, dd=d: self.set_wind(dd), True, grp)
        m.addSeparator()

        # снег
        self.add_action(m, "Управление снегом мышью", "interactive",
                        lambda checked=False: self.set_interactive(checked), True)
        self.add_action(m, "Насыпать сугробы", "fill", lambda checked=False: self.fill_piles())
        self.add_action(m, "Убрать весь снег", "clear", lambda checked=False: self.clear_all())
        m.addSeparator()
        self.add_action(m, "Пауза", "paused",
                        lambda checked=False: self.set_paused(checked), True)
        self.add_action(m, "Выход", "quit", lambda checked=False: self.quit_app())

        self.tray.setContextMenu(m)
        self.tray.show()
        self.sync_menu()

    def sync_menu(self):
        """Расставляем галочки в меню по текущему состоянию."""
        acts = getattr(self, "acts", None)
        if not acts:
            return

        def put(key, value):
            a = acts.get(key)
            if a is not None:
                a.blockSignals(True)
                a.setChecked(bool(value))
                a.blockSignals(False)

        put("plow", self.plow_enabled)
        for k in PLOW_ORDER:
            put("kind:" + k, self.plow_kind == k)
        put("kind:custom", self.plow_kind == "custom")
        put("garlands", self.garlands_on)
        for k in GARLAND_MODES:
            put("gmode:" + k, self.garland_mode == k)
        for k in GARLAND_PALETTE_NAMES:
            put("gpal:" + k, self.garland_palette == k)
        for k in WEATHER_NAMES:
            put("weather:" + k, self.weather_name == k)
        for d in (-1, 0, 1):
            put("wind:%d" % d, self.wind_dir == d)
        put("interactive", self.interactive)
        put("paused", self.paused)

    # ----- снегоуборщик: когда выезжает, как чистит -----
    def call_plows(self):
        if not self.plow_enabled:
            self.set_plow_enabled(True)
        busy = {pl.key for pl in self.plows}
        for s in self.surfaces:
            if isinstance(s.key, tuple) and s.key not in busy:
                self.start_plow(s)

    def start_plow(self, s):
        S = self.S
        kind = self.plow_kind
        if kind == "random":
            kind = random.choice(("tractor", "retro", "snowmobile", "penguin"))
        if kind == "custom" and self.custom_pix is None:
            kind = "tractor"
        _name, speed, front, length = PLOWS[kind]
        if kind == "custom":
            pm = self.custom_pix
            w = max(20.0, min(200.0, 64.0 * pm.width() / max(1, pm.height())))
            front, length = w / 2 + 8, w + 20
        pl = Plow()
        pl.key, pl.kind = s.key, kind
        pl.dir = self.plow_next_dir
        self.plow_next_dir = -self.plow_next_dir
        pl.speed, pl.front, pl.length = speed * S, front * S, length * S
        pl.x = s.left - pl.length * 0.6 if pl.dir > 0 else s.right + pl.length * 0.6
        pl.dist = 0.0
        pl.puff_t = 0.0
        pl.last_front = pl.x + pl.dir * pl.front
        self.plows.append(pl)

    def plow_clear(self, pl, s, f0, f1):
        """Отвал сгребает снег между позициями f0 и f1 и разбрасывает его брызгами."""
        S = self.S
        pile, col, h = s.pile, self.column, s.pile.h
        lo, hi = min(f0, f1), max(f0, f1)
        c0 = max(0, int((lo - 2 * col - s.left) // col))
        c1 = min(pile.n, int((hi + 2 * col - s.left) // col) + 1)
        spawned = 0
        changed = False
        for c in range(c0, c1):
            hv = h[c]
            if hv <= 0.2:
                continue
            h[c] = 0.0
            changed = True
            for _ in range(min(3, int(hv / (5 * S)) + 1)):
                if spawned >= 14:
                    break
                spawned += 1
                x = s.left + c * col + random.uniform(0, col)
                y = s.top - random.uniform(0, hv)
                self.spawn_crumb(x, y,
                                 pl.dir * pl.speed * random.uniform(0.5, 1.2) + random.gauss(0, 50) * S,
                                 -random.uniform(120, 320) * S)
        if changed:
            pile.dirty = True

    def spawn_puff(self, x, y, pl, scale=1.0):
        if len(self.puffs) >= 80:
            return
        S = self.S
        pf = Puff()
        pf.key = pl.key
        pf.x, pf.y = x, y
        pf.vx = -pl.dir * random.uniform(10, 40) * S
        pf.vy = -random.uniform(30, 60) * S
        pf.life = pf.max = random.uniform(0.9, 1.4)
        pf.size = random.uniform(3.0, 5.0) * S * scale
        self.puffs.append(pf)

    def plow_effects(self, pl, s, dt):
        S = self.S
        d = pl.dir
        pl.puff_t += dt
        if pl.kind == "retro" and pl.puff_t > 0.11:
            pl.puff_t = 0.0
            self.spawn_puff(pl.x + d * 30 * S, s.top - 77 * S, pl)
        elif pl.kind == "tractor" and pl.puff_t > 0.2:
            pl.puff_t = 0.0
            self.spawn_puff(pl.x + d * 34 * S, s.top - 63 * S, pl, 0.7)
        elif pl.kind == "snowmobile":                 # из-под гусеницы летит снег
            for _ in range(2):
                self.spawn_crumb(pl.x - d * 40 * S, s.top - 8 * S,
                                 -d * random.uniform(60, 180) * S + random.gauss(0, 30) * S,
                                 -random.uniform(60, 190) * S)

    def step_plows(self, dt):
        if not self.plow_enabled:
            self.plows, self.puffs = [], []
            return
        now = self.t
        if now - self.plow_check >= 1.0:           # раз в секунду смотрим, не пора ли ехать
            self.plow_check = now
            busy = {pl.key for pl in self.plows}
            for s in self.surfaces:
                if not isinstance(s.key, tuple) or s.key in busy:
                    continue
                if now < self.plow_cool.get(s.key, 0.0):
                    continue
                pile = s.pile
                if sum(pile.h) / (pile.n * pile.max_h) >= PLOW_TRIGGER:
                    self.start_plow(s)

        alive = []
        for pl in self.plows:
            s = self.surf_by_key.get(pl.key)
            if s is None:
                continue
            move = pl.speed * dt
            pl.x += pl.dir * move
            pl.dist += move
            front = pl.x + pl.dir * pl.front
            self.plow_clear(pl, s, pl.last_front, front)
            pl.last_front = front
            self.plow_effects(pl, s, dt)
            margin = pl.length * 0.6
            finished = (pl.x > s.right + margin) if pl.dir > 0 else (pl.x < s.left - margin)
            if finished:
                self.plow_cool[pl.key] = now + PLOW_COOLDOWN
                continue
            alive.append(pl)
        self.plows = alive

        alive_p = []
        for pf in self.puffs:
            pf.life -= dt
            if pf.life <= 0:
                continue
            pf.x += pf.vx * dt
            pf.y += pf.vy * dt
            pf.vy *= max(0.0, 1.0 - 0.6 * dt)
            alive_p.append(pf)
        self.puffs = alive_p

    # ----- снегоуборщик: рисование (координаты в "единицах", 1 ед. = 1 px при 100%) -----
    def wheel(self, p, cx, cy, r, ang, tire, rim, spokes):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(*tire))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setBrush(B(*rim))
        p.drawEllipse(QPointF(cx, cy), r * 0.62, r * 0.62)
        p.setPen(QPen(QColor(*tire), max(0.8, r * 0.09)))
        for i in range(spokes):
            a = ang + i * math.tau / spokes
            p.drawLine(QPointF(cx, cy),
                       QPointF(cx + math.cos(a) * r * 0.6, cy + math.sin(a) * r * 0.6))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(*tire))
        p.drawEllipse(QPointF(cx, cy), r * 0.15, r * 0.15)

    def draw_tractor(self, p, u):
        out = QPen(QColor(0, 0, 0, 90), 0.8)
        p.setPen(out)
        p.setBrush(B(205, 55, 40))
        p.drawRoundedRect(QRectF(2, -44, 46, 24), 5, 5)             # капот
        p.drawRoundedRect(QRectF(-42, -74, 40, 42), 4, 4)           # кабина
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(170, 215, 240))
        p.drawRoundedRect(QRectF(-37, -68, 30, 26), 3, 3)           # окно
        p.setBrush(B(60, 60, 66))
        p.drawRoundedRect(QRectF(-45, -78, 46, 6), 3, 3)            # крыша
        p.drawRect(QRectF(32, -62, 4, 20))                          # выхлопная труба
        p.setBrush(B(255, 230, 120))
        p.drawEllipse(QPointF(47, -36), 3.2, 3.2)                   # фара
        self.wheel(p, -28, -22, 22, u / 22, (34, 34, 40), (205, 205, 210), 6)
        self.wheel(p, 30, -13, 13, u / 13, (34, 34, 40), (205, 205, 210), 6)
        p.setPen(QPen(QColor(80, 84, 92), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(44, -22), QPointF(55, -20))              # рычаг отвала
        p.setPen(out)
        p.setBrush(B(150, 156, 168))
        p.drawPolygon(poly((54, -38), (65, -31), (65, -4), (54, -8)))   # отвал

    def draw_retro(self, p, u):
        out = QPen(QColor(0, 0, 0, 90), 0.8)
        p.setPen(out)
        p.setBrush(B(72, 142, 128))
        p.drawRoundedRect(QRectF(-8, -42, 54, 24), 8, 8)            # капот-бочка
        p.setBrush(B(40, 50, 50))
        p.drawRoundedRect(QRectF(42, -38, 6, 16), 2, 2)             # решётка радиатора
        p.setBrush(B(60, 50, 45))
        p.drawRect(QRectF(-34, -44, 16, 4))                         # сиденье
        p.setBrush(B(200, 60, 60))
        p.drawRoundedRect(QRectF(-30, -64, 10, 20), 3, 3)           # водитель
        p.setBrush(B(255, 220, 185))
        p.drawEllipse(QPointF(-25, -68), 5.5, 5.5)
        p.setBrush(B(60, 70, 90))
        p.drawRoundedRect(QRectF(-31, -76, 12, 5), 2, 2)            # кепка
        p.setBrush(B(55, 55, 60))
        p.drawRect(QRectF(28, -74, 4, 34))                          # высокая труба
        self.wheel(p, -26, -24, 24, u / 24, (40, 40, 40), (232, 214, 160), 8)
        self.wheel(p, 34, -11, 11, u / 11, (40, 40, 40), (232, 214, 160), 6)
        p.setPen(QPen(QColor(90, 70, 50), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(44, -20), QPointF(51, -18))
        p.setPen(out)
        p.setBrush(B(152, 106, 66))
        p.drawPolygon(poly((50, -32), (60, -27), (60, -4), (50, -8)))   # деревянный отвал

    def draw_snowmobile(self, p, u):
        out = QPen(QColor(0, 0, 0, 90), 0.8)
        p.setPen(out)
        p.setBrush(B(48, 48, 54))
        p.drawRoundedRect(QRectF(-40, -14, 50, 14), 7, 7)           # гусеница
        for cx in (-32, -15, 2):
            self.wheel(p, cx, -7, 5, u / 5, (70, 70, 78), (150, 150, 160), 4)
        p.setPen(out)
        p.setBrush(B(90, 96, 112))
        p.drawPolygon(poly((12, -6), (50, -6), (58, -13), (54, -3), (12, -1)))   # лыжа
        p.setPen(QPen(QColor(70, 74, 86), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(28, -6), QPointF(32, -24))
        p.setPen(out)
        p.setBrush(B(52, 140, 222))
        p.drawPolygon(poly((-42, -14), (-38, -34), (-12, -40), (18, -34), (42, -22), (46, -14)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(255, 255, 255, 200))
        p.drawPolygon(poly((-34, -22), (30, -24), (36, -19), (-36, -17)))      # полоса
        p.setBrush(B(190, 225, 245, 220))
        p.drawPolygon(poly((14, -34), (24, -52), (32, -50), (30, -30)))        # стекло
        p.setBrush(B(40, 40, 46))
        p.drawRoundedRect(QRectF(-36, -44, 28, 7), 3, 3)                       # сиденье
        p.setBrush(B(210, 50, 60))
        p.drawRoundedRect(QRectF(-26, -64, 15, 22), 5, 5)                      # водитель
        p.setBrush(B(255, 222, 190))
        p.drawEllipse(QPointF(-17, -70), 5.5, 5.5)
        p.setBrush(B(210, 50, 60))
        p.drawPolygon(poly((-23, -73), (-11, -73), (-15, -86)))                # шапка
        p.setBrush(B(255, 255, 255))
        p.drawEllipse(QPointF(-15, -86), 2.6, 2.6)
        p.setPen(out)
        p.setBrush(B(150, 156, 168))
        p.drawPolygon(poly((50, -26), (58, -21), (58, -3), (50, -6)))          # отвал

    def draw_penguin(self, p, u):
        out = QPen(QColor(0, 0, 0, 90), 0.8)
        sw = math.sin(u * 0.18)
        p.translate(0, -abs(sw) * 2.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(245, 150, 40))
        p.drawEllipse(QPointF(-5 + sw * 5, -2), 6, 3)               # лапки шагают
        p.drawEllipse(QPointF(5 - sw * 5, -2), 6, 3)
        # лопата: черенок и широкий скребок
        p.setPen(QPen(QColor(120, 84, 50), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(8, -34), QPointF(34, -9))
        p.setPen(out)
        p.setBrush(B(150, 156, 168))
        p.drawPolygon(poly((30, -14), (41, -10), (43, 0), (31, 0)))
        # тело раскачивается при ходьбе
        p.save()
        p.translate(0, -4)
        p.rotate(sw * 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(32, 36, 52))
        p.drawEllipse(QPointF(0, -26), 14, 23)
        p.setBrush(B(245, 245, 250))
        p.drawEllipse(QPointF(3, -24), 9, 16)
        p.setBrush(B(32, 36, 52))
        p.drawEllipse(QPointF(3, -52), 11, 10)                      # голова
        p.drawEllipse(QPointF(8, -33), 4.5, 9)                      # крыло
        p.setBrush(B(255, 255, 255))
        p.drawEllipse(QPointF(8, -54), 3.2, 3.2)
        p.setBrush(B(20, 20, 24))
        p.drawEllipse(QPointF(9, -54), 1.5, 1.5)
        p.setBrush(B(250, 160, 40))
        p.drawPolygon(poly((12, -52), (21, -49), (12, -47)))        # клюв
        p.setBrush(B(206, 52, 56))
        p.drawRoundedRect(QRectF(-8, -44, 22, 6), 3, 3)             # шарф
        p.drawPolygon(poly((-6, -58), (12, -58), (10, -76)))        # шапка Санты
        p.setBrush(B(255, 255, 255))
        p.drawRoundedRect(QRectF(-8, -61, 22, 5), 2.5, 2.5)
        p.drawEllipse(QPointF(10, -76), 3, 3)
        p.restore()

    def draw_custom(self, p, u):
        pm = self.custom_pix
        if pm is None or pm.isNull():
            return
        h = 64.0
        w = max(20.0, min(200.0, h * pm.width() / max(1, pm.height())))
        p.drawPixmap(QRectF(-w / 2, -h, w, h), pm, QRectF(0, 0, pm.width(), pm.height()))
        p.setPen(QPen(QColor(0, 0, 0, 90), 0.8))
        p.setBrush(B(150, 156, 168))
        p.drawPolygon(poly((w / 2 - 2, -30), (w / 2 + 8, -25), (w / 2 + 8, -3), (w / 2 - 2, -6)))

    def draw_plows(self, p):
        S = self.S
        for pl in self.plows:
            s = self.surf_by_key.get(pl.key)
            if s is None:
                continue
            region = self.clip_region(s.left, s.top - 130 * S, s.right, s.top + 4, s.occ, True)
            if region.isEmpty():
                continue
            p.save()
            p.setClipRegion(region)
            u = pl.dist / S
            p.save()
            p.translate(pl.x, s.top)
            p.scale(pl.dir * S, S)
            if pl.kind != "penguin":
                p.translate(0, -abs(math.sin(u * 0.09)) * 1.2)       # лёгкая тряска на ходу
            getattr(self, "draw_" + pl.kind)(p, u)
            p.restore()
            p.setPen(Qt.PenStyle.NoPen)
            for pf in self.puffs:
                if pf.key != pl.key:
                    continue
                a = max(0.0, pf.life / pf.max)
                rad = pf.size * (1.0 + (1.0 - a) * 1.8)
                p.setBrush(B(215, 215, 225, int(150 * a)))
                p.drawEllipse(QPointF(pf.x, pf.y), rad, rad)
            p.restore()

    # ----- гирлянды на окнах -----
    def garland_points(self, key, w, h):
        """Позиции лампочек вдоль рамки окна (в координатах от левого верхнего угла)."""
        c = self.garland_cache.get(key)
        if c is not None and c[0] == w and c[1] == h:
            return c[2]
        sp = GARLAND_SPACING * self.S
        pts = []
        n = max(2, int(w / sp))
        pts += [(w * k / n, 0.0) for k in range(n)]                  # верх
        n = max(2, int(h / sp))
        pts += [(float(w), h * k / n) for k in range(n)]             # правая сторона
        n = max(2, int(w / sp))
        pts += [(w - w * k / n, float(h)) for k in range(n)]         # низ
        n = max(2, int(h / sp))
        pts += [(0.0, h - h * k / n) for k in range(n)]              # левая сторона
        self.garland_cache[key] = (w, h, pts)
        return pts

    def draw_garlands(self, p):
        if not self.garlands_on or not self.garland_wins:
            return
        S = self.S
        t = self.t
        mode = self.garland_mode
        pal = GARLAND_PALETTES.get(self.garland_palette, GARLAND_PALETTES["color"])
        npal = len(pal)
        hs = 11 * S
        wire = QPen(QColor(20, 60, 36, 190), max(1.2, 1.3 * S))
        for hwnd, l, tp, r, b, occ in self.garland_wins:
            pts = self.garland_points(hwnd, r - l, b - tp)
            pad = 14 * S
            region = self.clip_region(l - pad, tp - pad, r + pad, b + pad, occ)
            if region is not None and region.isEmpty():
                continue
            p.save()
            if region is not None:
                p.setClipRegion(region)
            p.setPen(wire)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(l - 1, tp - 1, r - l + 2, b - tp + 2), 7, 7)
            for i, (ox, oy) in enumerate(pts):
                if mode == "wave":                                    # волна бежит по кругу
                    v = 0.5 + 0.5 * math.sin(t * 4.0 - i * 0.45)
                    v = v * v
                elif mode == "twinkle":                               # каждая лампочка мигает сама
                    v = 0.5 + 0.5 * math.sin(t * 2.6 + i * 2.399)
                else:
                    v = 1.0
                lvl = min(7, max(0, int(v * 7.999)))
                p.drawPixmap(int(l + ox - hs), int(tp + oy - hs), self.bulbs[pal[i % npal]][lvl])
            p.restore()

    # ----- главный цикл -----
    def tick(self):
        now = time.perf_counter()
        dt = min(max(now - self.last, 0.001), 0.05)
        self.last = now

        if self.handle_hotkeys() or self.paused:
            return
        self.t += dt
        self.frame += 1

        if self.frame % REFRESH_EVERY == 0:
            self.refresh(now)
        if self.frame % FPS == 0:   # раз в секунду поднимаем оверлей над панелью задач
            user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

        self.handle_mouse(dt)

        S = self.S
        vx, vy, vw, vh = self.vx, self.vy, self.vw, self.vh
        surfaces = self.surfaces
        col_w = self.column

        wc = WEATHER[self.weather_name]
        gust = wc["gust"] * (1.0 if self.wind_dir else 0.35)
        wind = (wc["wind"] * self.wind_dir
                + gust * math.sin(self.t * 0.35) * math.sin(self.t * 0.13 + 1.0))
        speed_mul, sway_mul = wc["speed"], wc["sway"]

        # --- снежинки ---
        flakes = self.flakes
        for i in range(self.active):
            f = flakes[i]
            f.phase += f.freq * dt
            f.angle += f.spin * dt
            x = f.x + (wind + math.sin(f.phase) * SWAY * f.sway * sway_mul) * S * dt
            y = f.y + f.vy * speed_mul * dt
            half = f.half

            if x < vx - 30:
                x += vw + 60
            elif x > vx + vw + 30:
                x -= vw + 60

            landed = False
            for s in surfaces:
                if x < s.left or x >= s.right:
                    continue
                pile = s.pile
                col = min(pile.n - 1, int((x - s.left) // col_w))
                surf_y = s.top - pile.h[col]
                if f.y + half <= surf_y + 3 and y + half >= surf_y and s.is_visible_at(x):
                    pile.drop(col, self.sizes[f.idx] * 0.12 * GROWTH)
                    landed = True
                    break

            if landed or y > vy + vh + 30:
                self.new_flake(f)
            else:
                f.x, f.y = x, y

        # --- крошки (рассыпающийся снег) ---
        g = GRAVITY * S
        alive = []
        for c in self.crumbs:
            c.vy += g * dt
            c.vx -= c.vx * 0.5 * dt
            nx = c.x + c.vx * dt
            ny = c.y + c.vy * dt
            r = self.crumb_r[c.idx]
            land = None
            if c.vy > 0:
                for s in surfaces:
                    if nx < s.left or nx >= s.right:
                        continue
                    pile = s.pile
                    col = min(pile.n - 1, int((nx - s.left) // col_w))
                    surf_y = s.top - pile.h[col]
                    if c.y + r <= surf_y + 4 and ny + r >= surf_y and s.is_visible_at(nx):
                        land = (s, col, surf_y)
                        break
            if land:
                s, col, surf_y = land
                if c.vy > BOUNCE_SPEED * S and c.bounces < 2:
                    ny = surf_y - r
                    c.vy = -c.vy * 0.28
                    c.vx = c.vx * 0.6 + random.uniform(-40, 40) * S
                    c.bounces += 1
                else:
                    s.pile.drop(col, self.crumb_amt[c.idx])
                    continue
            elif ny > vy + vh + 40 or nx < vx - 150 or nx > vx + vw + 150:
                continue
            c.x, c.y = nx, ny
            alive.append(c)
        self.crumbs = alive

        # --- шары и снеговики ---
        self.step_balls(dt)
        self.step_towers(dt)
        self.step_sparkles(dt)
        self.step_plows(dt)

        self.update()

    # ----- отрисовка -----
    def draw_ball(self, p, x, y, r, ang=None):
        grad = QRadialGradient(QPointF(x - r * 0.35, y - r * 0.4), r * 1.35)
        grad.setColorAt(0.0, QColor(255, 255, 255))
        grad.setColorAt(0.65, QColor(240, 246, 253))
        grad.setColorAt(1.0, QColor(192, 211, 238))
        p.setBrush(QBrush(grad))
        p.setPen(self.ball_pen)
        p.drawEllipse(QPointF(x, y), r, r)
        if ang is not None:                      # крапинки, по которым видно, как шар катится
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.speck_brush)
            for k in range(4):
                a = ang + k * 1.7
                d = r * (0.35 + 0.12 * k)
                p.drawEllipse(QPointF(x + math.cos(a) * d, y + math.sin(a) * d),
                              r * 0.09, r * 0.09)

    @staticmethod
    def pop(age, start, dur):
        """Появление с "перелётом": 0 -> ~1.1 -> 1 (как мягкий отскок)."""
        u = (age - start) / dur
        if u <= 0.0:
            return 0.0
        if u >= 1.0:
            return 1.0
        c1 = 1.70158
        c3 = c1 + 1.0
        return 1.0 + c3 * (u - 1.0) ** 3 + c1 * (u - 1.0) ** 2

    def draw_snowman_details(self, p, circles, age):
        """Лицо, руки, пуговицы, шарф и шапка. age - сколько секунд прошло с рождения."""
        S = self.S
        anim = SNOWMAN_ANIM and age is not None and age < 1.3

        def k(start, dur):
            return self.pop(age, start, dur) if anim else 1.0

        (_bx, _by, _br), (mx, my, mr), (hx, hy, hr) = circles
        p.setPen(Qt.PenStyle.NoPen)

        # руки-веточки вырастают из туловища
        ka = k(0.15, 0.40)
        if ka > 0.01:
            p.setPen(QPen(QColor(112, 76, 44), max(2.0, 2 * S),
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for sgn in (-1, 1):
                jx, jy = mx + sgn * mr * 0.85, my - mr * 0.1
                p.drawLine(QPointF(jx, jy),
                           QPointF(jx + sgn * mr * 1.05 * ka, jy - mr * 0.8 * ka))
                tx, ty = jx + sgn * mr * 0.6 * ka, jy - mr * 0.42 * ka
                p.drawLine(QPointF(tx, ty), QPointF(tx, ty - mr * 0.53 * ka))
            p.setPen(Qt.PenStyle.NoPen)

        # пуговицы появляются по очереди
        p.setBrush(self.coal)
        for i, yy in enumerate((-0.45, 0.0, 0.45)):
            kb = k(0.20 + i * 0.07, 0.30)
            if kb > 0.01:
                p.drawEllipse(QPointF(mx + mr * 0.08, my + mr * yy),
                              mr * 0.09 * kb, mr * 0.09 * kb)

        # шарф "наезжает" на шею
        ks = k(0.30, 0.40)
        if ks > 0.01:
            p.setBrush(self.red)
            p.drawRoundedRect(QRectF(hx - hr * 0.85 * ks, hy + hr * 0.62, hr * 1.7 * ks, hr * 0.38),
                              hr * 0.18, hr * 0.18)
            p.drawRoundedRect(QRectF(hx + hr * 0.25, hy + hr * 0.9, hr * 0.32, hr * 0.75 * ks),
                              hr * 0.12, hr * 0.12)

        # лицо: глаза, улыбка, морковка
        p.setBrush(self.coal)
        for i, ex in enumerate((0.12, 0.58)):
            ke = k(0.36 + i * 0.06, 0.28)
            if ke > 0.01:
                p.drawEllipse(QPointF(hx + hr * ex, hy - hr * 0.18),
                              hr * 0.09 * ke, hr * 0.09 * ke)
        for i, (sx, sy) in enumerate(((0.0, 0.42), (0.2, 0.52), (0.42, 0.55), (0.62, 0.48))):
            km = k(0.52 + i * 0.05, 0.25)
            if km > 0.01:
                p.drawEllipse(QPointF(hx + hr * sx, hy + hr * sy),
                              hr * 0.05 * km, hr * 0.05 * km)
        kn = k(0.46, 0.35)
        if kn > 0.01:
            p.setBrush(self.orange)
            p.drawPolygon(QPolygonF([QPointF(hx + hr * 0.3, hy - hr * 0.02),
                                     QPointF(hx + hr * 0.3, hy + hr * 0.26),
                                     QPointF(hx + hr * (0.3 + 1.05 * kn), hy + hr * 0.2)]))

        # шапка Санты падает сверху и слегка подпрыгивает
        kh = k(0.58, 0.50)
        if kh > 0.01:
            p.save()
            p.setOpacity(min(1.0, kh * 3.0))
            p.translate(0, -(1.0 - kh) * hr * 2.6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.red)
            p.drawPolygon(QPolygonF([QPointF(hx - hr * 0.82, hy - hr * 0.62),
                                     QPointF(hx + hr * 0.82, hy - hr * 0.62),
                                     QPointF(hx + hr * 0.55, hy - hr * 1.85)]))
            p.setBrush(self.white)
            p.setPen(self.ball_pen)
            p.drawRoundedRect(QRectF(hx - hr * 0.95, hy - hr * 0.85, hr * 1.9, hr * 0.32),
                              hr * 0.16, hr * 0.16)
            p.drawEllipse(QPointF(hx + hr * 0.55, hy - hr * 1.85), hr * 0.2, hr * 0.2)
            p.restore()

    def draw_sparkle(self, p, x, y, size, col, alpha):
        c = QColor(col[0], col[1], col[2], max(0, min(255, int(255 * alpha))))
        p.setPen(QPen(c, max(1.0, size * 0.22),
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x - size, y), QPointF(x + size, y))
        p.drawLine(QPointF(x, y - size), QPointF(x, y + size))
        d = size * 0.55
        p.setPen(QPen(c, max(0.8, size * 0.14),
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x - d, y - d), QPointF(x + d, y + d))
        p.drawLine(QPointF(x - d, y + d), QPointF(x + d, y - d))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.translate(-self.vx, -self.vy)

        # сугробы (их закрывают только окна, лежащие выше поверхности, на которой они лежат)
        p.setPen(self.pile_pen)
        p.setBrush(self.pile_brush)
        for s in self.surfaces:
            path = s.pile.path
            if path is None or path.isEmpty():
                continue
            region = self.clip_region(s.left, s.top - s.pile.max_h - 4,
                                      s.right, s.top + 3, s.occ)
            if region is not None and region.isEmpty():
                continue
            p.save()
            if region is not None:
                p.setClipRegion(region)
            p.translate(s.left, s.top)
            p.drawPath(path)
            p.restore()

        # гирлянды на окнах и снегоуборщик
        self.draw_garlands(p)
        self.draw_plows(p)

        # снеговики и башенки (с анимацией появления)
        for t in self.towers:
            circles = t.circles()
            rmax = max(t.radii)
            top = circles[-1][1] - circles[-1][2] * 2.6
            region = self.object_clip(None if t.falling else t.key,
                                      t.x - rmax * 2.3, top, t.x + rmax * 2.3, t.y + 3)
            if region is not None and region.isEmpty():
                continue
            age = (self.t - t.born) if t.born >= 0 else None
            p.save()
            if region is not None:
                p.setClipRegion(region)
            if SNOWMAN_ANIM and age is not None and age < 1.5:
                # "желейная" пружинка: снеговик вытягивается, сжимается и успокаивается
                w = math.exp(-5.0 * age) * math.cos(20.0 * age)
                s0 = 0.78 + 0.22 * self.pop(age, 0.0, 0.35)
                sy = (1.0 + 0.16 * w) * s0
                sx = (1.0 - 0.09 * w) * s0
                p.translate(t.x, t.y)
                p.scale(sx, sy)
                p.translate(-t.x, -t.y)
            for cx, cy, r in circles:
                self.draw_ball(p, cx, cy, r)
            if len(circles) == 3:
                self.draw_snowman_details(p, circles, age)
            p.restore()

        # свободные шары (шар в руке рисуется поверх всего)
        for b in self.balls:
            if b.r <= 0:
                continue
            region = None if b.held else self.object_clip(
                b.key, b.x - b.r - 1, b.y - b.r - 1, b.x + b.r + 1, b.y + b.r + 1)
            if region is not None and region.isEmpty():
                continue
            if region is not None:
                p.save()
                p.setClipRegion(region)
                self.draw_ball(p, b.x, b.y, b.r, b.ang)
                p.restore()
            else:
                self.draw_ball(p, b.x, b.y, b.r, b.ang)

        # крошки, искорки и снежинки - только на видимом рабочем столе
        region = self.desk_region
        if region is None or not region.isEmpty():
            p.save()
            if region is not None:
                p.setClipRegion(region)

            groups = ([], [], [])
            for c in self.crumbs:
                groups[c.idx].append(QPointF(c.x, c.y))
            for i in range(3):
                if groups[i]:
                    poly = QPolygonF(groups[i])
                    p.setPen(self.crumb_pens_edge[i])
                    p.drawPoints(poly)
                    p.setPen(self.crumb_pens[i])
                    p.drawPoints(poly)

            for sp in self.sparkles:
                alpha = min(1.0, sp.life / sp.max * 1.6)
                size = sp.size * (0.75 + 0.25 * math.sin(sp.life * 30))
                self.draw_sparkle(p, sp.x, sp.y, size, sp.col, alpha)

            for i in range(self.active):
                f = self.flakes[i]
                pm = self.sprites[f.idx][f.design]
                hs = pm.width() / 2
                p.save()
                p.translate(f.x, f.y)
                p.rotate(f.angle)
                p.drawPixmap(int(-hs), int(-hs), pm)
                p.restore()
            p.restore()
        p.end()

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)     # приложение живёт в трее
    overlay = SnowOverlay()  # noqa: F841  (держим ссылку, чтобы окно не удалилось)
    print("Снег идёт! Все настройки - в меню значка снежинки в трее (справа внизу).")
    print("Горячие клавиши (с Ctrl+Alt): Q - выход, P - пауза, C - убрать снег, F - насыпать,")
    print("L/N/B - погода, A/D/S - ветер, G - гирлянды, M - режим гирлянд,")
    print("U - снегоуборщик вкл/выкл, T - сменить снегоуборщика, K - вызвать его сейчас,")
    print("I - вкл/выкл управление снегом мышью.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()