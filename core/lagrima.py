"""Cuánta Lágrima de Cielo hay en el inventario, sumando las pilas (Mateo, 27/12). Puro: recibe cuadros de 800×600.

Lo que se junta minando es el «Mineral Lágrima de Cielo» (oscuro con puntitos, en pilas de hasta 200): su dibujo se confirmó con el
cartelito del juego (27/12, 17:49). La Lágrima ya refinada, la que se vende en la tienda, se cuenta aparte.
La cantidad se lee píxel por píxel: si no calza exacta, la pila queda como dudosa y no se suma."""
from pathlib import Path
from typing import List, NamedTuple, Optional, Tuple

import cv2
import numpy as np

from core import tienda, ventanas
from core.limpieza_pesca import mismo_dibujo

RUTA = Path(__file__).resolve().parent.parent / "core_templates" / "mineria" / "mineral_lagrima.png"
TOPE = 200                              # lo más que entra en una pila
BLANCO = 200                            # los números son blancos; el dibujo de abajo, no tanto
ULTIMO, FILA, ANCHO = 23, 22, 5         # esquina del último dígito desde la de la casilla, y cuánto ocupa cada uno
DIGITOS = {"0": "### #.# #.# #.# ###", "1": ".#. ##. .#. .#. ###", "2": "### ..# ### #.. ###", "3": "### ..# ### ..# ###",
           "4": "#.# #.# ### ..# ..#", "5": "### #.. ### ..# ###", "6": "### #.. ### #.# ###", "7": "### #.# ..# ..# ..#",
           "8": "### #.# ### #.# ###", "9": "### #.# ### ..# ###"}
_PATRON = {d: np.array([[c == "#" for c in f] for f in p.split()]) for d, p in DIGITOS.items()}
_mineral: List[np.ndarray] = []


class Pagina(NamedTuple):
    numero: int                         # 0-3
    mineral: int
    pilas: int
    refinadas: int
    dudosas: Tuple[Tuple[int, int], ...]        # (x, y) de las pilas cuya cantidad no se pudo leer


def cantidad(casilla: np.ndarray) -> Optional[int]:
    """El número de la pila (la casilla, de 30×32 desde su esquina). 1 si no trae número; None si hay algo que no se lee."""
    luz = casilla.min(axis=2) > BLANCO
    texto = ""
    for n in range(3):
        x = ULTIMO - ANCHO * n
        z = luz[FILA:FILA + 5, x:x + 3]
        d = next((d for d, p in _PATRON.items() if z.shape == p.shape and np.array_equal(z, p)), None)
        if d is None:
            if n == 0 and int(z.sum()) >= 5:
                return None
            break
        texto = d + texto
    if not texto:
        return 1
    return int(texto) if texto[0] != "0" and int(texto) <= TOPE else None


def leer(frame) -> Optional[Pagina]:
    """La página abierta del inventario; None si está cerrado."""
    if not isinstance(frame, np.ndarray) or frame.shape[:2] != (600, 800):
        return None
    e = ventanas.titulo(frame, "inventario")
    if e is None:
        return None
    if not _mineral:
        _mineral.append(cv2.imdecode(np.fromfile(str(RUTA), np.uint8), cv2.IMREAD_COLOR))
    mineral = pilas = refinadas = 0
    dudosas = []
    for fila in range(tienda.FILAS_INV):
        for columna in range(tienda.COLUMNAS):
            x, y = tienda.centro(e, tienda.INV_CELDA, columna, fila)
            z = frame[y - 15:y + 17, x - 15:x + 15]
            if z.shape[:2] != (32, 30):
                continue
            es_mineral = mismo_dibujo(z[:30], _mineral[0])
            if not es_mineral and (tienda.que_hay(frame, (x, y)) or "").split(":")[-1] != "lagrima":
                continue
            n = cantidad(z)
            if n is None:
                dudosas.append((x, y))
            elif es_mineral:
                mineral, pilas = mineral + n, pilas + 1
            else:
                refinadas += n
    return Pagina(tienda.pestana_activa(frame, e), mineral, pilas, refinadas, tuple(dudosas))


def juntas(cuentas: List[Tuple[str, Optional[dict]]], dia: str) -> Optional[dict]:
    """Lo de cada cuenta y la suma (Mateo, 29/12). `cuentas`: (nombre, lo guardado o None si nunca se contó). Lo de «hoy» vale si es de hoy."""
    cs = [{"nombre": n, "total": int(d["total"]), "hoy": int(d.get("hoy", 0)) if d.get("dia", dia) == dia else 0,
           "dudosas": int(d.get("dudosas", 0)), "t": d.get("t")} for n, d in cuentas if isinstance(d, dict) and "total" in d]
    return {"cuentas": cs, **{k: sum(c[k] for c in cs) for k in ("total", "hoy", "dudosas")}} if cs else None


SEGUIDO = 3 * 3600.0     # s entre dos cuentas para que lo sumado sea del día nuevo; con más, no se sabe de cuándo es


def resumen(paginas: List[Pagina], antes: Optional[dict], ahora: float, dia: str) -> dict:
    """Lo que se guarda y se muestra. `hoy`: lo que se fue sumando entre cuentas del mismo día (guardar en el almacén no resta)."""
    total = sum(p.mineral for p in paginas)
    antes = antes if isinstance(antes, dict) and "total" in antes else {}
    mismo = antes.get("dia") == dia
    # 30/12: la primera veta después de medianoche (+364) no se contaba en ningún día
    seguido = mismo or 0 <= ahora - float(antes.get("t") or float("-inf")) <= SEGUIDO
    hoy = (int(antes.get("hoy", 0)) if mismo else 0) + (max(0, total - int(antes["total"])) if antes and seguido else 0)
    return {"total": total, "pilas": sum(p.pilas for p in paginas), "refinadas": sum(p.refinadas for p in paginas),
            "dudosas": sum(len(p.dudosas) for p in paginas), "hoy": hoy, "dia": dia, "t": ahora}
