"""Lee mensajes del chat del juego por plantilla: el texto del sistema es de un solo color exacto.

El mensaje de minería sale en rosa claro, BGR (200,200,255), sin antialias. Se buscan dos líneas:
  «La minería ha resultado satisfactoria.»  -> `satisfactoria` (se minó bien)
  «Recibido Mineral …»                       -> `recibido`      (se levantó el objeto con Z)
Los mensajes viejos quedan en el chat, así que lo que importa es si salió uno NUEVO: se toma una marca antes
(`marcar`) y después se pregunta (`nuevo`). Una línea nueva entra por abajo, por eso es nueva la que queda más abajo
que todas las de la marca.
"""
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "chat"
COLOR = (200, 200, 255)          # BGR
TOL = 12
REGION = (0, 300, 560, 592)      # x0, y0, x1, y1 donde puede estar el chat (con el chat limpio queda pegado a la barra de abajo)
MAX_DIF = 0.10                   # fracción de píxeles de la plantilla que pueden diferir

_plantillas: Optional[Dict[str, np.ndarray]] = None


def plantillas() -> Dict[str, np.ndarray]:
    global _plantillas
    if _plantillas is None:
        _plantillas = {}
        for p in sorted(DIR.glob("*.png")):
            im = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_GRAYSCALE)
            if im is not None:
                _plantillas[p.stem] = (im > 127).astype(np.uint8)
    return _plantillas


def buscar(frame: np.ndarray, nombre: str, region: Tuple[int, int, int, int] = REGION) -> List[Tuple[int, int]]:
    """Posiciones (x, y) de cada aparición del texto `nombre` dentro de la región del chat."""
    t = plantillas().get(nombre)
    if t is None or frame is None or frame.ndim != 3:
        return []
    x0, y0, x1, y1 = region
    sub = frame[y0:y1, x0:x1]
    if sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
        return []
    lo = np.array([max(0, c - TOL) for c in COLOR], np.uint8)
    hi = np.array([min(255, c + TOL) for c in COLOR], np.uint8)
    m = (cv2.inRange(sub, lo, hi) > 0).astype(np.uint8)
    # diferencias por píxel = suma(t) + suma(ventana) - 2·correlación
    corr = cv2.matchTemplate(m.astype(np.float32), t.astype(np.float32), cv2.TM_CCORR)
    ventana = cv2.boxFilter(m.astype(np.float32), -1, (t.shape[1], t.shape[0]), normalize=False)
    ventana = ventana[t.shape[0] // 2: t.shape[0] // 2 + corr.shape[0], t.shape[1] // 2: t.shape[1] // 2 + corr.shape[1]]
    dif = (float(t.sum()) + ventana - 2 * corr) / float(t.sum())
    ys, xs = np.nonzero(dif <= MAX_DIF)
    out: List[Tuple[int, int]] = []
    for y, x in sorted(zip(ys.tolist(), xs.tolist()), key=lambda p: (dif[p[0], p[1]])):
        if all(abs(x - ox) > 6 or abs(y - oy) > 4 for ox, oy in out):
            out.append((x, y))
    return [(x + x0, y + y0) for x, y in out]


def marcar(frame: np.ndarray, nombre: str) -> Optional[int]:
    """Línea más baja (y) donde ya está `nombre`, o None si no está."""
    ys = [y for _x, y in buscar(frame, nombre)]
    return max(ys) if ys else None


def nuevo(frame: np.ndarray, nombre: str, marca: Optional[int]) -> bool:
    """¿Hay una aparición de `nombre` más abajo que la marca (o alguna, si antes no había)?"""
    ys = [y for _x, y in buscar(frame, nombre)]
    return bool(ys) and (marca is None or max(ys) > marca + 4)


def _rosa(frame: np.ndarray, region: Tuple[int, int, int, int] = REGION) -> np.ndarray:
    x0, y0, x1, y1 = region
    sub = frame[y0:y1, x0:x1]
    if sub.size == 0:
        return np.zeros((1, 1), bool)
    lo = np.array([max(0, c - TOL) for c in COLOR], np.uint8)
    hi = np.array([min(255, c + TOL) for c in COLOR], np.uint8)
    return cv2.inRange(sub, lo, hi) > 0


def cambio(antes: np.ndarray, despues: np.ndarray, minimo: int = 40) -> bool:
    """¿Cambió el texto del chat entre dos cuadros (salió o se corrió una línea)?"""
    if antes is None or despues is None or antes.shape != despues.shape or antes.ndim != 3:
        return False
    return int((_rosa(antes) != _rosa(despues)).sum()) >= minimo


def recorte(frame: np.ndarray, region: Tuple[int, int, int, int] = REGION) -> np.ndarray:
    """El chat tal como se ve (para guardar un mensaje que no se reconoce y aprenderlo después)."""
    x0, y0, x1, y1 = region
    return frame[y0:y1, x0:x1].copy()


def _rosa_limpio(frame: np.ndarray, region: Tuple[int, int, int, int] = REGION) -> np.ndarray:
    """Como `_rosa`, pero sin las líneas ajenas a la minería («X está online.», «¡Tus puntos de minería han aumentado!»): no son un resultado."""
    m = _rosa(frame, region)
    x0, y0 = region[0], region[1]
    for ajena in ("online", "puntos"):
        for _x, y in buscar(frame, ajena, region):
            m[max(0, y - y0 - 1): y - y0 + 10, :] = False
    return m


def crecio(antes: np.ndarray, despues: np.ndarray, minimo: int = 40) -> bool:
    """¿Salió texto nuevo en el chat? Hay más píxeles de texto que antes (una línea que se apaga no cuenta).
    Las líneas de «X está online.» no cuentan: que se conecte un amigo no es el resultado de la minería."""
    if antes is None or despues is None or antes.ndim != 3 or despues.ndim != 3:
        return False
    return int(_rosa_limpio(despues).sum()) - int(_rosa_limpio(antes).sum()) >= minimo
