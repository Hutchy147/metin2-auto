"""Máquina de estados de la minería (modo 7). Pura, como `core/pescador.py`: pantalla, mouse, teclado y reloj se inyectan.

    BUSCAR -> IR -> EVALUAR -> PICAR -> CONFIRMAR_INICIO -> MINAR
                       \\-> REUBICAR -> PICAR

Diseño: docs/mineria-logica.md, secciones 2, 3, 7 y 8. Hoy (paso 4) pica de verdad con `al_lado=True`: el personaje ya está
parado al lado de la veta, se trabaja esa sola y al dejarla termina. Los sentidos y movimientos que faltan (al final de la
clase) devuelven «no sé» y los completan los pasos 5 a 8.

En cada paso, en este orden: se lee el chat (nunca se pierde una línea), se revisan las interrupciones y la regla de
veta, y recién ahí actúa el estado.
"""
import math
import random
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from core import canal, chat, posicion, vetas, vista
from core.radar import CURSOR_CASA, _plano, valor_de

BUSCAR, IR, EVALUAR, PICAR = "buscar", "ir", "evaluar", "picar"
CONFIRMAR_INICIO, REUBICAR, MINAR = "confirmar_inicio", "reubicar", "minar"
PICANDO = (PICAR, CONFIRMAR_INICIO, MINAR)       # estados donde un mensaje del chat habla de esta veta

# lo que puede decir `_medir_inicio` (7.1)
GOLPEA, SE_ACERCA, SIN_GOLPE, LEJOS = "golpea", "se_acerca", "sin_golpe", "lejos"

# por qué una veta no da resultado (6, regla de veta)
QUEDO_LEJOS, NUNCA_EMPEZO, CORTADA, SIN_CAUSA = "quedo_lejos", "nunca_empezo", "cortada", "sin_causa"


@dataclass
class Config:
    cada: float = 0.1                  # s entre pasos
    canal_cada: float = 1.0            # s entre lecturas del canal
    # 4. minimapa
    misma_veta: float = 14.0           # unidades: dos lecturas más cerca que esto son la misma veta
    alcance: float = 90.0              # unidades: más cerca que esto el punto tiene que verse en el minimapa (el radio es 104)
    veta_ausente: float = 3.0          # s sin ver el punto, estando a la vista, para darla por desaparecida
    # 5. camino
    inalcanzable: float = 20.0         # s sin mejorar la mejor distancia lograda
    punto_base: Tuple[int, int] = (161, 849)       # el punto medio: desde acá se ve todo el terreno y cualquier veta nueva
    tolerancia_base: float = 3.0
    escalera_pie: Tuple[int, int] = (162, 886)     # la línea del acantilado solo se cruza por la escalera (la usa el paso 6)
    escalera_cabeza: Tuple[int, int] = (162, 860)
    escalera_cruce_y: float = 872.0
    # 6. lugar alrededor de la veta
    puntos_anillo: int = 16
    tras_moverse: float = 1.5          # s entre el clic en el punto libre y el clic en la roca
    espera_senal: float = 4.0          # s esperando señal en un punto antes de probar otro
    releer_sin_lugar: float = 2.0      # s entre lecturas si no hay ningún punto libre
    sin_roca: float = 3.0              # s en PICAR sin encontrar la roca antes de reubicarse
    # 6. regla de veta
    comun_sin_picar: float = 15.0      # s sin picar al lado de una veta común antes de descartarla
    descarte: float = 120.0            # s que una veta común descartada no se vuelve a elegir
    gente_comun: int = 3               # personajes alrededor de una común para descartarla antes de picar
    aviso_lagrima: float = 600.0       # s sin picar en una Lágrima: avisa y sigue
    # 7.1 confirmar inicio
    confirmar: float = 2.5             # s tras el clic para decidir que no pica. En 43 clics el golpe empezó antes de 0,85 s
    # 7.1 ¿está picando? Fracción de píxeles que cambian entre cuadros. Medido el 12/12 en dos vetas:
    #   caja del personaje: parado <= 0,015, picando >= 0,03 · fondo: quieto <= 0,018, caminando 0,33 a 0,39
    golpe_min: float = 0.025
    camina_min: float = 0.06
    ventana_golpe: float = 1.0         # s que se promedian
    tras_clic: float = 0.3             # s después del clic que no se miran: el cartel y el cursor todavía se están yendo
    quieto: float = 0.5                # s sin moverse para creer que se detuvo
    confirmar_acercandose: float = 6.0
    # 7.2 chat
    antirrebote: float = 5.0           # s después de un fin de intento en los que otra línea de puntos no cuenta
    min_minado: float = 4.0            # s después del clic en los que un fin de intento es del intento anterior
    sin_resultado: float = 60.0        # s picando sin «satisfactoria», «falló» ni puntos: se busca la causa
    lejos_de_veta: float = 12.0        # unidades: más lejos que esto no se puede estar picando (a medir en el paso 4)
    contexto: float = 3.0              # s de clics y teclas que se guardan con «Minería finalizada»
    # 7.3 recoger es solo apretar Z mientras mina, como el autocaza
    z_cada: float = 0.4                # s entre Z (±30 %)
    tecla_z: str = "z"
    # picar
    espera_cartel: float = 0.35        # s con el mouse sobre la roca hasta que sale «Veta de …»
    radio_roca: int = 200              # px alrededor del personaje donde se busca la roca
    vale_posicion: float = 5.0         # s que vale la última posición leída (con el mouse en la roca no se lee)


@dataclass
class Veta:
    """Una veta del minimapa, desde que se la ve hasta que desaparece."""
    id: str
    x: Optional[int]                   # None: no se pudo leer la posición
    y: Optional[int]
    tipo: str
    aparecio: float                    # reloj de la primera y de la última vez que se la vio
    visto: float
    agotada: bool = False              # salió «Nada para extraer»: se está desvaneciendo, no se vuelve a elegir
    vio_nacer: bool = False            # apareció en un lugar que ya se estaba mirando: `aparecio` es cuando nació
    ausente_desde: Optional[float] = None
    piques: int = 0                    # intentos empezados (entradas a MINAR)
    exitos: int = 0
    fallas: int = 0
    recolecciones: int = 0             # «Recibido Mineral» confirmados

    @property
    def lagrima(self) -> bool:
        return es_lagrima(self.tipo)


def es_lagrima(tipo: str) -> bool:
    return "lagrima" in _plano(tipo)


def prioridad(tipo: str) -> float:
    """Mayor = primero: Lágrima, Ébano, Diamante, Oro Blanco (`radar.VALORES`). 0 = no se mina, o no se sabe qué es."""
    return valor_de(tipo) if tipo and not tipo.startswith("(") else 0.0


def _nada(*_a, **_k) -> None:
    return None


class Minero:
    def __init__(self, *, ver: Callable[[], object], clic: Callable[[int, int], None],
                 clic_der: Callable[[int, int], None], tecla: Callable[[str], None], parado: Callable[[], bool],
                 config: Optional[Config] = None, mapa: str = "templo_hwang",
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic,
                 seguir: Callable[[int, int], None] = _nada,
                 interrupcion: Callable[[], Optional[str]] = _nada,
                 evento: Callable[..., None] = _nada, caso: Callable[..., None] = _nada,
                 ciclo_veta: Callable[..., None] = _nada, lector=None, al_lado: bool = False,
                 pegan: Callable[[], bool] = lambda: False, aviso: Callable[[str], None] = _nada, rng=random) -> None:
        self.ver, self.parado, self.cfg, self.mapa = ver, parado, config or Config(), mapa
        self._clic, self._clic_der, self._tecla = clic, clic_der, tecla
        self.seguir = seguir                       # mueve el cursor sin hacer clic (leer carteles)
        self.dormir, self.reloj = dormir, reloj
        self.interrupcion = interrupcion           # vigía: "muerte", "desconexion" o None
        self.evento, self.caso, self.ciclo_veta = evento, caso, ciclo_veta     # core.diario.DiarioMineria
        self.lector = lector or chat.LectorChat(self)      # las líneas desconocidas van a `self.caso`

        self.estado, self._desde = BUSCAR, reloj()
        self.frame = None
        self.posicion: Optional[Tuple[int, int]] = None
        self._pos_previa: Optional[Tuple[int, int]] = None      # la de la última lectura de vetas
        self.canal: Optional[int] = None           # el último que se leyó
        self._canal_leido, self._canal_otro = float("-inf"), None
        self.gente: Optional[int] = None           # personajes alrededor de la veta actual; None = no se sabe
        self.vetas: List[Veta] = []                # las que siguen existiendo, hasta donde se sabe
        self.veta: Optional[Veta] = None           # la que se está trabajando
        self._ultima: Optional[Veta] = None        # a la que van las líneas que llegan después de dejarla
        self._descartadas: Dict[str, float] = {}   # id -> hasta cuándo
        self._primero_al_medio = False             # recién entró al canal: antes de una común, pasar por el punto medio
        self._en_medio: Optional[bool] = None      # para anotar una sola vez que va o que llegó
        self._corte: Optional[str] = None
        self._acciones: deque = deque(maxlen=400)  # (reloj, qué) de cada clic y tecla
        self._ultimo_clic = self._ultimo_fin = float("-inf")
        self.al_lado = al_lado                     # ya está parado junto a la veta: se trabaja esa y termina
        self.terminado: Optional[str] = None       # por qué terminó
        self.pegan, self.aviso, self.rng = pegan, aviso, rng
        self._pegaban = False
        self._roca: Optional[Tuple[int, int]] = None           # dónde estaba la roca en el último clic
        self._pos_leida: Tuple[float, Optional[Tuple[int, int]]] = (float("-inf"), None)
        self._proxima_z = float("-inf")
        self._gris = None                          # cuadro anterior, en gris
        self._muestras: deque = deque(maxlen=100)  # (reloj, cambio en la caja del personaje, cambio en el fondo)
        self._se_movio = float("-inf")             # última vez que se lo vio caminar
        self._pos_antes: Optional[Tuple[int, int]] = None
        self._nueva_veta(None)

    # -- acciones, anotadas para saber qué se hizo antes de un corte --------------
    def clic(self, x: int, y: int) -> None:
        self._acciones.append((self.reloj(), f"clic {x},{y}"))
        self._clic(x, y)

    def clic_der(self, x: int, y: int) -> None:
        self._acciones.append((self.reloj(), f"clic_der {x},{y}"))
        self._clic_der(x, y)

    def tecla(self, k: str) -> None:
        self._acciones.append((self.reloj(), f"tecla {k}"))
        self._tecla(k)

    def _ultimas_acciones(self, segundos: float) -> List[str]:
        ahora = self.reloj()
        return [f"-{ahora - t:.1f}s {que}" for t, que in self._acciones if ahora - t <= segundos]

    # -- logs ---------------------------------------------------------------------
    def distancia(self, v: Optional[Veta]) -> Optional[float]:
        if v is None or v.x is None or self.posicion is None:
            return None
        return math.hypot(v.x - self.posicion[0], v.y - self.posicion[1])

    def _anotar(self, nombre: str, *, mensaje: str = "", resultado: str = "", veta: Optional[Veta] = None) -> None:
        v = veta or self.veta
        d = self.distancia(v)
        self.evento(nombre, canal=self.canal, id_veta=v.id if v else "", tipo_veta=v.tipo if v else "", estado=self.estado, mensaje=mensaje,
                    posicion=self.posicion, distancia=None if d is None else round(d), personajes=self.gente,
                    resultado=resultado)

    def _avisar(self, motivo: str) -> None:
        # TODO (Mateo no lo decidió): el diseño dice «por Telegram». Hoy sale como evento, y el cableado elige el medio.
        self._anotar("aviso", resultado=motivo)
        self.aviso(motivo)

    # -- transiciones -------------------------------------------------------------
    def _entrar(self, estado: str, motivo: str = "") -> None:
        if estado == self.estado:
            return
        ahora = self.reloj()
        if self.estado == MINAR:
            self._sin_picar_desde = ahora
        self.estado, self._desde = estado, ahora
        if estado == MINAR:
            self._sin_picar_desde = None
            self._clics_sin_golpe = 0
            self._golpeo = self._golpeo or motivo == GOLPEA
            if self._sin_resultado_desde is None:          # volver a picar no reinicia la cuenta: solo un resultado
                self._sin_resultado_desde = ahora
            if self.veta:
                self.veta.piques += 1
        self._anotar("estado", resultado=motivo)

    def _nueva_veta(self, v: Optional[Veta]) -> None:
        self.veta = v
        self._sin_picar_desde: Optional[float] = None      # None: todavía no llegó, o está picando
        self._ultimo_aviso = float("-inf")
        self._mejor_distancia, self._mejoro = float("inf"), self.reloj()
        self._clics_sin_golpe = 0
        self._hubo_resultado()
        self._releer = float("-inf")

    def _hubo_resultado(self) -> None:
        """Arranca de cero lo que se junta para saber por qué una veta no da resultado."""
        self._sin_resultado_desde: Optional[float] = None
        self._golpeo = False                               # se lo vio picar
        self._cortes = 0                                   # «Minería finalizada»

    def _dejar(self, motivo: str, descartar: bool = False) -> None:
        """Termina con la veta actual y vuelve a BUSCAR. Una Lágrima no se descarta nunca."""
        v = self.veta
        if v is not None:
            self._anotar("deja_veta", resultado=motivo)
            if descartar and not v.lagrima:
                self._descartadas[v.id] = self.reloj() + self.cfg.descarte
            self._ultima = v
            if self.al_lado:
                self.terminado = motivo
        self._nueva_veta(None)
        self._entrar(BUSCAR, motivo)

    # -- un paso ------------------------------------------------------------------
    def paso(self) -> None:
        self.frame = f = self.ver()
        lineas = self.lector.leer(f)
        self._seguir_canal(f)
        self.posicion = self._leer_posicion(f)
        self._medir_movimiento(f)
        self._seguir_vetas(self._leer_vetas(f))
        self.gente = self._contar_gente(f)
        for linea in lineas:                               # de arriba hacia abajo: pueden entrar varias juntas
            self._mensaje(linea.clase)
        if self._interrumpido(f) or self._regla_de_veta() or self.terminado:
            return
        getattr(self, f"_en_{self.estado}")(f)
        self._juntar()

    def _juntar(self) -> None:
        """Z constante mientras mina: levanta lo que caiga. No espera ni confirma nada (7.3)."""
        ahora = self.reloj()
        if self.estado in (CONFIRMAR_INICIO, MINAR) and ahora >= self._proxima_z:
            self._proxima_z = ahora + self.cfg.z_cada * self.rng.uniform(0.7, 1.3)
            self.tecla(self.cfg.tecla_z)

    def empezar_al_lado(self) -> None:
        """Arranca en PICAR con la veta que está junto al personaje. El tipo se sabe al leer su cartel."""
        self._mouse_a_casa()
        self.dormir(self.cfg.espera_cartel)
        self.posicion = pos = self._leer_posicion(self.ver())
        ahora = self.reloj()
        donde = f"{pos[0]}_{pos[1]}" if pos else "sin_posicion"
        v = Veta(f"{self.mapa}_{donde}", pos[0] if pos else None, pos[1] if pos else None, "", ahora, ahora)
        self.vetas.append(v)
        self._nueva_veta(v)
        self._sin_picar_desde = ahora
        self._entrar(PICAR, "al_lado")

    def correr(self) -> None:
        try:
            if self.al_lado and not self.parado():
                self.empezar_al_lado()
            while not self.parado() and not self.terminado:
                self.paso()
                self.dormir(self.cfg.cada)
        finally:
            self.cerrar(self.terminado or "fin_de_corrida")

    def cerrar(self, fin: str = "fin_de_corrida") -> None:
        """Escribe las vetas que seguían a la vista."""
        for v in self.vetas:
            self._cerrar_veta(v, fin)
        self.vetas = []

    # -- interrupciones y regla de veta ---------------------------------------------
    def _interrumpido(self, f) -> bool:
        pegan = self._le_pegan(f)
        if self.al_lado:                                   # no tiene a dónde ir: se anota y sigue picando
            if pegan != self._pegaban:
                self._anotar("le_pegan", resultado="empieza" if pegan else "termina")
            self._pegaban, pegan = pegan, False
        corte = self.interrupcion() or ("le_pegan" if pegan else None)
        if corte != self._corte:
            self._anotar("interrupcion", resultado=corte or "termino")
            self._corte = corte
            if corte:
                self._dejar(corte, descartar=corte == "le_pegan")
        if corte:
            return True                                    # mientras dure no se toca nada: lo resuelve la vigía
        if self.veta is not None and self.veta.ausente_desde is not None and self.veta not in self.vetas:
            self._dejar("desaparecio")
            return True
        return False

    def _regla_de_veta(self) -> bool:
        """Lágrima de Cielo: no se deja por gente ni por tiempo. Comunes: tope sin picar y descarte. True si la dejó."""
        v, cfg, ahora = self.veta, self.cfg, self.reloj()
        if v is None:
            return False
        if v.lagrima:
            if self._sin_picar_desde is not None and \
                    ahora - max(self._sin_picar_desde, self._ultimo_aviso) >= cfg.aviso_lagrima:
                self._ultimo_aviso = ahora
                self._avisar("lagrima_sin_picar")
            return False
        if self.estado in (IR, EVALUAR) and self.gente is not None and self.gente >= cfg.gente_comun:
            self._dejar("mucha_gente", descartar=True)
            return True
        if self._sin_picar_desde is not None and ahora - self._sin_picar_desde >= cfg.comun_sin_picar:
            self._dejar("sin_picar", descartar=True)
            return True
        return False

    # -- chat (7.2) -----------------------------------------------------------------
    def _mensaje(self, clase: str) -> None:
        v, ahora, resultado = self.veta or self._ultima, self.reloj(), ""
        if clase in (chat.SATISFACTORIA, chat.FALLO, chat.PUNTOS):
            golpeo = self._golpeo
            self._hubo_resultado()
            if self.estado == MINAR:                       # sigue con el mismo pique
                self._sin_resultado_desde, self._golpeo = ahora, golpeo
        if v and v is self.veta and clase in (chat.SATISFACTORIA, chat.FALLO, chat.NADA):
            v.visto = ahora                                # el chat habla de ella: sigue ahí
        if clase == chat.SATISFACTORIA and v:
            v.exitos += 1
        elif clase == chat.FALLO and v:
            v.fallas += 1
        elif clase == chat.RECIBIDO and v:                 # solo se cuenta: nunca toca el picado
            v.recolecciones += 1
        elif clase == chat.PUNTOS:
            if ahora - self._ultimo_clic < self.cfg.min_minado:
                resultado = "del_intento_anterior"
            elif ahora - self._ultimo_fin < self.cfg.antirrebote:
                resultado = "rebote"
            else:
                resultado = "fin_de_intento"
                self._ultimo_fin = ahora
        # el Z apuntó a un mineral ajeno: solo se registra, para saber cuánto pasa
        self._anotar("z_bloqueada_ajeno" if clase == chat.NO_ES_TUYO else "chat", mensaje=clase, resultado=resultado, veta=v)
        if self.estado not in PICANDO:
            return
        if resultado == "fin_de_intento":
            self._entrar(PICAR, resultado)
        elif clase == chat.FINALIZADA:
            self._cortes += 1
            self.caso("mineria_finalizada", self.frame, veta=v.id if v else "", estado=self.estado,
                      antes=self._ultimas_acciones(self.cfg.contexto))
            self._entrar(PICAR, clase)
        elif clase == chat.NADA:                           # la veta se desvanece: no se vuelve, sea del tipo que sea
            if self.veta:
                self.veta.agotada = True
            self._dejar("agotada")

    # -- canal ------------------------------------------------------------------------
    def _seguir_canal(self, f) -> None:
        ahora = self.reloj()
        if ahora - self._canal_leido < self.cfg.canal_cada:
            return
        self._canal_leido, leido = ahora, self._leer_canal(f)
        if leido is None or leido == self.canal:           # sin lectura vale el último
            self._canal_otro = None
        elif self.canal is None:
            self.canal = leido
            self._anotar("canal")
        elif leido != self._canal_otro:                    # un cambio se cree con dos lecturas iguales seguidas
            self._canal_otro = leido
        else:                                              # otro canal: las vetas son otras
            self._dejar("cambio_de_canal")
            self.cerrar("cambio_de_canal")
            self._descartadas.clear()
            self._ultima = self._pos_previa = self._canal_otro = self._en_medio = None
            self._primero_al_medio = True
            self.canal = leido
            self._anotar("canal")

    # -- vetas a la vista (vetas.csv) -------------------------------------------------
    def _seguir_vetas(self, leidas: Optional[List[Tuple[int, int, str]]]) -> None:
        """`leidas`: (x, y, tipo) de cada punto del minimapa, o None si no se pudo leer (y entonces no cambia nada)."""
        if leidas is None:
            return
        ahora, a_la_vista = self.reloj(), []
        for x, y, tipo in leidas:
            v = min(self.vetas, key=lambda o: math.hypot(o.x - x, o.y - y), default=None)
            if v is not None and v.agotada and ahora - v.visto > self.cfg.veta_ausente and \
                    math.hypot(v.x - x, v.y - y) <= self.cfg.misma_veta:
                self.vetas.remove(v)                       # una agotada que se dejó de ver no vuelve: es otra en el mismo lugar
                self._cerrar_veta(v, "no_estaba_al_volver")
                v = None
            if v is None or math.hypot(v.x - x, v.y - y) > self.cfg.misma_veta:
                v = Veta(f"{self.mapa}_{x}_{y}", x, y, tipo, ahora, ahora)
                previa = self._pos_previa
                v.vio_nacer = previa is not None and math.hypot(x - previa[0], y - previa[1]) <= self.cfg.alcance
                self.vetas.append(v)
                self._anotar("veta_aparece", veta=v)
            v.visto, v.ausente_desde, v.tipo = ahora, None, tipo or v.tipo
            a_la_vista.append(v)
        for v in [v for v in self.vetas if v not in a_la_vista]:
            d = self.distancia(v)
            if d is None or d > self.cfg.alcance:          # lejos no se sabe si sigue
                v.ausente_desde = None
            elif v.ausente_desde is None:
                v.ausente_desde = ahora
            elif ahora - v.ausente_desde >= self.cfg.veta_ausente:
                self.vetas.remove(v)
                self._descartadas.pop(v.id, None)
                self._anotar("veta_desaparece", veta=v)
                self._cerrar_veta(v, "desaparecio" if v.ausente_desde - v.visto < 2.0 else "no_estaba_al_volver")
        self._pos_previa = self.posicion

    def _cerrar_veta(self, v: Veta, fin: str) -> None:
        ahora = self.reloj()
        self.ciclo_veta(canal=self.canal, id_veta=v.id, tipo_veta=v.tipo, aparecio_hace=ahora - v.aparecio, visto_hace=ahora - v.visto,
                        fin=fin, entera=v.vio_nacer and fin == "desaparecio", piques=v.piques, exitos=v.exitos,
                        fallas=v.fallas, recolecciones=v.recolecciones)

    def _elegir(self) -> Optional[Veta]:
        """La de tipo con más prioridad y, entre iguales, la más cercana. Solo tipos permitidos, sin agotadas ni descartadas."""
        ahora = self.reloj()
        sirven = [v for v in self.vetas if v.ausente_desde is None and not v.agotada and prioridad(v.tipo) > 0
                  and self._descartadas.get(v.id, 0.0) <= ahora]
        # TODO paso 6: la distancia tiene que ser por camino, no en línea recta.
        return min(sirven, key=lambda v: (-prioridad(v.tipo), self.distancia(v) or 0.0), default=None)

    # -- estados ----------------------------------------------------------------------
    def _en_buscar(self, f) -> None:
        v = self._elegir()
        if v is not None and (v.lagrima or not self._primero_al_medio):
            self._nueva_veta(v)
            self._primero_al_medio, self._en_medio = False, None
            self._entrar(IR, "elegida")
            return
        self._al_punto_medio(f)

    def _al_punto_medio(self, f) -> None:
        """Nada para hacer: ir al punto medio y esperar ahí mirando el minimapa."""
        ahora, d = self.reloj(), float("inf")
        if self.posicion is not None:
            d = math.hypot(self.cfg.punto_base[0] - self.posicion[0], self.cfg.punto_base[1] - self.posicion[1])
        if d <= self.cfg.tolerancia_base:
            if self._en_medio is not True:
                self._en_medio = True
                self._anotar("punto_medio", resultado="llego")
            self._primero_al_medio = False
            return
        if self._en_medio is not False:
            self._en_medio = False
            self._mejor_distancia, self._mejoro = float("inf"), ahora
            self._anotar("punto_medio", resultado="va")
        if d < self._mejor_distancia:
            self._mejor_distancia, self._mejoro = d, ahora
        elif ahora - self._mejoro >= self.cfg.inalcanzable:
            self._anotar("punto_medio", resultado="inalcanzable")
            self._primero_al_medio = False                 # no se puede llegar: no frenar las comunes por eso
            self._mejor_distancia, self._mejoro = float("inf"), ahora
        self._caminar_al_medio(f)

    def _en_ir(self, f) -> None:
        ahora, d = self.reloj(), self.distancia(self.veta)
        if self._caminar(f):
            self._sin_picar_desde = ahora
            self._entrar(EVALUAR, "llego")
            return
        if d is not None and d < self._mejor_distancia:
            self._mejor_distancia, self._mejoro = d, ahora
        elif ahora - self._mejoro >= self.cfg.inalcanzable:
            if self.veta.lagrima:                          # TODO paso 6: reintentar desde otro lado
                self._anotar("inalcanzable", resultado="reintenta")
                self._mejor_distancia, self._mejoro = float("inf"), ahora
            else:
                self._dejar("inalcanzable", descartar=True)

    def _en_evaluar(self, f) -> None:
        if self._hay_lugar(f) is False:
            self._entrar(REUBICAR, "ocupado")
        else:                                              # libre, o sin detector: directo a la roca
            self._entrar(PICAR)

    def _en_picar(self, f) -> None:
        roca = self._buscar_roca(f)
        if roca is not None:
            self.clic(*roca)
            self._ultimo_clic = self.reloj()
            self._gris = None
            self._muestras.clear()
            self._mouse_a_casa()
            self._entrar(CONFIRMAR_INICIO, "clic")
        elif self.reloj() - self._desde >= self.cfg.sin_roca:
            self.caso("sin_roca", f, veta=self.veta.id if self.veta else "")
            self._entrar(REUBICAR, "sin_roca")

    def _en_confirmar_inicio(self, f) -> None:
        lleva, medida = self.reloj() - self._desde, self._medir_inicio(f)
        if medida == GOLPEA:
            self._anotar_medida(medida)
            self._entrar(MINAR, medida)
            return
        if lleva < (self.cfg.confirmar_acercandose if medida == SE_ACERCA else self.cfg.confirmar):
            return
        self._anotar_medida(medida)
        if medida == SIN_GOLPE:
            self.caso("sin_golpe", f, veta=self.veta.id if self.veta else "")
        if medida == SE_ACERCA:
            self._entrar(REUBICAR, medida)
        elif medida is None:                               # no se puede medir: lo dirá el chat, con el tope de MINAR
            self._entrar(MINAR, "sin_medir")
        elif medida == SIN_GOLPE and self._clics_sin_golpe == 0:
            self._clics_sin_golpe = 1                      # un clic más antes de moverse
            self._entrar(PICAR, medida)
        else:
            self._clics_sin_golpe = 0
            self._entrar(REUBICAR, medida)

    def _en_reubicar(self, f) -> None:
        if self.reloj() - self._releer < self.cfg.releer_sin_lugar:
            return
        if self._ir_a_otro_lugar(f) is False:
            self._releer = self.reloj()
        else:
            self._entrar(PICAR)

    def _en_minar(self, f) -> None:
        lleva = self.reloj() - self._sin_resultado_desde
        if lleva < self.cfg.sin_resultado:
            return
        medida = self._medir_inicio(f)
        if medida is None and lleva < self.cfg.sin_resultado + self.cfg.confirmar:
            return                                         # medir si está picando lleva un par de segundos
        causa = self._por_que_no_avanza(medida)
        d = self.distancia(self.veta)
        self.caso(f"sin_resultado_{causa}", f, veta=self.veta.id if self.veta else "", medida=medida, se_lo_vio_picar=self._golpeo,
                  cortes=self._cortes, distancia=None if d is None else round(d),
                  antes=[a for a in self._ultimas_acciones(lleva) if not a.endswith(f"tecla {self.cfg.tecla_z}")])
        self._anotar("sin_resultado", resultado=causa)
        self._hubo_resultado()
        if causa == SIN_CAUSA and not (self.veta and self.veta.lagrima):
            self._dejar("sin_resultado", descartar=True)
        elif causa == QUEDO_LEJOS and self.veta and not self.al_lado:      # al lado: el clic en la roca ya lo acerca
            self._mejor_distancia, self._mejoro = float("inf"), self.reloj()
            self._entrar(IR, causa)
            self._sin_picar_desde = None                   # vuelve a contar cuando llegue
        else:
            self._entrar(PICAR, causa)

    def _por_que_no_avanza(self, medida: Optional[str]) -> str:
        d = self.distancia(self.veta)
        if medida in (LEJOS, SE_ACERCA) or (d is not None and d > self.cfg.lejos_de_veta):
            return QUEDO_LEJOS
        if self._cortes or (self._golpeo and medida == SIN_GOLPE):
            return CORTADA                                 # lo dijo el chat, o estaba picando y ya no
        if medida == SIN_GOLPE:
            return NUNCA_EMPEZO
        return SIN_CAUSA

    # -- sentidos y movimientos: los que devuelven «no sé» los completan los pasos 5 a 8 -----
    def _mouse_a_casa(self) -> None:
        """El mouse sobre la flecha del minimapa: ahí el juego muestra la posición, y no tapa la roca."""
        self.seguir(*CURSOR_CASA)

    def _leer_canal(self, f) -> Optional[int]:
        return canal.leer_canal(f)

    def _leer_posicion(self, f) -> Optional[Tuple[int, int]]:
        """x, y del personaje. Solo se ve con el mouse en la flecha del minimapa: entre tanto vale la última, un rato."""
        pos, ahora = posicion.leer_posicion(f), self.reloj()
        if pos is not None:
            self._pos_leida = (ahora, pos)
        return self._pos_leida[1] if ahora - self._pos_leida[0] <= self.cfg.vale_posicion else None

    def _leer_vetas(self, f) -> Optional[List[Tuple[int, int, str]]]:
        """Puntos verdes del minimapa con su tipo, o None si no se pudo leer (paso 6)."""

    def _contar_gente(self, f) -> Optional[int]:
        """Personajes alrededor de la veta actual (paso 7)."""

    def _le_pegan(self, f) -> bool:
        """¿Un mob o alguien le está pegando? Por la vida que baja (`core/ataque.py`, desde el cableado)."""
        return bool(self.pegan())

    def _caminar(self, f) -> bool:
        """Avanza hacia la veta. True cuando llegó (paso 6)."""
        return False

    def _caminar_al_medio(self, f) -> None:
        """Avanza hacia `punto_base`, por la escalera si hay que cruzar `escalera_cruce_y` (paso 6)."""

    def _hay_lugar(self, f) -> Optional[bool]:
        """¿El lugar donde está parado sirve? None = sin detector (paso 7)."""

    def _buscar_roca(self, f) -> Optional[Tuple[int, int]]:
        """Dónde hacer clic en la roca, confirmado: con el mouse encima tiene que salir «Veta de …». Sin cartel no hay clic,
        porque otro bulto oscuro puede ser un mob y el clic lo ataca. Prueba primero donde estaba la última vez."""
        puntos = [self._roca] if self._roca else []
        puntos += [c for c in vetas.candidatas_roca(f, radio=self.cfg.radio_roca)
                   if not self._roca or math.hypot(c[0] - self._roca[0], c[1] - self._roca[1]) > 15]
        for p in puntos:
            if self.parado():
                return None
            self.seguir(*p)
            self.dormir(self.cfg.espera_cartel)
            nombre = vetas.leer_nombre(self.ver(), p)
            if nombre and nombre.startswith("Veta"):
                self._roca = p
                if self.veta and self.veta.tipo != nombre:
                    self.veta.tipo = nombre
                    self._anotar("veta_identificada")
                return p
        self._roca = None
        self._mouse_a_casa()
        return None

    def _medir_movimiento(self, f) -> None:
        """Cuánto cambió la imagen desde el cuadro anterior, en la caja del personaje y en el fondo. Solo mientras importa."""
        if self.estado not in (CONFIRMAR_INICIO, MINAR) or not isinstance(f, np.ndarray):
            self._gris = None
            return
        ahora, gris = self.reloj(), cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        if self._gris is not None:
            cambio = cv2.absdiff(gris, self._gris) > 15
            x, y = vista.YO
            cuerpo, fondo = float(cambio[y - 30:y + 30, x - 35:x + 35].mean()), float(cambio[150:520, 170:640].mean())
            self._muestras.append((ahora, cuerpo, fondo))
            if fondo >= self.cfg.camina_min:               # la cámara lo sigue: si se corre todo, está caminando
                self._se_movio = ahora
        if self.posicion != self._pos_antes and self.posicion and self._pos_antes:
            self._se_movio = ahora
        self._pos_antes = self.posicion or self._pos_antes
        self._gris = gris

    def _golpe(self) -> Optional[float]:
        """Cambio medio en la caja del personaje en el último segundo, quieto. None: todavía no hay muestras suficientes."""
        ahora = self.reloj()
        desde = max(ahora - self.cfg.ventana_golpe, self._ultimo_clic + self.cfg.tras_clic, self._se_movio)
        sirven = [c for t, c, _f in self._muestras if t > desde]
        if len(sirven) < 4 or ahora - desde < 0.8 * self.cfg.ventana_golpe:
            return None
        return sum(sirven) / len(sirven)

    def _medir_inicio(self, f) -> Optional[str]:
        """GOLPEA, SE_ACERCA, SIN_GOLPE o LEJOS; None = no se sabe (7.1). Primero si camina, porque caminar también mueve la
        caja del personaje y pasaría por golpe."""
        d, golpe = self.distancia(self.veta), self._golpe()
        if self._se_movio > self._ultimo_clic and (golpe is None or self.reloj() - self._se_movio < self.cfg.quieto):
            return SE_ACERCA
        if golpe is None:
            return None
        if d is not None and d > self.cfg.lejos_de_veta:
            return LEJOS
        return GOLPEA if golpe >= self.cfg.golpe_min else SIN_GOLPE

    def _anotar_medida(self, medida: Optional[str]) -> None:
        """Cada decisión con lo que se midió, para ajustar los umbrales."""
        golpe, fondo = self._golpe(), max((x for _t, _c, x in self._muestras), default=None)
        self._anotar("confirmar", resultado=medida or "sin_medir", mensaje=" ".join(
            f"{n}={'?' if v is None else format(v, '.3f')}" for n, v in (("golpe", golpe), ("fondo_max", fondo), ("tras_clic", self.reloj() - self._ultimo_clic))))

    def _ir_a_otro_lugar(self, f) -> Optional[bool]:
        """Prueba otro punto del anillo. False = no hay ninguno libre (paso 8)."""
