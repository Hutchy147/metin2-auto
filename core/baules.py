"""Los «Baúl de copos de nieve» tirados en el piso, por su cartel (texto blanco puro, o verde con el mouse encima). Medido a 800×600 el 28/12."""
import os
from typing import List, Optional, Tuple

import cv2
import numpy as np

from core.config import TEMPLATES_DIR
from core.enemigos import CENTRO
from core.munecos import INTERFAZ

UMBRAL = 0.75
ICONOS = (125, 165, 168, 290)        # los del evento, a la izquierda: un clic ahí abre su ventana
CHAT_Y = 495                 # de ahí para abajo está el chat, que también dice «Recibido Baúl de copos de nieve»


def _texto(im: np.ndarray) -> np.ndarray:
    return (im[..., 1] > 200).astype(np.uint8) * 255


_CARTEL = _texto(cv2.imread(os.path.join(TEMPLATES_DIR, "invocacion", "baul_copos.png")))
_BANDEROLA = _texto(cv2.imread(os.path.join(TEMPLATES_DIR, "invocacion", "banderola.png")))


def _carteles(frame: np.ndarray, cartel: np.ndarray, umbral: float) -> List[Tuple[int, int]]:
    """El medio de cada cartel, del más cercano al personaje al más lejano."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return []
    r = cv2.matchTemplate(_texto(frame[:CHAT_Y]), cartel, cv2.TM_CCOEFF_NORMED)
    h, w = cartel.shape
    res: List[Tuple[int, int]] = []
    while True:
        _, v, _, (x, y) = cv2.minMaxLoc(r)
        if v < umbral:
            break
        res.append((x + w // 2, y + h // 2))
        r[max(y - 4, 0):y + 5, max(x - 20, 0):x + 21] = 0
    return sorted(res, key=lambda p: (p[0] - CENTRO[0]) ** 2 + (p[1] - CENTRO[1]) ** 2)


def en_el_piso(frame: np.ndarray) -> List[Tuple[int, int]]:
    """Los baúles de copos tirados."""
    return _carteles(frame, _CARTEL, UMBRAL)


def banderolas(frame: np.ndarray) -> List[Tuple[int, int]]:
    """Las «Banderola» tiradas (aniversario, 1 al 11/1/2027), menos las que quedan debajo de las ventanas del juego. En 586 capturas: 1,0 en las
    que se leen enteras, 0,7 o menos en el resto."""
    return [(x, y) for x, y in _carteles(frame, _BANDEROLA, 0.85)
            if not any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in (*INTERFAZ, ICONOS))]


_RECIBIDO = cv2.imread(os.path.join(TEMPLATES_DIR, "invocacion", "recibido_banderola.png")).max(axis=2)


def recibidas(frame: np.ndarray) -> List[Tuple[int, int]]:
    """Los renglones «Recibido Banderola» del chat, de abajo para arriba: (altura, brillo). El recién llegado es el más brillante; se apagan solos."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return []
    z = frame[CHAT_Y:568, 100:210].max(axis=2)
    r, res = cv2.matchTemplate(z, _RECIBIDO, cv2.TM_CCOEFF_NORMED), []
    h, w = _RECIBIDO.shape
    while True:
        _, v, _, (x, y) = cv2.minMaxLoc(r)
        if v < 0.8:
            return sorted(res, reverse=True)
        res.append((CHAT_Y + y, int(z[y:y + h, x:x + w].max())))
        r[max(0, y - 6):y + 7] = -1


def nuevas(antes: List[Tuple[int, int]], ahora: List[Tuple[int, int]]) -> int:
    """Cuántas Banderolas se recibieron entre dos lecturas del chat."""
    if len(ahora) > len(antes):
        return len(ahora) - len(antes)
    return int(bool(ahora and antes) and ahora[0][1] > antes[0][1] + 15)


def bolsitas_lejos(frame: np.ndarray) -> Optional[int]:
    """Hacia dónde (x de la pantalla) está el montón más grande de bolsitas que se ven a lo lejos, todavía sin cartel; None si no hay cuatro juntas.
    Son manchitas marrones oscuras sobre la arena. Medido en el video del 1/1/2027: 9 a 18 mirando un montón, 1 sin ninguno."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return None
    gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    azul, rojo = frame[..., 0].astype(np.int16), frame[..., 2].astype(np.int16)
    m = ((cv2.medianBlur(gris, 41).astype(np.int16) - gris > 35) & (gris < 95) & (rojo >= azul + 12) & (rojo - azul < 90)).astype(np.uint8)
    for x0, y0, x1, y1 in (*INTERFAZ, ICONOS):
        m[y0:y1, x0:x1] = 0
    m[300:] = 0                                            # de ahí para abajo está cerca: si fuera una Banderola, se vería el cartel
    n, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    xs = [x + w // 2 for x, _y, w, h, a in st[1:n] if 4 <= w <= 16 and 3 <= h <= 13 and .7 <= w / h <= 2.6 and a >= max(10, .5 * w * h)]
    grupos = [[k for k in xs if abs(k - x) <= 80] for x in xs]
    mejor = max(grupos, key=len, default=[])
    return int(np.mean(mejor)) if len(mejor) >= 4 else None


def con_duenio(frame: np.ndarray, x: int, y: int) -> bool:
    """El cartel tiene arriba un renglón amarillo: el nombre de a quién le cayó (no se lee cuál). Sin él, lo puede levantar cualquiera."""
    z = frame[max(0, y - 22):max(0, y - 9), max(0, x - 30):x + 30].astype(np.int16)
    azul, verde, rojo = z[..., 0], z[..., 1], z[..., 2]
    claro = np.minimum(verde, rojo)
    return int(((claro > 170) & (claro - azul > 90) & (abs(rojo - verde) < 45)).sum()) >= 20      # en la arena: 0 sin dueño, 62 o más con


_LLENO = cv2.imread(os.path.join(TEMPLATES_DIR, "invocacion", "inventario_lleno.png"), cv2.IMREAD_GRAYSCALE)


def inventario_lleno(frame: np.ndarray) -> bool:
    """El juego acaba de decir en el chat «Llevas demasiados Objetos en tu inventario.» (31/12, 01:07: el bot siguió cazando y nadie se enteró)."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return False
    z = frame[CHAT_Y:568, 95:420].astype(np.int16)
    a, v, r = z[..., 0], z[..., 1], z[..., 2]
    letra = ((r > 190) & (r - a > 35) & (abs(a - v) < 25)).astype(np.uint8) * 255      # el rosa de los avisos del juego, no el de los jugadores
    return float(cv2.matchTemplate(letra, _LLENO, cv2.TM_CCOEFF_NORMED).max()) >= 0.85
