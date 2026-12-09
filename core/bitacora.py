"""Bitácora de la sesión de Minar: lo que hace falta para revisar una corrida sin leer el log entero.

Solo escribe en disco, nunca levanta. En la carpeta de la sesión deja:
  eventos.csv  una fila por hecho: hora, canal, posición, tipo y detalle (avisos del radar, alertas de zona, frenos)
  trazo.csv    la posición cada ~2 s (hora, x, y): se dibuja sobre el mapa para ver por dónde caminó de verdad
  zonas/       captura de cada vez que roza o entra a una zona prohibida (escaleras, kioscos, sifón…)
  resumen.md   al cerrar: cuántos eventos de cada tipo, zonas rozadas y cuántas veces, motivo del fin
"""
import csv
import math
import os
import time
from collections import Counter
from typing import Callable, Dict, Optional, Tuple

from core.sondeo import _cerca_de_poligono, _dentro

Punto = Tuple[float, float]
CERCA = 8.0                  # unidades al borde de una zona: «roza»
ENFRIAR_ZONA = 6.0           # segundos entre dos alertas de la misma zona
CAB_EVENTOS = ["hora", "canal", "x", "y", "tipo", "detalle"]


class Bitacora:
    def __init__(self, carpeta: str, mapa=None, canal: Callable[[], str] = lambda: "", reloj: Callable[[], float] = time.time,
                 cada_trazo: float = 2.0, max_capturas: int = 60) -> None:
        self.carpeta, self.mapa, self.canal, self.reloj = carpeta, mapa, canal, reloj
        self.cada_trazo, self.max_capturas = cada_trazo, max_capturas
        self._trazo_t = float("-inf")
        self._zona_t: Dict[str, float] = {}
        self.tipos: Counter = Counter()
        self.zonas: Counter = Counter()
        self.pos: Optional[Punto] = None
        self._capturas = 0
        self._t0 = reloj()
        os.makedirs(carpeta, exist_ok=True)

    def _hora(self) -> str:
        return time.strftime("%H:%M:%S", time.localtime(self.reloj()))

    def _csv(self, nombre: str, cab: list, fila: list) -> None:
        try:
            ruta = os.path.join(self.carpeta, nombre)
            nuevo = not os.path.exists(ruta)
            with open(ruta, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if nuevo:
                    w.writerow(cab)
                w.writerow(fila)
        except Exception:
            pass

    def evento(self, tipo: str, detalle: str = "", pos: Optional[Punto] = None) -> None:
        p = pos or self.pos
        self.tipos[tipo] += 1
        self._csv("eventos.csv", CAB_EVENTOS, [self._hora(), self.canal(), *(p if p else ("", "")), tipo, detalle])

    def posicion(self, p: Optional[Punto], frame_fn: Optional[Callable[[], object]] = None) -> None:
        """Cada lectura de posición: trazo cada `cada_trazo` s y alerta si roza una zona prohibida."""
        if p is None:
            return
        self.pos = (p[0], p[1])
        ahora = self.reloj()
        if ahora - self._trazo_t >= self.cada_trazo:
            self._trazo_t = ahora
            self._csv("trazo.csv", ["hora", "x", "y"], [self._hora(), p[0], p[1]])
        if self.mapa is None:
            return
        for nombre, poli in self.mapa.zonas.items():
            dentro = _dentro(poli, p[0], p[1])
            if not dentro and not _cerca_de_poligono(poli, p[0], p[1], CERCA):
                continue
            if ahora - self._zona_t.get(nombre, float("-inf")) < ENFRIAR_ZONA:
                continue
            self._zona_t[nombre] = ahora
            self.zonas[nombre] += 1
            self.evento("dentro_de_zona" if dentro else "cerca_de_zona", nombre, p)
            if frame_fn and self._capturas < self.max_capturas:
                try:
                    import cv2
                    os.makedirs(os.path.join(self.carpeta, "zonas"), exist_ok=True)
                    cv2.imwrite(os.path.join(self.carpeta, "zonas", f"{time.strftime('%H%M%S', time.localtime(ahora))}_{nombre}.png"), frame_fn())
                    self._capturas += 1
                except Exception:
                    pass

    def cerrar(self, motivo: str = "") -> None:
        try:
            dur = (self.reloj() - self._t0) / 60
            lineas = [f"# Resumen de la sesión", f"- Duración: {dur:.1f} min", f"- Fin: {motivo or 'frenado'}", "", "## Eventos"]
            lineas += [f"- {t}: {n}" for t, n in self.tipos.most_common()] or ["- (ninguno)"]
            lineas += ["", "## Zonas rozadas o pisadas"]
            lineas += [f"- {z}: {n} veces" for z, n in self.zonas.most_common()] or ["- ninguna"]
            with open(os.path.join(self.carpeta, "resumen.md"), "w", encoding="utf-8") as f:
                f.write("\n".join(lineas) + "\n")
        except Exception:
            pass
