"""Leer la ventana «Rompecabezas de pez» en la pantalla del juego (800×600). Medido en las capturas de Mateo del 27/12/2026.

`leer(frame, mouse)` devuelve una `Lectura` o None si la ventana no está abierta en el tablero. Todo se ubica desde el título, así que
la ventana puede estar en cualquier lado. La ficha en la mano cuelga del mouse por el centro de su celda (0, 0) y cada una tiene su
color: alcanza con mirar el color debajo del mouse. Mientras hay una ficha en la mano, el ícono de la caja se ve sin brillo."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from core import puzzle_pesca as P

DIR = Path(__file__).resolve().parent.parent / "core_templates" / "puzzle_pesca"
Punto = Tuple[int, int]

# Desde la esquina de arriba a la izquierda de la plantilla del título («Rompecabezas de pez»)
CELDA0, PASO = (-62, 43), 32           # centro de la celda (0, 0) y distancia entre celdas
CANTIDAD = (69, 177)                   # esquina del rótulo «Cantidad»: solo está en el tablero, no en la ayuda
CAJA, CAJA_LUJO = (152, 121), (152, 70)
AFUERA = (-20, 235)                    # debajo de la ventana: una ficha en la mano se ve entera y no tapa el tablero
QUIETO = (-30, 188)                    # sobre «Ayuda»: ahí el mouse no tapa el tablero ni abre el cartelito de la caja
LUGAR = (352, 203)                     # donde abre siempre (800×600): ahí la ficha en la mano no tapa la caja ni «Cantidad»
TITULO = (45, 8)                       # de dónde agarrarla para moverla
UMBRAL = 0.88
DIALOGOS = ("utilizar", "anadir", "soltar")
ZONA_CARTEL, ZONA_OK = (285, 264, 515, 300), (365, 300, 435, 338)      # en la pantalla de 800×600
CENTRO_DIALOGO = {"soltar": 15}         # del centro de la plantilla al centro del cartel (esa plantilla no está centrada)

# HSV de OpenCV (tono 0-179) del centro de cada ficha. La de lujo no se vio todavía: no está, y el bot frena si aparece un color nuevo.
TONOS: Dict[str, Tuple[int, int]] = {"rojo": (0, 9), "naranja": (12, 20), "amarillo": (23, 32), "verde": (50, 70), "celeste": (85, 95),
                                     "azul": (100, 118)}
_t: Dict[str, Optional[np.ndarray]] = {}
_ultimo: Optional[Punto] = None            # dónde estaba la ventana la última vez


@dataclass
class Lectura:
    origen: Punto
    dialogo: Optional[str] = None            # "utilizar", "anadir", "soltar", "ok" o None
    boton: Optional[Punto] = None            # el «Sí» (o el OK) de ese cartel
    no: Optional[Punto] = None
    celdas: List[List[Optional[str]]] = field(default_factory=list)      # [fila][columna]: color, None vacía, "?" no se sabe
    caja: str = "?"                          # "lista", "en_mano", "vacia" o "?"
    pieza: Optional[str] = None              # color de la ficha en la mano, "?" si no se reconoce; None sin ficha

    @property
    def tablero(self) -> Optional[int]:
        """Máscara de celdas llenas, o None si algo tapa el tablero (un cartel, la ficha, el cartelito de la caja)."""
        if self.dialogo or self.caja == "en_mano" or any(c == "?" for fila in self.celdas for c in fila):
            return None
        return sum(P.bit(c, f) for f, fila in enumerate(self.celdas) for c, v in enumerate(fila) if v)

    def punto(self, columna: int, fila: int) -> Punto:
        return self.origen[0] + CELDA0[0] + PASO * columna, self.origen[1] + CELDA0[1] + PASO * fila

    def desde(self, d: Punto) -> Punto:
        return self.origen[0] + d[0], self.origen[1] + d[1]


def plantilla(nombre: str) -> Optional[np.ndarray]:
    if nombre not in _t:
        ruta = DIR / f"{nombre}.png"
        _t[nombre] = cv2.imdecode(np.fromfile(str(ruta), np.uint8), cv2.IMREAD_COLOR) if ruta.exists() else None
    return _t[nombre]


def buscar(frame, nombre: str, zona: Optional[Tuple[int, int, int, int]] = None, umbral: float = UMBRAL) -> Optional[Punto]:
    """Esquina de la plantilla en el cuadro (o en la zona x0, y0, x1, y1), o None."""
    t = plantilla(nombre)
    x0, y0, x1, y1 = zona or (0, 0, frame.shape[1], frame.shape[0])
    x0, y0 = max(0, x0), max(0, y0)
    sub = frame[y0:max(y0, y1), x0:max(x0, x1)]
    if t is None or sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
        return None
    _, mx, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED))
    return (x0 + lx, y0 + ly) if mx >= umbral else None


def centro(nombre: str, p: Punto) -> Punto:
    t = plantilla(nombre)
    return p[0] + t.shape[1] // 2, p[1] + t.shape[0] // 2


def color(frame, x: int, y: int, r: int = 5) -> Optional[str]:
    """Color de ficha alrededor de (x, y); None = fondo oscuro del tablero; "?" = otra cosa (sombra gris, ficha oscurecida, algo tapa)."""
    sub = frame[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1]
    if sub.size == 0:
        return "?"
    b, g, r_ = (int(v) for v in np.median(sub.reshape(-1, 3), axis=0))
    h, s, v = (int(k) for k in cv2.cvtColor(np.uint8([[[b, g, r_]]]), cv2.COLOR_BGR2HSV)[0, 0])
    if v < 60:
        return None
    if v < 200 or s < 130:
        return "?"
    return next((n for n, (a, z) in TONOS.items() if a <= h <= z or (n == "rojo" and h >= 172)), "?")


def _caja(frame, p: Punto) -> str:
    """El ícono de la caja: el borde del recuadro brilla (violeta claro) si se puede abrir y es casi negro con una ficha en la mano."""
    x, y = p
    sub = frame[y - 17:y + 18, x - 17:x + 18]
    if sub.shape[:2] != (35, 35):
        return "?"
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    tapa = int(((hsv[..., 0] > 26) & (hsv[..., 0] < 40) & (hsv[..., 1] > 130) & (hsv[..., 2] > 150)).sum())     # tapa amarilla
    if tapa < 25:
        return "vacia" if float(np.median(hsv[8:27, 8:27, 2])) < 40 else "?"
    brillo = int(((sub.min(axis=2) > 130) & (sub[..., 0] > 170)).sum())
    return "lista" if brillo > 150 else "en_mano"


def leer(frame, mouse: Optional[Punto] = None) -> Optional[Lectura]:
    if not isinstance(frame, np.ndarray) or frame.ndim != 3:
        return None
    global _ultimo
    o = _ultimo and buscar(frame, "titulo", (_ultimo[0] - 2, _ultimo[1] - 2, _ultimo[0] + 99, _ultimo[1] + 15))
    o = o or buscar(frame, "titulo")                       # primero donde estaba: mirar toda la pantalla es lo más lento
    if o is None:
        return None
    _ultimo = o
    cx, cy = o[0] + CANTIDAD[0], o[1] + CANTIDAD[1]
    if buscar(frame, "cantidad", (cx - 3, cy - 3, cx + 50, cy + 18), 0.8) is None \
            and not (mouse and color(frame, *mouse) in P.PIEZAS and forma_visible(frame, color(frame, *mouse), mouse)):   # la ficha lo tapa
        return None                                        # la ayuda («Empezar») u otra cosa
    l = Lectura(o)
    fijo = frame.shape[:2] == (600, 800)                   # los carteles salen en el centro de la pantalla, aunque la ventana esté corrida
    zona = (o[0] - 66, o[1] + 66, o[0] + 136, o[1] + 98)    # el renglón del texto del cartel
    for d in DIALOGOS:
        p = buscar(frame, d, zona) or (buscar(frame, d, ZONA_CARTEL) if fijo else None)
        if p:
            c = centro(d, p)
            x = c[0] + CENTRO_DIALOGO.get(d, 0)
            l.dialogo, l.boton, l.no = d, (x - 40, c[1] + 30), (x + 40, c[1] + 30)
            return l
    p = buscar(frame, "ok", (o[0] + 24, o[1] + 104, o[0] + 74, o[1] + 134), 0.8) or (buscar(frame, "ok", ZONA_OK, 0.8) if fijo else None)
    if p:
        l.dialogo, l.boton = "ok", centro("ok", p)
        return l
    l.celdas = [[color(frame, *l.punto(c, f)) for c in range(P.COLUMNAS)] for f in range(P.FILAS)]
    l.caja = _caja(frame, l.desde(CAJA))
    if l.caja == "en_mano":
        l.pieza = (color(frame, *mouse) or "?") if mouse else "?"
    return l


def forma_visible(frame, pieza: str, mouse: Punto) -> bool:
    """¿Se ve en el cuadro la ficha entera, colgada del mouse? Confirma el color leído (con el mouse en movimiento puede engañar)."""
    return all(color(frame, mouse[0] + PASO * x, mouse[1] + PASO * y) == pieza for x, y in P.PIEZAS[pieza])


def pilas_en_inventario(frame) -> List[Punto]:
    """Centro de cada pila de cajas comunes a la vista en el inventario, sin la que está en uso (el juego la pinta de rojo)."""
    t = plantilla("caja_inventario")
    if t is None:
        return []
    x0 = 625                                               # el inventario vive a la derecha
    m = cv2.matchTemplate(frame[:, x0:], t, cv2.TM_CCOEFF_NORMED)
    salida: List[Punto] = []
    while True:
        _, mx, _, (x, y) = cv2.minMaxLoc(m)
        if mx < 0.65:                                      # medido: pilas 0,78 a 1,00 (con el brillo de lo recién pescado), el resto ≤ 0,42
            return sorted(salida, key=lambda p: (p[1], p[0]))
        c = (x0 + x + t.shape[1] // 2, y + t.shape[0] // 2 + 4)
        b, g, r = (int(v) for v in np.median(frame[c[1] - 8:c[1] - 3, c[0] - 5:c[0] + 6].reshape(-1, 3), axis=0))
        if g > r - 10:                                     # tapa amarilla verdosa; en la que está en uso gana el rojo
            salida.append(c)
        m[max(0, y - 12):y + 13, max(0, x - 12):x + 13] = -1
