"""Filtro de la posición leída del minimapa: la lectura tiene ±1 u y a veces falla o salta.

- Rechaza saltos que el personaje no puede hacer (más que velocidad × tiempo × k + margen).
- Si la lectura falla mientras camina (W apretada), predice con el rumbo y la velocidad unos segundos.
- Pasado ese tiempo devuelve None: no se inventa una posición para siempre.
Puro: recibe todo por callables, se prueba sin el juego."""
import math
from typing import Callable, Optional, Tuple

Punto = Tuple[int, int]


class FiltroPos:
    def __init__(self, leer: Callable[[], Optional[Punto]], reloj: Callable[[], float],
                 w_apretada: Callable[[], bool], velocidad: Callable[[], float], rumbo: Callable[[], Optional[float]],
                 salto_k: float = 1.8, salto_margen: float = 3.0, prediccion_s: float = 2.5, max_rechazos: int = 3) -> None:
        self.leer_crudo, self.reloj = leer, reloj
        self.w_apretada, self.velocidad, self.rumbo = w_apretada, velocidad, rumbo
        self.salto_k, self.salto_margen, self.prediccion_s, self.max_rechazos = salto_k, salto_margen, prediccion_s, max_rechazos
        self.ultima: Optional[Tuple[Punto, float]] = None      # última lectura buena (posición, instante)
        self._rechazos = 0
        self.stats = {"rechazadas": 0, "predichas": 0}

    def reiniciar(self) -> None:
        self.ultima, self._rechazos = None, 0

    def leer(self) -> Optional[Punto]:
        p, t = self.leer_crudo(), self.reloj()
        v = self.velocidad()
        if p is not None:
            if self.ultima is not None and v > 0:
                (q, tq) = self.ultima
                tope = v * max(t - tq, 0.0) * self.salto_k + self.salto_margen
                if math.hypot(p[0] - q[0], p[1] - q[1]) > tope and self._rechazos < self.max_rechazos:
                    self._rechazos += 1                     # un salto imposible: se descarta, salvo que se repita (entonces es real)
                    self.stats["rechazadas"] += 1
                    return self._predecir(t) if self.w_apretada() else None
            self._rechazos = 0
            self.ultima = (p, t)
            return p
        return self._predecir(t)

    def _predecir(self, t: float) -> Optional[Punto]:
        r, v = self.rumbo(), self.velocidad()
        if self.ultima is None or r is None or v <= 0 or not self.w_apretada():
            return None
        (q, tq) = self.ultima
        dt = t - tq
        if dt > self.prediccion_s:
            return None
        self.stats["predichas"] += 1
        return int(round(q[0] + math.cos(r) * v * dt)), int(round(q[1] + math.sin(r) * v * dt))
