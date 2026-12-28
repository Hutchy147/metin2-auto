"""Cuántos enemigos tiene encima el personaje, por los carteles «Lv 68 Araña…» que el juego pinta sobre cada uno: el nivel en verde y
el nombre en rojo (el propio y los de otros jugadores tienen el nombre de otro color). Los de los que están lejos salen apagados y no
cuentan. Si dos carteles se pisan puede contar de menos: es una medida de «rodeado», no un censo.

Medido a 800×600 en las capturas de Arañas 2 del 28/12."""
from typing import List, Tuple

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


def numero_acceso(frame: np.ndarray, tecla: str):
    """El dibujo de la cantidad que muestra la casilla de esa tecla (F1 a F4), para saber si se gastó uno. None si no se puede ver."""
    x = ACCESO_X.get(tecla)
    if x is None or acceso_vacio(frame, tecla) is None:
        return None
    return frame[584:596, x + 8:x + 30].min(axis=2) > 150


def se_gasto(antes, despues) -> bool:
    """Cambió la cantidad. En 100 capturas sin usarlo, el número no cambió ni un píxel (28/12)."""
    return antes is not None and despues is not None and int((antes ^ despues).sum()) >= 3
