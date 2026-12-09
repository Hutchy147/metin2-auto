"""Verificación de zonas no caminables: el mapa ya trae las zonas prohibidas dibujadas (aproximadas). En vez de explorar a
ciegas, el personaje va al borde de cada zona, desde afuera, y camina hacia adentro: donde se frena está el borde real.

Para cada muestra del borde (una cada ~12 u) mide `desvio` = cuánto más afuera (+) o más adentro (-) del dibujo está el
borde real, y lo clasifica:
  ok        el borde real está a ±3 u del dibujo
  ampliar   se frenó antes de llegar al dibujo: la zona real es más grande (desvío > 0)
  achicar   se frenó más adentro: el dibujo se pasa de largo (desvío < 0)
  libre     llegó 14 u adentro sin frenarse: ahí se puede caminar, la zona sobra
No toca el mapa: deja `zonas.csv`, `resumen.json` y capturas en `mapas/sondeo/<fecha>/` para decidir el ajuste.
"""
import csv
import json
import math
import os
import statistics
import time
from typing import Callable, Dict, List, Optional, Tuple

from core.sondeo import MARGEN_PELIGRO, SALTO_TELEPORT, _cerca_de_poligono, _dentro, pasa_por_peligro

Punto = Tuple[float, float]
SEPARACION = 12.0       # unidades entre muestras a lo largo del borde
AFUERA = 20.0           # desde dónde se arranca (hacia afuera del borde)
ADENTRO = 14.0          # hasta dónde se camina (hacia adentro)
TOLERANCIA_OK = 3.0
MAX_SIN_ACCESO = 8      # arranques seguidos que no se alcanzan: se corta
CAB = ["t", "zona", "sx", "sy", "nx", "ny", "fin_x", "fin_y", "desvio", "resultado", "seg"]


def muestras_de_zona(poligono: List[Punto], separacion: float = SEPARACION) -> List[Tuple[Punto, Punto]]:
    """[(punto del borde, normal hacia afuera)] a lo largo de todo el contorno del polígono."""
    out = []
    n = len(poligono)
    for i in range(n):
        (ax, ay), (bx, by) = poligono[i], poligono[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        if L < 4.0:
            continue
        tx, ty = (bx - ax) / L, (by - ay) / L
        nx, ny = ty, -tx
        mx, my = (ax + bx) / 2, (ay + by) / 2
        if _dentro(poligono, mx + nx * 2.0, my + ny * 2.0):
            nx, ny = -nx, -ny
        k = max(1, int(L // separacion))
        for j in range(k):
            t = (j + 0.5) / k
            out.append(((ax + (bx - ax) * t, ay + (by - ay) * t), (nx, ny)))
    return out


def clasificar(desvio: float, llego: bool) -> str:
    if llego or desvio <= -(ADENTRO - 2.0):          # llegó (o se pasó) del fondo: se camina hasta ahí
        return "libre"
    if abs(desvio) <= TOLERANCIA_OK:
        return "ok"
    return "ampliar" if desvio > 0 else "achicar"


class VerificadorZonas:
    def __init__(self, camino, mapa, carpeta: str, avisar: Callable[[str], None] = print,
                 abortar: Callable[[], bool] = lambda: False, captura: Optional[Callable[[str], None]] = None,
                 reloj: Callable[[], float] = time.time, tiempo_punto: float = 12.0, tolerancia: float = 3.0,
                 hechas: Optional[List[Tuple[str, float, float]]] = None, solo: Optional[List[str]] = None) -> None:
        self.solo = set(solo or [])
        self.camino, self.mapa, self.carpeta = camino, mapa, carpeta
        self.avisar, self.abortar, self.captura, self.reloj = avisar, abortar, captura, reloj
        self.tiempo_punto, self.tolerancia = tiempo_punto, tolerancia
        self.hechas = list(hechas or [])
        self.resultados: Dict[str, List[Tuple[float, str]]] = {}
        self.hechos = 0
        os.makedirs(carpeta, exist_ok=True)

    def _csv(self, fila: list) -> None:
        ruta = os.path.join(self.carpeta, "zonas.csv")
        nuevo = not os.path.exists(ruta)
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if nuevo:
                w.writerow(CAB)
            w.writerow(fila)

    def _estado(self, total: int, pos, fin: bool = False, motivo: str = "") -> None:
        with open(os.path.join(self.carpeta, "estado.json"), "w", encoding="utf-8") as f:
            json.dump({"hechos": self.hechos, "total": total, "choques": 0, "pos": pos, "t": self.reloj(), "fin": fin,
                       "motivo": motivo}, f)

    def _resumen(self) -> None:
        res = {}
        for z, filas in self.resultados.items():
            vals = [d for d, r in filas if r in ("ok", "ampliar", "achicar")]
            cuenta = {r: sum(1 for _, x in filas if x == r) for r in ("ok", "ampliar", "achicar", "libre", "sin_acceso")}
            res[z] = {**cuenta, "desvio_mediano": round(statistics.median(vals), 1) if vals else None}
        with open(os.path.join(self.carpeta, "resumen.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1, ensure_ascii=False)

    def _libre_de_zonas(self, p: Punto, propia: str) -> bool:
        return not any(_dentro(z, *p) for n, z in self.mapa.zonas.items() if n != propia) and \
            not any(_cerca_de_poligono(z, p[0], p[1], MARGEN_PELIGRO) for n, z in self.mapa.zonas.items() if n.startswith("portal"))

    def _retroceder(self, segundos: float = 1.5) -> None:
        self.camino._mantener({"s"}, segundos)
        self.camino.soltar_todo()
        self.camino.dormir(0.3)

    def _pisable_cerca(self, p: Punto, radio: float = 8.0) -> bool:
        """¿Hay una celda ya pisada cerca? Un arranque en terreno desconocido (más allá de un borde) no se puede alcanzar."""
        c = self.mapa.celda
        for dx in (-radio, 0, radio):
            for dy in (-radio, 0, radio):
                if self.mapa.celdas.get((int((p[0] + dx) // c), int((p[1] + dy) // c))) == "p":
                    return True
        return False

    def _toca_escalera(self, p: Punto, margen: float = 6.0) -> bool:
        """Las escaleras buguean al personaje: ningún tramo de la verificación puede rozarlas."""
        return any(_cerca_de_poligono(z, p[0], p[1], margen) for n, z in self.mapa.zonas.items() if n.startswith("escalera"))

    def _tareas(self) -> List[Tuple[str, Punto, Punto, Punto, Punto]]:
        out = []
        ya = {(z, round(x), round(y)) for z, x, y in self.hechas}
        for nombre, poli in self.mapa.zonas.items():
            if nombre.startswith(("portal", "escalera")) or (self.solo and nombre not in self.solo):
                continue
            for s, n in muestras_de_zona(poli):
                if (nombre, round(s[0]), round(s[1])) in ya:
                    continue
                for afuera in (AFUERA, 12.0, 6.0):
                    a = (s[0] + n[0] * afuera, s[1] + n[1] * afuera)
                    tramo = [(a[0] + (s[0] - n[0] * ADENTRO - a[0]) * t / 6, a[1] + (s[1] - n[1] * ADENTRO - a[1]) * t / 6) for t in range(7)]
                    if any(self._toca_escalera(q) for q in tramo):
                        break
                    if self._libre_de_zonas(a, nombre) and not _dentro(poli, *a) and self._pisable_cerca(a):
                        out.append((nombre, s, n, a, (s[0] - n[0] * ADENTRO, s[1] - n[1] * ADENTRO)))
                        break
                else:
                    self.resultados.setdefault(nombre, []).append((0.0, "sin_acceso"))
        return out

    def correr(self) -> str:
        pend = self._tareas()
        total = len(pend)
        self.avisar(f"Zonas: {total} muestras de borde por verificar en {len({t[0] for t in pend})} zonas.")
        pos = self.camino._leer_estable()
        sin_acceso = saltos = 0
        while pend and not self.abortar():
            if pos is None:
                self.camino.dormir(1.0)
                pos = self.camino._leer_estable()
                sin_acceso += 1
                if sin_acceso >= MAX_SIN_ACCESO:
                    return self._fin(total, pos, "sin_posicion")
                continue
            tarea = min(pend, key=lambda t: math.hypot(t[3][0] - pos[0], t[3][1] - pos[1]))
            pend.remove(tarea)
            nombre, s, n, a, b = tarea
            if pasa_por_peligro(self.mapa, pos, a) or pasa_por_peligro(self.mapa, a, b):
                continue
            t0 = self.reloj()
            if hasattr(self.camino, "planificar") and hasattr(self.camino, "ruta_cruza_zona") and                     self.camino.ruta_cruza_zona(pos, a) and not self.camino.planificar(pos, a):
                self.resultados.setdefault(nombre, []).append((0.0, "sin_acceso"))      # no hay camino conocido: ni se intenta
                self._csv([round(t0, 1), nombre, *map(round, s), *map(lambda v: round(v, 2), n), "", "", "", "sin_ruta", 0])
                continue
            r = self.camino.ir_a(a, 6.0, 40.0)
            if r != "llego":                 # si arranca dentro de una zona dibujada, ir_a no sale: recta hasta el arranque
                self.camino._ir_directo(a, 6.0, 12.0)
                self.camino.soltar_todo()
                p2 = self.camino._leer_estable()
                r = "llego" if p2 is not None and math.hypot(p2[0] - a[0], p2[1] - a[1]) <= 9.0 else r
            if r != "llego":
                sin_acceso += 1
                self.resultados.setdefault(nombre, []).append((0.0, "sin_acceso"))
                self._csv([round(t0, 1), nombre, *map(round, s), *map(lambda v: round(v, 2), n), "", "", "", "sin_acceso", round(self.reloj() - t0, 1)])
                if sin_acceso >= MAX_SIN_ACCESO:
                    return self._fin(total, pos, "atascado")
                pos = self.camino._leer_estable() or pos
                continue
            sin_acceso = 0
            ini = self.camino._leer_estable()
            self.camino._ir_directo(b, self.tolerancia, self.tiempo_punto)
            self.camino.soltar_todo()
            self.camino.dormir(0.4)
            fin = self.camino._leer_estable()
            self.hechos += 1
            if fin is None:
                pos = None
                continue
            if ini is not None and math.hypot(fin[0] - ini[0], fin[1] - ini[1]) > SALTO_TELEPORT:
                saltos += 1
                self.avisar(f"Zonas: salto de posición {tuple(ini)} → {tuple(fin)} en la muestra de {nombre} ({tuple(map(round, s))}).")
                self._csv([round(t0, 1), nombre, *map(round, s), *map(lambda v: round(v, 2), n), *fin, "", "salto", round(self.reloj() - t0, 1)])
                if saltos >= 3:
                    return self._fin(total, fin, "salto_de_posicion")
                pos = fin
                continue
            llego = math.hypot(fin[0] - b[0], fin[1] - b[1]) <= self.tolerancia * 1.6
            desvio = (fin[0] - s[0]) * n[0] + (fin[1] - s[1]) * n[1]
            res = clasificar(desvio, llego)
            self.resultados.setdefault(nombre, []).append((desvio, res))
            self._csv([round(t0, 1), nombre, *map(round, s), *map(lambda v: round(v, 2), n), *fin, round(desvio, 1), res, round(self.reloj() - t0, 1)])
            self.mapa.visitar(int(fin[0]), int(fin[1]))
            if res in ("ampliar", "achicar") and self.captura:
                try:
                    self.captura(os.path.join(self.carpeta, f"zona_{self.hechos}.png"))
                except Exception:
                    pass
            if res != "libre":
                self._retroceder()
            pos = self.camino._leer_estable() or fin
            self._estado(total, pos)
            self._resumen()
        return self._fin(total, pos, "abortado" if self.abortar() else "terminado")

    def _fin(self, total: int, pos, motivo: str) -> str:
        self._estado(total, pos, True, motivo)
        self._resumen()
        self.avisar(f"Zonas terminado: {motivo}. {self.hechos} muestras.")
        return motivo
