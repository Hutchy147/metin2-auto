"""El ítem de vida (Mateo, 23/12): el «Elixir del Sol (M)», que «rellena automáticamente tus HP» y contiene 3 000 000 HP. Está en
el inventario. El bot deja el mouse encima, así su cartel muestra la «Cantidad restante», y no toma pociones. Cuando se gasta,
desaparece del inventario, y vuelven las pociones rojas como siempre.

Es para una noche: se prende con `"item_hp": {"activo": true}` en config.json, y el bot lo apaga solo cuando el elixir se termina.
"""
import os
from typing import Optional, Tuple

import numpy as np

from core.config import TEMPLATES_DIR

PLANTILLA = os.path.join(TEMPLATES_DIR, "item_hp.png")      # el ícono del elixir en el inventario (35×30)
UMBRAL = 0.75                   # solo la botella: activo (con la aureola que gira) ≥ 0,93; apagado 1,0; las rojas ≤ 0,55
LEJOS = (150, 330)              # dónde llevar el mouse para mirar sin el cartel del elixir (el juego, lejos de las ventanas)
FALTAS = 3                      # miradas seguidas sin el elixir (inventario a la vista, en su página): se terminó. Mateo, 23/12: «en 15 segundos estamos muertos», que sean ~3 s

_plantilla = None
_mascara = None


def plantilla() -> np.ndarray:
    global _plantilla, _mascara
    if _plantilla is None:
        import cv2
        t = cv2.imread(PLANTILLA)
        if t is None:
            raise FileNotFoundError(PLANTILLA)
        # Activo, el elixir tiene una aureola blanca y lila que gira por el casillero: se compara solo la botella (lo que no es
        # fondo oscuro, un poco achicado para no tocar el borde).
        m = cv2.erode((t.max(axis=2) > 50).astype(np.uint8), np.ones((3, 3), np.uint8))
        _plantilla, _mascara = t, cv2.merge([m * 255] * 3)
    return _plantilla


def buscar(frame, t: Optional[np.ndarray] = None) -> Optional[Tuple[int, int, int, int]]:
    """Dónde está el elixir (x, y, ancho, alto, en píxeles de la captura), o None."""
    import cv2
    if frame is None:
        return None
    if t is None:
        t, m = plantilla(), _mascara
    else:
        m = None
    if frame.shape[0] < t.shape[0] or frame.shape[1] < t.shape[1]:
        return None
    r = cv2.matchTemplate(frame, t, cv2.TM_CCOEFF_NORMED, mask=m)
    r[~np.isfinite(r)] = 0
    _, mejor, _, (x, y) = cv2.minMaxLoc(r)
    return (x, y, t.shape[1], t.shape[0]) if mejor >= UMBRAL else None


def inventario(frame) -> Optional[int]:
    """La página del inventario que se ve (0 = I), o None si está cerrado."""
    from core import tienda, ventanas
    p = ventanas.titulo(frame, "inventario") if frame is not None else None
    return tienda.pestana_activa(frame, p) if p else None


def pestana(frame, n: int = 0) -> Optional[Tuple[int, int]]:
    """Dónde hacer clic para pasar el inventario a la página `n` (0 = I), o None si está cerrado."""
    from core import tienda, ventanas
    p = ventanas.titulo(frame, "inventario") if frame is not None else None
    return (p[0] + tienda.INV_PESTANA[0] + tienda.PASO_PESTANA * n, p[1] + tienda.INV_PESTANA[1]) if p else None


def encima(caja: Tuple[int, int, int, int]) -> Tuple[int, int]:
    """Dónde dejar el mouse: en la esquina de abajo a la derecha del ícono. El cartel con la cantidad restante aparece igual, y
    la flecha tapa lo menos posible del ícono (si no, el bot dejaría de verlo)."""
    x, y, w, h = caja
    return x + w - 4, y + h - 4


class Seguimiento:
    """Cuenta las miradas sin el elixir. Solo cuentan las que tienen el inventario abierto en la página donde estaba: con el
    inventario cerrado o en otra página no se sabe, y no se da por terminado."""

    def __init__(self, faltas: int = FALTAS) -> None:
        self.faltas, self.sin = faltas, 0
        self.caja: Optional[Tuple[int, int, int, int]] = None
        self.pagina: Optional[int] = None
        self.ultimo = None

    def mirar(self, frame) -> str:
        """«esta»; «cerrado» (inventario cerrado); «otra_pagina»; «falta» (no se vio, todavía no alcanza); «terminado»."""
        c = buscar(frame)
        pag = inventario(frame)
        self.ultimo = frame
        if c:
            self.caja, self.sin = c, 0
            if pag is not None:
                self.pagina = pag
            return "esta"
        if pag is None:
            return "cerrado"
        if pag != (self.pagina if self.pagina is not None else 0):
            return "otra_pagina"                       # el elixir está en la I (o donde se lo vio): no se sabe
        self.sin += 1
        return "terminado" if self.sin >= self.faltas else "falta"
