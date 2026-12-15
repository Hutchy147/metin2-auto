"""Entrena la IA de dónde pararse (`core/ia_lugar.py`) con los intentos de todas las corridas de `vetas/mineria/`.

    .venv\\Scripts\\python.exe -m tools.entrenar_lugar          # entrena y guarda vetas/modelo_lugar.json
    .venv\\Scripts\\python.exe -m tools.entrenar_lugar --ver    # solo cuenta y valida, no guarda

Valida dejando afuera una corrida por vez: el modelo se guarda solo si acierta más que la regla fija («el más cercano libre, mejor si
tiene los costados libres»), medido como cuántos de los intentos que no picaron hubiera evitado sin perder los que sí.
"""
import argparse
import csv
import sys
from pathlib import Path

from core import ia_lugar

CARPETA = Path(__file__).resolve().parent.parent / "vetas" / "mineria"


def intentos(carpeta: Path = CARPETA):
    """(corrida, k, desde, fr, picó) de cada `intento_lugar`."""
    for f in sorted(carpeta.glob("*/eventos.csv")):
        with open(f, encoding="utf-8", newline="") as h:
            for r in csv.DictReader(h):
                if r.get("evento") != "intento_lugar":
                    continue
                leido = ia_lugar.leer(r.get("mensaje", ""))
                if leido:
                    yield f.parent.name, *leido, r.get("resultado", "").startswith("pica")


def _datos(filas):
    X = [ia_lugar.rasgos(fr, k, desde) for _c, k, desde, fr, _p in filas]
    return X, [int(p) for *_r, p in filas]


def _logloss(m, filas) -> float:
    import math
    s = 0.0
    for _c, k, desde, fr, p in filas:
        q = min(max(m.prob(fr, k, desde), 1e-4), 1 - 1e-4)
        s -= math.log(q if p else 1 - q)
    return s / max(1, len(filas))


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--ver", action="store_true")
    a.add_argument("--minimo", type=int, default=30)
    args = a.parse_args(argv)
    filas = list(intentos())
    pica = sum(f[-1] for f in filas)
    print(f"{len(filas)} intentos, {pica} picaron, {len(filas) - pica} no")
    if len(filas) < args.minimo or pica == len(filas) or pica == 0:
        print(f"Pocos datos o de una sola clase (hacen falta {args.minimo} con las dos): no se entrena.")
        return 0
    corridas = sorted({f[0] for f in filas})
    base = pica / len(filas)
    if len(corridas) >= 2:                                 # validación dejando una corrida afuera
        ll_m, ll_b = 0.0, 0.0
        import math
        for c in corridas:
            tr, te = [f for f in filas if f[0] != c], [f for f in filas if f[0] == c]
            if not te or all(f[-1] for f in tr) or not any(f[-1] for f in tr):
                continue
            m = ia_lugar.entrenar(*_datos(tr))
            ll_m += _logloss(m, te) * len(te)
            pb = sum(f[-1] for f in tr) / len(tr)
            ll_b -= sum(math.log(pb if f[-1] else 1 - pb) for f in te)
        print(f"validación (log-loss, menos es mejor): modelo {ll_m / len(filas):.3f} · sin rasgos {ll_b / len(filas):.3f}")
        if ll_m >= ll_b:
            print("El modelo no supera a no saber nada: no se guarda.")
            return 0
    m = ia_lugar.entrenar(*_datos(filas))
    print("pesos:", ", ".join(f"{n}={w:+.2f}" for n, w in zip(ia_lugar.NOMBRES + ("sesgo",), m.pesos)), f"(base {base:.0%})")
    if not args.ver:
        m.guardar()
        print(f"Guardado en {ia_lugar.RUTA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
