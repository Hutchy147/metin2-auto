"""Automatizador de teclas con HUD.  python -m auto_m2.automatizador

Tres secciones, una por actividad, cada una definida como datos (ver MODES):
  8  Autocaza (EXP). Enciende el auto caza (K), Z, habilidades y pociones por tiempo.
  7  Minar (core/minero.py). Busca vetas en el minimapa, va caminando, las pica hasta que se agotan y junta con Z.
  9  Pesca. Pone el cebo, lanza y juega el minijuego (core/pescador.py); frena sin cebo o tras varias rondas perdidas.
  0  Frena el modo activo. Cerrar la ventana cierra el programa.

Cada vez que se activa un modo se crea una «corrida» con su propio Event de
stop, así que apagar y prender rápido nunca deja timers viejos vivos.
Las teclas solo se mandan mientras la ventana del juego tiene el foco.
"""
import logging
import math
import os
import random
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import keyboard

from core import windows
from auto_m2 import vigia as vigia_mod
from auto_m2.guardia import Guardia, registrar_parada
from auto_m2.control import Control, Rechazo
from core.diario import nueva_sesion
from core.config import BASE_DIR, PERFIL, load_config, update_config_keys

log = logging.getLogger("automatizador")

# Parte del título de la ventana del juego (config.json o M2_VENTANA del .env).
# Vacío = mandar teclas siempre, a cualquier ventana.
GAME_WINDOW = str(load_config().get("game_window", "")).lower()
# "segundo_plano": true en config.json = las teclas van por mensaje a la ventana del juego
# y siguen aunque tengas otra app al frente. Solo escriben en esa ventana. Puede que el juego las ignore.
BACKGROUND = bool(load_config().get("segundo_plano", False)) and bool(GAME_WINDOW)

# Las cuentas del launcher de Gameforge (Mateo, 23/12) van en "cuentas" de config.json, que no se sube al repo (es público: los
# nombres de cuenta no van en el código). Cada una con su papel y dónde va su ventana (la esquina de arriba a la izquierda, en
# píxeles de Windows; el juego abre en 800×600 y su ventana mide 816×639), por ejemplo:
#   "cuentas": [{"nombre": "...", "rol": "principal", "pos": [0, 0]}, {"nombre": "...", "rol": "chamana", "pos": [1104, 0]},
#               {"nombre": "...", "rol": "tienda", "pos": [-816, 0]}, {"nombre": "..."}]
CUENTAS_DEFECTO: List[Dict[str, Any]] = []
POS_SIN_LUGAR = (552, 220)          # las que no tienen lugar: en el medio del monitor principal
ESPERA_VENTANA_NUEVA = 120.0        # desde «jugar» en el launcher hasta que aparece la ventana del juego
ESPERA_SERVIDORES = 120.0           # y de ahí hasta «Elegir Servidor» (la intro de Webzen tarda)


def cuentas_conocidas() -> List[Dict[str, Any]]:
    c = load_config().get("cuentas")
    return [x for x in (c if isinstance(c, list) and c else CUENTAS_DEFECTO) if isinstance(x, dict) and x.get("nombre")]

# Acciones: ("autocaza", "k") abre el auto caza, verifica Atacar y aprieta Empezar;
# ("tecla", "f4") aprieta una tecla; ("espera", 2) espera segundos.
Action = Tuple[str, object]


@dataclass(frozen=True)
class Mode:
    name: str
    hotkey: str                           # tecla que lo prende y lo apaga
    desc: str                             # qué hace, en una línea, para el HUD
    zps: Sequence[int]                    # golpes de Z por segundo (se elige al azar)
    jitter: Tuple[float, float]           # variación del intervalo entre golpes
    hold_space: bool = False
    on_start: List[Action] = field(default_factory=list)
    timers: List[Tuple[float, Action]] = field(default_factory=list)
    listo: bool = True                    # False: sección reservada, todavía no hace nada
    radar: bool = False                   # True: no ataca ni toca teclas; corre el radar de vetas
    pesca: bool = False                   # True: corre la pesca (core/pescador.py); con la guardia de foco como el radar
    mineria: bool = False                 # True: corre la minería (core/minero.py); con la misma guardia


MODES = {
    "exp": Mode(
        "Autocaza", "8",
        "Enciende el auto caza (K) · Z sin parar · F4 según la vida · 4 cada 12 s · 3 cada 15 s · F3 cada 60 s · 1 cada 62 s · 2 cada 113 s · F2 cada 30 min",
        zps=(2, 3, 4), jitter=(0.7, 1.3),
        on_start=[("autocaza", "k"), ("tecla", "1"), ("espera", 2), ("tecla", "2")],
        timers=[(62, ("tecla", "1")), (113, ("tecla", "2")), (2, ("tecla", "f4")), (60, ("tecla", "f3")), (15, ("tecla", "3")),
                (12, ("tecla", "4")), (1800, ("tecla", "f2"))],
    ),
    "pesca": Mode("Pesca", "9", "Cebo (clic der.) → ESPACIO → 3 toques al pez cuando el círculo se pone rosado, en bucle",
                  zps=(1,), jitter=(1.0, 1.0), pesca=True),
    "minar": Mode("Minar", "7", "Busca vetas en el minimapa, va, las pica hasta que se agotan y junta con Z. Arrancá arriba del acantilado",
                  zps=(1,), jitter=(1.0, 1.0), mineria=True),
}

# La tienda (core/tienda.py) no es un modo con tecla: se lanza desde el HUD («Tienda» publica, «Tienda (prueba)» no) o con `python -m tools.tienda`.
TIENDA = Mode("Tienda", "", "Carga la tienda en el canal 1, con sus precios", zps=(1,), jitter=(1.0, 1.0))


RECONECTAR = Mode("Reconectando", "", "Vuelve a entrar tras una desconexión y sigue con lo que hacía", zps=(1,), jitter=(1.0, 1.0))
ESPERAS_RECONEXION = (5, 30, 60, 120, 300)     # s antes de cada intento: si se cortó internet, hay que darle tiempo
RECONEXIONES_POR_HORA = 5


def usa_el_mouse(mode_id: str) -> bool:
    """Los modos que hacen clic: el guardia los frena si el juego pierde el foco."""
    m = MODES.get(mode_id)
    return mode_id == "tienda" or bool(m and (m.radar or m.pesca or m.mineria))


HOTKEYS = {mode.hotkey: mode_id for mode_id, mode in MODES.items()}
STOP_HOTKEY = "0"
# Corta todo, suelta las teclas y anota la causa (se cambia con `guardia.tecla_panico` en config.json).
PANICO_HOTKEY = "pause"
# Guarda una muestra de la pantalla del juego (ver core/samples.py).
SAMPLE_HOTKEY = str(load_config().get("sample_hotkey", "f10")).lower()


def game_hwnd() -> Optional[int]:
    return windows.find_window(GAME_WINDOW) if GAME_WINDOW else None


# Teclas que el bot dejó apretadas: el guardia las suelta si algo se cuelga (ver auto_m2/guardia.py).
_APRETADAS: set = set()
_APRETADAS_LOCK = threading.Lock()


def apretadas() -> set:
    with _APRETADAS_LOCK:
        return set(_APRETADAS)


def key_down(key: str) -> None:
    vigia_mod.marcar_envio()
    with _APRETADAS_LOCK:
        _APRETADAS.add(key)
    if BACKGROUND:
        windows.post_key(game_hwnd(), key, True)
    else:
        keyboard.press(key)


def key_up(key: str) -> None:
    vigia_mod.marcar_envio()
    if BACKGROUND:
        windows.post_key(game_hwnd(), key, False)
    else:
        keyboard.release(key)
    with _APRETADAS_LOCK:
        _APRETADAS.discard(key)


def soltar_todo() -> None:
    """Suelta toda tecla que el bot haya apretado y no soltó (W/A/D/Q/E, espacio...)."""
    for k in apretadas():
        try:
            key_up(k)
        except Exception:
            log.exception("No pude soltar %r", k)


_TURNO = None   # core.turno.Turno de esta instancia (solo con M2_VENTANA_N)


def traer_mi_ventana() -> bool:
    """Con varios clientes: antes de una tecla o un clic, pone al frente SU ventana (el teclado y el mouse son globales:
    sin esto un Esc o un clic caen en la ventana de la otra instancia). Sin M2_VENTANA_N no hace nada."""
    if not os.getenv("M2_VENTANA_N", "").strip().isdigit():
        return True
    hw = game_hwnd()
    if not hw:
        return False
    if windows.foreground_hwnd() != hw:
        windows.bring_to_front(hw)
        time.sleep(0.25)
    return windows.foreground_hwnd() == hw


def foco_para_guardia() -> bool:
    """Para el guardia: con varios clientes, no tener el foco es lo normal mientras otra instancia usa su turno."""
    if _TURNO is not None and _TURNO.activo and not _TURNO.tengo:
        return True
    return game_focused()


def _ultimo_canal() -> int:
    """El canal de la última fila con canal de la minería más reciente (para volver ahí desde «Elegir Servidor»); si no hay, el 1."""
    import csv
    from pathlib import Path
    raiz = Path(BASE_DIR) / "vetas" / "mineria"
    for d in sorted((p for p in raiz.glob("2*") if (p / "eventos.csv").exists()), reverse=True)[:3]:
        try:
            with open(d / "eventos.csv", encoding="utf-8", newline="") as h:
                canales = [r.get("canal", "") for r in csv.DictReader(h)]
        except OSError:
            continue
        for c in reversed(canales):
            if c.startswith("CH") and c[2:].isdigit() and 1 <= int(c[2:]) <= 6:
                return int(c[2:])
    return 1


def game_focused() -> bool:
    if not GAME_WINDOW:
        return True
    if BACKGROUND:  # alcanza con que exista y no este minimizada
        hwnd = game_hwnd()
        return bool(hwnd) and not windows.is_minimized(hwnd)
    if os.getenv("M2_VENTANA_N", "").strip().isdigit():     # varios clientes con el mismo título: tiene que ser LA mía
        if _TURNO is not None and _TURNO.cedido:             # esperando el resultado de minar sin el turno: el otro cliente usa el foco
            return bool(game_hwnd())
        return windows.foreground_hwnd() == game_hwnd()
    if windows.ventana_fija():                               # el bot ya tiene su cliente: tiene que estar adelante ese, no el otro
        return bool(game_hwnd()) and windows.foreground_hwnd() == game_hwnd()
    return windows.title_matches(windows.foreground_title(), GAME_WINDOW)


def juego_adelante() -> Optional[int]:
    """La ventana del juego que está adelante, sea o no la del bot (para las teclas de modo); None si adelante hay otra cosa."""
    if not GAME_WINDOW:
        return None
    fg = windows.foreground_hwnd()
    return fg if fg and windows.window_title(fg).strip().lower() == GAME_WINDOW.strip().lower() else None


class Run:
    """Una activación de un modo. Muere entera cuando se setea `stop`."""

    def __init__(self, mode: Mode, mode_id: Optional[str] = None) -> None:
        self.mode = mode
        self.mode_id = mode_id
        self.stop = threading.Event()
        self.attacks = threading.Event()  # se limpia mientras el bot usa el mouse (auto caza)
        self.attacks.set()
        self.arrancado = threading.Event()  # terminaron las acciones de arranque (prender la autocaza del juego, etc.)


class Bot:
    def __init__(self, send_keys: bool = True, vigia=None) -> None:
        self.vigia = vigia  # None = sin vigilancia (tests); ver auto_m2/vigia.py
        self._diario_actual = None  # el diario de la sesión de minado en curso (core/diario.py)
        self._lock = threading.Lock()  # una secuencia de teclas por vez
        self._mouse_lock = threading.RLock()  # un dueño del mouse por vez (el minero y las órdenes del celular)
        self._run: Optional[Run] = None
        self._send_keys = send_keys
        self._cuentas_lock = threading.Lock()
        self._cola_cuentas: List[str] = []           # cuentas del launcher pedidas desde el celular, en orden (Mateo, 23/12)
        self._cuenta_en_curso: Optional[str] = None
        self._ventana_de_cuenta: Dict[str, int] = {}  # las que abrió el bot: así sabe qué ventana es cada cuenta
        self._cuenta_detalle: Dict[str, str] = {}
        self._ultima_tienda = ""
        self._item_hp_vivo = False                   # el ítem de vida está activo: no se toman pociones (Mateo, 23/12)
        self._tecla_pocion = "f4"
        from core.ataque import Golpes
        self.golpes = Golpes()  # la vida bajando rápido = le pegan (los nombres de los mobs van apagados)

    # -- vigía --------------------------------------------------------------

    def _usuario(self) -> bool:
        """Estás usando el mouse o el teclado: el bot se aparta un rato."""
        return bool(self.vigia and self.vigia.usuario_activo())

    def _hp_key(self) -> Optional[str]:
        cfg = load_config().get("pocion_vida")
        return str(cfg["tecla"]).lower() if isinstance(cfg, dict) and cfg.get("tecla") else None

    def _hp_loop(self, run: Run) -> None:
        """Poción de vida solo cuando la vida baja del umbral (en vez de cada X segundos)."""
        cfg = load_config().get("pocion_vida")
        if not (self.vigia and isinstance(cfg, dict) and cfg.get("tecla")):
            return
        umbral, espera, ultima = float(cfg.get("umbral", 0.5)), float(cfg.get("espera", 4)), 0.0
        umbral_veneno = float(cfg.get("umbral_veneno", umbral))  # envenenado: la vida baja sola, se toma antes
        while not run.stop.wait(0.4):
            hp = self.vigia.hp_actual()
            self.golpes.registrar(hp)
            limite = max(umbral, umbral_veneno) if self.vigia.envenenado() else umbral
            if self._item_hp_vivo:                         # cura el ítem de vida: las pociones esperan a que se termine
                continue
            if hp is not None and hp < limite and time.time() - ultima >= espera:
                ultima = time.time()
                log.info("Vida %.0f %% → poción (%s)%s", hp * 100, cfg["tecla"], " [envenenado]" if limite != umbral else "")
                self._do(run, ("tecla", str(cfg["tecla"]).lower()))

    ITEM_HP_CADA = 1.0          # cada cuánto mira el elixir: con FALTAS (3) seguidas sin verlo, ~3 s y vuelven las rojas

    def _preparar_item_hp(self, run: Run) -> bool:
        """Con `item_hp.activo` en config.json, busca el Elixir del Sol en el inventario del juego del bot (si el inventario está
        cerrado, lo abre con la I). True si está: entonces el modo no toma pociones hasta que se termine (`_item_hp_loop`)."""
        from core import item_hp
        self._item_hp_vivo = False
        self._tecla_pocion = str((load_config().get("pocion_vida") or {}).get("tecla", "f4")).lower()
        if not (self.vigia and (load_config().get("item_hp") or {}).get("activo")):
            return False
        caja = None
        try:                                   # solo mira: el mouse y las teclas esperan a que arranque la autocaza
            caja = item_hp.buscar(self.vigia.capture.capture())
        except Exception:
            log.exception("No pude buscar el ítem de vida")
        if not caja:
            log.info("Ítem de vida: todavía no veo el Elixir del Sol en el inventario; lo sigo buscando.")
            self.vigia.avisar("item_hp", "❤ Todavía no veo el Elixir del Sol en el inventario (página I, abierto): tomo las "
                                         "pociones hasta que lo vea.", cooldown=0)
            return True                                    # `_item_hp_loop` lo sigue buscando
        self._item_hp_vivo = True
        log.info("Ítem de vida a la vista: no tomo pociones (%s) hasta que se termine.", self._tecla_pocion.upper())
        self.vigia.avisar("item_hp", "❤ Uso el Elixir del Sol: no tomo pociones hasta que se termine.", cooldown=0)
        return True

    def _mouse_en(self, punto) -> bool:
        """El mouse está (más o menos) en ese punto de la ventana del juego."""
        import ctypes
        from ctypes import wintypes
        d = self.vigia.reviver().a_pantalla(*punto)
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return bool(d) and abs(pt.x - d[0]) + abs(pt.y - d[1]) <= 8

    def _item_hp_loop(self, run: Run) -> None:
        """Deja el mouse encima del elixir (así su cartel muestra la cantidad restante). Si el inventario se cierra, lo vuelve a
        abrir. Cuando el elixir desaparece del inventario, vuelven las pociones; avisa al celular y apaga la opción en config.json:
        era para esta vez."""
        import ctypes
        from ctypes import wintypes
        from auto_m2 import mouse
        from core import item_hp
        seg, abrio = item_hp.Seguimiento(), float("-inf")
        while not run.arrancado.is_set():      # primero la autocaza (Mateo, 23/12): el mouse le cortaba los clics del arranque
            if run.stop.wait(0.5):
                return
        while not run.stop.wait(self.ITEM_HP_CADA):
            libre = game_focused() and not self._usuario() and run.attacks.is_set()
            try:
                f = self.vigia.capture.capture()
                if seg.caja and item_hp.buscar(f) is None and self._mouse_en(item_hp.encima(seg.caja)) and libre:
                    # con el mouse encima, el cartel del elixir tapa el título «Inventario» (y la flecha, el ícono): parece
                    # cerrado y apretar la I lo cerraba de verdad (23/12). Saco el mouse y vuelvo a mirar.
                    d = self.vigia.reviver().a_pantalla(*item_hp.LEJOS)
                    if d:
                        with self._mouse_lock:
                            mouse.mover(*d)
                    run.stop.wait(0.8)
                    f = self.vigia.capture.capture()
                r = seg.mirar(f)
            except Exception:
                log.exception("No pude mirar el ítem de vida")
                continue
            if r == "esta" and not self._item_hp_vivo:
                self._item_hp_vivo = True
                log.info("Ítem de vida: ahora veo el Elixir del Sol. No tomo pociones (%s) hasta que se termine.",
                         self._tecla_pocion.upper())
                self.vigia.avisar("item_hp", "❤ Ahora sí veo el Elixir del Sol: no tomo pociones hasta que se termine.",
                                  cooldown=0)
            if r == "esta" and seg.caja and libre:
                d = self.vigia.reviver().a_pantalla(*item_hp.encima(seg.caja))
                pt = wintypes.POINT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                if d and abs(pt.x - d[0]) + abs(pt.y - d[1]) > 4:
                    with self._mouse_lock:
                        mouse.mover(*d)
            elif r == "cerrado" and libre and time.time() - abrio >= 3:
                abrio = time.time()
                log.info("Ítem de vida: el inventario está cerrado; lo abro para ver el elixir.")
                self.tocar("i")
            elif r == "otra_pagina" and libre and time.time() - abrio >= 2:
                abrio = time.time()                        # el elixir está en la página I: vuelvo a ella
                c = item_hp.pestana(seg.ultimo, seg.pagina or 0)
                d = self.vigia.reviver().a_pantalla(*c) if c else None
                log.info("Ítem de vida: el inventario está en otra página; vuelvo a la %s.", "I II III IV".split()[seg.pagina or 0])
                if d:
                    with self._mouse_lock:
                        mouse.clic(*d)
            elif r == "terminado" and self._item_hp_vivo:
                self._item_hp_vivo = False
                log.info("Ítem de vida: se terminó. Vuelvo a tomar pociones (%s).", self._tecla_pocion.upper())
                update_config_keys(item_hp={"activo": False})
                self.vigia.avisar("item_hp", f"❤ Se terminó el Elixir del Sol: desde ahora tomo las pociones rojas "
                                             f"({self._tecla_pocion.upper()}) como siempre.", cooldown=0)
                return

    def _veneno_loop(self, run: Run) -> None:
        """Poción de curar veneno mientras se vea el ícono (si hay `curar_veneno.tecla` en config)."""
        cfg = load_config().get("curar_veneno")
        if not (self.vigia and isinstance(cfg, dict) and cfg.get("tecla")):
            return
        espera, ultima = float(cfg.get("espera", 6)), 0.0
        while not run.stop.wait(0.4):
            if self.vigia.envenenado() and time.time() - ultima >= espera:
                ultima = time.time()
                log.info("Envenenado → poción de curar (%s)", cfg["tecla"])
                self._do(run, ("tecla", str(cfg["tecla"]).lower()))

    # -- teclas -------------------------------------------------------------

    def _tap(self, key: str, hold: float = 0.05) -> None:
        if self._send_keys:
            key_down(key)
            time.sleep(hold)
            key_up(key)

    def _release(self, key: str) -> None:
        if self._send_keys:
            key_up(key)

    def _do(self, run: Run, action: Action) -> None:
        kind, arg = action
        if kind == "espera":
            run.stop.wait(float(arg))
            return
        while not game_focused() or self._usuario():  # ni a otra ventana, ni encima de lo que hacés vos
            if run.stop.wait(0.5):
                return
        with self._lock:
            if run.stop.is_set():
                return
            if kind == "tecla":
                if self._item_hp_vivo and str(arg).lower() == self._tecla_pocion:
                    return                                 # la poción cada 2 s de la autocaza, tampoco
                self._tap(str(arg), 0.08)

    # -- loops de una corrida -----------------------------------------------

    def _attack_loop(self, run: Run) -> None:
        mode, space_down = run.mode, False
        try:
            while not run.stop.is_set():
                if run.attacks.is_set() and game_focused() and not self._usuario():
                    if mode.hold_space and not space_down:
                        if self._send_keys:
                            key_down("space")
                        space_down = True
                    self._tap("z", random.uniform(0.03, 0.08))
                    run.stop.wait(1 / random.choice(mode.zps) * random.uniform(*mode.jitter))
                else:
                    if space_down:
                        self._release("space")
                        space_down = False
                    run.stop.wait(0.05)
        finally:
            self._release("space")

    def _timer_loop(self, run: Run, interval: float, action: Action) -> None:
        while not run.stop.wait(interval):
            if action == ("tecla", self._hp_key()) and self.vigia and self.vigia.hp_actual() is not None:
                continue  # esa poción la manda _hp_loop según la vida; el timer queda de respaldo
            self._do(run, action)

    def _autocaza(self, run: Run, tecla: str) -> None:
        """K → Atacar encendido → Empezar (ver auto_m2/revivir.py). Sin Z mientras se usa el mouse."""
        if not self.vigia:
            log.warning("Sin vigía no puedo encender el auto caza")
            return
        run.attacks.clear()
        try:
            rev = self.vigia.reviver()
            ok = rev.traer_juego() and rev.encender_autocaza(tecla)
        except Exception:
            log.exception("Falló el encendido del auto caza")
            ok = False
        finally:
            run.attacks.set()
        self.vigia.avisar("autocaza", "🏹 Auto caza encendido." if ok else
                          "⚠️ No pude encender el auto caza: hacelo vos (K → Atacar → Empezar).",
                          cooldown=0, grave=not ok)

    def _pesca_loop(self, run: Run) -> None:
        """Modo Pesca: core/pescador.py con la pantalla, el mouse y el teclado reales. Sin foco no toca nada."""
        from pathlib import Path
        if not self.vigia:
            log.warning("Sin vigía no puedo leer la pantalla")
            return
        from auto_m2.mouse import clic_derecho, clic_rapido, pulsar as pulsar_mouse, seguir as seguir_mouse
        from core.pescador import Config, Pescador
        cfg = load_config().get("pesca", {})
        cfg = cfg if isinstance(cfg, dict) else {}
        cap, rev = self.vigia.capture, self.vigia.reviver()
        cebo = tuple(int(v) for v in cfg.get("cebo", (775, 294)))
        base = Config()
        conf = Config(**{k: type(getattr(base, k))(cfg[k]) for k in
                         ("espera_ventana", "minijuego_max", "max_fallos", "max_sin_ventana", "entre_toques", "adelanto", "jitter",
                          "tecla_cebo", "atun_dorado", "cebo_pez", "tecla_cebo_alternas", "enfriar_tras_golpe", "espera_cebo", "pausa_ronda")
                         if k in cfg})

        def en_juego(accion, x: int, y: int) -> None:
            for _ in range(25):                           # sin foco el clic caería en otra ventana: se espera (hasta 5 s)
                if (game_focused() and not self._usuario()) or run.stop.is_set():
                    break
                time.sleep(0.2)
            d = rev.a_pantalla(int(x), int(y))
            if d and game_focused() and not run.stop.is_set():
                accion(*d)
            else:
                log.info("Pesca: clic descartado (ventana del juego %s, foco %s, parado %s)", d, game_focused(), run.stop.is_set())

        from core import atun, inventario

        def pez_en_inventario(frame):
            return inventario.pez_pequeno(frame)

        def seguir(x: int, y: int) -> None:
            """El cursor persigue al pez; sin foco no se mueve (el guardia frena)."""
            if game_focused() and not run.stop.is_set():
                d = rev.a_pantalla(int(x), int(y))
                if d:
                    seguir_mouse(*d)
                else:
                    log.info("Pesca: no encuentro la ventana del juego para seguir al pez")

        def pulsar() -> None:
            if game_focused() and not run.stop.is_set():
                pulsar_mouse()

        def tecla(k: str) -> None:
            if game_focused() and not run.stop.is_set():
                key_down(k)
                run.stop.wait(0.08)
                key_up(k)

        def aviso(t: str) -> None:
            log.info("Pesca: %s", t)

        from core.diario import nueva_sesion
        diario = nueva_sesion(str(Path(BASE_DIR) / "pesca" / "sesiones")) if cfg.get("diario", True) else None
        self._diario_actual = diario

        def caso(motivo: str, frame, **ctx) -> None:
            if diario:
                diario.caso(motivo, frame, **ctx)

        def evento(nombre: str, **datos) -> None:
            if diario:
                diario.evento(nombre, **datos)

        p = Pescador(ver=lambda: cap.capture(), clic=lambda x, y: en_juego(clic_rapido, x, y),
                     clic_der=lambda x, y: en_juego(clic_derecho, x, y), tecla=tecla, cebo=cebo,
                     parado=run.stop.is_set, config=conf, dormir=lambda s: run.stop.wait(s), aviso=aviso,
                     evento=evento, caso=caso, seguir=seguir, pulsar=pulsar, buscar_pez=pez_en_inventario, buscar_atun=atun.boton)
        log.info("Pesca prendida · cebo: %s", f"tecla {conf.tecla_cebo.upper()}" if conf.tecla_cebo else f"clic der. en {cebo}")
        res = p.correr()
        log.info("Pesca terminó: %d rondas, %d aciertos, %d perdidas", res.rondas, res.aciertos, res.fallos)
        if res.motivo_parada and not run.stop.is_set():
            self.parar(res.motivo_parada)

    def _mineria_loop(self, run: Run) -> None:
        """Modo Minar: core/minero.py con la pantalla, el mouse y el teclado reales. Sin foco no mira ni toca nada: espera."""
        from dataclasses import fields
        from pathlib import Path
        if not self.vigia:
            log.warning("Sin vigía no puedo leer la pantalla")
            return
        from auto_m2 import mouse
        from core.diario import DiarioMineria
        from core.minero import Config, Minero
        cfg = load_config().get("mineria", {})
        cfg = cfg if isinstance(cfg, dict) else {}
        base = Config()
        cfg = {"ritmo": True, **cfg}                      # `"ritmo": false` en config.json lo apaga
        conf = Config(**{c.name: type(getattr(base, c.name))(cfg[c.name]) for c in fields(Config) if c.name in cfg})
        cap, rev = self.vigia.capture, self.vigia.reviver()
        pausado = [0.0]                                   # s sin foco: no cuentan para los topes

        def listo() -> bool:
            return game_focused() and not run.stop.is_set()

        def ver():
            if not game_focused():
                t0 = time.monotonic()
                soltar_todo()                              # si venía caminando, la W no puede quedar apretada en otra ventana
                while not game_focused() and not run.stop.wait(0.1):
                    pass
                pausado[0] += time.monotonic() - t0
            return cap.capture()

        def en_juego(accion, x: int, y: int) -> None:
            d = rev.a_pantalla(int(x), int(y))
            if d and listo():
                with self._mouse_lock:                     # si el celular está mirando el inventario, espera
                    accion(*d)
            else:
                log.info("Minar: mouse descartado (ventana del juego %s, foco %s)", d, game_focused())

        def tecla(k: str) -> None:
            if listo():
                with self._lock:
                    self._tap(k)

        def reloj() -> float:
            return time.monotonic() - pausado[0]

        def camara_arriba() -> None:
            """F aleja y G sube, las dos con tope: si ya estaba así, no cambia nada."""
            ver()                                          # sin foco, espera
            for k, seg in (("f", 3.0), ("g", 2.0)):
                if listo() and self._send_keys:
                    key_down(k)
                    try:
                        run.stop.wait(seg)
                    finally:
                        key_up(k)

        if self._camara_arriba:
            self._camara_arriba = False
            camara_arriba()
        al_lado, caminante = bool(cfg.get("al_lado", False)), None      # true: ya estás parado junto a la veta, pica esa y termina
        if not al_lado:
            from core.caminante import Caminante
            from core.mapa import Mapa
            mapa = Mapa.cargar(Path(BASE_DIR) / "mapas" / "templo_hwang.json", "templo_hwang")
            caminante = Caminante(ver=ver, apretar=lambda k: key_down(k) if self._send_keys and listo() else None,
                                  soltar=lambda k: self._release(k), mapa=mapa, dormir=lambda s: run.stop.wait(s), reloj=reloj,
                                  foco=listo, aviso=lambda t: log.info("Minar: %s", t))
        diario = nueva_sesion(str(Path(BASE_DIR) / "vetas" / "mineria"), conservar=30, clase=DiarioMineria,
                              dejar=("eventos.csv", "vetas.csv", "resumen.csv"))
        self._diario_actual = diario
        self.golpes.olvidar()
        m = Minero(ver=ver, clic=lambda x, y: en_juego(mouse.clic, x, y), clic_der=lambda x, y: en_juego(mouse.clic_derecho, x, y),
                   tecla=tecla, seguir=lambda x, y: en_juego(mouse.mover, x, y), parado=run.stop.is_set, config=conf,
                   dormir=lambda s: run.stop.wait(s), reloj=reloj, al_lado=al_lado, caminante=caminante,
                   pegan=self.golpes.bajo_ataque, cambiar=lambda n: self._cambiar_o_atender(n, ver, listo, run), evento=diario.evento, caso=diario.caso, ciclo_veta=diario.ciclo_veta,
                   aviso=lambda t: self.vigia.avisar("mineria", f"⛏️ Minar: {t.replace('_', ' ')}.", cooldown=0),
                   muestra_roca=self._muestras_roca())
        log.info("Minar prendido · registro en %s", os.path.dirname(diario.carpeta))
        self._minero_actual = m
        try:
            m.correr()
        except Exception:
            log.exception("Se cortó la minería")
            self.parar("minar: error, ver el log")
            return
        finally:
            self._minero_actual = None
            if caminante:
                caminante.camino.soltar_todo()
        if m.terminado and not run.stop.is_set():
            self.vigia.avisar("mineria", f"⛏️ Minar terminó: {m.terminado.replace('_', ' ')}.", cooldown=0)
            self.stop()

    def _muestras_roca(self):
        """Cuadros con la roca confirmada para entrenar el detector; se apaga con `"muestras_roca": false` en `mineria`."""
        if not load_config().get("mineria", {}).get("muestras_roca", True):
            return lambda *a, **k: None
        if getattr(self, "_muestras", None) is None:
            from core.ia_rocas import Muestras
            self._muestras = Muestras(os.path.join(BASE_DIR, "datasets", "rocas"))     # de BASE_DIR: así los tests no escriben en el real
        return self._muestras

    _cambiando_canal = False

    def _clic_menu(self, x: int, y: int) -> bool:
        """Clic en un botón de la interfaz del juego (x, y del cuadro): se posa, mueve un poco y hace clic, como en el cambio de canal."""
        import ctypes
        from auto_m2.mouse import mover
        d = self.vigia.reviver().a_pantalla(int(x), int(y))
        if not d or not game_focused():
            return False
        mover(*d)
        time.sleep(0.4)
        u = ctypes.windll.user32
        for dx, dy in ((4, 2), (-3, -1), (-2, 1), (1, -2)):        # movimiento relativo que suma 0,0
            u.mouse_event(0x0001, dx, dy, 0, 0)
            time.sleep(0.08)
        time.sleep(0.3)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.15)
        u.mouse_event(0x0004, 0, 0, 0, 0)
        return True

    def _cambiar_o_atender(self, n: int, ver, listo, run: Run):
        """El minero no ve más vetas y va a cambiar de canal: es el tiempo muerto (Mateo, 23/12). Si hay cuentas en cola, frena
        acá, las abre y después vuelve a prender el modo (que arranca cambiando de canal, como iba a hacer)."""
        with self._cuentas_lock:                           # marcada antes de frenar: así el vigía no arranca otro hilo
            atender = bool(self._cola_cuentas) and self._cuenta_en_curso is None and not run.stop.is_set()
            if atender:
                self._cuenta_en_curso = self._cola_cuentas[0]
        if atender:
            log.info("Minar: sin vetas a la vista y hay cuentas para abrir (%s): las abro y sigo.", ", ".join(self._cola_cuentas))
            modo = run.mode_id
            self.stop()
            threading.Thread(target=self._procesar_cuentas, args=(modo,), daemon=True, name="cuentas").start()
            return None
        return self._cambiar_canal(n, ver, listo, run)

    def _cambiar_canal(self, n: int, ver, listo, run: Run, antes_de_jugar=None):
        """Marca que está cambiando de canal (el celular no puede pedir el inventario en medio) y lo cambia."""
        self._cambiando_canal = True
        try:
            return self._cambiar_canal_ya(n, ver, listo, run, antes_de_jugar)
        finally:
            self._cambiando_canal = False

    def _cambiar_canal_ya(self, n: int, ver, listo, run: Run, antes_de_jugar=None):
        """Esc → Salir → CHn → OK → Jugar (core/cambio_canal.py). El canal al que entró, "golpes", "lleno" o None."""
        import ctypes
        from auto_m2.mouse import mover
        from core.cambio_canal import Cambiador, pantalla
        from core.canal import leer_canal
        rev = self.vigia.reviver()
        cam = []                                           # el Cambiador: si ya salió del mundo, termina aunque lo frenen

        def seguir() -> bool:
            return listo() or (bool(cam) and cam[0].comprometido and game_focused())

        def dormir(s: float) -> None:
            if cam and cam[0].comprometido and run.stop.is_set():
                time.sleep(s)                              # con el freno puesto, run.stop.wait ya no espera nada
            else:
                run.stop.wait(s)

        def clic(x: int, y: int) -> None:
            ver()                                          # sin foco, espera
            d = rev.a_pantalla(int(x), int(y))
            if not d or not seguir():
                return
            mover(*d)
            time.sleep(0.4)                                # los botones del menú piden que el mouse se pose antes
            u = ctypes.windll.user32
            for dx, dy in ((4, 2), (-3, -1), (-2, 1), (1, -2)):    # movimiento relativo, como un mouse físico (suma 0,0)
                u.mouse_event(0x0001, dx, dy, 0, 0)
                time.sleep(0.08)
            time.sleep(0.3)
            u.mouse_event(0x0002, 0, 0, 0, 0)
            time.sleep(0.15)
            u.mouse_event(0x0004, 0, 0, 0, 0)

        def tecla(k: str) -> None:
            ver()
            if seguir():
                self.tocar(k)

        self.vigia.cambiando_canal = True                  # el vigía no tiene que frenar todo al ver «Elegir Servidor»
        try:
            c = Cambiador(ver, clic, tecla, lambda t: log.info("%s", t), dormir, cancelar=run.stop.is_set,
                          golpeado=self.golpes.bajo_ataque, antes_de_jugar=antes_de_jugar)
            cam.append(c)
            if c.cambiar(n):
                return leer_canal(ver()) or n              # manda lo que dice el cartel
            if c.lleno:
                return "lleno"
            if c.sesion:                                   # ya le dio OK y reintentó (INTENTOS_SESION); probar otro canal no sirve
                self.parar("no se pudo abrir el cliente tras reintentar: hay que abrir el lanzador e iniciar sesión a mano")
                return None
            if not run.stop.is_set() and self._diario_actual is not None:
                f = ver()
                self._diario_actual.caso("canal_fallo", f, canal=n, razon=c.motivo,
                                         **{k: round(pantalla(f, k), 2) for k in ("mundo", "menu", "servidores", "personajes", "lleno", "sesion")})
            return "golpes" if c.por_golpes else None
        finally:
            self.vigia.cambiando_canal = False

    # -- reconexión ----------------------------------------------------------

    def reconectar(self, modo_id: str) -> bool:
        """Se cortó la conexión con `modo_id` andando: vuelve a entrar (mismo canal y personaje) y lo prende de nuevo. Se frena como
        cualquier modo (0, Pause)."""
        ahora = time.time()
        self._reconexiones = [t for t in getattr(self, "_reconexiones", []) if ahora - t < 3600] + [ahora]
        if len(self._reconexiones) > RECONEXIONES_POR_HORA:
            self.vigia.avisar("reconexion", f"🔌 Se desconectó más de {RECONEXIONES_POR_HORA} veces en una hora: no reconecto más.",
                              cooldown=0, grave=True)
            return False
        canal = getattr(getattr(self, "_minero_actual", None), "canal", None)
        self.stop()
        run = self._run = Run(RECONECTAR, "reconectar")
        self.vigia.cambiando_canal = True                  # «Elegir Servidor» es esperado: el vigía no tiene que frenar esto
        threading.Thread(target=self._reconectar_loop, args=(run, modo_id, canal if canal in range(1, 7) else _ultimo_canal()),
                         daemon=True).start()
        return True

    def _reconectar_loop(self, run: Run, modo_id: str, canal: int) -> None:
        motivo, entro = "", None
        try:
            for n, espera in enumerate(ESPERAS_RECONEXION, 1):
                log.info("Reconexión: intento %d de %d en %d s.", n, len(ESPERAS_RECONEXION), espera)
                if run.stop.wait(espera):
                    return
                entro, motivo, seguir = self._volver_a_entrar(run, canal)
                if run.stop.is_set():
                    return
                if entro or not seguir:
                    break
                log.info("Reconexión: %s", motivo)
        except Exception as e:
            log.exception("Falló la reconexión")
            motivo = f"error: {e}"
        finally:
            frenado = run.stop.is_set()
            self.vigia.cambiando_canal = False
            run.stop.set()
            if self._run is run:
                self._run = None
        if frenado:
            return
        if not entro:
            self.vigia.avisar("reconexion", f"🔌 No pude reconectar: {motivo}", cooldown=0, grave=True)
            return
        self._camara_arriba = True                         # al volver a entrar la cámara es la del juego
        self.toggle(modo_id)
        self.vigia.avisar("reconexion", f"🔌 Me reconecté ({entro}) y sigo con {MODES[modo_id].name}.", cooldown=0)

    def _volver_a_entrar(self, run: Run, canal: int) -> Tuple[Optional[str], str, bool]:
        """Un intento. (dónde entró o None, por qué no, ¿vale la pena otro intento?)."""
        from core.cambio_canal import JUGAR, UMBRAL, Cambiador, _Cancelado, es_mundo, pantalla
        if not self.vigia.reviver().traer_juego():
            return None, "no pude traer el juego al frente.", True
        foto = self.vigia.capture.capture
        c = Cambiador(foto, self._clic_menu, self.tocar, lambda t: log.info("%s", t), run.stop.wait, cancelar=run.stop.is_set)
        try:
            with self._mouse_lock:
                f = foto()
                if pantalla(f, "personajes") >= UMBRAL:
                    c.clic(*JUGAR)
                    return ("mismo canal", "", True) if c.esperar_mundo(60) else (None, "no terminó de cargar el mundo.", True)
                if not any(pantalla(f, k) >= UMBRAL for k in ("servidores", "lleno", "sesion", "cancelar")):
                    if es_mundo(f):
                        return None, "ya volvieron a entrar a mano: no toco nada.", False
                    return None, "no reconozco la pantalla.", True
                for n in [canal] + [k for k in range(1, 7) if k != canal]:
                    if c._entrar(n):
                        return f"CH{n}", "", True
                    if not c.lleno:
                        break
        except _Cancelado:
            return None, "lo frenaron.", False
        return None, c.motivo, not c.sesion

    # -- tienda (core/tienda.py) --------------------------------------------

    _escribio = float("-inf")           # hasta cuándo las teclas 7, 8, 9 y 0 son texto del bot y no órdenes

    def escribiendo(self) -> bool:
        """El bot está escribiendo un precio: el 8 y el 9 también prenden modos y el 0 frena, y no tienen que hacerlo."""
        return time.time() < self._escribio

    def _escribir(self, texto: str, run: Run) -> None:
        try:
            for c in texto:
                if run.stop.is_set() or not game_focused():
                    return
                self._escribio = time.time() + 1.0
                self.tocar("space" if c == " " else c)
                time.sleep(random.uniform(0.05, 0.11))
        finally:
            self._escribio = time.time() + 1.0

    tienda_publica = False

    def tienda(self, publicar: bool = False, ventana: Optional[int] = None) -> str:
        """Arma la tienda en un hilo. Sin `publicar=True` se detiene antes del OK que la publica. `ventana`: la cuenta de la
        tienda recién abierta desde el launcher."""
        if self.active:
            raise Rechazo(f"está prendido «{self.active}»: frenalo primero")
        if self._cambiando_canal or not self.vigia:
            raise Rechazo("ahora no: está cambiando de canal")
        self._tomar_ventana(ventana)
        self.tienda_publica = publicar is True             # para pintar la fila que corresponde en el HUD
        run = self._run = Run(TIENDA, "tienda")
        self.vigia.cambiando_canal = True                  # arranca en «Elegir Servidor»: el vigía no tiene que tomarlo por desconexión
        log.info("Tienda: arranco (%s).", "PUBLICA al final" if publicar is True else "prueba, sin publicar")
        threading.Thread(target=self._tienda_loop, args=(run, publicar is True), daemon=True).start()
        return "arrancó la tienda " + ("y la PUBLICA al final" if publicar is True else "en prueba: no la publica")

    def _tienda_loop(self, run: Run, publicar: bool) -> None:
        from core.tienda import Frenado, Problema
        texto, grave = "", True
        try:
            with self._mouse_lock:
                texto, grave = self._armar_tienda(run, publicar), False
        except Frenado:
            texto = "la frenaron o el juego perdió el foco; quedó como estaba, sin publicar"
        except Problema as e:
            texto = f"frené: {e}"
            try:
                self.vigia.guardar_captura(self.vigia.capture.capture(), "tienda")
            except Exception:
                log.exception("No pude guardar la captura de la tienda")
        except Exception as e:
            log.exception("Falló la tienda")
            texto = f"error: {e}"
        finally:
            self.vigia.cambiando_canal = False
            soltar_todo()
            run.stop.set()
            if self._run is run:
                self._run = None
            self._ultima_tienda = texto
            self.vigia.avisar("tienda", f"🛒 Tienda: {texto}.", cooldown=0, grave=grave)

    def _armar_tienda(self, run: Run, publicar: bool) -> str:
        from auto_m2 import mouse
        from core.tienda import Problema, Tendero
        rev = self.vigia.reviver()
        if not rev.traer_juego():
            raise Problema("no pude traer el juego al frente")
        foto = self.vigia.capture.capture

        def en_pantalla(p) -> Tuple[int, int]:
            d = rev.a_pantalla(int(p[0]), int(p[1]))
            if not d:
                raise Problema("no encuentro la ventana del juego")
            return d

        def clic(x: int, y: int) -> None:
            if not self._clic_menu(x, y):
                raise Problema("no pude hacer clic: el juego perdió el foco")

        self._llegar_a_la_tienda(run, foto, clic)
        self.vigia.cambiando_canal = False
        t = Tendero(foto, clic, lambda x, y: mouse.clic_derecho(*en_pantalla((x, y))),
                    lambda a, b: mouse.arrastrar(en_pantalla(a), en_pantalla(b)), lambda x, y: mouse.mover(*en_pantalla((x, y))),
                    self.tocar, lambda s: self._escribir(s, run), lambda s: log.info("%s", s), run.stop.wait,
                    frenado=lambda: run.stop.is_set() or not game_focused(), publicar=publicar)
        return t.armar()

    def _llegar_a_la_tienda(self, run: Run, foto, clic) -> None:
        """Deja a hutchyStore en el mundo, en el canal 1, desde la selección de canales, la de personajes o el mundo."""
        from core import ventanas
        from core.cambio_canal import JUGAR, UMBRAL, es_mundo, pantalla
        from core.canal import leer_canal
        from core.tienda import Frenado, Problema, elegir_personaje

        def listo() -> bool:
            return not run.stop.is_set() and game_focused()

        def ver():
            while not game_focused() and not run.stop.wait(0.3):
                pass
            return foto()

        def personaje() -> bool:
            return elegir_personaje(foto, clic, run.stop.wait)

        f = foto()
        if pantalla(f, "personajes") >= UMBRAL:
            if not personaje():
                raise Problema("no encuentro a hutchyStore en «Seleccionar personaje»")
            clic(*JUGAR)
            fin = time.time() + 60
            while not es_mundo(foto()):
                if not listo():
                    raise Frenado()
                if time.time() >= fin:
                    raise Problema("no terminó de cargar el mundo")
                run.stop.wait(0.5)
            run.stop.wait(2.0)
        for nombre in ("inventario", "equipamiento"):      # tapan el cartel del canal
            c = ventanas.cruz(foto(), nombre)
            if c:
                clic(*c)
                run.stop.wait(0.6)
        if not listo():
            raise Frenado()
        f = foto()
        if leer_canal(f) == 1:
            return
        if not any(pantalla(f, k) >= UMBRAL for k in ("servidores", "lleno", "sesion")) and not es_mundo(f):
            raise Problema("no reconozco la pantalla: dejá el juego en «Elegir Servidor» o adentro, con las ventanas cerradas")
        r = self._cambiar_canal(1, ver, listo, run, personaje)
        if run.stop.is_set():
            raise Frenado()
        if r != 1:
            raise Problema("el canal 1 está lleno" if r == "lleno" else "no pude entrar al canal 1 con hutchyStore")

    def _start_actions(self, run: Run) -> None:
        try:
            for action in run.mode.on_start:
                if run.stop.is_set():
                    return
                if action[0] == "autocaza":  # fuera de _do: usa el mouse y toca teclas por su cuenta
                    self._autocaza(run, str(action[1]))
                else:
                    self._do(run, action)
        finally:
            run.arrancado.set()

    # -- API pública --------------------------------------------------------

    @property
    def active(self) -> Optional[str]:
        return self._run.mode.name if self._run and not self._run.stop.is_set() else None

    @property
    def active_id(self) -> Optional[str]:
        return self._run.mode_id if self._run and not self._run.stop.is_set() else None

    def tocar(self, key: str) -> None:
        """Aprieta una tecla suelta (la usa el revivir para la «k» del auto caza)."""
        with self._lock:
            self._tap(key, 0.08)

    _camara_arriba = False
    FRENO_RESPETA_S = 120.0     # un freno manual reciente gana sobre el revivir (que tarda ~15 s en volver)

    def frenado_hace_poco(self) -> bool:
        return time.time() - getattr(self, "_frenado_en", float("-inf")) < self.FRENO_RESPETA_S

    def reanudar(self, mode_id: str) -> bool:
        """Prende el modo si no hay ninguno andando (a diferencia de `toggle`, nunca lo apaga). Si alguien lo frenó a
        mano mientras estaba muerto, no lo retoma: el revivir volvía a minar después de un «apagar» (3060, 11/12)."""
        if mode_id == "tienda":                            # la tienda no se retoma sola
            return False
        if self.frenado_hace_poco():
            log.info("Revivido, pero lo frenaron a mano hace poco: no retomo el modo.")
            return False
        if mode_id in MODES and MODES[mode_id].mineria:
            if load_config().get("mineria", {}).get("al_lado", False):
                log.info("Revivido, pero con `al_lado` Minar no camina: no retomo el modo.")
                return False
            self._camara_arriba = True                     # por si al revivir la cámara vuelve a la del juego
        if not self.active:
            self.toggle(mode_id)
        return True

    def _tomar_ventana(self, ventana: Optional[int] = None) -> None:
        """Al prender un modo, fija el cliente del juego que va a manejar (core/windows.py, `fijar_ventana`): `ventana` si se apretó
        la tecla en uno; si no, el que ya tenía; y si no tenía, el que encuentre. Si el que tenía se cerró, no agarra otro (Mateo,
        22/12: con la tienda en el otro cliente, sería tocar la tienda)."""
        if not GAME_WINDOW:
            return
        if ventana:
            windows.fijar_ventana(ventana, GAME_WINDOW)
        elif windows.ventana_fija_cerrada():
            raise Rechazo("se cerró el juego que manejaba; abrilo y prendé el modo con su tecla desde esa ventana")
        elif not windows.ventana_fija_viva():
            h = windows.find_window(GAME_WINDOW)
            if h:
                windows.fijar_ventana(h, GAME_WINDOW)

    def tecla_modo(self, mode_id: str) -> None:
        """7/8/9 apretado en un cliente del juego. Con un modo andando solo cuenta en el cliente del bot (las teclas del otro lo
        frenaban); sin modo andando, el modo se prende en el cliente donde se apretó."""
        if os.getenv("M2_VENTANA_N", "").strip().isdigit():  # dos bots, uno por cliente: cada uno con el suyo, como antes
            if game_focused() and not self.escribiendo():
                self.toggle(mode_id)
            return
        fg = juego_adelante()
        if not fg or self.escribiendo():
            return
        if self.active and windows.ventana_fija() and fg != windows.ventana_fija():
            return
        self.toggle(mode_id, ventana=fg)

    def toggle(self, mode_id: str, ventana: Optional[int] = None) -> None:
        """Prende el modo; si ya estaba prendido, lo apaga. `ventana`: el cliente del juego donde se apretó la tecla."""
        if not MODES[mode_id].listo:  # no se toca lo que esté andando
            log.info("%s todavía no está armado", MODES[mode_id].name)
            if self.vigia:
                self.vigia.avisar("modo", f"{MODES[mode_id].name} todavía no está armado.", cooldown=5)
            return
        if self.active == MODES[mode_id].name:
            self.frenar()
            return
        if self._cuenta_en_curso:
            log.info("No prendo %s: estoy abriendo la cuenta «%s»", MODES[mode_id].name, self._cuenta_en_curso)
            if self.vigia:
                self.vigia.avisar("cuenta", f"🎮 Estoy abriendo «{self._cuenta_en_curso}»: {MODES[mode_id].name} después.", cooldown=5)
            return
        try:
            self._tomar_ventana(ventana)
        except Rechazo as e:
            log.info("No prendo %s: %s", MODES[mode_id].name, e)
            if self.vigia:
                self.vigia.avisar("juego_cerrado", f"🛑 No prendo {MODES[mode_id].name}: {e}.", cooldown=5)
            return
        self.stop()
        run = self._run = Run(MODES[mode_id], mode_id)
        log.info("%s activado", run.mode.name)
        if run.mode.pesca:
            threads = [lambda: self._pesca_loop(run), lambda: self._hp_loop(run)]
        elif run.mode.mineria:
            threads = [lambda: self._mineria_loop(run), lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
        else:
            threads = [lambda: self._attack_loop(run), lambda: self._start_actions(run),
                       lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
            threads += [lambda i=i, a=a: self._timer_loop(run, i, a) for i, a in run.mode.timers]
        self._item_hp_vivo = False
        if not run.mode.pesca and not run.mode.mineria and self._preparar_item_hp(run):
            threads.append(lambda: self._item_hp_loop(run))
        for target in threads:
            threading.Thread(target=target, daemon=True).start()

    def frenar(self) -> None:
        """Freno manual (tecla 0, botón del HUD o volver a apretar el modo): además del bot,
        detiene el auto caza del juego, que si no sigue caminando y atacando solo."""
        run = self._run
        activo = run.mode if run and not run.stop.is_set() else None
        self._frenado_en = time.time()
        if activo:
            log.info("Freno manual: tecla %s, botón del HUD o volver a apretar el modo (no fue la guardia ni el vigía).", STOP_HOTKEY)
        self.stop()
        tecla = next((str(a[1]) for a in activo.on_start if a[0] == "autocaza"), None) if activo else None
        if tecla and self.vigia and load_config().get("detener_autocaza_al_frenar", True):
            threading.Thread(target=self._detener_autocaza, args=(tecla,), daemon=True).start()

    def _detener_autocaza(self, tecla: str) -> None:
        try:
            rev = self.vigia.reviver()
            ok = rev.traer_juego() and rev.detener_autocaza(tecla)
        except Exception:
            log.exception("Falló el apagado del auto caza")
            ok = False
        self.vigia.avisar("autocaza", "🛑 Auto caza detenido." if ok else
                          "⚠️ No pude detener el auto caza: hacelo vos (K → Detener).", cooldown=0, grave=not ok)

    def stop(self) -> None:
        run = self._run
        if run and not run.stop.is_set():
            run.stop.set()
            log.info("%s desactivado", run.mode.name)
        self._run = None
        self._release("space")

    def manejadores_de_control(self) -> dict:
        """Las únicas órdenes que acepta `auto_m2/control.py`. Todas pasan por el bot: foco, guardia y pánico siguen valiendo."""
        from auto_m2.mouse import mover

        def avisar(t: str) -> None:
            log.info("Control: %s", t)

        def reposo() -> None:
            destino = self.vigia.reviver().a_pantalla(400, 330)
            if destino and game_focused():
                mover(*destino)

        def estado(_a):
            hp = self.vigia.hp_actual() if self.vigia else None
            r = {"modo": self.active, "foco": game_focused(), "teclas_apretadas": sorted(apretadas()), "vida": hp,
                 "ventana": str(windows.ventana_fija()) if windows.ventana_fija() else None,      # su cliente, para el celular
                 "ventana_cerrada": windows.ventana_fija_cerrada(), "cuentas": self.estado_cuentas(),
                 "ventanas_cuentas": {str(h): n for n, h in self._ventana_de_cuenta.items() if windows.existe(h)}}
            try:                                           # en qué pantalla está el juego (para el celular)
                from core.cambio_canal import UMBRAL, pantalla
                f = self.vigia.capture.capture()
                r["pantalla"] = next((k for k in ("mundo", "personajes", "servidores") if pantalla(f, k) >= UMBRAL), None)
            except Exception:
                r["pantalla"] = None
            return r

        def prender(a):
            if a not in MODES or not MODES[a].listo:
                raise ValueError(f"modo desconocido o sin armar: {a!r}")
            if self.active_id != a:
                self._tomar_ventana()                      # si se cerró su juego, el celular recibe el porqué
                self.toggle(a)
            return f"{MODES[a].name} prendido"

        def apagar(_a):
            self.frenar()
            return "frenado"

        def panico(_a):
            self.panico()
            return "pánico"

        def captura(_a):
            import cv2
            os.makedirs(os.path.join(BASE_DIR, "control"), exist_ok=True)
            ruta = os.path.join(BASE_DIR, "control", "captura.png")
            cv2.imwrite(ruta, self.vigia.capture.capture())
            return ruta

        def inventario(_a):
            if not self.vigia.reviver().traer_juego():
                return "no pude traer el juego al frente"
            self.tocar("i")
            return "apreté i"

        def ver_inventario(a):
            """El inventario de la ventana del bot, o de `a` (otra ventana del juego, la que se está mirando en el celular: la de
            la tienda, Mateo 22/12). Para la otra, el bot tiene que estar quieto: le presta su lugar a esa ventana mientras dura."""
            ventana = int(a) if a and str(a).isdigit() else None
            if not ventana or not GAME_WINDOW or ventana == windows.ventana_fija():
                return abrir_inventario()
            if windows.window_title(ventana).strip().lower() != GAME_WINDOW.strip().lower():
                raise Rechazo("esa ventana del juego ya no está abierta")
            if self.active or self._run is not None or self._cambiando_canal:
                que = self.active or (self._run.mode_id if self._run else "un cambio de canal")
                raise Rechazo(f"el bot está con «{que}» en su juego: frenalo para mirar el inventario de esta ventana")
            with windows.prestar_ventana(ventana, GAME_WINDOW):
                return abrir_inventario()

        def abrir_inventario():
            """Abre el inventario, cierra la ventana de equipamiento de arriba (con el mouse encima de un ítem su cartel tapaba
            todo, Mateo 15/12), corre el mouse a un lugar vacío, fotografía el panel y lo cierra. Tiene el mouse todo ese rato: el
            minero espera para hacer clic, y no le cierra la ventana. Con la tienda publicada lo deja abierto: así se ve, en el
            juego y en el celular, lo que queda sin vender."""
            import cv2
            from core import tienda, ventanas
            from core.canal import leer_canal
            f0 = self.vigia.capture.capture()
            publicada = f0 is not None and tienda.ya_publicada(f0)
            if self._cambiando_canal or (not publicada and leer_canal(f0) is None):
                raise Rechazo("ahora no: está cambiando de canal o no está en el juego; probá en unos segundos")
            if not self.vigia.reviver().traer_juego():
                raise RuntimeError("no pude traer el juego al frente")
            m = getattr(self, "_minero_actual", None)
            foto = self.vigia.capture.capture

            def esperar(nombre: str, abierta: bool) -> bool:
                for _ in range(8):
                    time.sleep(0.25)
                    if ventanas.abierta(foto(), nombre) == abierta:
                        return True
                return False

            with self._mouse_lock:
                if m:
                    m.pausar_ventana(15.0)
                try:
                    reposo()                               # 15/12 08:34: el mouse quedó sobre el equipamiento, el cartel del ítem tapó
                    time.sleep(0.3)                        # el título del inventario y la I se apretó 3 veces (abre, cierra, abre)
                    for _ in range(3):                     # a veces el juego no toma la I (15/12 02:06, picando): otra vez
                        if ventanas.abierta(foto(), "inventario") or ventanas.abierta(foto(), "equipamiento"):
                            break                          # la I abre las dos: con una a la vista, el inventario está
                        self.tocar("i")
                        if esperar("inventario", True) or ventanas.abierta(foto(), "equipamiento"):
                            break
                    else:
                        cv2.imwrite(os.path.join(BASE_DIR, "control", "inventario_fallo.png"), foto())
                        raise RuntimeError("no se abrió el inventario (probá de nuevo)")
                    c = ventanas.cruz(foto(), "equipamiento")
                    if c:
                        self._clic_menu(*c)
                        esperar("equipamiento", False)
                    reposo()                               # el mouse encima de un ítem tapa el inventario con su cartel
                    time.sleep(0.5)
                    f = foto()
                    cv2.imwrite(os.path.join(BASE_DIR, "control", "inventario_pantalla.png"), f)
                    recorte = ventanas.recorte_inventario(f)
                    ruta = os.path.join(BASE_DIR, "control", "inventario.png")
                    cv2.imwrite(ruta, recorte if recorte is not None else f)
                finally:
                    cerrar = ("equipamiento",) if publicada else ("inventario", "equipamiento")
                    for nombre in cerrar:                                  # cerrar por la cruz: la I abre las dos de nuevo
                        c = ventanas.cruz(foto(), nombre)
                        if c:
                            self._clic_menu(*c)
                            esperar(nombre, False)
                    if m:
                        m.pausar_ventana(0.0)
            return ruta

        def jugar(_a):
            """Si el juego quedó en «Seleccionar personaje» o en «Elegir Servidor» (un cambio de canal cortado a la mitad), vuelve al
            mundo: aprieta «Jugar», o elige el último canal en que estuvo (si está lleno, el siguiente) y entra. En cualquier otra
            pantalla no hace nada."""
            from core.cambio_canal import JUGAR, UMBRAL, Cambiador, pantalla
            foto = self.vigia.capture.capture
            f = foto()
            servidores = pantalla(f, "servidores") >= UMBRAL or pantalla(f, "lleno") >= UMBRAL
            if not servidores and pantalla(f, "personajes") < UMBRAL:
                return "no está en «Seleccionar personaje» ni en «Elegir Servidor»: no hago nada"
            rev = self.vigia.reviver()
            if not rev.traer_juego():
                raise RuntimeError("no pude traer el juego al frente")
            if servidores:
                ultimo = _ultimo_canal()
                c = Cambiador(foto, lambda x, y: self._clic_menu(x, y), self.tocar, lambda t: log.info("%s", t))
                self.vigia.cambiando_canal = True
                try:
                    with self._mouse_lock:
                        for n in [ultimo] + [k for k in range(1, 7) if k != ultimo]:
                            if c._entrar(n):
                                return f"entré al CH{n}"
                            if not c.lleno:
                                break
                finally:
                    self.vigia.cambiando_canal = False
                raise RuntimeError(c.motivo.rstrip(".") or "no pude entrar")
            with self._mouse_lock:
                if not self._clic_menu(*JUGAR):
                    raise RuntimeError("no encuentro el botón")
            fin = time.time() + 60
            while time.time() < fin:
                time.sleep(1.0)
                if pantalla(foto(), "mundo") >= UMBRAL:
                    return "entré al juego"
            return "apreté «Jugar» pero el mundo no terminó de cargar"

        def salir(_a):
            """Cierra el bot entero (suelta las teclas y frena antes). Sin esto, un bot abierto como administrador no se puede cerrar desde afuera."""
            def cerrar():
                time.sleep(0.5)                      # deja escribir la respuesta
                self.stop()
                soltar_todo()
                os._exit(0)
            threading.Thread(target=cerrar, daemon=True).start()
            return "cerrando"

        def tienda(a):
            """`prueba` (o nada) carga todo y no publica; para publicar hay que pedir `publicar`, con todas las letras."""
            if a not in (None, "prueba", "publicar"):
                raise ValueError(f"tienda: «prueba» o «publicar», no {a!r}")
            if self._cuenta_en_curso:
                raise Rechazo(f"estoy abriendo la cuenta «{self._cuenta_en_curso}»: probá cuando termine")
            return self.tienda(publicar=a == "publicar")

        def abrir_cuenta(a):
            return self.pedir_cuenta(str(a or ""))

        return {"salir": salir, "tienda": tienda, "estado": estado, "prender": prender, "apagar": apagar, "panico": panico, "captura": captura,
                "inventario": inventario, "ver_inventario": ver_inventario,
                "jugar": jugar, "abrir_cuenta": abrir_cuenta}

    # -- cuentas del launcher (Mateo, 23/12: «abrí tal cuenta» desde el celular) ----------------------------------------------

    def _cuenta(self, nombre: str) -> Dict[str, Any]:
        c = next((c for c in cuentas_conocidas() if str(c.get("nombre", "")).lower() == nombre.strip().lower()), None)
        if not c:
            raise Rechazo(f"no conozco la cuenta «{nombre}»")
        return c

    def pedir_cuenta(self, nombre: str) -> str:
        """Pone la cuenta en la cola. Con el bot quieto la abre ya; minando, cuando el minero no vea vetas; con otro modo, cuando
        termine (lo mira el vigía)."""
        c = self._cuenta(nombre)
        n = c["nombre"]
        with self._cuentas_lock:
            if n in self._cola_cuentas or self._cuenta_en_curso == n:
                return f"«{n}» ya está en camino"
            h = self._ventana_de_cuenta.get(n)
            if h and windows.existe(h):
                return f"«{n}» ya está abierta"
            self._cola_cuentas.append(n)
            self._cuenta_detalle[n] = "en cola"
        if self.atender_cuentas():
            return f"abriendo «{n}»"
        if self._run is not None and self._run.mode.mineria:
            return f"en cola: «{n}» se abre cuando el minero no vea más vetas"
        que = self.active or (self._run.mode_id if self._run else "un cambio de canal")
        return f"en cola: «{n}» se abre cuando termine «{que}»"

    def atender_cuentas(self) -> bool:
        """Si hay cuentas en cola y el bot está quieto, las abre en un hilo. True si arrancó."""
        with self._cuentas_lock:
            if not self._cola_cuentas or self._cuenta_en_curso or self._run is not None or self._cambiando_canal or not self.vigia:
                return False
            self._cuenta_en_curso = self._cola_cuentas[0]
        threading.Thread(target=self._procesar_cuentas, args=(None,), daemon=True, name="cuentas").start()
        return True

    def estado_cuentas(self) -> List[Dict[str, Any]]:
        r = []
        for c in cuentas_conocidas():
            n = c["nombre"]
            h = self._ventana_de_cuenta.get(n)
            estado = ("abriendo" if self._cuenta_en_curso == n else "en_cola" if n in self._cola_cuentas
                      else "abierta" if h and windows.existe(h) else "")
            r.append({"nombre": n, "rol": c.get("rol", ""), "estado": estado, "detalle": self._cuenta_detalle.get(n, "")})
        return r

    def _procesar_cuentas(self, reanudar: Optional[str]) -> None:
        """Abre las cuentas de la cola de a una. `reanudar`: el modo que se frenó para hacerlo (Minar), que vuelve a prenderse en
        la ventana que tenía."""
        previa = windows.ventana_fija()
        try:
            while True:
                with self._cuentas_lock:
                    if not self._cola_cuentas:
                        break
                    n = self._cola_cuentas.pop(0)
                    self._cuenta_en_curso = n
                    self._cuenta_detalle[n] = "abriendo"
                grave = True
                try:
                    texto, grave = self._abrir_cuenta(n), False
                except (Rechazo, RuntimeError) as e:
                    texto = f"frené: {e}"
                except Exception as e:
                    from core.launcher import Problema
                    if not isinstance(e, Problema):
                        log.exception("Falló abrir la cuenta %s", n)
                    texto = f"frené: {e}"
                self._cuenta_detalle[n] = texto
                log.info("Cuenta %s: %s", n, texto)
                self.vigia.avisar("cuenta", f"🎮 Cuenta «{n}»: {texto}.", cooldown=0, grave=grave)
        finally:
            with self._cuentas_lock:
                self._cuenta_en_curso = None
            self.vigia.cambiando_canal = False
        if reanudar:
            if previa and windows.existe(previa):
                windows.bring_to_front(previa)
                time.sleep(1.0)
            log.info("Cuentas listas: vuelvo a %s.", MODES[reanudar].name if reanudar in MODES else reanudar)
            self.reanudar(reanudar)

    def _abrir_cuenta(self, nombre: str) -> str:
        """Launcher → jugar en esa cuenta → espera su ventana → la acomoda → entra al juego. La de la tienda, además, arma la
        tienda y la publica (primero la tienda, Mateo 23/12). El bot vuelve después a la ventana que tenía."""
        from auto_m2 import clientes
        c = self._cuenta(nombre)
        antes = set(clientes.ventanas_del_juego(GAME_WINDOW))
        r = self._lanzador().abrir(c["nombre"])
        if r == "ya_abierta":
            return "ya estaba abierta en el launcher (no sé cuál de las ventanas es)"
        h = self._esperar_ventana_nueva(antes, ESPERA_VENTANA_NUEVA)
        if not h:
            raise RuntimeError("apreté jugar en el launcher pero no apareció la ventana del juego")
        self._ventana_de_cuenta[c["nombre"]] = h
        x, y = c.get("pos") or POS_SIN_LUGAR
        windows.mover(h, int(x), int(y))
        windows.bring_to_front(h)
        self.vigia.cambiando_canal = True                  # «Elegir Servidor» es lo esperado: no es una desconexión
        with windows.prestar_ventana(h, GAME_WINDOW):
            if not self._esperar_pantalla(("servidores", "personajes", "lleno"), ESPERA_SERVIDORES):
                raise RuntimeError("el juego abrió pero no llegó a «Elegir Servidor»")
            windows.mover(h, int(x), int(y))               # por si el juego se acomodó solo al terminar la intro
            windows.bring_to_front(h)
            if c.get("rol") == "tienda":
                self.vigia.cambiando_canal = False
                self.tienda(publicar=True, ventana=h)
                fin = time.time() + 15 * 60
                while self._run is not None and time.time() < fin:
                    time.sleep(1.0)
                return f"abierta; tienda: {self._ultima_tienda}"
            texto = self.manejadores_de_control()["jugar"](None)
            return f"abierta y {texto}"

    def _lanzador(self):
        """El Gameforge Client, al frente y listo para leer. Si está cerrado lo abre (como usuario común, con explorer)."""
        import subprocess
        from auto_m2 import clientes, mouse
        from core import launcher

        def buscar() -> Optional[int]:
            return next((h for h, t in windows.list_windows() if t.strip() == launcher.TITULO), None)

        h = buscar()
        if not h:
            log.info("Abro el launcher de Gameforge.")
            subprocess.Popen(["explorer.exe", launcher.PROTOCOLO])
            fin = time.time() + 60
            while not h and time.time() < fin:
                time.sleep(2.0)
                h = buscar()
            if not h:
                raise RuntimeError("abrí el launcher de Gameforge pero no aparece su ventana")
            time.sleep(5.0)
        windows.bring_to_front(h)
        time.sleep(0.5)

        def capturar():
            rect = windows.client_rect(h)
            if rect and windows.visible_fraction(h, rect) < 0.9:
                windows.bring_to_front(h)
                time.sleep(0.4)
            return clientes._captura(rect) if rect else None

        def clic(x: int, y: int) -> None:
            rect = windows.client_rect(h)
            if not rect:
                raise launcher.Problema("se cerró o se minimizó el launcher")
            with self._mouse_lock:
                mouse.clic(rect["left"] + int(x), rect["top"] + int(y))

        return launcher.Lanzador(capturar, clic, aviso=lambda t: log.info("%s", t))

    def _esperar_ventana_nueva(self, antes, tope: float) -> Optional[int]:
        from auto_m2 import clientes
        fin = time.time() + tope
        while time.time() < fin:
            nuevas = [h for h in clientes.ventanas_del_juego(GAME_WINDOW) if h not in antes]
            if nuevas:
                return nuevas[0]
            time.sleep(1.0)
        return None

    def _esperar_pantalla(self, nombres, tope: float) -> bool:
        from core.cambio_canal import UMBRAL, pantalla
        fin = time.time() + tope
        while time.time() < fin:
            try:
                f = self.vigia.capture.capture()
                if f is not None and any(pantalla(f, n) >= UMBRAL for n in nombres):
                    return True
            except Exception:
                log.exception("No pude mirar la ventana nueva")
            time.sleep(1.5)
        return False

    def aceptar_afk(self, x: int, y: int) -> None:
        """Clic en el OK del cartel «Estás en modo AFK» (x, y en coordenadas del juego). Trae el juego al frente si hace falta."""
        import ctypes
        from auto_m2.mouse import mover
        rev = self.vigia.reviver()
        if not rev.traer_juego():
            return
        d = rev.a_pantalla(int(x), int(y))
        if not d:
            return
        mover(*d)
        time.sleep(0.4)
        u = ctypes.windll.user32
        for dx, dy in ((3, 1), (-2, -1), (1, 1), (-2, -1)):
            u.mouse_event(0x0001, dx, dy, 0, 0)
            time.sleep(0.08)
        time.sleep(0.2)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.12)
        u.mouse_event(0x0004, 0, 0, 0, 0)

    def parar(self, causa: str) -> None:
        """Corte de seguridad: anota la causa, frena, suelta todas las teclas y avisa."""
        registrar_parada(causa, self.active)
        self.stop()
        soltar_todo()
        if self.vigia:
            self.vigia.avisar("guardia", f"🛑 Frené el automatizador: {causa}.", cooldown=0, grave=True)

    def panico(self) -> None:
        """Hotkey de pánico: lo mismo que `frenar` (que además apaga el auto caza), con causa anotada."""
        registrar_parada("pánico (hotkey)", self.active)
        soltar_todo()
        self.frenar()
        soltar_todo()
        if self.vigia:
            self.vigia.avisar("guardia", "🛑 Pánico: frené todo.", cooldown=0, grave=True)


# -- HUD ----------------------------------------------------------------------

BG, CARD, CARD_ON, FG, MUTED = "#16171c", "#23252d", "#1f4d3a", "#e8e8ea", "#8b8e99"
GREEN, AMBER, RED = "#7fd1a3", "#e0b04f", "#e07a6f"


def create_hud(bot: Bot, sample_requested: Optional[threading.Event] = None) -> tk.Tk:
    """Ventana chica, siempre arriba: cada fila dice qué tecla aprieto y qué hace."""
    root = tk.Tk()
    root.title("Auto M2")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    root.configure(bg=BG)
    pos = load_config().get("hud_auto_pos")
    root.geometry(pos if isinstance(pos, str) and pos.startswith("+") else "+20+20")

    status = tk.Label(root, font=("Segoe UI", 10, "bold"), bg=BG, anchor="w", justify="left", wraplength=300)
    status.pack(fill="x", padx=10, pady=(8, 4))
    aviso = tk.Label(root, font=("Segoe UI", 9), bg=BG, fg=RED, anchor="w", justify="left", wraplength=300)
    aviso.pack(fill="x", padx=10)
    admin_check = {"at": float("-inf"), "value": False}

    def admin_needed() -> bool:
        # Revisar cada 3 s alcanza (abre el proceso del juego para preguntar).
        if time.monotonic() - admin_check["at"] > 3:
            admin_check.update(at=time.monotonic(), value=windows.needs_admin_for(GAME_WINDOW))
        return admin_check["value"]

    def restart_as_admin(_event=None) -> None:
        """Pide permiso de administrador desde el HUD al frente: si lo pide una
        ventana de fondo, Windows lo deja titilando en la barra de tareas."""
        if not admin_needed():
            return
        root.lift()
        root.focus_force()
        log.info("El juego corre como administrador: pido reabrirme como administrador.")
        if windows.relaunch_as_admin("auto_m2.automatizador", BASE_DIR):
            on_close()
        else:
            log.warning("No me dieron permiso de administrador: las teclas no van a llegar al juego.")

    status.bind("<Button-1>", restart_as_admin)

    rows = {}

    def make_row(key: str, title: str, desc: str, command, key_bg: str) -> tk.Frame:
        row = tk.Frame(root, bg=CARD, cursor="hand2")
        row.pack(fill="x", padx=8, pady=2)
        badge = tk.Label(row, text=key, width=3, font=("Consolas", 16, "bold"), bg=key_bg, fg=FG)
        badge.pack(side="left", padx=(6, 8), pady=6, ipadx=4)
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True, pady=4)
        name = tk.Label(text, text=title, font=("Segoe UI", 11, "bold"), bg=CARD, fg=FG, anchor="w")
        name.pack(fill="x")
        widgets = [row, text, name]
        if desc:
            sub = tk.Label(text, text=desc, font=("Segoe UI", 8), bg=CARD, fg=MUTED,
                           anchor="w", justify="left", wraplength=250)
            sub.pack(fill="x")
            widgets.append(sub)
        for w in widgets + [badge]:
            w.bind("<Button-1>", lambda _e: command())
        row.paint = lambda bg: [w.configure(bg=bg) for w in widgets]  # type: ignore[attr-defined]
        return row

    for mode_id, mode in sorted(MODES.items(), key=lambda kv: kv[1].hotkey):
        rows[mode_id] = make_row(mode.hotkey, mode.name, mode.desc,
                                 lambda m=mode_id: bot.toggle(m), "#3a3d48")
    def armar_tienda(publicar: bool) -> None:
        try:
            bot.tienda(publicar=publicar)
        except Rechazo as e:
            if bot.vigia:
                bot.vigia.avisar("tienda", f"🛒 Tienda: {e}.", cooldown=0)

    filas_tienda = {
        True: make_row("🛒", "Tienda", "Carga los ítems con sus precios en el canal 1 y la publica",
                       lambda: armar_tienda(True), "#1f4d3a"),
        False: make_row("🛒", "Tienda (prueba)", "Lo mismo, pero se detiene antes de publicar", lambda: armar_tienda(False), "#3a3d48")}
    make_row(STOP_HOTKEY, "Frenar", "", bot.frenar, "#6b2f2f")
    sample_requested = sample_requested or threading.Event()
    make_row(SAMPLE_HOTKEY.upper(), "Guardar muestra",
             "Guarda la pantalla del juego en muestras/ y mide si cada aviso la reconocería",
             sample_requested.set, "#2d4a6b")
    sample_msg = tk.Label(root, font=("Segoe UI", 8), bg=BG, fg=GREEN, anchor="w", justify="left", wraplength=300)
    sample_msg.pack(fill="x", padx=10)
    screen = None  # se crea en este hilo: mss no se puede compartir entre hilos

    def take_sample() -> None:
        nonlocal screen
        from core.samples import save_sample
        from core.screen_capture import ScreenCaptureService
        try:
            screen = screen or ScreenCaptureService(load_config())
            frame = screen.capture()
            path, text = save_sample(frame, screen.source, screen.covered)
            sample_msg.configure(text=f"📸 {os.path.basename(path)} · {text}",
                                 fg=AMBER if screen.covered else GREEN)
            log.info("Muestra guardada: %s · %s", path, text)
        except Exception as e:
            sample_msg.configure(text=f"No pude guardar la muestra: {e}", fg=RED)
            log.exception("Falló la muestra")
        finally:
            root.deiconify()
            root.after(15000, lambda: sample_msg.configure(text=""))

    hint = tk.Label(root, font=("Segoe UI", 8), bg=BG, fg=MUTED, anchor="w", justify="left", wraplength=300,
                    text="Apretá la tecla con el juego en foco (o hacé clic en la fila). "
                         "La misma tecla apaga el modo.")
    hint.pack(fill="x", padx=10, pady=(4, 8))

    def refresh() -> None:
        # Los hotkeys corren en otro hilo; la UI se actualiza solo desde acá.
        if sample_requested.is_set():
            sample_requested.clear()
            root.withdraw()  # que el HUD no salga en la muestra
            root.after(200, take_sample)
        active = bot.active
        for mode_id, row in rows.items():
            row.paint(CARD_ON if active == MODES[mode_id].name else CARD)
        for publica, fila in filas_tienda.items():
            fila.paint(CARD_ON if active == TIENDA.name and bot.tienda_publica is publica else CARD)
        status.configure(cursor="")
        if admin_needed():  # primero: si no, «andando» mentiría (las teclas no llegan)
            status.configure(text="⛔ El juego corre como administrador: así no me llegan las teclas. "
                                  "Clic acá para reiniciarme como administrador.", fg=RED, cursor="hand2")
        elif active and not game_focused():
            status.configure(text=f"⏸ {active} · esperando que vuelvas al juego", fg=AMBER)
        elif active and bot._usuario():
            status.configure(text=f"⏸ {active} · en pausa: estás usando la compu", fg=AMBER)
        elif active:
            hp = bot.vigia.hp_actual() if bot.vigia else None
            vida = f" · vida {hp:.0%}" if hp is not None else ""
            status.configure(text=f"▶ {active} · andando{vida}", fg=GREEN)
        elif GAME_WINDOW and windows.ventana_fija_cerrada():
            status.configure(text="● Detenido · se cerró el juego que manejaba: prendé el modo con su tecla en el juego nuevo", fg=RED)
        elif GAME_WINDOW and not windows.find_window(GAME_WINDOW):
            status.configure(text=f"● Detenido · no veo la ventana «{GAME_WINDOW}»", fg=RED)
        else:
            status.configure(text="● Detenido · elegí un modo", fg=MUTED)
        ua = bot.vigia.ultimo_aviso if bot.vigia else None
        if ua and time.time() - ua[0] < 900:  # el último aviso queda 15 min para verlo al volver
            aviso.configure(text=f"{time.strftime('%H:%M', time.localtime(ua[0]))} · {ua[1]}")
        else:
            aviso.configure(text="")
        root.after(250, refresh)

    def on_close() -> None:
        bot.stop()
        try:  # que la próxima vez aparezca donde la dejaste (en el monitor que sea)
            update_config_keys(hud_auto_pos=f"+{root.winfo_x()}+{root.winfo_y()}")
        except OSError:
            pass
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh()
    root.after(600, restart_as_admin)  # con el HUD ya visible, para que el permiso salga al frente
    return root


def _una_sola_instancia_por_perfil() -> None:
    """Dos instancias del mismo perfil manejando la misma ventana se pisan: la segunda no arranca."""
    if os.name != "nt":                      # también sin perfil: abrir iniciar.bat dos veces daba dos bots (pesca doble)
        return
    import ctypes
    h = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\m2_instancia_{PERFIL or 'unico'}")
    if ctypes.windll.kernel32.GetLastError() == 183:                     # ERROR_ALREADY_EXISTS
        print(f"Ya hay una instancia del perfil «{PERFIL}» corriendo: no abro otra (cerrá la vieja).", flush=True)
        raise SystemExit(3)
    globals()["_MUTEX_PERFIL"] = h                                         # vive mientras viva el proceso



def iniciar_vigia_chat(bot, vigia, cfg: dict):
    """Lee el chat con OCR mientras hay un modo prendido y avisa si alguien habla de bots (auto_m2/vigia_chat.py). Con
    `chat_ocr.frenar` además frena el bot. Sin RapidOCR instalado no hace nada."""
    if not vigia or not cfg.get("activo", True):
        return None
    from auto_m2.vigia_chat import VigiaChat, motor_ocr
    from core import iconos
    ocr = motor_ocr()
    if ocr is None:
        log.info("Chat: sin RapidOCR (requirements-ocr.txt), no se lee el chat; solo se miran los íconos de aviso.")

    def avisar(linea: str, frame) -> None:
        vigia.avisar("chat_bots", f"💬 En el chat hablan de bots: «{linea}»", cooldown=0, grave=True)
        vigia.guardar_captura(frame, "chat_bots")
        if cfg.get("frenar", False) and bot.active:
            bot.parar("chat: hablan de bots")

    def avisar_icono(nombre: str, frame) -> None:          # p. ej. la cartita del mensaje directo (core_templates/avisos/)
        vigia.avisar(f"icono_{nombre}", iconos.texto(nombre), cooldown=0, grave=True)
        vigia.guardar_captura(frame, f"icono_{nombre}")

    v = VigiaChat(capturar=vigia.capture.capture, avisar=avisar, ocr=ocr, activo=lambda: bot.active is not None,
                  periodo=float(cfg.get("periodo", 3.0)), iconos=iconos.visibles, avisar_icono=avisar_icono)
    v.iniciar()
    log.info("Chat: vigilando con OCR (avisa si hablan de bots%s).", ", y frena" if cfg.get("frenar") else "")
    return v

def main() -> None:
    _una_sola_instancia_por_perfil()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        handlers=([logging.StreamHandler()] if sys.stderr else []) + [   # con pythonw no hay consola
                                  logging.FileHandler(os.path.join(BASE_DIR, f"automatizador.{PERFIL}.log" if PERFIL else "automatizador.log"), encoding="utf-8")])
    windows.enable_dpi_awareness()
    log.info("Arranco %s administrador.", "como" if windows.is_elevated() else "sin ser")
    cfg = load_config()
    vigia = None
    try:
        from core.detection import EventDetector
        from core.screen_capture import ScreenCaptureService
        vigia = vigia_mod.Vigia(cfg, capture=ScreenCaptureService(cfg),
                                detector=EventDetector())
    except Exception:
        log.exception("No pude armar el vigía; sigo sin vigilar (timers fijos)")
    bot = Bot(vigia=vigia)
    if vigia:
        vigia.bot = bot
        vigia.iniciar()
    if cfg.get("teclas_modo", True):          # con false, el 0/7/8/9 no hacen nada (con dos clientes abiertos, las teclas del otro lo frenaban)
        for key, mode_id in HOTKEYS.items():
            keyboard.add_hotkey(key, lambda m=mode_id: bot.tecla_modo(m))     # solo con un cliente del juego adelante (ver tecla_modo)
        keyboard.add_hotkey(STOP_HOTKEY, lambda: game_focused() and not bot.escribiendo() and bot.frenar())          # (Pause sigue global)
    cfg_guardia = cfg.get("guardia") if isinstance(cfg.get("guardia"), dict) else {}
    guardia = None
    if cfg_guardia.get("activo", True):
        panico = str(cfg_guardia.get("tecla_panico", PANICO_HOTKEY)).lower()
        keyboard.add_hotkey(panico, bot.panico)
        guardia = Guardia(activo=lambda: bot.active_id, es_radar=usa_el_mouse, foco=foco_para_guardia,
                          apretadas=apretadas, soltar=soltar_todo, parar=bot.parar,
                          periodo=float(cfg_guardia.get("periodo", 0.5)), lecturas=int(cfg_guardia.get("lecturas", 2)),
                          gracia=float(cfg_guardia.get("gracia", 10.0)))
        guardia.iniciar()
        log.info("Guardia activo · %s → pánico.", panico.upper())
    control = None
    cfg_control = cfg.get("control") if isinstance(cfg.get("control"), dict) else {}
    if cfg_control.get("activo", False) and vigia:
        control = Control(bot.manejadores_de_control())
        control.iniciar()
        log.warning("CONTROL POR ARCHIVO ACTIVO: el bot acepta órdenes de control/orden.json (apagalo con control.activo=false).")
    chat_vigia = iniciar_vigia_chat(bot, vigia, cfg.get("chat_ocr") if isinstance(cfg.get("chat_ocr"), dict) else {})
    sample_requested = threading.Event()
    keyboard.add_hotkey(SAMPLE_HOTKEY, sample_requested.set)
    teclas = " · ".join(f"{m.hotkey} → {m.name}" for m in sorted(MODES.values(), key=lambda m: m.hotkey))
    log.info("Listo. %s · %s → frenar · %s → muestra. Ventana del juego: %r",
             teclas, STOP_HOTKEY, SAMPLE_HOTKEY.upper(), GAME_WINDOW or "(cualquiera)")
    try:
        if os.getenv("M2_SIN_HUD"):                    # lanzado por auto_m2.dual: sin ventana, se maneja desde esa consola
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass
        else:
            create_hud(bot, sample_requested).mainloop()
    finally:
        if guardia:
            guardia.cerrar()
        if control:
            control.cerrar()
        if chat_vigia:
            chat_vigia.cerrar()
        bot.stop()
        soltar_todo()
        keyboard.unhook_all_hotkeys()


if __name__ == "__main__":
    main()
