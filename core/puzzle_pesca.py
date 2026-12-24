"""Rompecabezas de pez (evento de pesca): dónde poner cada pieza para llenar el tablero con pocos intentos.

Lo que se sabe del evento (videos de `tools/videos_youtube.py`, 17/12): tablero de 6 columnas por 4 filas; cada caja da una pieza al
azar entre seis, que **no se giran**; la caja de lujo da siempre un rectángulo acostado de 3 de ancho × 2 de alto (visto el 24/12).
Cada pieza sacada cuenta como intento («Cantidad»), se ponga o se descarte con clic derecho. Premio: hasta 10 intentos, cofre grande (3 aperturas); de 11 a 24, mediano (2); 25 o más,
chico (1).

`sugerir` prueba cada lugar posible para la pieza (y descartarla) y simula partidas al azar desde ahí con una política simple: se queda
con el que termina el tablero en menos intentos, en promedio. Tarda menos de un segundo. Sin pantalla ni clics: solo decide.
"""
import random
from typing import Dict, List, Optional, Sequence, Tuple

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
    "lujo": tuple((x, y) for y in range(2) for x in range(3)),   # 3 de ancho × 2 de alto, solo de la caja de lujo (video de Cheffius, 5:14)
}
COMUNES = ("naranja", "azul", "verde", "amarillo", "celeste", "rojo")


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


def _aislados(tablero: int) -> int:
    """Huecos sin ningún vecino libre: solo los llena el 1×1."""
    n = 0
    for f in range(FILAS):
        for c in range(COLUMNAS):
            if tablero & bit(c, f):
                continue
            vecinos = [(c + dx, f + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= c + dx < COLUMNAS and 0 <= f + dy < FILAS]
            if all(tablero & bit(x, y) for x, y in vecinos):
                n += 1
    return n


def _borde(tablero: int) -> int:
    """Lados entre un hueco y una celda llena o el marco: menos es un hueco más compacto, más fácil de llenar."""
    n = 0
    for f in range(FILAS):
        for c in range(COLUMNAS):
            if tablero & bit(c, f):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                x, y = c + dx, f + dy
                if not (0 <= x < COLUMNAS and 0 <= y < FILAS) or tablero & bit(x, y):
                    n += 1
    return n


def _puntaje(tablero: int) -> float:
    libres = COLUMNAS * FILAS - bin(tablero).count("1")
    return 4.0 * _aislados(tablero) + 0.5 * _borde(tablero) - 0.01 * libres


def _rapida(tablero: int, pieza: str) -> Optional[int]:
    """La política de las simulaciones: el lugar que deja el mejor puntaje, o None (descartar) si no entra."""
    opciones = caben(tablero, pieza)
    return min((tablero | m for m, _, _ in opciones), key=_puntaje, default=None)


def _simular(tablero: int, azar: random.Random, tope: int = 60) -> int:
    intentos = 0
    while tablero != LLENO and intentos < tope:
        intentos += 1
        nuevo = _rapida(tablero, azar.choice(COMUNES))
        if nuevo is not None:
            tablero = nuevo
    return intentos


# Descartar cuesta un intento seguro; lo que ahorra es una estimación con ruido, y como se estima siempre con la misma suerte, un valor
# bajo por azar hacía descartar todo lo que salía (simulador del 24/12: 39 descartes en 40 cajas). Se descarta solo si poner la pieza
# es peor por más de este margen, en intentos esperados. Elegido con `tools/simular_evento_pesca.py`.
MARGEN_DESCARTE = 1.0


def sugerir(tablero: int, pieza: str, partidas: int = 60, semilla: int = 0, margen: float = MARGEN_DESCARTE) -> Dict:
    """Qué hacer con la pieza que salió. `tablero`: máscara de celdas llenas (ver `bit`). Devuelve `{"accion": "poner", "columna",
    "fila", "celdas": [[c, f], ...], "faltan": intentos esperados}` o `{"accion": "descartar", ...}` si no entra o conviene más tirarla."""
    if pieza not in PIEZAS:
        raise ValueError(f"pieza desconocida: {pieza!r}")
    opciones = [(tablero | m, c, f) for m, c, f in caben(tablero, pieza)]
    if not opciones:
        return {"accion": "descartar", "motivo": "no entra", "faltan": None}

    def valor(t: int) -> float:
        azar = random.Random(semilla)                         # la misma suerte para todos: compara lugares, no rachas
        return sum(_simular(t, azar) for _ in range(partidas)) / partidas

    mejor, mejor_valor = None, None
    for t, c, f in opciones:
        v = valor(t)
        if mejor_valor is None or v < mejor_valor - 1e-9:
            mejor, mejor_valor = (c, f), v
    quieto = valor(tablero)
    if quieto + margen < mejor_valor:                         # tirarla solo si ponerla es claramente peor (ver MARGEN_DESCARTE)
        return {"accion": "descartar", "motivo": "conviene", "faltan": round(quieto, 1)}
    c, f = mejor
    celdas = [[c + x, f + y] for x, y in PIEZAS[pieza]]
    return {"accion": "poner", "columna": c, "fila": f, "celdas": celdas, "faltan": round(mejor_valor, 1)}


def cofre(intentos: int) -> str:
    return "grande (3 aperturas)" if intentos <= 10 else "mediano (2 aperturas)" if intentos <= 24 else "chico (1 apertura)"


def desde_celdas(celdas: Sequence[Sequence[int]]) -> int:
    return sum(bit(int(c), int(f)) for c, f in celdas)
