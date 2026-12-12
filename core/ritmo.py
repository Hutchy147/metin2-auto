"""Ritmo de una sesión de minado: cuánto tarda en reaccionar, dónde cae cada clic y cuándo descansa. Puro: el azar se inyecta."""
import math
import random
from typing import Optional, Tuple


class Ritmo:
    """Los descansos se toman solo entre vetas y cuentan el trabajo de corrido: esperar una oleada en el punto medio ya es descansar."""

    def __init__(self, rng=random, *, turno: float = 5400.0, descanso: Tuple[float, float] = (300.0, 720.0), ocio: float = 300.0) -> None:
        self.rng, self.turno, self.descanso, self.ocio = rng, turno, descanso, ocio
        self._desde: Optional[float] = None                # cuándo empezó a trabajar de corrido
        self._ultimo = float("-inf")                       # última vez que trabajó
        self._este_turno = turno
        self.hasta = float("-inf")                         # fin del descanso en curso

    def _tarda(self, medio: float, tope: float) -> float:
        """Casi siempre cerca de `medio`, a veces bastante más: así se reparten los tiempos de reacción."""
        return min(tope, medio * math.exp(self.rng.gauss(0.0, 0.45)))

    def reaccion(self) -> float:
        """s entre que aparece una veta y que sale a buscarla."""
        return self._tarda(1.2, 4.0)

    def entre_intentos(self) -> float:
        """s entre que termina un intento y el clic siguiente; una de cada veinte veces se distrae."""
        return self.rng.uniform(3.0, 6.0) if self.rng.random() < 0.05 else self._tarda(0.7, 2.5)

    def clic(self, p: Tuple[int, int], radio: int = 6) -> Tuple[int, int]:
        a, r = self.rng.uniform(0, 2 * math.pi), radio * math.sqrt(self.rng.random())
        return round(p[0] + r * math.cos(a)), round(p[1] + r * math.sin(a))

    def trabaja(self, ahora: float) -> None:
        if self._desde is None or ahora - self._ultimo >= self.ocio:
            self._desde, self._este_turno = ahora, self.turno * self.rng.uniform(0.8, 1.2)
        self._ultimo = ahora

    def toca_descanso(self, ahora: float) -> bool:
        """Entre vetas. True una sola vez, cuando empieza el descanso."""
        if self.turno <= 0 or self._desde is None or ahora - self._ultimo >= self.ocio or ahora - self._desde < self._este_turno:
            return False
        self._desde, self.hasta = None, ahora + self.rng.uniform(*self.descanso)
        return True

    def descansando(self, ahora: float) -> bool:
        return ahora < self.hasta

    def cortar(self) -> None:
        self.hasta = float("-inf")
