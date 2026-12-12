"""Hacia dónde mira el personaje, leído del cono chico (amarillo) del minimapa.

El minimapa va centrado en el personaje; su marcador es una flechita amarilla que
apunta hacia donde mira (el cono grande y claro es hacia dónde apunta la cámara). El
ángulo sale de la flechita: se toma el punto más lejos de su centro de masa.

Ojo: con el mouse encima de la flecha (como hace falta para leer la posición) el cursor
tapa el marcador. Hay que leer el rumbo con el mouse apartado.
Devuelve radianes en coordenadas de imagen (x a la derecha, y hacia abajo), que es el
mismo marco que usa el mapa; 0 = este, π/2 = sur.
"""
import math
from typing import Optional

import numpy as np

CENTRO = (731, 68)
RADIO = 9
MIN_PIXELES = 4


def leer_rumbo(frame: np.ndarray) -> Optional[float]:
    if frame is None or frame.shape[0] != 600 or frame.shape[1] != 800:
        return None
    cx, cy = CENTRO
    roi = frame[cy - RADIO:cy + RADIO + 1, cx - RADIO:cx + RADIO + 1].astype(int)
    B, G, R = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]
    ys, xs = np.nonzero((R > 190) & (G > 140) & (R - B > 45))
    if len(xs) < MIN_PIXELES:
        return None
    c = np.array([xs.mean(), ys.mean()])
    d = np.hypot(xs - c[0], ys - c[1])
    i = int(d.argmax())
    return math.atan2(ys[i] - c[1], xs[i] - c[0])
