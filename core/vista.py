"""Detector de mobs y jugadores en la vista 3D, por el color del nombre sobre la cabeza.

Cada personaje lleva «Lv NN» en verde fijo (152,255,51) y, a la derecha, el nombre:
rojo (235,22,9) para un monstruo; cualquier otro color es un jugador (o un NPC). El
minimapa alejado no muestra mobs ni jugadores, así que esto sale del cuadro completo.

- mob: «Lv» verde + nombre rojo. Si el nivel quedó fuera de la pantalla (nombre cortado
  en el borde), se cuenta igual cuando el rojo es un nombre largo.
- desconocido: «Lv» verde con otro texto a la derecha que no es rojo (posible jugador).
  El color del nombre de otros jugadores todavía no está medido: se devuelve aparte.
- Un nombre o un «Lv» que asoma por el borde de un panel del HUD (el resto queda tapado) se cuenta
  igual: el nombre rojo como mob; el «Lv» suelto como mob si asoma una letra roja, si no como desconocido.
- propio: el «Lv» de FurryCrow, siempre cerca del centro de pantalla; no se cuenta.

No lee el número del nivel (`nivel` queda en None): para contar y para saber qué hay cerca
alcanza con saber dónde hay un nombre.
"""
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

VERDE_NIVEL = (51, 255, 152)     # BGR
ROJO_NOMBRE = (9, 22, 235)       # BGR
TOL_VERDE, TOL_ROJO = 22, 40
# zonas del HUD donde hay texto o íconos que no son personajes: (x0, y0, x1, y1)
HUD = [(0, 38, 125, 150),        # panel del grupo
       (185, 0, 615, 52),        # ventana del objetivo
       (655, 0, 800, 170),       # minimapa y su botonera
       (0, 530, 800, 600),       # barra de habilidades, vida y chat
       (755, 470, 800, 520)]     # botón de notas
CELESTE_CLASE = (255, 204, 0)    # BGR: «Caballeroso», el título propio (junto al «Lv»)
PROPIO = (285, 215, 365, 305)    # por dónde cae el «Lv» propio según el zoom de la cámara
YO = (400, 305)                  # cuerpo del personaje en pantalla
CUERPO_BAJO_NOMBRE = 40          # px de la etiqueta al centro del cuerpo del mob
RADIO_CERCA = 120                # px: «cerca» de mí


@dataclass
class Etiqueta:
    x: int                       # caja de toda la etiqueta («Lv» + nombre)
    y: int
    w: int
    h: int
    tipo: str                    # "mob" | "desconocido"
    con_nivel: bool = True
    nivel: Optional[int] = None

    @property
    def centro(self) -> Tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2

    @property
    def cuerpo(self) -> Tuple[float, float]:
        cx, cy = self.centro
        return cx, cy + CUERPO_BAJO_NOMBRE

    def distancia(self, desde: Tuple[float, float] = YO) -> float:
        cx, cy = self.cuerpo
        return math.hypot(cx - desde[0], cy - desde[1])


@dataclass
class Vista:
    mobs: List[Etiqueta] = field(default_factory=list)
    desconocidos: List[Etiqueta] = field(default_factory=list)
    propio: Optional[Tuple[int, int, int, int]] = None

    @property
    def cuenta(self) -> int:
        return len(self.mobs)

    def mobs_cerca(self, radio: float = RADIO_CERCA) -> List[Etiqueta]:
        return [m for m in self.mobs if m.distancia() <= radio]

    def hay_alguien_cerca(self, radio: float = RADIO_CERCA) -> bool:
        return bool(self.mobs_cerca(radio)) or any(d.distancia() <= radio for d in self.desconocidos)


def _mascara(frame: np.ndarray, bgr: Tuple[int, int, int], tol: int) -> np.ndarray:
    lo = np.array([max(0, c - tol) for c in bgr], np.uint8)
    hi = np.array([min(255, c + tol) for c in bgr], np.uint8)
    m = cv2.inRange(frame, lo, hi)
    for x0, y0, x1, y1 in HUD:
        m[y0:y1, x0:x1] = 0
    return m


def _pega_hud(x: int, y: int, w: int, h: int, margen: int = 8) -> bool:
    """La caja toca (o casi) una zona del HUD: el texto puede seguir debajo de ella, tapado."""
    return any(x < x1 + margen and x0 - margen < x + w and y < y1 + margen and y0 - margen < y + h
               for x0, y0, x1, y1 in HUD)


def _tinta(frame: np.ndarray, x: int, y: int, w: int, h: int) -> float:
    """Fracción de píxeles casi negros alrededor de una caja: el texto lleva contorno negro, un aro de color no."""
    reg = frame[max(0, y - 1):y + h + 1, max(0, x - 1):x + w + 1]
    return float((reg.max(axis=2) < 30).mean()) if reg.size else 0.0


def _cajas(mask: np.ndarray, kernel: Tuple[int, int]) -> List[Tuple[int, int, int, int]]:
    unida = cv2.dilate(mask, np.ones((kernel[1], kernel[0]), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(unida)
    return [tuple(int(v) for v in st[i][:4]) for i in range(1, n)]


def detectar(frame: np.ndarray) -> Vista:
    """Mobs y textos desconocidos del cuadro completo (800×600, BGR)."""
    vista = Vista()
    if frame is None or frame.ndim != 3:
        return vista
    h_img, w_img = frame.shape[:2]
    verde = _mascara(frame, VERDE_NIVEL, TOL_VERDE)
    rojo = _mascara(frame, ROJO_NOMBRE, TOL_ROJO)
    celeste = _mascara(frame, CELESTE_CLASE, 40)
    rojo_crudo = cv2.inRange(frame, np.array([max(0, c - TOL_ROJO) for c in ROJO_NOMBRE], np.uint8),
                             np.array([min(255, c + TOL_ROJO) for c in ROJO_NOMBRE], np.uint8))   # sin recortar el HUD
    brillo = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) > 170
    for x0, y0, x1, y1 in HUD:
        brillo[y0:y1, x0:x1] = False
    brillo &= verde == 0

    usados: List[Tuple[int, int, int, int]] = []
    for x, y, w, h in _cajas(verde, (9, 3)):
        if not (16 <= w <= 50 and 7 <= h <= 15):
            continue
        cx, cy = x + w / 2, y + h / 2
        x2 = min(w_img, x + w + 180)
        ya, yb = max(0, y - 2), min(h_img, y + h + 2)
        if (PROPIO[0] <= cx <= PROPIO[2] and PROPIO[1] <= cy <= PROPIO[3]
                and celeste[ya:yb, x + w:min(w_img, x + w + 90)].sum() > 255 * 8):
            vista.propio = (x, y, w, h)
            continue
        franja = rojo[ya:yb, x + w:x2]
        cols = np.nonzero(franja.sum(axis=0))[0]
        if franja.astype(bool).sum() >= 10 and cols.size:
            ancho = int(cols.max()) + 1
            caja = (x, y, w + 2 + ancho, h)
            vista.mobs.append(Etiqueta(*caja, tipo="mob"))
            usados.append(caja)
            continue
        otro = brillo[ya:yb, x + w:min(w_img, x + w + 150)]
        if otro.sum() >= 15:
            cols = np.nonzero(otro.any(axis=0))[0]
            caja = (x, y, w + 2 + int(cols.max()) + 1, h)
            vista.desconocidos.append(Etiqueta(*caja, tipo="desconocido"))
            usados.append(caja)
        elif _pega_hud(x, y, w, h):          # «Lv» suelto con el nombre tapado por el HUD
            caja = (x, y, w, h)
            asoma = rojo_crudo[ya:yb, x + w:min(w_img, x + w + 20)]      # ¿se alcanza a ver la primera letra roja?
            if int(asoma.astype(bool).sum()) >= 3:
                vista.mobs.append(Etiqueta(*caja, tipo="mob"))
            else:
                vista.desconocidos.append(Etiqueta(*caja, tipo="desconocido"))
            usados.append(caja)

    # Si el título propio cambió de color (hoy es el nombre del clan, no el celeste de «Caballeroso») el «Lv» propio no
    # se reconoce arriba y queda como «desconocido» pegado al centro: el bot se contaría a sí mismo como «alguien cerca».
    if vista.propio is None:
        propios = [e for e in vista.desconocidos
                   if PROPIO[0] <= e.x + 9 <= PROPIO[2] and PROPIO[1] <= e.y + e.h / 2 <= PROPIO[3] and e.distancia() <= 45]
        if propios:
            mio_ = min(propios, key=lambda e: e.distancia())
            vista.propio = (mio_.x, mio_.y, 18, mio_.h)
            vista.desconocidos.remove(mio_)

    # nombres rojos sin «Lv» (cortados en el borde de la pantalla): solo los largos, no el ícono del ítem
    # ni el aro rojo de selección que a veces pasa por encima de mi propio nombre
    px, py, pw, ph = vista.propio or (PROPIO[0], (PROPIO[1] + PROPIO[3]) // 2, 40, 10)
    mio = (px - 10, py - 28, px + 160, py + ph + 10)
    for x, y, w, h in _cajas(rojo, (15, 3)):
        if w < 45 and not (w >= 30 and _pega_hud(x, y, w, h)):     # corto: solo si el HUD le tapa el resto
            continue
        if not (6 <= h <= 15) or _tinta(frame, x, y, w, h) < 0.2:
            continue
        if x < mio[2] and mio[0] < x + w and y < mio[3] and mio[1] < y + h:
            continue
        if any(x < ux + uw and ux < x + w and y < uy + uh and uy < y + h for ux, uy, uw, uh in usados):
            continue
        vista.mobs.append(Etiqueta(x, y, w, h, tipo="mob", con_nivel=False))
    return vista
