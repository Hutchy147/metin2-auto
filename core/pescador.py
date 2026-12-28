"""Máquina de estados de la pesca (modo 9). Pura: la pantalla, el mouse, el teclado y el reloj se inyectan.

Ronda: COLOCAR CEBO (tecla del acceso rápido, F1; o clic der. en el Gusano del inventario) -> LANZAR (ESPACIO) -> ESPERAR la ventana «Pesca» -> MINIJUEGO
(3 toques al pez, solo con el círculo rosado = pez adentro) -> RESULTADO -> otra ronda.
Ojo: «acierto» = se completó el minijuego (3 golpes); el pez puede igual no venir (la captura es una chance),
por eso `capturas`/`sin_pez` se cuentan aparte, solo si se pasa un detector `capturado` (hoy no hay plantilla del chat).
Lo que se sabe y lo que no (docs/pesca.md §4): el contador «n/3» sube con cada acierto y el 3 cierra la ventana (nunca se
vio el «3/3» en el video); si se acaba el tiempo se pierde el cebo. Por eso «acierto» = la ventana cerró con el
contador en 2 o más; sin ventana tras lanzar varias veces seguidas = sin cebo (o no hay agua adelante): frena.
"""
import random
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from core import mensajes_pesca, pesca

COLOCAR, LANZAR, ESPERAR, MINIJUEGO, RESULTADO = "colocar", "lanzar", "esperar", "minijuego", "resultado"


@dataclass
class Config:
    espera_ventana: float = 6.0       # s desde ESPACIO hasta que debe aparecer la ventana
    minijuego_max: float = 18.0       # s (el juego da 15)
    max_fallos: int = 6               # rondas perdidas seguidas antes de frenar
    max_sin_ventana: int = 3          # lanzamientos seguidos sin que aparezca la ventana: sin cebo / sin agua
    entre_toques: float = 0.30        # s mínimos entre dos toques (el contador tarda en actualizar)
    enfriar_tras_golpe: float = 1.35  # s sin tocar tras un «Hit»: el juego no deja volver a acertar antes (mínimo medido en los videos: 1,33 s)
    espera_cebo: float = 2.0          # s entre enganchar el cebo y ESPACIO (±15 %): más rápido y la ronda no sale
    pausa_ronda: float = 3.0          # s entre el cierre de la ventana y el próximo cebo (el pez y el chat tardan en asentarse)
    adelanto: float = 0.0             # s extra de adelanto sobre el pez (ya se compensa solo la latencia medida de captura y clic)
    jitter: int = 1                   # px de variación del toque
    tecla_lanzar: str = "space"
    atun_dorado: str = "abrir"        # qué hacer con la ventana del atún dorado: "abrir" (¡Cortarlo en dos!), "liberar" o "cebo"
    cebo_pez: bool = True             # si hay un pez pequeño en el inventario (abierto), se usa de cebo antes que la tecla (clic der. sobre él)
    tecla_cebo_alternas: Tuple[str, ...] = ()   # otras teclas con cebo (p. ej. ("f2",) con los peces pequeños pescados); se pasa a la siguiente si una no engancha
    tecla_cebo: str = "f1"            # tecla del acceso rápido donde Mateo deja el cebo; vacía = clic der. en `cebo` (inventario)


@dataclass
class Resultado:
    estado: str = ""
    rondas: int = 0
    aciertos: int = 0
    fallos: int = 0
    motivo_parada: Optional[str] = None
    terminado: bool = False                               # cortó por la hora programada
    historial: List[Tuple[int, str]] = field(default_factory=list)
    golpes: List[int] = field(default_factory=list)       # golpes («Hit») de cada ronda
    capturas: int = 0                                     # peces que de verdad llegaron al inventario (solo si hay detector)
    atunes: int = 0                                       # atunes dorados atendidos
    sin_pez: int = 0                                      # minijuegos completos donde el pez no vino


class Pescador:
    def __init__(self, *, ver: Callable[[], object], clic: Callable[[int, int], None],
                 clic_der: Callable[[int, int], None], tecla: Callable[[str], None],
                 cebo: Tuple[int, int], parado: Callable[[], bool], config: Optional[Config] = None,
                 dormir: Callable[[float], None] = time.sleep, reloj: Callable[[], float] = time.monotonic,
                 rng=random, aviso: Callable[[str], None] = lambda _m: None,
                 evento: Callable[..., None] = lambda *_a, **_k: None,
                 caso: Callable[..., None] = lambda *_a, **_k: None,
                 capturado: Optional[Callable[[object], Optional[bool]]] = None,
                 seguir: Optional[Callable[[int, int], None]] = None,
                 pulsar: Optional[Callable[[], None]] = None,
                 buscar_pez: Optional[Callable[[object], Optional[Tuple[int, int]]]] = None,
                 buscar_atun: Optional[Callable[[object, str], Optional[Tuple[int, int]]]] = None,
                 tecla_vacia: Optional[Callable[[object, str], Optional[bool]]] = None,
                 reponer: Optional[Callable[[str], bool]] = None,
                 limpiar: Optional[Callable[[], None]] = None, cada_limpieza: int = 70,
                 poco_lugar: Callable[[], bool] = lambda: False,
                 mensaje: Optional[Callable[[list], Optional[Tuple[str, str]]]] = None,
                 terminar: Callable[[], bool] = lambda: False) -> None:
        self.ver, self.clic, self.clic_der, self.tecla = ver, clic, clic_der, tecla
        self.cebo, self.parado, self.cfg = cebo, parado, config or Config()
        self.dormir, self.reloj, self.rng, self.aviso = dormir, reloj, rng, aviso
        self.evento, self.caso = evento, caso                  # diario: evento(nombre, **datos) y caso(motivo, frame)
        self.ultimo_frame = None
        self.seguir, self.pulsar = seguir, pulsar          # modo teledirigido: el cursor persigue al pez cada cuadro y el clic se da donde está
        self.capturado = capturado        # frame -> True (llegó el pez) / False (no vino) / None (no se sabe); sin él no se cuenta
        self.res = Resultado()
        self._sin_ventana = 0
        self._fallos_seguidos = 0
        self._i_cebo = 0                  # índice de la tecla de cebo en uso
        self.buscar_pez = buscar_pez      # frame -> (x, y) del pez pequeño en el inventario, o None
        self.buscar_atun = buscar_atun    # (frame, opción) -> (x, y) del botón de la ventana del atún dorado, o None
        self.tecla_vacia = tecla_vacia    # (frame, tecla) -> True si esa casilla del acceso rápido está vacía; None si no se sabe
        self.reponer = reponer            # tecla -> True si pasó gusanos del inventario a esa casilla vacía
        self.limpiar, self.cada_limpieza = limpiar, cada_limpieza     # matar y tirar los peces: tras la 1.ª ronda y después cada tantas
        self.poco_lugar, self._ult_limpieza = poco_lugar, -10**9     # inventario casi lleno: se limpia sin esperar las `cada_limpieza`
        self.mensaje = mensaje            # cuadros de tras lanzar -> (clase, texto) de lo que dijo el juego (core/mensajes_pesca.py)
        self._tras_lanzar: list = []
        self._llenos = 0                  # veces seguidas que el juego dijo que no hay lugar
        self.terminar = terminar          # True = hora de cortar la pesca (se mira entre rondas, nunca en pleno minijuego)
        self._con_pez = False             # esta ronda se usó un pez pequeño como cebo
        self._pez_descartado = False      # el clic derecho sobre el pez no enganchó: no se insiste

    # -- piezas --------------------------------------------------------------
    def _parar(self, motivo: str) -> None:
        self.res.motivo_parada = motivo
        self.aviso(motivo)

    def _atender_atun(self, frame=None) -> bool:
        """Si está la ventana del atún dorado, hace clic en la opción configurada. True si la atendió."""
        if self.buscar_atun is None:
            return False
        pos = self.buscar_atun(frame if frame is not None else self.ver(), self.cfg.atun_dorado)
        if pos is None:
            return False
        self.clic(*pos)
        self.res.atunes += 1
        self.evento("atun_dorado", opcion=self.cfg.atun_dorado, pos=pos)
        self.aviso(f"atún dorado: elegí «{self.cfg.atun_dorado}»")
        self.dormir(1.5)                                   # la ventana tarda en cerrarse y el premio en llegar
        return True

    def _esperar_ventana(self) -> bool:
        t0 = self.reloj()
        self._tras_lanzar, momentos = [], [0.8, 1.6, 3.0]  # lo que dice el juego se borra del chat antes de que venza la espera
        while self.reloj() - t0 < self.cfg.espera_ventana:
            if self.parado():
                return False
            f = self.ver()
            if momentos and self.reloj() - t0 >= momentos[0]:
                momentos.pop(0)
                self._tras_lanzar.append(f)
            if pesca.ventana_abierta(f):
                return True
            if self._atender_atun(f):                      # la ventana del atún tapa todo: se resuelve y se sigue esperando
                t0 = self.reloj()
            self.dormir(0.15)
        return False

    def _minijuego(self) -> Tuple[int, int]:
        """Juega hasta que la ventana cierra o vence el tiempo. Devuelve (último contador visto, golpes «Hit» vistos)."""
        cfg = self.cfg
        t0, ultimo_toque, ultimo = self.reloj(), -1e9, 0
        bloqueo_hasta = 0.0                                   # tras un «Hit» el juego no admite otro toque durante un rato
        golpes, hit_antes = 0, False                          # golpes = subidas del «Hit» amarillo (el 3.º cierra la ventana sin verse el 3/3)
        previo: Optional[Tuple[int, int, float]] = None      # (x, y, t) del pez en el cuadro anterior
        vx = vy = 0.0                                         # velocidad suavizada del pez (px/s)
        lat_clic = 0.03                                       # s que tarda el clic en llegar (se mide)
        sin_ventana = 0
        ult_diag, capturas_diag = -1e9, 0                     # diagnóstico: una línea cada 0,3 s y un cuadro por segundo (máx. 8)
        while self.reloj() - t0 < cfg.minijuego_max and not self.parado():
            antes = self.reloj()
            f = self.ver()
            self.ultimo_frame = f
            ahora = self.reloj()
            t_cuadro = (antes + ahora) / 2                    # el cuadro muestra el pez a mitad de la captura
            if not pesca.ventana_abierta(f):
                sin_ventana += 1
                if sin_ventana >= 3:                      # cerró (acierto o tiempo): 3 lecturas para no tomar un parpadeo
                    break
                self.dormir(0.05)
                continue
            sin_ventana = 0
            n = pesca.contador(f)
            if n is not None:
                ultimo = max(ultimo, n)
            h = pesca.hit(f)
            if h and not hit_antes:
                golpes += 1
                bloqueo_hasta = ahora + cfg.enfriar_tras_golpe
            hit_antes = h
            p = pesca.pez(f)
            dentro = pesca.circulo_blanco(f) is False
            if ahora - ult_diag >= 0.3:
                ult_diag = ahora
                self.evento("cuadro", t=round(ahora - t0, 2), pez=p, dentro=dentro, n=n, hit=h, golpes=golpes,
                            tele=self.seguir is not None, bloqueo=round(max(0.0, bloqueo_hasta - ahora), 2))
                if capturas_diag < 8 and (ahora - t0) >= capturas_diag:
                    self.caso(f"mini_{capturas_diag}", f, t=round(ahora - t0, 2), pez=p, dentro=dentro)
                    capturas_diag += 1
            if p is not None:
                if previo is not None and t_cuadro > previo[2]:
                    dt = t_cuadro - previo[2]
                    if dt < 0.5:                              # un hueco largo (pez perdido) no vale como velocidad
                        vx = 0.5 * vx + 0.5 * (p[0] - previo[0]) / dt
                        vy = 0.5 * vy + 0.5 * (p[1] - previo[1]) / dt
                    else:
                        vx = vy = 0.0
                previo = (p[0], p[1], t_cuadro)
                tele = self.seguir is not None and self.pulsar is not None
                # el cursor/clic cae un rato después del cuadro: se apunta a dónde va a estar el pez entonces
                hor = (self.reloj() - t_cuadro) + (0.015 if tele else lat_clic) + cfg.adelanto
                x = int(round(p[0] + vx * hor))
                y = int(round(p[1] + vy * hor))
                if tele:
                    self.seguir(x, y)                             # teledirigido: el cursor persigue al pez en cada cuadro…
                    if dentro and ahora - ultimo_toque >= cfg.entre_toques and ahora >= bloqueo_hasta:
                        self.pulsar()                              # …y el clic se da donde ya está parado
                        ultimo_toque = self.reloj()
                elif dentro and ahora - ultimo_toque >= cfg.entre_toques and ahora >= bloqueo_hasta:
                    c0 = self.reloj()
                    self.clic(x + self.rng.randint(-cfg.jitter, cfg.jitter), y + self.rng.randint(-cfg.jitter, cfg.jitter))
                    ultimo_toque = self.reloj()
                    lat_clic = 0.5 * lat_clic + 0.5 * (ultimo_toque - c0)
        return ultimo, golpes

    def _teclas_cebo(self) -> List[str]:
        return [k for k in (self.cfg.tecla_cebo, *self.cfg.tecla_cebo_alternas) if k]

    def _toca_limpiar(self) -> bool:
        if self.limpiar is None or self.cada_limpieza <= 0:
            return False
        if (self.res.rondas - 1) % self.cada_limpieza == 0:
            return True
        # casi lleno: como mucho cada 10 rondas, por si lo que ocupa lugar no son peces
        return self.res.rondas - self._ult_limpieza >= 10 and self.poco_lugar()

    def _reponer(self) -> None:
        """Si la casilla del cebo quedó vacía, pasa ahí gusanos del inventario (si hay)."""
        k = self.cfg.tecla_cebo
        if self.reponer is not None and self.tecla_vacia is not None and k and self.tecla_vacia(self.ver(), k) is True and self.reponer(k):
            self._sin_ventana, self._i_cebo = 0, 0

    def sin_carnada(self) -> bool:
        """Todas las teclas de cebo están vacías y tampoco quedan peces pequeños para usar de cebo."""
        teclas = self._teclas_cebo()
        if self.tecla_vacia is None or not teclas:
            return False
        f = self.ver()
        if not all(self.tecla_vacia(f, k) is True for k in teclas):
            return False
        return not (self.cfg.cebo_pez and self.buscar_pez is not None and not self._pez_descartado and self.buscar_pez(f))

    # -- una ronda ------------------------------------------------------------
    def ronda(self) -> str:
        """Una vuelta completa. Devuelve 'acierto', 'fallo', 'sin_ventana' o 'parado'."""
        self.res.estado = COLOCAR
        if self.parado():
            return "parado"
        self._atender_atun()                              # por si quedó abierta la ventana del atún de la ronda anterior
        self._con_pez = False
        pos_pez = None
        if self.cfg.cebo_pez and self.buscar_pez is not None and not self._pez_descartado:
            pos_pez = self.buscar_pez(self.ver())             # «atentos al inventario»: un pez pequeño en cualquier casilla
        teclas = self._teclas_cebo()
        if pos_pez is not None:
            self._con_pez = True
            self.evento("cebo_pez", pos=pos_pez)
            self.clic_der(*pos_pez)                           # clic derecho sobre el pececito: queda enganchado
        elif teclas:
            self.tecla(teclas[self._i_cebo % len(teclas)])   # el cebo está en un acceso rápido: una tecla lo engancha
        else:
            self.clic_der(*self.cebo)
        self.dormir(self.rng.uniform(0.85, 1.2) * self.cfg.espera_cebo)
        if self.parado():
            return "parado"
        self.res.estado = LANZAR
        self.tecla(self.cfg.tecla_lanzar)
        self.res.estado = ESPERAR
        if not self._esperar_ventana():
            if self.parado():
                return "parado"
            self._sin_ventana += 1
            n_teclas = len(self._teclas_cebo())
            if self._con_pez:                             # el pececito no enganchó (¿otro uso del clic derecho?): vuelve a las teclas
                self._pez_descartado = True
                self.evento("cebo_pez_descartado")
            elif n_teclas > 1:                              # esa tecla ya no engancha (¿se acabó el cebo?): prueba con la otra
                self._i_cebo = (self._i_cebo + 1) % n_teclas
                self.evento("cebo_cambiado", tecla=self._teclas_cebo()[self._i_cebo])
            return "sin_ventana"
        self._sin_ventana = self._llenos = 0
        self.res.estado = MINIJUEGO
        ultimo, golpes = self._minijuego()
        self.dormir(0.8)                                  # el atún dorado, si salió, pregunta justo al cerrarse el minijuego
        self._atender_atun()
        self.res.estado = RESULTADO
        self.res.golpes.append(golpes)
        completo = golpes >= 3 or ultimo >= 2
        if completo and self.capturado is not None:
            self.dormir(1.0)                              # el aviso del chat tarda un instante tras cerrar la ventana
            vino = self.capturado(self.ver())
            if vino is True:
                self.res.capturas += 1
            elif vino is False:
                self.res.sin_pez += 1
        return "acierto" if completo else "fallo"

    def _que_dijo(self) -> Optional[Tuple[str, str]]:
        """Lo que contestó el juego al último lanzamiento, si no abrió la ventana."""
        if self.mensaje is None or not self._tras_lanzar:
            return None
        d = self.mensaje(self._tras_lanzar)
        if d:
            self.evento("juego_dice", clase=d[0], texto=d[1])
        return d

    def correr(self) -> Resultado:
        """Rondas hasta que lo frenen o se corte por seguridad."""
        while not self.parado():
            if self.terminar():
                self.res.terminado = True
                break
            self._reponer()
            r = self.ronda()
            if r == "parado":
                break
            self.res.rondas += 1
            self.res.historial.append((self.res.rondas, r))
            self.evento("ronda", numero=self.res.rondas, resultado=r, golpes=(self.res.golpes[-1] if self.res.golpes else 0))
            if r == "sin_ventana":
                self.caso("pesca_sin_ventana", self._tras_lanzar[-1] if self._tras_lanzar else self.ultimo_frame, ronda=self.res.rondas)
            if r == "acierto":
                self.res.aciertos += 1
                self._fallos_seguidos = 0
            else:
                self.res.fallos += 1
                self._fallos_seguidos += 1
            if r == "sin_ventana" and self.sin_carnada():
                self._parar(f"te quedaste sin carnada ({', '.join(k.upper() for k in self._teclas_cebo())} sin nada y no encontré gusanos en el inventario); cargá más y prendé Pesca")
                break
            dijo = self._que_dijo() if r == "sin_ventana" else None
            if dijo and dijo[0] == mensajes_pesca.LLENO:
                self._llenos += 1
                if self._llenos == 1 and self.limpiar is not None and self.cada_limpieza > 0:
                    self.aviso("el juego dice que no hay lugar en el inventario: limpio y sigo")
                    self._ult_limpieza = self.res.rondas
                    self.limpiar()
                    self._sin_ventana = 0
                    continue
                self._parar("el inventario está lleno y no pude hacer lugar: sacá algo y prendé Pesca")
                break
            if self._sin_ventana >= self.cfg.max_sin_ventana * max(1, len(self._teclas_cebo())):
                porque = f"; el juego dice: «{dijo[1]}»" if dijo else " (¿sin cebo, sin agua adelante o sin la caña?)"
                self._parar(f"pesca: {self._sin_ventana} lanzamientos sin ventana{porque}")
                break
            if self._fallos_seguidos >= self.cfg.max_fallos:
                self._parar(f"pesca: {self._fallos_seguidos} rondas perdidas seguidas")
                break
            self.dormir(self.rng.uniform(0.8, 1.3) * self.cfg.pausa_ronda)
            if self._toca_limpiar() and not self.parado() and not pesca.ventana_abierta(self.ver()):
                self._ult_limpieza = self.res.rondas
                self.limpiar()
                if r == "sin_ventana":                     # el juego no deja pescar sin lugar: con lugar libre se prueba de nuevo
                    self._sin_ventana = 0
        return self.res
