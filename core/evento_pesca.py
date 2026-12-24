"""Evento de pesca, «Rompecabezas de pez»: el juego simulado y la lógica que lo juega, la misma que va a usar el bot.

`Evento` imita la ventana del juego (`docs/evento-pesca.md`): tablero de 6×4, cajas comunes y de lujo con su contador, «Cantidad» de
intentos y el cofre al llenar el tablero. Cada caja abierta da una pieza (al azar entre las seis comunes, o siempre la de lujo); la pieza
queda «en la mano» hasta ponerla o descartarla, y abrir otra caja con una pieza en la mano es un error, como en el juego.

`Jugador` decide: qué caja abrir y qué hacer con la pieza (`core.puzzle_pesca.sugerir`). No sabe nada de la simulación: recibe lo que
el bot va a leer de la pantalla (tablero, pieza, cajas que quedan, intentos) y devuelve la jugada. `jugar` une las dos cosas.
"""
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from core import puzzle_pesca as P

APERTURAS = {"grande": 3, "mediano": 2, "chico": 1}


def tipo_cofre(intentos: int) -> str:
    return "grande" if intentos <= 10 else "mediano" if intentos <= 24 else "chico"


class JugadaInvalida(Exception):
    pass


@dataclass
class Evento:
    """El juego. `pesos`: probabilidad relativa de cada pieza común (por defecto, todas iguales)."""
    comunes: int
    lujo: int = 0
    semilla: Optional[int] = None
    pesos: Optional[Dict[str, float]] = None
    tablero: int = 0
    cantidad: int = 0
    en_mano: Optional[str] = None
    cofres: List[Dict] = field(default_factory=list)
    salidas: Dict[str, int] = field(default_factory=dict)
    descartes: int = 0

    def __post_init__(self):
        self._azar = random.Random(self.semilla)

    def abrir(self, caja: str) -> str:
        if self.en_mano is not None:
            raise JugadaInvalida("ya hay una pieza en la mano")
        if caja == "comun":
            if self.comunes <= 0:
                raise JugadaInvalida("no quedan cajas comunes")
            self.comunes -= 1
            if self.pesos:
                pieza = self._azar.choices(P.COMUNES, weights=[self.pesos.get(n, 0) for n in P.COMUNES])[0]
            else:
                pieza = self._azar.choice(P.COMUNES)
        elif caja == "lujo":
            if self.lujo <= 0:
                raise JugadaInvalida("no quedan cajas de lujo")
            self.lujo -= 1
            pieza = "lujo"
        else:
            raise JugadaInvalida(f"caja desconocida: {caja!r}")
        self.en_mano = pieza
        self.cantidad += 1
        self.salidas[pieza] = self.salidas.get(pieza, 0) + 1
        return pieza

    def poner(self, columna: int, fila: int) -> Optional[Dict]:
        """Pone la pieza de la mano con su celda (0, 0) en (columna, fila). Devuelve el cofre si con eso se llenó el tablero."""
        if self.en_mano is None:
            raise JugadaInvalida("no hay pieza en la mano")
        celdas = [(columna + x, fila + y) for x, y in P.PIEZAS[self.en_mano]]
        if not all(0 <= c < P.COLUMNAS and 0 <= f < P.FILAS for c, f in celdas):
            raise JugadaInvalida("la pieza se sale del tablero")
        mascara = sum(P.bit(c, f) for c, f in celdas)
        if mascara & self.tablero:
            raise JugadaInvalida("la pieza pisa otra")
        self.tablero |= mascara
        self.en_mano = None
        if self.tablero != P.LLENO:
            return None
        cofre = {"intentos": self.cantidad, "cofre": tipo_cofre(self.cantidad)}
        self.cofres.append(cofre)
        self.tablero, self.cantidad = 0, 0
        return cofre

    def descartar(self) -> None:
        if self.en_mano is None:
            raise JugadaInvalida("no hay pieza en la mano")
        self.en_mano = None
        self.descartes += 1


@dataclass
class Jugador:
    """La lógica del bot. `partidas`: simulaciones por lugar en `sugerir` (más es mejor y más lento)."""
    partidas: int = 60
    semilla: int = 0
    margen: float = P.MARGEN_DESCARTE

    def caja(self, tablero: int, cantidad: int, comunes: int, lujo: int) -> Optional[str]:
        """Qué caja abrir, o None si no quedan. La de lujo sale poco: se usa cuando cierra el tablero, cuando con ella el cofre sube
        de tamaño (según los intentos esperados) o cuando ya no quedan comunes; si no, se guarda."""
        if comunes <= 0:
            return "lujo" if lujo > 0 else None
        if lujo <= 0 or not P.caben(tablero, "lujo"):
            return "comun"
        sin = cantidad + self._esperados(tablero)
        con = cantidad + 1 + min(self._esperados(tablero | m) for m, _, _ in P.caben(tablero, "lujo"))
        if con <= cantidad + 1 or APERTURAS[tipo_cofre(round(con))] > APERTURAS[tipo_cofre(round(sin))]:
            return "lujo"
        return "comun"

    def pieza(self, tablero: int, pieza: str) -> Dict:
        return P.sugerir(tablero, pieza, partidas=self.partidas, semilla=self.semilla, margen=self.margen)

    def _esperados(self, tablero: int) -> float:
        if tablero == P.LLENO:
            return 0.0
        azar = random.Random(self.semilla)
        return sum(P._simular(tablero, azar) for _ in range(self.partidas)) / self.partidas


def jugar(evento: Evento, jugador: Jugador, registro: Optional[List[Dict]] = None) -> Dict:
    """Abre cajas hasta que no queden y devuelve el resumen. `registro` (opcional) recibe cada jugada."""
    while True:
        caja = jugador.caja(evento.tablero, evento.cantidad, evento.comunes, evento.lujo)
        if caja is None:
            break
        pieza = evento.abrir(caja)
        d = jugador.pieza(evento.tablero, pieza)
        cofre = None
        if d["accion"] == "poner":
            cofre = evento.poner(d["columna"], d["fila"])
        else:
            evento.descartar()
        if registro is not None:
            registro.append({"caja": caja, "pieza": pieza, **d, "cofre": cofre})
    return resumen(evento)


def resumen(evento: Evento) -> Dict:
    tipos = {t: sum(1 for c in evento.cofres if c["cofre"] == t) for t in APERTURAS}
    return {
        "tableros": len(evento.cofres),
        "cofres": tipos,
        "aperturas": sum(APERTURAS[c["cofre"]] for c in evento.cofres),
        "intentos": [c["intentos"] for c in evento.cofres],
        "descartes": evento.descartes,
        "salidas": dict(evento.salidas),
        "sin_terminar": {"celdas": bin(evento.tablero).count("1"), "intentos": evento.cantidad},
    }


def jugar_tableros(n: int, semilla: int = 0, partidas: int = 60, pesos: Optional[Dict[str, float]] = None,
                   margen: float = P.MARGEN_DESCARTE) -> List[int]:
    """Intentos de `n` tableros sueltos, cada uno con cajas de sobra (para medir la lógica sin el corte de las cajas)."""
    intentos = []
    for i in range(n):
        ev = Evento(comunes=10 ** 6, semilla=semilla + i, pesos=pesos)
        jugador = Jugador(partidas=partidas, semilla=semilla + i, margen=margen)
        while not ev.cofres:
            pieza = ev.abrir("comun")
            d = jugador.pieza(ev.tablero, pieza)
            ev.poner(d["columna"], d["fila"]) if d["accion"] == "poner" else ev.descartar()
        intentos.append(ev.cofres[0]["intentos"])
    return intentos


def contar(valores: Sequence[int]) -> Dict:
    v = sorted(valores)
    if not v:
        return {}
    return {"n": len(v), "promedio": round(sum(v) / len(v), 2), "min": v[0], "mediana": v[len(v) // 2], "max": v[-1],
            "grande": sum(1 for x in v if x <= 10), "mediano": sum(1 for x in v if 10 < x <= 24), "chico": sum(1 for x in v if x > 24)}
