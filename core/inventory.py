"""Recortes de la pantalla (barra de EXP, inventario) y conteo de ítems."""
import logging
import os
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from .config import ITEMS_DIR, TEMPLATES_DIR
from .detection import load_template, match_template
from .scale import SCALE

log = logging.getLogger(__name__)

DEFAULT_THRESHOLD = 0.80
INVENTORY_WIDTH = 210
INVENTORY_HEIGHT = 466


def crop_by_template(
    frame: np.ndarray, template_filename: str, threshold: float = DEFAULT_THRESHOLD, templates_dir: str = TEMPLATES_DIR
) -> Optional[np.ndarray]:
    """Busca el template en la captura y devuelve justo esa zona."""
    tmpl = load_template(os.path.join(templates_dir, template_filename))
    if tmpl is None:
        return None
    SCALE.update(frame)
    tmpl = SCALE.apply(tmpl)
    found, score, (x, y) = match_template(frame, tmpl, threshold)
    log.debug("match %s score=%.3f", template_filename, score)
    if not found:
        return None
    h, w = tmpl.shape[:2]
    return frame[y:y + h, x:x + w]


def crop_inventory_from_frame(
    frame: np.ndarray,
    header_template_filename: str,
    inventory_width: int = INVENTORY_WIDTH,
    inventory_height: int = INVENTORY_HEIGHT,
    threshold: float = DEFAULT_THRESHOLD,
    templates_dir: str = TEMPLATES_DIR,
) -> Optional[np.ndarray]:
    """Usa el encabezado del inventario como ancla y recorta la ventana entera."""
    tmpl = load_template(os.path.join(templates_dir, header_template_filename))
    if tmpl is None:
        return None
    factor = SCALE.update(frame)
    found, score, (x0, y0) = match_template(frame, SCALE.apply(tmpl), threshold)
    log.debug("match encabezado inventario score=%.3f", score)
    if not found:
        return None
    inventory_width, inventory_height = round(inventory_width * factor), round(inventory_height * factor)
    h_frame, w_frame = frame.shape[:2]
    return frame[y0:min(y0 + inventory_height, h_frame), x0:min(x0 + inventory_width, w_frame)]


def count_matches(image: np.ndarray, template: np.ndarray, threshold: float = DEFAULT_THRESHOLD) -> int:
    """Cuenta cuántas veces aparece el template, sin contar dos veces el mismo
    lugar (cada acierto tapa su zona antes de buscar el siguiente)."""
    th, tw = template.shape[:2]
    if th > image.shape[0] or tw > image.shape[1]:
        return 0
    result = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
    count = 0
    while True:
        _, max_val, _, (x, y) = cv2.minMaxLoc(result)
        if max_val < threshold:
            return count
        count += 1
        result[max(0, y - th // 2):y + th // 2 + 1, max(0, x - tw // 2):x + tw // 2 + 1] = -1


def count_items(
    inventory: np.ndarray, items: List[Dict[str, Any]], items_dir: str = ITEMS_DIR, threshold: float = DEFAULT_THRESHOLD
) -> Dict[str, int]:
    """Para cada ítem trackeado del config, cuántos casilleros lo muestran."""
    counts: Dict[str, int] = {}
    for item in items:
        if not item.get("tracked", True):
            continue
        tmpl = load_template(os.path.join(items_dir, item["template"]))
        if tmpl is not None:
            counts[item.get("name") or item["id"]] = count_matches(inventory, tmpl, threshold)
    return counts
