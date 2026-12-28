"""Lee cuánto está llena una barra (la de vida) a partir del color.

La barra se marca una vez con `tools/calibrar_vida.py`; queda en config.json como
`hp_bar` = [x, y, ancho, alto], todo en fracciones (0 a 1) del cuadro del juego,
así que sirve aunque cambie el tamaño de la ventana.
"""
from typing import Optional, Sequence

import numpy as np

# Al tomar una poción, el juego pinta en rojo oscuro (R 114) lo que todavía falta curar, a la derecha de la vida que ya hay (R 255).
# Con el umbral flojo de siempre los dos cuentan: muerto y con una poción a medias se leía 83 % (28/12, 02:24).
ROJO_VIDA_REAL = 170

MIN_FILL = 0.02  # menos que esto no es una barra casi vacía: es que no la estamos viendo bien


def red_mask(roi: np.ndarray, min_r: int = 100, ratio: float = 1.3) -> np.ndarray:
    """Píxeles «rojos o rosados» (BGR de OpenCV): rojo alto y mayor que verde y azul.

    La barra de Iberia es rosa-roja con franjas oscuras y brillos, así que el umbral es flojo."""
    b, g, r = (roi[..., i].astype(np.int16) for i in range(3))
    return (r >= min_r) & (r > g * ratio) & (r > b * ratio)


def read_bar(frame: np.ndarray, roi_rel: Sequence[float], min_r: int = 100, ratio: float = 1.3,
             hueco: int = 3) -> Optional[float]:
    """Fracción llena de la barra (0 a 1), o None si no se la puede leer.

    Una columna está «llena» si alguna fila del recorte es roja. La barra llena es lo que
    se extiende sin cortes desde la izquierda (se perdonan huecos de hasta `hueco` columnas,
    por la textura): contar columnas sueltas daba lecturas de 50–70 % con la barra llena.
    None cuando no hay rojo (recorte mal puesto, ventana tapada o personaje muerto), para que
    quien llama no tome «0 %» como «vida casi nula» y se gaste todas las pociones.
    """
    if frame is None or len(roi_rel) != 4:
        return None
    h, w = frame.shape[:2]
    x, y = round(roi_rel[0] * w), round(roi_rel[1] * h)
    rw, rh = max(round(roi_rel[2] * w), 1), max(round(roi_rel[3] * h), 1)
    roi = frame[y:y + rh, x:x + rw]
    if roi.size == 0:
        return None
    col = red_mask(roi, min_r, ratio).any(axis=0)
    llenas, ultima, vacias = 0, -1, 0
    for i, c in enumerate(col):
        if c:
            ultima, vacias = i, 0
        else:
            vacias += 1
            if vacias > hueco:
                break
    fill = (ultima + 1) / len(col)
    return fill if fill >= MIN_FILL else None
