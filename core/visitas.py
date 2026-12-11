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


SECA_MIN_VISITAS = 6                 # una vuelta entera (6 canales) sin ninguna veta: se está entre oleadas
CORTE_SESION = 20 * 60.0             # más de 20 min sin visitas: el bot estuvo apagado, la racha no sigue


def inicios_de_oleada(filas: Iterable[dict]) -> List[float]:
    """Momentos (epoch) en que volvieron las vetas tras una vuelta entera vacía. Las vetas salen en oleadas: todos los
    canales a la vez, cada ~60 min, a un minuto fijo que cambia de un día a otro (:41 el 10-11/12, :07 el 08/12)."""
    inicios, vacias, previa = [], 0, None
    for f in filas:
        try:
            t, n = float(f["salida_ts"]), int(f["n_vetas"])
        except (KeyError, TypeError, ValueError):
            continue
        if previa is not None and t - previa > CORTE_SESION:
            vacias = 0
        previa = t
        if n == 0:
            vacias += 1
            continue
        if vacias >= SECA_MIN_VISITAS:
            inicios.append(t)
        vacias = 0
    return inicios


def fin_de_espera(ahora: float, inicios: List[float], margen: float = 10 * 60.0, sin_datos: float = 20 * 60.0,
                  vigencia: float = 36 * 3600.0) -> float:
    """Hasta cuándo esperar en un canal a la próxima oleada: su minuto estimado (el de la última oleada vista en las
    últimas 36 h) más `margen`. Sin datos, `sin_datos` desde ahora. Si la veta aparece antes, la espera se corta sola."""
    recientes = [t for t in inicios if ahora - vigencia <= t <= ahora]
    if not recientes:
        return ahora + sin_datos
    ultima = max(recientes)
    proxima = ultima + 3600.0 * (int((ahora - ultima) // 3600.0) + 1)
    if proxima - 3600.0 + margen > ahora:          # la oleada de esta hora todavía puede estar saliendo
        proxima -= 3600.0
    return proxima + margen
