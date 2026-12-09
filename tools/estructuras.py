"""Ubica las estructuras (pilares, estatuas, paredes) contra las que el bot chocó, con sus coordenadas.

    python -m tools.estructuras [--margen 3] [--aplicar] [--mapa templo_hwang]

Junta todos los choques registrados en `vetas/sesiones/*/` y los agrupa:
  - `casos/casos.csv`: las trabas que el bot guardó (posición, rumbo, si había mobs). Sin mobs cuentan siempre;
    con mobs no (puede ser un bicho y no una pared).
  - `camino_*.csv`: la traza paso a paso. Un choque es la W apretada con la posición quieta 1 s o más; el rumbo es el
    del último movimiento.
El obstáculo queda unos 2 u por delante del personaje en el rumbo del empuje. Cada grupo da un rectángulo (con `--margen`
de holgura para el cuerpo del personaje y el error de lectura de ±1 u) y se compara con las zonas del mapa: si el grupo
cae dentro de una zona, bien; si queda cerca, la zona está corrida o chica; si no hay ninguna, falta.
Sin `--aplicar` solo informa. Con `--aplicar` respalda el mapa y agrega cada grupo sin zona como `estructura_N`
(zona exacta: vale siempre, a diferencia de las `marca_*`, que son aproximadas).
"""
import csv
import glob
import json
import math
import os
import sys
from typing import Dict, List, Optional, Tuple

from core.config import BASE_DIR
from core.mapa import Mapa, _dentro

Punto = Tuple[float, float]
ADELANTE = 2.0          # el obstáculo está a esta distancia por delante, en el rumbo del empuje
QUIETO_SEG = 1.0        # W apretada con la posición quieta tanto tiempo = choque


def choques_de_casos(raiz: str) -> List[Tuple[float, float, float]]:
    """(x, y, rumbo_rad) de las trabas guardadas sin mobs encima."""
    out = []
    for f in glob.glob(os.path.join(raiz, "*", "casos", "casos.csv")):
        with open(f, encoding="utf-8", newline="") as fh:
            for r in csv.reader(fh):
                if len(r) < 4 or r[2] != "traba":
                    continue
                try:
                    d = json.loads(r[3])
                except ValueError:
                    continue
                if d.get("pos") and d.get("rumbo_grados") is not None and not d.get("mobs"):
                    out.append((float(d["pos"][0]), float(d["pos"][1]), math.radians(d["rumbo_grados"])))
    return out


def choques_de_traza(filas: List[Tuple[float, Optional[float], Optional[float], str]]) -> List[Tuple[float, float, float]]:
    """Choques de una traza [(t, x, y, teclas)]: W apretada, posición quieta ≥ QUIETO_SEG, con rumbo del último avance."""
    out, rumbo, prev = [], None, None
    quieto_desde = None
    for t, x, y, teclas in filas:
        if x is None or y is None:
            continue
        w = "w" in teclas.split("+")
        if prev is not None:
            dx, dy, dt = x - prev[1], y - prev[2], max(t - prev[0], 1e-6)
            if w and math.hypot(dx, dy) >= 1.5:
                rumbo = math.atan2(dy, dx)            # avanzó: este es el rumbo real
                quieto_desde = None
            elif w and math.hypot(dx, dy) < 1.0 and rumbo is not None:
                quieto_desde = prev[0] if quieto_desde is None else quieto_desde
                if t - quieto_desde >= QUIETO_SEG:
                    out.append((x, y, rumbo))
                    quieto_desde = t + 3600            # un solo choque por parada
            elif not w:
                quieto_desde = None
        prev = (t, x, y)
    return out


def choques_de_trazas(raiz: str) -> List[Tuple[float, float, float]]:
    out = []
    for f in glob.glob(os.path.join(raiz, "*", "camino_*.csv")):
        filas = []
        with open(f, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                try:
                    filas.append((float(r["t"]), float(r["x"]) if r["x"] else None, float(r["y"]) if r["y"] else None, r["teclas"]))
                except (ValueError, KeyError):
                    continue
        out += choques_de_traza(filas)
    return out


def obstaculo(c: Tuple[float, float, float]) -> Punto:
    x, y, a = c
    return x + math.cos(a) * ADELANTE, y + math.sin(a) * ADELANTE


def agrupar(puntos: List[Punto], dist: float = 7.0) -> List[List[Punto]]:
    """Grupos por cercanía encadenada (un punto se une al grupo si está a ≤ dist de alguno de sus puntos)."""
    grupos: List[List[Punto]] = []
    for p in puntos:
        cerca = [g for g in grupos if any(math.hypot(p[0] - q[0], p[1] - q[1]) <= dist for q in g)]
        nuevo = [p]
        for g in cerca:
            nuevo += g
            grupos.remove(g)
        grupos.append(nuevo)
    return grupos


def caja(g: List[Punto], margen: float, minimo: float = 6.0) -> Tuple[int, int, int, int]:
    """(x0, y0, x1, y1) del grupo con `margen` de holgura y al menos `minimo` de lado (los puntos son pocos y ruidosos)."""
    xs, ys = [p[0] for p in g], [p[1] for p in g]
    x0, x1, y0, y1 = min(xs) - margen, max(xs) + margen, min(ys) - margen, max(ys) + margen
    if x1 - x0 < minimo:
        cx = (x0 + x1) / 2
        x0, x1 = cx - minimo / 2, cx + minimo / 2
    if y1 - y0 < minimo:
        cy = (y0 + y1) / 2
        y0, y1 = cy - minimo / 2, cy + minimo / 2
    return int(math.floor(x0)), int(math.floor(y0)), int(math.ceil(x1)), int(math.ceil(y1))


def _dist_poligono(poli: List[Punto], p: Punto) -> float:
    if _dentro(poli, p[0], p[1]):
        return 0.0
    best, j = 1e9, len(poli) - 1
    for i, a in enumerate(poli):
        b = poli[j]
        j = i
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy)))
    return best


def zona_cercana(mapa: Mapa, centro: Punto) -> Tuple[Optional[str], float]:
    """(nombre, distancia) de la zona más cercana al centro del grupo; distancia 0 si cae dentro."""
    mejor: Tuple[Optional[str], float] = (None, 1e9)
    for n, poli in mapa.zonas.items():
        d = _dist_poligono(poli, centro)
        if d < mejor[1]:
            mejor = (n, d)
    return mejor


def analizar(raiz: str, mapa: Mapa, margen: float = 3.0, minimo_choques: int = 2) -> List[Dict]:
    choques = choques_de_casos(raiz) + choques_de_trazas(raiz)
    grupos = agrupar([obstaculo(c) for c in choques])
    out = []
    for g in grupos:
        if len(g) < minimo_choques:
            continue
        x0, y0, x1, y1 = caja(g, margen)
        centro = ((x0 + x1) / 2, (y0 + y1) / 2)
        zona, d = zona_cercana(mapa, centro)
        celdas_b = [c for c, v in mapa.celdas.items() if v == "b"
                    and x0 <= c[0] * mapa.celda + mapa.celda / 2 <= x1 and y0 <= c[1] * mapa.celda + mapa.celda / 2 <= y1]
        out.append({"choques": len(g), "caja": (x0, y0, x1, y1), "centro": centro, "zona": zona, "dist_zona": d,
                    "celdas_bloqueadas": len(celdas_b)})
    return sorted(out, key=lambda r: -r["choques"])


def main() -> None:
    args = sys.argv[1:]
    margen = float(args[args.index("--margen") + 1]) if "--margen" in args else 3.0
    nombre = args[args.index("--mapa") + 1] if "--mapa" in args else "templo_hwang"
    ruta = os.path.join(BASE_DIR, "mapas", f"{nombre}.json")
    mapa = Mapa.cargar(ruta, nombre)
    raiz = os.path.join(BASE_DIR, "vetas", "sesiones")
    res = analizar(raiz, mapa, margen)
    if not res:
        print("No hay grupos de choques con al menos 2 puntos.")
        return
    nuevos = []
    for i, r in enumerate(res, 1):
        x0, y0, x1, y1 = r["caja"]
        if r["dist_zona"] == 0:
            estado = f"dentro de «{r['zona']}»"
        elif r["dist_zona"] <= 8:
            estado = f"a {r['dist_zona']:.0f} u de «{r['zona']}» (zona corrida o chica)"
        else:
            estado = "SIN zona cerca"
            nuevos.append(r)
        print(f"{i}. {r['choques']} choques  x {x0}–{x1}  y {y0}–{y1}  {estado}  ({r['celdas_bloqueadas']} celdas bloqueadas adentro)")
    if "--aplicar" not in args:
        print("\nSolo informé. `--aplicar` agrega como zonas `estructura_N` los grupos que dicen SIN zona cerca"
              " y los que están a ≤ 8 u de una zona (corridas), con respaldo del mapa.")
        return
    a_agregar = [r for r in res if r["dist_zona"] > 0]
    if not a_agregar:
        print("Nada que agregar.")
        return
    Mapa.respaldar(ruta, "antes_de_estructuras")
    for r in a_agregar:
        x0, y0, x1, y1 = r["caja"]
        n = mapa.agregar_zona([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], mapa.nombre_libre("estructura"))
        print(f"Agregué {n}: x {x0}–{x1}  y {y0}–{y1}")
    mapa.guardar(ruta)


if __name__ == "__main__":
    main()
