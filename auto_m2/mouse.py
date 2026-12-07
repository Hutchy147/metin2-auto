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
