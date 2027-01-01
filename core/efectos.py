"""Qué habilidades siguen activas, por su ícono en la fila de arriba a la izquierda. Medido a 800×600 el 31/12.

En 32 capturas el ícono da 1,00 cuando está y 0,56 como mucho cuando no. Hace falta mirar porque la tecla no siempre sale: ese día murió a la 01:41 y
la 2, sin recarga pendiente, no salió en dos de los intentos (el personaje estaba en plena pelea): estuvo casi 4 minutos sin el efecto."""
import os
from typing import Dict, Optional

import cv2
import numpy as np

from core.config import TEMPLATES_DIR

UMBRAL = 0.9
_ICONOS = {t: cv2.imread(os.path.join(TEMPLATES_DIR, "efectos", f"{t}.png")) for t in ("1", "2")}


def activos(frame: np.ndarray) -> Optional[Dict[str, bool]]:
    """Por cada tecla, si su efecto está puesto. None si no es la pantalla del juego."""
    if not isinstance(frame, np.ndarray) or frame.shape != (600, 800, 3):
        return None
    fila = frame[6:36, 4:262]
    return {t: float(cv2.matchTemplate(fila, i, cv2.TM_CCOEFF_NORMED).max()) >= UMBRAL for t, i in _ICONOS.items()}
