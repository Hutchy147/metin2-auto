"""Visor interactivo del mapa: terreno de fondo (mosaico del minimapa), celdas y zonas prohibidas.

Se maneja con el mouse dentro de la ventana:
  rueda            zoom (sobre el punto donde está el mouse)
  arrastrar        mover la vista
  clic izquierdo   agrega un vértice a la zona prohibida que estás dibujando
  clic derecho     con una zona en curso: saca el último vértice;
                   sin zona en curso: borra la zona prohibida que está bajo el mouse
Teclas (con la ventana del mapa al frente):
  Enter  cierra la zona (mínimo 3 vértices) y la guarda      Esc  cancela la zona en curso
  U      deshace el último cambio de zonas                   +/-  opacidad del terreno
  F      encuadra todo                                       G    guarda el mapa

Toda alta o baja de zonas hace un respaldo del archivo del mapa (una vez por sesión) y guarda al instante.
"""
import contextlib
import math
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from core.mapa import BLOQUEADA, PISABLE, Mapa

ANCHO, ALTO, BARRA = 640, 520, 44
UMBRAL_CLIC = 4          # px: menos que esto entre apretar y soltar es un clic, no un arrastre
ESCALA_MIN, ESCALA_MAX = 0.5, 24.0


class Visor:
    def __init__(self, mapa: Mapa, ruta=None, mosaico=None, avisar: Callable[[str], None] = print,
                 lock=None) -> None:
        self.mapa, self.mosaico, self.avisar = mapa, mosaico, avisar
        self.ruta = Path(ruta) if ruta else None
        self.lock = lock or contextlib.nullcontext()
        self.pos: Optional[Tuple[int, int]] = None
        self.grabando = False
        self.trazado: List[Tuple[float, float]] = []   # ruta trazada por el bot (desde `ruta_desde` hasta la veta)
        self.ruta_desde: Optional[Tuple[float, float]] = None
        self.veta: Optional[Tuple[float, float]] = None
        self.ruta_texto = ""
        self.mensaje, self.mensaje_t = "", 0.0
        self.escala, self.alpha = 3.0, 0.85
        self.cx = self.cy = 0.0
        self.poligono: List[Tuple[int, int]] = []
        self.historial: List[Dict[str, List[Tuple[int, int]]]] = []
        self.cursor: Optional[Tuple[float, float]] = None
        self._abajo: Optional[Tuple[int, int, float, float, bool]] = None
        self._respaldado = False
        self._cache: Tuple[int, Optional[np.ndarray]] = (-1, None)
        self.encuadrar()

    # ---- coordenadas
    def pantalla(self, x: float, y: float) -> Tuple[int, int]:
        return int(round((x - self.cx) * self.escala + ANCHO / 2)), int(round((y - self.cy) * self.escala + ALTO / 2))

    def mundo(self, sx: float, sy: float) -> Tuple[float, float]:
        return (sx - ANCHO / 2) / self.escala + self.cx, (sy - ALTO / 2) / self.escala + self.cy

    def encuadrar(self) -> None:
        xs: List[float] = []
        ys: List[float] = []
        c = self.mapa.celda
        for (cx, cy) in self.mapa.celdas:
            xs += [cx * c, cx * c + c]
            ys += [cy * c, cy * c + c]
        for poli in list(self.mapa.zonas.values()) + [self.mapa.contorno]:
            xs += [p[0] for p in poli]
            ys += [p[1] for p in poli]
        m = self.mosaico
        if m is not None and getattr(m, "cuenta", None) is not None and m.cuenta.size:
            xs += [m.x0, m.x0 + m.cuenta.shape[1]]
            ys += [m.y0, m.y0 + m.cuenta.shape[0]]
        for q in ([self.pos] if self.pos else []) + list(self.trazado) + ([self.veta] if self.veta else []):
            xs.append(q[0])
            ys.append(q[1])
        if not xs:
            self.cx, self.cy, self.escala = 0.0, 0.0, 3.0
            return
        w, h = max(40.0, max(xs) - min(xs)), max(40.0, max(ys) - min(ys))
        self.escala = float(np.clip(min(ANCHO / (w * 1.1), ALTO / (h * 1.1)), ESCALA_MIN, ESCALA_MAX))
        self.cx, self.cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2

    # ---- guardado y deshacer
    def _decir(self, txt: str) -> None:
        import time
        self.mensaje, self.mensaje_t = txt, time.time()
        self.avisar(txt)

    def _guardar(self) -> None:
        if not self.ruta:
            return
        if not self._respaldado:
            Mapa.respaldar(self.ruta, "antes_de_dibujar")
            self._respaldado = True
        self.mapa.guardar(self.ruta)

    def _recordar(self) -> None:
        self.historial.append({n: list(p) for n, p in self.mapa.zonas.items()})
        del self.historial[:-30]

    def cerrar_poligono(self) -> Optional[str]:
        with self.lock:
            if len(self.poligono) < 3:
                self._decir("Faltan vértices: hacen falta al menos 3 para cerrar la zona.")
                return None
            self._recordar()
            nombre = self.mapa.agregar_zona(self.poligono)
            self.poligono = []
            self._guardar()
        self._decir(f"Zona prohibida «{nombre}» guardada. U la deshace.")
        return nombre

    def cancelar_poligono(self) -> None:
        self.poligono = []
        self._decir("Zona en curso cancelada.")

    def deshacer(self) -> bool:
        with self.lock:
            if not self.historial:
                self._decir("No hay nada que deshacer.")
                return False
            self.mapa.zonas = self.historial.pop()
            self._guardar()
        self._decir("Cambio de zonas deshecho.")
        return True

    def borrar_en(self, x: float, y: float) -> Optional[str]:
        with self.lock:
            nombre = self.mapa.en_zona_prohibida(x, y)
            if not nombre:
                self._decir("Ahí no hay ninguna zona prohibida.")
                return None
            self._recordar()
            self.mapa.borrar_zona(nombre)
            self._guardar()
        self._decir(f"Zona «{nombre}» borrada. U la recupera.")
        return nombre

    # ---- entrada
    def mouse(self, evento: int, sx: int, sy: int, flags: int = 0) -> None:
        sy -= BARRA
        self.cursor = self.mundo(sx, sy)
        if evento == cv2.EVENT_LBUTTONDOWN:
            self._abajo = (sx, sy, self.cx, self.cy, False)
        elif evento == cv2.EVENT_MOUSEMOVE and self._abajo and flags & cv2.EVENT_FLAG_LBUTTON:
            x0, y0, cx0, cy0, movido = self._abajo
            if movido or math.hypot(sx - x0, sy - y0) > UMBRAL_CLIC:
                self._abajo = (x0, y0, cx0, cy0, True)
                self.cx, self.cy = cx0 - (sx - x0) / self.escala, cy0 - (sy - y0) / self.escala
        elif evento == cv2.EVENT_LBUTTONUP and self._abajo:
            movido = self._abajo[4]
            self._abajo = None
            if not movido:
                x, y = self.mundo(sx, sy)
                self.poligono.append((int(round(x)), int(round(y))))
        elif evento == cv2.EVENT_RBUTTONDOWN:
            if self.poligono:
                self.poligono.pop()
            else:
                self.borrar_en(*self.mundo(sx, sy))
        elif evento == cv2.EVENT_MOUSEWHEEL:
            delta = cv2.getMouseWheelDelta(flags)
            self.zoom(1.25 if delta > 0 else 0.8, sx, sy)

    def zoom(self, factor: float, sx: float, sy: float) -> None:
        antes = self.mundo(sx, sy)
        self.escala = float(np.clip(self.escala * factor, ESCALA_MIN, ESCALA_MAX))
        despues = self.mundo(sx, sy)
        self.cx += antes[0] - despues[0]
        self.cy += antes[1] - despues[1]

    def tecla(self, k: int) -> None:
        if k in (13, 10):
            self.cerrar_poligono()
        elif k == 27:
            self.cancelar_poligono()
        elif k in (ord("u"), ord("U")):
            self.deshacer()
        elif k in (ord("+"), ord("=")):
            self.alpha = min(1.0, self.alpha + 0.1)
        elif k in (ord("-"), ord("_")):
            self.alpha = max(0.0, self.alpha - 0.1)
        elif k in (ord("f"), ord("F")):
            self.encuadrar()
        elif k in (ord("g"), ord("G")):
            with self.lock:
                self._guardar()
            self._decir("Mapa guardado.")

    # ---- dibujo
    def _terreno(self) -> Optional[np.ndarray]:
        m = self.mosaico
        if m is None or getattr(m, "cuenta", None) is None or not m.cuenta.size:
            return None
        if self._cache[0] != m.cuadros or self._cache[1] is None:
            self._cache = (m.cuadros, m.imagen())
        return self._cache[1]

    def render(self) -> np.ndarray:
        lienzo = np.full((ALTO, ANCHO, 3), 25, np.uint8)
        terreno = self._terreno()
        if terreno is not None and self.alpha > 0:
            s = self.escala
            M = np.float32([[s, 0, (self.mosaico.x0 - self.cx) * s + ANCHO / 2],
                            [0, s, (self.mosaico.y0 - self.cy) * s + ALTO / 2]])
            modo = cv2.INTER_LINEAR if s < 6 else cv2.INTER_NEAREST
            img = cv2.warpAffine(terreno, M, (ANCHO, ALTO), flags=modo, borderValue=(25, 25, 25))
            cub = cv2.warpAffine((self.mosaico.cuenta > 0).astype(np.uint8) * 255, M, (ANCHO, ALTO),
                                 flags=cv2.INTER_NEAREST) > 0
            lienzo[cub] = (lienzo[cub] * (1 - self.alpha) + img[cub] * self.alpha).astype(np.uint8)

        with self.lock:
            celdas = list(self.mapa.celdas.items())
            zonas = {n: list(p) for n, p in self.mapa.zonas.items()}
            contorno = list(self.mapa.contorno)
            c = self.mapa.celda
        capa = lienzo.copy()
        for (cx, cy), v in celdas:
            a = self.pantalla(cx * c, cy * c)
            b = self.pantalla(cx * c + c, cy * c + c)
            if b[0] < 0 or b[1] < 0 or a[0] > ANCHO or a[1] > ALTO:
                continue
            cv2.rectangle(capa, a, (max(a[0] + 1, b[0] - 1), max(a[1] + 1, b[1] - 1)),
                          (80, 190, 80) if v == PISABLE else (60, 60, 230), -1)
        for poli in zonas.values():
            cv2.fillPoly(capa, [np.array([self.pantalla(*p) for p in poli], np.int32)], (50, 50, 230))
        lienzo = cv2.addWeighted(capa, 0.35, lienzo, 0.65, 0)
        for n, poli in zonas.items():
            pts = np.array([self.pantalla(*p) for p in poli], np.int32)
            cv2.polylines(lienzo, [pts], True, (70, 70, 255), 2)
            cv2.putText(lienzo, n, tuple(int(v) for v in pts[0]), 0, 0.4, (80, 210, 255), 1)
        if len(contorno) >= 2:
            cv2.polylines(lienzo, [np.array([self.pantalla(*p) for p in contorno], np.int32)],
                          len(contorno) >= 3 and not self.grabando, (230, 200, 60), 1)
        if self.poligono:
            pts = [self.pantalla(*p) for p in self.poligono]
            cv2.polylines(lienzo, [np.array(pts, np.int32)], False, (0, 220, 255), 2)
            if self.cursor:
                cv2.line(lienzo, pts[-1], self.pantalla(*self.cursor), (0, 160, 190), 1)
            for p in pts:
                cv2.circle(lienzo, p, 4, (0, 220, 255), -1)
        ruta, desde, veta = list(self.trazado), self.ruta_desde, self.veta
        if ruta and desde:                                       # la línea que va a seguir el bot
            pts = [self.pantalla(*q) for q in [desde] + ruta]
            cv2.polylines(lienzo, [np.array(pts, np.int32)], False, (0, 0, 0), 5)
            cv2.polylines(lienzo, [np.array(pts, np.int32)], False, (255, 0, 255), 2)
            for q in pts[1:-1]:
                cv2.circle(lienzo, q, 4, (255, 0, 255), -1)
        if veta:                                                 # la veta: una cruz amarilla
            v = self.pantalla(*veta)
            cv2.drawMarker(lienzo, v, (0, 0, 0), cv2.MARKER_TILTED_CROSS, 16, 4)
            cv2.drawMarker(lienzo, v, (0, 255, 255), cv2.MARKER_TILTED_CROSS, 16, 2)
        if self.pos:
            p = self.pantalla(*self.pos)
            cv2.circle(lienzo, p, 5, (255, 255, 255), -1)
            cv2.circle(lienzo, p, 7, (0, 0, 0), 1)

        barra = np.zeros((BARRA, ANCHO, 3), np.uint8)
        import time
        with self.lock:
            resumen = self.mapa.resumen()
        cv2.putText(barra, resumen[:100], (6, 16), 0, 0.45, (230, 230, 230), 1)
        if self.ruta_texto and self.trazado:
            txt, col = self.ruta_texto, (255, 0, 255)
        elif self.mensaje and time.time() - self.mensaje_t < 5:
            txt, col = self.mensaje, (0, 200, 255)
        elif self.poligono:
            txt, col = f"Zona en curso: {len(self.poligono)} vértices · Enter cierra · clic der. saca uno · Esc cancela", (0, 220, 255)
        else:
            txt, col = "Clic: vértice · rueda: zoom · arrastrar: mover · clic der. sobre zona: borrar · U deshacer", (170, 170, 170)
        cv2.putText(barra, txt[:104], (6, 36), 0, 0.42, col, 1)
        return np.vstack([barra, lienzo])
