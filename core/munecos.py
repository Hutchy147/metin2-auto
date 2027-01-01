"""Los muñecos de nieve que deja la invocación (F2). Cada uno sigue con el cartel de la araña a la que reemplazó («Lv 66 Araña Garra Veneno»),
así que por el nombre no se distinguen: se buscan por la cinta rosada de la galera, con la galera oscura arriba y el cuerpo gris azulado abajo
(el piso y las arañas tiran al marrón).

Medido a 800×600 en 24 capturas con muñecos (13, 28 y 31/12): marcó 58, salvo 3 muy tapados todos seguros; se le escapan los tapados. En 414 sin muñecos, 1 falso.
La sombra lleva su propia medida: el 31/12 a las 00:37, en una parte oscura de la cueva, con brillos fijos no vio ninguno de los 5."""
from typing import List, Tuple

import cv2
import numpy as np

UMBRAL = 0.25                 # los que se ven, desde 0,25; lo que no era quedó debajo, salvo uno del 12/12
# Lo que no es el mundo: barra de abajo, objetivo elegido, minimapa, inventario, efectos y grupo, e íconos fijos de la izquierda.
INTERFAZ = ((0, 545, 800, 600), (170, 0, 630, 75), (632, 0, 800, 160), (605, 190, 800, 545), (0, 0, 250, 140), (0, 140, 60, 225))


def _cinta(frame: np.ndarray) -> np.ndarray:
    h, s, v = (c.astype(np.int16) for c in cv2.split(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)))
    iluminada = ((h >= 165) | (h <= 2)) & (s >= 70) & (s <= 185) & (v >= 40) & (v <= 175)
    en_sombra = (h >= 170) & (s >= 95) & (s <= 185) & (v >= 18) & (v < 40)        # tan oscuro el tono es menos preciso: más exigente
    r = (iluminada | en_sombra).astype(np.uint8)
    for x0, y0, x1, y1 in INTERFAZ:
        r[y0:y1, x0:x1] = 0
    return r


def _parte(m: np.ndarray, x: float, y0: float, y1: float, medio: float) -> float:
    z = m[max(0, int(y0)):max(0, int(y1)), max(0, int(x - medio)):max(0, int(x + medio))]
    return float(z.mean()) if z.size else 0.0


def en_pantalla(frame: np.ndarray) -> List[Tuple[int, int]]:
    """El medio del cuerpo de cada muñeco que se ve, del más seguro al menos seguro."""
    if not isinstance(frame, np.ndarray) or frame.shape != (600, 800, 3):
        return []
    cinta = _cinta(frame)
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(cinta, cv2.MORPH_CLOSE, np.ones((3, 5), np.uint8)), connectivity=8)
    claro, oscuro = frame.max(axis=2).astype(np.int16), frame.min(axis=2).astype(np.int16)
    azul, color = frame[..., 0].astype(np.int16) - frame[..., 2], claro - oscuro
    a_la_luz = (claro >= 60) & (azul >= 4) & (color < 70)
    a_la_sombra = (claro >= 30) & (claro < 60) & (azul >= 3) & (color < claro * .45)
    hielo = (a_la_luz | a_la_sombra) & (azul <= 60) & (claro <= 235)
    galera = (color < 30) & (claro < 130) & (azul >= -6)
    res = []
    for x, y, w, h, _a in st[1:n]:
        if not (7 <= w <= 20 and 3 <= h <= 14 and w >= h) or int(cinta[y:y + h, x:x + w].sum()) < 12:
            continue
        cx, cy, t = x + w / 2, y + h / 2, max(w, 13)
        puntos = min(_parte(galera, cx, cy - 1.1 * t, cy - .25 * t, .4 * t), 1.2 * _parte(hielo, cx, cy + .2 * t, cy + t, .6 * t),
                     1.2 * _parte(hielo, cx, cy + t, cy + 2.6 * t, .6 * t))
        if puntos >= UMBRAL:
            res.append((puntos, int(cx), int(cy + 1.8 * t)))
    return [(x, y) for _, x, y in sorted(res, reverse=True)]
