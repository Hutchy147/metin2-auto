"""Los «Baúl de copos de nieve» tirados en el piso, por su cartel (texto blanco puro, o verde con el mouse encima). Medido a 800×600 el 28/12."""
import os
from typing import List, Tuple

import cv2
import numpy as np

from core.config import TEMPLATES_DIR
from core.enemigos import CENTRO

UMBRAL = 0.75
CHAT_Y = 495                 # de ahí para abajo está el chat, que también dice «Recibido Baúl de copos de nieve»


def _texto(im: np.ndarray) -> np.ndarray:
    return (im[..., 1] > 200).astype(np.uint8) * 255


_CARTEL = _texto(cv2.imread(os.path.join(TEMPLATES_DIR, "invocacion", "baul_copos.png")))


def en_el_piso(frame: np.ndarray) -> List[Tuple[int, int]]:
    """El medio de cada cartel de baúl, del más cercano al personaje al más lejano."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return []
    r = cv2.matchTemplate(_texto(frame[:CHAT_Y]), _CARTEL, cv2.TM_CCOEFF_NORMED)
    h, w = _CARTEL.shape
    res: List[Tuple[int, int]] = []
    while True:
        _, v, _, (x, y) = cv2.minMaxLoc(r)
        if v < UMBRAL:
            break
        res.append((x + w // 2, y + h // 2))
        r[max(y - 4, 0):y + 5, max(x - 20, 0):x + 21] = 0
    return sorted(res, key=lambda p: (p[0] - CENTRO[0]) ** 2 + (p[1] - CENTRO[1]) ** 2)
