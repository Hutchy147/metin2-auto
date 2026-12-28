"""Qué partes del área de caza son más tranquilas: cuántos enemigos se ven en cada lugar por donde pasa el personaje y dónde murió.

Lo aprende solo mientras caza (`Bot._area_loop`) y lo usa el revivir para correrse antes de volver a prender la autocaza (Mateo, 28/12:
«ver dónde está parado y si conviene moverlo»). Solo propone lugares por donde ya pasó: de Arañas 2 no hay mapa, así que un lugar
nunca pisado puede ser una pared. Queda en control/zonas_caza.json."""
import json
import logging
import math
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)
Punto = Tuple[float, float]

CELDA = 6.0                  # unidades del mapa
MEMORIA = 20                 # con tantas miradas, la nueva pesa 1/20: los enemigos cambian de lugar
MINIMO = 3                   # miradas para conocer una celda
CERCA = 9.0                  # hasta dónde se nota una celda o una muerte (sigma)
PESO_MUERTE = 2.0            # una muerte ahí vale como 2 enemigos más
OLVIDA_MUERTE_S = 24 * 3600.0
CAMINO = (12.0, 45.0)        # más cerca son los mismos enemigos; más lejos, demasiado camino
PESO_CAMINO = 0.03           # enemigos por unidad caminada
MARGEN = 5.0                 # lejos del borde del área: si no, sale enseguida


class Zonas:
    def __init__(self, ruta: Optional[str] = None, reloj: Callable[[], float] = time.time) -> None:
        self.ruta, self.reloj = ruta, reloj
        self.celdas: Dict[Tuple[int, int], List[float]] = {}      # celda → [miradas, x, y, enemigos], los tres últimos promediados
        self.muertes: List[Tuple[float, float, float]] = []
        self._guardado = float("-inf")
        self._cargar()

    def _cargar(self) -> None:
        if not self.ruta or not os.path.exists(self.ruta):
            return
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            self.celdas = {(int(a), int(b)): [float(v) for v in r] for a, b, *r in d["celdas"]}
            self.muertes = [(float(t), float(x), float(y)) for t, x, y in d["muertes"]]
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("Zonas: no pude leer %s; empiezo de cero.", self.ruta)
            self.celdas, self.muertes = {}, []

    def guardar(self, cada: float = 0.0) -> None:
        ahora = self.reloj()
        if not self.ruta or ahora - self._guardado < cada:
            return
        self._guardado = ahora
        d: Dict[str, Any] = {"celdas": [[*k, *(round(v, 2) for v in r)] for k, r in self.celdas.items()], "muertes": self.muertes}
        try:
            with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(self.ruta + ".tmp", self.ruta)
        except OSError:
            log.exception("Zonas: no pude guardar")

    def anotar(self, p: Punto, enemigos: int) -> None:
        c = self.celdas.setdefault((int(p[0] // CELDA), int(p[1] // CELDA)), [0.0, float(p[0]), float(p[1]), float(enemigos)])
        c[0] = min(c[0] + 1, MEMORIA)
        for i, v in enumerate((p[0], p[1], enemigos), 1):
            c[i] += (v - c[i]) / c[0]

    def murio(self, p: Punto) -> None:
        ahora = self.reloj()
        self.muertes = [m for m in self.muertes if ahora - m[0] < OLVIDA_MUERTE_S] + [(ahora, float(p[0]), float(p[1]))]
        self.guardar()

    def riesgo(self, p: Punto) -> float:
        """Enemigos que se suelen ver ahí, más lo que pesan las muertes cercanas."""
        suma = pesos = 0.0
        for n, x, y, e in self.celdas.values():
            w = n * math.exp(-((x - p[0]) ** 2 + (y - p[1]) ** 2) / (2 * CERCA ** 2))
            suma, pesos = suma + w * e, pesos + w
        ahora = self.reloj()
        cerca = sum(math.exp(-((x - p[0]) ** 2 + (y - p[1]) ** 2) / (2 * CERCA ** 2)) for t, x, y in self.muertes
                    if ahora - t < OLVIDA_MUERTE_S)
        return (suma / pesos if pesos > 1e-6 else 0.0) + PESO_MUERTE * cerca

    def elegir(self, area, desde: Punto) -> Optional[Punto]:
        """El lugar conocido más tranquilo a una distancia razonable, si es mejor que donde está; si no, None."""
        def costo(p: Punto) -> float:
            return self.riesgo(p) + PESO_CAMINO * math.hypot(p[0] - desde[0], p[1] - desde[1])
        opciones = [(x, y) for n, x, y, _e in self.celdas.values()
                    if n >= MINIMO and CAMINO[0] <= math.hypot(x - desde[0], y - desde[1]) <= CAMINO[1]
                    and area.x0 + MARGEN <= x <= area.x1 - MARGEN and area.y0 + MARGEN <= y <= area.y1 - MARGEN]
        mejor = min(opciones, key=costo, default=None)
        return mejor if mejor is not None and costo(mejor) < self.riesgo(desde) else None
