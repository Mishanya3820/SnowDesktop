"""
Новогодний снег на рабочем столе, версия 7 (Windows 10/11)

Установка:   pip install PySide6
Запуск:      python new_year_snow.py


ГОРЯЧИЕ КЛАВИШИ (все с Ctrl+Alt, работают из любого окна)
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
    from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
    from PySide6.QtGui import (QAction, QActionGroup, QBrush, QColor, QGuiApplication,
                               QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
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
SPLASH_SPEED = 380           # при ударе о землю быстрее этого снег рассыпается пылью (отскока нет)
SHED_SPEED = 90              # скорость окна, с которой с него начинает сыпаться снег
MAX_CRUMBS = 1500            # лимит летящих комьев и крошек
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
ERODE_RATE = 1.2             # как охотно ветер сдувает снег с верхушек сугробов (0 - не сдувает)
WALLPAPER = True             # живые обои (домик в зимнем лесу) включены при первом запуске
WALLPAPER_FPS = 24           # частота обновления живых обоев
SAVE_SETTINGS = True         # запоминать выбор из меню в трее между запусками (он главнее настроек выше)

INTERACTIVE = True           # мышиное управление снегом включено при старте
SWEEP_SPEED = 110            # смахивание начинается, когда курсор идёт вдоль сугроба быстрее (px/сек)
SWEEP_RADIUS = 70            # длина "шлейфа" за курсором, в котором сметается снег, px
SWEEP_GUARD = 26             # снег в этом радиусе вокруг курсора не трогаем (чтобы можно было схватить), px
SWEEP_ARM_DIST = 16          # столько px курсор должен пройти над снегом, прежде чем начнётся смахивание
SWEEP_LEVEL = "mid"          # чувствительность смахивания: off - выкл, low, mid, high (меню в трее)
SWEEP_FLAKES = True          # снежинки разлетаются от курсора, как от порыва ветра
SWEEP_POWER = {"off": 0.0, "low": 0.5, "mid": 1.0, "high": 1.8}
SWEEP_LEVEL_NAMES = {"off": "Выключено", "low": "Слабая", "mid": "Средняя", "high": "Сильная"}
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
    "wallpaper": "W",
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
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = ctypes.c_void_p
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                       wintypes.LPARAM, wintypes.UINT, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
user32.SetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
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


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def fills_work_area(hwnd, l, t, r, b, tol=8):
    """Окно занимает всю рабочую область монитора (развёрнуто или в полноэкранном режиме)?
    IsZoomed такие окна не всегда распознаёт (F11 в браузере, видео, игры), поэтому
    дополнительно сравниваем размеры окна с размерами монитора."""
    try:
        hmon = user32.MonitorFromWindow(hwnd, 2)         # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            w = mi.rcWork
            return (l <= w.left + tol and t <= w.top + tol
                    and r >= w.right - tol and b >= w.bottom - tol)
    except Exception:
        pass
    return False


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


# ------------------------- Живые обои -------------------------
FLOOR_KEY = ("floor", 0)          # "пол" - низ экрана (сюда ложится снег, если нет панели задач)
GWL_STYLE = -16


def is_tray(key):
    return isinstance(key, tuple) and key[0] == "tray"


def col_noise(c, salt=0):
    """Детерминированный "шум" 0..1 для столбика c (чтобы неровности снега не мерцали)."""
    v = (c * 2654435761 + salt * 97531 + 12345) & 0xFFFFFFFF
    v ^= v >> 15
    v = (v * 2246822519) & 0xFFFFFFFF
    v ^= v >> 13
    return (v & 0xFFFF) / 65535.0


def find_desktop():
    """
    Ищем окно рабочего стола, в которое можно встроить свои обои так, чтобы они оказались
    ПОЗАДИ значков, но поверх родных обоев. Возвращает {"parent": hwnd, "after": hwnd|None}
    или None, если подходящего окна не нашли.
    """
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return None
    res = ctypes.c_size_t(0)
    # просим Проводник создать отдельное окно WorkerW под обои
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0, 1000, ctypes.byref(res))
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(res))

    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    child_ww = user32.FindWindowExW(progman, None, "WorkerW", None)
    if defview and child_ww:
        # Windows 11 24H2: значки и WorkerW - дочерние окна Progman. Встраиваемся в Progman
        # и ставим своё окно сразу под окном со значками.
        return {"parent": progman, "after": defview}

    found = []

    def callback(hwnd, _lparam):
        if user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
            ww = user32.FindWindowExW(None, hwnd, "WorkerW", None)   # следующий за окном значков
            if ww:
                found.append(ww)
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    if found:
        return {"parent": found[0], "after": None}      # Windows 10 / 11 до 24H2
    return None


def attach_to_desktop(hwnd, desk):
    """Делаем окно hwnd дочерним окном рабочего стола. True - получилось."""
    user32.SetParent(hwnd, desk["parent"])
    style = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    style = (style & ~0x80000000) | 0x40000000          # WS_POPUP -> WS_CHILD
    user32.SetWindowLongW(hwnd, GWL_STYLE, style)
    return user32.GetParent(hwnd) == desk["parent"]


def place_on_desktop(hwnd, desk, x, y, w, h):
    """Ставим окно на нужное место (x, y - экранные координаты) и под значки."""
    rc = wintypes.RECT()
    user32.GetWindowRect(desk["parent"], ctypes.byref(rc))
    # SWP_NOACTIVATE | SWP_SHOWWINDOW
    user32.SetWindowPos(hwnd, desk["after"], int(x - rc.left), int(y - rc.top),
                        int(w), int(h), 0x0010 | 0x0040)


class WallpaperScene:
    """Уютный зимний вечер: домик в лесу, луна, звёзды, дым из трубы, тёплый свет в окнах,
    мигающие гирлянды на доме и на ёлке, редкие падающие звёзды."""

    PALETTE = [(255, 90, 90), (255, 205, 80), (100, 230, 130), (110, 180, 255), (215, 130, 255)]

    def __init__(self, w, h, S):
        self.w, self.h, self.S = float(w), float(h), S
        self.t = 0.0
        self.rnd = random.Random(11)
        rnd = self.rnd

        # --- домик ---
        W = min(self.w * 0.24, self.h * 0.62)
        self.W = W
        self.cx = self.w * 0.66
        self.gy = self.h * 0.80
        self.base_y = self.gy + self.h * 0.012
        self.wall_h = W * 0.52
        self.wall_top = self.base_y - self.wall_h
        self.eave = W * 0.07
        self.apex_y = self.wall_top - W * 0.40
        self.left = self.cx - W / 2
        self.right = self.cx + W / 2
        ww = W * 0.20
        wy = self.wall_top + self.wall_h * 0.26
        self.win = [(self.cx - W * 0.33 - ww / 2, wy, ww, ww),
                    (self.cx + W * 0.33 - ww / 2, wy, ww, ww)]
        self.win_phase = [0.0, 2.1]
        self.door = (self.cx - W * 0.075, self.base_y - W * 0.30, W * 0.15, W * 0.30)
        self.chimney = (self.cx + W * 0.22, self.apex_y + W * 0.03, W * 0.085)   # x, верх, ширина

        # --- звёзды (часть мерцает) ---
        self.stars = []
        for _ in range(int(self.w * self.h / 9000)):
            self.stars.append((rnd.uniform(0, self.w), rnd.uniform(0, self.h * 0.68),
                               rnd.uniform(0.5, 1.7) * S, rnd.randint(110, 255),
                               rnd.random() < 0.22, rnd.uniform(0, 6.28), rnd.uniform(0.8, 2.6)))
        self.twinkle = [s for s in self.stars if s[4]]

        # --- гирлянда на доме ---
        step = W * 0.055
        self.wires, self.bulbs = [], []
        lx, rx = self.left - self.eave, self.right + self.eave
        ey = self.wall_top + W * 0.02
        self.lx, self.rx, self.ey = lx, rx, ey
        for (x0, y0), (x1, y1) in (((lx, ey), (self.cx, self.apex_y)),
                                   ((self.cx, self.apex_y), (rx, ey))):
            n = max(3, int(math.hypot(x1 - x0, y1 - y0) / step))
            pts = [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n + 1)]
            self.wires.append(pts)
            self.bulbs += pts[:-1]
        for sw in range(3):                                # три провисающие гирлянды под карнизом
            xa = lx + (rx - lx) * sw / 3
            xb = lx + (rx - lx) * (sw + 1) / 3
            n = 7
            pts = [(xa + (xb - xa) * k / n,
                    ey + W * 0.015 + math.sin(math.pi * k / n) * W * 0.04) for k in range(n + 1)]
            self.wires.append(pts)
            self.bulbs += pts[1:-1]

        # --- наряженная ёлка слева от домика ---
        self.tree_x = self.cx - W * 0.80
        self.tree_base = self.gy + self.h * 0.03
        self.tree_h = W * 0.70
        self.tree_bulbs = []
        th = self.tree_h
        for _ in range(26):
            i = rnd.randrange(4)
            yb = self.tree_base - th * 0.06 - i * th * 0.20
            yt = yb - th * 0.36
            hw = th * 0.30 * (1 - i * 0.2)
            v = rnd.uniform(0.15, 0.95)
            y = yb - (yb - yt) * v
            half = hw * (1 - v) * 0.8
            self.tree_bulbs.append((self.tree_x + rnd.uniform(-half, half), y))

        # --- спрайты лампочек ---
        self.px = max(14, int(W * 0.075))
        self.sprites = [[make_bulb_sprite(col, 0.1 + 0.9 * i / 7, self.px) for i in range(8)]
                        for col in self.PALETTE]
        self.smoke = []
        self.smoke_t = 0.0
        self.meteor = None
        self.meteor_t = rnd.uniform(4, 9)

    # ---------- статичная картинка (рисуется один раз) ----------
    def hill(self, p, base, amp, col, seed):
        pts = [(0.0, self.h)]
        n = 60
        for i in range(n + 1):
            x = self.w * i / n
            y = base + amp * (math.sin(x * 0.0021 + seed * 1.7) + 0.55 * math.sin(x * 0.0057 + seed * 3.6))
            pts.append((x, y))
        pts.append((self.w, self.h))
        p.setBrush(B(*col))
        p.drawPolygon(poly(*pts))

    def pine(self, p, x, base, ht, col):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(38, 26, 22))
        p.drawRect(QRectF(x - ht * 0.03, base - ht * 0.09, ht * 0.06, ht * 0.09))
        for i in range(4):
            yb = base - ht * 0.07 - i * ht * 0.22
            yt = yb - ht * 0.40
            hw = ht * 0.21 * (1 - i * 0.2)
            p.setBrush(B(*col))
            p.drawPolygon(poly((x - hw, yb), (x + hw, yb), (x, yt)))
            p.setBrush(B(235, 242, 255, 215))                        # снег на лапах
            p.drawPolygon(poly((x, yt), (x - hw * 0.62, yt + (yb - yt) * 0.55),
                               (x - hw * 0.25, yt + (yb - yt) * 0.46),
                               (x, yt + (yb - yt) * 0.58),
                               (x + hw * 0.25, yt + (yb - yt) * 0.46),
                               (x + hw * 0.62, yt + (yb - yt) * 0.55)))

    def render_static(self):
        w, h, S, W = self.w, self.h, self.S, self.W
        rnd = random.Random(23)
        pm = QPixmap(int(w), int(h))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # небо
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, QColor(6, 11, 40))
        g.setColorAt(0.45, QColor(22, 32, 86))
        g.setColorAt(0.78, QColor(64, 66, 128))
        g.setColorAt(1.0, QColor(90, 92, 150))
        p.fillRect(QRectF(0, 0, w, h), QBrush(g))
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, r, a, tw, _ph, _sp in self.stars:
            if not tw:
                p.setBrush(B(255, 255, 255, a))
                p.drawEllipse(QPointF(x, y), r, r)

        # луна
        mx, my, mr = w * 0.84, h * 0.17, min(w, h * 1.5) * 0.045
        halo = QRadialGradient(QPointF(mx, my), mr * 5.0)
        halo.setColorAt(0.0, QColor(255, 244, 210, 150))
        halo.setColorAt(0.25, QColor(230, 235, 255, 60))
        halo.setColorAt(1.0, QColor(150, 170, 255, 0))
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(mx, my), mr * 5.0, mr * 5.0)
        p.setBrush(B(255, 250, 228))
        p.drawEllipse(QPointF(mx, my), mr, mr)
        p.setBrush(B(236, 228, 200, 150))
        for dx, dy, rr in ((-0.3, -0.2, 0.22), (0.25, 0.1, 0.17), (-0.05, 0.38, 0.13)):
            p.drawEllipse(QPointF(mx + dx * mr, my + dy * mr), rr * mr, rr * mr)

        # дальние холмы и лес
        self.hill(p, h * 0.70, h * 0.035, (36, 46, 108), 1)
        self.hill(p, h * 0.745, h * 0.03, (28, 38, 94), 2)
        zone = (self.left - W * 0.62, self.right + W * 0.62)
        x = -0.02 * w
        while x < w * 1.02:
            if not (zone[0] < x < zone[1]):
                self.pine(p, x, h * 0.775, h * rnd.uniform(0.11, 0.19), (22, 48, 86))
            x += w * rnd.uniform(0.018, 0.04)
        self.hill(p, h * 0.80, h * 0.012, (205, 218, 242), 3)
        x = -0.02 * w
        while x < w * 1.02:
            if x < self.left - W * 0.9 or x > self.right + W * 0.9:
                self.pine(p, x, h * 0.83, h * rnd.uniform(0.17, 0.30), (14, 36, 60))
            x += w * rnd.uniform(0.04, 0.07)

        # дорожка к двери
        dcx = self.door[0] + self.door[2] / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(176, 192, 228, 150))
        p.drawPolygon(poly((dcx - W * 0.05, self.base_y), (dcx + W * 0.05, self.base_y),
                           (dcx + W * 0.30, h), (dcx - W * 0.30, h)))

        # стены из брёвен
        L, R, top, base = self.left, self.right, self.wall_top, self.base_y
        p.setBrush(B(122, 80, 48))
        p.drawRect(QRectF(L, top, W, self.wall_h))
        log = W * 0.047
        y = top + log
        while y < base:
            p.setPen(QPen(QColor(78, 48, 28), max(1.0, W * 0.006)))
            p.drawLine(QPointF(L, y), QPointF(R, y))
            p.setPen(QPen(QColor(150, 102, 64, 140), max(1.0, W * 0.004)))
            p.drawLine(QPointF(L, y - log * 0.35), QPointF(R, y - log * 0.35))
            y += log
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(142, 94, 58))
        y = top + log * 0.5
        while y < base:                                     # торцы брёвен по углам
            for ex in (L, R):
                p.drawEllipse(QPointF(ex, y), log * 0.55, log * 0.5)
            y += log

        # крыша
        lx, rx, ey, apex = self.lx, self.rx, self.ey, self.apex_y
        p.setBrush(B(62, 40, 38))
        p.drawPolygon(poly((lx, ey + W * 0.05), (self.cx, apex - W * 0.005), (rx, ey + W * 0.05)))
        p.setBrush(B(244, 248, 255))                        # шапка снега на крыше
        p.drawPolygon(poly((lx - W * 0.012, ey + W * 0.022), (self.cx, apex - W * 0.04),
                           (rx + W * 0.012, ey + W * 0.022)))
        xx = lx
        while xx < rx:                                      # комья снега по краю и сосульки
            p.setBrush(B(244, 248, 255))
            p.drawEllipse(QPointF(xx, ey + W * 0.02), W * 0.03, W * 0.022)
            if col_noise(int(xx), 5) > 0.55:
                p.setBrush(B(210, 228, 250, 220))
                ln = W * (0.02 + 0.03 * col_noise(int(xx), 6))
                p.drawPolygon(poly((xx - W * 0.008, ey + W * 0.035), (xx + W * 0.008, ey + W * 0.035),
                                   (xx, ey + W * 0.035 + ln)))
            xx += W * 0.06

        # труба
        chx, chy, chw = self.chimney
        p.setBrush(B(112, 62, 54))
        p.drawRect(QRectF(chx, chy, chw, W * 0.20))
        p.setBrush(B(244, 248, 255))
        p.drawRoundedRect(QRectF(chx - chw * 0.12, chy - chw * 0.22, chw * 1.24, chw * 0.45),
                          chw * 0.2, chw * 0.2)

        # дверь и венок
        dx, dy, dw, dh = self.door
        p.setBrush(B(58, 34, 22))
        p.drawRect(QRectF(dx - dw * 0.1, dy - dw * 0.08, dw * 1.2, dh + dw * 0.08))
        p.setBrush(B(88, 54, 34))
        p.drawRect(QRectF(dx, dy, dw, dh))
        p.setBrush(B(250, 214, 120))
        p.drawEllipse(QPointF(dx + dw * 0.82, dy + dh * 0.55), dw * 0.05, dw * 0.05)
        p.setPen(QPen(QColor(34, 120, 70), max(2.0, dw * 0.14)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(dx + dw / 2, dy + dh * 0.28), dw * 0.28, dw * 0.28)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(B(210, 40, 48))
        p.drawEllipse(QPointF(dx + dw / 2, dy + dh * 0.28 + dw * 0.28), dw * 0.09, dw * 0.09)

        # рамы и подоконники окон (стекло рисуется в динамике)
        for wx, wy, ww, wh in self.win:
            p.setBrush(B(58, 36, 26))
            p.drawRect(QRectF(wx - ww * 0.12, wy - ww * 0.12, ww * 1.24, wh * 1.24))
            p.setBrush(B(244, 248, 255))
            p.drawRoundedRect(QRectF(wx - ww * 0.2, wy + wh * 1.1, ww * 1.4, wh * 0.16),
                              wh * 0.08, wh * 0.08)

        # наряженная ёлка
        th = self.tree_h
        p.setBrush(B(46, 30, 24))
        p.drawRect(QRectF(self.tree_x - th * 0.03, self.tree_base - th * 0.08, th * 0.06, th * 0.08))
        for i in range(4):
            yb = self.tree_base - th * 0.06 - i * th * 0.20
            yt = yb - th * 0.36
            hw = th * 0.30 * (1 - i * 0.2)
            p.setBrush(B(30, 112, 74))
            p.drawPolygon(poly((self.tree_x - hw, yb), (self.tree_x + hw, yb), (self.tree_x, yt)))
        top_y = self.tree_base - th * 0.06 - 3 * th * 0.20 - th * 0.36
        p.setBrush(B(255, 220, 90))
        star = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = th * (0.055 if k % 2 == 0 else 0.024)
            star.append((self.tree_x + math.cos(a) * rr, top_y + math.sin(a) * rr))
        p.drawPolygon(poly(*star))

        # провода гирлянд
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(12, 22, 18, 230), max(1.0, W * 0.004)))
        for pts in self.wires:
            p.drawPolyline(poly(*pts))
        p.setPen(Qt.PenStyle.NoPen)

        # передний план: сугробы у стен, холмы, ёлки по краям
        self.hill(p, h * 0.885, h * 0.02, (214, 226, 246), 4)
        p.setBrush(B(240, 246, 255))
        xx = L - W * 0.1
        while xx < R + W * 0.1:
            p.drawEllipse(QPointF(xx, base + h * 0.004), W * 0.07, W * 0.026)
            xx += W * 0.08
        self.hill(p, h * 0.915, h * 0.02, (236, 243, 255), 5)
        for fx in (0.03, 0.085, 0.14, 0.95, 0.90):
            self.pine(p, fx * w, h * 0.93, h * rnd.uniform(0.30, 0.42), (8, 24, 40))
        p.end()
        return pm

    # ---------- анимация ----------
    def window_level(self, i):
        t = self.t + self.win_phase[i] * 3.0
        return 0.88 + 0.07 * math.sin(t * 2.3) + 0.05 * math.sin(t * 6.1)

    def step(self, dt, wind):
        S, W, rnd = self.S, self.W, self.rnd
        self.t += dt
        # дым из трубы
        self.smoke_t += dt
        chx, chy, chw = self.chimney
        while self.smoke_t > 0.14:
            self.smoke_t -= 0.14
            self.smoke.append([chx + chw / 2 + rnd.uniform(-chw * 0.2, chw * 0.2), chy - W * 0.03,
                               rnd.uniform(-4, 4) * S, -rnd.uniform(26, 40) * S * self.h / 1080.0,
                               0.0, rnd.uniform(5.0, 7.0), rnd.uniform(0.02, 0.03) * W])
        alive = []
        for sm in self.smoke:
            sm[4] += dt
            if sm[4] >= sm[5]:
                continue
            sm[2] += (wind * 0.35 * S - sm[2]) * 0.6 * dt
            sm[0] += sm[2] * dt
            sm[1] += sm[3] * dt
            alive.append(sm)
        self.smoke = alive
        # падающая звезда
        if self.meteor is None:
            self.meteor_t -= dt
            if self.meteor_t <= 0:
                self.meteor = [rnd.uniform(0.1, 0.6) * self.w, rnd.uniform(0.04, 0.25) * self.h,
                               self.w * 0.55, self.h * 0.22, 0.0]
        else:
            m = self.meteor
            m[0] += m[2] * dt
            m[1] += m[3] * dt
            m[4] += dt
            if m[4] > 0.9:
                self.meteor = None
                self.meteor_t = rnd.uniform(10, 22)

    def paint_dynamic(self, p):
        t, W, S = self.t, self.W, self.S
        p.setPen(Qt.PenStyle.NoPen)

        # свет окон на снегу
        for i, (x, y, ww, wh) in enumerate(self.win):
            lv = self.window_level(i)
            p.setBrush(B(255, 205, 110, int(46 * lv)))
            p.drawPolygon(poly((x, self.base_y), (x + ww, self.base_y),
                               (x + ww * 1.7, self.base_y + W * 0.22),
                               (x - ww * 0.7, self.base_y + W * 0.22)))
        # тёплое стекло
        for i, (x, y, ww, wh) in enumerate(self.win):
            lv = min(1.0, self.window_level(i))
            gr = QLinearGradient(x, y, x, y + wh)
            gr.setColorAt(0.0, QColor(int(255 * lv), int(228 * lv), int(150 * lv)))
            gr.setColorAt(1.0, QColor(int(255 * lv), int(178 * lv), int(86 * lv)))
            p.setBrush(QBrush(gr))
            p.drawRect(QRectF(x, y, ww, wh))
            p.setPen(QPen(QColor(58, 36, 26), max(1.5, ww * 0.06)))
            p.drawLine(QPointF(x + ww / 2, y), QPointF(x + ww / 2, y + wh))
            p.drawLine(QPointF(x, y + wh / 2), QPointF(x + ww, y + wh / 2))
            p.setPen(Qt.PenStyle.NoPen)

        # гирлянды: на доме и на ёлке
        px = self.px
        for i, (x, y) in enumerate(self.bulbs):
            v = 0.5 + 0.5 * math.sin(t * 2.6 + i * 1.9)
            p.drawPixmap(int(x - px / 2), int(y - px / 2), self.sprites[i % 5][int(v * 7.99)])
        for i, (x, y) in enumerate(self.tree_bulbs):
            v = 0.5 + 0.5 * math.sin(t * 3.1 + i * 2.3)
            p.drawPixmap(int(x - px / 2), int(y - px / 2), self.sprites[(i + 2) % 5][int(v * 7.99)])

        # дым
        for x, y, _vx, _vy, age, life, size in self.smoke:
            a = 1.0 - age / life
            r = size * (1.0 + (1.0 - a) * 2.4)
            p.setBrush(B(210, 214, 232, int(120 * a)))
            p.drawEllipse(QPointF(x, y), r, r)

        # мерцающие звёзды
        for x, y, r, a, _tw, ph, sp in self.twinkle:
            aa = a * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * sp + ph)))
            p.setBrush(B(255, 255, 255, int(aa)))
            p.drawEllipse(QPointF(x, y), r, r)

        # падающая звезда
        if self.meteor is not None:
            x, y, vx, vy, age = self.meteor
            k = max(0.0, 1.0 - age / 0.9)
            for j in range(7):
                f = j / 7.0
                p.setPen(QPen(QColor(255, 255, 255, int(220 * k * (1 - f))), max(1.0, 2.4 * S * (1 - f))))
                p.drawLine(QPointF(x - vx * 0.05 * f, y - vy * 0.05 * f),
                           QPointF(x - vx * 0.05 * (f + 0.14), y - vy * 0.05 * (f + 0.14)))
            p.setPen(Qt.PenStyle.NoPen)

    def dirty_rects(self):
        """Прямоугольники, которые меняются от кадра к кадру (чтобы не перерисовывать всё)."""
        W, h = self.W, self.h
        px = self.px
        out = []
        for x, y, ww, wh in self.win:
            out.append(QRect(int(x - ww * 0.8), int(y - 4), int(ww * 2.6), int(self.base_y - y + W * 0.24)))
        out.append(QRect(int(self.lx - px), int(self.apex_y - px),
                         int(self.rx - self.lx + 2 * px), int(self.ey + W * 0.09 - self.apex_y + 2 * px)))
        th = self.tree_h
        out.append(QRect(int(self.tree_x - th * 0.36), int(self.tree_base - th - px),
                         int(th * 0.72), int(th + 2 * px)))
        chx, chy, chw = self.chimney
        out.append(QRect(int(chx - W * 0.25), int(max(0, chy - h * 0.42)), int(W * 0.9), int(h * 0.42)))
        for x, y, r, *_rest in self.twinkle:
            out.append(QRect(int(x - 4), int(y - 4), 8, 8))
        if self.meteor is not None:
            x, y = self.meteor[0], self.meteor[1]
            out.append(QRect(int(x - self.w * 0.06), int(y - self.h * 0.03),
                             int(self.w * 0.08), int(self.h * 0.05)))
        return out


class WallpaperWindow(QWidget):
    """Окно с живыми обоями на одном мониторе."""

    def __init__(self, w, h, S):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setGeometry(0, 0, int(w), int(h))
        self.scene = WallpaperScene(w, h, S)
        self.cache = self.scene.render_static()
        self.screen_rect = (0, 0, int(w), int(h))

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setClipRegion(ev.region())
        p.drawPixmap(0, 0, self.cache)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.scene.paint_dynamic(p)
        p.end()


class LiveWallpaper:
    """Запускает живые обои на всех мониторах и двигает анимацию."""

    def __init__(self, overlay):
        self.ov = overlay
        self.windows = []
        self.timer = None
        self.last = 0.0

    def start(self):
        """True - обои встроены в рабочий стол и работают."""
        try:
            desk = find_desktop()
            if desk is None:
                return False
            for scr in QGuiApplication.screens():
                g = scr.geometry()
                win = WallpaperWindow(g.width(), g.height(), self.ov.S)
                win.screen_rect = (g.x(), g.y(), g.width(), g.height())
                hwnd = int(win.winId())                 # системное окно создано, но не показано
                win._desktop_hwnd = hwnd                # сохраняем HWND до завершения Qt-объекта
                self.windows.append(win)
                if not attach_to_desktop(hwnd, desk):
                    self.stop()
                    return False
                win.show()
                place_on_desktop(hwnd, desk, g.x(), g.y(), g.width(), g.height())
            if not self.windows:
                return False
        except Exception:
            self.stop()
            return False
        self.last = time.perf_counter()
        self.timer = QTimer()
        self.timer.setTimerType(Qt.TimerType.CoarseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(int(1000 / WALLPAPER_FPS))
        return True

    @staticmethod
    def covered(rects, x, y, w, h):
        """Монитор целиком закрыт окнами (например, развёрнутым)? Тогда обои не анимируем."""
        for l, t, r, b in rects:
            if l <= x + w * 0.04 and t <= y + h * 0.04 and r >= x + w * 0.96 and b >= y + h * 0.96:
                return True
        return False

    def tick(self):
        if self.ov.paused:
            return
        now = time.perf_counter()
        dt = min(now - self.last, 0.1)
        self.last = now
        wind = getattr(self.ov, "wind_now", 0.0)
        for win in self.windows:
            x, y, w, h = win.screen_rect
            if self.covered(self.ov.cover_rects, x, y, w, h):
                continue
            win.scene.step(dt, wind)
            for r in win.scene.dirty_rects():
                win.update(r)

    def stop(self):
        """Полностью удаляем нативные окна обоев из рабочего стола Windows."""
        if self.timer is not None:
            self.timer.stop()
            self.timer.deleteLater()
            self.timer = None

        windows, self.windows = self.windows, []
        for win in windows:
            try:
                win.hide()

                # Окно вручную переподчинено WorkerW/Progman через SetParent.
                # Поэтому дополнительно уничтожаем сохранённый HWND средствами WinAPI,
                # а не полагаемся только на обёртку QWidget.
                hwnd = getattr(win, "_desktop_hwnd", None)
                if hwnd and user32.IsWindow(hwnd):
                    if not user32.DestroyWindow(hwnd):
                        error = ctypes.get_last_error()
                        # Если WinAPI не смог уничтожить окно, пробуем штатный путь Qt.
                        win.destroy(True, True)
                        if user32.IsWindow(hwnd):
                            raise ctypes.WinError(error)

                # Освобождаем Qt-объект. После DestroyWindow HWND уже не существует.
                win.deleteLater()
            except Exception:
                # Ошибка одного монитора не должна мешать очистке остальных.
                try:
                    hwnd = getattr(win, "_desktop_hwnd", None)
                    if hwnd and user32.IsWindow(hwnd):
                        user32.DestroyWindow(hwnd)
                    win.deleteLater()
                except Exception:
                    pass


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
        self.grains = None          # зёрна снега на кромке (QPolygonF)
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
    __slots__ = ("x", "y", "vx", "vy", "idx", "bounces", "amt")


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
        self.crumb_r = [0.9 * S, 1.2 * S, 1.5 * S, 2.0 * S, 2.8 * S, 3.8 * S]   # мелкие крошки ... комья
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
        self.pile_pen = QPen(QColor(170, 195, 226, 130), 1.0)
        self.grain_pen = QPen(QColor(255, 255, 255, 235), max(1.4, 1.7 * S),
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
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
        sl = cfg.get("sweep_level")
        self.sweep_level = sl if sl in SWEEP_POWER else SWEEP_LEVEL
        self.sweep_arm = 0.0
        self.ivx = self.ivy = self.pivx = self.pivy = 0.0    # мгновенная скорость курсора
        self.wallpaper_on = bool(cfg.get("wallpaper_on", WALLPAPER))
        self.wallpaper = None
        self.wind_now = 0.0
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
        if self.wallpaper_on:
            self.set_wallpaper(True, persist=False)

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

    def crumb_class(self, amt):
        """Размер (класс) крошки по количеству снега в ней."""
        a = amt / self.S
        if a < 0.5:
            return 0
        if a < 0.8:
            return 1
        if a < 1.3:
            return 2
        if a < 3.0:
            return 3
        if a < 8.0:
            return 4
        return 5

    def spawn_crumb(self, x, y, vx, vy, idx=None, amt=None, bounces=0):
        """Крошка или ком снега. amt - сколько снега (высоты сугроба) в нём; при падении
        в сугроб эта масса добавляется - так снег не берётся из ниоткуда и не пропадает."""
        if len(self.crumbs) >= MAX_CRUMBS:
            return False
        c = Crumb()
        if amt is None:
            c.idx = random.randrange(3) if idx is None else idx
            c.amt = self.crumb_amt[min(c.idx, 2)]
        else:
            c.amt = amt
            c.idx = self.crumb_class(amt)
        c.x, c.y, c.vx, c.vy, c.bounces = x, y, vx, vy, bounces
        self.crumbs.append(c)
        return True

    def spill(self, pile, left_side, height):
        """Зерно докатилось до края окна и упало вниз крошкой."""
        S = self.S
        x = pile.left - 1 if left_side else pile.left + pile.width + 1
        y = pile.top - height
        vx = (-1 if left_side else 1) * random.uniform(8, 45) * S
        self.spawn_crumb(x, y, vx, random.uniform(-25, 5) * S, random.randrange(2))

    def collapse(self, pile):
        """Окно закрыли или свернули: его сугроб рассыпается на комья и падает вниз.
        Весь снег сохраняется: чем больше его лежало на окне, тем больше и падает."""
        S = self.S
        h = pile.h
        total = sum(h)
        if total < 0.8 * S:
            return
        room = MAX_CRUMBS - len(self.crumbs) - 20
        n = min(int(total / (1.2 * S)), 200, room)
        if n < 1:
            return
        n = max(n, min(6, room))
        amt = total / n
        cols = random.choices(range(pile.n), weights=[v + 1e-6 for v in h], k=n)
        for c in cols:
            x = pile.left + c * self.column + random.uniform(0, self.column)
            y = pile.top - h[c] * random.random()
            self.spawn_crumb(x, y, random.gauss(0, 45) * S, random.uniform(-40, 10) * S, None, amt)
        pile.h = [0.0] * pile.n
        pile.dirty = True

    def shed_from_motion(self, pile, l, t, now):
        """Окно двигают - снег с него осыпается. Чем быстрее движение и чем больше на окне
        снега, тем больше его слетает (доля снега, а не фиксированное число крошек)."""
        S = self.S
        pl, pt, pn = pile.prev
        dt = now - pn
        if dt < 0.012:
            return
        pile.prev = (l, t, now)
        vx, vy = (l - pl) / dt, (t - pt) / dt
        pile.vel = (vx, vy)
        speed = math.hypot(vx, vy)
        thr = SHED_SPEED * S
        if speed <= thr:
            return
        rate = min(1.0, (speed - thr) / (800 * S)) * 3.0         # доля снега в секунду
        frac = 1.0 - math.exp(-rate * dt)
        h = pile.h
        total = 0.0
        for c in range(pile.n):
            hv = h[c]
            if hv > 0.2 * S:
                take = hv * frac
                h[c] = hv - take
                total += take
        if total <= 0.0:
            return
        pile.dirty = True
        room = MAX_CRUMBS - len(self.crumbs)
        n = min(16, max(1, int(total / (1.4 * S))), room)
        if n < 1:
            return
        amt = total / n
        cols = random.choices(range(pile.n), weights=[v + 1e-6 for v in h], k=n)
        for c in cols:
            x = l + c * self.column + random.uniform(0, self.column)
            self.spawn_crumb(x, t - h[c] - 1,
                             vx * 0.5 + random.gauss(0, 55) * S,
                             vy * 0.5 - random.uniform(0, 90) * S, None, amt)

    def erode_piles(self, dt, wind):
        """Ветер сдувает рыхлый снег с верхушек сугробов небольшими комками: сугроб не
        "приклеен" к окну, а живёт. Чем сильнее ветер и выше сугроб - тем больше сдувает."""
        if ERODE_RATE <= 0:
            return
        S = self.S
        factor = 0.25 + min(4.0, abs(wind) / 30.0)
        col = self.column
        for s in self.surfaces:
            if s.key == FLOOR_KEY:
                continue
            pile = s.pile
            h = pile.h
            c = max((random.randrange(pile.n) for _ in range(3)), key=lambda i: h[i])
            peak = h[c]
            if peak < 2 * S:
                continue
            p = dt * ERODE_RATE * factor * (peak / pile.max_h) * ((s.right - s.left) / 600.0)
            if random.random() >= p:
                continue
            amt = min(peak - 0.5 * S, random.uniform(0.6, 1.8) * S)
            if amt <= 0:
                continue
            h[c] -= amt
            pile.dirty = True
            self.spawn_crumb(s.left + c * col + random.uniform(0, col), s.top - h[c],
                             wind * S * random.uniform(0.6, 1.3) + random.gauss(0, 30) * S,
                             -random.uniform(20, 90) * S, None, amt)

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
                if (r - l < 160 or b - t < 80 or user32.IsZoomed(hwnd)
                        or fills_work_area(hwnd, l, t, r, b)):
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
            # панель задач лежит выше окон, но снег на ней - часть рабочего стола:
            # его закрывают все окна, а не только те, что выше панели в Z-порядке
            occ = (rects if isinstance(key, tuple) else rects[:nocc]) if DESKTOP_ONLY else ()
            surf = Surface(key, l, t, r, visible, pile, pile.vel, occ)
            surfaces.append(surf)
            if pile.sig != sig or (pile.dirty and now - pile.built_at > 0.07):
                pile.sig = sig
                pile.path = self.build_path(surf)
                pile.dirty = False
                pile.built_at = now

        # "пол" - низ экрана: сюда ложится снег, если под ним нет панели задач
        # (например, она скрыта). Пока панель на месте, этот сугроб закрыт ею и не виден.
        fpile = self.piles.get(FLOOR_KEY)
        if fpile is None:
            fpile = Pile(self, self.vw, self.max_drift_taskbar)
            fpile.prev = (self.vx, self.vy + self.vh, now)
            self.piles[FLOOR_KEY] = fpile
        else:
            fpile.resize(self.vw)
        fpile.left, fpile.top = self.vx, self.vy + self.vh
        fpile.missing = 0
        fsurf = Surface(FLOOR_KEY, self.vx, self.vy + self.vh, self.vx + self.vw,
                        [(self.vx, self.vx + self.vw)], fpile, (0.0, 0.0),
                        tuple(self.cover_rects) if DESKTOP_ONLY else ())
        surfaces.append(fsurf)
        if fpile.sig != ("floor", self.vw) or (fpile.dirty and now - fpile.built_at > 0.07):
            fpile.sig = ("floor", self.vw)
            fpile.path = self.build_path(fsurf)
            fpile.dirty = False
            fpile.built_at = now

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
        grains = []
        S_ = self.S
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
                if hv > 0.6:                                   # неровная, рассыпчатая кромка
                    hv = max(0.0, hv + (col_noise(c) - 0.5) * 1.3 * S_ * min(1.0, hv / (4 * S_)))
                x = min(max(s.left + c * col + col / 2, x0), x1) - s.left
                pts.append((x, -hv))
                if hv > 1.5 * S_ and col_noise(c, 1) > 0.5:
                    grains.append(QPointF(x, -hv - (0.4 + col_noise(c, 2) * 1.8) * S_))
            path.moveTo(pts[0][0], 1.5)
            for x, y in pts:
                path.lineTo(x, y)
            path.lineTo(pts[-1][0], 1.5)
            path.closeSubpath()
        s.pile.grains = QPolygonF(grains) if grains else None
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
            elif name == "wallpaper":
                self.set_wallpaper(not self.wallpaper_on)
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
        if abs(ivx) + abs(ivy) > 9000 * S:       # курсор "телепортировался" (лаг, удалённый стол)
            ivx = ivy = 0.0
        self.pivx, self.pivy = self.ivx, self.ivy
        self.ivx, self.ivy = ivx, ivy
        self.cvx = self.cvx * 0.6 + ivx * 0.4
        self.cvy = self.cvy * 0.6 + ivy * 0.4
        self.cur = (cx, cy)
        pressed = self.key_down(0x01)           # левая кнопка мыши

        if not self.interactive:
            self.sweep_arm = 0.0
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
            else:
                self.sweep_arm = 0.0
            self.set_capture(target is not None or self.held is not None)
        else:
            self.sweep_arm = 0.0
            if pressed:
                self.drag(self.held, cx, cy, dt)
            else:
                self.release()
            self.set_capture(self.held is not None)
            self.setCursor(Qt.CursorShape.ClosedHandCursor if self.held is not None
                           else Qt.CursorShape.OpenHandCursor)
        self.prev_pressed = pressed

    def build_zones(self, key):
        """Участки поверхности key, где стоят шары и снеговики: снег под ними курсор не трогает,
        чтобы они не проваливались и можно было спокойно лепить."""
        pad = 10 * self.S
        zones = []
        for b in self.balls:
            if b.r > 0 and not b.held and b.key == key:
                zones.append((b.x - b.r - pad, b.x + b.r + pad))
        for t in self.towers:
            if t.key == key and not t.falling:
                rm = max(t.radii)
                zones.append((t.x - rm - pad, t.x + rm + pad))
        return zones

    def sweep(self, cx, cy, dt):
        """Варежка: взмах курсора над сугробом сметает снег позади курсора ("шлейф").

        Чем быстрее движение вдоль сугроба, тем больше снега уносит. Чтобы это не мешало лепить:
          * медленное движение (прицеливание) снег не трогает;
          * считается мгновенная скорость ВДОЛЬ сугроба: остановились - смахивание сразу
            прекращается, а резкий вертикальный подлёт почти не в счёт;
          * сметается только снег ПОЗАДИ курсора, а в радиусе SWEEP_GUARD вокруг него и
            впереди снег не трогается: рывок к нужной точке и остановка оставляют снег для лепки;
          * снег под шарами и снеговиками (и рядом с ними) не смахивается;
          * при зажатой кнопке и пока шар в руке смахивания нет.
        """
        S = self.S
        power = SWEEP_POWER.get(self.sweep_level, 1.0)
        if power <= 0:
            self.sweep_arm = 0.0
            return
        R = SWEEP_RADIUS * S
        guard = SWEEP_GUARD * S
        col = self.column
        ax = 0.5 * (self.ivx + self.pivx)
        ay = 0.5 * (self.ivy + self.pivy)
        hs = math.hypot(ax, 0.35 * ay) / S                  # скорость вдоль сугроба, "ед." в сек
        direction = 1.0 if ax >= 0 else -1.0

        work = []                                            # (поверхность, [(столбик, расстояние позади)])
        if hs >= SWEEP_SPEED:
            for s in self.surfaces:
                if cx < s.left - R or cx > s.right + R:
                    continue
                if self.covered(cx, cy, s.occ):
                    continue
                pile = s.pile
                h = pile.h
                zones = self.build_zones(s.key)
                c0 = max(0, int((cx - R - s.left) // col))
                c1 = min(pile.n, int((cx + R - s.left) // col) + 1)
                cols = []
                for c in range(c0, c1):
                    if h[c] <= 0.5 * S:
                        continue
                    if cy + R < s.top - h[c] or cy - R > s.top + 6 * S:
                        continue
                    x = s.left + c * col + col / 2
                    behind = (cx - x) * direction            # > 0: столбик остался позади курсора
                    if behind < guard or behind > R:
                        continue
                    if any(a <= x <= b for a, b in zones):
                        continue
                    cols.append((c, behind))
                if cols:
                    work.append((s, cols))

        if not work:
            self.sweep_arm = 0.0
            return
        self.sweep_arm += abs(self.ivx) * dt / S             # путь, пройденный над снегом
        if self.sweep_arm < SWEEP_ARM_DIST:
            return

        # доля снега, уносимая за кадр: от ~3% на малой скорости до 80% при резком взмахе
        f0 = max(0.03, min(0.8, (hs - 80.0) / 1200.0)) * power
        f = 1.0 - (1.0 - min(0.95, f0)) ** (dt * 40.0)
        budget = 45                                          # лимит брызг за кадр
        for s, cols in work:
            pile = s.pile
            h = pile.h
            for c, behind in cols:
                x = s.left + c * col + col / 2
                fall = 1.0 - (behind - guard) / max(1.0, R - guard)   # ближе к курсору - сильнее
                take = h[c] * min(0.95, f * (0.35 + 0.65 * fall))
                if take <= 0.0:
                    continue
                h[c] -= take
                want = take / (2.5 * S)
                n = min(2, int(want) + (1 if random.random() < want % 1 else 0))
                for _ in range(n):
                    if budget <= 0:
                        break
                    budget -= 1
                    self.spawn_crumb(x + random.uniform(-col / 2, col / 2),
                                     s.top - h[c] - random.uniform(0, take),
                                     self.cvx * 0.55 + random.gauss(0, 70) * S,
                                     self.cvy * 0.3 - random.uniform(60, 200) * S)
            pile.dirty = True

    def tray_hidden(self, s):
        """Панель задач целиком закрыта окнами (например, развёрнутым на весь экран)?"""
        y = s.top - 20 * self.S
        for l, t, r, b in s.occ:
            if l <= s.left and r >= s.right and t <= y and b >= s.top:
                return True
        return False

    def smash_ball(self, b, push):
        S = self.S
        n = max(2, min(40, int(math.pi * b.r * b.r / self.crumb_area)))
        for _ in range(n):
            a = random.uniform(0, math.tau)
            d = random.uniform(0, b.r)
            self.spawn_crumb(b.x + math.cos(a) * d, b.y + math.sin(a) * d,
                             push + random.gauss(0, 110) * S, random.uniform(-260, -40) * S)
        b.r = 0.0

    def plow_smash(self, pl, s, f0, f1):
        """Отвал врезается в снеговиков и шары, стоящие на панели, и разносит их в снежную пыль."""
        lo, hi = min(f0, f1), max(f0, f1)
        push = pl.dir * pl.speed * 0.8
        hit = [t for t in self.towers
               if t.key == pl.key and not t.falling
               and lo <= t.x + t.radii[0] and hi >= t.x - t.radii[0]]
        for t in hit:
            self.shatter(t, push)
            self.towers.remove(t)
        for b in self.balls:
            if (b.r > 0 and not b.held and b.key == pl.key
                    and lo <= b.x + b.r and hi >= b.x - b.r):
                self.smash_ball(b, push)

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
        # шар отпустили в толще снега или на самой поверхности - ставим его сверху,
        # иначе он провалился бы сквозь окно или панель задач
        best = None
        for s in self.surfaces:
            if b.x < s.left or b.x >= s.right or not s.is_visible_at(b.x):
                continue
            gy = self.ground_y(s, b.x, b.r)
            if b.y + b.r > gy and b.y <= s.top + 6 * S and (best is None or gy < best[1]):
                best = (s, gy)
        if best is not None:
            b.y = best[1] - b.r
            b.key = best[0].key
            b.vy = 0.0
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

    def shatter(self, t, push=0.0):
        S = self.S
        total = sum(math.pi * r * r for r in t.radii)
        n = min(90, int(total / self.crumb_area))
        for cx, cy, r in t.circles():
            for _ in range(max(1, n * int(r) // max(1, int(sum(t.radii))))):
                a = random.uniform(0, math.tau)
                d = random.uniform(0, r)
                self.spawn_crumb(cx + math.cos(a) * d, cy + math.sin(a) * d,
                                 random.gauss(0, 120) * S + push, random.uniform(-200, 0) * S)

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
                    garland_palette=self.garland_palette, sweep_level=self.sweep_level,
                    wallpaper_on=self.wallpaper_on)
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

    def set_wallpaper(self, on, persist=True):
        """Включить или выключить живые обои. Родные обои при этом не трогаются."""
        on = bool(on)
        if on and self.wallpaper is None:
            wp = LiveWallpaper(self)
            if wp.start():
                self.wallpaper = wp
            else:
                wp.stop()
                on = False
                self.tray.showMessage("Новогодний снег",
                                      "Не удалось встроить живые обои в рабочий стол "
                                      "на этой версии Windows.")
        elif not on and self.wallpaper is not None:
            self.wallpaper.stop()
            self.wallpaper = None
        self.wallpaper_on = on
        if persist:
            self.after_change()
        else:
            self.sync_menu()

    def set_sweep_level(self, level):
        self.sweep_level = level
        self.sweep_arm = 0.0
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
        if self.wallpaper is not None:
            self.wallpaper.stop()
            self.wallpaper = None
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

        self.add_action(m, "Живые обои", "wallpaper",
                        lambda checked=False: self.set_wallpaper(checked), True)
        m.addSeparator()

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
        sub = m.addMenu("Чувствительность смахивания")
        grp = QActionGroup(self)
        self.groups.append(grp)
        for k, name in SWEEP_LEVEL_NAMES.items():
            self.add_action(sub, name, "sweep:" + k,
                            lambda checked=False, kk=k: self.set_sweep_level(kk), True, grp)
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

        put("wallpaper", self.wallpaper_on)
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
        for k in SWEEP_POWER:
            put("sweep:" + k, self.sweep_level == k)
        put("paused", self.paused)

    # ----- снегоуборщик: когда выезжает, как чистит -----
    def call_plows(self):
        if not self.plow_enabled:
            self.set_plow_enabled(True)
        busy = {pl.key for pl in self.plows}
        for s in self.surfaces:
            if is_tray(s.key) and s.key not in busy:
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
                if not is_tray(s.key) or s.key in busy:
                    continue
                if now < self.plow_cool.get(s.key, 0.0):
                    continue
                pile = s.pile
                if (sum(pile.h) / (pile.n * pile.max_h) >= PLOW_TRIGGER
                        and not self.tray_hidden(s)):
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
            self.plow_smash(pl, s, pl.last_front, front)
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
        self.wind_now = wind
        speed_mul, sway_mul = wc["speed"], wc["sway"]

        # курсор как порыв ветра: снежинки рядом с ним летят за движением мыши
        push = False
        if (self.interactive and SWEEP_FLAKES and self.cur is not None
                and SWEEP_POWER.get(self.sweep_level, 1.0) > 0
                and math.hypot(self.cvx, self.cvy) > 90 * S):
            push = True
            pcx, pcy = self.cur
            lim = 1200 * S
            pvx = max(-lim, min(lim, self.cvx * 0.8))
            pvy = max(-lim, min(lim, self.cvy * 0.8))
            pr = 90 * S
            pr2 = pr * pr

        # --- снежинки ---
        flakes = self.flakes
        for i in range(self.active):
            f = flakes[i]
            f.phase += f.freq * dt
            f.angle += f.spin * dt
            x = f.x + (wind + math.sin(f.phase) * SWAY * f.sway * sway_mul) * S * dt
            y = f.y + f.vy * speed_mul * dt
            half = f.half
            if push:
                ddx, ddy = x - pcx, y - pcy
                d2 = ddx * ddx + ddy * ddy
                if d2 < pr2:
                    fall = 1.0 - math.sqrt(d2) / pr
                    x += pvx * fall * dt
                    y += pvy * fall * dt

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
                amt = c.amt
                # снег - не мячик: он не отскакивает, а ложится в сугроб. При сильном ударе
                # от него отлетает лишь немного снежной пыли (она расходуется из его же массы)
                if c.vy > SPLASH_SPEED * S and c.bounces < 2 and amt >= 0.9 * S:
                    for _k in range(min(3, 1 + int(amt / (3 * S)))):
                        sa = self.crumb_amt[0]
                        if amt - sa < 0.2 * S:
                            break
                        amt -= sa
                        self.spawn_crumb(nx, surf_y - 1, random.gauss(0, 45) * S,
                                         -random.uniform(40, 110) * S, 0, sa, 2)
                s.pile.drop(col, amt)
                continue
            elif ny > vy + vh + 40 or nx < vx - 150 or nx > vx + vw + 150:
                continue
            c.x, c.y = nx, ny
            alive.append(c)
        self.crumbs = alive
        self.erode_piles(dt, wind)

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
            if s.pile.grains is not None:                 # отдельные снежинки-зёрна на кромке
                p.setPen(self.grain_pen)
                p.drawPoints(s.pile.grains)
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

            groups = [[] for _ in self.crumb_r]
            for c in self.crumbs:
                groups[c.idx].append(QPointF(c.x, c.y))
            for i in range(len(groups)):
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