"""Cuántos enemigos tiene encima el personaje, por los carteles «Lv 68 Araña…» que el juego pinta sobre cada uno: el nivel en verde y
el nombre en rojo (el propio y los de otros jugadores tienen el nombre de otro color). Los de los que están lejos salen apagados y no
cuentan. Si dos carteles se pisan puede contar de menos: es una medida de «rodeado», no un censo.

Medido a 800×600 en las capturas de Arañas 2 del 28/12."""
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

from core.pesca import ACCESO_X, acceso_vacio

NIVEL, NOMBRE = (51, 255, 152), (9, 22, 235)      # BGR del texto, sin suavizado
TOLERANCIA = 14
CENTRO = (400, 275)                               # el cartel del propio personaje
CERCA = (190, 130)                                # medio ancho y medio alto de la elipse de «encima»
INTERFAZ = ((0, 545, 800, 600), (170, 0, 630, 75), (632, 0, 800, 160))      # barra de abajo, objetivo elegido y minimapa: x0, y0, x1, y1


def _color(frame: np.ndarray, bgr) -> np.ndarray:
    c = np.array(bgr, np.int16)
    return cv2.inRange(frame, np.clip(c - TOLERANCIA, 0, 255).astype(np.uint8), np.clip(c + TOLERANCIA, 0, 255).astype(np.uint8))


def carteles(frame: np.ndarray) -> List[Tuple[int, int]]:
    """Dónde está cada cartel de enemigo (el medio del nivel «Lv NN»), de los que se ven a pleno color."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return []
    verde, rojo = _color(frame, NIVEL), _color(frame, NOMBRE)
    for x0, y0, x1, y1 in INTERFAZ:
        verde[y0:y1, x0:x1] = 0
    juntos = cv2.dilate(verde, np.ones((1, 9), np.uint8))         # «Lv 68»: une las letras, no los renglones
    n, _, st, _ = cv2.connectedComponentsWithStats(juntos, connectivity=8)
    res = []
    for x, y, w, h, _a in st[1:n]:
        if w < 14 or h < 5 or h > 26 or int((verde[y:y + h, x:x + w] > 0).sum()) < 14:
            continue
        if int((rojo[y:y + h, x + w - 4:x + w + 16] > 0).sum()) < 8:          # pegado al nivel, el nombre en rojo
            continue
        res += [(x + w // 2, y + 4 + 9 * i) for i in range(max(1, round(h / 9)))]      # renglones pegados: uno por cada 9 px
    return res


def encima(frame: np.ndarray) -> int:
    """Cuántos hay alrededor del personaje."""
    return sum(int(((x - CENTRO[0]) / CERCA[0]) ** 2 + ((y - CENTRO[1]) / CERCA[1]) ** 2 <= 1) for x, y in carteles(frame))


# El nombre de una persona, por el color (BGR exacto, 12 al 31/12): no hace falta leerlo. El propio salió dorado el 28/12 y celeste el 31/12.
REINOS = ((223, 54, 238), (76, 215, 255), (255, 192, 128))
PROPIO = (330, 255, 470, 290)                     # el cartel propio: x0, y0, x1, y1
PEGA_DE = (300, 230)                              # medio ancho y medio alto: hasta acá cuenta como «al lado» (arcos y magia pegan de lejos)


def personas(frame: np.ndarray, muerto: bool = False) -> List[Tuple[int, int]]:
    """Dónde está el nombre de cada persona a la vista, del más cercano al más lejano, sin contar el propio (muerto no se muestra)."""
    if not isinstance(frame, np.ndarray) or frame.shape != (600, 800, 3):
        return []
    res = []
    for color in REINOS:
        c = np.array(color, np.int16)
        m = cv2.inRange(frame, np.clip(c - 3, 0, 255).astype(np.uint8), np.clip(c + 3, 0, 255).astype(np.uint8))
        for x0, y0, x1, y1 in INTERFAZ + ((0, 40, 130, 140), (0, 495, 640, 545)) + (() if muerto else (PROPIO,)):      # grupo y chat
            m[y0:y1, x0:x1] = 0
        n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((1, 9), np.uint8)), connectivity=8)
        for x, y, w, h, _a in st[1:n]:
            if w >= 24 and 6 <= h <= 24 and int((m[y:y + h, x:x + w] > 0).sum()) >= 25:
                res.append((int(x + w // 2), int(y + h // 2)))
    return sorted(res, key=lambda p: (p[0] - CENTRO[0]) ** 2 + (p[1] - CENTRO[1]) ** 2)


def quien_mato(frame: np.ndarray) -> str:
    """Con la pantalla de la muerte: «persona» (hay otra persona al lado), «mob» (hay enemigos encima y nadie más) o «no se sabe».
    En las 84 muertes guardadas hasta el 31/12: las de Arañas 2 con carteles a la vista dieron «mob», y las del 12 y 13/12 con gente al lado, «persona»."""
    if any(((x - CENTRO[0]) / PEGA_DE[0]) ** 2 + ((y - CENTRO[1]) / PEGA_DE[1]) ** 2 <= 1 for x, y in personas(frame, muerto=True)):
        return "persona"
    return "mob" if encima(frame) else "no se sabe"


@lru_cache(maxsize=1)
def _dibujo_invocador() -> np.ndarray:
    return cv2.imread(str(Path(__file__).resolve().parent.parent / "core_templates" / "invocacion" / "invocador.png"))


def es_invocador(frame: np.ndarray, tecla: str) -> bool:
    """¿En esa casilla está el invocador de muñecos de nieve? El 31/12 Mateo puso ahí una poción violeta y el bot se la tomó creyendo que
    los invocaba."""
    x = ACCESO_X.get(tecla)
    if x is None or acceso_vacio(frame, tecla) is not False:
        return False
    return float(cv2.matchTemplate(frame[573:590, x + 7:x + 26], _dibujo_invocador(), cv2.TM_CCOEFF_NORMED).max()) >= 0.8


def numero_acceso(frame: np.ndarray, tecla: str) -> Optional[int]:
    """La cantidad que muestra la casilla de esa tecla (4, F1 a F4), para saber si se gastó uno: 1 si no trae número, None si no se puede leer.
    En 51 capturas leyó 254 de 255 (31/12)."""
    from core.lagrima import _PATRON
    x = ACCESO_X.get(tecla)
    if x is None or acceso_vacio(frame, tecla) is not False:
        return None
    luz, texto = frame[589:594].min(axis=2) > 200, ""
    derecha = x + (23 if tecla == "f1" else 22)             # dónde empieza el último dígito; cada uno ocupa 5 px
    for n in range(3):
        z = luz[:, derecha - 5 * n:derecha - 5 * n + 3]
        d = next((d for d, p in _PATRON.items() if np.array_equal(z, p)), None)
        if d is None:
            if n == 0 and int(z.sum()) >= 5:
                return None
            break
        texto = d + texto
    return int(texto) if texto else 1


def se_gasto(antes: Optional[int], despues: Optional[int]) -> bool:
    """Bajó la cantidad. Antes se comparaba el dibujo con un margen de 3 píxeles, y del 6 al 5 cambia uno solo (31/12: la poción del 4)."""
    return antes is not None and despues is not None and despues < antes
