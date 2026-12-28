"""Qué lugares alrededor de la roca están libres (diseño, sección 6).

Los nombres van apagados, así que a los vecinos se los reconoce porque se mueven: el que pica mueve el brazo y el que espera
respira, mientras el piso, la roca y la ventana del inventario quedan iguales. Se miran unos cuadros seguidos sin caminar."""
import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from core import vista

Pixel = Tuple[int, int]

PUNTOS = 16
RADIO = 50                   # px de la roca a los que se para el que pica (medido: 44 a 55)
RODEO = 95                   # px de la roca para dar la vuelta por afuera de los que pican
VENTANA = 12                 # medio lado de la caja que se mira en cada punto
CAMBIO = 18                  # niveles de gris
OCUPADO = 0.12               # fracción de la caja que se mueve. Medido: libre <= 0,09, con alguien >= 0,18
CAMINANDO = 0.30             # si se mueve todo, el que camina es uno y no se puede mirar
MI_CUERPO = 32               # px alrededor del personaje propio que no cuentan
ZONA = (130, 60, 620, 480)   # dónde se puede hacer clic en el piso sin tocar la interfaz


@dataclass
class Lugar:
    k: int
    punto: Pixel
    ocupado: bool
    mio: bool                # es donde está parado el personaje propio
    fraccion: float = 0.0    # cuánto se mueve la caja: lo que mira la IA (`core/ia_lugar.py`)


def movimiento(cuadros: Sequence[np.ndarray]) -> Optional[np.ndarray]:
    """1 = cambió en dos o más pasos de cuadro a cuadro. None: pocos cuadros, o se movió toda la imagen."""
    if len(cuadros) < 4:
        return None
    g = [cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (3, 3), 0) for f in cuadros]
    veces = sum((cv2.absdiff(a, b) > CAMBIO).astype(np.uint8) for a, b in zip(g, g[1:]))
    m = (veces >= 2).astype(np.uint8)
    return None if m[60:480, 130:620].mean() > CAMINANDO else m


def ocupacion(mapa: np.ndarray, p: Pixel, yo: Pixel = vista.YO) -> float:
    """Fracción de la caja de `p` que se mueve, sin el cuerpo propio. 1 si cae afuera de la imagen."""
    x, y = p
    caja = mapa[max(0, y - VENTANA):y + VENTANA, max(0, x - VENTANA):x + VENTANA]
    if not caja.size:
        return 1.0
    yy, xx = np.mgrid[max(0, y - VENTANA):max(0, y - VENTANA) + caja.shape[0], max(0, x - VENTANA):max(0, x - VENTANA) + caja.shape[1]]
    ajeno = np.hypot(xx - yo[0], yy - yo[1]) > MI_CUERPO
    return float((caja * ajeno).mean())


def ocupado(mapa: np.ndarray, p: Pixel, yo: Pixel = vista.YO) -> bool:
    return ocupacion(mapa, p, yo) >= OCUPADO


def _en(roca: Pixel, k: float, radio: float) -> Pixel:
    a = k * 2 * math.pi / PUNTOS
    return round(roca[0] + radio * math.cos(a)), round(roca[1] + radio * math.sin(a))


def anillo(mapa: np.ndarray, roca: Pixel, yo: Pixel = vista.YO) -> List[Lugar]:
    r = []
    for k in range(PUNTOS):
        p = _en(roca, k, RADIO)
        fr = ocupacion(mapa, p, yo)
        r.append(Lugar(k, p, fr >= OCUPADO, math.hypot(p[0] - yo[0], p[1] - yo[1]) < 30, fr))
    return r


def mi_k(roca: Pixel, yo: Pixel = vista.YO) -> int:
    """El punto del anillo al que se llega haciendo clic en la roca: el que queda de este lado."""
    return round(math.atan2(yo[1] - roca[1], yo[0] - roca[0]) * PUNTOS / (2 * math.pi)) % PUNTOS


def vecinos(lugares: List[Lugar]) -> int:
    """Cuántos hay pegados a la roca: cada uno tapa unos dos puntos seguidos."""
    oc = [l.ocupado for l in lugares]
    if all(oc):
        return PUNTOS // 2
    corte, n, seguidos = oc.index(False), 0, 0
    for i in range(1, PUNTOS + 1):
        if oc[(corte + i) % PUNTOS]:
            seguidos += 1
        else:
            n, seguidos = n + (seguidos + 1) // 2, 0
    return n


def _vuelta(a: int, b: int) -> int:
    """De a a b por el lado corto, en puntos (con signo)."""
    return (b - a + PUNTOS // 2) % PUNTOS - PUNTOS // 2


def elegir(lugares: List[Lugar], desde: int, probados=(), modelo=None) -> Optional[int]:
    """El punto libre más cercano, dando preferencia a los que también tienen libres los costados: ahí entra entero. El de al lado
    de uno probado no cuenta: son 20 px, es el mismo lugar. Con un `modelo` entrenado (`core/ia_lugar.py`), entre los libres el que
    más chances tiene de picar al primer clic, descontando la vuelta."""
    libres = {l.k for l in lugares if not l.ocupado and all(abs(_vuelta(p, l.k)) > 1 for p in probados)}
    if modelo is not None and libres:
        return modelo.mejor(lugares, desde, libres)
    anchos = {k for k in libres if not lugares[(k + 1) % PUNTOS].ocupado and not lugares[(k - 1) % PUNTOS].ocupado}
    return min(anchos or libres, key=lambda k: (abs(_vuelta(desde, k)), k), default=None)


def al_costado(roca: Pixel, lado: int, radio: float, yo: Pixel = vista.YO) -> Pixel:
    """Un paso corto (22 grados alrededor de la roca, unos 30 px) para el lado `lado` (+1 o -1), sin acercarse al que tapa."""
    a = math.atan2(yo[1] - roca[1], yo[0] - roca[0]) + lado * 2 * math.pi / PUNTOS
    x, y = roca[0] + radio * math.cos(a), roca[1] + radio * math.sin(a)
    return round(min(max(x, ZONA[0]), ZONA[2])), round(min(max(y, ZONA[1]), ZONA[3]))


def camino(mapa: np.ndarray, roca: Pixel, desde: int, hasta: int, yo: Pixel = vista.YO) -> Optional[List[Pixel]]:
    """Clics en el piso, en píxeles de este cuadro, para llegar al punto `hasta` sin atravesar la roca ni a los que pican: se va por
    afuera de a 45 grados. Prueba los dos sentidos. None: los dos están tapados."""
    corto = _vuelta(desde, hasta)
    largo = corto - PUNTOS if corto > 0 else corto + PUNTOS
    for giro in (corto, largo) if corto else (0,):
        pasos = max(1, math.ceil(abs(giro) / 2)) if giro else 0
        medio = [_en(roca, desde + giro * i / pasos, RODEO) for i in range(1, pasos + 1)]
        puntos = medio + [_en(roca, hasta, RADIO)]
        if all(ZONA[0] <= x <= ZONA[2] and ZONA[1] <= y <= ZONA[3] for x, y in puntos) and not any(ocupado(mapa, p, yo) for p in puntos):
            return puntos
    return None
