"""Revivir solo al morir.

El vigía detecta el menú «Volver a Empezar Aquí / en la Ciudad», frena el bot y llama
a `Reviver.disparar`. Acá se espera un momento (como una persona), se hace clic en
«Aquí» con el mouse en curva, se reintenta si el juego dice que todavía no se puede
(«Todavía no es posible un nuevo inicio»). Ya revivido, primero se cura con la poción de
`pocion_vida` (F4) hasta tener la vida al máximo (Mateo, 28/12: arrancaba la autocaza apenas
revivía y lo volvían a matar). Recién ahí se mandan las teclas de
`revivir.despues` (por ejemplo la «k» del auto caza) y, si `reanudar` está en true,
se vuelve a prender el modo que estaba andando.

La autocaza no tiene tope de muertes por hora (Mateo, 31/12: a la cuarta quedó parada toda la mañana). Deja de revivir solo si no
quedan pociones rojas o si una persona lo mata sin parar: `muertes_seguidas` en `en_minutos` (10 en 10), y la mayoría no fueron de
mobs (core/enemigos.py, `quien_mato`). Los demás modos siguen con `max_muertes_hora`.

config.json:
    "revivir": {"activo": true, "max_muertes_hora": 3, "despues": ["k"], "reanudar": true}
"""
import contextlib
import ctypes
import logging
import os
import random
import threading
import time
from ctypes import wintypes
from typing import Any, Callable, Dict, List, Optional, Tuple

from core import windows
from core.config import TEMPLATES_DIR
from core.detection import load_template, match_template
from core.vitals import ROJO_VIDA_REAL, read_bar

from . import humano

log = logging.getLogger(__name__)

# Botón «Volver a Empezar en la Ciudad» (recorte a píxeles reales, 800×600). Se busca ese y no
# el de «Aquí» porque al pasar el mouse por encima el de «Aquí» cambia de color.
PLANTILLA = "muerte_iberia.png"
UMBRAL = 0.85
DY_AQUI = -30            # «Aquí» está 30 px arriba de «Ciudad»
TOPE_REINTENTOS_S = 60   # el juego pide esperar unos segundos antes de dejar revivir
TOPE_REINTENTOS_CAZA_S = 160   # la autocaza insiste casi hasta los 3 min, cuando el juego lo revive solo lejos de ahí (31/12)

# Ventana «Autocaza» (tecla K): su título se busca a píxeles reales y el botón «Empezar» está a
# un offset fijo del título (medido en el video del 05/12: título en (340,64), Empezar en (399,525)).
TITULO_AUTOCAZA = "autocaza_titulo.png"
UMBRAL_TITULO = 0.9
OFFSET_EMPEZAR = (59, 461)
OFFSET_DETENER = (137, 461)   # botón «Detener» (477,525) desde el título (340,64)
# Botón «Atacar» de Ajustes: «Encendido» / «Apagado» (arranca en Apagado tras reconectar y el
# estado queda aunque se pulse «Detener»). Esquina del botón y su centro, desde el título.
ATACAR_ENCENDIDO, ATACAR_APAGADO = "autocaza_atacar_encendido.png", "autocaza_atacar_apagado.png"
OFFSET_ATACAR_CAJA = (127, 319)   # esquina sup. izq. del recorte (45×19 px)
OFFSET_ATACAR_CLIC = (149, 328)
MARGEN_ESTADO, MINIMO_ESTADO = 0.2, 0.6
# «Empezar» y «Detener» son un par: el que está activo se ve hundido, sin el borde claro de arriba (28/12, detenida: 89 y 12 de brillo).
BORDE_LEVANTADO = 50
ESPERA_VENTANA_S = 3.5        # recién entrado al juego la ventana tarda; con otra K antes de tiempo se cerraba (26/12 y 28/12)

# Curarse antes de seguir. La barra llena se lee 0,99 (77 capturas del 26 y 27/12).
VIDA_LLENA = 0.97
LECTURAS_LLENA = 2            # seguidas
AVISO_CURA_S = 60.0           # si tarda más que esto, avisa una vez y sigue curándose
VACIAS = 8                    # miradas seguidas (~3 s) con la casilla de la poción vacía
TOPE_CURA_S = 300.0           # y con esto deja de tirar pociones y no arranca (¿se terminaron?)

# Correrse antes de volver a prender la autocaza (Mateo, 28/12): revive donde lo mataron, con los mismos enemigos encima.
TRANQUILO = (1, 2)            # con tantos encima y a la vista como mucho, se queda donde está
CORRIDAS = 2                  # si donde llegó también está lleno, prueba una vez más

DEFECTO: Dict[str, Any] = {"correrse": True, "activo": True, "max_muertes_hora": 3, "muertes_seguidas": 10, "en_minutos": 10, "despues": [], "reanudar": False,
                           "autocaza": False, "tecla_autocaza": "k"}


SIN_ROJAS = "🧪 Se terminaron las pociones rojas: no sigo. Cargá más y volvé a prender la autocaza."


def clic_real(x: int, y: int, rng=random, dormir: Callable[[float], None] = time.sleep) -> None:
    """Mueve el mouse en curva hasta (x, y) en pantalla y hace clic izquierdo."""
    u = ctypes.windll.user32
    p = wintypes.POINT()
    u.GetCursorPos(ctypes.byref(p))
    for px, py in humano.curva((p.x, p.y), (x, y), rng=rng):
        u.SetCursorPos(px, py)
        dormir(rng.uniform(0.004, 0.014))
    dormir(rng.uniform(0.08, 0.2))
    u.mouse_event(0x0002, 0, 0, 0, 0)  # botón izquierdo abajo
    dormir(rng.uniform(0.05, 0.11))
    u.mouse_event(0x0004, 0, 0, 0, 0)  # y arriba


SIN_TOPE = ("exp", "banderolas")     # reviven siempre, salvo que una persona los mate sin parar; los demás, hasta `max_muertes_hora`


class Reviver:
    def __init__(self, cfg: Dict[str, Any], vigia, bot) -> None:
        self.cfg, self.vigia, self.bot = cfg, vigia, bot
        self.muertes: List[float] = []
        self.culpas: List[Tuple[float, str]] = []          # cuándo murió en la autocaza y quién lo mató
        self._ocupado = threading.Lock()
        self.rng = random
        self.reloj: Callable[[], float] = time.time
        self.dormir: Callable[[float], None] = time.sleep
        self.clic: Callable[[int, int], None] = clic_real
        self.plantilla = load_template(os.path.join(TEMPLATES_DIR, PLANTILLA))
        self.titulo = load_template(os.path.join(TEMPLATES_DIR, TITULO_AUTOCAZA))
        self.atacar_on = load_template(os.path.join(TEMPLATES_DIR, ATACAR_ENCENDIDO))
        self.atacar_off = load_template(os.path.join(TEMPLATES_DIR, ATACAR_APAGADO))

    # -- piezas que los tests reemplazan -----------------------------------

    def capturar(self):
        return self.vigia.capture.capture()

    def guardar(self, frame, nombre: str) -> None:
        getattr(self.vigia, "guardar_captura", lambda f, n: None)(frame, nombre)

    def a_pantalla(self, x: int, y: int) -> Optional[Tuple[int, int]]:
        hwnd = windows.find_window(str(self.cfg.get("game_window", "")))
        rect = windows.client_rect(hwnd) if hwnd else None
        return (rect["left"] + x, rect["top"] + y) if rect else None

    def traer_juego(self) -> bool:
        """Pone el juego adelante: el clic cae donde esté el mouse, no en la ventana."""
        wanted = str(self.cfg.get("game_window", ""))
        hwnd = windows.find_window(wanted)
        if not hwnd:
            return False
        if windows.foreground_hwnd() != hwnd:             # esa ventana: con dos clientes, el otro también se llama METIN2
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            self.dormir(0.4)
            if windows.foreground_hwnd() != hwnd:        # Windows no lo dejó (31/12, 12:50, con la tienda en el otro monitor)
                windows.bring_to_front(hwnd)
                self.dormir(0.4)
        return windows.foreground_hwnd() == hwnd

    def puede_tocar(self) -> bool:
        """El juego está adelante y no lo estás usando vos: la poción no va a otra ventana."""
        pareja = getattr(self.bot, "pareja", None)
        if pareja:                                         # con dos cuentas, `tocar` pide el turno y trae la ventana
            return pareja.adelante()
        hwnd = windows.find_window(str(self.cfg.get("game_window", "")))
        usuario = getattr(self.vigia, "usuario_activo", lambda: False)
        return bool(hwnd) and windows.foreground_hwnd() == hwnd and not usuario()

    def en_juego(self, frame) -> bool:
        """Se ve la interfaz del juego (y no una pantalla de carga con algo rojo donde va la vida)."""
        from core.scale import read_exp
        return read_exp(frame) is not None

    # -- lo que usa el vigía -------------------------------------------------

    def config(self) -> Dict[str, Any]:
        c = dict(DEFECTO)
        c.update(self.cfg.get("revivir") or {})
        return c

    def disparar(self, modo_id: Optional[str]) -> bool:
        """Arranca el revivir en un hilo. False si está apagado o ya hay uno en curso."""
        if not self.config()["activo"] or self.plantilla is None:
            return False
        if not self._ocupado.acquire(blocking=False):
            return False

        def correr() -> None:
            try:
                self.revivir(modo_id)
            except Exception:
                log.exception("Falló el revivir")
            finally:
                self._ocupado.release()

        threading.Thread(target=correr, daemon=True).start()
        return True

    def _ventana_autocaza(self):
        """(abierta, esquina del título, cuadro) de la ventana Autocaza."""
        frame = self.capturar()
        ok, _score, loc = match_template(frame, self.titulo, UMBRAL_TITULO)
        return ok, loc, frame

    def _atacar_encendido(self, frame, titulo) -> Optional[bool]:
        """¿El botón Atacar dice «Encendido»? None si no se puede leer (mejor no adivinar)."""
        x, y = titulo[0] + OFFSET_ATACAR_CAJA[0], titulo[1] + OFFSET_ATACAR_CAJA[1]
        h, w = self.atacar_on.shape[:2]
        zona = frame[max(y - 3, 0):y + h + 3, max(x - 3, 0):x + w + 3]
        on = float(match_template(zona, self.atacar_on, 0)[1])
        off = float(match_template(zona, self.atacar_off, 0)[1])
        if on >= MINIMO_ESTADO and on - off >= MARGEN_ESTADO:
            return True
        if off >= MINIMO_ESTADO and off - on >= MARGEN_ESTADO:
            return False
        return None

    @staticmethod
    def _andando(frame, titulo) -> Optional[bool]:
        """¿La autocaza está andando? Lo dicen los botones de la ventana abierta. None si no se puede saber."""
        def levantado(offset) -> bool:
            x, y = titulo[0] + offset[0], titulo[1] + offset[1]
            borde = frame[max(y - 9, 0):y - 6, max(x - 36, 0):x + 36]
            return borde.size > 0 and float(borde.mean()) >= BORDE_LEVANTADO
        empezar, detener = levantado(OFFSET_EMPEZAR), levantado(OFFSET_DETENER)
        return None if empezar == detener else detener

    def _clic_en(self, titulo, offset) -> bool:
        destino = self.a_pantalla(titulo[0] + offset[0], titulo[1] + offset[1])
        if destino is None:
            return False
        self.clic(*humano.jitter(destino, 3, self.rng))
        return True

    def _abrir_ventana(self, tecla: str):
        """Aprieta K hasta que se vea la ventana Autocaza. (título, cuadro) o None."""
        for _ in range(3):  # si ya estaba abierta, la primera K la cierra; y recién entrado el juego puede no tomarla
            self.bot.tocar(tecla)
            self.dormir(humano.espera(1.0, 1.8, self.rng))
            fin = self.reloj() + ESPERA_VENTANA_S
            while True:
                abierta, titulo, frame = self._ventana_autocaza()
                if abierta:
                    log.info("Auto caza: ventana abierta")
                    return titulo, frame
                if self.reloj() >= fin:
                    break
                self.dormir(0.4)
        log.warning("Auto caza: no apareció la ventana tras apretar %s", tecla)
        return None

    def _cerrar_si_sigue_abierta(self, tecla: str) -> None:
        if self._ventana_autocaza()[0]:  # que no quede la ventana tapando el juego
            log.info("Auto caza: la ventana seguía abierta, la cierro")
            self.bot.tocar(tecla)
            self.dormir(humano.espera(0.6, 1.2, self.rng))

    def detener_autocaza(self, tecla: str) -> bool:
        """K → ventana → clic en «Detener» → cerrar la ventana."""
        ventana = self._abrir_ventana(tecla)
        if ventana is None or not self._clic_en(ventana[0], OFFSET_DETENER):
            return False
        log.info("Auto caza: clic en Detener")
        self.dormir(humano.espera(1.0, 2.0, self.rng))
        self._cerrar_si_sigue_abierta(tecla)
        return True

    def encender_autocaza(self, tecla: str) -> bool:
        """K → ventana → Atacar en «Encendido» (con verificación) → «Empezar» (con verificación) → cerrar la ventana."""
        ventana = self._abrir_ventana(tecla)
        if ventana is None:
            return False
        titulo, frame = ventana

        for _ in range(3):  # leer el estado, tocar el botón si hace falta y volver a leer
            estado = self._atacar_encendido(frame, titulo)
            if estado:
                break
            if estado is None and _ == 2:
                return False
            log.info("Auto caza: Atacar %s", {True: "encendido", False: "apagado → clic", None: "ilegible"}[estado])
            if estado is False and not self._clic_en(titulo, OFFSET_ATACAR_CLIC):
                return False
            self.dormir(humano.espera(0.6, 1.2, self.rng))
            abierta, titulo, frame = self._ventana_autocaza()
            if not abierta:
                return False
        else:
            log.warning("Auto caza: Atacar sigue apagado, no aprieto Empezar")
            return False  # sigue apagado: no apretar «Empezar» para que no quede sin atacar

        self.dormir(humano.espera(0.4, 0.9, self.rng))
        andando = None
        for _ in range(3):
            if not self._clic_en(titulo, OFFSET_EMPEZAR):
                return False
            log.info("Auto caza: clic en Empezar")
            self.dormir(humano.espera(1.0, 2.0, self.rng))
            abierta, donde, frame = self._ventana_autocaza()
            andando = self._andando(frame, donde) if abierta else None
            log.info("Auto caza: %s", {True: "andando", False: "sigue detenida", None: "no pude ver si empezó"}[andando])
            if andando is not False:
                break
            titulo = donde
        if andando is False:
            self.guardar(frame, "autocaza_detenida")
        self._cerrar_si_sigue_abierta(tecla)
        return andando is not False

    def _avisar(self, texto: str, grave: bool = True) -> None:
        log.info(texto)
        if self.vigia:
            self.vigia.avisar("revivir", texto, cooldown=0, grave=grave)

    def _frenado(self) -> bool:
        return bool(getattr(self.bot, "frenado_hace_poco", lambda: False)())

    def sin_pociones(self, frame) -> bool:
        """La casilla de la poción de vida está vacía. El juego pasa solo a la pila siguiente, así que vacía es que no quedan."""
        from core.pesca import acceso_vacio
        tecla = str((self.cfg.get("pocion_vida") or {}).get("tecla") or "").lower()
        return bool(tecla) and not getattr(self.bot, "_item_hp_vivo", False) and acceso_vacio(frame, tecla) is True

    def curarse(self) -> str:
        """Toma la poción de vida hasta que la vida de verdad esté al máximo; mientras, no arranca nada. Devuelve «llena», «murio» (otra
        vez el menú), «frenado» (a mano, o prendiste un modo), «sin_pociones», «no_llego» o «sin_barra» (falta `hp_bar` o `pocion_vida` en config.json)."""
        pocion, barra = self.cfg.get("pocion_vida") or {}, self.cfg.get("hp_bar")
        if not (barra and pocion.get("tecla")):
            log.info("Revivido: sin `hp_bar` o `pocion_vida` en config.json no puedo curarme antes de seguir.")
            return "sin_barra"
        tecla, espera = str(pocion["tecla"]).lower(), float(pocion.get("espera", 1.5))
        log.info("Revivido: me curo (%s) hasta tener la vida al máximo antes de seguir.", tecla.upper())
        antes, ultima, pociones, llenas, curando, avisado = self.reloj(), float("-inf"), 0, 0, 0.0, False
        vacias = 0
        while True:
            if self._frenado() or getattr(self.bot, "active", None):
                log.info("Revivido: lo frenaron o prendieron un modo mientras me curaba; no sigo.")
                return "frenado"
            frame = self.capturar()
            if match_template(frame, self.plantilla, UMBRAL)[0]:
                log.info("Revivido: me mataron mientras me curaba (%d pociones).", pociones)
                return "murio"
            ahora = self.reloj()
            if self.puede_tocar():                          # con el juego atrás no toca nada, y ese rato no cuenta para el tope
                curando += ahora - antes
                vida = read_bar(frame, barra, min_r=ROJO_VIDA_REAL)
                con_pendiente = read_bar(frame, barra)      # la vida más lo que falta curar de las pociones ya tomadas
                llenas = llenas + 1 if vida is not None and vida >= VIDA_LLENA and self.en_juego(frame) else 0
                if llenas >= LECTURAS_LLENA:
                    log.info("Revivido: vida al máximo (%d pociones, %.0f s).", pociones, curando)
                    return "llena"
                vacias = vacias + 1 if self.sin_pociones(frame) else 0
                if vacias >= VACIAS:
                    return "sin_pociones"
                if curando >= TOPE_CURA_S:
                    return "no_llego"
                if curando >= AVISO_CURA_S and not avisado:
                    avisado = True
                    self._avisar(f"❤️ Reviví, pero en {curando:.0f} s no llegué a la vida máxima (voy por {(vida or 0):.0%}). "
                                 "Me sigo curando; todavía no arranco.")
                if (con_pendiente is None or con_pendiente < VIDA_LLENA) and ahora - ultima >= espera:
                    log.info("Revivido: vida %.0f %% → poción (%s)", (vida or 0) * 100, tecla)
                    self.bot.tocar(tecla)
                    ultima, pociones = ahora, pociones + 1
            else:
                llenas = 0
            antes = ahora
            self.dormir(0.4)

    def acomodarse(self) -> str:
        """Ya curado: mira cuántos enemigos tiene y, si son muchos, camina al lugar más tranquilo que conoce dentro del área
        (core/zonas.py), tomando pociones en el camino. Después se cura de nuevo. Devuelve lo mismo que `curarse`."""
        from core import area_caza, enemigos
        area = area_caza.de_config(self.cfg.get("area_caza"))
        if area is None or not hasattr(self.bot, "caminar_a"):
            return "llena"
        for _ in range(CORRIDAS):
            frame = self.capturar()
            encima, vista = enemigos.encima(frame), len(enemigos.carteles(frame))
            desde = self._donde
            if encima <= TRANQUILO[0] and vista <= TRANQUILO[1]:
                log.info("Revivido: %d enemigos encima y %d a la vista; me quedo acá.", encima, vista)
                return "llena"
            if desde is None and self.puede_tocar():        # murió con el mouse en otro lado
                desde = self._donde = self.bot.donde_estoy(self.dormir)
            destino = self.bot.zonas().elegir(area, desde) if desde else None
            if destino is None:
                log.info("Revivido: %d enemigos encima y %d a la vista, pero no conozco un lugar mejor%s.", encima, vista,
                         "" if desde else " (no pude leer dónde estoy)")
                return "llena"
            log.info("Revivido: %d enemigos encima y %d a la vista en %d, %d; voy a %.0f, %.0f, que suele estar más tranquilo.",
                     encima, vista, *desde, *destino)
            self._muerto, self._mirado, self._tomada = False, float("-inf"), float("-inf")
            llego = self.bot.caminar_a(destino, self._dormir_cuidado, self._puede_caminar)
            r = self.curarse()                              # también ve si lo mataron o lo frenaron en el camino
            if r != "llena" or llego is None:
                return r
            self._donde = llego
        return "llena"

    _donde: Optional[Tuple[int, int]] = None                # dónde murió, o hasta dónde se corrió
    _muerto, _mirado, _tomada = False, float("-inf"), float("-inf")

    def _puede_caminar(self) -> bool:
        return not (self._muerto or self._frenado() or getattr(self.bot, "active", None)) and self.puede_tocar()

    def _dormir_cuidado(self, segundos: float) -> None:
        """Dormir mientras camina, tomando la poción si hace falta y mirando si lo mataron."""
        self.dormir(segundos)
        ahora = self.reloj()
        if ahora - self._mirado < 0.5:
            return
        self._mirado, frame = ahora, self.capturar()
        if match_template(frame, self.plantilla, UMBRAL)[0]:
            self._muerto = True
            return
        pocion, barra = self.cfg.get("pocion_vida") or {}, self.cfg.get("hp_bar")
        if not (barra and pocion.get("tecla")) or ahora - self._tomada < float(pocion.get("espera", 1.5)) or not self.puede_tocar():
            return
        vida = read_bar(frame, barra)
        if vida is not None and vida < VIDA_LLENA:
            self._tomada = ahora
            self.bot.tocar(str(pocion["tecla"]).lower())

    def _anotar_muerte(self, frame) -> None:
        """Dónde murió: el cartel del minimapa sigue a la vista con el menú, si el mouse estaba ahí."""
        from core.posicion import leer_posicion
        self._donde = leer_posicion(frame)
        if self._donde and hasattr(self.bot, "zonas"):
            self.bot.zonas().murio(self._donde)
            log.info("Murió en %d, %d.", *self._donde)

    def revivir(self, modo_id: Optional[str]) -> bool:
        """Revive, se cura y recién ahí sigue. Si lo matan mientras se cura, revive de nuevo: cuenta para el tope de muertes por hora."""
        turno = getattr(self.bot, "turno_prestado", contextlib.nullcontext)      # con dos cuentas, el mouse solo para revivir

        def volver() -> bool:
            with turno():
                return self._volver_a_empezar(modo_id)
        while volver():
            r = self.curarse()
            if r == "llena" and modo_id == "exp" and self.config()["correrse"]:
                r = self.acomodarse()
            if r == "sin_pociones" and modo_id != "banderolas":      # junta sin pelear: sigue aunque no tenga pociones
                self._avisar(SIN_ROJAS)
                return False
            if r in ("llena", "sin_barra", "sin_pociones") or (r == "no_llego" and modo_id in SIN_TOPE):   # con pociones, la autocaza sigue igual
                self._seguir(modo_id)
                return True
            if r != "murio":
                self._avisar("♻️ Revivido, pero no seguí: lo frenaste o prendiste un modo mientras me curaba." if r == "frenado" else
                             f"⚠️ Reviví, pero en {TOPE_CURA_S / 60:.0f} min de pociones no llegué a la vida máxima: no arranqué. "
                             "Fijate si quedan pociones.", grave=r != "frenado")
                return False
        return False

    def _lo_matan_sin_parar(self, frame) -> bool:
        """Anota quién lo mató. True si es una persona que lo mata una y otra vez: ahí no conviene seguir reviviendo."""
        from core.enemigos import quien_mato
        c, ahora, quien = self.config(), self.reloj(), quien_mato(frame)
        minutos, tope = float(c["en_minutos"]), int(c["muertes_seguidas"])
        self.culpas = [x for x in self.culpas if ahora - x[0] < minutos * 60] + [(ahora, quien)]
        n, de_mobs = len(self.culpas), sum(q == "mob" for _, q in self.culpas)
        log.info("Lo mató: %s (muertes en los últimos %.0f min: %d).", quien, minutos, n)
        if n < tope:
            return False
        if de_mobs * 2 > n:
            log.warning("Murió %d veces en %.0f min, pero fueron mobs: sigo.", n, minutos)
            return False
        personas = sum(q == "persona" for _, q in self.culpas)
        self._avisar(f"☠️ Te mataron {n} veces en {minutos:.0f} min: no revivo más. " + (
            f"Había otra persona al lado en {personas} de esas muertes." if personas else "No vi mobs encima, así que puede ser una persona."))
        return True

    def _volver_a_empezar(self, modo_id: Optional[str] = None) -> bool:
        """El clic en «Volver a Empezar Aquí», con los topes de muertes. True si revivió."""
        c, caza = self.config(), modo_id in SIN_TOPE
        ahora = self.reloj()
        self.muertes = [t for t in self.muertes if ahora - t < 3600] + [ahora]
        if caza:
            frame = self.capturar()
            if self._lo_matan_sin_parar(frame):
                return False
            if modo_id == "exp" and self.sin_pociones(frame):
                self._avisar(SIN_ROJAS)
                return False
        elif len(self.muertes) > int(c["max_muertes_hora"]):
            self._avisar(f"☠️ Ya moriste {len(self.muertes)} veces en la última hora: no revivo más, "
                         "revisá qué está pasando.")
            return False

        if self._frenado():
            # frenada a mano: no se revive sola. «Aquí» la dejaba al lado del que la mató y moría de nuevo a los 10 s
            # (3060, 11/12); revivir, y dónde, lo decide la persona.
            self._avisar("☠️ Moriste, pero el bot estaba frenado a mano: no revivo, decidí vos dónde.")
            return False
        self.dormir(humano.espera(2.0, 4.5, self.rng))  # tardás un momento en reaccionar
        tope = TOPE_REINTENTOS_CAZA_S if caza else TOPE_REINTENTOS_S
        hasta = self.reloj() + tope
        while not (adelante := self.traer_juego()) and caza and self.reloj() < hasta and not self._frenado():
            self.dormir(3.0)
        if not adelante:
            self._avisar("☠️ Moriste y no pude poner el juego adelante para revivir.")
            return False

        hecho, clics, fin = False, 0, self.reloj() + tope
        while self.reloj() < fin:
            frame = self.capturar()
            ok, _score, (x, y) = match_template(frame, self.plantilla, UMBRAL)
            if ok:
                if not clics:                              # antes de mover el mouse
                    self._anotar_muerte(frame)
                h, w = self.plantilla.shape[:2]
                destino = self.a_pantalla(x + w // 2, y + h // 2 + DY_AQUI)
                if destino is None:
                    break
                self.clic(*humano.jitter(destino, 4, self.rng))
                clics += 1
                self.dormir(humano.espera(1.6, 2.6, self.rng))  # si sigue el menú, «todavía no es posible»
            elif clics:
                hecho = True  # el menú ya no está
                break
            else:
                self.dormir(0.5)
        if not hecho:
            self._avisar("☠️ Moriste y no logré revivir solo: hacelo vos.")
            return False

        self.dormir(humano.espera(3.0, 6.0, self.rng))  # carga del mapa
        return True

    def _seguir(self, modo_id: Optional[str]) -> None:
        """Ya curado: las teclas de `despues`, la autocaza y el modo que estaba andando."""
        c = self.config()
        for tecla in c["despues"]:
            self.bot.tocar(str(tecla))
            self.dormir(humano.espera(0.8, 1.6, self.rng))
        caza = ""
        reanuda = bool(c["reanudar"] and modo_id)   # el modo, al arrancar, ya enciende el auto caza
        if c["autocaza"] and not reanuda and all(t is not None for t in (self.titulo, self.atacar_on, self.atacar_off)):
            caza = " y auto caza encendido" if self.encender_autocaza(str(c["tecla_autocaza"])) else                 " (no pude encender el auto caza: hacelo vos)"
        if reanuda and self.bot.reanudar(modo_id) is False:
            reanuda = False                              # lo frenaron mientras revivía: el aviso no dice «retomé»
        self._avisar("♻️ Revivido" + caza + (" · retomé el modo." if reanuda else "."),
                     grave="no pude" in caza)
