"""Cartel del juego («SALE / ¡Ir!») que sale solo, abajo a la izquierda, justo encima del chat: mientras está no se leen ni los
resultados ni el «Nada para extraer aquí». El 28/12 (12:56) les salió a las dos cuentas y siguieron picando una veta que ya no estaba.
Se reconoce por la barra de título y se cierra con su cruz."""
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

RUTA = Path(__file__).resolve().parent.parent / "core_templates" / "cartel_sale.png"
UMBRAL = 0.85                 # medido el 28/12 en 65 capturas: con el cartel 1,00; sin él, hasta 0,51
CRUZ = (85, 8)                # de la esquina de la barra de título al centro de la cruz
_t: Optional[np.ndarray] = None


def cruz(frame) -> Optional[Tuple[int, int]]:
    """Centro de la cruz (coordenadas del cuadro), o None si no hay cartel."""
    global _t
    if _t is None:
        _t = cv2.imdecode(np.fromfile(str(RUTA), np.uint8), cv2.IMREAD_COLOR)
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[0] < _t.shape[0] or frame.shape[1] < _t.shape[1]:
        return None
    _, mx, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(frame, _t, cv2.TM_CCOEFF_NORMED))
    return (x + CRUZ[0], y + CRUZ[1]) if mx >= UMBRAL else None
