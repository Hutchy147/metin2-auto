"""Máquina de estados de la minería (modo 7). Pura, como `core/pescador.py`: pantalla, mouse, teclado y reloj se inyectan.

    BUSCAR -> IR -> EVALUAR -> PICAR -> CONFIRMAR_INICIO -> MINAR
                       \\-> REUBICAR -> PICAR

Diseño: docs/mineria-logica.md, secciones 2 a 8. Con un `caminante` (`core/caminante.py`) busca las vetas en el minimapa y va
solo; con `al_lado=True` el personaje ya está parado junto a la veta, se trabaja esa sola y al dejarla termina. Los sentidos y
movimientos que faltan (al final de la clase) devuelven «no sé».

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

from core import aviso_sale, canal, cartel, chat, detector_rocas, ia_lugar, lugar, posicion, ventanas, vetas, vista
from core.caminante import seccion
from core.recorrido import Recorrido
from core.ritmo import Ritmo
from core.radar import CENTRO, CURSOR_CASA, UNIDADES_POR_PX, _plano, a_mundo, puntos_verdes, valor_de
from core.tablero import SE_FUE

BUSCAR, IR, EVALUAR, PICAR = "buscar", "ir", "evaluar", "picar"
CONFIRMAR_INICIO, REUBICAR, MINAR = "confirmar_inicio", "reubicar", "minar"
PX_POR_S = 180                                   # camina unas 7 u/s, a 31 px por unidad, con margen
SIN_MOUSE = (CONFIRMAR_INICIO, MINAR)                # con dos cuentas, acá se suelta el mouse: solo se mira
PICANDO = (PICAR, CONFIRMAR_INICIO, MINAR)       # estados donde un mensaje del chat habla de esta veta

# lo que puede decir `_medir_inicio` (7.1)
GOLPEA, SE_ACERCA, SIN_GOLPE, LEJOS = "golpea", "se_acerca", "sin_golpe", "lejos"
TRABADO = "trabado"                              # corre contra alguien sin llegar a la roca

# por qué una veta no da resultado (6, regla de veta)
QUEDO_LEJOS, NUNCA_EMPEZO, CORTADA, SIN_CAUSA = "quedo_lejos", "nunca_empezo", "cortada", "sin_causa"


@dataclass
class Config:
    cada: float = 0.1                  # s entre pasos
    canal_cada: float = 1.0            # s entre lecturas del canal
    # 4. minimapa
    misma_veta: float = 14.0           # unidades: dos lecturas más cerca que esto son la misma veta
    alcance: float = 90.0              # unidades: más cerca que esto el punto tiene que verse en el minimapa (el radio es 104)
    borde: float = 49.0                # px desde el centro: más afuera el punto sale cortado por el borde y no se lee
    veta_nueva: float = 0.5            # s que un punto tiene que seguir ahí para ir a leerlo (un destello no es una veta)
    max_lecturas: int = 3              # veces que se pasa el mouse por un punto antes de dejarlo sin nombre
    releer_si_me_movi: float = 10.0    # u: desde otro lugar se vuelve a probar (encima de la veta la flecha tapa el punto, 15/12 02:08)
    releer_cartel: float = 2.0         # s entre una lectura fallida y la próxima
    espera_nombre: float = 0.55        # s con el mouse sobre el punto hasta que sale el cartel
    tipos_extra: str = ""              # solo para pruebas: otros tipos que se minan («cristal, cobre»), con la menor prioridad
    veta_ausente: float = 3.0          # s sin ver el punto, estando a la vista, para darla por desaparecida
    # 5. camino
    inalcanzable: float = 20.0         # s sin mejorar la mejor distancia lograda
    punto_base: Tuple[int, int] = (161, 849)       # el punto medio: desde acá se ve todo el terreno y cualquier veta nueva
    tolerancia_base: float = 3.0
    reposo: Tuple[int, int] = (400, 330)           # dónde espera el mouse en el punto medio: sobre la flecha, el cartel tapa vetas
    max_sin_roca: int = 3              # veces seguidas sin ver la roca para creer que se fue, si el minimapa no la mostraba
    sin_roca_las_dos: int = 2          # con dos cuentas: veces que no la vio cada una para dejarla (29/12: de a una tardaron 2 min y medio)
    radio_pegada: int = 260            # px alrededor del personaje donde se buscan las vetas que tapa la flecha del minimapa (8 u)
    mirar_minimapa: float = 10.0       # s entre miradas al minimapa sin el cartel de la posición, mientras pica
    releer_posicion: float = 20.0      # s entre lecturas de la posición mientras espera quieto
    sin_posicion: float = 10.0         # s sin poder leer la posición antes de avisar (sin ella no se mueve)
    reintentar_medio: float = 30.0     # s antes de volver a intentar el punto medio si no se pudo llegar
    parada: float = 3.0                # unidades de la veta donde se para; el clic en la roca hace el resto
    llegada: float = 1.5               # tolerancia de esa parada
    por_escalera: bool = False         # True: también va a las vetas de la otra sección, por la escalera (en prueba)
    escalera_pie: Tuple[int, int] = (162, 886)     # la línea del acantilado solo se cruza por la escalera (paso 5b)
    escalera_cabeza: Tuple[int, int] = (162, 860)
    # 6. lugar alrededor de la veta
    cuadros_lugar: int = 10            # cuadros seguidos que se miran para saber quién se mueve: un segundo
    paso_rodeo: float = 0.7            # s entre los clics con que rodea la roca (95 px son 0,45 s de caminar)
    olvidar_lugar: float = 30.0        # s que un lugar que no sirvió no se vuelve a probar
    tras_moverse: float = 1.5          # s entre el clic en el punto libre y el clic en la roca
    espera_senal: float = 4.0          # s esperando señal en un punto antes de probar otro
    recordar_ocupado: float = 8.0      # s que un lugar visto ocupado sigue contando: el vecino puede quedarse quieto un momento
    alcance_px: float = 57.0           # px de la roca elegida: más lejos no la pica. Medido: picando 49 a 52, trabado contra alguien 74 a 75
    pasitos: int = 3                   # pasos cortos para un costado antes de probar el otro
    max_pasitos: int = 9
    tras_pasito: float = 0.5           # s entre el paso al costado y el clic en la roca
    insistir: float = 10.0             # s sin encontrar otro lugar, si ya estaba al lado, antes de picar igual desde donde está
    releer_sin_lugar: float = 2.0      # s entre lecturas si no hay ningún punto libre
    sin_roca: float = 3.0              # s en PICAR sin encontrar la roca antes de reubicarse
    ia_lugar: bool = True              # usa `vetas/modelo_lugar.json` para elegir dónde pararse, si ya se entrenó (`core/ia_lugar.py`)
    ve_roca: float = 7.0               # u: más cerca que esto la roca tiene que verse en la pantalla (radio_roca / px_por_unidad, con margen)
    lagrima_sin_llegar: float = 180.0  # s intentando llegar a una Lágrima, como mínimo, antes de darla por inalcanzable
    descarte_sin_roca: float = 600.0   # s que no se elige una veta que no se vio en la pantalla desde ninguno de los cuatro lados
    recordar_sin_roca: float = 900.0   # s que se recuerda dónde se dejó una veta por no ver la roca: la segunda vez ahí, se veta
    # 6. regla de veta
    comun_sin_picar: float = 15.0      # s sin picar al lado de una veta común antes de descartarla
    descarte: float = 120.0            # s que una veta común descartada no se vuelve a elegir
    gente_comun: int = 3               # personajes alrededor de una común para descartarla antes de picar, si no queda un hueco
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
    intento_largo: float = float("inf")  # s picando de corrido tras los que ya no va a haber respuesta: el mensaje se perdió
    lejos_de_veta: float = 12.0        # unidades: más lejos que esto no se puede estar picando (a medir en el paso 4)
    contexto: float = 3.0              # s de clics y teclas que se guardan con «Minería finalizada»
    # recorrer los canales (`core/recorrido.py`)
    contar_cada: float = 300.0         # s; como mucho cada cuánto cuenta la Lágrima del inventario (al empezar y al agotar una veta)
    cambia_canal: bool = True          # busca una Lágrima en todos los canales; si no hay, espera en el canal 1 a que salgan vetas. Prendido por defecto (Mateo, 25/12)
    mirar_canal: float = 3.0           # s en el punto medio, con todo leído, para dar un canal por mirado
    tras_golpes: float = 20.0          # s antes de volver a intentar un cambio que cortaron los golpes
    # ritmo de la sesión (`core/ritmo.py`)
    ritmo: bool = False                # True: reacciona con tiempos variables, no repite el píxel del clic y descansa. El bot lo prende
    turno: float = 5400.0              # s de trabajo de corrido (±20 %) antes de un descanso; 0 = sin descansos
    descanso_min: float = 300.0        # s; una Lágrima lo corta
    descanso_max: float = 720.0
    # 7.3 recoger es solo apretar Z mientras mina, como el autocaza
    z_cada: float = 0.4                # s entre Z (±30 %)
    tecla_z: str = "z"
    ceder_picando: float = 3.0         # con dos cuentas: s que se tiene el mouse, al lado de la veta, antes de dejárselo a la otra si lo espera
    ceder_buscando: float = 0.8        # buscando o esperando no hay apuro: la otra puede haber terminado de picar y estar quieta (Mateo, 28/12)
    sin_nada: float = 15.0             # s que la segunda cuenta se queda sin veta antes de volver a «Elegir Servidor»
    tecla_inventario: str = "i"        # cierra la ventana de equipamiento si está abierta: tapa el minimapa y el chat (Mateo, 15/12)
    revisar_cartel: float = 1.0        # s entre miradas al cartel «SALE», que tapa el chat
    revisar_ventana: float = 3.0       # s entre miradas; al entrar a un canal, enseguida
    # picar
    espera_cartel: float = 0.35        # s con el mouse sobre la roca hasta que sale «Veta de …»
    radio_roca: int = 320              # px alrededor del personaje donde se busca la roca
    px_por_unidad: float = 31.0        # cuánto es una unidad en pantalla: la roca a 8,1 u estaba a 250 y 262 px (12/12, cámara desde arriba)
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
    lecturas: int = 0                  # veces que se pasó el mouse por su punto sin leer el nombre
    releer: float = float("-inf")      # desde cuándo se puede volver a probar
    leida_desde: Optional[Tuple[int, int]] = None      # dónde estaba yo en la última lectura fallida
    otra_seccion: bool = False         # ya se anotó que queda del otro lado del acantilado
    en_pantalla: Optional[Tuple[int, int]] = None      # dónde se vio la roca, si el minimapa no la muestra: la tapa la flecha
    sin_lugar: bool = False            # ya se anotó que no hay dónde pararse: adentro de un carrusel

    @property
    def lagrima(self) -> bool:
        return es_lagrima(self.tipo)


def es_lagrima(tipo: str) -> bool:
    return "lagrima" in _plano(tipo)


def prioridad(tipo: str) -> float:
    """Mayor = primero (`radar.VALORES`: desde el 25/12, solo Lágrima). 0 = no se mina, o no se sabe qué es."""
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
                 ciclo_veta: Callable[..., None] = _nada, lector=None, al_lado: bool = False, caminante=None,
                 cambiar: Optional[Callable[[int], object]] = None,
                 pegan: Callable[[], bool] = lambda: False, aviso: Callable[[str], None] = _nada, rng=random,
                 muestra_roca: Callable[..., object] = _nada, contar: Optional[Callable[[], None]] = None,
                 turno=None, objetivo: Optional[Tuple[float, float, str]] = None,
                 al_picar: Callable[["Veta"], None] = _nada, al_dejar: Callable[["Veta", str], None] = _nada,
                 sin_verla: Callable[["Veta", int], int] = lambda v, n: 0) -> None:
        self.sin_verla = sin_verla                 # con dos cuentas: anota cuántas veces no vi la roca y dice cuántas la otra (core/tablero.py)
        self.turno = turno                         # core.turno.Turno con dos cuentas; None con una
        self.objetivo = objetivo                   # la segunda cuenta: va a esa veta y, cuando no queda ninguna, termina
        self.al_picar, self.al_dejar = al_picar, al_dejar       # la líder anota en el tablero la veta que pica
        self.al_elegir: Callable[[Optional["Veta"]], None] = _nada      # con dos cuentas: a qué veta voy (None: a ninguna)
        self.de_la_otra: Callable[["Veta"], bool] = lambda v: False     # y si la otra va a esa o la está picando
        self.la_pica: Callable[["Veta"], bool] = lambda v: False        # y si la líder la tiene abierta: la está picando ahora
        self.la_dejo: Callable[["Veta"], Optional[float]] = lambda v: None      # hace cuántos s la otra la dio por terminada
        self._mirar_otra = float("-inf")
        self._nada_desde: Optional[float] = None
        self._arriba: Optional[float] = None       # rad del mapa que quedan hacia arriba en la pantalla; None = no se sabe
        self._media = False
        self._hechos = 0                           # pasos de verdad desde que recibió el mouse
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
        self._vetadas: List[Tuple[int, int, float]] = []       # (x, y, hasta): no se ve la roca desde donde se puede parar
        self._sin_roca_en: List[Tuple[int, int, float]] = []   # (x, y, hasta): se dejó una veta ahí por no ver la roca
        self._primero_al_medio = False             # recién entró al canal: antes de una común, pasar por el punto medio
        self._en_medio: Optional[bool] = None      # para anotar una sola vez que va o que llegó
        self._corte: Optional[str] = None
        self._acciones: deque = deque(maxlen=400)  # (reloj, qué) de cada clic y tecla
        self._ultimo_clic = self._ultimo_fin = float("-inf")
        self.al_lado = al_lado                     # ya está parado junto a la veta: se trabaja esa y termina
        self.caminante = caminante                 # core.caminante.Caminante; sin él no se mueve
        if caminante is not None:
            caminante.por_escalera = self.cfg.por_escalera
        self._corte_viaje: Optional[str] = None    # por qué se cortó la caminata en curso
        self._viaje_de: Optional[Veta] = None
        self._leida_ahora = False                  # la posición salió de este cuadro (o está quieto donde se leyó)
        self._quieto = False                       # esperando en el punto medio: la última posición sigue valiendo
        self._aviso_posicion = False
        self._no_antes = float("-inf")             # cuándo se puede volver a intentar el punto medio
        self._elegida_en = 0.0
        self.terminado: Optional[str] = None       # por qué terminó
        self.pegan, self.aviso, self.rng = pegan, aviso, rng
        self.muestra_roca = muestra_roca           # (cuadro, punto, tipo): datos para el detector de rocas (`core/ia_rocas.py`)
        self.contar, self._toca_contar, self._contado = contar, contar is not None, float("-inf")     # abre el inventario y suma las pilas
        self._pegaban = False
        self.ritmo = Ritmo(rng, turno=self.cfg.turno, descanso=(self.cfg.descanso_min, self.cfg.descanso_max)) if self.cfg.ritmo else None
        self.cambiar = cambiar                     # (canal) -> el canal al que entró, "golpes" si lo cortaron, "lleno", o None si falló
        self.recorrido = Recorrido() if self.cfg.cambia_canal and cambiar is not None and caminante is not None else None
        self._mira_desde: Optional[float] = None   # desde cuándo está en el punto medio con todo leído
        self._canal_no_antes = float("-inf")
        self._sin_cartel = float("-inf")                   # última vez que se miró el minimapa entero mientras pica
        self._sigue_en = float("-inf")                     # hasta cuándo espera antes del próximo clic
        self._piensa: Tuple[str, float] = ("", 0.0)        # la veta que va a elegir y desde cuándo
        self._descansa = False
        self._roca: Optional[Tuple[int, int]] = None           # dónde estaba la roca en el último clic
        self._pos_leida: Tuple[float, Optional[Tuple[int, int]]] = (float("-inf"), None)
        self._proxima_z = float("-inf")
        self._bultos = vetas.BultosQuietos()       # rocas que se ven en la pantalla, esperando en el punto medio
        self._gris = None                          # cuadro anterior, en gris
        self._muestras: deque = deque(maxlen=100)  # (reloj, cambio en la caja del personaje, cambio en el fondo)
        self._se_movio = float("-inf")             # última vez que se lo vio caminar
        self._pos_antes: Optional[Tuple[int, int]] = None
        self._ventana_mirada, self._ventana_intentos = float("-inf"), 0
        self._cartel_desde, self._cartel_clics = float("-inf"), 0
        self._anillo: Optional[Tuple[float, int, List[float]]] = None     # (cuándo, desde dónde, fracción en cada punto): la última mirada
        self._intento: Optional[Tuple[int, int, List[float]]] = None      # el clic en la roca que todavía no se sabe si picó
        self.modelo_lugar = ia_lugar.cargar() if self.cfg.ia_lugar else None
        self._nueva_veta(None)
        if objetivo is not None:
            x, y, tipo = objetivo
            self.vetas.append(Veta(f"{mapa}_{x}_{y}", x, y, tipo, reloj(), reloj()))
        if turno is not None and caminante is not None:
            c = caminante.camino
            c.ceder, c.ceder_cada, c.alguien_espera = self._ceder_andando, 2.0, turno.otra_espera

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
                self.al_picar(self.veta)
            if self.recorrido:
                self.recorrido.picando()
        self._anotar("estado", resultado=motivo)

    def _nueva_veta(self, v: Optional[Veta]) -> None:
        self.veta = v
        self.al_elegir(v)
        self._sin_picar_desde: Optional[float] = None      # None: todavía no llegó, o está picando
        self._ultimo_aviso = float("-inf")
        self._mejor_distancia, self._mejoro = float("inf"), self.reloj()
        self._lado = 0 if self.objetivo is None else 1     # la segunda, de otro costado que la líder (Mateo, 28/12). Desde qué lado se intenta llegar (cuartos de vuelta)
        self._clics_sin_golpe = 0
        self._vecinos: Optional[int] = None                # cuántos pican pegados a ella
        self._sin_roca = 0                                 # veces seguidas que no se encontró la roca
        self._roca_vista = False                           # `_roca` se confirmó con el cartel desde donde está parado ahora
        self._hay_hueco = False                            # se vio un lugar libre: con eso no importa cuántos sean
        self._probados: Dict[int, float] = {}              # punto del anillo que no sirvió -> hasta cuándo
        self._ocupados: Dict[int, float] = {}              # punto del anillo donde se vio a alguien -> hasta cuándo se lo recuerda
        self._trabado, self._trabado_desde = False, None
        self._insistir: Optional[float] = None             # desde cuándo, si no hay otro lugar libre, pica igual desde donde está
        self._mudos, self._respondio = 0, False            # intentos seguidos sin respuesta, y si alguna vez hubo una en esta veta
        self._pasitos, self._costado = 0, 1                # pasos cortos que lleva, y para qué lado
        self._aro_antes, self._cambio_costado = None, False  # dónde se vio la roca antes del último paso; si ya se probó el otro lado
        self._hubo_resultado()
        self._releer = float("-inf")
        self._intento = self._anillo = None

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
            self.al_dejar(v, motivo)
            if descartar and not v.lagrima:
                self._descartadas[v.id] = self.reloj() + self.cfg.descarte
                if self.recorrido and v.x is not None:
                    self.recorrido.descartar(self.canal, v.x, v.y, self.reloj())
            self._ultima = v
            if v.lagrima and (v.exitos or v.recolecciones):
                self._toca_contar = True                   # también si se fue sin el «Nada para extraer» (29/12, CH5)
            if self.al_lado:
                self.terminado = motivo
        self._nueva_veta(None)
        self._entrar(BUSCAR, motivo)

    # -- un paso ------------------------------------------------------------------
    def _mirar(self):
        """Todo lo que se lee de un cuadro, en el orden del encabezado. También corre en cada lectura mientras camina."""
        self.frame = f = self.ver()
        lineas = self.lector.leer(f)
        self._seguir_canal(f)
        self.posicion = self._leer_posicion(f)
        self._medir_movimiento(f)
        self._seguir_vetas(self._leer_vetas(f))
        self.gente = self._contar_gente(f)
        for linea in lineas:                               # de arriba hacia abajo: pueden entrar varias juntas
            self._mensaje(linea.clase)
        return f

    def paso(self) -> None:
        f = self._mirar()
        if self._cerrar_equipamiento(f) or self._cerrar_cartel(f):
            return
        if self._interrumpido(f) or self._regla_de_veta() or self.terminado:
            return
        # si contó hace poco queda pendiente: el 30/12 01:46 lo olvidó y el total quedó atrasado hasta la veta siguiente
        if self._toca_contar and self.estado == BUSCAR and self.contar is not None and self.reloj() - self._contado >= self.cfg.contar_cada:
            self._toca_contar, self._contado = False, self.reloj()
            self.contar()
            self._desde = self.reloj()                     # contar lleva ~14 s sin leer la posición: avisaba en falso (29/12)
            return
        if self.ritmo and self.veta is not None:
            self.ritmo.trabaja(self.reloj())
        if self.estado in (MINAR, REUBICAR) and self._cambiar_por_mejor():
            return
        if not self._con_turno():
            return
        self._hechos += 1
        getattr(self, f"_en_{self.estado}")(f)
        self._juntar()

    # -- dos cuentas (core/turno.py) ------------------------------------------------
    def _con_turno(self) -> bool:
        """¿Se puede hacer este paso? Picando suelta el mouse. En el resto lo pide y, si lo tuvo la otra cuenta, vuelve a mirar antes de tocar."""
        if self.turno is None:
            return True
        if self.estado in SIN_MOUSE or self._sin_nada_que_hacer():
            self.turno.soltar()
            return True
        if self.turno.tengo:
            # primero trabaja: el 28/12 lo devolvían apenas lo acomodaban, y las dos se lo pasaron un minuto sin hacer nada
            if self._hechos < 3 or not self.turno.ceder(self.parado, self.cfg.ceder_buscando if self.estado == BUSCAR else self.cfg.ceder_picando):
                return True
        else:
            antes = self.turno.esperado
            self.turno.tomar(self.parado)
            espero = self.turno.esperado - antes
            if espero >= 1.0:
                self._anotar("turno", resultado="espero", mensaje=f"{espero:.1f}s")
        if self.turno.tengo:
            self._volvio_el_mouse()
        return False

    def _sin_nada_que_hacer(self) -> bool:
        """La segunda, sin veta: solo espera a ver si aparece otra. Para mirar el minimapa quieta no hace falta el mouse."""
        return (self.objetivo is not None and self.estado == BUSCAR and self._nada_desde is not None and self._quieto
                and self._para_leer() is None and self._elegir() is None)

    def _volvio_el_mouse(self) -> None:
        """Lo tuvo la otra cuenta: vuelve a la flecha del minimapa, donde se lee la posición."""
        self._hechos = 0
        self._gris = None
        self._mouse_a_casa()
        self.dormir(self.cfg.espera_cartel)

    def _ceder_andando(self) -> None:
        """Entre pasos de la caminata, con las teclas sueltas."""
        if self.turno.ceder(self.parado, self.cfg.ceder_buscando) and self.turno.tengo:
            self._volvio_el_mouse()

    def _cerrar_equipamiento(self, f) -> bool:
        """Si la ventana de equipamiento está abierta, aprieta la tecla del inventario y vuelve a mirar. La tecla abre y cierra, y a
        veces el juego no la toma (15/12): por eso nunca se aprieta sin verla abierta. True si apretó (este paso ya se usó)."""
        ahora = self.reloj()
        if ahora - self._ventana_mirada < (0.8 if self._ventana_intentos else self.cfg.revisar_ventana):
            return False
        self._ventana_mirada = ahora
        if not self._ventana_abierta(f):
            if self._ventana_intentos:
                self._anotar("ventana_equipamiento", resultado="cerrada", mensaje=f"teclas={self._ventana_intentos}")
            self._ventana_intentos = 0
            return self._cerrar_inventario(f)
        self._ventana_intentos += 1
        if self._ventana_intentos > 5:                     # no la toma: avisa una vez y deja de insistir un rato
            if self._ventana_intentos == 6:
                self._avisar("no_puedo_cerrar_el_equipamiento")
            self._ventana_mirada = ahora + 30.0
            self._ventana_intentos = 0
            return False
        self.tecla(self.cfg.tecla_inventario)
        self.dormir(0.4)
        return True

    def _cerrar_inventario(self, f) -> bool:
        """El inventario solo, sin la de equipamiento: quedó abierto después de contar la Lágrima (28 y 29/12). Tapa un cuarto de la pantalla y
        el final del chat. Se cierra por su cruz: la tecla abriría la otra ventana. True si hizo el clic."""
        cruz = ventanas.cruz(f, "inventario")
        if cruz is None:
            return False
        self._anotar("ventana_inventario", resultado="cierra")
        self.clic(*cruz)
        self._mouse_a_casa()
        self.dormir(0.4)
        return True

    def _cerrar_cartel(self, f) -> bool:
        """El cartel «SALE» tapa el chat: se cierra apenas sale, también picando. True si hizo el clic (este paso ya se usó)."""
        ahora = self.reloj()
        if ahora < self._cartel_desde:
            return False
        self._cartel_desde = ahora + self.cfg.revisar_cartel
        cruz = aviso_sale.cruz(f)
        if cruz is None:
            self._cartel_clics = 0
            return False
        self._cartel_clics += 1
        self._anotar("cartel_sale", resultado="cierra", mensaje=f"clic={self._cartel_clics}")
        if self._cartel_clics >= 5:                        # no se cierra: avisa y lo vuelve a probar en un rato
            self._avisar("no_puedo_cerrar_el_cartel_que_tapa_el_chat")
            self._cartel_clics, self._cartel_desde = 0, ahora + 60.0
        self.clic(*cruz)
        self._mouse_a_casa()                               # el cursor quedaría encima del chat
        self.dormir(0.4)
        return True

    def pausar_ventana(self, seg: float) -> None:
        """Deja de cerrar la ventana de equipamiento por `seg` s (alguien la abrió a propósito: ver el inventario desde el celular)."""
        self._ventana_mirada, self._ventana_intentos = self.reloj() + seg, 0

    def _ventana_abierta(self, f) -> bool:
        return ventanas.equipamiento_abierto(f)

    def _juntar(self) -> None:
        """Z constante mientras está al lado de la veta: levanta lo que caiga. No espera ni confirma nada (7.3). También entre un intento y
        el otro: el mineral cae justo ahí, y el 12/12 quedó uno de Lágrima en el piso mientras buscaba la roca."""
        ahora = self.reloj()
        if self.turno is not None and not self.turno.tengo:    # el mineral cae al terminar un intento, y ahí el mouse vuelve a ser suyo
            return
        if self.estado in (PICAR, CONFIRMAR_INICIO, MINAR, REUBICAR) and ahora >= self._proxima_z:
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
        """Las cuatro de la lista no se dejan por gente ni por tiempo (Mateo, 12/12): se busca lugar hasta entrar o hasta que se agota. Las de
        `tipos_extra`, que son de prueba: tope sin picar y descarte. True si la dejó."""
        v, cfg, ahora = self.veta, self.cfg, self.reloj()
        if v is None:
            return False
        if self._firme(v):
            if self._sin_picar_desde is not None and \
                    ahora - max(self._sin_picar_desde, self._ultimo_aviso) >= cfg.aviso_lagrima:
                self._ultimo_aviso = ahora
                self._avisar("lagrima_sin_picar" if v.lagrima else "veta_sin_picar")
            return False
        if self.estado in (IR, EVALUAR) and self.gente is not None and self.gente >= cfg.gente_comun and not self._hay_hueco:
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
            if self.estado == MINAR:
                self._cerrar_intento(True, clase)
            golpeo = self._golpeo
            self._hubo_resultado()
            if self.estado == MINAR:                       # sigue con el mismo pique
                self._sin_resultado_desde, self._golpeo = ahora, golpeo
        if v and v is self.veta and clase in (chat.SATISFACTORIA, chat.FALLO, chat.NADA):
            v.visto = ahora                                # el chat habla de ella: sigue ahí
        if clase in (chat.SATISFACTORIA, chat.FALLO) and self.estado in PICANDO + (REUBICAR,):
            self._mudos, self._respondio = 0, True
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
        if self.estado == REUBICAR and clase in (chat.SATISFACTORIA, chat.FALLO):
            self._trabado, self._insistir = False, None    # 29/12 21:28: se creyó trabado, pero estaba picando
            self._entrar(PICAR, "respondio")
            return
        if self.estado not in PICANDO and not (self.estado == REUBICAR and clase == chat.NADA):
            return
        if resultado == "fin_de_intento":
            if self.ritmo:
                self._sigue_en = ahora + self.ritmo.entre_intentos()       # la Z sigue: es cuando cae el mineral
            self._entrar(PICAR, resultado)
        elif clase == chat.FINALIZADA:
            self._cortes += 1
            self.caso("mineria_finalizada", self.frame, veta=v.id if v else "", estado=self.estado,
                      antes=self._ultimas_acciones(self.cfg.contexto))
            self._entrar(PICAR, clase)
        elif clase == chat.NADA:                           # la veta se desvanece: no se vuelve, sea del tipo que sea
            if self.veta:
                self.veta.agotada = True
                self.sin_verla(self.veta, SE_FUE)
            self._dejar("agotada")
            self._toca_contar = True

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
        else:
            self._otro_canal(leido)

    def _otro_canal(self, canal_nuevo: int) -> None:
        """Las vetas son otras."""
        self._dejar("cambio_de_canal")
        self.cerrar("cambio_de_canal")
        self._descartadas.clear()
        self._sin_roca_en.clear()                          # otras vetas; las vetadas no: es el lugar el que no deja ver la roca
        self._ultima = self._pos_previa = self._canal_otro = self._en_medio = self._mira_desde = None
        self._primero_al_medio = True
        self.canal = canal_nuevo
        self._ventana_mirada = float("-inf")               # al entrar a un canal se mira enseguida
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
            if not v.tipo:                                 # andando la primera lectura erra: hasta leer el cartel, vale la última
                v.x, v.y = x, y
            a_la_vista.append(v)
        for v in [v for v in self.vetas if v not in a_la_vista]:
            d = self.distancia(v)
            if d is None or d > self.cfg.alcance or self.la_pica(v):    # lejos no se sabe si sigue. Si la líder la
                v.ausente_desde = None                     # está picando, sigue: el 30/12 03:22 la segunda la dio por terminada a 78 u
            elif v.ausente_desde is None:
                v.ausente_desde = ahora
            elif ahora - v.ausente_desde >= self.cfg.veta_ausente:
                self._desaparecio(v, "desaparecio" if v.ausente_desde - v.visto < 2.0 else "no_estaba_al_volver")
        self._pos_previa = self.posicion

    def _desaparecio(self, v: Veta, fin: str = "desaparecio") -> None:
        if v in self.vetas:
            self.vetas.remove(v)
        self._descartadas.pop(v.id, None)
        self._anotar("veta_desaparece", veta=v)
        self._cerrar_veta(v, fin)

    def _cerrar_veta(self, v: Veta, fin: str) -> None:
        ahora = self.reloj()
        self.ciclo_veta(canal=self.canal, id_veta=v.id, tipo_veta=v.tipo, aparecio_hace=ahora - v.aparecio, visto_hace=ahora - v.visto,
                        fin=fin, entera=v.vio_nacer and fin == "desaparecio", piques=v.piques, exitos=v.exitos,
                        fallas=v.fallas, recolecciones=v.recolecciones)

    def _elegir(self) -> Optional[Veta]:
        """La de tipo con más prioridad y, entre iguales, la más cercana."""
        ahora, sirven = self.reloj(), self._sirven()
        if self.recorrido and self.recorrido.solo_lagrima:         # recorriendo los canales, las demás se anotan y se sigue
            sirven = [v for v in sirven if v.lagrima]
        if self.ritmo and self.ritmo.descansando(ahora):   # descansando solo se levanta por una Lágrima
            sirven = [v for v in sirven if v.lagrima]
        if not sirven:
            return None
        mejor = max(self._prioridad(v.tipo) for v in sirven)
        sirven = [v for v in sirven if self._prioridad(v.tipo) == mejor]
        if len(sirven) > 1:                                # con dos cuentas, una a cada una (Mateo, 29/12); si queda una sola, las dos a esa
            sirven = [v for v in sirven if not self.de_la_otra(v)] or sirven
        return sirven[0] if len(sirven) == 1 else min(sirven, key=self._lejos)

    def otra_lagrima(self) -> Optional[Veta]:
        """Otra Lágrima a la que se puede ir, además de la que se está picando: la más cercana. La líder se la anota a la segunda."""
        otras = [v for v in self._sirven() if v is not self.veta and v.lagrima and v.x is not None]
        return min(otras, key=self._lejos) if otras else None

    def _sirven(self) -> List[Veta]:
        """Solo tipos permitidos, a las que se puede ir, sin agotadas ni descartadas."""
        ahora = self.reloj()
        return [v for v in self.vetas if v.ausente_desde is None and not v.agotada and self._prioridad(v.tipo) > 0
                and self._descartadas.get(v.id, 0.0) <= ahora and not self._vetada(v) and self._de_este_lado(v) and self._hay_parada(v)]

    def _prioridad(self, tipo: str) -> float:
        extra = [t for t in (_plano(t).strip() for t in self.cfg.tipos_extra.split(",")) if t]
        return prioridad(tipo) or (0.5 if any(t in _plano(tipo) for t in extra) else 0.0)

    @staticmethod
    def _firme(v: Veta) -> bool:
        """Una de las que interesan (`radar.VALORES`): no se abandona."""
        return prioridad(v.tipo) > 0

    def _lejos(self, v: Veta) -> float:
        """Distancia por el camino. Sin caminante o sin posición, en línea recta."""
        if self.caminante is None or self.posicion is None:
            return self.distancia(v) or 0.0
        p = self.caminante.parada(self.posicion, (v.x, v.y), self.cfg.parada)
        return self.caminante.largo(self.posicion, p) if p else float("inf")

    def _hay_parada(self, v: Veta) -> bool:
        """Las vetas de adentro de los carruseles (`marca_8` y `marca_9`) se ignoran, también una Lágrima: el techo las tapa y habría
        que acercar y mover la cámara (decisión de Mateo, 12/12)."""
        if self.caminante is None or self.posicion is None or (not self.caminante.bajo_techo((v.x, v.y))
                                                               and self.caminante.parada(self.posicion, (v.x, v.y), self.cfg.parada)):
            return True
        if not v.sin_lugar:
            v.sin_lugar = True
            self._anotar("sin_lugar", veta=v)
        return False

    def _de_este_lado(self, v: Veta) -> bool:
        """PROVISIONAL hasta el paso 5b: una veta del otro lado del acantilado no se elige, porque todavía no usa la escalera."""
        if self.caminante is None or self.posicion is None or self.cfg.por_escalera or seccion((v.x, v.y)) == seccion(self.posicion):
            return True
        if not v.otra_seccion:
            v.otra_seccion = True
            self._anotar("otra_seccion", veta=v)
        return False

    # -- estados ----------------------------------------------------------------------
    def _en_buscar(self, f) -> None:
        if self._leer_nombres():
            return                                         # primero saber qué hay
        self._ver_descanso()
        v = self._elegir() if self.objetivo is None or self.posicion is not None else None
        if v is not None and (v.lagrima or not self._primero_al_medio):
            if not self._reacciono(v):
                return
            if self.recorrido and v.lagrima:
                self.recorrido.eligio_lagrima()
            self._mira_desde = None
            self._nueva_veta(v)
            self._primero_al_medio, self._en_medio = False, None
            self._elegida_en, self._quieto = self.reloj(), False
            self._roca = v.en_pantalla                     # ya se sabe dónde está la roca
            self._bultos.olvidar()
            self._mouse_a_casa()
            self._nada_desde = None
            self._entrar(IR, "elegida")
            return
        if self.objetivo is not None:                      # la segunda no busca por su cuenta: eso lo hace la líder
            self._sin_objetivo()
            return
        self._al_punto_medio(f)
        self._ver_canales()

    def _sin_objetivo(self) -> None:
        if self.posicion is None:
            self._mouse_a_casa()                           # sin saber dónde está no se elige nada
        else:
            self._quieto = True                            # no se mueve: la posición sigue valiendo sin el mouse en la flecha
        ahora = self.reloj()
        if self._nada_desde is None:
            self._nada_desde = ahora
        elif ahora - self._nada_desde >= self.cfg.sin_nada:
            self.terminado = "sin_vetas"

    # -- recorrer los canales ---------------------------------------------------------
    def _ver_canales(self) -> None:
        """Desde el punto medio se ve todo el terreno: con todo leído y nada que minar, `recorrido` dice si hay que ir a otro canal."""
        ahora = self.reloj()
        if self.recorrido is None or self.canal is None or self.estado != BUSCAR or (self.ritmo and self.ritmo.descansando(ahora)):
            return
        if self.posicion is None or self._sin_nombre() or not (self._en_medio or ahora < self._no_antes):
            self._mira_desde = None
            return
        if self._mira_desde is None:
            self._mira_desde = ahora
        if ahora - self._mira_desde < self.cfg.mirar_canal or ahora < self._canal_no_antes:
            return
        antes, sirven = self.recorrido.fase, self._sirven()
        destino = self.recorrido.leido(self.canal, ahora, [(self._prioridad(v.tipo), v.tipo, v.x, v.y) for v in sirven],
                                       [(v.x, v.y) for v in self.vetas if v.ausente_desde is None and not v.agotada])
        if destino is not None or self.recorrido.fase != antes:
            self._anotar("recorrido", resultado=f"CH{destino}" if destino else "se_queda",
                         mensaje=f"{self.recorrido.fase} sirven={','.join(v.tipo for v in sirven) or '-'} a_la_vista={len(self.vetas)}")
        if destino is not None:
            self._ir_al_canal(destino)

    def _ir_al_canal(self, destino: int) -> None:
        no_entro: List[int] = []                           # en este viaje
        for _ in range(2 * len(self.recorrido.canales)):
            t0 = self.reloj()
            r = self.cambiar(destino)
            if self.parado():
                return
            self._anotar("cambio_canal", resultado=f"CH{destino}" if isinstance(r, int) else str(r or "fallo"),
                         mensaje=f"pedido={destino} tardo={self.reloj() - t0:.0f}s")
            if r == "golpes":                              # sigue en el mundo, en el mismo canal
                self._canal_no_antes = self.reloj() + self.cfg.tras_golpes
                return
            if isinstance(r, int):
                self._otro_canal(r)
                self._desde = self.reloj()
                self._pos_leida, self._quieto, self._no_antes = (self._desde, None), False, float("-inf")
                self.posicion = None                       # hay que volver a leerla
                self._canal_leido = self.reloj()
                self._bultos.olvidar()
                self.caminante.olvidar_rumbo()
                return
            # quedó en los menús: a algún canal hay que entrar. Si el suyo también se llenó, a cualquiera que todavía no haya probado
            no_entro.append(destino)
            destino = self.recorrido.fallo(self.canal, destino, self.reloj()) or self.canal
            if destino in no_entro:
                libres = [c for c in self.recorrido.canales if c not in no_entro]
                if not libres:                             # probó los seis: otra pasada
                    no_entro, libres = [], list(self.recorrido.canales)
                destino = libres[0]
        self._avisar("no_pude_cambiar_de_canal")
        self.terminado = "no_pude_cambiar_de_canal"

    def _ver_descanso(self) -> None:
        if self.ritmo is None:
            return
        ahora = self.reloj()
        if self._elegir() is None and self.ritmo.toca_descanso(ahora):       # con otra veta a la vista, primero esa
            self._descansa = True
            self._anotar("descanso", resultado="empieza", mensaje=f"min={(self.ritmo.hasta - ahora) / 60:.0f}")
        elif self._descansa and not self.ritmo.descansando(ahora):
            self._descansa = False
            self._anotar("descanso", resultado="termina")

    def _reacciono(self, v: Veta) -> bool:
        """Nadie sale corriendo en el mismo instante en que aparece la veta."""
        if self.ritmo is None:
            return True
        ahora = self.reloj()
        if self._piensa[0] != v.id:
            self._piensa = (v.id, ahora + self.ritmo.reaccion())
        if ahora < self._piensa[1]:
            return False
        self._piensa = ("", 0.0)
        self.ritmo.cortar()
        return True

    # -- nombres de las vetas (4) ---------------------------------------------------------
    def _sin_nombre(self) -> List[Veta]:
        if self.posicion is not None:                      # las que no se pudieron leer de cerca se prueban de nuevo desde otro lugar
            for v in self.vetas:
                if (not v.tipo and v.lecturas >= self.cfg.max_lecturas and v.leida_desde is not None
                        and math.hypot(self.posicion[0] - v.leida_desde[0], self.posicion[1] - v.leida_desde[1]) >= self.cfg.releer_si_me_movi):
                    v.lecturas, v.leida_desde = 0, None
        return [v for v in self.vetas if not v.tipo and not v.agotada and v.ausente_desde is None and v.lecturas < self.cfg.max_lecturas]

    def _para_leer(self) -> Optional[Veta]:
        """Un punto sin nombre que sigue ahí hace rato y se puede leer ya."""
        ahora = self.reloj()
        return next((v for v in self._sin_nombre() if ahora - v.aparecio >= self.cfg.veta_nueva and ahora >= v.releer), None)

    def _leer_nombres(self) -> bool:
        """Pasa el mouse por un punto sin nombre. True si hay alguno por leer o por confirmar (y entonces no se elige todavía)."""
        if self.caminante is None or self.posicion is None:
            return False
        v = self._para_leer()
        if v is None:
            return any(v.lecturas == 0 for v in self._sin_nombre())
        punto = tuple(round(c + (a - b) / UNIDADES_POR_PX) for c, a, b in zip(CENTRO, (v.x, v.y), self.posicion))
        self.seguir(*punto)
        self.dormir(self.cfg.espera_nombre)
        cuadro = self.ver()
        leido = self._leer_cartel(cuadro, punto)
        self._mouse_a_casa()
        self.dormir(self.cfg.espera_cartel)
        cerca = leido is not None and math.hypot(leido["x"] - v.x, leido["y"] - v.y) <= self.cfg.misma_veta
        if cerca:
            v.x, v.y = leido["x"], leido["y"]              # la del cartel es exacta
        if cerca and leido["nombre"]:
            v.tipo = leido["nombre"]
            self._anotar("veta_identificada", veta=v, mensaje="cartel", resultado=f"{v.x},{v.y}")
            return True
        v.lecturas, v.releer = v.lecturas + 1, self.reloj() + self.cfg.releer_cartel
        v.leida_desde = tuple(self.posicion) if self.posicion is not None else None
        if v.lecturas >= self.cfg.max_lecturas:
            self._anotar("veta_sin_nombre", veta=v)
            self.caso("veta_sin_nombre", cuadro, veta=v.id, punto=punto)
        return True

    # -- caminar (5) ------------------------------------------------------------------------
    def _viajar(self, destino: Tuple[float, float], tolerancia: float) -> str:
        """Camina hasta `destino` sin dejar de mirar. Devuelve cómo terminó el viaje, o por qué lo cortó."""
        self._quieto, self._corte_viaje, self._viaje_de = False, None, self.veta
        self._bultos.olvidar()
        t0, cam = self.reloj(), self.caminante
        self._mouse_a_casa()
        self.dormir(self.cfg.espera_cartel)
        cam.usar(self._leer_andando, lambda: self._corte_viaje is not None or self.parado(), self._anotar)
        if not cam.listo:
            calibro = cam.calibrar()
            self._anotar("calibracion", resultado="lista" if calibro else self._corte_viaje or "no_pudo", mensaje=f"tardo={self.reloj() - t0:.1f}s")
            if not calibro:
                return self._corte_viaje or "sin_calibrar"
            self._mejoro = self.reloj()                    # lo que tardó en calibrar no es no avanzar
        resultado = cam.ir(self.posicion or self._pos_leida[1], destino, tolerancia)
        resultado = self._corte_viaje or resultado
        self._arriba = cam.camino.rumbo                    # caminó con la W: hacia allá es arriba en la pantalla, y los clics no giran la cámara
        self._anotar("camino", resultado=resultado, mensaje=f"a={destino[0]:.0f},{destino[1]:.0f} tardo={self.reloj() - t0:.1f}s")
        return resultado

    def _leer_andando(self) -> Optional[Tuple[int, int]]:
        """Los ojos del caminante: un cuadro entero, para no perder el chat ni una interrupción. Devuelve la posición de ese cuadro."""
        f = self._mirar()
        if self._corte_viaje is None:
            self._corte_viaje = self._por_que_cortar(f)
        return self.posicion if self._leida_ahora else None

    def _por_que_cortar(self, f) -> Optional[str]:
        if self._interrumpido(f) or self._regla_de_veta() or self.terminado or self.veta is not self._viaje_de:
            return "interrumpido"
        # puede ser una Lágrima. Yendo a una Lágrima no: nada la supera y los nombres no se leen en IR, así que cortaba cada viaje
        # al medio segundo y se quedaba quieto (13/12, 15:58 a 16:05)
        if self._para_leer() is not None and not (self.veta and self.veta.lagrima):
            return "punto_nuevo"
        if self.veta is None:
            v = self._elegir()
            if v is not None and (v.lagrima or not self._primero_al_medio):
                return "aparecio_veta"
        falta, ahora = self.caminante.falta(self.posicion), self.reloj()
        if falta is not None and falta < self._mejor_distancia - 1.0:      # la lectura tiene ±1
            self._mejor_distancia, self._mejoro = falta, ahora
        elif ahora - self._mejoro >= self.cfg.inalcanzable:
            return "inalcanzable"
        return None

    def _al_punto_medio(self, f) -> None:
        """Nada para hacer: ir al punto medio y esperar ahí mirando el minimapa."""
        ahora, d = self.reloj(), float("inf")
        if self.caminante is not None and self.posicion is None:
            self._mouse_a_casa()                           # primero saber dónde está
            if ahora - max(self._desde, self._pos_leida[0]) >= self.cfg.sin_posicion and not self._aviso_posicion:
                self._aviso_posicion = True
                self.caso("sin_posicion", self.frame)
                self._avisar("no_puedo_leer_la_posicion")
            return
        self._aviso_posicion = False
        if self.posicion is not None:
            d = math.hypot(self.cfg.punto_base[0] - self.posicion[0], self.cfg.punto_base[1] - self.posicion[1])
        if d <= self.cfg.tolerancia_base * (3 if self._en_medio else 1):       # ya llegó: no se acomoda por un paso
            self._llego_al_medio()
            self._esperar_mirando()
            return
        if self.caminante is not None and self.posicion is not None and \
                (ahora < self._no_antes or (not self.cfg.por_escalera and seccion(self.posicion) != seccion(self.cfg.punto_base))):
            if self._en_medio is not False and ahora >= self._no_antes:
                self._en_medio = False
                self._anotar("punto_medio", resultado="otra_seccion")
            self._primero_al_medio = False
            self._esperar_mirando()
            return
        if self._en_medio is not False:
            self._en_medio = False
            self._mejor_distancia, self._mejoro = float("inf"), ahora
            self._anotar("punto_medio", resultado="va")
        if self.caminante is None and d < self._mejor_distancia:       # con caminante se mide en el viaje, por la ruta
            self._mejor_distancia, self._mejoro = d, ahora
        elif ahora - self._mejoro >= self.cfg.inalcanzable:
            self._anotar("punto_medio", resultado="inalcanzable")
            self._primero_al_medio = False                 # no se puede llegar: no frenar las comunes por eso
            self._mejor_distancia, self._mejoro = float("inf"), ahora
            if self.caminante is not None:
                self._no_antes = self._mejoro = ahora + self.cfg.reintentar_medio      # la espera no cuenta como no avanzar
                return
        if self._caminar_al_medio(f):
            self._llego_al_medio()

    def _llego_al_medio(self) -> None:
        if self._en_medio is not True:
            self._en_medio = True
            self._anotar("punto_medio", resultado="llego")
        self._primero_al_medio = False

    def _esperar_mirando(self) -> None:
        """Quieto, con el mouse lejos del minimapa: sobre la flecha, el cartel de la posición tapa los puntos de la izquierda."""
        if self.caminante is None or self.posicion is None:
            return
        self._quieto = True
        if self.reloj() - self._pos_leida[0] >= self.cfg.releer_posicion:
            self._mouse_a_casa()
        else:
            self.seguir(*self.cfg.reposo)
            self._buscar_pegada()

    def _buscar_pegada(self) -> None:
        """Una veta a menos de 6 u queda tapada por la flecha del minimapa (Mateo, 12/12), pero la roca se ve en la pantalla: se pasa el
        mouse por los bultos quietos y el cartel dice si es una veta."""
        ahora = self.reloj()
        p = self._bultos.mirar(self.frame, ahora, self.cfg.radio_pegada) if isinstance(self.frame, np.ndarray) else None
        for v in [v for v in self.vetas if v.en_pantalla and self._bultos.sigue(v.en_pantalla) is False]:
            self._desaparecio(v)                           # el minimapa no lo puede decir: cuenta como vista mientras la flecha la tape
        if p is None:
            return
        self.seguir(*p)
        self.dormir(self.cfg.espera_cartel)
        nombre = vetas.leer_nombre(self.ver(), p)
        self.seguir(*self.cfg.reposo)
        self._bultos.revisado(p, ahora)
        if not nombre or not nombre.startswith("Veta"):
            return
        x, y = self.posicion
        v = min(self.vetas, key=lambda o: math.hypot(o.x - x, o.y - y), default=None)
        if v is None or v.agotada or math.hypot(v.x - x, v.y - y) > self.cfg.misma_veta:
            v = Veta(f"{self.mapa}_{x}_{y}", x, y, nombre, ahora, ahora, vio_nacer=True)      # a 1 a 8 u de acá: el clic hace el resto
            self.vetas.append(v)
        v.tipo, v.visto, v.ausente_desde, v.en_pantalla = nombre, ahora, None, p
        self._anotar("veta_pegada", veta=v, mensaje=f"px={p[0]},{p[1]}")

    def _mirar_sin_cartel(self) -> None:
        """Picando, el mouse está en la flecha y el cartel de la posición tapa la franja izquierda del minimapa: cada tanto se lo corre."""
        ahora = self.reloj()
        if self.estado != MINAR or self.posicion is None or ahora - self._sin_cartel < self.cfg.mirar_minimapa:
            return
        self._sin_cartel = ahora
        self.seguir(*self.cfg.reposo)
        self.dormir(self.cfg.espera_cartel)
        self._leida_ahora = True                           # picando no se mueve: vale la última posición
        self._seguir_vetas(self._leer_vetas(self.ver()))
        self._mouse_a_casa()

    def _cambiar_por_mejor(self) -> bool:
        """Si aparece una veta de más prioridad, se deja la de ahora, también a medio picar (Mateo, 12/12). La que se deja no se descarta:
        si sigue ahí, se vuelve después. Con una Lágrima no hay nada mejor, así que ni se mira. True: este paso ya se usó."""
        v = self.veta
        if v is None or v.lagrima or self.al_lado or self.caminante is None:
            return False
        self._mirar_sin_cartel()
        leyo, mejor = self._leer_nombres(), self._elegir()
        if mejor is not None and mejor is not v and self._prioridad(mejor.tipo) > self._prioridad(v.tipo):
            self._dejar("aparecio_mejor")
            return True
        return leyo

    def _en_ir(self, f) -> None:
        v = self.veta
        if self._cambiar_por_mejor():
            return
        llego = self._caminar(f)
        if self.veta is not v:                             # la dejó mientras caminaba
            return
        ahora, d = self.reloj(), self.distancia(v)
        if llego:
            self._sin_picar_desde = ahora
            self._anotar("llegada", mensaje=f"elegir_llegar={ahora - self._elegida_en:.1f}s")
            self._entrar(EVALUAR, "llego")
            return
        if self.caminante is None and d is not None and d < self._mejor_distancia:
            self._mejor_distancia, self._mejoro = d, ahora
        elif ahora - self._mejoro >= self.cfg.inalcanzable:
            v = self.veta
            # una Lágrima, dos vueltas enteras: el 25/12 y el 30/12 una pared que no se ve la dejó girando a 6 u de (209,876), sin tope
            if (self._lado < 8 or ahora - self._elegida_en < self.cfg.lagrima_sin_llegar) if v.lagrima else (self._firme(v) and self._lado < 3):
                self._lado += 1                            # la próxima, desde otro lado
                self._anotar("inalcanzable", resultado="reintenta")
                self._mejor_distancia, self._mejoro = float("inf"), ahora
            elif v.lagrima:
                self._vetar(v)
                self._dejar("inalcanzable")
            else:
                self._dejar("inalcanzable", descartar=True)

    def _en_evaluar(self, f) -> None:
        libre = self._hay_lugar(f)
        if self._regla_de_veta():                          # ya se sabe cuánta gente hay
            return
        if libre is False:
            self._entrar(REUBICAR, "ocupado")
        else:                                              # libre, o sin detector: directo a la roca
            self._entrar(PICAR)

    def _en_picar(self, f) -> None:
        if self.reloj() < self._sigue_en:
            self._desde = self.reloj()                     # el tope de buscar la roca empieza después
            return
        roca = self._buscar_roca(f)
        if roca is not None:
            self.clic(*(self.ritmo.clic(roca) if self.ritmo else roca))
            self._ultimo_clic, self._sin_roca = self.reloj(), 0
            if self.veta:
                self.sin_verla(self.veta, 0)
            self._abrir_intento(roca)
            if self.caminante is not None:
                self.caminante.olvidar_rumbo()             # el clic lo hace girar
            self._gris = None
            self._muestras.clear()
            self._mouse_a_casa()
            self._entrar(CONFIRMAR_INICIO, "clic")
        elif self.reloj() - self._desde >= self.cfg.sin_roca:
            self.caso("sin_roca", f, veta=self.veta.id if self.veta else "")
            self._sin_roca += 1
            otra = self.sin_verla(self.veta, self._sin_roca) if self.veta else 0
            ninguna = otra >= SE_FUE or min(otra, self._sin_roca) >= self.cfg.sin_roca_las_dos
            if self.veta and (ninguna or self._sin_roca >= self.cfg.max_sin_roca) and self._sin_roca_salida(ninguna):
                return
            self._entrar(REUBICAR, "sin_roca")

    def _sin_roca_salida(self, ninguna: bool = False) -> bool:
        """Varias veces seguidas sin ver la roca. Sin esto alternaba PICAR y REUBICAR para siempre: 74 min a 11 u de un Ébano que no
        entraba en la pantalla (13/12, 18:21) y 73 min encima de una Lágrima que otros agotaron (14/12, 01:16), porque la flecha del
        minimapa tapa el punto y la veta seguía contando como vista. `ninguna`: la otra cuenta, al lado, tampoco la ve. True: ya decidió."""
        v, n, cfg = self.veta, self._sin_roca, self.cfg
        d = self.distancia(v)
        if v.en_pantalla or (d is not None and d <= cfg.ve_roca and (ninguna or n >= 2 * cfg.max_sin_roca)):
            # al lado y sin roca: ya no está. Si sigue, el minimapa la vuelve a mostrar al alejarse; la segunda vez en el mismo lugar
            # es que la roca no se ve desde donde se para (detrás de una columna): se deja de elegir un rato
            ahora, otra_vez = self.reloj(), self._vetada(v, "sin_roca")
            self._anotar("sin_roca", resultado="vetada" if otra_vez else "se_fue", mensaje=f"veces={n}" + (" las_dos" if ninguna else ""))
            self.sin_verla(v, SE_FUE)
            if v.x is not None:
                self._sin_roca_en.append((v.x, v.y, ahora + cfg.recordar_sin_roca))
                if otra_vez:
                    self._vetar(v)
            self._desaparecio(v, "sin_roca")
            self._dejar("desaparecio")
            return True
        if n < cfg.max_sin_roca:                           # `ninguna`, pero yo estoy lejos: todavía no me consta
            return False
        if d is not None and d <= cfg.ve_roca:
            if n == cfg.max_sin_roca:                      # un paso corto al costado: puede taparla alguien
                x = vista.YO[0] + self.rng.choice((-1, 1)) * 90
                self._anotar("pasito", resultado="derecha" if x > vista.YO[0] else "izquierda", mensaje=f"n=0 sin_roca={n}")
                self.clic(x, vista.YO[1] + 30)
                self.dormir(cfg.tras_pasito + 0.5)
                if self.caminante is not None:
                    self.caminante.olvidar_rumbo()
            return False
        if d is None or self.caminante is None or self.al_lado:
            return False
        self._lado += 1                                    # lejos para verla en la pantalla: acercarse por otro lado
        if self._lado >= 4:
            self._anotar("sin_roca", resultado="inalcanzable", mensaje=f"d={d:.0f}")
            self._vetar(v)                                 # también una Lágrima: no se la vio desde ningún lado
            self._dejar("inalcanzable")
            return True
        self._anotar("sin_roca", resultado="otro_lado", mensaje=f"lado={self._lado} d={d:.0f}")
        self._sin_roca, self._sin_picar_desde = 0, None
        self._mejor_distancia, self._mejoro = float("inf"), self.reloj()
        self._roca, self._roca_vista = None, False
        self._entrar(IR, "sin_roca")
        return True

    def _vetada(self, v: Veta, cual: str = "vetada") -> bool:
        """¿`v` cae donde hace poco no se vio la roca (`sin_roca`) o donde quedó vetada?"""
        ahora, lista = self.reloj(), self._sin_roca_en if cual == "sin_roca" else self._vetadas
        return v.x is not None and any(h > ahora and math.hypot(v.x - x, v.y - y) <= self.cfg.misma_veta for x, y, h in lista)

    def _vetar(self, v: Veta) -> None:
        """No se elige por `descarte_sin_roca`, ni ella ni otra que aparezca en el mismo lugar (al volver a verla cambia el id)."""
        ahora = self.reloj()
        self._vetadas = [t for t in self._vetadas if t[2] > ahora] + [(v.x, v.y, ahora + self.cfg.descarte_sin_roca)]
        if self.recorrido:
            self.recorrido.descartar(self.canal, v.x, v.y, ahora)

    def _en_confirmar_inicio(self, f) -> None:
        lleva, medida = self.reloj() - self._desde, self._medir_inicio(f)
        if medida == GOLPEA:
            self._anotar_medida(medida)
            self._pasitos, self._aro_antes, self._cambio_costado = 0, None, False
            self._entrar(MINAR, medida)
            return
        if medida == TRABADO:
            self._anotar_medida(medida)
            self._cerrar_intento(False, medida)
            self._trabado, self._insistir = True, self.reloj() + self.cfg.insistir
            self._entrar(REUBICAR, medida)
            return
        if lleva < (self.cfg.confirmar_acercandose if medida == SE_ACERCA else self.cfg.confirmar):
            return
        self._anotar_medida(medida)
        if medida == SIN_GOLPE:
            self.caso("sin_golpe", f, veta=self.veta.id if self.veta else "")
        if medida == SE_ACERCA:
            self._cerrar_intento(False, medida)
            self._entrar(REUBICAR, medida)
        elif medida is None:                               # no se puede medir: lo dirá el chat, con el tope de MINAR
            self._entrar(MINAR, "sin_medir")
        elif medida == SIN_GOLPE and self._clics_sin_golpe == 0:
            self._clics_sin_golpe = 1                      # un clic más antes de moverse
            self._entrar(PICAR, medida)
        else:
            self._clics_sin_golpe = 0
            self._cerrar_intento(False, medida or "sin_medir")
            self._entrar(REUBICAR, medida)

    def _en_reubicar(self, f) -> None:
        if self.reloj() - self._releer < self.cfg.releer_sin_lugar:
            return
        if self._trabado:
            self._trabado = False
            if self._hacerse_a_un_lado(f):
                if self._sin_picar_desde is not None:
                    self._sin_picar_desde = self.reloj()   # está buscando por dónde entrar: tiene su propio tope
                self._insistir = None
                self._entrar(PICAR, TRABADO)
                return
        if self._ir_a_otro_lugar(f) is False and (self._insistir is None or self.reloj() < self._insistir):
            self._releer = self.reloj()
        else:                                              # 29/12 21:26 y 21:27: 50 s y más mirando sin picar, con 8 alrededor
            self._insistir = None
            self._entrar(PICAR)

    def _en_minar(self, f) -> None:
        if self._golpe() is None or not self._sin_alcance(f):
            self._trabado_desde = None
        elif self._trabado_desde is None:
            self._trabado_desde = self.reloj()
        elif self.reloj() - self._trabado_desde >= 2.0:    # no está picando: corre en el lugar
            self._anotar_medida(TRABADO)
            self._cerrar_intento(False, TRABADO)
            self._trabado, self._trabado_desde = True, None
            self._insistir = self.reloj() + self.cfg.insistir
            self._entrar(REUBICAR, TRABADO)
            return
        if self._la_otra_la_termino():
            self._anotar("sin_resultado", resultado="la_otra_la_termino")
            self._cerrar_intento(False, "sin_resultado")
            self._entrar(PICAR, "la_otra_la_termino")      # si la roca ya no está, la deja a la primera
            return
        lleva = self.reloj() - self._sin_resultado_desde
        pasado = max(lleva - self.cfg.sin_resultado, self.reloj() - self._desde - self.cfg.intento_largo)
        if pasado < 0:
            return
        medida = self._medir_inicio(f)
        if medida is None and pasado < self.cfg.confirmar:
            return                                         # medir si está picando lleva un par de segundos
        causa = self._por_que_no_avanza(medida)
        d = self.distancia(self.veta)
        self.caso(f"sin_resultado_{causa}", f, veta=self.veta.id if self.veta else "", medida=medida, se_lo_vio_picar=self._golpeo,
                  cortes=self._cortes, distancia=None if d is None else round(d),
                  antes=[a for a in self._ultimas_acciones(lleva) if not a.endswith(f"tecla {self.cfg.tecla_z}")])
        self._anotar("sin_resultado", resultado=causa)
        self._cerrar_intento(False, "sin_resultado")
        self._hubo_resultado()
        if causa == SIN_CAUSA and not (self.veta and self._firme(self.veta)):
            self._dejar("sin_resultado", descartar=True)
        elif causa == QUEDO_LEJOS and self.veta and not self.al_lado:      # al lado: el clic en la roca ya lo acerca
            self._mejor_distancia, self._mejoro = float("inf"), self.reloj()
            self._entrar(IR, causa)
            self._sin_picar_desde = None                   # vuelve a contar cuando llegue
        elif causa == SIN_CAUSA and medida == GOLPEA and self._no_es_el():
            self._entrar(REUBICAR, causa)
        else:
            self._entrar(PICAR, causa)

    def _no_es_el(self) -> bool:
        """Se ve picar pero nunca hay respuesta: con gente amontonada son los golpes de los vecinos. En diciembre, quedarse en el mismo lugar sin
        haber tenido ninguna respuesta en esa veta volvió a fallar 23 veces de 24; habiendo tenido, 5 de 24. Un pasito, y si no, otro lugar."""
        self._mudos += 1
        if self.al_lado or (self._respondio and self._mudos < 2):
            return False
        self._trabado, self._insistir = self._mudos % 2 == 1, self.reloj()
        return True

    def _la_otra_la_termino(self) -> bool:
        """¿La otra cuenta la dio por terminada después de mi último resultado? El 29/12 el «Nada para extraer» le salió a una sola y la otra siguió
        un minuto esperando."""
        ahora = self.reloj()
        if self.veta is None or ahora - self._desde < 8.0 or ahora < self._mirar_otra:
            return False
        self._mirar_otra = ahora + 2.0
        hace = self.la_dejo(self.veta)
        return hace is not None and hace < ahora - self._sin_resultado_desde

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
        self._leida_ahora = pos is not None or self._quieto
        return self._pos_leida[1] if self._quieto or ahora - self._pos_leida[0] <= self.cfg.vale_posicion else None

    def _leer_vetas(self, f) -> Optional[List[Tuple[int, int, str]]]:
        """Puntos verdes del minimapa en coordenadas del mapa, o None si en este cuadro no se sabe dónde está parado. El tipo va
        vacío: lo pone el cartel (`_leer_nombres`). Las vetas conocidas que la flecha o su cartel están tapando cuentan como vistas."""
        if self.caminante is None or not self._leida_ahora or self.posicion is None or not isinstance(f, np.ndarray):
            return None
        vistas = [a_mundo(self.posicion, p) for p in puntos_verdes(f) if math.hypot(p[0] - CENTRO[0], p[1] - CENTRO[1]) <= self.cfg.borde]
        con_cartel = posicion.leer_posicion(f) is not None
        tapadas = [(v.x, v.y) for v in self.vetas if not v.agotada and self._tapada(v, con_cartel)
                   and all(math.hypot(v.x - x, v.y - y) > self.cfg.misma_veta for x, y in vistas)]
        return [(x, y, "") for x, y in vistas + tapadas]

    def _tapada(self, v: Veta, con_cartel: bool) -> bool:
        dx, dy = ((a - b) / UNIDADES_POR_PX for a, b in zip((v.x, v.y), self.posicion))
        x0, y0, ancho, alto = posicion.ROI
        x, y = CENTRO[0] + dx, CENTRO[1] + dy
        return math.hypot(dx, dy) <= 6 or (con_cartel and x0 - 2 <= x <= x0 + ancho + 2 and y0 - 2 <= y <= y0 + alto + 2)

    def _leer_cartel(self, f, punto: Tuple[int, int]) -> Optional[dict]:
        """El cartel «Veta de …(x, y)» que sale con el mouse sobre `punto`, en el minimapa."""
        return cartel.leer_cartel(f[0:160, 400:800], (punto[0] - 400, punto[1]))

    def _contar_gente(self, f) -> Optional[int]:
        """Personajes pegados a la veta actual, de la última vez que se miró (`_alrededor`)."""
        return self._vecinos

    def _le_pegan(self, f) -> bool:
        """¿Un mob o alguien le está pegando? Por la vida que baja (`core/ataque.py`, desde el cableado)."""
        return bool(self.pegan())

    def _caminar(self, f) -> bool:
        """Camina hasta quedar al lado de la veta. True cuando llegó. Bloquea, pero sigue mirando (`_leer_andando`)."""
        cam, v, cfg = self.caminante, self.veta, self.cfg
        if cam is None:
            return False
        if self.posicion is None:                          # el mouse no está en la flecha
            self._mouse_a_casa()
            return False
        if self.distancia(v) <= cfg.parada + cfg.llegada:
            return True
        destino = cam.parada(self.posicion, (v.x, v.y), cfg.parada, self._lado)
        resultado = self._viajar(destino, cfg.llegada) if destino else "ruta_prohibida"
        if resultado == "ruta_prohibida":
            self._mejoro = float("-inf")                   # no hay por dónde: no se esperan los 20 s
            if v.lagrima:
                self.dormir(cfg.releer_sin_lugar)
        return resultado == "llego"

    def _caminar_al_medio(self, f) -> bool:
        """Camina al punto medio. True cuando llegó. Se corta si en el camino aparece una veta que sirve."""
        if self.caminante is None:
            return False
        resultado = self._viajar(self.cfg.punto_base, self.cfg.tolerancia_base)
        if resultado == "ruta_prohibida":
            self._mejoro = float("-inf")
        return resultado == "llego"

    def _alrededor(self, f) -> Optional[Tuple[np.ndarray, List[lugar.Lugar]]]:
        """Busca la roca, mira un segundo sin moverse y dice qué lugares están ocupados. None: no vio la roca o seguía caminando."""
        if not isinstance(f, np.ndarray) or self._buscar_roca(f) is None or self._roca is None:
            return None
        self._mouse_a_casa()                               # sin el cartel de la roca, que aparece y desaparece
        self.dormir(self.cfg.espera_cartel)
        cuadros = []
        for _ in range(self.cfg.cuadros_lugar):
            cuadros.append(self.ver())
            self.dormir(self.cfg.cada)
        mapa = lugar.movimiento(cuadros)
        if mapa is None:
            return None
        puntos, ahora = lugar.anillo(mapa, self._roca), self.reloj()
        for l in puntos:
            if l.ocupado:
                self._ocupados[l.k] = ahora + self.cfg.recordar_ocupado
            elif not l.mio and self._ocupados.get(l.k, 0.0) > ahora:
                l.ocupado = True
        self._vecinos = self.gente = lugar.vecinos(puntos)
        self._hay_hueco = lugar.elegir(puntos, lugar.mi_k(self._roca)) is not None
        self._anillo = (ahora, lugar.mi_k(self._roca), [l.fraccion for l in puntos])
        return mapa, puntos

    def _hay_lugar(self, f) -> Optional[bool]:
        """¿Está libre el lugar al que llega haciendo clic en la roca? None = no se pudo mirar: se prueba igual."""
        visto = self._alrededor(f)
        if visto is None:
            return None
        k = lugar.mi_k(self._roca)
        libre = visto[1][k].mio or not visto[1][k].ocupado
        if libre and self.modelo_lugar is not None:
            otro = self.modelo_lugar.conviene_moverse(visto[1], k, {l.k for l in visto[1] if not l.ocupado})
            if otro is not None:
                self._anotar("ia_lugar", resultado=f"{k}->{otro}")
                libre = False                              # REUBICAR va al que elija el modelo
        self._anotar("lugar", resultado="libre" if libre else "ocupado",
                     mensaje=f"vecinos={self._vecinos} mio={k} ocupados={','.join(str(l.k) for l in visto[1] if l.ocupado) or '-'}")
        return libre

    def _buscar_roca(self, f) -> Optional[Tuple[int, int]]:
        """Dónde hacer clic en la roca, confirmado: con el mouse encima tiene que salir «Veta de …». Sin cartel no hay clic,
        porque otro bulto oscuro puede ser un mob y el clic lo ataca. Prueba primero donde estaba la última vez."""
        if self._roca and self._roca_vista and any(math.hypot(x - self._roca[0], y - self._roca[1]) <= 20
                                                   for x, y in vetas.aros(f, radio=self.cfg.radio_roca)):
            return self._roca                              # ya se confirmó, no se movió y sigue elegida: el cartel puede estar tapado por el mineral
        puntos = [self._roca] if self._roca else []
        candidatas = vetas.candidatas_roca(f, radio=self.cfg.radio_roca)
        d = None if self.al_lado else self.distancia(self.veta)
        if d is not None:                                  # un mob puede estar más cerca: primero el bulto que cae a la distancia de la veta
            previsto = d * self.cfg.px_por_unidad
            candidatas.sort(key=lambda c: abs(math.hypot(c[0] - vista.YO[0], c[1] - vista.YO[1]) - previsto))
        puntos += [c for c in candidatas if not self._roca or math.hypot(c[0] - self._roca[0], c[1] - self._roca[1]) > 15]
        # el detector entrenado (si hay `vetas/rocas.onnx`) va primero: el cartel confirma igual, un error cuesta una pasada del mouse
        ia = [(x, y) for x, y, _p in detector_rocas.detectar(f) if math.hypot(x - vista.YO[0], y - vista.YO[1]) <= self.cfg.radio_roca]
        if d is not None and ia:
            ia.sort(key=lambda c: abs(math.hypot(c[0] - vista.YO[0], c[1] - vista.YO[1]) - d * self.cfg.px_por_unidad))
        k = 1 if self._roca else 0                         # la última roca confirmada sigue primero
        puntos = puntos[:k] + ia[:2] + [c for c in puntos[k:] if all(math.hypot(c[0] - x, c[1] - y) > 15 for x, y in ia[:2])]
        # un mob encima: el cartel que sale es el suyo, y el bulto es de los dos. Se prueba alrededor, donde asome la roca
        aro = vetas.aros(f, radio=self.cfg.radio_roca)[:1]
        cerca = [(x + dx, y + dy) for x, y in aro or puntos[:1] for dx, dy in ((0, 0), (-14, -10), (14, -10), (-14, 10), (14, 10))]
        puntos = puntos[:1] + cerca + puntos[1:] if aro else puntos + cerca
        vistos = len(puntos)
        if d is not None and not self.al_lado:
            puntos += self._donde_tiene_que_estar(d, puntos)
        for i, p in enumerate(puntos):
            if self.parado():
                return None
            self.seguir(*p)
            self.dormir(self.cfg.espera_cartel)
            nombre = vetas.leer_nombre(self.ver(), p)
            if nombre and nombre.startswith("Veta"):
                self._roca, self._roca_vista = p, True
                if i >= vistos:
                    self._anotar("roca_prevista", mensaje=f"n={i - vistos} px={p[0]},{p[1]} d={d:.0f}")
                try:
                    self.muestra_roca(f, p, nombre)
                except Exception:                          # una muestra que no se pudo guardar no frena nada
                    pass
                if self.veta and self.veta.tipo != nombre:
                    self.veta.tipo = nombre
                    self._anotar("veta_identificada")
                return p
        self._roca, self._roca_vista = None, False
        self._mouse_a_casa()
        if aro and self.veta is not None and self.veta.piques and math.hypot(aro[0][0] - vista.YO[0], aro[0][1] - vista.YO[1]) <= self.cfg.alcance_px:
            return aro[0]                                  # la estaba picando y sigue elegida: el personaje tapa el cartel (28/12 11:53)
        return None

    def _donde_tiene_que_estar(self, d: float, ya: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """Un árbol tapa la roca, o está pegada al personaje (28/12: las dos cuentas paradas al lado). Se sabe a qué distancia está y, por
        cómo se llegó caminando, para qué lado: se pasa el mouse por ahí y por el resto del círculo, la mitad de los puntos por vez."""
        if d > self.cfg.ve_roca:
            return []
        u = self.cfg.px_por_unidad
        circulo = [(r, 8) for r in (28.0, 52.0)] if d <= 2 else [(d * u, min(20, max(8, round(2 * math.pi * d * u / 38))))]
        angulo = -math.pi / 2                              # hacia arriba de la pantalla
        if self._arriba is not None and self.posicion is not None:
            dx, dy = self.veta.x - self.posicion[0], self.veta.y - self.posicion[1]
            c, s = math.cos(self._arriba), math.sin(self._arriba)
            angulo = math.atan2(-(dx * c + dy * s), -dx * s + dy * c)
        puntos = []
        for r, n in circulo:
            for k in range(n):
                giro = (k + 1) // 2 * (1 if k % 2 else -1) * 2 * math.pi / n      # del lado previsto hacia los costados
                puntos.append((abs(giro), (round(vista.YO[0] + r * math.cos(angulo + giro)), round(vista.YO[1] + r * math.sin(angulo + giro)))))
        puntos = [p for _, p in sorted(puntos, key=lambda t: t[0])
                  if 20 <= p[0] <= 620 and 150 <= p[1] <= 520 and all(math.hypot(p[0] - x, p[1] - y) > 15 for x, y in ya)]
        self._media = not self._media
        return puntos[:4] + puntos[4 + self._media::2]     # los del lado previsto, siempre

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
        """GOLPEA, SE_ACERCA, SIN_GOLPE, LEJOS o TRABADO; None = no se sabe (7.1). Primero si camina, porque caminar también mueve la
        caja del personaje y pasaría por golpe."""
        d, golpe = self.distancia(self.veta), self._golpe()
        if self._se_movio > self._ultimo_clic and (golpe is None or self.reloj() - self._se_movio < self.cfg.quieto):
            return SE_ACERCA
        if golpe is None:
            return None
        if d is not None and d > self.cfg.lejos_de_veta:
            return LEJOS
        if self._sin_alcance(f):                           # quieto y sin llegar: las piernas también se mueven y pasarían por golpe
            return TRABADO
        return GOLPEA if golpe >= self.cfg.golpe_min else SIN_GOLPE

    def _sin_alcance(self, f) -> bool:
        """El aro de la veta elegida está más lejos de lo que llega el pico. Sin aro a la vista no se sabe: False."""
        aro = vetas.aros(f, radio=self.cfg.radio_roca)[:1] if isinstance(f, np.ndarray) else []
        return bool(aro) and math.hypot(aro[0][0] - vista.YO[0], aro[0][1] - vista.YO[1]) > self.cfg.alcance_px

    def _no_se_movio(self, aro) -> bool:
        """El paso anterior no movió al personaje: la roca sigue en el mismo lugar de la pantalla (15/12 07:55: tres pasos a la izquierda
        sin moverse, con un jugador y un bicho tapando ese lado; al cuarto, a la derecha, entró)."""
        return bool(aro) and self._aro_antes is not None and math.hypot(aro[0][0] - self._aro_antes[0], aro[0][1] - self._aro_antes[1]) < 6

    def _hacerse_a_un_lado(self, f) -> bool:
        """Trabado contra alguien: un paso corto para un costado y PICAR hace clic en la roca otra vez. Empieza para el lado donde hay
        hueco; si en `pasitos` no entra, prueba el otro. False: no hay hueco o se agotaron los pasos."""
        aro = vetas.aros(f, radio=self.cfg.radio_roca)[:1]
        if aro:
            self._roca, self._roca_vista = aro[0], True    # el último clic fue en la roca, confirmada con el cartel
        if self._roca is None or self._pasitos >= self.cfg.max_pasitos:
            return False
        if self._pasitos == 0:
            visto = self._alrededor(f)
            if self._roca is None:                         # 29/12 21:37: al mirar dejó de verla, y el paso cortaba toda la minería
                return False
            if visto is not None:
                desde = lugar.mi_k(self._roca)
                k = lugar.elegir(visto[1], desde, {desde}, self.modelo_lugar)
                if k is None:
                    return False
                self._costado = 1 if (k - desde) % lugar.PUNTOS <= lugar.PUNTOS // 2 else -1
        elif not self._cambio_costado and (self._pasitos >= self.cfg.pasitos or self._no_se_movio(aro)):
            self._costado, self._cambio_costado = -self._costado, True
        self._aro_antes = aro[0] if aro else None
        d = math.hypot(self._roca[0] - vista.YO[0], self._roca[1] - vista.YO[1])
        x, y = lugar.al_costado(self._roca, self._costado, min(max(d, 78), 95) + 12 * (self._pasitos % 2))
        self._pasitos += 1
        self._anotar("pasito", resultado="derecha" if x > vista.YO[0] else "izquierda", mensaje=f"n={self._pasitos} roca_a={d:.0f}px")
        self.clic(x, y)
        self.dormir(self.cfg.tras_pasito)
        self._roca_vista = False
        self._roca = (self._roca[0] - (x - vista.YO[0]), self._roca[1] - (y - vista.YO[1]))
        if self.caminante is not None:
            self.caminante.olvidar_rumbo()
        return True

    def _abrir_intento(self, roca: Tuple[int, int]) -> None:
        """Un clic en la roca desde un punto del anillo: si pica o no se sabe después (`_cerrar_intento`). Es lo que aprende la IA. Un
        segundo clic desde el mismo lugar sigue siendo el mismo intento."""
        if self._intento is not None or self._anillo is None or self.reloj() - self._anillo[0] > 15.0:
            return
        self._intento = (lugar.mi_k(roca), self._anillo[1], self._anillo[2])

    def _cerrar_intento(self, pico: bool, motivo: str) -> None:
        if self._intento is None:
            return
        k, desde, fr = self._intento
        self._intento = None
        self._anotar("intento_lugar", mensaje=ia_lugar.texto(k, desde, fr), resultado=f"{'pica' if pico else 'no'}:{motivo}")

    def _anotar_medida(self, medida: Optional[str]) -> None:
        """Cada decisión con lo que se midió, para ajustar los umbrales."""
        golpe, fondo = self._golpe(), max((x for _t, _c, x in self._muestras), default=None)
        self._anotar("confirmar", resultado=medida or "sin_medir", mensaje=" ".join(
            f"{n}={'?' if v is None else format(v, '.3f')}" for n, v in (("golpe", golpe), ("fondo_max", fondo), ("tras_clic", self.reloj() - self._ultimo_clic))))

    def _ir_a_otro_lugar(self, f) -> Optional[bool]:
        """Camina con clics en el piso hasta el punto libre más cercano que no se probó. False = no hay ninguno; None = no se pudo mirar."""
        if self.al_lado:
            return None
        visto = self._alrededor(f)
        if visto is None:
            return None
        (mapa, puntos), ahora, desde = visto, self.reloj(), lugar.mi_k(self._roca)
        self._probados = {k: t for k, t in self._probados.items() if t > ahora}
        self._probados[desde] = ahora + self.cfg.olvidar_lugar         # de acá viene: no sirvió
        fuera, ruta, k = set(self._probados), None, None
        while ruta is None:
            k = lugar.elegir(puntos, desde, fuera, self.modelo_lugar)
            if k is None:
                self._anotar("reubica", resultado="sin_lugar", mensaje=f"vecinos={self._vecinos}")
                self._probados.clear()                     # la próxima se miran todos de nuevo
                return False
            ruta = lugar.camino(mapa, self._roca, desde, k)
            fuera.add(k)
        self._probados[k] = ahora + self.cfg.olvidar_lugar
        self._anotar("reubica", resultado=f"{desde}->{k}", mensaje=f"vecinos={self._vecinos} clics={len(ruta)}")
        previo = (0, 0)
        dx = dy = 0                                        # la cámara lo sigue: cada clic corre lo que falta
        for i, (x, y) in enumerate(ruta):
            if self.parado() or self.interrupcion():
                return None
            self.clic(x - dx, y - dy)
            dx, dy = x - vista.YO[0], y - vista.YO[1]
            tramo = math.hypot(dx - previo[0], dy - previo[1]) / PX_POR_S
            previo = (dx, dy)
            self.dormir(self.cfg.tras_moverse if i == len(ruta) - 1 else max(self.cfg.paso_rodeo, tramo))
        self._roca_vista = False
        self._roca = (self._roca[0] - dx, self._roca[1] - dy)          # PICAR la confirma con el cartel
        if self.caminante is not None:
            self.caminante.olvidar_rumbo()
        return True
