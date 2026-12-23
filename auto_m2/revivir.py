"""Revivir solo al morir.

El vigía detecta el menú «Volver a Empezar Aquí / en la Ciudad», frena el bot y llama
a `Reviver.disparar`. Acá se espera un momento (como una persona), se hace clic en
«Aquí» con el mouse en curva, se reintenta si el juego dice que todavía no se puede
(«Todavía no es posible un nuevo inicio»), y después se mandan las teclas de
`revivir.despues` (por ejemplo la «k» del auto caza) y, si `reanudar` está en true,
se vuelve a prender el modo que estaba andando.

Tope de seguridad: más de `max_muertes_hora` muertes en una hora y deja de revivir
(morir y revivir en bucle gasta pociones y llama la atención).

config.json:
    "revivir": {"activo": true, "max_muertes_hora": 3, "despues": ["k"], "reanudar": true}
"""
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

from . import humano

log = logging.getLogger(__name__)

# Botón «Volver a Empezar en la Ciudad» (recorte a píxeles reales, 800×600). Se busca ese y no
# el de «Aquí» porque al pasar el mouse por encima el de «Aquí» cambia de color.
PLANTILLA = "muerte_iberia.png"
UMBRAL = 0.85
DY_AQUI = -30            # «Aquí» está 30 px arriba de «Ciudad»
TOPE_REINTENTOS_S = 60   # el juego pide esperar unos segundos antes de dejar revivir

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

DEFECTO: Dict[str, Any] = {"activo": True, "max_muertes_hora": 3, "despues": [], "reanudar": False,
                           "autocaza": False, "tecla_autocaza": "k"}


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


class Reviver:
    def __init__(self, cfg: Dict[str, Any], vigia, bot) -> None:
        self.cfg, self.vigia, self.bot = cfg, vigia, bot
        self.muertes: List[float] = []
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
        return windows.foreground_hwnd() == hwnd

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

    def _clic_en(self, titulo, offset) -> bool:
        destino = self.a_pantalla(titulo[0] + offset[0], titulo[1] + offset[1])
        if destino is None:
            return False
        self.clic(*humano.jitter(destino, 3, self.rng))
        return True

    def _abrir_ventana(self, tecla: str):
        """Aprieta K hasta que se vea la ventana Autocaza. (título, cuadro) o None."""
        for _ in range(2):  # si ya estaba abierta, la primera K la cierra: se prueba una segunda vez
            self.bot.tocar(tecla)
            self.dormir(humano.espera(1.0, 1.8, self.rng))
            abierta, titulo, frame = self._ventana_autocaza()
            if abierta:
                log.info("Auto caza: ventana abierta")
                return titulo, frame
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
        """K → ventana → Atacar en «Encendido» (con verificación) → «Empezar» → cerrar la ventana."""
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
        if not self._clic_en(titulo, OFFSET_EMPEZAR):
            return False
        log.info("Auto caza: clic en Empezar")
        self.dormir(humano.espera(1.0, 2.0, self.rng))
        self._cerrar_si_sigue_abierta(tecla)
        return True

    def _avisar(self, texto: str, grave: bool = True) -> None:
        log.info(texto)
        if self.vigia:
            self.vigia.avisar("revivir", texto, cooldown=0, grave=grave)

    def revivir(self, modo_id: Optional[str]) -> bool:
        c = self.config()
        ahora = self.reloj()
        self.muertes = [t for t in self.muertes if ahora - t < 3600] + [ahora]
        if len(self.muertes) > int(c["max_muertes_hora"]):
            self._avisar(f"☠️ Ya moriste {len(self.muertes)} veces en la última hora: no revivo más, "
                         "revisá qué está pasando.")
            return False

        if getattr(self.bot, "frenado_hace_poco", lambda: False)():
            # frenada a mano: no se revive sola. «Aquí» la dejaba al lado del que la mató y moría de nuevo a los 10 s
            # (3060, 11/12); revivir, y dónde, lo decide la persona.
            self._avisar("☠️ Moriste, pero el bot estaba frenado a mano: no revivo, decidí vos dónde.")
            return False
        self.dormir(humano.espera(2.0, 4.5, self.rng))  # tardás un momento en reaccionar
        if not self.traer_juego():
            self._avisar("☠️ Moriste y no pude poner el juego adelante para revivir.")
            return False

        hecho, clics, fin = False, 0, self.reloj() + TOPE_REINTENTOS_S
        while self.reloj() < fin:
            ok, _score, (x, y) = match_template(self.capturar(), self.plantilla, UMBRAL)
            if ok:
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
        return True
