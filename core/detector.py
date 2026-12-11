"""Detector de mobs y jugadores por imagen (YOLO entrenado con tools/entrenar_detector.py).

Opcional: si no está `ultralytics` o no está el modelo (core_templates/detector/hwang.pt), `disponible()` da False
y el bot sigue con las manchas y el muestrario (core/minado.py::cuerpos_por_imagen).
"""
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from core.config import BASE_DIR

MODELO = Path(BASE_DIR) / "core_templates" / "detector" / "hwang.pt"
CLASES = ("mob", "jugador", "propio")
CONFIANZA = 0.45

_modelo = None
_fallo = False


def _cargar():
    global _modelo, _fallo
    if _modelo is None and not _fallo:
        try:
            if not MODELO.exists():
                raise FileNotFoundError(MODELO)
            from ultralytics import YOLO
            _modelo = YOLO(str(MODELO))
        except Exception:
            _fallo = True
    return _modelo


def disponible() -> bool:
    return _cargar() is not None


def detectar(frame: np.ndarray, confianza: float = CONFIANZA) -> List[Tuple[str, float, float, float]]:
    """[(clase, x, y, confianza)] con (x, y) el centro del cuerpo en el cuadro. Vacío si no hay modelo."""
    m = _cargar()
    if m is None or frame is None or frame.ndim != 3:
        return []
    r = m.predict(frame, imgsz=800, conf=confianza, verbose=False)[0]
    out = []
    for caja, clase, conf in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist()):
        x0, y0, x1, y1 = caja
        out.append((CLASES[int(clase)], (x0 + x1) / 2, (y0 + y1) / 2, float(conf)))
    return out


def cuerpos(frame: np.ndarray) -> Optional[List[Tuple[float, float]]]:
    """Mobs y jugadores ajenos (sin el propio). None si no hay detector, para que el que llama use otra vía."""
    if not disponible():
        return None
    return [(x, y) for clase, x, y, _c in detectar(frame) if clase != "propio"]
