"""Lee la posición (x, y) del personaje desde el minimapa del juego.

Con el mouse quieto sobre la flecha del minimapa, el juego muestra un cartel
`Nombre(x, y)` en azul claro. La fuente es fija (dígitos de 4×7 px, uno cada
5 px), así que se lee comparando cada dígito con plantillas exactas
(`core_templates/posicion_digitos.npz`), sin OCR.

Solo sirve para el cliente a 800×600 (el cartel está en píxeles absolutos).
Devuelve None si el mouse no está sobre la flecha o la lectura no es fiable.
"""
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

ROI = (640, 68, 105, 16)          # x, y, ancho, alto del cartel
XSLOTS = (42, 47, 52)             # inicio de cada dígito de x (relativo al ROI)
YSLOTS = (63, 68, 73)
FILAS = slice(4, 11)
UMBRAL_BRILLO = 135
ERROR_MAX = 6                     # píxeles distintos tolerados en total
_TPL = Path(__file__).resolve().parent.parent / "core_templates" / "posicion_digitos.npz"

_cache = None


def _plantillas():
    global _cache
    if _cache is None:
        z = np.load(_TPL)
        _cache = [(str(e), c.astype(bool)) for e, c in zip(z["etiquetas"], z["celdas"])]
    return _cache


def _mascara(frame: np.ndarray) -> np.ndarray:
    x, y, w, h = ROI
    roi = frame[y:y + h, x:x + w]
    return cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) > UMBRAL_BRILLO


def _digito(celda: np.ndarray) -> Tuple[str, int]:
    if not celda.any():
        return " ", 0
    err, d = min((int((celda != t).sum()), d) for d, t in _plantillas())
    if d == "8" and celda[3, 0]:   # ese píxel es del 6, que a veces sale así (el 12/12 leyó 184 parado en 164); con más ruido, no se sabe
        return ("6", 0) if err == 1 else ("?", err)
    return d, err


def leer_roi(roi: np.ndarray) -> Optional[Tuple[int, int, int]]:
    """roi: recorte BGR del cartel (16×105). Devuelve (x, y, error) o None."""
    m = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) > UMBRAL_BRILLO
    mejor = None
    for dy in (0, -1, 1):          # el cartel baja o sube un píxel si el mouse queda un píxel más arriba o abajo
        filas = slice(FILAS.start + dy, FILAS.stop + dy)
        for dx in (-4, -3, -2, -1, 0, 1, 2, 3, 4):
            def celda(x0):
                x0 += dx
                return m[filas, x0:x0 + 4] if x0 >= 0 else np.zeros((7, 4), bool)
            lx = [_digito(celda(s)) for s in XSLOTS]
            ly = [_digito(celda(s)) for s in YSLOTS]
            err = sum(e for _, e in lx + ly)
            sx = "".join(d for d, _ in lx).strip()
            sy = "".join(d for d, _ in ly).strip()
            if abs(dx) > 2 and (err > 2 or len(sx) + len(sy) != 6):     # tan corrido, solo si los seis dígitos salen casi perfectos
                continue
            if sx.replace("?", "0").isdigit() and sy.replace("?", "0").isdigit() and (mejor is None or err < mejor[2]):
                mejor = (sx, sy, err)
    if mejor is None or "?" in mejor[0] + mejor[1]:        # con un dígito dudoso no hay lectura: sigue valiendo la anterior
        return None
    return int(mejor[0]), int(mejor[1]), mejor[2]


def leer_posicion(frame: np.ndarray) -> Optional[Tuple[int, int]]:
    """(x, y) del personaje o None si no se puede leer con seguridad."""
    if frame is None or frame.shape[0] != 600 or frame.shape[1] != 800:
        return None
    x, y, w, h = ROI
    r = leer_roi(frame[y:y + h, x:x + w])
    if r is None or r[2] > ERROR_MAX:
        return None
    return r[0], r[1]
