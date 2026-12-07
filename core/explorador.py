"""Recorre el interior de un mapa ya contorneado, en barridos paralelos (como una aspiradora robot).

El interior se saca del anillo que ya caminaste: lo que queda encerrado por celdas pisadas
(o zonas prohibidas) y no se pisó todavía. Los barridos son carriles horizontales separados
`carril` celdas, alternando el sentido; de cada carril se visitan los puntos pendientes cada
`paso` celdas. Un punto al que no se puede llegar (trabado, ruta prohibida) se salta y
queda anotado; no se reintenta.
"""
from collections import deque
from typing import Callable, Dict, List, Optional, Tuple

from core.mapa import Mapa, PISABLE, BLOQUEADA

Punto = Tuple[float, float]


def interior_encerrado(mapa: Mapa) -> Tuple[List[Tuple[int, int]], bool]:
    """(celdas del interior pendientes, fuga). `fuga` = el anillo tiene huecos y el 'interior' es casi todo."""
    if not mapa.celdas:
        return [], False
    xs = [c[0] for c in mapa.celdas]
    ys = [c[1] for c in mapa.celdas]
    x0, x1, y0, y1 = min(xs) - 2, max(xs) + 2, min(ys) - 2, max(ys) + 2
    c = mapa.celda

    def libre(cx: int, cy: int) -> bool:
        if mapa.celdas.get((cx, cy)) in (PISABLE, BLOQUEADA):
            return False
        return not mapa.en_zona_prohibida(cx * c + c // 2, cy * c + c // 2)

    fuera, cola = set(), deque([(x0, y0)])
    fuera.add((x0, y0))
    while cola:
        cx, cy = cola.popleft()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if x0 <= nx <= x1 and y0 <= ny <= y1 and (nx, ny) not in fuera and libre(nx, ny):
                fuera.add((nx, ny))
                cola.append((nx, ny))
    dentro = [(cx, cy) for cy in range(y0, y1 + 1) for cx in range(x0, x1 + 1)
              if libre(cx, cy) and (cx, cy) not in fuera]
    total = (x1 - x0 + 1) * (y1 - y0 + 1)
    return dentro, (not dentro) or len(dentro) > 0.8 * total


def puntos_de_barrido(celdas: List[Tuple[int, int]], celda: int, carril: int = 2, paso: int = 3) -> List[Punto]:
    """Puntos (en unidades del mapa) ordenados por carriles alternando el sentido."""
    carriles: Dict[int, List[int]] = {}
    for cx, cy in celdas:
        carriles.setdefault(cy // carril, []).append(cx)
    out: List[Punto] = []
    for k, (idx, cxs) in enumerate(sorted(carriles.items())):
        cxs = sorted(set(cxs), reverse=bool(k % 2))
        ultimo: Optional[int] = None
        for cx in cxs:
            if ultimo is None or abs(cx - ultimo) >= paso:
                out.append((cx * celda + celda / 2, (idx * carril) * celda + celda))
                ultimo = cx
    return out


class Explorador:
    def __init__(self, camino, mapa: Mapa, avisar: Callable[[str], None] = print,
                 abortar: Callable[[], bool] = lambda: False, guardar: Callable[[], None] = lambda: None,
                 tolerancia: float = 5.0, tiempo_punto: float = 45.0) -> None:
        self.camino, self.mapa, self.avisar, self.abortar, self.guardar = camino, mapa, avisar, abortar, guardar
        self.tolerancia, self.tiempo_punto = tolerancia, tiempo_punto
        self.saltados: List[Tuple[Punto, str]] = []

    def pendientes(self) -> List[Punto]:
        celdas, fuga = interior_encerrado(self.mapa)
        if fuga:
            self.avisar("No hay interior pendiente, o el contorno tiene huecos y no encierra nada. Si falta recorrer, cerrá los huecos caminándolos.")
            return []
        # Los carriles van cada 2 celdas: la fila de en medio queda sin pisar pero a una celda de una pisada; se da por cubierta.
        c = self.mapa.celdas
        celdas = [(cx, cy) for cx, cy in celdas if c.get((cx, cy - 1)) != PISABLE and c.get((cx, cy + 1)) != PISABLE]
        return puntos_de_barrido(celdas, self.mapa.celda)

    def correr(self) -> str:
        """'completo', 'abortado' o 'sin_interior'."""
        puntos = self.pendientes()
        if not puntos:
            return "sin_interior"
        self.avisar(f"Exploro el interior: {len(puntos)} puntos de barrido.")
        for i, p in enumerate(puntos, 1):
            if self.abortar():
                return "abortado"
            if self.mapa.estado(*p) in ("pisable", "prohibida", "bloqueada"):
                continue
            r = self.camino.ir_a(p, tolerancia=self.tolerancia, tiempo_max=self.tiempo_punto)
            if r == "abortado":
                return "abortado"
            if r != "llego":
                self.saltados.append((p, r))
                self.avisar(f"Salto el punto {i}/{len(puntos)} {tuple(round(v) for v in p)}: {r}")
                if r in ("sin_posicion", "sin_calibrar"):
                    return "abortado"
            if i % 5 == 0:
                self.guardar()
        self.guardar()
        return "completo"
