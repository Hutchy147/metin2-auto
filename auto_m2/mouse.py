"""Mover el mouse del sistema en curva humana (sin hacer clic)."""
import ctypes
import random
import time
from ctypes import wintypes
from typing import Callable

from auto_m2 import humano


def mover(x: int, y: int, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    u = ctypes.windll.user32
    p = wintypes.POINT()
    u.GetCursorPos(ctypes.byref(p))
    for px, py in humano.curva((p.x, p.y), (x, y), rng=rng):
        u.SetCursorPos(px, py)
        dormir(rng.uniform(0.004, 0.012))


def clic(x: int, y: int, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Va al punto en curva humana y hace un clic izquierdo."""
    mover(x, y, rng, dormir)
    dormir(rng.uniform(0.06, 0.15))
    u = ctypes.windll.user32
    u.mouse_event(0x0002, 0, 0, 0, 0)       # botón izquierdo abajo
    dormir(rng.uniform(0.04, 0.09))
    u.mouse_event(0x0004, 0, 0, 0, 0)       # y arriba


def clic_derecho(x: int, y: int, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Va al punto en curva humana y hace un clic derecho (en Metin2 usa o equipa el objeto)."""
    mover(x, y, rng, dormir)
    dormir(rng.uniform(0.08, 0.18))
    u = ctypes.windll.user32
    u.mouse_event(0x0008, 0, 0, 0, 0)       # botón derecho abajo
    dormir(rng.uniform(0.04, 0.09))
    u.mouse_event(0x0010, 0, 0, 0, 0)       # y arriba


def arrastrar(desde, hasta, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Aprieta el botón izquierdo en `desde`, va hasta `hasta` y lo suelta. Lo suelta pase lo que pase."""
    mover(*desde, rng, dormir)
    dormir(rng.uniform(0.2, 0.3))
    u = ctypes.windll.user32
    u.mouse_event(0x0002, 0, 0, 0, 0)
    try:
        dormir(rng.uniform(0.15, 0.25))
        mover(*hasta, rng, dormir)
        dormir(rng.uniform(0.2, 0.3))
    finally:
        u.mouse_event(0x0004, 0, 0, 0, 0)


def doble_clic(x: int, y: int, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Va al punto en curva humana y hace dos clics izquierdos seguidos."""
    mover(x, y, rng, dormir)
    dormir(rng.uniform(0.08, 0.18))
    u = ctypes.windll.user32
    for i in range(2):
        u.mouse_event(0x0002, 0, 0, 0, 0)
        dormir(rng.uniform(0.03, 0.06))
        u.mouse_event(0x0004, 0, 0, 0, 0)
        if i == 0:
            dormir(rng.uniform(0.06, 0.12))  # dentro del intervalo de doble clic de Windows (500 ms)



def clic_rapido(x: int, y: int, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Clic izquierdo lo más corto posible (minijuegos con timer, como la pesca): curva de pocos pasos, sin esperas largas.

    Sigue siendo una curva suave y con tiempos que varían un poco, pero tarda ~40 ms en vez de ~300."""
    u = ctypes.windll.user32
    p = wintypes.POINT()
    u.GetCursorPos(ctypes.byref(p))
    for px, py in humano.curva((p.x, p.y), (x, y), pasos=rng.randint(3, 5), rng=rng):
        u.SetCursorPos(px, py)
        dormir(rng.uniform(0.001, 0.003))
    dormir(rng.uniform(0.004, 0.012))
    u.mouse_event(0x0002, 0, 0, 0, 0)
    dormir(rng.uniform(0.012, 0.03))
    u.mouse_event(0x0004, 0, 0, 0, 0)


def seguir(x: int, y: int) -> None:
    """Pone el cursor en (x, y) de una (sin curva): para perseguir algo que se mueve, una vez por cuadro."""
    ctypes.windll.user32.SetCursorPos(int(x), int(y))


def pulsar(rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Clic izquierdo donde ya está el cursor (después de `seguir`)."""
    u = ctypes.windll.user32
    u.mouse_event(0x0002, 0, 0, 0, 0)
    dormir(rng.uniform(0.012, 0.03))
    u.mouse_event(0x0004, 0, 0, 0, 0)
