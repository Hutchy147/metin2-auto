"""Radar de vetas: lee los puntos verdes del minimapa y elige a cuál ir.

El minimapa está centrado en el personaje y 1 px = 2 unidades del mapa (medido
con los carteles de 3 vetas del 05/12: escala 1,976, centro (731,4; 69,1)). Un punto verde es una veta; su nombre
solo aparece al pasar el mouse por encima (`core/cartel.py`).
"""
import math
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

CENTRO = (731.4, 69.1)           # marcador del jugador en el minimapa (px de la ventana 800×600)
CURSOR_CASA = (731, 68)          # dónde se para el mouse para leer la posición (el cartel sale pegado al cursor)
UNIDADES_POR_PX = 2.0
RADIO_PX = 52                    # el círculo útil del minimapa
ROI = (676, 8, 114, 100)         # x, y, ancho, alto de donde se buscan los puntos


def puntos_verdes(frame: np.ndarray) -> List[Tuple[float, float]]:
    """Centros (px de la ventana) de los puntos verdes compactos del minimapa.

    El cartel de nombre también es verde pero está hecho de trazos finos: la
    erosión los borra y solo quedan los cuadrados.
    """
    x0, y0, w, h = ROI
    roi = frame[y0:y0 + h, x0:x0 + w]
    b, g, r = (roi[:, :, k].astype(int) for k in range(3))
    m = ((g > 120) & (g - r > 50) & (g - b > 75) & (r < 140) & (b < 160)).astype(np.uint8)   # oscuro (G≈154) o brillante (G≈245)
    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    if n - 1 > 12:
        return []
    out = []

    def agregar(px, py):
        px, py = px + x0, py + y0
        if math.hypot(px - CENTRO[0], py - CENTRO[1]) <= RADIO_PX:
            out.append((float(px), float(py)))

    for i in range(1, n):
        ancho, alto, area = st[i][2], st[i][3], st[i][4]
        if area < 3:
            continue
        if ancho <= 5 and alto <= 5:                      # un punto suelto
            if area >= 0.55 * ancho * alto:
                agregar(*cen[i])
        elif ancho <= 12 and alto <= 12 and area >= 12:   # varios pegados (dos cuadrados en diagonal)
            solo = (lab == i).astype(np.uint8)
            _, _, st2, cen2 = cv2.connectedComponentsWithStats(cv2.erode(solo, np.ones((2, 2), np.uint8)))
            for j in range(1, len(st2)):
                if st2[j][2] <= 4 and st2[j][3] <= 4:
                    agregar(*cen2[j])
    return out


def a_mundo(jugador: Tuple[int, int], punto: Tuple[float, float]) -> Tuple[int, int]:
    """Coordenadas del mapa de un punto del minimapa, dado dónde está el jugador."""
    return (round(jugador[0] + (punto[0] - CENTRO[0]) * UNIDADES_POR_PX),
            round(jugador[1] + (punto[1] - CENTRO[1]) * UNIDADES_POR_PX))


@dataclass
class Veta:
    id: int
    x: int
    y: int
    visto: float
    primero: float
    ausente: int = 0
    nombre: str = ""
    visitada: bool = False   # el bot ya fue (o lo intentó) hasta ella
    exacta: bool = False     # x, y salen del cartel y no del cálculo desde el minimapa
    intentos: int = 0        # veces que se pasó el mouse para leer su nombre


# Cuánto vale cada veta para elegir a cuál ir primero (por parte del nombre, sin mayúsculas ni tildes).
# 25/12/2026 (Mateo): SOLO Lágrima de Cielo. Ébano, Diamante, Oro Blanco, Cristal y las comunes NO sirven y no se van a buscar
# (valor 0). Una veta sin nombre leído («(nombre nuevo)») vale 1: se va a mirar, por si es una Lágrima.
VALORES = {"lagrima de cielo": 4}
# La tabla anterior (22/12), por si se vuelve a ella. Los tests de la lógica de prioridades la usan.
VALORES_TRES = {"lagrima de cielo": 4, "ebano": 3, "diamante": 2}
BONUS_POR_VALOR = 150.0   # unidades de mapa que «compensa» recorrer por cada punto de valor


def _plano(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower()


def valor_de(nombre: str, valores: Optional[Dict[str, float]] = None) -> float:
    """Valor de una veta por su nombre; 0 = no sirve (no se va). Sin nombre leído, 1."""
    if not nombre or nombre.startswith("("):
        return 1.0
    plano = _plano(nombre)
    for clave, valor in (VALORES if valores is None else valores).items():
        if _plano(clave) in plano:
            return float(valor)
    return 0.0


def elegir_veta(pendientes: List["Veta"], pos: Tuple[float, float], valores: Optional[Dict[str, float]] = None,
                bonus: float = BONUS_POR_VALOR) -> Optional["Veta"]:
    """La veta a la que conviene ir: puntaje = valor × bonus − distancia. Las de valor 0 no se eligen (None si no queda
    ninguna). Con valores iguales es la más cercana."""
    utiles = [v for v in pendientes if valor_de(v.nombre, valores) > 0]
    if not utiles:
        return None

    def puntaje(v: "Veta") -> float:
        return valor_de(v.nombre, valores) * bonus - ((v.x - pos[0]) ** 2 + (v.y - pos[1]) ** 2) ** 0.5
    return max(utiles, key=puntaje)
