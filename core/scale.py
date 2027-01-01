"""Escala de los recortes y lectura de la barra de EXP.

Los recortes de `core_templates/` se sacaron en otra pantalla (con el escalado
de Windows en 125 %), así que en una captura en píxeles reales aparecen un
20 % más chicos y nunca coincidían. En vez de depender de cómo se recortaron,
se calibra: la barra de EXP está siempre en pantalla mientras jugás, así que se
la busca en varias escalas y esa escala se aplica a todos los recortes.

La barra son 4 esferas que se llenan de dorado (cada una es el 25 % del nivel).
Para encontrarla sin importar cuánto se llenaron, se ignora el interior de las
esferas (máscara) y se comparan solo el marco y los aros.
"""
import logging
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .config import TEMPLATES_DIR

log = logging.getLogger(__name__)

ANCHOR_FILE = "nivel_exp.png"
# Centros de las 4 esferas y radio, en píxeles del recorte original.
ORB_CENTERS = [(17, 18), (48, 18), (79, 18), (110, 18)]
ORB_RADIUS = 12
# Interior que se llena (sin el aro), un poco más abajo que el centro del aro.
# Son 18 líneas a 800×600 (370 capturas, 31/12). Antes se medían 15 y las tres primeras de cada esfera no se veían.
FILL_CENTER_DY, FILL_RADIUS = 2.625, 10.9

ANCHOR_THRESHOLD = 0.76   # con la barra en pantalla da ~0.83; sin ella, hasta ~0.66
FULL_ROWS = 1.0           # una esfera llena da todas las filas doradas, contando el brillo casi blanco de abajo
RETRY_SECONDS = 10        # si no la encontró (pantalla de carga, menú), reintenta


def orb_mask(shape: Tuple[int, int]) -> np.ndarray:
    mask = np.full(shape, 255, np.uint8)
    for c in ORB_CENTERS:
        cv2.circle(mask, c, ORB_RADIUS, 0, -1)
    return mask


def resize(img: np.ndarray, scale: float, nearest: bool = False) -> np.ndarray:
    if scale == 1.0:
        return img
    h, w = img.shape[:2]
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    return cv2.resize(img, size, interpolation=cv2.INTER_NEAREST if nearest else cv2.INTER_AREA)


def find_anchor(frame: np.ndarray, anchor: np.ndarray, scales=None) -> Tuple[float, float, Tuple[int, int]]:
    """Mejor (score, escala, esquina) de la barra de EXP en la captura.

    La barra está siempre en la parte de abajo: se busca solo en el tercio
    inferior, primero con pasos gruesos de escala y después afinando.
    """
    top = frame.shape[0] * 2 // 3
    if scales is None:
        coarse = _best(frame[top:], anchor, np.round(np.arange(0.5, 1.51, 0.1), 2))
        scales = np.round(np.arange(coarse[1] - 0.08, coarse[1] + 0.081, 0.02), 2)
    score, scale, (x, y) = _best(frame[top:], anchor, scales)
    return score, scale, (x, y + top)


def _best(frame: np.ndarray, anchor: np.ndarray, scales) -> Tuple[float, float, Tuple[int, int]]:
    mask = orb_mask(anchor.shape[:2])
    best = (-1.0, 1.0, (0, 0))
    for s in scales:
        tmpl, m = resize(anchor, s), resize(mask, s, nearest=True)
        if tmpl.shape[0] > frame.shape[0] or tmpl.shape[1] > frame.shape[1]:
            continue
        result = np.nan_to_num(cv2.matchTemplate(frame, tmpl, cv2.TM_CCOEFF_NORMED, mask=m), nan=-1.0,
                               posinf=-1.0, neginf=-1.0)
        _, score, _, loc = cv2.minMaxLoc(result)
        if score > best[0]:
            best = (float(score), float(s), loc)
    return best


class TemplateScale:
    """Escala calibrada, compartida por el monitor y los comandos."""

    def __init__(self, templates_dir: str = TEMPLATES_DIR) -> None:
        self._anchor = cv2.imread(os.path.join(templates_dir, ANCHOR_FILE), cv2.IMREAD_COLOR)
        self._lock = threading.Lock()
        self._shape: Optional[Tuple[int, int]] = None
        self._last_try = float("-inf")
        self._cache: Dict[Tuple[int, float], Tuple[np.ndarray, np.ndarray]] = {}
        self.value: Optional[float] = None

    @property
    def factor(self) -> float:
        return self.value or 1.0

    def update(self, frame: np.ndarray) -> float:
        """Calibra si cambió el tamaño de la captura o si todavía no se pudo."""
        if self._anchor is None:
            return 1.0
        with self._lock:
            shape = frame.shape[:2]
            if shape != self._shape:
                self._shape, self.value, self._last_try = shape, None, float("-inf")
            if self.value is None and time.monotonic() - self._last_try >= RETRY_SECONDS:
                self._last_try = time.monotonic()
                score, scale, _ = find_anchor(frame, self._anchor)
                if score >= ANCHOR_THRESHOLD:
                    self.value = scale
                    log.info("Recortes calibrados: escala %.2f (barra de EXP con score %.2f).", scale, score)
                else:
                    log.info("No veo la barra de EXP (score %.2f): uso los recortes sin escalar.", score)
            return self.factor

    def apply(self, template: np.ndarray) -> np.ndarray:
        key = (id(template), self.factor)
        if key not in self._cache:
            # Se guarda la plantilla junto al resultado: mientras la entrada viva, el id() no se puede
            # reasignar a otro array (si no, devolvía la plantilla reescalada de otra imagen).
            self._cache[key] = (template, resize(template, self.factor))
        return self._cache[key][1]

    def reset(self) -> None:
        with self._lock:
            self._shape, self.value, self._last_try = None, None, float("-inf")


SCALE = TemplateScale()


def orb_levels(frame: np.ndarray, corner: Tuple[int, int], scale: float) -> List[float]:
    """Cuánto está lleno cada esfera (0 a 1), contando filas con dorado."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    x0, y0 = corner
    levels = []
    for cx, cy in ORB_CENTERS:
        X, Y = x0 + cx * scale, y0 + (cy + FILL_CENTER_DY) * scale
        r = FILL_RADIUS * scale
        rows = gold_rows = 0
        for yy in range(int(np.ceil(Y - r)), int(Y + r) + 1):
            half = (r * r - (yy - Y) ** 2) ** 0.5
            if not 0 <= yy < frame.shape[0]:
                continue
            half = max(half, 3.5 * scale)                  # arriba y abajo de todo el círculo queda de 2 px y no alcanza para decidir
            px = hsv[yy, max(0, int(X - half)):int(X + half) + 1]
            # las primeras filas son un brillo casi blanco: sin ellas, una esfera recién empezada se leía vacía (31/12)
            color = ((px[:, 1] > 100) & (px[:, 2] > 100)) | ((px[:, 1] > 35) & (px[:, 2] > 200))
            gold = (px[:, 0] >= 12) & (px[:, 0] <= 38) & color
            rows += 1
            gold_rows += gold.mean() > 0.25
        levels.append(min(1.0, gold_rows / rows / FULL_ROWS) if rows else 0.0)
    return levels


def read_exp(frame: np.ndarray, anchor: Optional[np.ndarray] = None) -> Optional[Tuple[np.ndarray, float, List[float]]]:
    """(recorte de la barra, % del nivel, nivel de cada esfera) o None si no está."""
    anchor = anchor if anchor is not None else SCALE._anchor
    if anchor is None:
        return None
    scales = [SCALE.update(frame)] if SCALE.value else None
    score, scale, (x, y) = find_anchor(frame, anchor, scales)
    if score < ANCHOR_THRESHOLD:
        return None
    h, w = round(anchor.shape[0] * scale), round(anchor.shape[1] * scale)
    levels = orb_levels(frame, (x, y), scale)
    return frame[y:y + h, x:x + w], sum(levels) * 25, levels
