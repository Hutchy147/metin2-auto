"""En qué canal está el personaje: el dígito de «Iberia, CHn», debajo del minimapa (cliente de 800×600).

Rescatado de la etiqueta `mineria-hasta-2026-12-11`, sin el cambiador de canales. Cada dígito se compara con su plantilla
de `core_templates/canal/`; las de CH1 a CH6 ya están aprendidas. `aprender_canal` guarda el recorte de un canal que se
sabe cuál es (al entrar a él), por si cambia la letra del juego.
"""
from pathlib import Path
from typing import Dict, Optional

import cv2
import numpy as np

CARPETA = Path(__file__).resolve().parent.parent / "core_templates" / "canal"
CANALES = 6
DIGITO = (751, 142, 764, 154)       # x0, y0, x1, y1

_plantillas: Optional[Dict[int, np.ndarray]] = None


def _recorte(frame) -> Optional[np.ndarray]:
    x0, y0, x1, y1 = DIGITO
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[0] < y1 or frame.shape[1] < x1:
        return None
    return cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)


def _cargar() -> Dict[int, np.ndarray]:
    global _plantillas
    if _plantillas is None:
        _plantillas = {}
        for n in range(1, CANALES + 1):
            p = CARPETA / f"digito_{n}.png"
            if p.exists():
                _plantillas[n] = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_GRAYSCALE)
    return _plantillas


def aprender_canal(frame, n: int) -> bool:
    """Guarda el dígito del cartel como el del canal `n`. Si el cartel ya se lee como otro canal no guarda nada."""
    global _plantillas
    r = _recorte(frame)
    if r is None or not 1 <= n <= CANALES or leer_canal(frame) not in (None, n):
        return False
    cv2.imencode(".png", r)[1].tofile(str(CARPETA / f"digito_{n}.png"))
    _plantillas = None
    return True


def leer_canal(frame, umbral: float = 0.85) -> Optional[int]:
    """El número de canal que dice el cartel, o None si no se parece a ninguno aprendido."""
    r = _recorte(frame)
    if r is None:
        return None
    mejor, canal = umbral, None
    for n, t in _cargar().items():
        s = float(cv2.matchTemplate(r, t, cv2.TM_CCOEFF_NORMED).max()) if t.shape == r.shape else 0.0
        if s > mejor:
            mejor, canal = s, n
    return canal
