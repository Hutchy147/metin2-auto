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


UMBRAL = 0.70
VENTAJA = 0.12      # sobre el segundo más parecido


def leer_canal(frame, umbral: float = UMBRAL) -> Optional[int]:
    """El número de canal que dice el cartel, o None si no se parece a ninguno aprendido.

    El cartel va encima del mundo y el fondo cambia el parecido: 15/12 06:00, con el piso claro, el «1» daba 0,80 (y el
    «2», 0,52) y con el umbral de antes (0,85) no se leía. En 1076 capturas guardadas, las que dieron menos de 0,85 eran
    todas del canal correcto y le sacaban 0,15 o más al segundo; las pantallas sin cartel no pasan de 0,55."""
    r = _recorte(frame)
    if r is None:
        return None
    puntos = sorted(((float(cv2.matchTemplate(r, t, cv2.TM_CCOEFF_NORMED).max()) if t.shape == r.shape else 0.0, n)
                     for n, t in _cargar().items()), reverse=True)
    if not puntos or puntos[0][0] < umbral:
        return None
    if len(puntos) > 1 and puntos[0][0] - puntos[1][0] < VENTAJA:
        return None
    return puntos[0][1]
