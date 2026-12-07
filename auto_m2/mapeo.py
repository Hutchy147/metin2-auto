"""Modo Mapeo (tecla 7): anota por dónde caminás y dibuja el mapa en vivo.

El mouse se pone solo sobre la flecha del minimapa (así el juego muestra tu posición) y
vos caminás con WASD. Abajo a la izquierda del escritorio se abre una ventana con el mapa
armándose. Cada posición leída queda como «pisable». Teclas mientras el modo está prendido:
  F6  empieza / termina de grabar el CONTORNO (el borde exterior)
  F7  marca un vértice de zona prohibida      F8  cierra la zona (mín. 3 vértices)
  F9  cancela la zona en curso
El mapa se guarda cada 30 s y al apagar el modo (en `mapas/<mapa>.json`), y junto con él el terreno
(mosaico del minimapa, `mapas/<mapa>_terreno.png`). En la ventana del mapa se puede dibujar y borrar zonas
prohibidas con el mouse sobre el terreno (ver core/visor.py). Mientras la ventana del mapa tiene el foco el
juego no lo tiene y el modo espera: al volver al juego sigue solo.
"""
import ctypes
import logging
import math
import threading
import time
from pathlib import Path
from typing import Callable, Optional, Tuple

import cv2
import keyboard

from core.mapa import Mapa
from core.visor import Visor

log = logging.getLogger("automatizador")
MIN_ENTRE_PUNTOS = 3   # unidades entre dos puntos del contorno
SALTO_MAX = 14         # entre dos lecturas, más que esto no se rellena (teletransporte o lectura mala)


class Mapeador:
    def __init__(self, mapa: Mapa, ruta: Path, avisar: Callable[[str], None] = print, mosaico=None) -> None:
        self.mapa, self.ruta, self.avisar = mapa, Path(ruta), avisar
        self.mosaico = mosaico
        self.pos: Optional[Tuple[int, int]] = None
        self.previo: Optional[Tuple[int, int]] = None
        self.grabando = False
        self.mensaje, self.mensaje_t = "", 0.0
        self.lock = threading.Lock()
        self.visor = Visor(mapa, self.ruta, mosaico, avisar=self.avisar, lock=self.lock)

    @property
    def ruta_terreno(self) -> Path:
        return self.ruta.with_name(f"{self.ruta.stem}_terreno.png")

    def decir(self, txt: str) -> None:
        self.mensaje, self.mensaje_t = txt, time.time()
        self.visor.mensaje, self.visor.mensaje_t = txt, self.mensaje_t
        self.avisar(txt)

    def mostrar_ruta(self, desde, ruta, veta=None, texto: str = "") -> None:
        """Deja la ruta del bot a la vista en el visor (línea magenta hasta la veta). Lista vacía = la borra."""
        v = self.visor
        v.trazado, v.ruta_desde, v.ruta_texto = [tuple(p) for p in ruta], desde, texto
        if veta is not None:
            v.veta = veta

    # -- lo que pasa con cada posición leída ---------------------------------

    def terreno(self, pos: Tuple[int, int], frame) -> None:
        """Suma el recorte del minimapa de este cuadro al mosaico. Nunca frena la lectura de posición."""
        if self.mosaico is None or frame is None:
            return
        try:
            self.mosaico.agregar(pos, frame)
        except Exception:
            log.exception("No pude sumar el terreno al mosaico")

    def paso(self, pos: Tuple[int, int]) -> None:
        with self.lock:
            self.pos = pos
            if self.previo and math.hypot(pos[0] - self.previo[0], pos[1] - self.previo[1]) <= SALTO_MAX:
                for k in range(1, 5):   # rellenar entre dos lecturas
                    self.mapa.visitar(self.previo[0] + (pos[0] - self.previo[0]) * k / 4,
                                      self.previo[1] + (pos[1] - self.previo[1]) * k / 4)
            self.mapa.visitar(*pos)
            self.previo = pos
            c = self.mapa.contorno
            if self.grabando and (not c or math.hypot(pos[0] - c[-1][0], pos[1] - c[-1][1]) >= MIN_ENTRE_PUNTOS):
                c.append(pos)

    # -- teclas ---------------------------------------------------------------

    def contorno(self) -> None:
        with self.lock:
            if not self.grabando:
                self.mapa.contorno, self.grabando = [], True
                texto = "Grabando contorno: caminá todo el borde y volvé al inicio; F6 de nuevo para cerrar."
            else:
                self.grabando = False
                if len(self.mapa.contorno) < 10:
                    self.mapa.contorno = []
                    texto = "Contorno descartado: muy pocos puntos."
                else:
                    texto = f"Contorno cerrado con {len(self.mapa.contorno)} puntos."
        self.decir(texto)

    def vertice(self) -> None:
        if not self.pos:
            return
        with self.lock:
            n = self.mapa.marcar_vertice(*self.pos)
        self.decir(f"Vértice {n} de zona prohibida en {self.pos}")

    def cerrar_zona(self) -> None:
        with self.lock:
            nombre = self.mapa.cerrar_zona()
        self.decir(f"Zona prohibida cerrada: {nombre}" if nombre else "Faltan vértices (mínimo 3) para cerrar la zona.")

    def cancelar_zona(self) -> None:
        with self.lock:
            self.mapa.cancelar_zona()
        self.decir("Zona en curso cancelada.")

    def guardar(self) -> None:
        with self.lock:
            self.mapa.guardar(self.ruta)
        if self.mosaico is not None and self.mosaico.cuadros:
            try:
                self.mosaico.guardar(self.ruta_terreno)
            except Exception:
                log.exception("No pude guardar el mosaico del terreno")

    # -- ventana --------------------------------------------------------------

    def imagen(self):
        self.visor.pos, self.visor.grabando = self.pos, self.grabando
        return self.visor.render()


def _alto_pantalla() -> int:
    try:
        return int(ctypes.windll.user32.GetSystemMetrics(1))
    except Exception:
        return 1080


def correr_visor(m: Mapeador, parar: threading.Event, pos: Optional[Tuple[int, int]] = None) -> None:
    """Ventana «Mapa» abajo a la izquierda del escritorio (o en `pos`), hasta que `parar` se active."""
    nombre = "Mapa (modo 7)"
    try:
        cv2.namedWindow(nombre, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(nombre, lambda e, x, y, f, _p: m.visor.mouse(e, x, y, f))
        primera = True
        while not parar.is_set():
            img = m.imagen()
            if primera:
                x, y = pos if pos else (0, max(0, _alto_pantalla() - img.shape[0] - 70))
                cv2.moveWindow(nombre, x, y)
                try:
                    cv2.setWindowProperty(nombre, cv2.WND_PROP_TOPMOST, 1)
                except cv2.error:
                    pass
                primera = False
            cv2.imshow(nombre, img)
            k = cv2.waitKey(50)
            if k != -1:
                m.visor.tecla(k & 0xFF)
    except Exception:
        log.exception("Falló la ventana del mapa")
    finally:
        try:
            cv2.destroyWindow(nombre)
        except cv2.error:
            pass


def registrar_teclas(m: Mapeador) -> Callable[[], None]:
    """Engancha F6–F9 y devuelve la función que las saca."""
    hs = [keyboard.add_hotkey("f6", m.contorno), keyboard.add_hotkey("f7", m.vertice),
          keyboard.add_hotkey("f8", m.cerrar_zona), keyboard.add_hotkey("f9", m.cancelar_zona)]

    def sacar() -> None:
        for h in hs:
            try:
                keyboard.remove_hotkey(h)
            except (KeyError, ValueError):
                pass
    return sacar
