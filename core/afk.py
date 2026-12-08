"""Cartel «Estás en modo AFK. ¿Quieres volver a estar activo?»: el cliente saca al personaje a AFK y hay que darle OK."""
from pathlib import Path
from typing import Optional, Tuple

import cv2

RUTA = Path(__file__).resolve().parent.parent / "core_templates" / "afk_texto.png"
OK_DESDE_ARRIBA_IZQ = (120, 42)     # del texto al centro del botón OK (medido en el cartel original)
UMBRAL = 0.8
_plantilla = None


def buscar(frame) -> Optional[Tuple[int, int]]:
    """Centro (x, y) del botón OK del cartel de AFK en el cuadro del juego (800×600), o None si no está."""
    global _plantilla
    if frame is None or frame.ndim != 3:
        return None
    if _plantilla is None:
        _plantilla = cv2.imread(str(RUTA))
        if _plantilla is None:
            return None
    h, w = _plantilla.shape[:2]
    if frame.shape[0] < h or frame.shape[1] < w:
        return None
    r = cv2.matchTemplate(frame, _plantilla, cv2.TM_CCOEFF_NORMED)
    _, mejor, _, (x, y) = cv2.minMaxLoc(r)
    if mejor < UMBRAL:
        return None
    return x + OK_DESDE_ARRIBA_IZQ[0], y + OK_DESDE_ARRIBA_IZQ[1]
