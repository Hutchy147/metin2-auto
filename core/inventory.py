import os
from typing import Optional

import cv2
import numpy as np

from .config import TEMPLATES_DIR

DEFAULT_THRESHOLD = 0.80
INVENTORY_WIDTH = 210
INVENTORY_HEIGHT = 466


def crop_by_template(
    frame: np.ndarray,
    template_filename: str,
    threshold: float = DEFAULT_THRESHOLD,
) -> Optional[np.ndarray]:
    """
    Busca el template dentro de frame y devuelve el recorte exacto del template.
    El template_filename se busca en TEMPLATES_DIR.
    """
    path = os.path.join(TEMPLATES_DIR, template_filename)
    tmpl = cv2.imread(path, cv2.IMREAD_COLOR)
    if tmpl is None:
        print(f"[WARN] No se pudo leer template {path}")
        return None

    result = cv2.matchTemplate(frame, tmpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, max_loc, _ = cv2.minMaxLoc(result)
    print(f"[DEBUG] match {template_filename} score={max_val:.3f}")

    if max_val < threshold:
        return None

    h, w = tmpl.shape[:2]
    x, y = max_loc
    return frame[y:y + h, x:x + w]


def crop_inventory_from_frame(
    frame: np.ndarray,
    header_template_filename: str,
    inventory_width: int = INVENTORY_WIDTH,
    inventory_height: int = INVENTORY_HEIGHT,
    threshold: float = DEFAULT_THRESHOLD,
) -> Optional[np.ndarray]:
    """
    Usa el header del inventario como ancla y recorta la ventana completa.
    Asume que el header tiene el mismo ancho que el inventario completo.
    """
    header_path = os.path.join(TEMPLATES_DIR, header_template_filename)
    tmpl = cv2.imread(header_path, cv2.IMREAD_COLOR)
    if tmpl is None:
        print(f"[WARN] No se pudo leer template {header_path}")
        return None

    result = cv2.matchTemplate(frame, tmpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, max_loc, _ = cv2.minMaxLoc(result)
    print(f"[DEBUG] match inventario header score={max_val:.3f}")

    if max_val < threshold:
        return None

    x_header, y_header = max_loc

    x0 = x_header
    y0 = y_header
    x1 = x0 + inventory_width
    y1 = y0 + inventory_height

    h_frame, w_frame = frame.shape[:2]
    x0 = max(0, min(x0, w_frame - 1))
    y0 = max(0, min(y0, h_frame - 1))
    x1 = max(1, min(x1, w_frame))
    y1 = max(1, min(y1, h_frame))

    return frame[y0:y1, x0:x1]
