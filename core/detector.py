"""Detector de mobs y jugadores por imagen: le pregunta al servidor de visión de la 3060 (ia/servidor_vision.py).

El bot no carga PyTorch: manda el cuadro en JPEG a M2_IA_URL (por defecto http://127.0.0.1:8765) y recibe las cajas.
Si el servidor no contesta, `cuerpos()` da None y el bot sigue con las manchas y el muestrario
(core/minado.py::cuerpos_por_imagen); se vuelve a probar cada `REINTENTO_S` segundos, sin trabar al bot.
"""
import json
import os
import time
import urllib.request
from typing import List, Optional, Tuple

import cv2
import numpy as np

URL = os.getenv("M2_IA_URL", "http://127.0.0.1:8765").rstrip("/")
CONFIANZA = 0.45
TIEMPO_MAX_S = 0.6                   # más que esto y el cuadro ya es viejo: mejor la vía de siempre
REINTENTO_S = 20.0                   # cuánto se deja de preguntar después de que el servidor no contestó

_caido_hasta = 0.0
_ultimo_ms: Optional[float] = None


def _pedir(ruta: str, datos: Optional[bytes] = None, tiempo: float = TIEMPO_MAX_S) -> Optional[dict]:
    global _caido_hasta
    if time.monotonic() < _caido_hasta:
        return None
    try:
        req = urllib.request.Request(URL + ruta, data=datos, method="POST" if datos is not None else "GET",
                                     headers={"Content-Type": "image/jpeg"} if datos is not None else {})
        with urllib.request.urlopen(req, timeout=tiempo) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        _caido_hasta = time.monotonic() + REINTENTO_S
        return None


def estado() -> Optional[dict]:
    """La respuesta de /salud del servidor (modelo, placa, clases), o None si no está."""
    return _pedir("/salud", tiempo=1.0)


def disponible() -> bool:
    return estado() is not None


def detectar(frame: np.ndarray, confianza: float = CONFIANZA) -> Optional[List[Tuple[str, float, float, float]]]:
    """[(clase, x, y, confianza)] con (x, y) el centro de la caja. None si el servidor no está."""
    global _ultimo_ms
    if frame is None or frame.ndim != 3:
        return None
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        return None
    r = _pedir(f"/detectar?conf={confianza}", jpg.tobytes())
    if r is None:
        return None
    _ultimo_ms = r.get("ms")
    return [(c[0], float(c[1]), float(c[2]), float(c[5])) for c in r.get("cajas", [])]


def cuerpos(frame: np.ndarray) -> Optional[List[Tuple[float, float]]]:
    """Mobs y jugadores ajenos (sin el propio). None si no hay detector, para que el que llama use otra vía."""
    hallados = detectar(frame)
    if hallados is None:
        return None
    return [(x, y) for clase, x, y, _c in hallados if clase != "propio"]
