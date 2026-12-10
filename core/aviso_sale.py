"""Ventana de evento del juego («SALE / ¡Ir!») que tapa la pantalla y se come los clics: se detecta por
la barra de título y se cierran con la X de la esquina."""
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

RUTA = Path(__file__).resolve().parent.parent / "core_templates" / "cartel_sale.png"
UMBRAL = 0.85
X_DESDE_TITULO = (85, 8)      # la X queda a (+85, +8) px de la esquina de la barra de título (medido en 800×600)
_t: Optional[np.ndarray] = None


def _plantilla() -> Optional[np.ndarray]:
    global _t
    if _t is None and RUTA.exists():
        _t = cv2.imdecode(np.fromfile(str(RUTA), np.uint8), cv2.IMREAD_COLOR)
    return _t


def buscar(frame: np.ndarray) -> Optional[Tuple[int, int]]:
    """Punto de pantalla de la X que cierra el cartel, o None si no hay cartel."""
    t = _plantilla()
    if t is None or frame is None or frame.ndim != 3 or frame.shape[0] < t.shape[0] or frame.shape[1] < t.shape[1]:
        return None
    r = cv2.matchTemplate(frame, t, cv2.TM_CCOEFF_NORMED)
    _mn, mx, _l, loc = cv2.minMaxLoc(r)
    if mx < UMBRAL:
        return None
    return loc[0] + X_DESDE_TITULO[0], loc[1] + X_DESDE_TITULO[1]
