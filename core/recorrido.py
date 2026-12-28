"""Qué canal sigue (reglas de Mateo, 12/12). No toca el juego: dice a dónde ir.

Se va de canal en canal. En el primero con una Lágrima se deja de recorrer y se la mina; mientras tanto se anotan las otras vetas de la
lista. Si ningún canal tiene Lágrima, se va al de la mejor anotada y se mina lo que sirva ahí. Al terminar se recorre de nuevo. Si en toda
la vuelta no hay nada que sirva, se va al canal 1 y se espera ahí hasta que aparezcan vetas."""
import math
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

RECORRER, COSECHAR, ESPERAR = "recorrer", "cosechar", "esperar"


class Nota(NamedTuple):
    prioridad: float
    tipo: str
    x: int
    y: int
    visto: float


class Recorrido:
    CERCA = 14.0                                           # u: la misma veta

    def __init__(self, canales: Sequence[int] = (1, 2, 3, 4, 5, 6), base: int = 1, vencen: float = 900.0, negra: float = 1200.0) -> None:
        self.canales, self.base, self.vencen, self.negra = tuple(canales), base, vencen, negra
        self.fase = RECORRER
        self.notas: Dict[int, List[Nota]] = {}
        self.vistos: set = set()
        self.fallados: set = set()
        self._negras: List[Tuple[int, int, int, float]] = []       # (canal, x, y, hasta): se fue a buscarla y no se pudo
        self._conocidas: Optional[List[Tuple[int, int]]] = None    # las que ya estaban al empezar a esperar
        self.de_notas = False       # se cosecha con la vuelta entera vista (no porque apareció una Lágrima a mitad)
        self.mino = False           # ya se picó algo en esta cosecha

    @property
    def solo_lagrima(self) -> bool:
        return self.fase != COSECHAR

    def eligio_lagrima(self) -> None:
        """Se deja de recorrer. Cuando termine se mina lo que sirva en ese canal y se empieza otra vuelta."""
        self.fase, self.de_notas, self.mino = COSECHAR, False, False

    def picando(self) -> None:
        self.mino = True

    def descartar(self, canal: Optional[int], x: int, y: int, ahora: float) -> None:
        if canal is not None:
            self._negras = [n for n in self._negras if n[3] > ahora] + [(canal, x, y, ahora + self.negra)]

    def _sirve(self, canal: int, x: int, y: int, ahora: float) -> bool:
        return not any(c == canal and ahora < h and math.hypot(nx - x, ny - y) <= self.CERCA for c, nx, ny, h in self._negras)

    def leido(self, canal: int, ahora: float, sirven: Sequence[Tuple[float, str, int, int]], todas: Sequence[Tuple[int, int]]) -> Optional[int]:
        """Se miró `canal` entero y no hay nada que minar en esta fase. `sirven`: (prioridad, tipo, x, y) de las de la lista; `todas`: dónde hay
        una veta, sirva o no. Devuelve el canal al que ir, o None para quedarse."""
        self.notas[canal] = [Nota(p, t, x, y, ahora) for p, t, x, y in sirven if self._sirve(canal, x, y, ahora)]
        if self.fase == ESPERAR:
            if canal != self.base and self.base not in self.fallados:
                return self.base
            if self._conocidas is None:
                self._conocidas = list(todas)
                if not self.notas[canal]:
                    return None
            elif all(any(math.hypot(a - x, b - y) <= self.CERCA for a, b in self._conocidas) for x, y in todas):
                return None
        if self.fase == COSECHAR and self.de_notas and not self.mino and not self.notas[canal]:
            otra = self._mejor(ahora, sin=canal)           # 15/12 06:56: la veta ya no estaba (la terminó otro) y se daba otra
            if otra is not None:                           # vuelta entera con un Diamante anotado hacía 3 min: a la siguiente
                return otra
        if self.fase != RECORRER:                          # salieron vetas nuevas, o terminó de minar: otra vuelta
            self.fase, self.vistos, self.fallados = RECORRER, set(), set()
        self.vistos.add(canal)
        return self._proximo(canal, ahora)

    def fallo(self, canal: int, destino: int, ahora: float) -> Optional[int]:
        """No se pudo entrar a `destino` (lleno, error): se saltea en esta vuelta."""
        self.fallados.add(destino)
        if self.fase == COSECHAR:
            self.fase = RECORRER
        return self._proximo(canal, ahora)

    def _proximo(self, canal: int, ahora: float) -> Optional[int]:
        i = self.canales.index(canal) if canal in self.canales else -1
        for k in range(1, len(self.canales) + 1):
            c = self.canales[(i + k) % len(self.canales)]
            if c not in self.vistos and c not in self.fallados:
                return c
        c = self._mejor(ahora)
        if c is not None:
            self.fase, self.de_notas, self.mino = COSECHAR, True, False
            return None if c == canal else c
        self.fase, self._conocidas = ESPERAR, None
        return None if canal == self.base or self.base in self.fallados else self.base

    def _mejor(self, ahora: float, sin: Optional[int] = None) -> Optional[int]:
        """El canal de la mejor anotada que no venció (a igual prioridad, la vista hace menos)."""
        mejores = [(n.prioridad, n.visto, c) for c, notas in self.notas.items() if c not in self.fallados and c != sin
                   for n in notas if ahora - n.visto <= self.vencen]
        return max(mejores)[2] if mejores else None
