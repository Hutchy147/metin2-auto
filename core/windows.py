"""Ayudas de Win32: DPI, buscar la ventana del juego y en qué monitor está.

Todo se hace con ctypes para no sumar dependencias. Fuera de Windows las
funciones devuelven valores neutros, así los tests corren en cualquier lado.
"""
import ctypes
import os
import sys
from contextlib import contextmanager
from ctypes import wintypes
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

IS_WINDOWS = sys.platform == "win32"

# Ventanas propias: nunca son «el juego» aunque el título diga Metin2.
OWN_TITLES = ("auto m2",)

Rect = Dict[str, int]  # {"left", "top", "width", "height"}, en píxeles físicos


def enable_dpi_awareness() -> None:
    """Que Windows nos dé coordenadas en píxeles reales.

    Sin esto, con el escalado de Windows en 125 % o 150 %, la posición de la
    ventana viene «achicada» y la captura sale corrida o recortada.
    Hay que llamarla antes de crear cualquier ventana de Tk.
    """
    if not IS_WINDOWS:
        return
    try:  # Windows 10 1703+: per-monitor v2
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def list_windows() -> List[Tuple[int, str]]:
    """Ventanas visibles con título, como (hwnd, título). Excluye las propias."""
    if not IS_WINDOWS:
        return []
    user32 = ctypes.windll.user32
    own_pid = os.getpid()
    found: List[Tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own_pid:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if title and not is_own_title(title):
            found.append((hwnd, title))
        return True

    user32.EnumWindows(callback, 0)
    return found


def is_own_title(title: str) -> bool:
    low = title.lower()
    return any(low.startswith(t) for t in OWN_TITLES)


def title_matches(title: str, wanted: str) -> bool:
    """`wanted` vacío nunca matchea: sin título no hay ventana que seguir."""
    return bool(wanted) and wanted.lower() in title.lower() and not is_own_title(title)


# --- la ventana del bot (Mateo, 22/12) --------------------------------------------------------------------------------------------
# Con dos clientes abiertos (tienda y minado), «la ventana METIN2» era la que estuviera más arriba: al cerrarse el del minado, el bot
# siguió con la de la tienda e intentó 10 cambios de canal ahí. Ahora el bot fija la suya al prender un modo y, mientras esté fijada,
# find_window devuelve esa o, si se cerró, ninguna: nunca otra.
_fija: Dict = {"hwnd": None, "pid": 0, "titulo": ""}


def fijar_ventana(hwnd: Optional[int], titulo: str) -> None:
    """La ventana del juego que maneja el bot (None la suelta). Se guarda también el proceso: Windows reusa los números de ventana."""
    _fija.update(hwnd=hwnd or None, pid=window_pid(hwnd) if hwnd else 0, titulo=titulo if hwnd else "")


def ventana_fija() -> Optional[int]:
    return _fija["hwnd"]


def ventana_fija_viva() -> bool:
    """¿Sigue abierta la ventana fijada (la misma ventana del mismo proceso)?"""
    h = _fija["hwnd"]
    return bool(h) and existe(h) and window_pid(h) == _fija["pid"]


def ventana_fija_cerrada() -> bool:
    """Había una ventana fijada y ya no existe: se cerró (o se colgó y la cerraron) el juego del bot."""
    return bool(_fija["hwnd"]) and not ventana_fija_viva()


@contextmanager
def prestar_ventana(hwnd: int, titulo: str) -> Iterator[None]:
    """Por un rato el bot trabaja en otra ventana del juego (el celular pidió el inventario de la tienda, Mateo 22/12): mientras
    dura, find_window da esa; al salir vuelve exactamente la que tenía, o ninguna."""
    antes = dict(_fija)
    fijar_ventana(hwnd, titulo)
    try:
        yield
    finally:
        _fija.update(antes)


def existe(hwnd: int) -> bool:
    return bool(IS_WINDOWS and hwnd and ctypes.windll.user32.IsWindow(hwnd))


def find_window(wanted: str, indice: Optional[int] = None) -> Optional[int]:
    """La ventana cuyo título contiene `wanted`. Con varios clientes abiertos, `indice` (o M2_VENTANA_N) elige entre
    las coincidencias ordenadas de izquierda a derecha: 0 = la de más a la izquierda. Si el bot fijó su ventana del juego
    (`fijar_ventana`), es esa, o None si se cerró."""
    if _fija["hwnd"] and wanted and wanted.strip().lower() == _fija["titulo"].strip().lower():
        return _fija["hwnd"] if ventana_fija_viva() else None
    if indice is None:
        n = os.getenv("M2_VENTANA_N", "").strip()
        indice = int(n) if n.isdigit() else None
    coincidencias = [h for h, t in list_windows() if title_matches(t, wanted)]
    if indice is not None:      # varias ventanas: solo cuentan las del juego de verdad (no el Explorador «metin2-auto», minimizado)
        coincidencias = [h for h in coincidencias if not is_minimized(h) and (client_rect(h) or {}).get("width", 0) >= 600]
    # Con una o varias cuentas: el título del juego es exactamente «METIN2»; el Explorador «metin2-auto» no.
    # (Antes solo se filtraba con M2_VENTANA_N: pesca y autocaza, de una cuenta, capturaban el Explorador.)
    exactas = [h for h in coincidencias if window_title(h).strip().lower() == wanted.strip().lower()]
    coincidencias = exactas or coincidencias
    if indice is None:
        return coincidencias[0] if coincidencias else None
    def izquierda(h):
        r = client_rect(h)
        return r["left"] if r else 0
    coincidencias.sort(key=izquierda)
    return coincidencias[indice] if 0 <= indice < len(coincidencias) else None


def window_title(hwnd: int) -> str:
    if not IS_WINDOWS or not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


def foreground_hwnd() -> int:
    return int(ctypes.windll.user32.GetForegroundWindow()) if IS_WINDOWS else 0


def bring_to_front(hwnd: int) -> bool:
    """Trae esa ventana al frente (con el truco del Alt: Windows no deja robar el foco sin una tecla reciente)."""
    if not IS_WINDOWS or not hwnd:
        return False
    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)  # SW_RESTORE
    if u.GetForegroundWindow() == hwnd:
        return True
    u.keybd_event(0x12, 0, 0, 0)       # Alt abajo/arriba: habilita SetForegroundWindow
    u.keybd_event(0x12, 0, 2, 0)
    u.SetForegroundWindow(hwnd)
    return u.GetForegroundWindow() == hwnd


def mover(hwnd: int, x: int, y: int) -> bool:
    """Lleva la ventana a (x, y) sin cambiarle el tamaño (la esquina de arriba a la izquierda, en píxeles de Windows)."""
    if not IS_WINDOWS or not hwnd:
        return False
    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)  # SW_RESTORE
    return bool(u.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, 0x0001 | 0x0004 | 0x0010))   # sin tamaño, sin orden, sin foco


def foreground_title() -> str:
    if not IS_WINDOWS:
        return ""
    return window_title(ctypes.windll.user32.GetForegroundWindow())


def client_rect(hwnd: int) -> Optional[Rect]:
    """Área de juego de la ventana (sin bordes ni barra de título), en
    coordenadas de pantalla. None si está minimizada o no existe."""
    if not IS_WINDOWS:
        return None
    user32 = ctypes.windll.user32
    if not user32.IsWindow(hwnd) or user32.IsIconic(hwnd):
        return None
    rc = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rc)):
        return None
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    width, height = rc.right - rc.left, rc.bottom - rc.top
    if width <= 0 or height <= 0:
        return None
    return {"left": origin.x, "top": origin.y, "width": width, "height": height}


def monitor_of(rect: Rect, monitors: Sequence[Rect]) -> Optional[int]:
    """Índice (1..n, como en mss) del monitor que contiene el centro de `rect`.

    `monitors` es `sct.monitors`: el 0 es el escritorio entero y se saltea.
    """
    cx = rect["left"] + rect["width"] // 2
    cy = rect["top"] + rect["height"] // 2
    for i, m in enumerate(monitors):
        if i == 0:
            continue
        if m["left"] <= cx < m["left"] + m["width"] and m["top"] <= cy < m["top"] + m["height"]:
            return i
    return None


def clip_to(rect: Rect, area: Rect) -> Optional[Rect]:
    """Recorta `rect` al área (si la ventana sale parcialmente del escritorio)."""
    left = max(rect["left"], area["left"])
    top = max(rect["top"], area["top"])
    right = min(rect["left"] + rect["width"], area["left"] + area["width"])
    bottom = min(rect["top"] + rect["height"], area["top"] + area["height"])
    if right <= left or bottom <= top:
        return None
    return {"left": left, "top": top, "width": right - left, "height": bottom - top}


def visible_fraction(hwnd: int, rect: Rect, grid: int = 3) -> float:
    """Qué parte del área se ve de verdad (0 a 1), mirando una grilla de puntos.

    En cada punto pregunta qué ventana está arriba de todo. Las ventanas
    propias (los HUD «Auto M2») no cuentan como tapar: son chicas y van encima.
    """
    if not IS_WINDOWS:
        return 1.0
    user32 = ctypes.windll.user32
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.restype = wintypes.HWND
    seen = total = 0
    for i in range(grid):
        for j in range(grid):
            x = rect["left"] + rect["width"] * (2 * j + 1) // (2 * grid)
            y = rect["top"] + rect["height"] * (2 * i + 1) // (2 * grid)
            top = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)  # GA_ROOT
            total += 1
            if top == hwnd or is_own_title(window_title(top)):
                seen += 1
    return seen / total if total else 1.0


def window_pid(hwnd: int) -> int:
    if not IS_WINDOWS or not hwnd:
        return 0
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def is_elevated(pid: Optional[int] = None) -> bool:
    """Si el proceso corre como administrador (por defecto, este mismo).

    Si no se puede leer el token de otro proceso, es porque tiene más permisos
    que nosotros: se lo cuenta como administrador.
    """
    if not IS_WINDOWS:
        return False
    if pid is None:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    k32, adv = ctypes.windll.kernel32, ctypes.windll.advapi32
    k32.OpenProcess.restype = wintypes.HANDLE
    proc = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not proc:
        return True
    token = wintypes.HANDLE()
    try:
        if not adv.OpenProcessToken(proc, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            return True
        elevation, size = wintypes.DWORD(), wintypes.DWORD()
        adv.GetTokenInformation(token, 20, ctypes.byref(elevation), 4, ctypes.byref(size))  # TokenElevation
        return bool(elevation.value)
    finally:
        if token:
            k32.CloseHandle(token)
        k32.CloseHandle(proc)


def needs_admin_for(wanted: str) -> bool:
    """El juego corre como administrador y nosotros no: Windows (UIPI) no deja
    leer ni mandar teclas a esa ventana."""
    hwnd = find_window(wanted) if wanted else None
    return bool(hwnd) and not is_elevated() and is_elevated(window_pid(hwnd))


def relaunch_as_admin(module: str, cwd: str) -> bool:
    """Vuelve a abrir `python -m module` como administrador (pide permiso a
    Windows). True si se lanzó; False si el usuario dijo que no."""
    if not IS_WINDOWS:
        return False
    shell32 = ctypes.windll.shell32
    shell32.ShellExecuteW.restype = ctypes.c_ssize_t
    rc = shell32.ShellExecuteW(ctypes.windll.user32.GetForegroundWindow(), "runas", sys.executable,
                               f"-m {module}", cwd, 1)
    if rc <= 32:
        import logging
        logging.getLogger(__name__).warning(
            "ShellExecute runas devolvió %s (5 = no diste permiso; 2/3 = no encontró Python: %s)", rc, sys.executable)
    return rc > 32


# -- teclas por mensaje (modo segundo plano) -----------------------------------

_VK = {"space": 0x20, "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "enter": 0x0D, "esc": 0x1B, "tab": 0x09}


def _vk(key: str) -> int:
    key = key.lower()
    if key in _VK:
        return _VK[key]
    if len(key) > 1 and key[0] == "f" and key[1:].isdigit():
        return 0x6F + int(key[1:])  # F1 = 0x70
    return ctypes.windll.user32.VkKeyScanW(ord(key)) & 0xFF


def is_minimized(hwnd: int) -> bool:
    return bool(IS_WINDOWS and ctypes.windll.user32.IsIconic(hwnd))


def post_key(hwnd: int, key: str, down: bool) -> None:
    """Manda la tecla SOLO a esa ventana (WM_KEYDOWN/UP); no depende del foco ni toca otras apps."""
    if not IS_WINDOWS or not hwnd:
        return
    user32 = ctypes.windll.user32
    if down and user32.GetForegroundWindow() != hwnd:
        # Muchos juegos ignoran el teclado si creen que estan en segundo plano: les decimos que estan activos.
        user32.PostMessageW(hwnd, 0x1C, 1, 0)  # WM_ACTIVATEAPP
        user32.PostMessageW(hwnd, 0x06, 1, 0)  # WM_ACTIVATE (WA_ACTIVE)
        user32.PostMessageW(hwnd, 0x07, 0, 0)  # WM_SETFOCUS
    vk = _vk(key)
    scan = user32.MapVirtualKeyW(vk, 0)
    lparam = 1 | (scan << 16) if down else 1 | (scan << 16) | (3 << 30)
    user32.PostMessageW(hwnd, 0x100 if down else 0x101, vk, lparam)
