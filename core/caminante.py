"""Lleva al personaje de un punto a otro para la minería: calibra, traza la ruta, camina y se destraba.

Envuelve `core/camino.py` (rescatado) en su modo «ruta primero»: W apretada y Q/E para girar la cámara, nunca A/D para girar.
Lo propio de acá es la escalera de destrabe (W, A, D, S, sin ESC), la distancia que falta por la ruta y la línea del
acantilado. Diseño: docs/mineria-logica.md, sección 5.

El acantilado solo se cruza por la escalera, y solo con `por_escalera`: hasta la cabeza o el pie con la ruta de siempre, la escalera
derecho, y después otra ruta. PROVISIONAL hasta el paso 5b: la línea sale de las zonas dibujadas del mapa.
"""
import math
from typing import Callable, List, Optional, Tuple

import cv2
import numpy as np

from core.camino import Camino, _envolver
from core.giro import rotacion_entre

Punto = Tuple[float, float]
ARRIBA, ABAJO = "arriba", "abajo"
LINEA = ((72, 877), (113, 878), (116, 865), (209, 865), (212, 878), (244, 878))      # oeste a este, de marca_7, marca_6 y acantilado_oeste
# La escalera, medida por Mateo (12/12): empieza en (160, 868), termina en (160, 883), barandas en X 158 y 163. Para cruzar se para
# en el medio, en una punta, y va derecho a la otra. Las puntas están un poco afuera, donde hay lugar para acomodarse.
BARANDAS = (158.0, 163.0)
CABEZA, PIE = (160.5, 860.0), (160.5, 886.0)
GIRO_REAL = (60.0, 130.0)            # °/s: lo que puede girar la cámara con E o Q
ESCALERA_DE_TECLAS = "wads"        # en este orden: W y S seguidas lo devuelven al mismo punto trabado


def seccion(p: Punto) -> str:
    if 155 <= p[0] <= 166 and p[1] <= 867:                 # el descanso de arriba de la escalera pasa la línea
        return ARRIBA
    return ARRIBA if p[1] < np.interp(p[0], [x for x, _ in LINEA], [y for _, y in LINEA]) else ABAJO


def en_escalera(p: Punto) -> bool:
    """Entre las barandas. Al costado, derecho a la cabeza choca con la pared (12/12)."""
    return BARANDAS[0] - 1 <= p[0] <= BARANDAS[1] + 1 and CABEZA[1] + 2 < p[1] < PIE[1] - 3


def cerrar_linea(mapa) -> None:
    """La línea entera como zona prohibida, con los extremos estirados. Solo en memoria: el mapa no se guarda."""
    pts = [(LINEA[0][0] - 60, LINEA[0][1]), *LINEA, (LINEA[-1][0] + 60, LINEA[-1][1])]
    mapa.zonas["marca_linea"] = pts + [(x, y + 4) for x, y in reversed(pts)]


def _distancia(a: Punto, b: Punto) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def largo(ruta: List[Punto]) -> float:
    return sum(_distancia(a, b) for a, b in zip(ruta, ruta[1:]))


class Caminante:
    def __init__(self, *, ver: Callable[[], np.ndarray], apretar: Callable[[str], None], soltar: Callable[[str], None], mapa,
                 dormir: Callable[[float], None], reloj: Callable[[], float], foco: Callable[[], bool] = lambda: True,
                 aviso: Callable[[str], None] = lambda t: None, medir_imagen: bool = True) -> None:
        self.ver, self.dormir, self.reloj = ver, dormir, reloj
        self._apretar, self._soltar = apretar, soltar
        self._leer: Callable[[], Optional[Tuple[int, int]]] = lambda: None
        self._abortar: Callable[[], bool] = lambda: False
        self.evento: Callable[..., None] = lambda nombre, **d: None
        self.ruta: Optional[List[Punto]] = None            # la que se está caminando, con la salida adelante
        self._chico = None
        self.por_escalera = False                          # True: puede pasar a la otra sección por la escalera
        self._resto = 0.0                                  # lo que falta después del tramo que se está caminando
        cerrar_linea(mapa)
        self._fijas = {k for k, e in mapa.celdas.items() if e == "b"}       # bloqueadas en el archivo: no se olvidan
        c = self.camino = Camino(lambda: self._leer(), apretar, soltar, mapa, dormir=dormir, reloj=reloj,
                                 abortar=lambda: self._abortar() or not foco(), avisar=aviso)
        c.alejarse = ("marca_8", "marca_9")                # los carruseles: el borde engancha (Mateo, 12/12)
        c.humano = c.ruta_primero = c.solo_marcha = True
        c.al_planear, c.destrabe, c.vale = self._planeo, self.destrabar, lambda p: seccion(p) == self._de
        self._de = ARRIBA                                  # la sección donde arrancó el viaje: no se sale de ella
        if medir_imagen:
            c.medir_giro, c.medir_imagen, c.traba_por_imagen = self._medir_giro, self._cambio_de_imagen, 6.0
            c.foto, c.giro_entre = lambda: self.ver(), lambda a, b: self._giro(a, b)

    def usar(self, leer: Callable, abortar: Callable[[], bool], evento: Callable[..., None]) -> None:
        """Los ojos y el freno los pone el minero: cada lectura también mira el chat, el minimapa y las interrupciones."""
        self._leer, self._abortar, self.evento = leer, abortar, evento

    # -- calibrar ---------------------------------------------------------------------
    @property
    def listo(self) -> bool:
        return self.camino._marcha_lista()

    def calibrar(self) -> bool:
        """Cuánto avanza y hacia dónde mira con W; la primera vez, además, cuánto gira con E. Todavía no sabe para dónde va, así que
        cada tramo es corto y se desanda con S: caminando a ciegas podía terminar abajo del acantilado."""
        c = self.camino
        if not self._medir_rumbo():
            return False
        if not c.teclas_marcha:
            antes = c.rumbo
            apretada = 0.9                                 # lo que aprieta E `calibrar_giro_imagen`: 0,3 y 0,6 s
            por_imagen = c.calibrar_giro_imagen()
            if por_imagen and not self._giro_creible():    # se repite una vez; si no, por la posición
                c.teclas_marcha, c.giro_marcha = None, 0.0
                if not self._medir_rumbo():
                    return False
                antes = c.rumbo
                por_imagen = c.calibrar_giro_imagen() and self._giro_creible()
                if not por_imagen:
                    c.teclas_marcha, c.giro_marcha = None, 0.0
            if por_imagen:
                c._mantener({"s"}, 1.0)                    # desanda su último tramo
            else:
                apretada = 0.8
                antes = antes if c.medir_giro is None or self._medir_rumbo() else None
                if antes is None:
                    return False
                antes = c.rumbo
                c._mantener({"e"}, apretada)
                if not self._medir_rumbo():
                    return False
            giro = _envolver(c.rumbo - antes)
            if not por_imagen or (abs(giro) > math.radians(15) and giro * c.giro_marcha < 0):      # la posición manda en el sentido
                if abs(giro) < math.radians(8):
                    return False
                c.teclas_marcha, c.giro_marcha = ("e", "q"), giro / apretada
        return self.listo

    def _giro_creible(self) -> bool:
        """El juego gira siempre igual: 138 medidas dieron entre 77 y 102°/s. El 30/12 03:27 una dio 24 y las caminatas a la Lágrima, que llevan
        unos 8 s, tardaron 79 y 76."""
        return GIRO_REAL[0] <= abs(math.degrees(self.camino.giro_marcha)) <= GIRO_REAL[1]

    def _medir_rumbo(self) -> bool:
        """Con W; si tiene algo adelante, retrocediendo con S; si tampoco, gira la cámara y prueba de nuevo."""
        c = self.camino
        for _ in range(3):
            if c.abortar():
                return False
            if c.calibrar_solo_w(1.0):
                c._mantener({"s"}, 1.0)
                return True
            a = c._leer_estable()
            c._mantener({"s"}, 1.0)
            self.dormir(0.2)
            b = c._leer_estable()
            if a and b and _distancia(a, b) >= 4:
                c.rumbo, c._t_rumbo, c.velocidad = math.atan2(a[1] - b[1], a[0] - b[0]), self.reloj(), _distancia(a, b)
                return True
            c._mantener({"e"}, 1.5)
        return False

    def olvidar_rumbo(self) -> None:
        """Lo movió otra cosa (el clic en la roca): antes de caminar se mide de nuevo, con un paso corto."""
        self.camino._t_rumbo = float("-inf")

    # -- rutas --------------------------------------------------------------------------
    def bajo_techo(self, p: Punto, borde: float = 4.0) -> bool:
        """Adentro de un carrusel, a más de `borde` unidades de la orilla: la roca no se ve ni se alcanza desde afuera."""
        c = self.camino
        for n in c.alejarse:
            poli = c.mapa.zonas.get(n)
            if poli and cv2.pointPolygonTest(np.array(poli, np.float32), (float(p[0]), float(p[1])), True) > borde:
                return True
        return False

    def libre(self, p: Punto) -> bool:
        c = self.camino
        return c._celda_libre(int(p[0] // c.mapa.celda), int(p[1] // c.mapa.celda))

    def largo(self, a: Punto, b: Punto) -> float:
        """Unidades por la ruta. Infinito si no hay."""
        if self.cruza(a, b):
            entrada, salida = self._extremos(b)
            return self.largo(a, entrada) + _distancia(entrada, salida) + self.largo(salida, b)
        self._de = seccion(a)
        ruta = self.camino._trazar(a, b)
        return largo([a] + ruta) if ruta else float("inf")

    def parada(self, desde: Punto, veta: Punto, separacion: float, lado: int = 0) -> Optional[Punto]:
        """Dónde pararse junto a la veta: del lado de donde viene, o girado `lado` cuartos de vuelta. Encima de la roca no."""
        if self.cruza(desde, veta):
            desde = self._extremos(veta)[1]                # viene de la escalera
        base = math.atan2(desde[1] - veta[1], desde[0] - veta[0]) + lado * math.pi / 2
        for r in (separacion, separacion + 2, separacion + 4, separacion + 7):
            for k in range(25):                             # 0, +15°, -15°, +30°…: el ángulo más parecido al pedido
                a = base + (k + 1) // 2 * math.pi / 12 * (1 if k % 2 else -1)
                q = (veta[0] + math.cos(a) * r, veta[1] + math.sin(a) * r)
                if self.libre(q) and seccion(q) == seccion(desde):
                    return q
        return None

    def falta(self, pos: Optional[Punto]) -> Optional[float]:
        """Unidades que quedan por la ruta, contando lo que se apartó de ella. None sin ruta o sin posición."""
        if not self.ruta or len(self.ruta) < 2 or pos is None:
            return None
        mejor = (float("inf"), 0.0)                        # (cuánto se apartó, total): manda el tramo más cercano
        for i, (a, b) in enumerate(zip(self.ruta, self.ruta[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = min(1.0, max(0.0, ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1.0)))
            q = (a[0] + dx * t, a[1] + dy * t)
            aparte = _distancia(pos, q)
            mejor = min(mejor, (aparte, aparte + largo([q] + self.ruta[i + 1:])))
        return mejor[1] + self._resto

    def ir(self, desde: Punto, destino: Punto, tolerancia: float) -> str:
        """Lo que devuelve `Camino.viajar`. Al volver no queda ninguna tecla apretada."""
        if self.por_escalera and en_escalera(desde) or self.cruza(desde, destino):
            entrada, salida = self._extremos(destino)
            despues = self.largo(salida, destino)
            if not en_escalera(desde):                     # ya en la escalera no se vuelve a la entrada: choca con la baranda
                self._resto = _distancia(entrada, salida) + despues
                r = self._tramo(desde, entrada, 1.5)
                if r != "llego":
                    return r
            self._resto = despues
            r = self._por_la_escalera(salida)
            if r != "llego":
                return r
            desde = self.camino._leer_estable() or salida
        self._resto = 0.0
        return self._tramo(desde, destino, tolerancia)

    def cruza(self, a: Punto, b: Punto) -> bool:
        return self.por_escalera and seccion(a) != seccion(b)

    @staticmethod
    def _extremos(destino: Punto) -> Tuple[Punto, Punto]:
        """Por dónde se entra a la escalera y por dónde se sale, según de qué lado está el destino."""
        return (CABEZA, PIE) if seccion(destino) == ABAJO else (PIE, CABEZA)

    def _por_la_escalera(self, salida: Punto, intentos: int = 6) -> str:
        """Derecho hasta la salida: el plan, con sus márgenes, da el paso por cerrado. Si hay alguien parado se corre un poco al
        costado, sin pasar las barandas, y sigue derecho por ahí; si dos veces no pasa, por el otro lado."""
        c, baja, r, al_este = self.camino, salida is PIE, "trabado", None
        entrada, resto = CABEZA if baja else PIE, self._resto
        for n in range(intentos):
            pos = c._leer_estable()
            if pos is None:
                return "abortado" if c.abortar() else "sin_posicion"
            # Quedó afuera: por ahí hay pared, se entra de nuevo. La lectura tiene ±1, así que con 157 o 164 primero prueba derecho.
            afuera = max(BARANDAS[0] - pos[0], pos[0] - BARANDAS[1])
            if afuera > 1 or (afuera > 0 and n >= 2):
                self._tramo(pos, entrada, 1.5)             # si no hay por dónde, igual prueba derecho desde donde está
                if c.abortar():
                    return "abortado"
                self._resto, pos = resto, c._leer_estable() or pos
                salida = (min(BARANDAS[1], max(BARANDAS[0], pos[0])), salida[1])
            r = self._por_el_eje(pos, salida)
            self.evento("escalera", resultado=r, mensaje="baja" if baja else "sube")
            if r != "trabado_directo":
                return r
            self.destrabar(0.45, 1.5, "s")                 # un paso atrás primero: rozando al que está parado no se corre
            pos = c._leer_estable() or pos
            lugar = {True: BARANDAS[1] - pos[0], False: pos[0] - BARANDAS[0]}      # al este y al oeste
            if al_este is None:
                al_este = lugar[True] >= lugar[False]
            elif n % 2 == 0:
                al_este = not al_este
            if lugar[al_este] >= 1:                        # si no, ya está contra esa baranda: alcanza con seguir derecho
                self.destrabar(min(0.45, lugar[al_este] / 7), 1.0, "a" if al_este == baja else "d")       # bajando, la A es el este
            pos = c._leer_estable() or pos
            salida = (min(BARANDAS[1], max(BARANDAS[0], pos[0])), salida[1])
        return "trabado"

    def _por_el_eje(self, pos: Punto, salida: Punto) -> str:
        """Gira parado hasta apuntar a la salida y recién ahí camina. Sin la deriva de las rutas largas: en cinco unidades de ancho
        termina contra la baranda. No se mide con un paso corto: la posición viene en enteros y el ángulo sale con 15° de error."""
        c, deriva = self.camino, (self.camino.viento_rad, self.camino.hesitacion)
        self.ruta, self._chico = [pos, salida], None
        c.filtro.reiniciar()
        try:
            c.viento_rad = c.hesitacion = 0.0
            if c.rumbo is not None and self.reloj() - c._t_rumbo <= 15.0:
                for _ in range(3):                         # el giro se mide con la imagen (`Camino._girar_marcha`); lo que falte, otra vez
                    falta = _envolver(math.atan2(salida[1] - pos[1], salida[0] - pos[0]) - c.rumbo)
                    if abs(falta) <= math.radians(5) or c.abortar():
                        break
                    c._girar_marcha(falta)
            return c.recto(salida, tolerancia=3.0)
        finally:
            c.viento_rad, c.hesitacion = deriva
            self.ruta = None

    def _tramo(self, desde: Punto, destino: Punto, tolerancia: float) -> str:
        """Un viaje sin salir de la sección. Sin ruta desde donde está, olvida las celdas que bloqueó en esta corrida alrededor y, si
        tampoco, da un paso atrás: el 13/12 marcó la celda de adelante, pegado al acantilado, y quedó 2 h sin ruta a ningún lado."""
        self.ruta, self._chico, self._de = None, None, seccion(desde)
        self.camino.filtro.reiniciar()
        try:
            r = self.camino.ir_a(destino, tolerancia=tolerancia)
            for salida in ("olvidar", "atras"):
                if r != "ruta_prohibida" or self._abortar():
                    break
                pos = self.camino._leer_estable() or desde
                if salida == "olvidar":
                    n = self.olvidar_bloqueos(pos)
                    if not n:
                        continue
                    self.evento("desbloqueo", resultado=f"celdas={n}", mensaje=f"en={pos[0]:.0f},{pos[1]:.0f}")
                else:
                    self.destrabar(0.8, 2.0, "sad")
                    self.evento("desbloqueo", resultado="paso_atras", mensaje=f"en={pos[0]:.0f},{pos[1]:.0f}")
                self.camino.filtro.reiniciar()
                r = self.camino.ir_a(destino, tolerancia=tolerancia)
            return r
        finally:
            self.camino.soltar_todo()
            self.ruta = None

    def olvidar_bloqueos(self, pos: Punto, radio: float = 8.0) -> int:
        """Desmarca las celdas que se bloquearon en esta corrida a menos de `radio` unidades. Las del archivo del mapa quedan."""
        m = self.camino.mapa
        cerca = [k for k, e in m.celdas.items() if e == "b" and k not in self._fijas
                 and math.hypot((k[0] + 0.5) * m.celda - pos[0], (k[1] + 0.5) * m.celda - pos[1]) <= radio]
        for k in cerca:
            m.celdas[k] = "p"
            self.camino.trabas.pop(k, None)
        return len(cerca)

    def _planeo(self, pos: Punto, ruta: List[Punto]) -> None:
        self.ruta = [pos] + list(ruta) if ruta else None

    # -- destrabe -------------------------------------------------------------------------
    def destrabar(self, segundos: float = 0.7, alcanza: float = 3.0, teclas: str = ESCALERA_DE_TECLAS) -> bool:
        """Las `teclas` de a una hasta que algo lo mueva. Sin ESC: puede abrir el menú y dejar las teclas sin efecto."""
        c = self.camino
        for n, tecla in enumerate(teclas, 1):
            if c.abortar():
                return False
            a, antes = c._leer_estable(), self.ver()
            c._mantener({tecla}, segundos)
            self.dormir(0.2)
            b, giro = c._leer_estable(), self._giro(antes, self.ver())
            movio = _distancia(a, b) if a and b else None
            salio = movio is not None and movio >= alcanza
            self.evento("destrabe", resultado="salio" if salio else "sigue", mensaje=f"intento={n} tecla={tecla} "
                        f"movio={'?' if movio is None else round(movio)} giro={'?' if giro is None else round(math.degrees(giro))}")
            if c.rumbo is not None and (tecla != "w" or not salio):        # correrse no cambia hacia dónde mira, salvo que se vea girar
                c.rumbo, c._t_rumbo = _envolver(c.rumbo + (giro or 0.0)), self.reloj()
            elif salio:
                c.rumbo, c._t_rumbo = math.atan2(b[1] - a[1], b[0] - a[0]), self.reloj()
            if salio:
                return True
        return False

    # -- imagen ---------------------------------------------------------------------------
    @staticmethod
    def _giro(antes, despues) -> Optional[float]:
        """Cuánto giró la vista, en radianes (la imagen gira al revés que el personaje)."""
        if not isinstance(antes, np.ndarray) or not isinstance(despues, np.ndarray):
            return None
        r = rotacion_entre(antes, despues)
        return None if r is None else -r

    def _medir_giro(self, tecla: str, segundos: float) -> Optional[float]:
        if self.camino.abortar():
            return None
        antes = self.ver()
        self.camino._mantener({tecla}, segundos)
        self.dormir(0.3)
        return self._giro(antes, self.ver())

    def _cambio_de_imagen(self) -> float:
        """Diferencia media (0 a 255) con el cuadro anterior, sin interfaz. Caminando 20 a 45; contra una pared 0 a 4."""
        g = cv2.resize(cv2.cvtColor(self.ver()[120:520, 0:640], cv2.COLOR_BGR2GRAY), (80, 50)).astype("float32")
        antes, self._chico = self._chico, g
        return 255.0 if antes is None else float(abs(g - antes).mean())
