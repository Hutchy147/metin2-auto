"""El área de la autocaza: un rectángulo del mapa del que el personaje no tiene que salir (Mateo, 28/12).

La autocaza del juego sigue prendida todo el tiempo: si el personaje sale, se lo lleva hacia el medio con el teclado mientras ella anda. Como
tira para su lado, acá no hay ruta ni calibración aparte: se camina un tramo corto, se mira hacia dónde fue de verdad, se corrige y se
sigue. W va hacia donde mira la cámara y S al revés; Q/E giran la cámara. La autocaza mueve al personaje pero no a la cámara, así que el
rumbo aprendido sirve para la próxima salida.

De la visión de Minar (core/caminante.py) usa las dos medidas que no necesitan el mapa dibujado: cuánto giró de verdad la cámara y si la
imagen quedó quieta caminando (una pared). La ruta con zonas prohibidas no: de Arañas 2 no hay mapa.

Puro: la pantalla, el teclado y el reloj entran por parámetro, se prueba sin el juego.

config.json:
    "area_caza": {"activo": true, "esquinas": [[163, 649], [210, 697]], "medio": 6, "lejos": 60}
    `medio`: a cuántas unidades del centro se da por llegado.
"""
import logging
import math
from typing import Any, Callable, NamedTuple, Optional, Set, Tuple

import cv2
import numpy as np

from core.giro import rotacion_entre

log = logging.getLogger(__name__)

Punto = Tuple[float, float]
ADENTRO, SIN_LECTURA, DUDOSA, LEJOS = "adentro", "sin_lectura", "dudosa", "lejos"
VOLVIO, CORTADO, NO_PUDO = "volvio", "cortado", "no_pudo"

GIRO_E = math.radians(90.0)     # rad/s con E, medido por imagen en seis corridas de Minar (77 a 97°/s)
VELOCIDAD = 6.0                 # u/s con W, de las mismas corridas
IMAGEN_QUIETA = 6.0             # como en Minar: caminando la imagen cambia 20 a 45; contra una pared, 0 a 4
SIN_MEJORAR_S = 12.0            # ya adentro y sin acercarse más al medio en ese rato: hasta ahí se pudo
RUMBO_FRESCO_S = 20.0           # pasado ese rato pudieron girar la cámara a mano: la primera medida que no coincide manda


def _envolver(a: float) -> float:
    return math.atan2(math.sin(a), math.cos(a))


def giro_entre(antes: Any, despues: Any) -> Optional[float]:
    """Cuánto giró la cámara entre dos cuadros, en radianes del mapa (la imagen gira al revés). None si no se puede medir."""
    if not isinstance(antes, np.ndarray) or not isinstance(despues, np.ndarray):
        return None
    r = rotacion_entre(antes, despues)
    return None if r is None else -r


def cambio_entre(antes: Any, despues: Any) -> Optional[float]:
    """Diferencia media (0 a 255) entre dos cuadros, sin la interfaz: la misma cuenta que `Caminante._cambio_de_imagen`."""
    if not isinstance(antes, np.ndarray) or not isinstance(despues, np.ndarray) or antes.shape != despues.shape:
        return None
    a, b = (cv2.resize(cv2.cvtColor(f[120:520, 0:640], cv2.COLOR_BGR2GRAY), (80, 50)).astype("float32") for f in (antes, despues))
    return float(abs(a - b).mean())


def _entre(v: float, minimo: float, maximo: float) -> float:
    return max(minimo, min(maximo, v))


class Area(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def medio(self) -> Punto:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2

    def distancia(self, p: Punto) -> float:
        """Cuánto le falta para entrar; 0 si ya está adentro."""
        return math.hypot(_entre(p[0], self.x0, self.x1) - p[0], _entre(p[1], self.y0, self.y1) - p[1])

    def al_medio(self, p: Punto) -> float:
        return math.hypot(self.medio[0] - p[0], self.medio[1] - p[1])


def de_config(cfg: Any) -> Optional[Area]:
    """El área de `area_caza` en config.json, con las esquinas en cualquier orden. None si está apagada o mal escrita."""
    if not isinstance(cfg, dict) or not cfg.get("activo"):
        return None
    try:
        (xa, ya), (xb, yb) = cfg["esquinas"]
        a = Area(min(float(xa), float(xb)), min(float(ya), float(yb)), max(float(xa), float(xb)), max(float(ya), float(yb)))
    except (KeyError, TypeError, ValueError):
        log.warning("Área: no entiendo «area_caza.esquinas»; van dos esquinas opuestas, como [[163, 649], [210, 697]].")
        return None
    if a.x1 - a.x0 < 10 or a.y1 - a.y0 < 10:
        log.warning("Área: el rectángulo es muy chico (menos de 10 unidades de lado): no lo uso.")
        return None
    return a


class Cuidador:
    """`leer()`: la posición o None. `puede()`: False si el juego perdió el foco, frenaron el modo o el bot está usando el mouse para otra
    cosa; entonces se suelta todo en el momento. `foto()`: el cuadro del juego, para las medidas por imagen (None: sin ellas)."""

    PASO = 0.1                  # cada cuánto mira `puede()` con una tecla apretada

    def __init__(self, area: Area, *, leer: Callable[[], Optional[Punto]], apretar: Callable[[str], None], soltar: Callable[[str], None],
                 dormir: Callable[[float], Any], reloj: Callable[[], float], puede: Callable[[], bool] = lambda: True,
                 foto: Callable[[], Any] = lambda: None, giro_entre: Callable[[Any, Any], Optional[float]] = giro_entre,
                 cambio_entre: Callable[[Any, Any], Optional[float]] = cambio_entre,
                 medio: float = 6.0, lejos: float = 60.0, tope: float = 40.0) -> None:
        self.area, self._leer, self._apretar, self._soltar = area, leer, apretar, soltar
        self._dormir, self.reloj, self.puede = dormir, reloj, puede
        self._foto, self._giro_entre, self._cambio_entre = foto, giro_entre, cambio_entre
        self.medio, self.lejos, self.tope = medio, lejos, tope
        self.rumbo: Optional[float] = None      # hacia dónde mira la cámara, en radianes del mapa
        self._t_rumbo = float("-inf")
        self.giro, self.velocidad = GIRO_E, VELOCIDAD
        self.posicion: Optional[Punto] = None
        self._apretadas: Set[str] = set()

    # -- teclas y lecturas ----------------------------------------------------
    def _teclas(self, quiero: Set[str]) -> None:
        for t in self._apretadas - quiero:
            self._soltar(t)
        for t in quiero - self._apretadas:
            self._apretar(t)
        self._apretadas = set(quiero)

    def _esperar(self, segundos: float) -> bool:
        while segundos > 1e-6:
            if not self.puede():
                return False
            paso = min(self.PASO, segundos)
            self._dormir(paso)
            segundos -= paso
        return self.puede()

    def _posicion(self, intentos: int = 5) -> Optional[Punto]:
        for n in range(intentos):
            p = self._leer()
            if p is not None:
                self.posicion = p
                return p
            if n + 1 < intentos and not self._esperar(0.1):
                break
        return None

    # -- vigilar --------------------------------------------------------------
    def revisar(self, al_salir: Callable[[Punto], None] = lambda p: None) -> str:
        """Una mirada. Si está afuera (dos lecturas parecidas: un dígito mal leído no alcanza), lo trae."""
        p = self._posicion(2)
        if p is None:
            return SIN_LECTURA
        if not self.area.distancia(p):
            return ADENTRO
        if not self._esperar(0.3):
            return CORTADO
        q = self._posicion(2)
        if q is None:
            return SIN_LECTURA
        if not self.area.distancia(q):
            return ADENTRO
        if math.hypot(q[0] - p[0], q[1] - p[1]) > 10:
            return DUDOSA
        if self.area.distancia(q) > self.lejos:            # otro mapa, o revivió en la ciudad: caminar a ciegas hasta acá no sirve
            return LEJOS
        al_salir(q)
        return self.volver(q)

    # -- volver ---------------------------------------------------------------
    def volver(self, p: Punto) -> str:
        """Lo lleva lo más al medio que pueda (Mateo, 28/12: apenas adentro del borde volvía a salir). No queda ninguna tecla apretada."""
        inicio, quieto, contra, lado = self.reloj(), 0, 0, "a"
        meta, mejor, t_mejor = self.area.medio, float("inf"), inicio
        try:
            while True:
                if not self.puede():
                    return CORTADO
                falta_medio, adentro = self.area.al_medio(p), not self.area.distancia(p)
                if falta_medio <= self.medio:
                    return VOLVIO
                if falta_medio < mejor - 2:
                    mejor, t_mejor = falta_medio, self.reloj()
                if adentro and self.reloj() - t_mejor > SIN_MEJORAR_S:
                    return VOLVIO
                if self.reloj() - inicio > self.tope:
                    return VOLVIO if adentro else NO_PUDO
                tecla, girado = "w", 0.0                   # sin rumbo, el primer tramo con W es para medirlo
                if self.rumbo is not None:
                    falta = _envolver(math.atan2(meta[1] - p[1], meta[0] - p[0]) - self.rumbo)
                    if abs(falta) > math.pi / 2:           # queda atrás: con S sale ya, sin dar toda la vuelta
                        tecla, falta = "s", _envolver(falta - math.pi)
                    if abs(falta) > math.radians(10):
                        girado = falta
                        gira = "e" if (falta > 0) == (self.giro > 0) else "q"
                        parado = abs(falta) > math.radians(45)
                        antes = self._foto() if parado else None
                        self._teclas({gira} if parado else {gira, tecla})
                        if not self._esperar(abs(falta / self.giro)):
                            return CORTADO
                        if parado:                         # lo que giró de verdad se ve en la imagen
                            self._teclas({tecla})
                            if not self._esperar(0.15):
                                return CORTADO
                            visto = self._giro_entre(antes, self._foto())
                            if visto is not None and abs(_envolver(visto - falta)) < math.radians(45):     # más que eso: midió mal
                                self._aprender_giro(visto / falta)
                                falta, girado = visto, 0.0
                        self.rumbo = _envolver(self.rumbo + falta)
                self._teclas({tecla})
                a = self._posicion()
                if a is None:
                    return SIN_LECTURA if self.puede() else CORTADO
                tiempo = _entre(math.hypot(meta[0] - a[0], meta[1] - a[1]) / self.velocidad, 0.4, 1.0)
                fotos = [self._foto()]
                for _ in range(2):
                    if not self._esperar(tiempo / 2):
                        return CORTADO
                    fotos.append(self._foto())
                b = self._posicion()
                if b is None:
                    return SIN_LECTURA if self.puede() else CORTADO
                mov = math.hypot(b[0] - a[0], b[1] - a[1])
                if mov < max(1.5, self.velocidad * tiempo * 0.25):
                    cambios = [self._cambio_entre(x, y) for x, y in zip(fotos, fotos[1:])]
                    pared = all(v is not None and v < IMAGEN_QUIETA for v in cambios)
                    quieto += 2 if pared else 1            # si la imagen también quedó quieta, no hace falta probar otra vez
                    if quieto >= 2:                        # contra una pared o un monstruo: un paso al costado, una vez para cada lado
                        self._teclas({lado})
                        if not self._esperar(0.8):
                            return CORTADO
                        lado, quieto = "d" if lado == "a" else "a", 0
                        b = self._posicion() or b
                else:
                    quieto = 0
                    contra = self._aprender(a, b, mov, tiempo, tecla, girado, contra)
                p = b
        finally:
            self._teclas(set())

    def _aprender_giro(self, razon: float) -> None:
        """`razon`: lo que giró de verdad sobre lo que se pidió."""
        tasa = abs(self.giro) * (1 + 0.3 * (_entre(razon, 0.4, 2.5) - 1))
        self.giro = math.copysign(_entre(tasa, math.radians(35), math.radians(200)), self.giro)

    def _aprender(self, a: Punto, b: Punto, mov: float, tiempo: float, tecla: str, girado: float, contra: int) -> int:
        """Corrige el rumbo con lo que se movió de verdad. Devuelve cuántas medidas seguidas van en contra del rumbo que se tenía: una
        sola puede ser el tirón de la autocaza; dos, o una con el rumbo viejo, es que la cámara mira para otro lado."""
        real = math.atan2(b[1] - a[1], b[0] - a[0]) + (math.pi if tecla == "s" else 0.0)
        ahora = self.reloj()
        dif = 0.0 if self.rumbo is None else _envolver(real - self.rumbo)
        if self.rumbo is None or abs(dif) > math.radians(60):
            if self.rumbo is None or contra or ahora - self._t_rumbo > RUMBO_FRESCO_S:
                self.rumbo, self._t_rumbo = _envolver(real), ahora
                return 0
            return contra + 1
        self.rumbo = _envolver(self.rumbo + dif * mov * mov / (mov * mov + 9.0))       # la posición viene en enteros: un tramo corto pesa poco
        self._t_rumbo = ahora
        if abs(girado) > math.radians(30):                 # cuánto giró contra cuánto se pidió
            self._aprender_giro((girado + dif) / girado)
        self.velocidad = _entre(0.8 * self.velocidad + 0.2 * mov / tiempo, 3.0, 15.0)
        return 0
