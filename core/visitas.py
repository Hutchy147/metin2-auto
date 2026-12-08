"""visitas.csv: una fila por canal leído. Sin el denominador (visitas sin veta) no hay tasas ni vida real."""
import time
from typing import Iterable, List, Optional

COLUMNAS = ["hora", "canal", "segundos_leyendo", "n_vetas", "nombres", "lagrimas", "slots", "salida_ts"]


def fila_visita(canal: Optional[str], segundos: float, vetas: Iterable, ahora: Optional[float] = None) -> List:
    """`vetas`: objetos con nombre, x, y. `slots` = «nombre@x,y|…» (los puntos de aparición se repiten entre visitas)."""
    ahora = time.time() if ahora is None else ahora
    vs = list(vetas)
    nombres = sorted({v.nombre or "?" for v in vs})
    lagrimas = sum(1 for v in vs if "lágrima" in (v.nombre or "").lower() or "lagrima" in (v.nombre or "").lower())
    slots = "|".join(sorted(f"{v.nombre or '?'}@{v.x},{v.y}" for v in vs))
    return [time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ahora)), canal, round(segundos, 1), len(vs),
            "|".join(nombres), lagrimas, slots, round(ahora)]
