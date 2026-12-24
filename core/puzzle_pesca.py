"""Rompecabezas de pez (evento de pesca): dónde poner cada pieza para llenar el tablero con la menor cantidad de intentos.

Lo que se sabe del evento (videos de `tools/videos_youtube.py`, 17/12): tablero de 6 columnas por 4 filas; cada caja da una pieza al
azar entre seis, que **no se giran**; la caja de lujo da siempre un rectángulo acostado de 3 de ancho × 2 de alto (visto el 24/12).
Cada pieza sacada cuenta como intento («Cantidad»), se ponga o se descarte con clic derecho. Premio: hasta 10 intentos, cofre grande
(3 aperturas); de 11 a 24, mediano (2); 25 o más, chico (1).

**Cálculo exacto** (24/12): el tablero tiene 2^24 estados posibles y para cada uno se calcula, de lleno a vacío, cuántos intentos
faltan en promedio jugando lo mejor posible (`valores`). Con eso, cada jugada es mirar la tabla: se pone la pieza donde el tablero queda
con menos intentos esperados, o se descarta si todos los lugares dejan el tablero peor que tirarla. Desde vacío da 15,6 intentos de
promedio (7,5 descartes), contra unos 19 de la versión anterior, que estimaba con simulaciones al azar. Apuntar directo al cofre grande
en vez de a los intentos promedio da casi lo mismo (2,104 aperturas por tablero contra 2,100), así que no vale su tabla 25 veces más
grande. La tabla tarda unos 30 s en armarse la primera vez y queda guardada en `vetas/puzzle_pesca/` (64 MB, no va al repo).
"""
import threading
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

COLUMNAS, FILAS = 6, 4
LLENO = (1 << (COLUMNAS * FILAS)) - 1

# Celdas (columna, fila) de cada pieza, en la orientación del juego. El color es el del tablero.
PIEZAS: Dict[str, Tuple[Tuple[int, int], ...]] = {
    "naranja": ((0, 0),),                                  # 1×1
    "azul": ((0, 0), (0, 1), (0, 2)),                      # barra vertical de 3
    "verde": ((0, 0), (0, 1), (1, 1)),                     # └
    "amarillo": ((0, 0), (1, 0), (1, 1)),                  # ┐
    "celeste": ((0, 0), (1, 0), (0, 1), (1, 1)),           # cuadrado 2×2
    "rojo": ((0, 0), (1, 0), (1, 1), (2, 1)),              # Z
    "lujo": tuple((x, y) for y in range(2) for x in range(3)),   # 3 de ancho × 2 de alto, solo de la caja de lujo (Cheffius, 5:14)
}
COMUNES = ("naranja", "azul", "verde", "amarillo", "celeste", "rojo")

ARCHIVO = Path(__file__).resolve().parent.parent / "vetas" / "puzzle_pesca" / "valores.npy"


def bit(col: int, fila: int) -> int:
    return 1 << (fila * COLUMNAS + col)


def _lugares(nombre: str) -> List[Tuple[int, int, int]]:
    """(máscara, columna, fila) de cada lugar donde entra la pieza en un tablero vacío; columna y fila son las de su celda (0, 0)."""
    celdas = PIEZAS[nombre]
    ancho, alto = max(x for x, _ in celdas) + 1, max(y for _, y in celdas) + 1
    return [(sum(bit(c + x, f + y) for x, y in celdas), c, f) for f in range(FILAS - alto + 1) for c in range(COLUMNAS - ancho + 1)]


LUGARES = {n: _lugares(n) for n in PIEZAS}


def caben(tablero: int, pieza: str) -> List[Tuple[int, int, int]]:
    return [l for l in LUGARES[pieza] if not l[0] & tablero]


def calcular_valores() -> np.ndarray:
    """Intentos esperados para llenar cada tablero (índice = máscara de celdas llenas), jugando lo mejor posible y con las seis piezas
    comunes igual de probables. Se recorre de los tableros más llenos a los más vacíos. Para un tablero, si `b1 <= ... <= b6` son los
    valores del mejor lugar de cada pieza (infinito si no entra), descartar las que dejan el tablero peor que tirarlas da
    `V = min_k (6 + b1 + ... + bk) / k`: la cuenta de un intento que se repite hasta que sale una de las k que conviene poner."""
    n = 1 << (COLUMNAS * FILAS)
    todos = np.arange(n, dtype=np.int32)
    llenas = np.zeros(n, dtype=np.int8)
    x = todos.copy()
    for _ in range(COLUMNAS * FILAS):
        llenas += (x & 1).astype(np.int8)
        x >>= 1
    orden = np.argsort(llenas, kind="stable").astype(np.int32)
    cortes = np.searchsorted(llenas[orden], np.arange(COLUMNAS * FILAS + 2))
    del x, llenas, todos
    v = np.full(n, np.inf, dtype=np.float32)
    v[LLENO] = 0.0
    mascaras = [[m for m, _, _ in LUGARES[p]] for p in COMUNES]
    k_s = np.arange(1, len(COMUNES) + 1, dtype=np.float32)
    for k in range(COLUMNAS * FILAS - 1, -1, -1):
        idx = orden[cortes[k]:cortes[k + 1]]
        b = np.full((len(idx), len(COMUNES)), np.inf, dtype=np.float32)
        for j, ms in enumerate(mascaras):
            col = b[:, j]
            for m in ms:
                sel = np.flatnonzero((idx & m) == 0)
                col[sel] = np.minimum(col[sel], v[idx[sel] | m])
        b.sort(axis=1)
        v[idx] = ((len(COMUNES) + np.cumsum(b, axis=1)) / k_s).min(axis=1)
    return v


_valores: Optional[np.ndarray] = None
_lock = threading.Lock()


def valores() -> np.ndarray:
    """La tabla de `calcular_valores`, desde `ARCHIVO` o calculada (y guardada) la primera vez."""
    global _valores
    with _lock:
        if _valores is None:
            try:
                _valores = np.load(ARCHIVO)
            except (OSError, ValueError):
                _valores = calcular_valores()
                try:
                    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
                    np.save(ARCHIVO, _valores)
                except OSError:
                    pass                                      # sin disco igual sirve: se recalcula la próxima vez
        return _valores


def esperados(tablero: int) -> float:
    """Intentos que faltan en promedio para llenar `tablero` jugando bien."""
    return float(valores()[tablero])


def sugerir(tablero: int, pieza: str) -> Dict:
    """Qué hacer con la pieza que salió. `tablero`: máscara de celdas llenas (ver `bit`). Devuelve `{"accion": "poner", "columna",
    "fila", "celdas": [[c, f], ...], "faltan": intentos esperados después}` o `{"accion": "descartar", ...}` si no entra o si cualquier
    lugar deja el tablero peor que tirarla."""
    if pieza not in PIEZAS:
        raise ValueError(f"pieza desconocida: {pieza!r}")
    v = valores()
    opciones = caben(tablero, pieza)
    if not opciones:
        return {"accion": "descartar", "motivo": "no entra", "faltan": round(float(v[tablero]), 1)}
    valor, _m, c, f = min((float(v[tablero | m]), m, c, f) for m, c, f in opciones)
    quieto = float(v[tablero])
    if valor >= quieto:
        return {"accion": "descartar", "motivo": "conviene", "faltan": round(quieto, 1)}
    celdas = [[c + x, f + y] for x, y in PIEZAS[pieza]]
    return {"accion": "poner", "columna": c, "fila": f, "celdas": celdas, "faltan": round(valor, 1)}


def cofre(intentos: int) -> str:
    return "grande (3 aperturas)" if intentos <= 10 else "mediano (2 aperturas)" if intentos <= 24 else "chico (1 apertura)"


def desde_celdas(celdas: Sequence[Sequence[int]]) -> int:
    return sum(bit(int(c), int(f)) for c, f in celdas)
