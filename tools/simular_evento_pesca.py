"""Simulaciones del evento de pesca («Rompecabezas de pez») con la misma lógica que va a usar el bot (`core.evento_pesca`).
Solo cuenta: no toca el juego.

    .venv\\Scripts\\python.exe -m tools.simular_evento_pesca margen  [--tableros 300]           # qué margen de descarte conviene
    .venv\\Scripts\\python.exe -m tools.simular_evento_pesca cajas   [--cajas 295] [--lujo 0] [--corridas 40] [--sesgo]

`margen`: tableros sueltos con cajas de sobra, para cada margen y también con la política sin simulaciones (`_rapida`).
`cajas`: el evento entero con N cajas, como el de Mateo (295 el 24/12). `--sesgo` prueba piezas que no salen todas igual de seguido.
Escribe el resultado en JSON (`--salida`) y lo resume en pantalla.
"""
import argparse
import json
import os
import random
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Dict, List, Optional

from core import evento_pesca as E
from core import puzzle_pesca as P

# Un sesgo posible (no visto en ningún video): las piezas chicas salen el doble que las de 4.
SESGO = {"naranja": 2, "azul": 1.5, "verde": 1.5, "amarillo": 1.5, "celeste": 1, "rojo": 1}


def _tablero_rapido(semilla: int) -> int:
    azar, t, n = random.Random(semilla), 0, 0
    while t != P.LLENO:
        n += 1
        nuevo = P._rapida(t, azar.choice(P.COMUNES))
        if nuevo is not None:
            t = nuevo
    return n


def _tablero(args) -> int:
    semilla, margen, partidas = args
    return E.jugar_tableros(1, semilla=semilla, partidas=partidas, margen=margen)[0]


def _evento(args) -> Dict:
    semilla, cajas, lujo, partidas, margen, pesos = args
    ev = E.Evento(comunes=cajas, lujo=lujo, semilla=semilla, pesos=pesos)
    return E.jugar(ev, E.Jugador(partidas=partidas, semilla=semilla, margen=margen))


def margen(tableros: int, partidas: int, procesos: int) -> Dict:
    salida = {}
    with Pool(procesos) as pool:
        salida["sin simulaciones (_rapida)"] = E.contar(pool.map(_tablero_rapido, range(tableros)))
        for m in (0.0, 0.5, 1.0, 2.0, 99.0):
            nombre = f"margen {m:g}" if m < 99 else "nunca descartar si entra"
            salida[nombre] = E.contar(pool.map(_tablero, [(s, m, partidas) for s in range(tableros)]))
            print(nombre, salida[nombre], flush=True)
    return salida


def cajas(cajas_: int, lujo: int, corridas: int, partidas: int, margen_: float, pesos: Optional[Dict], procesos: int) -> Dict:
    with Pool(procesos) as pool:
        rs: List[Dict] = pool.map(_evento, [(1000 + s, cajas_, lujo, partidas, margen_, pesos) for s in range(corridas)])
    intentos = [i for r in rs for i in r["intentos"]]
    def rango(clave):
        v = sorted(clave(r) for r in rs)
        return {"min": v[0], "mediana": v[len(v) // 2], "max": v[-1], "promedio": round(sum(v) / len(v), 2)}
    salidas: Dict[str, int] = {}
    for r in rs:
        for k, n in r["salidas"].items():
            salidas[k] = salidas.get(k, 0) + n
    return {
        "cajas": cajas_, "lujo": lujo, "corridas": corridas, "sesgo": bool(pesos),
        "tableros": rango(lambda r: r["tableros"]),
        "aperturas": rango(lambda r: r["aperturas"]),
        "descartes": rango(lambda r: r["descartes"]),
        "celdas_sin_terminar": rango(lambda r: r["sin_terminar"]["celdas"]),
        "intentos_por_tablero": E.contar(intentos),
        "piezas_que_salieron": salidas,
        "raros": [r for r in rs if r["tableros"] == 0 or max(r["intentos"] or [0]) > 40],
    }


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("modo", choices=("margen", "cajas"))
    p.add_argument("--tableros", type=int, default=300)
    p.add_argument("--cajas", type=int, default=295)
    p.add_argument("--lujo", type=int, default=0)
    p.add_argument("--corridas", type=int, default=40)
    p.add_argument("--partidas", type=int, default=60, help="simulaciones por lugar en cada decisión")
    p.add_argument("--margen", type=float, default=P.MARGEN_DESCARTE)
    p.add_argument("--sesgo", action="store_true")
    p.add_argument("--procesos", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--salida", type=Path)
    a = p.parse_args(argv)
    if a.modo == "margen":
        r = margen(a.tableros, a.partidas, a.procesos)
    else:
        r = cajas(a.cajas, a.lujo, a.corridas, a.partidas, a.margen, SESGO if a.sesgo else None, a.procesos)
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if a.salida:
        a.salida.write_text(texto, encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
