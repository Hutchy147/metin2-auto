"""Vigía: mira la pantalla del juego mientras el automatizador trabaja.

Un solo hilo (mss no se comparte entre hilos) que cada ~1,5 s:
- lee la vida (`hp`) para que el bot tome pociones cuando hace falta;
- si aparece la ventana de muerte o de desconexión, frena el bot y avisa;
- mide la EXP: la anota en rendimiento.csv y avisa si pasan N minutos sin subir;
y vigila que no estés usando el mouse o el teclado, para que el bot se aparte.
"""
import csv
import ctypes
import logging
import os
import threading
import time
import winsound
from ctypes import wintypes
from typing import Any, Callable, Dict, Optional

import keyboard

from auto_m2.guardia import registrar_parada
from core.config import BASE_DIR, PERFIL, TEMPLATES_DIR
from core.detection import load_template, match_template
from core.vitals import read_bar

log = logging.getLogger("vigia")

RENDIMIENTO_CSV = os.path.join(BASE_DIR, f"rendimiento.{PERFIL}.csv" if PERFIL else "rendimiento.csv")
EVENTOS_DIR = os.path.join(BASE_DIR, "eventos")  # captura de la pantalla cuando muere o se desconecta
HP_VIEJO = 5.0           # una lectura de vida más vieja que esto ya no vale
AVISO_VIDA_BAJA = 0.20
VIDA_BAJA_SEG = 2.0           # tiene que seguir baja este tiempo para avisar (una lectura suelta en un cambio de canal no)
COOLDOWN_AVISO = 300.0   # segundos entre avisos del mismo tipo
# Ícono de veneno (video del 05/12: 0,96 con él, ≤0,43 sin él). Zona donde puede aparecer: x0,y0,x1,y1.
VENENO_ZONA, VENENO_UMBRAL = (140, 30, 260, 110), 0.85
# La tienda no se retoma sola: publicaría de nuevo. Frena y avisa.
SIN_RECONEXION = ("tienda", "reconectar")
STOP_EVENTS = {"muerte": "murió", "desconexion_menu": "se desconectó"}

# El bot anota acá cuándo mandó una tecla, para no confundirla con una tuya.
ULTIMO_ENVIO = 0.0


def marcar_envio() -> None:
    global ULTIMO_ENVIO
    ULTIMO_ENVIO = time.time()



AVISOS = os.path.join(BASE_DIR, "control", "avisos.jsonl")      # los lee el panel del celular (auto_m2/movil.py)


def anotar_aviso(clave: str, texto: str, grave: bool = False, ruta: str = AVISOS) -> None:
    import json
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        if os.path.exists(ruta) and os.path.getsize(ruta) > 64_000:          # quedan los últimos 100
            with open(ruta, encoding="utf-8") as f:
                resto = f.readlines()[-100:]
            with open(ruta, "w", encoding="utf-8") as f:
                f.writelines(resto)
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "hora": time.strftime("%H:%M:%S"), "clave": clave, "texto": texto,
                                "grave": grave}, ensure_ascii=False) + "\n")
    except OSError:
        pass

class Actividad:
    """¿Estás usando la compu? Mouse por movimiento del cursor, teclado por el hook."""

    def __init__(self, ignorar=(), clock: Callable[[], float] = time.time) -> None:
        self.ultima = float("-inf")
        self._clock = clock
        self._ignorar = {str(k).lower() for k in ignorar}
        self._pos = None

    def tecla(self, nombre: Optional[str]) -> None:
        if (nombre or "").lower() in self._ignorar:
            return  # las teclas de control del propio bot no cuentan
        ahora = self._clock()
        if ahora - ULTIMO_ENVIO < 0.4:
            return  # la mandó el bot
        self.ultima = ahora

    def mouse(self) -> None:
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        pos = (pt.x, pt.y)
        if self._pos is not None and abs(pos[0] - self._pos[0]) + abs(pos[1] - self._pos[1]) > 3:
            self.ultima = self._clock()
        self._pos = pos

    def activo(self, ventana: float) -> bool:
        return ventana > 0 and self._clock() - self.ultima < ventana


class Rendimiento:
    """EXP ganada en la sesión (en % del nivel; si sube de nivel la barra vuelve a 0)."""

    def __init__(self, ruta: str = RENDIMIENTO_CSV) -> None:
        self.ruta, self.t0, self.ultimo, self.ganado = ruta, None, None, 0.0
        self.minuto = 0.0

    def activa(self) -> bool:
        return self.t0 is not None

    def iniciar(self, ahora: float, exp: Optional[float]) -> None:
        self.t0, self.ultimo, self.ganado, self.minuto = ahora, exp, 0.0, ahora

    def muestra(self, ahora: float, exp: Optional[float], modo: str) -> None:
        if exp is None:
            return
        if self.ultimo is not None:
            d = exp - self.ultimo
            if d < -50:        # subió de nivel
                d += 100
            if d > 0:
                self.ganado += d
        self.ultimo = exp
        if ahora - self.minuto >= 60:
            self.minuto = ahora
            self._anotar(ahora, modo)

    def por_hora(self, ahora: float) -> float:
        horas = (ahora - self.t0) / 3600 if self.t0 else 0
        return self.ganado / horas if horas > 0 else 0.0

    def _anotar(self, ahora: float, modo: str) -> None:
        nuevo = not os.path.exists(self.ruta)
        with open(self.ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if nuevo:
                w.writerow(["hora", "modo", "minutos", "exp_ganada_%", "exp_por_hora_%"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ahora)), modo,
                        round((ahora - self.t0) / 60, 1), round(self.ganado, 2), round(self.por_hora(ahora), 2)])

    def cerrar(self, ahora: float, modo: str) -> str:
        if not self.activa():
            return ""
        self._anotar(ahora, modo)
        texto = (f"{modo}: +{self.ganado:.1f} % de EXP en {(ahora - self.t0) / 60:.0f} min "
                 f"({self.por_hora(ahora):.1f} % por hora)")
        self.t0 = None
        return texto


class Vigia:
    def __init__(self, cfg: Dict[str, Any], bot=None, capture=None, detector=None,
                 clock: Callable[[], float] = time.time) -> None:
        self.cfg, self.bot, self.capture, self.detector, self._clock = cfg, bot, capture, detector, clock
        self.ultimo_aviso: Optional[tuple] = None  # (hora, texto) para mostrarlo en el HUD
        self.hp: Optional[float] = None
        self._hp_t = float("-inf")
        self._exp_t = float("-inf")
        self._reviver = None
        self.veneno, self._veneno_t = False, float("-inf")
        self._veneno_tmpl = load_template(os.path.join(TEMPLATES_DIR, "veneno_icono.png"))
        self._ancla = False  # ¿se vio la interfaz en la última lectura de EXP?
        self._parada_avisada = None  # muerte/desconexión ya avisada: no se repite cada minuto mientras siga en esa pantalla
        self.actividad = Actividad(ignorar=("0", "7", "8", "9", str(cfg.get("sample_hotkey", "f10"))), clock=clock)
        self.rend = Rendimiento()
        self.stop = threading.Event()
        self._exp_cambio = clock()
        self._exp_ref: Optional[float] = None
        self._destrabada = False    # ya se reinició el auto caza en este rato sin EXP
        self._avisos: Dict[str, float] = {}

    # -- lo que consulta el bot ---------------------------------------------

    def envenenado(self) -> bool:
        """¿Se ve el ícono de veneno (cuadro rojo con zigzag, abajo del nombre)? Vale unos segundos."""
        return self.veneno and self._clock() - self._veneno_t <= HP_VIEJO

    def hp_actual(self) -> Optional[float]:
        return self.hp if self._clock() - self._hp_t <= HP_VIEJO else None

    def usuario_activo(self) -> bool:
        return self.actividad.activo(float(self.cfg.get("pausa_por_actividad", 0)))

    # -- avisos -------------------------------------------------------------

    def reviver(self):
        if self._reviver is None:
            from .revivir import Reviver
            self._reviver = Reviver(self.cfg, self, self.bot)
        return self._reviver

    def avisar(self, clave: str, texto: str, cooldown: float = COOLDOWN_AVISO, grave: bool = False) -> None:
        """Aviso local: log, sonido y línea en el HUD (sin servicios externos)."""
        ahora = self._clock()
        if ahora - self._avisos.get(clave, float("-inf")) < cooldown:
            return
        self._avisos[clave] = ahora
        if os.getenv("M2_ROL"):                            # los avisos de las dos salen juntos en el celular
            texto = f"[2.ª cuenta] {texto}"
        self.ultimo_aviso = (ahora, texto)
        log.warning(texto)
        anotar_aviso(clave, texto, grave)
        try:
            winsound.PlaySound("SystemHand" if grave else "SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            pass

    def guardar_captura(self, frame, nombre: str) -> None:
        try:
            import cv2
            os.makedirs(EVENTOS_DIR, exist_ok=True)
            cv2.imwrite(os.path.join(EVENTOS_DIR, f"{time.strftime('%Y-%m-%d_%H-%M-%S')}_{nombre}.png"), frame)
        except Exception:
            log.exception("No pude guardar la captura del evento")

    # -- un ciclo de vigilancia ---------------------------------------------

    _vida_baja_desde = None     # desde cuándo la vida se lee baja (sin cortes)
    cambiando_canal = False     # lo prende el automatizador mientras cambia de canal (core/canal.py)

    def procesar(self, frame, tapada: bool = False) -> None:
        ahora = self._clock()
        modo = self.bot.active if self.bot else None

        if self.detector is not None and not tapada:
            def cb(ev, score, _frame):  # noqa: D401
                if ev["id"] == "desconexion_menu" and self.cambiando_canal:
                    return          # la pantalla de servidores es esperada: el bot está cambiando de canal a propósito
                if ev["id"] in STOP_EVENTS:
                    if ev["id"] == self._parada_avisada and not getattr(self.bot, "active", None):
                        return      # 15/12 03:51: con el bot ya frenado se repetía cada minuto en el celular
                    self._parada_avisada = ev["id"]
                    log.warning("Vigía: %s detectado (cambiando_canal=%s, modo=%s, score=%.2f)", ev["id"], self.cambiando_canal,
                                getattr(self.bot, "active", None), score)
                    modo_id = getattr(self.bot, "active_id", None)
                    if self.bot:
                        registrar_parada(f"vigía: el personaje {STOP_EVENTS[ev['id']]}", getattr(self.bot, "active", None))
                        self.bot.stop()  # primero cortar: en el respawn no tiene que seguir tirando teclas
                    self.guardar_captura(_frame, ev["id"])
                    self.avisar(ev["id"], f"🛑 Frené el automatizador: tu personaje {STOP_EVENTS[ev['id']]}.",
                                cooldown=0, grave=True)
                    if ev["id"] == "muerte" and self.bot and modo_id:  # solo si el bot estaba andando
                        self.reviver().disparar(modo_id)
                    if ev["id"] == "desconexion_menu" and modo_id and modo_id not in SIN_RECONEXION:   # Mateo, 18/12 (Minar) y 27/12 (todos)
                        self.bot.reconectar(modo_id)
            self.detector.process_frame(frame, ahora, cb)
            self._mirar_si_quedo_afuera(frame, ahora, cb)

        if not tapada and self.bot is not None and ahora - getattr(self, "_afk_t", -99.0) >= 5.0:
            try:
                from core import afk
                ok = afk.buscar(frame)
                if ok:
                    self._afk_t = ahora
                    self.guardar_captura(frame, "afk")
                    log.info("Cartel de AFK a la vista: le doy OK en %s.", ok)
                    self.bot.aceptar_afk(*ok)
            except Exception:
                log.exception("No pude resolver el cartel de AFK")

        # La EXP (y con ella el ancla de la interfaz) cuesta ~0,5 s: se lee cada `exp_seg`.
        # La vida cuesta casi nada y se lee en cada ciclo, así el vigía puede ir rápido.
        exp = None
        if not tapada and (self.cambiando_canal or ahora - self._exp_t >= float(self.cfg.get("exp_seg", 1.5))):     # en los menús no hay barra de vida
            from core.scale import read_exp  # recién acá: carga OpenCV
            leido = read_exp(frame)
            self._exp_t, self._ancla = ahora, leido is not None
            if self._ancla:
                self._parada_avisada = None     # volvió al juego: la próxima se avisa
            exp = leido[1] if leido else None

        # La vida solo vale si la interfaz se ve (ancla de EXP encontrada) y la ventana no está tapada.
        hp = read_bar(frame, self.cfg["hp_bar"]) if (self._ancla and not tapada and self.cfg.get("hp_bar")) else None
        if hp is not None:
            self.hp, self._hp_t = hp, ahora
        # Baja de verdad: sigue baja 2 s y no está cambiando de canal. El ancla se renueva cada `exp_seg`: si en el medio entra la
        # pantalla de carga, la barra se lee casi vacía (15/12 01:57 y 02:26, «Vida baja: 2 %» los dos en un cambio de canal).
        if hp is not None and hp < AVISO_VIDA_BAJA and modo and not self.cambiando_canal:
            self._vida_baja_desde = self._vida_baja_desde if self._vida_baja_desde is not None else ahora
            if ahora - self._vida_baja_desde >= VIDA_BAJA_SEG:
                self.avisar("vida", f"❤️ Vida baja: {hp:.0%}. Revisá las pociones.", grave=True)
        else:
            self._vida_baja_desde = None

        if self._veneno_tmpl is not None and self._ancla and not tapada:
            ahora_veneno = match_template(frame[VENENO_ZONA[1]:VENENO_ZONA[3], VENENO_ZONA[0]:VENENO_ZONA[2]],
                                          self._veneno_tmpl, VENENO_UMBRAL)[0]
            if ahora_veneno != self.veneno:
                log.info("Veneno: %s", "envenenado" if ahora_veneno else "ya no")
            self.veneno, self._veneno_t = ahora_veneno, ahora

        if exp is not None and (self._exp_ref is None or abs(exp - self._exp_ref) >= 0.05):
            self._exp_ref, self._exp_cambio, self._destrabada = exp, ahora, False
        if not modo:
            self._exp_cambio, self._destrabada = ahora, False
        else:
            if not self.rend.activa():
                self.rend.iniciar(ahora, exp)
            self.rend.muestra(ahora, exp, modo)
            # La barra se lee a saltos de 1,66 %: en 30 sesiones, una autocaza sana pasó muchas veces 5 a 15 min «sin subir».
            trabada = float(self.cfg.get("destrabar_autocaza_min", 20))
            if exp is not None and trabada > 0 and getattr(self.bot, "active_id", None) == "exp" and ahora - self._exp_cambio >= trabada * 60:
                if self._destrabada:
                    self.avisar("autocaza_trabada", f"⏳ Reinicié la autocaza y en {trabada:.0f} min tampoco subió la EXP. Mirá si hay monstruos.",
                                cooldown=1800, grave=True)
                elif self.bot.destrabar_autocaza():
                    self._destrabada, self._exp_cambio = True, ahora
                    self.avisar("autocaza_trabada", f"🏹 {trabada:.0f} min sin subir la EXP: reinicio la autocaza.", cooldown=0)
            minutos = float(self.cfg.get("alerta_sin_exp_min", 5))
            if minutos > 0 and modo != "Minar" and ahora - self._exp_cambio >= minutos * 60:
                self.avisar("sin_exp", f"⏳ Hace {minutos:.0f} min que no sube la EXP con «{modo}» activo. "
                                       "¿Autocaza trabada, sin pociones o sin monstruos?")
        if not modo and self.rend.activa():
            texto = self.rend.cerrar(ahora, "Sesión")
            if texto:
                log.info("Rendimiento · %s", texto)

    canal_visto: Optional[int] = None     # el último canal leído con un modo andando: al reconectar se vuelve ahí
    _canal_t = _afuera_t = float("-inf")
    _afuera = 0

    def _mirar_si_quedo_afuera(self, frame, ahora: float, cb) -> None:
        """La desconexión que deja el juego en «Seleccionar personaje» (sin pasar por «Elegir Servidor») no la ve el detector: dos
        lecturas seguidas valen como desconexión. De paso anota en qué canal está."""
        if self.bot is None or not getattr(self.bot, "active", None) or self.cambiando_canal:
            self._afuera = 0
            return
        from core.cambio_canal import UMBRAL, pantalla
        if ahora - self._afuera_t >= 2.0:
            self._afuera_t = ahora
            self._afuera = self._afuera + 1 if pantalla(frame, "personajes") >= UMBRAL else 0
            if self._afuera >= 2:
                self._afuera = 0
                cb({"id": "desconexion_menu"}, 1.0, frame)
                return
        if ahora - self._canal_t >= 20.0:
            self._canal_t = ahora
            from core.canal import leer_canal
            self.canal_visto = leer_canal(frame) or self.canal_visto

    def revisar_ventana(self) -> bool:
        """Se cerró el cliente del juego del bot con un modo andando (22/12 16:59, el del minado): frena y avisa. No pasa a otro
        cliente: con find_window atado a la ventana fijada, el bot ya no ve ninguna. True si frenó."""
        from core import windows
        modo = getattr(self.bot, "active", None) if self.bot is not None else None
        if not modo or not windows.ventana_fija_cerrada():
            return False
        log.warning("Vigía: se cerró el juego del bot con «%s» andando", modo)
        registrar_parada("se cerró el juego", modo)
        self.bot.stop()
        self.avisar("juego_cerrado", f"🛑 Se cerró el juego de «{modo}»: frené el bot. El otro cliente no lo toco.",
                    cooldown=0, grave=True)
        return True

    # -- hilo ---------------------------------------------------------------

    def run(self) -> None:
        keyboard.hook(lambda e: self.actividad.tecla(e.name) if e.event_type == "down" else None)
        cada = float(self.cfg.get("vigia_seg", 1.5))
        ultimo = 0.0
        while not self.stop.wait(0.25):
            self.actividad.mouse()
            if self._clock() - ultimo < cada:
                continue
            ultimo = self._clock()
            try:
                if self.revisar_ventana():
                    continue
                if self.bot is not None and hasattr(self.bot, "atender_cuentas"):
                    self.bot.atender_cuentas()             # cuentas pedidas desde el celular: si el bot quedó quieto, las abre
                frame = self.capture.capture()
                self.procesar(frame, bool(getattr(self.capture, "covered", False)))
            except Exception:
                log.exception("Falló un ciclo del vigía")
                self.stop.wait(5)

    def iniciar(self) -> None:
        threading.Thread(target=self.run, daemon=True, name="vigia").start()
