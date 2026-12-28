"""Minar con dos cuentas a la vez (Mateo, 28/12).

El bot de siempre es la **líder**: busca la Lágrima y anota en el tablero la que está picando. Para la **segunda** abre otro proceso, sin HUD y atado
a la ventana de esa cuenta: espera en «Elegir Servidor», entra a ese canal, va a la misma veta y, cuando se agota, vuelve a esperar. Se prende con
`"segunda_cuenta": {"activa": true}` en config.json; Minar, el 0 y el celular se usan igual que antes y valen para las dos.

El mouse y el foco se reparten con `core/turno.py`."""
import json
import logging
import os
import subprocess
import sys
import threading
import time
from typing import Callable, List, Optional

from core import windows
from core.config import BASE_DIR
from core.tablero import Tablero
from core.turno import Turno

log = logging.getLogger("pareja")
SEGUNDA = "segunda"
CARPETA = os.path.join(BASE_DIR, "control", "pareja")


def soy_la_segunda() -> bool:
    return os.getenv("M2_ROL", "") == SEGUNDA


class Pareja:
    """Lo que cada bot sabe de la otra cuenta."""

    def __init__(self, nombre: str, mia: Callable[[], Optional[int]], otra: int, carpeta: Optional[str] = None) -> None:
        carpeta = carpeta or CARPETA
        self.nombre, self.mia, self.otra = nombre, mia, otra
        self.turno = Turno(carpeta, nombre, al_tomar=self.traer, puede=self.adelante)
        self.tablero = Tablero(carpeta)

    @property
    def segunda(self) -> bool:
        return self.nombre == SEGUNDA

    def adelante(self) -> bool:
        """Una de las dos ventanas está adelante. Si estás en otra cosa, ninguna de las dos toca nada ni te saca la ventana."""
        fg = windows.foreground_hwnd()
        return bool(fg) and fg in (self.mia(), self.otra)

    def traer(self) -> bool:
        h = self.mia()
        if not h:
            return False
        for _ in range(3):
            if windows.foreground_hwnd() == h:
                return True
            windows.bring_to_front(h)
            time.sleep(0.12)                               # el juego tarda un cuadro en tomar el teclado
        return windows.foreground_hwnd() == h


def buscar_segunda(mia: int, titulo: str, tienda: List[int] = (), capturar: Optional[Callable] = None) -> Optional[int]:
    """La ventana de la otra cuenta que mina, o None si no hay una sola candidata segura: en el mismo monitor que la líder, adentro del juego y
    sin tienda publicada. La de la tienda no se toca nunca, y ante la duda no se elige ninguna."""
    from auto_m2 import clientes
    capturar = capturar or clientes._captura
    rect = windows.client_rect(mia)
    if not rect:
        return None
    monitor, buenas = clientes._monitor(rect), []
    for h in clientes.ventanas_del_juego(titulo):
        r = windows.client_rect(h)
        if h == mia or h in tienda or r is None or clientes._monitor(r) != monitor or windows.visible_fraction(h, r) < clientes.TAPADA:
            continue
        if clientes.que_se_ve(capturar(r)).get("titulo") == "En el juego":
            buenas.append(h)
    return buenas[0] if len(buenas) == 1 else None


def recordar(h: int, carpeta: Optional[str] = None) -> None:
    """Cuál es la ventana de la segunda, para reconocerla aunque esté esperando en «Elegir Servidor» cuando se reinicia el bot."""
    os.makedirs(carpeta or CARPETA, exist_ok=True)
    with open(os.path.join(carpeta or CARPETA, "ventana.json"), "w", encoding="utf-8") as f:
        json.dump({"hwnd": h, "pid": windows.window_pid(h)}, f)


def recordada(carpeta: Optional[str] = None) -> Optional[int]:
    """La misma ventana del mismo proceso que la última vez, o None. Windows reusa los números de ventana: por eso se compara el proceso."""
    try:
        with open(os.path.join(carpeta or CARPETA, "ventana.json"), encoding="utf-8") as f:
            d = json.load(f)
        h, pid = int(d["hwnd"]), int(d["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return h if pid and windows.existe(h) and windows.window_pid(h) == pid else None


class Proceso:
    """El bot de la segunda cuenta, visto desde la líder. Si la líder se cierra, se cierra solo (`cerrar_con_el_padre`)."""

    def __init__(self, carpeta: Optional[str] = None, abrir: Callable = subprocess.Popen) -> None:
        self.carpeta = carpeta or os.path.join(BASE_DIR, "control", SEGUNDA)
        self._abrir, self._proc, self._ventanas = abrir, None, None

    def vive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def prender(self, suya: int, lider: int) -> None:
        if self.vive() and self._ventanas != (suya, lider):
            self.cerrar()
        self._orden("prender", "minar")                    # si recién arranca, la lee apenas está listo
        if not self.vive():
            env = dict(os.environ, M2_PERFIL=SEGUNDA, M2_ROL=SEGUNDA, M2_HWND=str(suya), M2_PAREJA=str(lider), M2_PADRE=str(os.getpid()),
                       M2_SIN_HUD="1", PYTHONIOENCODING="utf-8")
            self._proc = self._abrir([sys.executable, "-m", "auto_m2.automatizador"], cwd=BASE_DIR, env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._ventanas = (suya, lider)

    def apagar(self) -> None:
        if self.vive():
            self._orden("apagar")

    def cerrar(self) -> None:
        if self.vive():
            self._proc.terminate()
            try:
                self._proc.wait(5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def _orden(self, cmd: str, arg: Optional[str] = None) -> None:
        os.makedirs(self.carpeta, exist_ok=True)
        ruta = os.path.join(self.carpeta, "orden.json")
        with open(ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"id": f"lider-{time.time():.3f}", "t": time.time(), "cmd": cmd, "arg": arg}, f)
        os.replace(ruta + ".tmp", ruta)


def cerrar_con_el_padre(al_cerrar: Callable[[], None]) -> None:
    """En la segunda: cuando se cierra el bot de la líder, suelta las teclas y se cierra."""
    pid = os.getenv("M2_PADRE", "")
    if os.name != "nt" or not pid.isdigit():
        return
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    h = k.OpenProcess(0x00100000, False, int(pid))         # SYNCHRONIZE

    def esperar() -> None:
        if h:
            k.WaitForSingleObject(h, 0xFFFFFFFF)
        log.warning("Se cerró el bot de la líder: me cierro.")
        try:
            al_cerrar()
        finally:
            os._exit(0)
    threading.Thread(target=esperar, daemon=True, name="padre").start()
