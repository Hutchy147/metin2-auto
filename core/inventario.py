"""Busca ítems en la ventana del inventario por plantilla (el pez pequeño que sirve de cebo).

La plantilla `core_templates/pesca/pez_pequeno.png` (30x32, color) sale del inventario real de Mateo (09/12): dos
pececitos apilados, fila 2 columna 4. Los otros peces (gris, oliva, amarillo) tienen otra forma y color: se separan por
correlación normalizada. El inventario tiene que estar abierto y visible.
"""
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "pesca"
UMBRAL = 0.80
ESCALAS = (1.0, 0.95, 1.05)
# Un ítem recién llegado al inventario trae un halo blanco-azulado alrededor de la casilla hasta que se le pasa el mouse
# por encima (09/12, sesión 001603: con el halo la plantilla entera daba 0,56 y el bot no lo agarraba). El halo vive en
# el borde: se compara solo el centro de la plantilla. Medido en 285 capturas: positivos >= 0,95, mejor negativo 0,54.
MARGEN = 6
_cache = {}


def _plantilla(nombre: str) -> Optional[np.ndarray]:
    if nombre not in _cache:
        im = cv2.imdecode(np.fromfile(str(DIR / f"{nombre}.png"), np.uint8), cv2.IMREAD_COLOR) if (DIR / f"{nombre}.png").exists() else None
        _cache[nombre] = im
    return _cache[nombre]


def buscar(frame: np.ndarray, nombre: str = "pez_pequeno", region: Optional[Tuple[int, int, int, int]] = None,
           umbral: float = UMBRAL, margen: int = MARGEN) -> Optional[Tuple[int, int]]:
    """Centro (x, y) del ítem `nombre` en `frame` (coordenadas del cuadro), o None. `region` = (x0, y0, x1, y1);
    por defecto el 45 % derecho del cuadro, donde vive el inventario. `margen` = píxeles del borde de la plantilla que
    se ignoran (el halo del ítem nuevo)."""
    t0 = _plantilla(nombre)
    if t0 is None or frame is None or frame.ndim != 3:
        return None
    if margen and min(t0.shape[:2]) > 2 * margen + 8:
        t0 = t0[margen:t0.shape[0] - margen, margen:t0.shape[1] - margen]
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = region or (int(w * 0.55), 0, w, h)
    sub = frame[y0:y1, x0:x1]
    mejor = None
    for e in ESCALAS:
        t = t0 if e == 1.0 else cv2.resize(t0, None, fx=e, fy=e, interpolation=cv2.INTER_AREA)
        if sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
            continue
        r = cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(r)
        if mejor is None or mx > mejor[0]:
            mejor = (mx, loc, t.shape)
    if mejor is None or mejor[0] < umbral:
        return None
    mx, (lx, ly), (th, tw, _c) = mejor
    return x0 + lx + tw // 2, y0 + ly + th // 2


def pez_pequeno(frame: np.ndarray) -> Optional[Tuple[int, int]]:
    return buscar(frame, "pez_pequeno")
