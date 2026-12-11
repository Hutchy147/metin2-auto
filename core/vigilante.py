"""Vigilante de canales: decide cuándo cambiar de canal y a cuál, para encontrar lágrima de cielo.

Decisión de Mateo (07/12/2026): en cada canal se lee el minimapa (el nombre sale al pasar el mouse por el punto). Si hay
lágrima se mina. Si solo hay otras vetas que sirven (ébano, diamante, oro blanco) se anotan y se sigue con el canal
siguiente. Si se recorrieron todos los canales sin lágrima, se vuelve al canal de la mejor veta anotada y se cosecha
todo lo que sirva; terminada la cosecha se empieza otra vuelta.

Este módulo no toca el juego: devuelve a qué canal ir. Lo conecta el bucle del radar."""
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from core.radar import VALORES, valor_de

BUSCAR, COSECHAR, ESPERAR = "buscar", "cosechar", "esperar"


@dataclass
class Nota:
    nombre: str
    x: int
    y: int
    visto: float
    valor: float


class Vigilante:
    def __init__(self, canales: Sequence[int] = (1, 2, 3, 4, 5, 6), vencen: float = 15 * 60.0, lectura: float = 14.0,
                 valores: Optional[Dict[str, float]] = None) -> None:
        self.canales = tuple(canales)
        self.vencen, self.lectura, self.valores = vencen, lectura, valores
        self.lectura_vacia = min(lectura, 8.0)
        self.canal: Optional[int] = None
        self.fase = BUSCAR
        self.llegada = float("-inf")
        self.notas: Dict[int, List[Nota]] = {c: [] for c in self.canales}
        self.vistos: set = set()
        self.fallados: set = set()
        self.negras: List[Tuple[int, int, int, float]] = []       # (canal, x, y, vence): vetas que ya no estaban
        # Las vetas salen en oleadas (todos los canales a la vez, cada ~60 min; 11/12). Tras una vuelta sin ninguna veta
        # se espera en el canal mirando el minimapa: apenas aparece una se sigue buscando (Mateo, 11/12).
        self.esperar_oleada: Optional[Callable[[float], float]] = None    # ahora -> hasta cuándo esperar como mucho
        self.vuelta_con_vetas = False
        self.espera_hasta = 0.0

    # -- valores -----------------------------------------------------------------------------

    def valor(self, nombre: str) -> float:
        return valor_de(nombre, self.valores)

    def es_top(self, nombre: str) -> bool:
        """La mejor de la lista (lágrima de cielo): la única que se mina de inmediato mientras se busca."""
        return self.valor(nombre) >= max((self.valores or VALORES).values())

    # -- estado ------------------------------------------------------------------------------

    def llego(self, canal: int, ahora: float) -> None:
        """Se terminó de entrar a `canal`: lo que había anotado ahí se vuelve a leer en vivo."""
        self.canal, self.llegada = canal, ahora
        self.notas[canal] = []

    def anotar(self, nombre: str, x: int, y: int, ahora: float) -> None:
        """Una veta que sirve vista en el canal actual."""
        if self.canal is None or self.valor(nombre) <= 0:
            return
        if any(c == self.canal and abs(nx - x) + abs(ny - y) <= 24 and ahora < vence for c, nx, ny, vence in self.negras):
            return                                       # ya se fue a verla y no estaba: no se vuelve a anotar un rato
        lista = self.notas[self.canal]
        if not any(n.nombre == nombre and abs(n.x - x) + abs(n.y - y) <= 24 for n in lista):
            lista.append(Nota(nombre, x, y, ahora, self.valor(nombre)))

    def descartar(self, canal: int, x: int, y: int, ahora: float, ttl: float = 20 * 60.0) -> None:
        """La veta no estaba al llegar: se borra la nota y se la deja en lista negra `ttl` s, para no volver por ella."""
        self.notas[canal] = [n for n in self.notas[canal] if abs(n.x - x) + abs(n.y - y) > 24]
        self.negras = [t for t in self.negras if t[3] > ahora] + [(canal, x, y, ahora + ttl)]

    def vigentes(self, canal: int, ahora: float) -> List[Nota]:
        return [n for n in self.notas[canal] if ahora - n.visto <= self.vencen]

    def mejor(self, ahora: float) -> Optional[Tuple[int, Nota]]:
        """(canal, nota) de la mejor veta anotada que no venció; a igual valor, la más reciente."""
        c = [(n.valor, n.visto, canal, n) for canal in self.canales if canal not in self.fallados
             for n in self.vigentes(canal, ahora)]
        if not c:
            return None
        _, _, canal, nota = max(c, key=lambda t: (t[0], t[1]))
        return canal, nota

    def lectura_lista(self, ahora: float, sin_leer: int, n_vetas: int = 1) -> bool:
        """Pasó el tiempo de lectura del minimapa y no queda ningún punto sin nombre."""
        espera = ahora - self.llegada
        if n_vetas == 0 and espera >= self.lectura_vacia:        # canal sin ningún punto: no hace falta esperar los 14 s enteros
            return True
        return espera >= self.lectura and (sin_leer == 0 or espera >= 5 * self.lectura)   # tope: una que no se lee no traba

    def fallo(self, canal: int) -> None:
        """No se pudo entrar a ese canal (lleno, error): se saltea en esta vuelta."""
        self.fallados.add(canal)

    def _siguiente(self, desde: Optional[int]) -> Optional[int]:
        orden = list(self.canales)
        i = orden.index(desde) if desde in orden else -1
        for k in range(1, len(orden) + 1):
            c = orden[(i + k) % len(orden)]
            if c not in self.vistos and c not in self.fallados:
                return c
        return None

    def proximo(self, ahora: float, hay_vetas: bool = True) -> Optional[int]:
        """Se llama cuando el canal actual ya no da trabajo (lectura lista, nada pendiente). `hay_vetas`: si en el
        minimapa de este canal se ve alguna veta, sirva o no. Devuelve el canal al que ir, o None si hay que quedarse
        (cosechando, o esperando la próxima oleada)."""
        if self.canal is None:
            self.vistos = set()
            return self._siguiente(None)
        if self.fase == ESPERAR:
            if not hay_vetas and ahora < self.espera_hasta:
                return None
            self.fase, self.vistos, self.fallados, self.vuelta_con_vetas = BUSCAR, {self.canal}, set(), hay_vetas
            return self._siguiente(self.canal)
        if hay_vetas:
            self.vuelta_con_vetas = True
        if self.fase == COSECHAR:                      # terminó la cosecha: otra vuelta desde acá
            self.fase, self.vistos, self.fallados, self.vuelta_con_vetas = BUSCAR, {self.canal}, set(), False
            return self._siguiente(self.canal)
        self.vistos.add(self.canal)
        sig = self._siguiente(self.canal)
        if sig is not None:
            return sig
        m = self.mejor(ahora)                          # vuelta completa sin lágrima
        if m is not None:
            self.fase = COSECHAR
            return None if m[0] == self.canal else m[0]
        if not self.vuelta_con_vetas and self.esperar_oleada is not None:   # vuelta entera sin ninguna veta: entre oleadas
            self.fase, self.espera_hasta = ESPERAR, self.esperar_oleada(ahora)
            return None
        self.vistos, self.fallados, self.vuelta_con_vetas = {self.canal}, set(), False
        return self._siguiente(self.canal)
