"""Recolector de Banderolas (Mateo, 1/1/2027: otros bots dejan muchísimas tiradas). Camina por una zona y junta solo Banderolas: un clic en el
cartel, el personaje va y la levanta, y sigue con la próxima. No pega, no aprieta Z (levantaría cualquier cosa) y no elige enemigos.

Va libre por el mapa, de Banderola en Banderola (Mateo, 1/1: con una zona fija se volvía, y ellas van cayendo por todos lados). Cuando no ve
ninguna, camina hacia el montón de bolsitas más grande que se vea a lo lejos; si tampoco hay, gira la cámara y camina un tramo. No mira el
minimapa. Con `radio` mayor que 0 sí se queda en un cuadrado alrededor de donde se prendió (core/area_caza.py, el cuidador de la autocaza).

Puro: la pantalla, el mouse, el teclado y el reloj entran por parámetro, se prueba sin el juego.
"""
import json
import logging
import math
import os
import random
import threading
import time
import uuid
from typing import Any, Callable, List, Optional, Tuple

from core import area_caza, baules

log = logging.getLogger(__name__)

Punto = Tuple[int, int]
FRENADO, LLENO, OTRO_LADO, META = "frenado", "lleno", "otro_lado", "meta"


PIES = (398, 330)                # dónde queda el cartel de la que está pisando
AL_COSTADO = (18, 4)             # el clic va a la derecha del cartel: el dibujo del mouse tapa lo que tiene abajo a la derecha


def a_la_vista(frame: Any) -> List[Punto]:
    """Las Banderolas del piso que puede levantar cualquiera, de la más cercana a la más lejana. Las que tienen un nombre arriba son de otro
    (este modo no mata nada): no se tocan."""
    return [b for b in baules.banderolas(frame) if not baules.con_duenio(frame, *b)]


def _lejos(a: Punto, b: Punto) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Cuenta:
    """Cuántas Banderolas juntó esta PC desde que se empezó a contar, y cuántas hoy. Queda en un archivo: sobrevive a reiniciar el bot."""

    def __init__(self, ruta: str, hoy: Callable[[], str] = lambda: time.strftime("%Y-%m-%d")) -> None:
        self.ruta, self._hoy, self.total, self.dia, self.fecha = ruta, hoy, 0, 0, hoy()
        self.ident, self.otras, self.meta = uuid.uuid4().hex[:12], 0, 0      # quién es y qué dijo el panel la última vez (core/cuenta_comun.py)
        self._lock, guardado = threading.Lock(), False
        try:
            with open(ruta, encoding="utf-8") as f:
                d = json.load(f)
            self.total = int(d["total"])
            if d["fecha"] == self.fecha:
                self.dia = int(d["hoy"])
            self.otras, self.meta = int(d.get("otras", 0)), int(d.get("meta", 0))
            self.ident, guardado = str(d["id"]), True
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as e:
            if e.args != ("id",):                          # la cuenta de antes del 1/1 a la 1:10 no traía id: vale igual
                log.warning("Banderolas: no pude leer la cuenta guardada en %s; empieza de cero.", ruta)
                self.total = self.dia = 0
        if not guardado:
            self._guardar()                                # el id tiene que ser el mismo la próxima vez: si no, el panel la cuenta dos veces

    def sumar(self, n: int) -> None:
        with self._lock:
            if self._hoy() != self.fecha:
                self.fecha, self.dia = self._hoy(), 0
            self.total, self.dia = self.total + n, self.dia + n
            self._guardar()

    def de_hoy(self) -> int:
        return self.dia if self.fecha == self._hoy() else 0

    def de_las_otras(self, otras: int, meta: int) -> None:
        with self._lock:
            if (otras, meta) != (self.otras, self.meta):
                self.otras, self.meta = otras, meta
                self._guardar()

    def _guardar(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
            with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"id": self.ident, "total": self.total, "hoy": self.dia, "fecha": self.fecha, "otras": self.otras, "meta": self.meta}, f)
            os.replace(self.ruta + ".tmp", self.ruta)
        except OSError:
            log.exception("Banderolas: no pude guardar la cuenta")


class Recolector:
    CLICS = 2                    # por cada una; si no puede (hay algo en el medio) prueba con la que sigue
    TANDA_S = 20.0               # cada cuánto corta para ver si se llenó el inventario, aunque siga viendo más
    ZONA_S = 45.0                # cada cuánto lleva el mouse al minimapa para ver si se fue de la zona (1/1: cada 20 s molestaba)
    LLEGAR_S, QUIETO_S = 6.0, 1.5        # cuánto espera a que la levante; y cuánto si el personaje ni se movió
    MIRADAS, MIRADA_S = 2, 0.8           # giros de cámara (unos 70° cada uno) antes de irse: desde arriba ya se ve todo alrededor
    TRAMO_S = (3.0, 5.0)
    LEJOS_MAX = 8                # tramos seguidos hacia un montón al que no llega: puede no serlo, cambia de rumbo
    SIN_JUNTAR_S = 300.0         # avisa si pasa este rato sin juntar ninguna
    MIRAR = 0.12

    def __init__(self, *, foto: Callable[[], Any], clic: Callable[[Punto], bool], leer: Callable[[], Optional[Tuple[float, float]]],
                 apretar: Callable[[str], None], soltar: Callable[[str], None], dormir: Callable[[float], Any], reloj: Callable[[], float],
                 puede: Callable[[], bool], parar: Callable[[], bool], radio: float = 0.0, avisar: Callable[[str], None] = lambda t: None, sumar: Callable[[int], None] = lambda n: None,
                 llego: Callable[[], bool] = lambda: False, rng: Any = random,
                 cambio_entre: Callable[[Any, Any], Optional[float]] = area_caza.cambio_entre, cuidador: Callable = area_caza.Cuidador) -> None:
        self.foto, self.clic, self.leer = foto, clic, leer
        self.apretar, self.soltar, self.dormir, self.reloj = apretar, soltar, dormir, reloj
        self.puede, self.parar, self.radio, self.rng, self.cambio_entre = puede, parar, radio, rng, cambio_entre
        self._cuidador, self.cuidador, self._dichas = cuidador, None, 0
        self.sumar, self.llego = sumar, llego
        self.avisar, self._derecha, self._seguidos = avisar, "e", 0
        self.juntadas = self.tramos = 0
        self._chat: List[Tuple[int, int]] = []

    # -- piezas ---------------------------------------------------------------
    def _esperar(self, segundos: float) -> bool:
        while segundos > 1e-6:
            if self.parar() or not self.puede():
                return False
            paso = min(0.1, segundos)
            self.dormir(paso)
            segundos -= paso
        return not self.parar() and self.puede()

    def _tecla(self, t: str, segundos: float, mirar: bool = False) -> bool:
        """Mantiene la tecla. Con `mirar`, la suelta apenas aparece una Banderola. True si apareció."""
        self.apretar(t)
        try:
            while segundos > 1e-6:
                paso = min(self.MIRAR, segundos)
                if not self._esperar(paso):
                    return False
                segundos -= paso
                if mirar and a_la_vista(self.foto()):
                    return True
        finally:
            self.soltar(t)
        return False

    def anclar(self) -> bool:
        """La zona: un cuadrado alrededor de donde está ahora. False si no pudo leer la posición."""
        for _ in range(10):
            p = self.leer()
            if p:
                r = self.radio
                area = area_caza.Area(p[0] - r, p[1] - r, p[0] + r, p[1] + r)
                self.cuidador = self._cuidador(area, leer=self.leer, apretar=self.apretar, soltar=self.soltar, dormir=self.dormir,
                                               reloj=self.reloj, puede=lambda: self.puede() and not self.parar(), foto=self.foto,
                                               medio=r * 0.8, lejos=r + 60.0)      # vuelve a entrar y sigue, sin ir hasta el medio
                log.info("Banderolas: la zona es X %.0f a %.0f, Y %.0f a %.0f.", *(area.x0, area.x1, area.y0, area.y1))
                return True
            if not self._esperar(0.3):
                return False
        return False

    # -- juntar ---------------------------------------------------------------
    def juntar(self) -> bool:
        """Va por las que se ven, de a una, hasta que no quede ninguna o pase la tanda. False si no pudo con ninguna (o no había)."""
        fallos, alguna, desde = 0, False, self.reloj()
        while not self.parar() and self.puede() and not self.llego() and self.reloj() - desde < self.TANDA_S:
            f = self.foto()
            vistas, self._chat = a_la_vista(f), baules.recibidas(f)
            turno = fallos // self.CLICS
            if turno >= len(vistas):
                return alguna
            x, y = vistas[turno]
            if not self.clic((x + AL_COSTADO[0], y + AL_COSTADO[1])):
                return alguna
            if self._la_levanto(vistas[turno]):
                fallos, alguna = 0, True
                if self.juntadas // 25 != self._dichas:
                    self._dichas = self.juntadas // 25
                    log.info("Banderolas: %d juntadas.", self.juntadas)
            else:
                fallos += 1
        return alguna

    def _la_levanto(self, cual: Punto) -> bool:
        """Espera a que el juego diga «Recibido Banderola», o a que el cartel llegue a los pies del personaje y desaparezca."""
        desde = movio = self.reloj()
        antes, perdida = self.foto(), 0
        while self._esperar(self.MIRAR):
            f, ahora = self.foto(), self.reloj()
            chat = baules.recibidas(f)
            n, self._chat = baules.nuevas(self._chat, chat), chat
            if n:
                self.juntadas += n
                self.sumar(n)
                return True
            sigue = min(a_la_vista(f), key=lambda b: _lejos(b, cual), default=None)
            if sigue and _lejos(sigue, cual) < 45:
                cual, perdida = sigue, 0
            else:
                perdida += 1
                if perdida >= 5:                           # ya no está: la levantó alguien, este u otro
                    return _lejos(cual, PIES) < 90
            c = self.cambio_entre(antes, f)
            if c is None or c >= area_caza.IMAGEN_QUIETA:
                movio = ahora
            antes = f
            if ahora - desde > self.LLEGAR_S or ahora - movio > self.QUIETO_S:
                return False
        return False

    # -- buscar ---------------------------------------------------------------
    def buscar(self) -> bool:
        """Mira alrededor y, si no hay, camina un tramo para otro lado. True si apareció alguna."""
        for n in range(self.MIRADAS + 1):
            x = baules.bolsitas_lejos(self.foto()) if self._seguidos < self.LEJOS_MAX else None
            if x is not None:
                self._seguidos += 1
                self._apuntar(x)
                return self.caminar(derecho=True)
            if n < self.MIRADAS and self._tecla("e", self.MIRADA_S, mirar=True):
                return True
            if self.parar() or not self.puede():
                return False
        self._seguidos = 0
        return self.caminar()

    def _apuntar(self, x: int) -> None:
        """Gira la cámara hasta dejar el montón más o menos al frente. Si se aleja del medio, estaba girando al revés."""
        falta = (x - 400) / 400
        if abs(falta) < 0.12:
            return
        izquierda = "q" if self._derecha == "e" else "e"
        self._tecla(self._derecha if falta > 0 else izquierda, 0.25 * abs(falta))
        ahora = baules.bolsitas_lejos(self.foto())
        if ahora is not None and abs(ahora - 400) > abs(x - 400) + 40:
            self._derecha = izquierda

    def caminar(self, derecho: bool = False) -> bool:
        if not derecho:
            self._tecla(self.rng.choice("qe"), self.rng.uniform(0.1, 0.6))      # más o menos derecho: dando vueltas pasa por donde ya juntó
        self.tramos += 1
        antes = self.foto()
        if self._tecla("w", self.rng.uniform(*self.TRAMO_S), mirar=True):
            return True
        c = self.cambio_entre(antes, self.foto())
        if c is not None and c < area_caza.IMAGEN_QUIETA:          # contra una pared: un paso al costado y media vuelta
            self._tecla(self.rng.choice("ad"), 0.8)
            self._tecla("e", math.pi / area_caza.GIRO_E)
        return False

    # -- todo junto -----------------------------------------------------------
    def correr(self) -> str:
        """Hasta que lo frenen, se llene el inventario o aparezca en otro lado del mapa. Dice por qué terminó."""
        zona = junto = self.reloj()
        antes = 0
        while not self.parar():
            if self.llego():
                return META
            if not self.puede():
                self.dormir(0.3)
                continue
            if self.radio > 0 and self.cuidador is None and not self.anclar():
                if not self.parar() and self.puede():
                    log.warning("Banderolas: no puedo leer la posición; pruebo de nuevo.")
                self.dormir(1.0)
                continue
            if baules.inventario_lleno(self.foto()):
                return LLENO
            if self.juntadas != antes:
                antes, junto = self.juntadas, self.reloj()
            elif self.reloj() - junto >= self.SIN_JUNTAR_S:
                junto = self.reloj()
                self.avisar(f"hace {self.SIN_JUNTAR_S / 60:.0f} minutos que no junto ninguna Banderola. Fijate dónde está el personaje.")
            if self.juntar():
                self._seguidos = 0
            else:
                self.buscar() if not a_la_vista(self.foto()) else self.caminar()       # si las que ve no las puede levantar, sigue de largo
            if self.cuidador and not self.parar() and self.puede() and self.reloj() - zona >= self.ZONA_S:
                zona = self.reloj()
                if self.cuidador.revisar() == area_caza.LEJOS:
                    return OTRO_LADO
        return FRENADO
