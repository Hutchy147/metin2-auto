"""Máquina de estados de la minería (modo 7). Pura, como `core/pescador.py`: pantalla, mouse, teclado y reloj se inyectan.

    BUSCAR -> IR -> EVALUAR -> PICAR -> CONFIRMAR_INICIO -> MINAR
                       \\-> REUBICAR -> PICAR

Diseño: docs/mineria-logica.md, secciones 2, 3, 7.2 y 8. **Esto es el esqueleto (paso 3):** están los estados, las
transiciones, los topes, la regla de veta y los logs. Los sentidos y los movimientos (al final de la clase) todavía no
miran ni tocan nada: devuelven «no sé» y los completan los pasos 4 a 8.

En cada paso, en este orden: se lee el chat (nunca se pierde una línea), se revisan las interrupciones y la regla de
veta, y recién ahí actúa el estado.
"""
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from core import chat
from core.radar import _plano, valor_de

BUSCAR, IR, EVALUAR, PICAR = "buscar", "ir", "evaluar", "picar"
CONFIRMAR_INICIO, REUBICAR, MINAR = "confirmar_inicio", "reubicar", "minar"
PICANDO = (PICAR, CONFIRMAR_INICIO, MINAR)       # estados donde un mensaje del chat habla de esta veta

# lo que puede decir `_medir_inicio` (7.1)
GOLPEA, SE_ACERCA, SIN_GOLPE, LEJOS = "golpea", "se_acerca", "sin_golpe", "lejos"


@dataclass
class Config:
    cada: float = 0.1                  # s entre pasos
    # 4. minimapa
    misma_veta: float = 14.0           # unidades: dos lecturas más cerca que esto son la misma veta
    alcance: float = 90.0              # unidades: más cerca que esto el punto tiene que verse en el minimapa (el radio es 104)
    veta_ausente: float = 3.0          # s sin ver el punto, estando a la vista, para darla por desaparecida
    # 5. camino
    inalcanzable: float = 20.0         # s sin mejorar la mejor distancia lograda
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
    confirmar: float = 2.0
    confirmar_acercandose: float = 6.0
    # 7.2 chat
    antirrebote: float = 5.0           # s después de un fin de intento en los que otra línea de puntos no cuenta
    min_minado: float = 4.0            # s después del clic en los que un fin de intento es del intento anterior
    sin_resultado: float = 60.0        # s minando sin que termine el intento: foto y otro pique
    max_sin_resultado: int = 3         # veces seguidas de lo anterior antes de descartar una común
    contexto: float = 3.0              # s de clics y teclas que se guardan con «Minería finalizada»
    # 7.3 recolección (la usa el paso 4)
    z_cada: float = 1.5
    max_z: int = 6
    max_z_tras_clic: int = 3


@dataclass
class Veta:
    """Una veta del minimapa, desde que se la ve hasta que desaparece."""
    id: str
    x: int
    y: int
    tipo: str
    aparecio: float                    # reloj de la primera y de la última vez que se la vio
    visto: float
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
                 ciclo_veta: Callable[..., None] = _nada, lector=None) -> None:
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
        self.gente: Optional[int] = None           # personajes alrededor de la veta actual; None = no se sabe
        self.vetas: List[Veta] = []                # las que siguen existiendo, hasta donde se sabe
        self.veta: Optional[Veta] = None           # la que se está trabajando
        self._ultima: Optional[Veta] = None        # a la que van las líneas que llegan después de dejarla
        self._descartadas: Dict[str, float] = {}   # id -> hasta cuándo
        self._corte: Optional[str] = None
        self._acciones: deque = deque(maxlen=50)   # (reloj, qué) de cada clic y tecla
        self._ultimo_clic = self._ultimo_fin = float("-inf")
        self.z_pendientes = 0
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

    # -- logs ---------------------------------------------------------------------
    def distancia(self, v: Optional[Veta]) -> Optional[float]:
        if v is None or self.posicion is None:
            return None
        return math.hypot(v.x - self.posicion[0], v.y - self.posicion[1])

    def _anotar(self, nombre: str, *, mensaje: str = "", resultado: str = "", veta: Optional[Veta] = None) -> None:
        v = veta or self.veta
        d = self.distancia(v)
        self.evento(nombre, id_veta=v.id if v else "", tipo_veta=v.tipo if v else "", estado=self.estado, mensaje=mensaje,
                    posicion=self.posicion, distancia=None if d is None else round(d), personajes=self.gente,
                    resultado=resultado)

    def _avisar(self, motivo: str) -> None:
        # TODO (Mateo no lo decidió): el diseño dice «por Telegram». Hoy sale como evento, y el cableado elige el medio.
        self._anotar("aviso", resultado=motivo)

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
            if self.veta:
                self.veta.piques += 1
        self._anotar("estado", resultado=motivo)

    def _nueva_veta(self, v: Optional[Veta]) -> None:
        self.veta = v
        self._sin_picar_desde: Optional[float] = None      # None: todavía no llegó, o está picando
        self._ultimo_aviso = float("-inf")
        self._mejor_distancia, self._mejoro = float("inf"), self.reloj()
        self._clics_sin_golpe = self._sin_resultado = 0
        self._releer = float("-inf")

    def _dejar(self, motivo: str, descartar: bool = False) -> None:
        """Termina con la veta actual y vuelve a BUSCAR. Una Lágrima no se descarta nunca."""
        v = self.veta
        if v is not None:
            # TODO paso 4: antes de irse, terminar los Z pendientes (7.3).
            if self.z_pendientes:
                self.caso("recoleccion_sin_confirmar", self.frame, veta=v.id, pendientes=self.z_pendientes)
            self._anotar("deja_veta", resultado=motivo)
            if descartar and not v.lagrima:
                self._descartadas[v.id] = self.reloj() + self.cfg.descarte
            self._ultima = v
        self.z_pendientes = 0
        self._nueva_veta(None)
        self._entrar(BUSCAR, motivo)

    # -- un paso ------------------------------------------------------------------
    def paso(self) -> None:
        self.frame = f = self.ver()
        lineas = self.lector.leer(f)
        self.posicion = self._leer_posicion(f)
        self._seguir_vetas(self._leer_vetas(f))
        self.gente = self._contar_gente(f)
        for linea in lineas:                               # de arriba hacia abajo: pueden entrar varias juntas
            self._mensaje(linea.clase)
        if self._interrumpido(f) or self._regla_de_veta():
            return
        getattr(self, f"_en_{self.estado}")(f)

    def correr(self) -> None:
        try:
            while not self.parado():
                self.paso()
                self.dormir(self.cfg.cada)
        finally:
            self.cerrar()

    def cerrar(self) -> None:
        """Escribe las vetas que seguían a la vista."""
        for v in self.vetas:
            self._cerrar_veta(v, "fin_de_corrida")
        self.vetas = []

    # -- interrupciones y regla de veta ---------------------------------------------
    def _interrumpido(self, f) -> bool:
        corte = self.interrupcion() or ("le_pegan" if self._le_pegan(f) else None)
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
        if clase == chat.SATISFACTORIA:
            self.z_pendientes += 1                         # los Z los aprieta el paso 4
            if v:
                v.exitos += 1
        elif clase == chat.FALLO and v:
            v.fallas += 1
        elif clase == chat.RECIBIDO:                       # nunca toca el picado
            self.z_pendientes = max(0, self.z_pendientes - 1)
            if v:
                v.recolecciones += 1
        elif clase == chat.NO_ES_TUYO:                     # ese objeto no es nuestro: no insistir
            self.z_pendientes = max(0, self.z_pendientes - 1)
        elif clase == chat.PUNTOS:
            if ahora - self._ultimo_clic < self.cfg.min_minado:
                resultado = "del_intento_anterior"
            elif ahora - self._ultimo_fin < self.cfg.antirrebote:
                resultado = "rebote"
            else:
                resultado = "fin_de_intento"
                self._ultimo_fin = ahora
        self._anotar("chat", mensaje=clase, resultado=resultado, veta=v)
        if self.estado not in PICANDO:
            return
        if resultado == "fin_de_intento":
            self._sin_resultado = 0
            self._entrar(PICAR, resultado)
        elif clase == chat.FINALIZADA:
            self.caso("mineria_finalizada", self.frame, veta=v.id if v else "", estado=self.estado,
                      antes=[f"-{ahora - t:.1f}s {que}" for t, que in self._acciones if ahora - t <= self.cfg.contexto])
            self._entrar(PICAR, clase)
        elif clase == chat.NADA:
            self._dejar(clase, descartar=True)

    # -- vetas a la vista (vetas.csv) -------------------------------------------------
    def _seguir_vetas(self, leidas: Optional[List[Tuple[int, int, str]]]) -> None:
        """`leidas`: (x, y, tipo) de cada punto del minimapa, o None si no se pudo leer (y entonces no cambia nada)."""
        if leidas is None:
            return
        ahora, a_la_vista = self.reloj(), []
        for x, y, tipo in leidas:
            v = min(self.vetas, key=lambda o: math.hypot(o.x - x, o.y - y), default=None)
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
        self.ciclo_veta(id_veta=v.id, tipo_veta=v.tipo, aparecio_hace=ahora - v.aparecio, visto_hace=ahora - v.visto,
                        fin=fin, entera=v.vio_nacer and fin == "desaparecio", piques=v.piques, exitos=v.exitos,
                        fallas=v.fallas, recolecciones=v.recolecciones)

    def _elegir(self) -> Optional[Veta]:
        """Lágrima primero; entre las demás, la más cercana. No elige las descartadas ni las que no valen nada."""
        ahora = self.reloj()
        sirven = [v for v in self.vetas if v.ausente_desde is None and valor_de(v.tipo) > 0
                  and self._descartadas.get(v.id, 0.0) <= ahora]
        # TODO paso 6: la distancia tiene que ser por camino, no en línea recta.
        return min(sirven, key=lambda v: (not v.lagrima, self.distancia(v) or 0.0), default=None)

    # -- estados ----------------------------------------------------------------------
    def _en_buscar(self, f) -> None:
        v = self._elegir()
        if v is not None:
            self._nueva_veta(v)
            self._entrar(IR, "elegida")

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
            self._entrar(CONFIRMAR_INICIO, "clic")
        elif self.reloj() - self._desde >= self.cfg.sin_roca:
            self._entrar(REUBICAR, "sin_roca")

    def _en_confirmar_inicio(self, f) -> None:
        lleva, medida = self.reloj() - self._desde, self._medir_inicio(f)
        if medida == GOLPEA:
            self._entrar(MINAR, medida)
        elif medida == SE_ACERCA:
            if lleva >= self.cfg.confirmar_acercandose:
                self._entrar(REUBICAR, medida)
        elif lleva < self.cfg.confirmar:
            return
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
        if self.reloj() - self._desde < self.cfg.sin_resultado:
            return
        self._sin_resultado += 1
        self.caso("sin_resultado", f, veta=self.veta.id if self.veta else "", veces=self._sin_resultado)
        if self._sin_resultado >= self.cfg.max_sin_resultado and not (self.veta and self.veta.lagrima):
            self._dejar("sin_resultado", descartar=True)
        else:
            self._entrar(PICAR, "sin_resultado")

    # -- sentidos y movimientos: los completan los pasos 4 a 8 ---------------------------
    def _leer_posicion(self, f) -> Optional[Tuple[int, int]]:
        """x, y del personaje (paso 4)."""

    def _leer_vetas(self, f) -> Optional[List[Tuple[int, int, str]]]:
        """Puntos verdes del minimapa con su tipo, o None si no se pudo leer (paso 6)."""

    def _contar_gente(self, f) -> Optional[int]:
        """Personajes alrededor de la veta actual (paso 7)."""

    def _le_pegan(self, f) -> bool:
        """¿Un mob o alguien le está pegando?"""
        return False

    def _caminar(self, f) -> bool:
        """Avanza hacia la veta. True cuando llegó (paso 6)."""
        return False

    def _hay_lugar(self, f) -> Optional[bool]:
        """¿El lugar donde está parado sirve? None = sin detector (paso 7)."""

    def _buscar_roca(self, f) -> Optional[Tuple[int, int]]:
        """Dónde hacer clic en la roca (paso 4)."""

    def _medir_inicio(self, f) -> Optional[str]:
        """GOLPEA, SE_ACERCA, SIN_GOLPE o LEJOS; None = no se sabe (paso 5)."""

    def _ir_a_otro_lugar(self, f) -> Optional[bool]:
        """Prueba otro punto del anillo. False = no hay ninguno libre (paso 8)."""
