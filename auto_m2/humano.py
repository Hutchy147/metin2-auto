"""Movimientos y tiempos con variación, para no repetir siempre lo mismo.

Sirve para el mouse (curvas en vez de línea recta) y para las esperas. Todo recibe
un `rng` opcional (random.Random) para poder probarlo con semilla fija.
"""
import math
import random
from typing import List, Optional, Tuple

Punto = Tuple[int, int]


def curva(a: Punto, b: Punto, pasos: Optional[int] = None, rng=random) -> List[Punto]:
    """Puntos de `a` a `b` (sin incluir `a`) por una curva suave.

    Bézier cuadrática con el punto de control corrido de costado un poco al azar, y
    velocidad que arranca y frena de a poco. Termina siempre exactamente en `b`.
    """
    (x0, y0), (x1, y1) = a, b
    d = math.hypot(x1 - x0, y1 - y0)
    n = pasos or max(8, min(40, int(d / 12) + rng.randint(0, 6)))
    if d == 0:
        return [b] * n
    off = rng.uniform(-0.2, 0.2) * d
    nx, ny = -(y1 - y0) / d, (x1 - x0) / d
    cx, cy = (x0 + x1) / 2 + nx * off, (y0 + y1) / 2 + ny * off
    pts: List[Punto] = []
    for i in range(1, n + 1):
        t = i / n
        t = t * t * (3 - 2 * t)  # suave al arrancar y al frenar
        x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1
        y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1
        pts.append((round(x), round(y)))
    pts[-1] = b
    return pts


def jitter(p: Punto, radio: int = 3, rng=random) -> Punto:
    """Un punto cerca de `p`: nunca se hace clic dos veces en el mismo píxel."""
    return p[0] + rng.randint(-radio, radio), p[1] + rng.randint(-radio, radio)


def espera(desde: float, hasta: float, rng=random) -> float:
    """Segundos de espera al azar entre `desde` y `hasta`."""
    return rng.uniform(desde, hasta)
