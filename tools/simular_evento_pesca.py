"""Simulaciones del evento de pesca («Rompecabezas de pez») con la misma lógica que va a usar el bot (`core.evento_pesca`).
Solo cuenta: no toca el juego.

    .venv\\Scripts\\python.exe -m tools.simular_evento_pesca tableros [--n 20000] [--sesgo]
    .venv\\Scripts\\python.exe -m tools.simular_evento_pesca cajas    [--cajas 295] [--lujo 0] [--corridas 1000] [--sesgo]

`tableros`: tableros sueltos con cajas de sobra (mide la lógica sola). `cajas`: el evento entero con N cajas, como el de Mateo (295
comunes el 24/12). `--sesgo` prueba piezas que no salen todas igual de seguido (la lógica supone que sí). Escribe el resultado en JSON
(`--salida`) y lo muestra. Lo principal son los rerolls por tablero: cada uno es un intento que no llenó nada.
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from core import evento_pesca as E

# Un sesgo posible (no visto en ningún video): las piezas chicas salen el doble que las de 4.
SESGO = {"naranja": 2, "azul": 1.5, "verde": 1.5, "amarillo": 1.5, "celeste": 1, "rojo": 1}


def tableros(n: int, pesos: Optional[Dict]) -> Dict:
    return {"sesgo": bool(pesos), **E.contar(E.jugar_tableros(n, pesos=pesos))}


def cajas(cajas_: int, lujo: int, corridas: int, pesos: Optional[Dict]) -> Dict:
    rs = [E.jugar(E.Evento(comunes=cajas_, lujo=lujo, semilla=1000 + s, pesos=pesos), E.Jugador()) for s in range(corridas)]

    def rango(clave):
        v = sorted(clave(r) for r in rs)
        return {"promedio": round(sum(v) / len(v), 2), "min": v[0], "p10": v[len(v) // 10], "mediana": v[len(v) // 2],
                "p90": v[len(v) * 9 // 10], "max": v[-1]}

    por_tablero = [{"intentos": i, "rerolls": x} for r in rs for i, x in zip(r["intentos"], r["rerolls"])]
    return {
        "cajas": cajas_, "lujo": lujo, "corridas": corridas, "sesgo": bool(pesos),
        "tableros_completos": rango(lambda r: r["tableros"]),
        "aperturas": rango(lambda r: r["aperturas"]),
        "cofres_grandes": rango(lambda r: r["cofres"]["grande"]),
        "rerolls_totales": rango(lambda r: r["descartes"]),
        "cajas_en_el_tablero_sin_terminar": rango(lambda r: r["sin_terminar"]["intentos"]),
        "por_tablero": E.contar(por_tablero),
    }


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("modo", choices=("tableros", "cajas"))
    p.add_argument("--n", type=int, default=20000)
    p.add_argument("--cajas", type=int, default=295)
    p.add_argument("--lujo", type=int, default=0)
    p.add_argument("--corridas", type=int, default=1000)
    p.add_argument("--sesgo", action="store_true")
    p.add_argument("--salida", type=Path)
    a = p.parse_args(argv)
    pesos = SESGO if a.sesgo else None
    r = tableros(a.n, pesos) if a.modo == "tableros" else cajas(a.cajas, a.lujo, a.corridas, pesos)
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if a.salida:
        a.salida.write_text(texto, encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
