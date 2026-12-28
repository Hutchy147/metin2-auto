"""Qué dice el juego en el chat cuando un lanzamiento no abre la ventana de pesca. Puro: recibe las líneas ya leídas.

Medido en la grabación del 27/12 a las 19:29: «Antes de ir a pescar, asegúrate de que tienes suficiente espacio en el inventario.»
sale 1 a 2 s después de lanzar y a veces ya no está a los 6 s; por eso el pescador guarda cuadros mientras espera.
"""
import unicodedata
from typing import Iterable, Optional, Tuple

LLENO = "lleno"
OTRO = "otro"
ZONA = (0, 440, 620, 568)                                    # x0, y0, x1, y1: las últimas líneas del chat
TEMAS = ("cebo", "anzuelo", "carnada", "cana de pescar", "pescar", "agua")
RUTINA = ("has enganchado", "cambias el actual cebo", "la longitud del pez")     # salen también cuando todo va bien


def _normal(t: str) -> str:
    return " ".join(unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().split())


def que_dice(lineas: Iterable[str]) -> Optional[Tuple[str, str]]:
    """(LLENO u OTRO, la línea) o None. Las de jugadores («Nombre : texto») no cuentan: cualquiera puede hablar de pescar."""
    otro = None
    for linea in lineas:
        t = _normal(linea)
        if ":" in t or any(r in t for r in RUTINA):
            continue
        if "suficiente espacio" in t or ("espacio" in t and "inventario" in t):
            return LLENO, linea.strip()
        if any(p in t for p in TEMAS):
            otro = (OTRO, linea.strip())
    return otro
