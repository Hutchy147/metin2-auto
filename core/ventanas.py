"""Ventanas del juego que tapan lo que el bot necesita ver. La «Ventana de equipamiento» (se abre con el inventario, tecla I) tapa el
minimapa, donde se leen la posición y las vetas, y el chat (Mateo, 15/12). Se la reconoce por su título."""
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

PLANTILLA = Path(__file__).resolve().parent.parent / "core_templates" / "ventana_equipamiento.png"
ZONA = (560, 0, 800, 200)          # x0, y0, x1, y1 donde cae el título (arriba a la derecha)
UMBRAL = 0.8                       # medido el 15/12: abierta 1,0, cerrada 0,13
_t: Optional[np.ndarray] = None


def equipamiento_abierto(frame) -> bool:
    global _t
    if not isinstance(frame, np.ndarray) or frame.ndim != 3:
        return False
    if _t is None:
        _t = cv2.imdecode(np.fromfile(str(PLANTILLA), np.uint8), cv2.IMREAD_COLOR)
    x0, y0, x1, y1 = ZONA
    sub = frame[y0:y1, x0:x1]
    if _t is None or sub.shape[0] < _t.shape[0] or sub.shape[1] < _t.shape[1]:
        return False
    return float(cv2.matchTemplate(sub, _t, cv2.TM_CCOEFF_NORMED).max()) >= UMBRAL
