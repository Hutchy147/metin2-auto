"""¿Le están pegando? Por la vida, no por los nombres (van apagados y los mobs solo muestran el suyo con el mouse encima).

Prueba del 11/12 en la 3060: en el CH5 un mob de nivel 78 y otros 5 le pegaban parada en el punto medio. Se quedó
quieta tomando pociones y arrancó el cambio de canal, que tiene 10 s de cuenta regresiva con el personaje todavía en el
mapa: murió dos veces. Con golpes, primero se aleja corriendo y recién con la vida quieta cambia de canal."""
import math
import threading
import time
from collections import deque
from typing import Callable, Iterable, Optional, Tuple

MIN_LECTURA = 0.08          # menos que esto, en menús o pantallas de carga, son lecturas falsas (salían 2-4 % de a 3)


class Golpes:
    def __init__(self, ventana: float = 8.0, reloj: Callable[[], float] = time.monotonic) -> None:
        self.ventana, self.reloj = ventana, reloj
        self._vida: deque = deque()
        self._lock = threading.Lock()

    def registrar(self, hp: Optional[float]) -> None:
        if hp is None or hp < MIN_LECTURA:
            return
        ahora = self.reloj()
        with self._lock:
            self._vida.append((ahora, float(hp)))
            while self._vida and ahora - self._vida[0][0] > 60.0:
                self._vida.popleft()

    def caida(self, segundos: Optional[float] = None) -> float:
        """La mayor bajada de vida (de un valor a otro posterior) en los últimos `segundos`. Las pociones la suben, así
        que se mide de cada máximo a lo que viene después, no del primero al último."""
        desde = self.reloj() - (self.ventana if segundos is None else segundos)
        with self._lock:
            vals = [hp for t, hp in self._vida if t >= desde]
        mejor, techo = 0.0, None
        for hp in vals:
            techo = hp if techo is None else max(techo, hp)
            mejor = max(mejor, techo - hp)
        return mejor

    def olvidar(self) -> None:
        """Tras escaparse: los golpes de antes ya no cuentan (si no, la misma bajada la volvía a hacer huir)."""
        with self._lock:
            self._vida.clear()

    def bajo_ataque(self, umbral: float = 0.25) -> bool:
        return self.caida() >= umbral

    def calma(self, segundos: float = 6.0, umbral: float = 0.08) -> bool:
        """Sin golpes en los últimos `segundos` (y con lecturas que lo confirmen)."""
        desde = self.reloj() - segundos
        with self._lock:
            hay = sum(1 for t, _ in self._vida if t >= desde) >= 3
        return hay and self.caida(segundos) < umbral


def elegir_refugio(pos: Tuple[float, float], pisables: Iterable[Tuple[float, float]],
                   prohibida: Callable[[float, float], object], lejos: Tuple[float, float] = (25.0, 45.0),
                   evitar: Optional[Tuple[float, float]] = None) -> Optional[Tuple[float, float]]:
    """Un punto pisado antes, a 25-45 unidades, fuera de zonas prohibidas. Si se sabe de dónde vienen los golpes
    (`evitar`), el que más se aleja de ahí; si no, el más cercano dentro del anillo (llega antes)."""
    candidatos = [(x, y) for x, y in pisables
                  if lejos[0] <= math.hypot(x - pos[0], y - pos[1]) <= lejos[1] and not prohibida(x, y)]
    if not candidatos:
        return None
    if evitar is not None:
        return max(candidatos, key=lambda p: math.hypot(p[0] - evitar[0], p[1] - evitar[1]))
    return min(candidatos, key=lambda p: math.hypot(p[0] - pos[0], p[1] - pos[1]))
