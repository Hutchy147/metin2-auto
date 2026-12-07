"""Lo que el minero ve y lo que decide, separados.

`leer` mira UN cuadro y devuelve una `Situacion` (qué hay a la vista); `decidir_refresco` es una tabla pura que, dada
la situación, dice qué hacer. Así cada transición se prueba con una captura real o con una situación armada a mano,
sin mouse ni cámara, y los errores por datos viejos (mirar donde estaba la roca antes de caminar) no se cuelan.

Eventos que emite el minero (todos van al diario, `eventos.csv`):
  veta_a_la_vista · veta_ausente · roca_vista · mob_cerca · giro_camara · clic · resultado · recogido · agotada
"""
import math
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple

import numpy as np

from core import vista

Punto = Tuple[int, int]
RADIO_CARTEL_PERSONAJE = 220      # px: un cartel de veta a menos de esto del personaje es «la veta»
RADIO_CARTEL_MOUSE = 70           # px: ídem respecto del mouse
BAJO_EL_CARTEL = 14               # px: la roca queda un poco más abajo del centro de su cartel


class Accion(Enum):
    SEGUIR = "seguir"             # la veta sigue: hacer clic en `punto`
    POSAR = "posar"               # hay una roca por forma: poner el mouse y confirmar el cartel
    GIRAR = "girar"               # puede estar tapada: otro ángulo de cámara
    ESPERAR = "esperar"           # hay un mob cerca y no se puede girar: esperar
    RENDIRSE = "rendirse"         # el mob no se va: no dar la veta por agotada, salir
    AUSENTE = "ausente"           # nada a la vista: una ausencia más (tres seguidas = agotada)


@dataclass
class Situacion:
    mouse: Optional[Punto] = None
    nombre_en_mouse: bool = False         # el cartel junto al mouse se lee como el nombre de una veta
    cartel_en_mouse: bool = False         # hay un cartel «Veta de …» cerca del mouse (se lee por color, aunque se pisen textos)
    cartel: Optional[Punto] = None        # el cartel de veta más cercano al personaje (si está a menos de 220 px)
    roca: Optional[Punto] = None          # la roca por forma estricta
    alguien_cerca: bool = False           # un mob a <250 px o un jugador casi encima

    @property
    def veta_en_el_mouse(self) -> bool:
        return self.nombre_en_mouse or self.cartel_en_mouse

    @property
    def roca_por_cartel(self) -> Optional[Punto]:
        return None if self.cartel is None else (self.cartel[0], self.cartel[1] + BAJO_EL_CARTEL)


def leer(frame: np.ndarray, centro: Punto = vista.YO, mouse: Optional[Punto] = None, radio_alguien: float = 250) -> Situacion:
    """La situación de un cuadro. Un solo lugar donde se interpreta la pantalla."""
    from core import minado          # (minado importa este módulo: se importa acá para evitar el ciclo)
    s = Situacion(mouse=mouse)
    if frame is None:
        return s
    if mouse is not None:
        s.nombre_en_mouse = minado.confirma_nombre(frame, mouse)
        et = minado.buscar_veta(frame, mouse)
        s.cartel_en_mouse = et is not None and math.hypot(et.centro[0] - mouse[0], et.centro[1] - mouse[1]) <= RADIO_CARTEL_MOUSE
    et = minado.buscar_veta(frame, centro)
    if et is not None and math.hypot(et.centro[0] - centro[0], et.centro[1] - centro[1]) <= RADIO_CARTEL_PERSONAJE:
        s.cartel = (int(et.centro[0]), int(et.centro[1]))
    s.roca = minado.buscar_roca(frame, centro)
    s.alguien_cerca = minado.Minero._alguien_cerca(frame, radio_alguien)
    return s


def decidir_refresco(s: Situacion, esperas_mob: int, max_esperas_mob: int, puede_girar: bool) -> Tuple[Accion, Optional[Punto]]:
    """Después de un intento de minado: ¿sigue la veta y dónde? Orden de prioridad:
    1) el mouse sigue sobre la veta; 2) hay un cartel de veta cerca del personaje (la roca se movió al caminar);
    3) hay una roca por forma; 4) algo cerca puede estar tapándola; 5) nada: ausente."""
    if s.veta_en_el_mouse and s.mouse is not None:
        return Accion.SEGUIR, s.mouse
    if s.roca_por_cartel is not None:
        return Accion.SEGUIR, s.roca_por_cartel
    if s.roca is not None:
        return Accion.POSAR, s.roca
    if s.alguien_cerca:
        if esperas_mob > max_esperas_mob:                     # `esperas_mob` ya cuenta esta vuelta
            return Accion.RENDIRSE, None
        return (Accion.GIRAR if puede_girar else Accion.ESPERAR), None
    return Accion.AUSENTE, None
