"""Lector del minijuego de pesca (ventana «Pesca», cliente 640x480).

Medido en el video del 08/12 (docs/pesca.md §4): el agua ocupa x≈83–300, y≈63–240. El pez es una silueta
BGR ≈ (120,85,45): azul bajo, verde bajo y casi sin rojo; el agua tiene el azul > 200. La mira del mouse es un aro
rojo (rojo alto), por eso se descarta con el canal R. El círculo grande se ve blanco o rosado.
"""
from typing import Optional, Tuple

import cv2
import numpy as np

AGUA = (88, 68, 286, 214)        # x0, y0, x1, y1 del agua sin la barra, el contador ni el NPC de la derecha
CONTADOR = (148, 0, 198, 25)     # parte del área (relativa al agua) tapada por el cartel «n/3»
AREA_PEZ = (40, 600)             # px de la silueta


def pez(frame: np.ndarray) -> Optional[Tuple[int, int]]:
    """Centro (x, y) del pez en coordenadas del juego, o None si no se ve."""
    if frame is None or frame.ndim != 3:
        return None
    x0, y0, x1, y1 = AGUA
    sub = frame[y0:y1, x0:x1]
    m = ((sub[..., 0] < 150) & (sub[..., 1] < 110) & (sub[..., 2] < 90)).astype(np.uint8)
    cx0, cy0, cx1, cy1 = CONTADOR
    m[cy0:cy1, cx0:cx1] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _l, st, c = cv2.connectedComponentsWithStats(m)
    cand = [(int(st[i, 4]), i) for i in range(1, n) if AREA_PEZ[0] <= st[i, 4] <= AREA_PEZ[1]]
    if not cand:
        return None
    _a, i = max(cand)
    return int(round(c[i][0])) + x0, int(round(c[i][1])) + y0


def circulo_blanco(frame: np.ndarray) -> Optional[bool]:
    """True si el círculo grande se ve blanco (~450 px casi blancos), False si rosado (~20); None si no hay ventana."""
    if frame is None or frame.ndim != 3:
        return None
    x0, y0, x1, y1 = AGUA
    hsv = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    n = int(((hsv[..., 1] < 60) & (hsv[..., 2] > 235)).sum())
    return n > 200
