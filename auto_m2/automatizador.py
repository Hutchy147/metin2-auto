"""Automatizador de teclas con HUD.  python -m auto_m2.automatizador

Tres secciones, una por actividad, cada una definida como datos (ver MODES):
  8  Autocaza (EXP). Enciende el auto caza (K), Z, habilidades y pociones por tiempo.
  7  Minar (core/minero.py). Busca vetas en el minimapa, va caminando, las pica hasta que se agotan y junta con Z.
  6  Cajas de pez (evento de pesca). Abre las cajas y arma el tablero (core/armador_puzzle.py).
  9  Pesca. Pone el cebo, lanza y juega el minijuego (core/pescador.py); frena sin cebo o tras varias rondas perdidas.
  0  Frena el modo activo. Cerrar la ventana cierra el programa.

Cada vez que se activa un modo se crea una «corrida» con su propio Event de
stop, así que apagar y prender rápido nunca deja timers viejos vivos.
Las teclas solo se mandan mientras la ventana del juego tiene el foco.
"""
import contextlib
import json
import logging
import os
import random
import re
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
from auto_m2.pareja import SEGUNDA, Pareja, Proceso, buscar_segunda, cerrar_con_el_padre, recordada, recordar, soy_la_segunda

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
# ("preparar", ("1", "2")) toma las pociones y repite esas habilidades hasta ver sus efectos; ("tecla", "f4") aprieta una tecla; ("espera", 2) espera segundos.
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
    puzzle: bool = False                  # True: arma el rompecabezas de pez (core/armador_puzzle.py); con la misma guardia
    mineria: bool = False                 # True: corre la minería (core/minero.py); con la misma guardia
    banderolas: bool = False              # True: junta Banderolas del piso (core/recolector.py); con la misma guardia


MODES = {
    "exp": Mode(
        "Autocaza", "8",
        "Prepara todo (F3, poción del 4, 1 y 2) y enciende el auto caza (K) · Z sin parar · F4 según la vida · 4 (poción) cada 30 min · 3 cada 15 s · F3 cada 60 s · 1 cada 63 s · 2 cada 113 s · F2 (muñecos de nieve) cada 30 min, rodeado de enemigos",
        zps=(2, 3, 4), jitter=(0.7, 1.3),
        on_start=[("preparar", ("1", "2")), ("autocaza", "k")],        # primero todo activo, y recién ahí a cazar (Mateo, 31/12)
        timers=[(63, ("tecla", "1")), (113, ("tecla", "2")), (2, ("tecla", "f4")), (60, ("tecla", "f3")), (15, ("tecla", "3"))],
        # aparte: el F2, en `Bot._invocar_loop`, y la poción del 4, en `Bot._pocion_larga_loop`
    ),
    "pesca": Mode("Pesca", "9", "Cebo (clic der.) → ESPACIO → 3 toques al pez cuando el círculo se pone rosado, en bucle",
                  zps=(1,), jitter=(1.0, 1.0), pesca=True),
    "puzzle": Mode("Cajas de pez", "6", "Evento de pesca: abre las cajas y arma el tablero solo. Con el inventario abierto en la página de las cajas",
                   zps=(1,), jitter=(1.0, 1.0), puzzle=True),
    "minar": Mode("Minar", "7", "Busca vetas en el minimapa, va, las pica hasta que se agotan y junta con Z. Arrancá arriba del acantilado",
                  zps=(1,), jitter=(1.0, 1.0), mineria=True),
    "banderolas": Mode("Banderolas", "5", "Va por el mapa de Banderola en Banderola, solo las que no tienen dueño",
                       zps=(1,), jitter=(1.0, 1.0), banderolas=True),
}

# La tienda (core/tienda.py) no es un modo con tecla: se lanza desde el HUD («Tienda» publica, «Tienda (prueba)» no) o con `python -m tools.tienda`.
TIENDA = Mode("Tienda", "", "Carga la tienda en el canal 1, con sus precios", zps=(1,), jitter=(1.0, 1.0))


RECONECTAR = Mode("Reconectando", "", "Vuelve a entrar tras una desconexión y sigue con lo que hacía", zps=(1,), jitter=(1.0, 1.0))
ESPERAS_RAPIDAS = (5, 30, 60, 120, 300)        # s antes de cada intento: si se cortó internet, hay que darle tiempo
ESPERAS_RECONEXION = ESPERAS_RAPIDAS + (600,) * 12     # después, cada 10 min durante 2 h (Mateo, 27/12)
ESPERAS_AUTOCAZA = (5, 10, 20)                 # s antes de volver a probar si la autocaza del juego no prendió
ESPERA_FOCO_S, AVISO_FOCO_S = 300.0, 5.0       # cuánto espera a que vuelvas al juego, y cuánto avisa antes de seguir
ESPERAS_BANDEROLAS = ESPERAS_RAPIDAS + (600,) * 144    # queda solo mucho rato: insiste un día entero (Mateo, 1/1)
RECONEXIONES_POR_HORA = 5


def usa_el_mouse(mode_id: str) -> bool:
    """Los modos que hacen clic: el guardia los frena si el juego pierde el foco."""
    m = MODES.get(mode_id)
    return mode_id == "tienda" or bool(m and (m.radar or m.pesca or m.puzzle or m.mineria or m.banderolas))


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


_PAREJA: Optional[Pareja] = None        # la otra cuenta, mientras se mina con dos (auto_m2/pareja.py)


def en_el_juego() -> bool:
    """¿Está adelante el juego del bot? Con dos cuentas vale cualquiera de las dos: se turnan."""
    return game_focused() or (_PAREJA is not None and _PAREJA.adelante())


def foco_para_guardia() -> bool:
    """Para el guardia: ¿el juego tiene el foco?"""
    return en_el_juego()


LAGRIMA = os.path.join(BASE_DIR, "control", "lagrima.json")         # lo último que se contó; lo lee también el celular
LAGRIMA_SEGUNDA = os.path.join(BASE_DIR, "control", "lagrima_segunda.json")


def leer_lagrima(ruta: Optional[str] = None) -> Optional[dict]:
    import json
    try:
        with open(ruta or LAGRIMA, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and "total" in d else None
    except (OSError, ValueError):
        return None


def lagrima_de_las_dos(dos: bool = True) -> Optional[dict]:
    """Lo de cada cuenta y la suma; con `dos` en False, solo la de siempre."""
    from core import lagrima
    return lagrima.juntas([("Principal", leer_lagrima())] + ([("Segunda", leer_lagrima(LAGRIMA_SEGUNDA))] if dos else []), time.strftime("%Y-%m-%d"))


def lagrima_en_texto(antes: str = "", dos: bool = False) -> str:
    d = lagrima_de_las_dos(dos)
    return f"{antes}{d['total']:,}".replace(",", ".") if d else ""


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
        self.desde = time.time()
        self.contadores: Callable[[], List[Tuple[str, str]]] = lambda: []     # lo que lleva hecho, para los paneles
        self.pausado = False              # el juego perdió el foco: no hace nada hasta que vuelva (`Bot.perdio_foco`)
        self.attacks = threading.Event()  # se limpia mientras el bot usa el mouse (auto caza)
        self.attacks.set()
        self.junta_rapido_hasta = 0.0     # hasta cuándo (time.monotonic) aprieta Z más seguido: los baúles de la invocación
        self.munecos_hasta = 0.0          # hasta cuándo (time.monotonic) busca los muñecos de nieve de la invocación
        self.ventana: Dict[str, Any] = {}      # el inventario o el equipamiento abiertos: desde cuándo, y cuándo se movió el mouse
        self.arrancado = threading.Event()  # terminaron las acciones de arranque (prender la autocaza del juego, etc.)


class Bot:
    def __init__(self, send_keys: bool = True, vigia=None) -> None:
        self.vigia = vigia  # None = sin vigilancia (tests); ver auto_m2/vigia.py
        self._diario_actual = None  # el diario de la sesión de minado en curso (core/diario.py)
        self._lock = threading.Lock()  # una secuencia de teclas por vez
        self._mouse_lock = threading.RLock()  # un dueño del mouse por vez (el minero y las órdenes del celular)
        self._run: Optional[Run] = None
        self._enlace_lock = threading.Lock()
        self._send_keys = send_keys
        self.pareja: Optional[Pareja] = None         # minando con dos cuentas
        self._segunda = Proceso()                    # el bot de la otra cuenta (solo lo usa la líder)
        self._cuentas_lock = threading.Lock()
        self._cola_cuentas: List[str] = []           # cuentas del launcher pedidas desde el celular, en orden (Mateo, 23/12)
        self._cuenta_en_curso: Optional[str] = None
        self._ventana_de_cuenta: Dict[str, int] = {}  # las que abrió el bot: así sabe qué ventana es cada cuenta
        self._cuenta_detalle: Dict[str, str] = {}
        self._ultima_tienda = ""
        self._tienda_tapada = False                                     # ya avisé que la ventana de la tienda publicada está cerrada
        self._ventana_previa: Optional[Tuple[Optional[int]]] = None      # la que manejaba antes de armar la tienda en otra
        self._efecto_visto: set = set()              # habilidades cuyo ícono ya se vio puesto alguna vez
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
        if self.pareja:                               # con dos cuentas: pide el mouse y trae su ventana
            with self.pareja.turno.prestado(run.stop.is_set) as ok:
                if ok and kind == "tecla":
                    with self._lock:
                        self._tap(str(arg), 0.08)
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
                    zps = self.INVOCAR_ZPS if time.monotonic() < run.junta_rapido_hasta else mode.zps
                    run.stop.wait(1 / random.choice(zps) * random.uniform(*mode.jitter))
                else:
                    if space_down:
                        self._release("space")
                        space_down = False
                    run.stop.wait(0.05)
        finally:
            self._release("space")

    def _timer_loop(self, run: Run, interval: float, action: Action) -> None:
        prepara = any(a[0] == "preparar" for a in run.mode.on_start) and action != ("tecla", self._hp_key())      # la de vida no espera
        if prepara or action in run.mode.on_start:         # se toca al arrancar: el tiempo cuenta desde ahí. Antes contaba desde que
            while not run.arrancado.is_set():              # se prendía el modo, y la primera repetición caía en plena recarga
                if run.stop.wait(0.1):
                    return
        while not run.stop.wait(interval):
            if action == ("tecla", self._hp_key()) and self.vigia and self.vigia.hp_actual() is not None:
                continue  # esa poción la manda _hp_loop según la vida; el timer queda de respaldo
            self._do(run, action)

    def _autocaza(self, run: Run, tecla: str) -> None:
        """K → Atacar encendido → Empezar (ver auto_m2/revivir.py), con la ventana del juego confirmando que empezó. Si no prende, insiste.
        Sin Z mientras se usa el mouse."""
        if not self.vigia:
            log.warning("Sin vigía no puedo encender el auto caza")
            return
        ok = False
        for n, espera in enumerate((0,) + tuple(ESPERAS_AUTOCAZA)):
            if n:
                log.info("Auto caza: no prendió; pruebo de nuevo en %s s.", espera)
                if run.stop.wait(espera):
                    return
                while not game_focused() or self._usuario():       # reintentando no se le saca la ventana a quien está en otra cosa
                    if run.stop.wait(0.5):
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
            if ok or run.stop.is_set():
                break
        if run.stop.is_set():
            return
        self.vigia.avisar("autocaza", "🏹 Auto caza encendido." if ok else
                          "⚠️ No pude encender el auto caza: hacelo vos (K → Atacar → Empezar).",
                          cooldown=0, grave=not ok)

    INVOCAR_MIRA = 0.5                             # s entre miradas mientras espera estar rodeado
    INVOCAR_AFLOJA = ((0, 0), (120, 1), (300, 2))  # a los tantos s de esperar, se conforma con tantos enemigos menos (nunca menos de 2)
    INVOCAR_REINTENTO = 60.0                       # el objeto todavía no estaba listo: no se gastó
    INVOCAR_JUNTA_S, INVOCAR_ZPS = 120.0, (6, 7)   # después de invocar, Z más seguido para los baúles
    INVOCACION_JSON = os.path.join(BASE_DIR, "control", PERFIL or "", "invocacion.json")

    @staticmethod
    def _ultima_vez(ruta: str) -> float:
        try:
            with open(ruta, encoding="utf-8") as f:
                return float(json.load(f)["t"])
        except (OSError, ValueError, KeyError, TypeError):
            return float("-inf")

    @staticmethod
    def _anotar_vez(ruta: str) -> None:
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump({"t": time.time()}, f)
        except OSError:
            log.exception("No pude anotar la hora en %s", os.path.basename(ruta))

    def _ultima_invocacion(self) -> float:
        return self._ultima_vez(self.INVOCACION_JSON)

    def _anotar_invocacion(self) -> None:
        self._anotar_vez(self.INVOCACION_JSON)

    POCION_LARGA_JSON = os.path.join(BASE_DIR, "control", PERFIL or "", "pocion_larga.json")
    POCION_LARGA_MIRA, POCION_LARGA_REINTENTO, POCION_LARGA_FALLOS, POCION_LARGA_PAUSA = 0.5, 60.0, 3, 300.0

    def _pocion_larga_loop(self, run: Run) -> None:
        """La poción del 4 (Mateo, 31/12): una apenas arranca la autocaza y otra cada 30 min. Mira que la cantidad de la casilla haya bajado.
        La hora queda en control/pocion_larga.json: revivir o reiniciar el bot no gasta otra antes de tiempo."""
        from core import enemigos
        from core.pesca import acceso_vacio
        cfg = {"activo": True, "tecla": "4", "cada_min": 30, **(load_config().get("pocion_larga") or {})}
        if not (cfg["activo"] and self.vigia):
            return
        tecla, cada, fallos, no_antes, sin = str(cfg["tecla"]).lower(), float(cfg["cada_min"]) * 60, 0, 0.0, False
        while not run.arrancado.is_set():
            if run.stop.wait(0.3):
                return
        cap = self.vigia.capture
        while not run.stop.wait(self.POCION_LARGA_MIRA):
            falta = max(self._ultima_vez(self.POCION_LARGA_JSON) + cada, no_antes) - time.time()
            if falta > 0:
                run.stop.wait(min(falta, 5.0))
                continue
            if not game_focused() or self._usuario():
                continue
            try:
                frame = cap.capture()
                vacia = None if getattr(cap, "covered", False) else acceso_vacio(frame, tecla)
            except Exception:
                log.exception("Poción del %s: no pude mirar", tecla)
                run.stop.wait(5)
                continue
            if vacia is None:                              # no se ve la casilla: a ciegas no gasta
                continue
            if vacia:
                if not sin:                                # avisa una vez y sigue mirando: si la repone, la vuelve a tomar sola
                    self.vigia.avisar("pocion_larga", f"🧪 No quedan pociones en el {tecla.upper()}. Si las reponés, sigo tomando.", cooldown=0, grave=True)
                sin = True
                run.stop.wait(self.POCION_LARGA_REINTENTO)
                continue
            sin = False
            antes = enemigos.numero_acceso(frame, tecla)
            self._do(run, ("tecla", tecla))
            if run.stop.wait(1.5):
                self._anotar_vez(self.POCION_LARGA_JSON)   # lo frenaron recién apretada: se da por tomada
                return
            despues = cap.capture()
            if enemigos.se_gasto(antes, enemigos.numero_acceso(despues, tecla)) or acceso_vacio(despues, tecla):
                self._anotar_vez(self.POCION_LARGA_JSON)
                log.info("🧪 Poción del %s tomada; la próxima, en %.0f min.", tecla.upper(), cada / 60)
                fallos = 0
                continue
            fallos += 1
            if fallos >= self.POCION_LARGA_FALLOS:         # la cantidad no baja: que no siga apretando cada minuto
                # con la anterior todavía activa el juego dice «El efecto ya está activado» (31/12, 10:41): no se tomó, no cuenta la media hora
                no_antes = time.time() + self.POCION_LARGA_PAUSA
                self.vigia.avisar("pocion_larga", f"🧪 Apreté el {tecla.upper()} {fallos} veces y la cantidad no bajó: fijate si es la poción. "
                                  f"Pruebo de nuevo en {self.POCION_LARGA_PAUSA / 60:.0f} min.", cooldown=cada, grave=True)
                fallos = 0
                continue
            log.info("Poción del %s: la apreté y la cantidad no bajó; pruebo de nuevo en %.0f s.", tecla.upper(), self.POCION_LARGA_REINTENTO)
            run.stop.wait(self.POCION_LARGA_REINTENTO)

    def _invocar_loop(self, run: Run) -> None:
        """F2 (Mateo, 28/12): invoca muñecos de nieve, más cuantos más enemigos haya cerca, y dejan un «Baúl de copos de nieve». Cada
        30 min espera a estar rodeado (core/enemigos.py) y recién ahí lo tira; mira que la cantidad de la casilla haya bajado y, si no
        bajó, prueba de nuevo. La hora queda en control/invocacion.json: revivir o reiniciar el bot no la adelanta."""
        from core import enemigos
        from core.pesca import acceso_vacio
        cfg = {"activo": True, "tecla": "f2", "cada_min": 30, "enemigos": 4, **(load_config().get("invocacion") or {})}
        if not (cfg["activo"] and self.vigia):
            return
        tecla, cada, quiero = str(cfg["tecla"]).lower(), float(cfg["cada_min"]) * 60, int(cfg["enemigos"])
        while not run.arrancado.is_set():
            if run.stop.wait(0.3):
                return
        cap, seguidas, esperando, fallos, ajeno = self.vigia.capture, 0, 0.0, 0, 0
        while not run.stop.wait(self.INVOCAR_MIRA):
            falta = self._ultima_invocacion() + cada - time.time()
            if falta > 0:
                run.stop.wait(min(falta, 5.0))
                continue
            if not game_focused() or self._usuario():
                seguidas = 0
                continue
            try:
                frame = cap.capture()
                if getattr(cap, "covered", False):
                    continue
                if acceso_vacio(frame, tecla):
                    self.vigia.avisar("invocacion", f"⛄ No queda la invocación en {tecla.upper()}: no tiro más.", cooldown=0, grave=True)
                    return
                if not enemigos.es_invocador(frame, tecla):         # otro objeto: no se gasta; si vuelve a poner el invocador, sigue
                    if acceso_vacio(frame, tecla) is False:
                        ajeno += 1
                        if ajeno == 6:                       # 3 s seguidos: no es la barra tapada un momento
                            self.vigia.avisar("invocacion", f"⛄ En {tecla.upper()} hay otro objeto, no el invocador de muñecos: no lo uso.", cooldown=0)
                    seguidas = 0
                    continue
                ajeno, hay = 0, enemigos.encima(frame)
            except Exception:
                log.exception("Invocación: no pude mirar")
                run.stop.wait(5)
                continue
            esperando += self.INVOCAR_MIRA
            minimo = max(quiero - max(menos for s, menos in self.INVOCAR_AFLOJA if esperando >= s), min(quiero, 2))
            seguidas = seguidas + 1 if hay >= minimo else 0
            if seguidas < 2:
                continue
            seguidas, antes = 0, enemigos.numero_acceso(frame, tecla)
            self._do(run, ("tecla", tecla))
            if run.stop.wait(1.5):
                return
            despues = cap.capture()
            if enemigos.se_gasto(antes, enemigos.numero_acceso(despues, tecla)) or acceso_vacio(despues, tecla):      # vacía: era la última
                self._anotar_invocacion()
                run.junta_rapido_hasta = time.monotonic() + self.INVOCAR_JUNTA_S
                run.munecos_hasta = run.junta_rapido_hasta
                self.vigia.avisar("invocacion", f"⛄ Muñecos de nieve invocados con {hay} enemigos encima. Junto los baúles.", cooldown=0)
                self.vigia.guardar_captura(despues, "invocacion")
                esperando, fallos = 0.0, 0
            else:
                fallos += 1
                if fallos == 1:
                    log.info("Invocación: apreté %s con %d enemigos encima y no se gastó (¿todavía en espera?); pruebo cada %.0f s.",
                             tecla.upper(), hay, self.INVOCAR_REINTENTO)
                run.stop.wait(self.INVOCAR_REINTENTO)

    MUNECOS_MIRA, MUNECOS_CLIC, MUNECOS_CLICS, MUNECOS_FOTO = 0.7, 4.0, 20, 10.0

    PREPARAR_TOPE, PREPARAR_CORTO = 60.0, 8.0      # lo que falte de recarga se espera; si un efecto no se vio nunca, solo el corto
    PREPARAR_MIRA, PREPARAR_PULSO = 0.5, 2.0       # entre tecla y tecla, lo que dura el gesto de la habilidad
    PREPARAR_VIDA = 0.5                            # con menos vida que esto, a pelear: quieto lo matan

    def _preparar(self, run: Run, teclas: Tuple[str, ...]) -> None:
        """Antes de la autocaza (Mateo, 31/12: arrancaba, se quedaba quieto tirando habilidades y ahí lo mataban): la F3 para tener maná, la
        poción del 4 si toca y las habilidades, repetidas hasta ver todos los efectos puestos (core/efectos.py)."""
        from core import efectos, enemigos
        from core.pesca import acceso_vacio
        cap, desde, leyo = getattr(self.vigia, "capture", None), time.monotonic(), False
        if cap is None:
            for t in teclas:
                self._do(run, ("tecla", t))
                run.stop.wait(self.PREPARAR_PULSO)
            return

        def mirar():
            try:
                f = cap.capture()
                return None if getattr(cap, "covered", False) else f
            except Exception:
                log.exception("Preparar: no pude mirar")
                return None
        log.info("Preparo todo antes de arrancar la autocaza.")
        self._do(run, ("tecla", "f3"))
        if run.stop.wait(self.PREPARAR_MIRA):
            return
        cfg = {"activo": True, "tecla": "4", "cada_min": 30, **(load_config().get("pocion_larga") or {})}
        larga, tomada = str(cfg["tecla"]).lower(), ""
        # morir no quita su efecto, solo el de las habilidades (31/12, 10:41): sigue contando la media hora
        if cfg["activo"] and time.time() >= self._ultima_vez(self.POCION_LARGA_JSON) + float(cfg["cada_min"]) * 60:
            f = mirar()
            if f is not None and acceso_vacio(f, larga) is False:
                antes = enemigos.numero_acceso(f, larga)
                self._do(run, ("tecla", larga))
                if run.stop.wait(1.5):
                    return
                f = mirar()
                if f is not None and (enemigos.se_gasto(antes, enemigos.numero_acceso(f, larga)) or acceso_vacio(f, larga)):
                    self._anotar_vez(self.POCION_LARGA_JSON)
                    tomada = f" · poción del {larga.upper()}"
        seguidas, ultimo, pulso, faltan = 0, {}, float("-inf"), list(teclas)
        while not run.stop.wait(self.PREPARAR_MIRA):
            ahora = time.monotonic()
            f = mirar()
            hay = efectos.activos(f) if f is not None else None
            if hay is not None:
                leyo = True
                faltan = [t for t in teclas if not hay.get(t, True)]
                self._efecto_visto.update(t for t in teclas if hay.get(t))
                seguidas = 0 if faltan else seguidas + 1
                if seguidas >= 2:
                    break
            tope = self.PREPARAR_TOPE if leyo and (not self._efecto_probado or self._efecto_visto.issuperset(faltan)) else self.PREPARAR_CORTO
            if ahora - desde >= tope:
                break
            vida = self.vigia.hp_actual() if hasattr(self.vigia, "hp_actual") else None
            if vida is not None and vida < self.PREPARAR_VIDA and ahora - desde > 5:
                log.info("Preparar: vida %.0f %%, arranco ya para que se defienda.", vida * 100)
                break
            if faltan and ahora - pulso >= self.PREPARAR_PULSO and game_focused() and not self._usuario():
                t = min(faltan, key=lambda k: ultimo.get(k, float("-inf")))
                ultimo[t] = pulso = ahora
                self._do(run, ("tecla", t))
        self._efecto_probado = True
        if not run.stop.is_set():
            log.info("Preparado en %.0f s: %s%s. Arranco la autocaza.", time.monotonic() - desde,
                     "todas las habilidades activas" if not faltan else f"no salió la {' ni la '.join(faltan)}, la sigo probando", tomada)

    _efecto_probado = False
    ROJAS_MIRA, ROJAS_VACIAS = 1.0, 8              # miradas seguidas con la casilla vacía: el juego pasa solo a la pila siguiente

    def _sin_rojas_loop(self, run: Run) -> None:
        """Sin pociones rojas no se puede seguir: es lo único (aparte de una persona que lo mate sin parar) que corta la autocaza."""
        from core.pesca import acceso_vacio
        tecla, vacias, cap = self._hp_key(), 0, getattr(self.vigia, "capture", None)
        while cap and tecla and not run.stop.wait(self.ROJAS_MIRA):
            try:
                f = cap.capture()
                vacia = not getattr(cap, "covered", False) and not self._item_hp_vivo and acceso_vacio(f, tecla) is True
            except Exception:
                log.exception("Pociones rojas: no pude mirar")
                run.stop.wait(5)
                continue
            vacias = vacias + 1 if vacia else 0
            if vacias >= self.ROJAS_VACIAS and not run.stop.is_set():
                k = next((str(a[1]) for a in run.mode.on_start if a[0] == "autocaza"), None)
                self.parar(f"se terminaron las pociones rojas ({tecla.upper()})")
                if k:
                    self._detener_autocaza(k)              # la del juego, que si no sigue sola y sin curarse
                return

    EFECTOS_MIRA, EFECTOS_CADA, EFECTOS_TOPE = 2.0, 4.0, 40      # la recarga de la 1 dura casi un minuto: 40 intentos la cubren

    def _efectos_loop(self, run: Run) -> None:
        """Repite la 1 y la 2 mientras no se vea su efecto (core/efectos.py): al morir se pierden, y apretarlas una vez no siempre alcanza. Si en
        EFECTOS_TOPE intentos no aparece (otro personaje, otra habilidad), deja solo los tiempos fijos hasta volver a verlo."""
        from core import efectos
        from core.pesca import acceso_vacio
        if not self.vigia:
            return
        while not run.arrancado.is_set():
            if run.stop.wait(0.3):
                return
        cap, faltas, intentos, ultimo = self.vigia.capture, {}, {}, {}
        while not run.stop.wait(self.EFECTOS_MIRA):
            if not (run.attacks.is_set() and game_focused()) or self._usuario():
                continue
            try:
                frame = cap.capture()
                hay = None if getattr(cap, "covered", False) else efectos.activos(frame)
                if hay is None:
                    continue
                for tecla, puesto in hay.items():
                    if puesto:
                        faltas[tecla] = intentos[tecla] = 0
                        continue
                    faltas[tecla] = faltas.get(tecla, 0) + 1
                    if faltas[tecla] < 2 or acceso_vacio(frame, "f4") is None or time.monotonic() - ultimo.get(tecla, 0.0) < self.EFECTOS_CADA:
                        continue
                    if intentos.get(tecla, 0) >= self.EFECTOS_TOPE:
                        continue
                    intentos[tecla], ultimo[tecla] = intentos.get(tecla, 0) + 1, time.monotonic()
                    if intentos[tecla] == self.EFECTOS_TOPE:
                        log.info("Efecto de la %s: no lo veo después de %d intentos; sigo solo con el tiempo fijo.", tecla, self.EFECTOS_TOPE)
                    self._do(run, ("tecla", tecla))
            except Exception:
                log.exception("Efectos: no pude mirar")
                run.stop.wait(5)

    def _munecos_loop(self, run: Run) -> None:
        """Después de cada invocación busca los muñecos de nieve (core/munecos.py) y le hace clic al que ve, para que el personaje lo ataque: la
        autocaza del juego los trata como a cualquier araña (Mateo, 31/12). Primero los baúles. `invocacion.atacar_munecos`: false para solo contarlos."""
        from auto_m2 import mouse
        from core import baules, munecos
        cfg = load_config().get("invocacion") or {}
        if not (self.vigia and cfg.get("activo", True)):
            return
        atacar, cap = cfg.get("atacar_munecos", True), self.vigia.capture
        tanda, antes, maximo, clics, ultimo, foto = 0.0, [], 0, 0, 0.0, 0.0
        while not run.stop.wait(self.MUNECOS_MIRA):
            ahora = time.monotonic()
            if ahora >= run.munecos_hasta:
                if tanda:
                    log.info("⛄ Muñecos de nieve: vi hasta %d a la vez; %d clics para atacarlos.", maximo, clics)
                    tanda = 0.0
                continue
            if tanda != run.munecos_hasta:
                tanda, antes, maximo, clics, ultimo, foto = run.munecos_hasta, [], 0, 0, 0.0, 0.0
            if not (run.attacks.is_set() and game_focused()) or self._usuario():
                continue
            try:
                frame = cap.capture()
                vistos = [] if getattr(cap, "covered", False) else munecos.en_pantalla(frame)
                maximo = max(maximo, len(vistos))
                if vistos and ahora - foto >= self.MUNECOS_FOTO:      # hay pocas capturas con muñecos: quedan para afinarlo
                    self.vigia.guardar_captura(frame, "munecos")
                    foto = ahora
                firmes = [p for p in vistos if any(abs(p[0] - q[0]) <= 30 and abs(p[1] - q[1]) <= 30 for q in antes)]      # dos miradas seguidas
                antes = vistos
                if not (atacar and firmes) or clics >= self.MUNECOS_CLICS or ahora - ultimo < self.MUNECOS_CLIC or baules.en_el_piso(frame) \
                        or self._ventana_en_uso(run, frame):
                    continue
                with self._mouse_lock:                     # puede haber esperado: mira de nuevo antes del clic
                    vistos = munecos.en_pantalla(cap.capture())
                    d = self.vigia.reviver().a_pantalla(*vistos[0]) if vistos else None
                    if d and not run.stop.is_set() and game_focused():
                        mouse.clic(*d)
                        clics, ultimo = clics + 1, time.monotonic()
            except Exception:
                log.exception("Muñecos: no pude mirar")
                run.stop.wait(5)

    BAULES_CADA = 1.0                              # los sueltan los muñecos y a veces cualquier enemigo (Mateo, 28/12): mira siempre
    BANDEROLA_ESPERA, BANDEROLA_CLICS = 3.0, 3     # a las Banderolas les da tiempo a la Z; después va, con pocos clics: puede ser de otro
    BANDEROLA_LIBRE, BANDEROLA_VUELTA = 1.0, 10.0  # sin dueño va enseguida; recién vuelto al área, primero caza un rato
    BAULES_CLICS, BAULES_PAUSA = 8, 20.0           # si con tantos clics no lo junta (quedó detrás de algo), descansa y prueba de nuevo

    def _baules_loop(self, run: Run) -> None:
        """Junta los baúles de copos (en el piso son una bolsa con el nombre «Baúl de copos de nieve») con un clic en su cartel: el personaje va y lo levanta. La Z sola no alcanza: levanta
        cualquier cosa (28/12, 10:27: pasó por encima de dos, juntó Yang y una poción, y siguió). También va a buscar las Banderolas del aniversario
        que la Z no levantó (Mateo, 31/12: juntarlas todo el tiempo); se apaga con `juntar_banderolas: false` en config.json."""
        from auto_m2 import mouse
        from core import baules
        cfg = load_config()
        copos, banderolas = (cfg.get("invocacion") or {}).get("activo", True), cfg.get("juntar_banderolas", True)
        if not self.vigia:
            return
        comun, chat = self.cuenta_banderolas(), None       # cuenta las que levanta la Z aunque no vaya a buscarlas
        while not run.arrancado.is_set():
            if run.stop.wait(0.3):
                return
        cap, clics, habia = self.vigia.capture, 0, 0
        tiradas, desde, toques = 0, 0.0, 0                 # Banderolas a la vista, desde cuándo esperan, y clics que ya les dio

        def a_buscar(f):
            """Las que conviene buscar: las libres (otros bots dejan muchas; Mateo, 1/1), y si no hay, las que tienen dueño."""
            todas = baules.banderolas(f)
            libres = [b for b in todas if not baules.con_duenio(f, *b)]
            return libres or todas, bool(libres)
        while not run.stop.wait(self.BAULES_CADA):
            if not (run.attacks.is_set() and game_focused()) or self._usuario():
                chat = None                                # lo que llegue mientras no mira no se sabe si ya estaba contado
                continue
            try:
                frame = cap.capture()
                ahora_chat = None if getattr(cap, "covered", False) else baules.recibidas(frame)
                n = baules.nuevas(chat, ahora_chat) if None not in (chat, ahora_chat) else 0
                chat = ahora_chat
                if n:
                    comun.cuenta.sumar(n)
                vistos = [] if getattr(cap, "covered", False) or not copos else baules.en_el_piso(frame)
                if not getattr(cap, "covered", False) and baules.inventario_lleno(frame):
                    self.vigia.avisar("inventario_lleno", "🎒 El inventario está lleno: lo que cae queda en el piso. Hacé lugar cuando puedas.",
                                      cooldown=1800)
                if len(vistos) != habia:
                    log.info("Baúles de copos en el piso: %d.", len(vistos))
                    habia, clics = len(vistos), 0
                if not vistos and banderolas and not comun.llego() and not getattr(cap, "covered", False):
                    (cuales, libre), ahora = a_buscar(frame), time.monotonic()
                    hay, tope = len(cuales), self.BANDEROLA_CLICS * (len(cuales) if libre else 1)
                    if (hay, libre) != tiradas:
                        tiradas, desde, toques = (hay, libre), ahora, 0
                    espera = self.BAULES_PAUSA if toques >= tope else self.BANDEROLA_LIBRE if libre else self.BANDEROLA_ESPERA
                    if not hay or ahora - desde < espera or ahora - getattr(run, "volvio", float("-inf")) < self.BANDEROLA_VUELTA:
                        continue
                    if self._ventana_en_uso(run, frame):
                        continue
                    toques = toques if toques < tope else 0
                    with self._mouse_lock:
                        cerca, _ = a_buscar(cap.capture())         # si con tres clics no pudo con una, prueba con la que sigue
                        d = self.vigia.reviver().a_pantalla(*cerca[toques // self.BANDEROLA_CLICS % len(cerca)]) if cerca else None
                        if d and not run.stop.is_set() and game_focused():
                            mouse.clic(*d)
                            self._mouse_del_bot(run)
                            toques, desde = toques + 1, time.monotonic()
                            log.info("Banderola %s en el piso (%d a la vista): voy a buscarla.", "sin dueño" if libre else "con dueño", hay)
                    continue
                if not vistos or self._ventana_en_uso(run, frame):
                    continue
                if clics >= self.BAULES_CLICS:
                    clics = 0
                    run.stop.wait(self.BAULES_PAUSA)
                    continue
                with self._mouse_lock:                     # puede haber esperado a que vuelva al área: mira de nuevo antes del clic
                    vistos = baules.en_el_piso(cap.capture())
                    d = self.vigia.reviver().a_pantalla(*vistos[0]) if vistos else None
                    if d and not run.stop.is_set() and game_focused():
                        mouse.clic(*d)
                        self._mouse_del_bot(run)
                        clics += 1
            except Exception:
                log.exception("Baúles: no pude mirar")
                run.stop.wait(5)

    ZONAS_JSON = os.path.join(BASE_DIR, "control", PERFIL or "", "zonas_caza.json")
    ZONAS_CADA = 3.0                               # cada cuánto anota los enemigos a la vista donde está parado
    _zonas = None
    corriendose = False                            # camina sin ningún modo prendido (recién revivido): la guardia no le suelta la W

    def zonas(self):
        if self._zonas is None:
            from core.zonas import Zonas
            self._zonas = Zonas(self.ZONAS_JSON)
        return self._zonas

    def donde_estoy(self, dormir: Callable[[float], Any]):
        """La posición, poniendo el mouse sobre la flecha del minimapa. None si no se puede leer."""
        from auto_m2 import mouse
        from core import posicion
        from core.radar import CURSOR_CASA
        with self._mouse_lock:
            d = self.vigia.reviver().a_pantalla(*CURSOR_CASA)
            if not d or not self._despejar_minimapa(dormir):
                return None
            mouse.mover(*d)
            for _ in range(5):
                dormir(0.4)
                p = posicion.leer_posicion(self.vigia.capture.capture())
                if p:
                    return p
        return None

    def caminar_a(self, destino, dormir: Callable[[float], Any], puede: Callable[[], bool], tope: float = 25.0):
        """Lleva al personaje hasta `destino` (x, y del mapa) con W/S y Q/E, sin ningún modo andando. Devuelve la última posición leída, o
        None. No deja ninguna tecla apretada."""
        from auto_m2 import mouse
        from core import area_caza, posicion
        from core.radar import CURSOR_CASA
        rev, cap, (x, y) = self.vigia.reviver(), self.vigia.capture, destino
        c = area_caza.Cuidador(area_caza.Area(x - 5, y - 5, x + 5, y + 5), leer=lambda: posicion.leer_posicion(cap.capture()),
                               apretar=lambda k: key_down(k) if self._send_keys and puede() else None, soltar=self._release,
                               dormir=dormir, reloj=time.monotonic, puede=puede, foto=cap.capture, medio=5.0, tope=tope)
        with self._mouse_lock:
            d = rev.a_pantalla(*CURSOR_CASA)
            if not d or not puede() or not self._despejar_minimapa(dormir):
                return None
            mouse.mover(*d)                                # la posición solo se lee con el mouse sobre la flecha del minimapa
            dormir(0.4)
            p = c._posicion()
            if p is None:
                return None
            self.corriendose = True
            try:
                r = c.volver(p)
                log.info("Caminé de %d, %d hasta %d, %d (iba a %.0f, %.0f): %s.", *p, *c.posicion, x, y, r)
            finally:
                self.corriendose = False
        return c.posicion

    VENTANA_QUIETO = 15.0          # con el inventario o el equipamiento abiertos, el mouse es tuyo hasta que pase esto sin moverlo
    VENTANA_CLICS, VENTANA_DESCANSO = 3, 60.0

    def _ventana_en_uso(self, run: Run, frame) -> bool:
        """Abriste el inventario o el equipamiento y lo estás usando (Mateo, 31/12: el bot movía el mouse adentro y tocaba los objetos)."""
        from auto_m2 import mouse
        from core import ventanas
        v, ahora = run.ventana, time.monotonic()
        if self._mouse_lock.acquire(blocking=False):       # si otro hilo del bot lo está moviendo, ese movimiento no es tuyo
            try:
                p = mouse.posicion()
                if v.get("pos") not in (None, p):
                    v["movio"] = ahora
                v["pos"] = p
            finally:
                self._mouse_lock.release()
        primera, v["mirada"] = "mirada" not in v, True
        if not (ventanas.abierta(frame, "equipamiento") or ventanas.abierta(frame, "inventario")):
            v["desde"] = None
            return False
        if v.get("desde") is None:
            v["desde"] = float("-inf") if primera else ahora      # ya estaba al arrancar: no la estás usando
        return ahora - max(v["desde"], v.get("movio", float("-inf"))) < self.VENTANA_QUIETO

    def _mouse_del_bot(self, run: Run) -> None:
        """Lo acaba de mover el bot: que no cuente como que lo estás usando."""
        from auto_m2 import mouse
        run.ventana["pos"] = mouse.posicion()

    def _despejar_minimapa(self, dormir: Callable[[float], Any]) -> bool:
        """Cierra por su cruz la ventana de equipamiento si tapa el minimapa (la I abriría y cerraría también el inventario). False si no pudo."""
        from core import ventanas
        for _ in range(self.VENTANA_CLICS):
            c = ventanas.tapa_el_minimapa(self.vigia.capture.capture())
            if c is None:
                return True
            if not self._clic_menu(*c):
                return False
            log.info("Cierro la ventana de equipamiento: tapa el minimapa.")
            dormir(0.5)
        return ventanas.tapa_el_minimapa(self.vigia.capture.capture()) is None

    AREA_CADA, AREA_MOUSE_QUIETO, AREA_DESCANSO = 0.7, 4.0, 10.0
    AREA_SIN_LEER = 15                     # lecturas vacías seguidas antes de volver a acomodar el mouse

    def _area_loop(self, run: Run) -> None:
        """El área de la autocaza (`area_caza` en config.json, core/area_caza.py): si el personaje sale, lo lleva hacia el medio con W/S
        y Q/E sin detener la autocaza. La posición solo se lee con el mouse sobre la flecha del minimapa: lo deja ahí, y si lo movés espera a
        que lo sueltes."""
        from auto_m2 import mouse
        from core import area_caza, enemigos, posicion
        from core.radar import CURSOR_CASA
        cfg = load_config().get("area_caza")
        area = area_caza.de_config(cfg)
        if area is None or not self.vigia:
            return
        while not run.arrancado.is_set():                  # primero la autocaza: el mouse le cortaba los clics del arranque
            if run.stop.wait(0.3):
                return
        rev, base = self.vigia.reviver(), {k: float(cfg[k]) for k in ("medio", "lejos", "tope") if k in cfg}
        visto = [mouse.posicion(), float("-inf")]          # dónde estaba el mouse la última vez, y desde cuándo
        vueltas, fallos, lejos = [0], 0, False
        puesto, sin_leer = [None], 0                       # dónde lo dejó el bot; lecturas vacías seguidas con el mouse en su lugar

        def puede() -> bool:
            return not run.stop.is_set() and run.attacks.is_set() and game_focused() and not self._usuario()

        no_cierra = [float("-inf")]

        def en_el_minimapa() -> bool:
            from core import ventanas
            f = self.vigia.capture.capture()
            if self._ventana_en_uso(run, f):
                return False
            d, ahora, donde = rev.a_pantalla(*CURSOR_CASA), time.monotonic(), mouse.posicion()
            if not d:
                return False
            if ventanas.tapa_el_minimapa(f):               # con el mouse ahí arriba saldría el cartel de lo que llevás puesto
                if ahora < no_cierra[0]:
                    return False
                if not self._despejar_minimapa(run.stop.wait):
                    no_cierra[0] = ahora + self.VENTANA_DESCANSO
                    self.vigia.avisar("minimapa_tapado", "🪟 La ventana de equipamiento tapa el minimapa y no la pude cerrar: cerrala vos.",
                                      cooldown=600)
                    return False
                donde = visto[0] = mouse.posicion()
                visto[1] = float("-inf")
                self._mouse_del_bot(run)
            if donde in (d, puesto[0]):
                return True
            if donde != visto[0]:
                visto[:] = [donde, ahora]
            if ahora - visto[1] < self.AREA_MOUSE_QUIETO:  # a un par de píxeles todavía se lee, pero después se acomoda justo: el cartel
                return abs(donde[0] - d[0]) + abs(donde[1] - d[1]) <= 2     # sale corrido (31/12: 6 min sin leerlo, y se fue del área)
            mouse.mover(*d)
            visto[:] = [mouse.posicion(), ahora]
            puesto[0] = visto[0]
            self._mouse_del_bot(run)
            return not run.stop.wait(0.3)                  # el cartel tarda un instante en salir

        def salio(p) -> None:
            log.info("Área: salió a %d, %d (a %.0f u del borde): lo traigo.", p[0], p[1], area.distancia(p))

        anotado = [float("-inf")]

        def leer():
            f = self.vigia.capture.capture()
            p = posicion.leer_posicion(f)
            if p and time.monotonic() - anotado[0] >= self.ZONAS_CADA and not area.distancia(p):
                anotado[0] = time.monotonic()
                self.zonas().anotar(p, len(enemigos.carteles(f)))
                self.zonas().guardar(cada=60.0)
            return p

        c = area_caza.Cuidador(area, leer=leer,
                               apretar=lambda k: key_down(k) if self._send_keys and puede() else None, soltar=self._release,
                               dormir=run.stop.wait, reloj=time.monotonic, puede=puede, foto=self.vigia.capture.capture, **base)
        run.contadores = lambda: [(str(vueltas[0]), "vueltas")]
        log.info("Área: X %.0f a %.0f, Y %.0f a %.0f.", area.x0, area.x1, area.y0, area.y1)
        espera = self.AREA_CADA
        while not run.stop.wait(espera):
            espera = self.AREA_CADA
            if not puede():
                continue
            try:
                with self._mouse_lock:                     # mientras lo trae, nadie más mueve el mouse: se quedaría sin posición
                    t0 = time.monotonic()
                    listo = en_el_minimapa()
                    r = c.revisar(salio) if listo else None
            except Exception:
                log.exception("Área: no pude mirar dónde está")
                espera = 5.0
                continue
            if r == area_caza.SIN_LECTURA:
                sin_leer += 1
                if sin_leer % self.AREA_SIN_LEER == 0:
                    log.warning("Área: el mouse está en el minimapa y no puedo leer la posición (%d veces seguidas): lo acomodo.", sin_leer)
                    d = rev.a_pantalla(*CURSOR_CASA)
                    if d and puede():
                        with self._mouse_lock:             # salir y volver a entrar hace que el juego dibuje el cartel de nuevo
                            mouse.mover(d[0] - 60, d[1] + 60)
                            puesto[0], visto[:] = None, [mouse.posicion(), float("-inf")]
                            self._mouse_del_bot(run)
                if sin_leer == 3 * self.AREA_SIN_LEER:
                    self.vigia.avisar("area_sin_leer", "📍 No puedo leer la posición en el minimapa: hasta que la lea, no cuido el área de "
                                                       "caza.", cooldown=600)
            elif r is not None and r != area_caza.CORTADO:
                sin_leer = 0
            if r == area_caza.VOLVIO:
                vueltas[0], fallos = vueltas[0] + 1, 0
                run.volvio = time.monotonic()
                log.info("Área: adentro de nuevo en %d, %d (%.0f s).", *c.posicion, time.monotonic() - t0)
            elif r == area_caza.ADENTRO:
                fallos, lejos = 0, False
            elif r == area_caza.LEJOS and not lejos:
                lejos = True
                self.vigia.avisar("area_lejos", f"📍 Estoy en {c.posicion[0]}, {c.posicion[1]}, muy lejos del área de caza: no vuelvo "
                                                "solo. ¿Es otro mapa?", cooldown=0)
            elif r == area_caza.NO_PUDO:
                fallos, espera = fallos + 1, self.AREA_DESCANSO
                log.info("Área: no pude volver (quedé en %d, %d); pruebo de nuevo en %.0f s.", *c.posicion, espera)
                if fallos == 3:
                    self.vigia.avisar("area_trabado", f"📍 No puedo volver al área de caza: estoy en {c.posicion[0]}, {c.posicion[1]}. "
                                                      "Sigo probando.", cooldown=0, grave=True)

    BANDEROLAS_JSON = os.path.join(BASE_DIR, "control", PERFIL or "", "banderolas.json")

    _enlace = None

    def cuenta_banderolas(self):
        """La cuenta de Banderolas, una sola por bot: la de esta PC y, si `banderolas` en config.json dice dónde está el panel, la de todas.
        En la PC del panel alcanza con `meta_comun`; en las otras van `panel` (la dirección) y `codigo` (control/banderolas_codigo.txt)."""
        from auto_m2 import movil
        from core import cuenta_comun, recolector
        with self._enlace_lock:
            if self._enlace is None:
                cfg = load_config().get("banderolas")
                cfg = cfg if isinstance(cfg, dict) else {}
                panel, clave = str(cfg.get("panel") or ""), str(cfg.get("codigo") or "")
                if not panel and int(cfg.get("meta_comun", 0)):
                    panel, clave = "127.0.0.1", cuenta_comun.codigo(movil.token())
                if panel and ":" not in panel:
                    panel += f":{movil.PUERTO}"
                self._enlace = cuenta_comun.Enlace(
                    recolector.Cuenta(self.BANDEROLAS_JSON), f"http://{panel}/api/banderolas" if panel else "", clave,
                    str(cfg.get("nombre") or os.environ.get("COMPUTERNAME") or "PC"), int(cfg.get("meta", 0)), al_llegar=self._meta_banderolas)
            return self._enlace

    def _meta_banderolas(self) -> None:
        if self.vigia and self.active_id != "banderolas":      # el recolector avisa solo, cuando frena
            self.vigia.avisar("banderolas", f"🚩 Entre todas las PC llegamos a la meta: {self.cuenta_banderolas().total()} Banderolas.", cooldown=0, grave=True)

    def _recolector_loop(self, run: Run) -> None:
        """Modo Banderolas: core/recolector.py con la pantalla, el mouse y el teclado reales."""
        from auto_m2 import mouse
        from core import posicion, recolector, ventanas
        from core.radar import CURSOR_CASA
        if not self.vigia:
            log.warning("Sin vigía no puedo leer la pantalla")
            return
        cap, rev = self.vigia.capture, self.vigia.reviver()

        def puede() -> bool:
            return not run.stop.is_set() and game_focused() and not self._usuario()

        def leer():
            """La posición se lee con el mouse sobre la flecha del minimapa."""
            d = rev.a_pantalla(*CURSOR_CASA)
            if not d or not puede():
                return None
            if mouse.posicion() != d:
                if ventanas.tapa_el_minimapa(cap.capture()) and not self._despejar_minimapa(run.stop.wait):
                    return None
                with self._mouse_lock:
                    mouse.mover(*d)
                if run.stop.wait(0.3):
                    return None
            return posicion.leer_posicion(cap.capture())

        def clic(p) -> bool:
            d = rev.a_pantalla(*p)
            if not d or not puede():
                return False
            with self._mouse_lock:
                mouse.clic(*d)
            return True

        cfg = load_config().get("banderolas")
        cfg = cfg if isinstance(cfg, dict) else {}
        comun = self.cuenta_banderolas()
        cuenta = comun.cuenta
        r = recolector.Recolector(foto=cap.capture, clic=clic, leer=leer, puede=puede, parar=run.stop.is_set, dormir=run.stop.wait,
                                  apretar=lambda k: key_down(k) if self._send_keys and puede() else None, soltar=self._release,
                                  reloj=time.monotonic, radio=float(cfg.get("radio", 0)),
                                  sumar=cuenta.sumar, llego=comun.llego,
                                  avisar=lambda t: self.vigia.avisar("banderolas", f"🚩 {t[:1].upper()}{t[1:]}", cooldown=0))
        run.contadores = lambda: [(f"{comun.total()} de {comun.meta}" if comun.meta else str(r.juntadas), "banderolas"), (str(cuenta.de_hoy()), "hoy")]
        try:
            fin = r.correr()
        except Exception:
            log.exception("Banderolas: se cortó por un error")
            self.vigia.avisar("banderolas", "🚩 Se cortó el recolector de Banderolas por un error.", cooldown=0, grave=True)
            fin = None
        log.info("Banderolas: terminé (%s), %d juntadas en %d tramos; %d hoy, %d en total.", fin, r.juntadas, r.tramos, cuenta.dia, cuenta.total)
        if run.stop.is_set():
            return
        if fin == recolector.LLENO:
            self.vigia.avisar("inventario_lleno", "🎒 El inventario está lleno: freno el recolector de Banderolas.", cooldown=0, grave=True)
        elif fin == recolector.META:
            self.vigia.avisar("banderolas", f"🚩 Llegamos a la meta: {comun.total()} Banderolas. Freno el recolector.", cooldown=0, grave=True)
        elif fin == recolector.OTRO_LADO:
            self.vigia.avisar("banderolas", "🚩 El personaje apareció en otro lado del mapa: freno el recolector de Banderolas.", cooldown=0,
                              grave=True)
        self.stop()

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

        from core import atun, inventario, pesca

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

        # el orden del inventario: reponer gusanos en F1, matar los peces y tirar los muertos (core/limpieza_pesca.py)
        from auto_m2 import mouse
        from core import limpieza_pesca
        lcfg = cfg.get("limpieza", {})
        lcfg = lcfg if isinstance(lcfg, dict) else {}
        lbase = limpieza_pesca.Config()
        lconf = limpieza_pesca.Config(**{k: type(getattr(lbase, k))(lcfg[k]) for k in
                                         ("cada", "reponer", "matar", "tirar", "max_tirar", "piso", "piso2", "espera", "tambien", "min_libres") if k in lcfg})
        ocr = None
        if lconf.tirar and lconf.cada > 0:                    # sin lector de texto no se puede comprobar el cartel: no se tira nada
            try:
                from auto_m2.vigia_chat import motor_ocr
                ocr = motor_ocr()
            except Exception:
                log.exception("Pesca: no pude cargar el lector de texto; no tiro peces")

        def leer_texto(imagen) -> list:
            r = ocr(imagen)
            return [(t, float(b[:, 0].mean()), float(b[:, 1].mean())) for t, b in zip(r.txts or (), r.boxes if r.boxes is not None else ())]

        def con_mouse(accion, *puntos) -> None:
            while (not game_focused() or self._usuario()) and not run.stop.is_set():
                run.stop.wait(0.2)
            d = [rev.a_pantalla(int(x), int(y)) for x, y in puntos]
            if all(d) and not run.stop.is_set():
                with self._mouse_lock:
                    accion(d)

        desde = self._pesca_desde = self._sigue_desde or time.time()     # tras una pausa vale la hora en que empezó de verdad
        self._sigue_desde = None

        def mensaje(cuadros: list):
            from core import mensajes_pesca
            x0, y0, x1, y1 = mensajes_pesca.ZONA
            try:
                return mensajes_pesca.que_dice(t for f in cuadros for t in (ocr(f[y0:y1, x0:x1]).txts or ()))
            except Exception:
                log.exception("Pesca: no pude leer qué dijo el juego")
                return None

        def corte() -> str:                                   # se relee en cada ronda: se puede cambiar o sacar sin reiniciar
            c = load_config().get("pesca", {})
            return str(c.get("corte_a_baules") or "") if isinstance(c, dict) else ""

        limp = limpieza_pesca.Limpieza(
            ver=lambda: cap.capture(), mover=lambda x, y: con_mouse(lambda d: mouse.mover(*d[0]), (x, y)),
            clic=lambda x, y: con_mouse(lambda d: mouse.clic(*d[0]), (x, y)),
            clic_der=lambda x, y: con_mouse(lambda d: mouse.clic_derecho(*d[0]), (x, y)),
            arrastrar=lambda a, b: con_mouse(lambda d: mouse.arrastrar(*d), a, b), leer_texto=leer_texto if ocr else None,
            parado=run.stop.is_set, config=lconf, dormir=lambda s: run.stop.wait(s), aviso=aviso, evento=evento, caso=caso,
            memoria=Path(BASE_DIR) / "pesca" / "items_vistos.npz")

        p = Pescador(ver=lambda: cap.capture(), clic=lambda x, y: en_juego(clic_rapido, x, y),
                     clic_der=lambda x, y: en_juego(clic_derecho, x, y), tecla=tecla, cebo=cebo,
                     parado=run.stop.is_set, config=conf, dormir=lambda s: run.stop.wait(s), aviso=aviso,
                     evento=evento, caso=caso, seguir=seguir, pulsar=pulsar, buscar_pez=pez_en_inventario, buscar_atun=atun.boton,
                     tecla_vacia=pesca.acceso_vacio, reponer=limp.reponer, limpiar=limp.limpiar, cada_limpieza=lconf.cada,
                     poco_lugar=limp.poco_lugar, mensaje=mensaje if ocr else None, terminar=lambda: limpieza_pesca.toca_corte(corte(), desde, time.time()))
        run.contadores = lambda: [(str(p.res.aciertos), "aciertos"), (str(p.res.rondas), "tiros")]
        log.info("Pesca prendida · cebo: %s", f"tecla {conf.tecla_cebo.upper()}" if conf.tecla_cebo else f"clic der. en {cebo}")
        res = p.correr()
        log.info("Pesca terminó: %d rondas, %d aciertos, %d perdidas", res.rondas, res.aciertos, res.fallos)
        antes = bool(res.motivo_parada) and limpieza_pesca.cerca_de_corte(corte(), time.time())
        if antes:
            log.info("Pesca: se frenó cerca de la hora de corte (%s)", res.motivo_parada)
        if res.motivo_parada and not antes and not run.stop.is_set():
            self._cortar(run, res.motivo_parada)
        elif (res.terminado or antes) and not run.stop.is_set():         # hora programada: se deja de pescar y se arman los baúles
            log.info("Pesca: hora de corte (%s), paso a Cajas de pez", corte())
            self.vigia.avisar("pesca_corte", "🧩 Corté la pesca: empiezo a armar los baúles.", cooldown=0)
            limp.limpiar(solo_abierta=True)                   # lugar libre para los baúles
            if not run.stop.is_set():
                self.toggle("puzzle")

    def _puzzle_loop(self, run: Run) -> None:
        """Modo Cajas de pez: core/armador_puzzle.py con la pantalla y el mouse reales. Sin foco no toca nada."""
        from pathlib import Path
        if not self.vigia:
            log.warning("Sin vigía no puedo leer la pantalla")
            return
        from auto_m2 import mouse
        from core.armador_puzzle import Armador, Config
        from core.diario import nueva_sesion
        cfg = load_config().get("puzzle", {})
        cfg = cfg if isinstance(cfg, dict) else {}
        base = Config()
        conf = Config(**{k: type(getattr(base, k))(cfg[k]) for k in ("espera", "espera_cofre", "max_fallos", "max_cajas") if k in cfg})
        cap, rev = self.vigia.capture, self.vigia.reviver()
        diario = nueva_sesion(str(Path(BASE_DIR) / "vetas" / "puzzle_pesca" / "sesiones"))
        self._diario_actual = diario

        def en_juego(accion, *puntos) -> None:
            while (not game_focused() or self._usuario()) and not run.stop.is_set():     # el guardia frena si el foco no vuelve
                run.stop.wait(0.2)
            d = [rev.a_pantalla(int(x), int(y)) for x, y in puntos]
            if all(d) and not run.stop.is_set():
                with self._mouse_lock:
                    accion(d)

        def donde():
            (x, y), o = mouse.posicion(), rev.a_pantalla(0, 0)
            return (x - o[0], y - o[1]) if o else (0, 0)

        def abrir_eventos() -> None:                          # Ctrl+E: la lista de eventos del juego
            if game_focused() and not run.stop.is_set():
                key_down("ctrl")
                try:
                    run.stop.wait(0.05)
                    key_down("e")
                    run.stop.wait(0.08)
                    key_up("e")
                finally:
                    key_up("ctrl")

        def aviso(t: str) -> None:
            log.info("Cajas de pez: %s", t)
            self.vigia.avisar("puzzle", f"🧩 {t[:1].upper()}{t[1:]}.", cooldown=0)

        a = Armador(ver=lambda: cap.capture(), mouse=donde, mover=lambda x, y: en_juego(lambda d: mouse.mover(*d[0]), (x, y)),
                    clic=lambda x, y: en_juego(lambda d: mouse.clic(*d[0]), (x, y)),
                    clic_der=lambda x, y: en_juego(lambda d: mouse.clic_derecho(*d[0]), (x, y)),
                    arrastrar=lambda p, q: en_juego(lambda d: mouse.arrastrar(*d), p, q),
                    abrir_eventos=abrir_eventos, parado=run.stop.is_set, config=conf, dormir=lambda s: run.stop.wait(s), aviso=aviso,
                    evento=diario.evento, caso=diario.caso)
        run.contadores = lambda: [(str(a.res.cajas), "cajas"), (str(len(a.res.cofres)), "baúles")]
        log.info("Cajas de pez prendido%s", f" · hasta {conf.max_cajas} cajas" if conf.max_cajas else "")
        try:
            res = a.correr()
        except Exception:
            log.exception("Falló Cajas de pez")
            self._cortar(run, "cajas de pez: error inesperado (está en el log)")
            return
        log.info("Cajas de pez terminó: %d cajas, %d puestas, %d descartadas, %d baúles · %s", res.cajas, res.puestas, res.descartadas,
                 len(res.cofres), res.motivo_parada or "frenado")
        if res.motivo_parada and not run.stop.is_set():
            self._cortar(run, f"cajas de pez: {res.motivo_parada} ({res.cajas} cajas, {len(res.cofres)} baúles)")

    # -- dos cuentas (auto_m2/pareja.py) -------------------------------------
    def turno_prestado(self, parado: Optional[Callable[[], bool]] = None):
        """El mouse y el teclado por un rato. Con una sola cuenta no hace nada. Da False si no se lo dieron: entonces no hay que tocar nada
        (sin `parado`, espera hasta un minuto: el que lo pide puede ser el hilo del celular)."""
        if parado is None:
            tope = time.monotonic() + 60.0
            parado = lambda: time.monotonic() > tope                       # noqa: E731
        return self.pareja.turno.prestado(parado) if self.pareja else contextlib.nullcontext(True)

    def _poner_pareja(self, p: Optional[Pareja]) -> None:
        global _PAREJA
        self.pareja = _PAREJA = p

    def _armar_pareja(self) -> None:
        """Al prender Minar: si está pedida la segunda cuenta y se ve su ventana, abre su bot. Si no, mina una sola, como siempre."""
        cfg = load_config().get("segunda_cuenta")
        if soy_la_segunda():
            return
        self._poner_pareja(None)
        if not (isinstance(cfg, dict) and cfg.get("activa")):
            return
        mia = game_hwnd()
        tienda = [self._ventana_de_cuenta[c["nombre"]] for c in load_config().get("cuentas") or []
                  if c.get("rol") == "tienda" and c.get("nombre") in self._ventana_de_cuenta]
        suya = buscar_segunda(mia, GAME_WINDOW, tienda) if mia else None
        suya = suya or recordada()                         # la de la última vez puede estar esperando en «Elegir Servidor»
        if not suya or suya == mia or suya in tienda:
            self.vigia.avisar("segunda", "⛏️ No veo la segunda cuenta (tiene que estar adentro del juego, a la vista y en el mismo monitor): "
                                         "mino con una sola.", cooldown=0)
            return
        p = Pareja("lider", game_hwnd, suya)
        p.tablero.cerrar(agotada=False)                    # lo que haya quedado de otra corrida no vale
        self._poner_pareja(p)
        recordar(suya)
        self._segunda.prender(suya, mia)
        log.info("Minar con dos cuentas: la segunda espera en «Elegir Servidor» y va a la veta que pique esta.")

    _dejadas: List[Tuple[float, float]] = []               # las vetas que la segunda terminó en su última salida

    def _segunda_loop(self, run: Run) -> None:
        """La segunda cuenta: espera afuera, va a la veta que anotó la líder, la pica hasta que se agota y vuelve a esperar."""
        from core.cambio_canal import es_mundo
        from core.canal import leer_canal
        p, vigia = self.pareja, self.vigia
        from core.tablero import RECIENTE, destino
        salteada, fallas, libre_desde = None, 0, float("-inf")
        hechas: List[tuple] = []                           # (canal, x, y, número de anotación, hasta cuándo) de las que ya terminó

        def falta(t: Optional[dict]) -> Optional[tuple]:
            """La veta a la que hay que ir, o None. Una terminada no se repite con el mismo número, ni enseguida con otro: la anota la líder
            cuando se pasa a esta."""
            if not t or t["id"] == salteada:
                return None
            return destino(t, [h[:3] for h in hechas if h[3] == t["id"] or time.monotonic() < h[4]])
        contar = True                                      # la Lágrima: antes de salir, cuando la líder casi no usa el mouse

        def listo() -> bool:
            return p.adelante() and not run.stop.is_set()

        def ver():
            while not p.adelante() and not run.stop.wait(0.1):
                pass
            return vigia.capture.capture()
        try:
            while not run.stop.is_set():
                f = ver()
                mundo, t = es_mundo(f), p.tablero.vigente()
                if not mundo:
                    vigia.cambiando_canal = True           # afuera a propósito: que el vigía no la dé por desconectada
                if falta(t):
                    r = t["canal"] if mundo and leer_canal(f) == t["canal"] else self._cambiar_canal(t["canal"], ver, listo, run)
                    if run.stop.is_set():
                        break
                    if r == t["canal"]:
                        vigia.cambiando_canal, fallas = False, 0
                        ahora = p.tablero.vigente()        # mientras entraba pudo cambiar: aparecer otra Lágrima o agotarse una
                        t = ahora if ahora and ahora["id"] == t["id"] else t
                        va = falta(t)
                        if va is None:
                            continue
                        self._dejadas = []
                        fin = self._mineria_loop(run, objetivo=va)
                        log.info("Segunda cuenta: terminé con la veta (%s).", fin)
                        hasta = time.monotonic() + RECIENTE
                        hechas = hechas[-20:] + [(t["canal"], x, y, t["id"], hasta) for x, y in [va[:2], *self._dejadas]]
                        libre_desde, contar = time.monotonic(), True
                    else:                                  # lleno, le pegaban o no entró
                        fallas += 1
                        if fallas >= 3:
                            salteada, fallas = t["id"], 0
                            vigia.avisar("segunda", f"⛏️ No pude entrar al CH{t['canal']} ({r or 'falló'}): espero la próxima veta.", cooldown=0)
                        run.stop.wait(5.0)
                elif mundo and time.monotonic() - libre_desde >= 10.0:      # un rato por si la líder encuentra otra en el mismo canal
                    if contar:
                        contar = False
                        d = getattr(self, "_diario_actual", None)
                        self._contar_lagrima(run, d.evento if d else lambda *a, **k: None)
                        continue                           # mientras contaba pudo aparecer otra veta
                    if self._cambiar_canal(0, ver, listo, run) != 0:
                        run.stop.wait(10.0)
                else:
                    run.stop.wait(0.5)
        except Exception:
            log.exception("Se cortó la segunda cuenta")
            self._cortar(run, "minar: error, ver el log")
        finally:
            p.turno.soltar()
            try:                                           # si quedó en «Elegir Servidor», no es que se desconectó
                vigia.cambiando_canal = not es_mundo(vigia.capture.capture())
            except Exception:
                vigia.cambiando_canal = False

    def _mineria_loop(self, run: Run, objetivo=None) -> Optional[str]:
        """Modo Minar: core/minero.py con la pantalla, el mouse y el teclado reales. Sin foco no mira ni toca nada: espera.
        `objetivo` (x, y, tipo): la segunda cuenta va a esa veta; devuelve por qué terminó."""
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
        if objetivo is None:
            self._armar_pareja()
        pareja = self.pareja
        if pareja:
            conf.aviso_lagrima = min(conf.aviso_lagrima, 120.0)      # que ninguna quede parada al lado de la veta sin que se sepa
            conf.sin_resultado = min(conf.sin_resultado, 45.0)
            conf.intento_largo = min(conf.intento_largo, 33.0)       # de 2.473 intentos terminados, 12 pasaron de 30 s y 4 de 35 (29/12)

        def listo() -> bool:
            return game_focused() and not run.stop.is_set()

        def ver():
            if not en_el_juego():
                t0 = time.monotonic()
                soltar_todo()                              # si venía caminando, la W no puede quedar apretada en otra ventana
                while not en_el_juego() and not run.stop.wait(0.1):
                    pass
                pausado[0] += time.monotonic() - t0
            if pareja and pareja.turno.en_uso and not game_focused() and not run.stop.is_set():
                pareja.traer()                             # es mi turno y tocaste la ventana de la otra cuenta
            return cap.capture()

        def en_juego(accion, x: int, y: int) -> None:
            with self.turno_prestado(run.stop.is_set) as ok:
                d = rev.a_pantalla(int(x), int(y))
                if ok and d and listo():
                    with self._mouse_lock:                 # si el celular está mirando el inventario, espera
                        accion(*d)
                else:
                    log.info("Minar: mouse descartado (ventana del juego %s, foco %s)", d, game_focused())

        def tecla(k: str) -> None:
            with self.turno_prestado(run.stop.is_set) as ok:
                if ok and listo():
                    with self._lock:
                        self._tap(k)

        def reloj() -> float:
            return time.monotonic() - pausado[0] - (pareja.turno.esperado if pareja else 0.0)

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

        log.info("Minar: acomodo la cámara (lejos y desde arriba)")
        with self.turno_prestado(run.stop.is_set):
            camara_arriba()                                # siempre al prender, también a mano o desde el celular (Mateo, 24/12)
        al_lado, caminante = bool(cfg.get("al_lado", False)), None      # true: ya estás parado junto a la veta, pica esa y termina
        if not al_lado:
            from core.caminante import Caminante
            from core.mapa import Mapa
            mapa = Mapa.cargar(Path(BASE_DIR) / "mapas" / "templo_hwang.json", "templo_hwang")
            caminante = Caminante(ver=ver, apretar=lambda k: key_down(k) if self._send_keys and listo() else None,
                                  soltar=lambda k: self._release(k), mapa=mapa, dormir=lambda s: run.stop.wait(s), reloj=reloj,
                                  foco=listo, aviso=lambda t: log.info("Minar: %s", t))
        diario = nueva_sesion(str(Path(BASE_DIR) / "vetas" / ("mineria_segunda" if objetivo else "mineria")), conservar=30, clase=DiarioMineria,
                              dejar=("eventos.csv", "vetas.csv", "resumen.csv"))
        self._diario_actual = diario
        self.golpes.olvidar()
        m = Minero(ver=ver, clic=lambda x, y: en_juego(mouse.clic, x, y), clic_der=lambda x, y: en_juego(mouse.clic_derecho, x, y),
                   tecla=tecla, seguir=lambda x, y: en_juego(mouse.mover, x, y), parado=run.stop.is_set, config=conf,
                   dormir=lambda s: run.stop.wait(s), reloj=reloj, al_lado=al_lado, caminante=caminante,
                   pegan=self.golpes.bajo_ataque, cambiar=lambda n: self._cambiar_o_atender(n, ver, listo, run), evento=diario.evento, caso=diario.caso, ciclo_veta=diario.ciclo_veta,
                   aviso=lambda t: self.vigia.avisar("mineria", f"⛏️ Minar: {t.replace('_', ' ')}.", cooldown=0),
                   muestra_roca=self._muestras_roca(), contar=None if objetivo else lambda: self._contar_lagrima(run, diario.evento),
                   turno=pareja.turno if pareja else None, objetivo=objetivo)
        if pareja:                                         # cada una dice a qué veta va: si hay dos Lágrimas, la otra elige la que queda
            def voy(v) -> None:
                pareja.tablero.voy(pareja.nombre, m.canal, v.x if v else None, v.y if v else None)
            m.al_elegir = voy
            m.de_la_otra = lambda v: pareja.tablero.de_la_otra(pareja.nombre, m.canal, v.x, v.y)
            if objetivo:
                m.la_pica = lambda v: pareja.tablero.la_pica(m.canal, v.x, v.y)
                m.al_picar, m.al_dejar = voy, lambda v, motivo: self._dejadas.append((v.x, v.y))
        if pareja and not objetivo:                        # la líder anota la veta cuando la está picando, no antes: así la otra no va de más
            def al_picar(v) -> None:
                if m.canal and v.x is not None:
                    o = m.otra_lagrima()
                    anotada[0] = pareja.tablero.publicar(m.canal, v.x, v.y, v.tipo, (o.x, o.y, o.tipo) if o else None)
                    voy(v)

            def al_dejar(v, motivo: str) -> None:
                if anotada[0] is not None:
                    pareja.tablero.cerrar(anotada[0], agotada=motivo in ("agotada", "desaparecio"))
            anotada = [None]
            m.al_picar, m.al_dejar = al_picar, al_dejar
        if pareja:
            m.la_dejo = lambda v: pareja.tablero.la_dejo(pareja.nombre, m.canal, v.x, v.y)
            m.sin_verla = lambda v, n: pareja.tablero.sin_verla(pareja.nombre, m.canal, v.x, v.y, n)
        log.info("Minar prendido · registro en %s", os.path.dirname(diario.carpeta))
        self._minero_actual = m
        try:
            m.correr()
        except Exception:
            log.exception("Se cortó la minería")
            self._cortar(run, "minar: error, ver el log")
            return None
        finally:
            self._minero_actual = None
            if caminante:
                caminante.camino.soltar_todo()
            if pareja:
                pareja.turno.soltar()
                pareja.tablero.voy(pareja.nombre, None, None, None)
                if not objetivo:
                    pareja.tablero.cerrar(agotada=False)
        if objetivo:
            return m.terminado
        if m.terminado and not run.stop.is_set():
            self.vigia.avisar("mineria", f"⛏️ Minar terminó: {m.terminado.replace('_', ' ')}.{lagrima_en_texto(' Lágrima: ', bool(pareja))}", cooldown=0)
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
        if self.pareja:                                    # son ~25 s casi todos de esperar: el mouse se pide solo para cada clic
            self.pareja.turno.soltar()
        try:
            return self._cambiar_canal_ya(n, ver, listo, run, antes_de_jugar)
        finally:
            self._cambiando_canal = False

    def _cambiar_canal_ya(self, n: int, ver, listo, run: Run, antes_de_jugar=None):
        """Esc → Salir → CHn → OK → Jugar (core/cambio_canal.py). El canal al que entró, "golpes", "lleno" o None. Con `n` 0 se queda en
        «Elegir Servidor» y devuelve 0."""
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

        def prestado():
            return self.turno_prestado(lambda: run.stop.is_set() and not (cam and cam[0].comprometido and en_el_juego()))

        def clic(x: int, y: int) -> None:
            with prestado() as ok:
                if ok:
                    clic_ya(x, y)

        def clic_ya(x: int, y: int) -> None:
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
            with prestado() as ok:
                ver()
                if ok and seguir():
                    self.tocar(k)

        self.vigia.cambiando_canal = True                  # el vigía no tiene que frenar todo al ver «Elegir Servidor»
        try:
            c = Cambiador(ver, clic, tecla, lambda t: log.info("%s", t), dormir, cancelar=run.stop.is_set,
                          golpeado=self.golpes.bajo_ataque, antes_de_jugar=antes_de_jugar)
            cam.append(c)
            if n == 0:
                return 0 if c.estacionar() else "golpes" if c.por_golpes else None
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
        finally:                                           # la segunda puede quedar afuera a propósito: lo decide su bucle
            self.vigia.cambiando_canal = bool(self.pareja and self.pareja.segunda)

    # -- lo que muestran los paneles ------------------------------------------

    def cifras(self) -> List[Tuple[str, str]]:
        """Hasta tres (valor, nombre) del modo que está andando: las muestran igual la PC y el celular."""
        run = self._run
        if run is None or run.stop.is_set():
            return []
        try:
            r = list(run.contadores())
            if run.mode_id == "minar":
                lag = lagrima_de_las_dos(bool(self.pareja))
                if lag:
                    r = [(f"{lag['total']:,}".replace(",", ".") + ("+" if lag.get("dudosas") else ""), "Lágrima"), (f"+{lag.get('hoy', 0)}", "hoy")]
            elif run.mode_id == "exp" and self.vigia and self.vigia.rend.activa():
                r = [(f"+{self.vigia.rend.ganado:.1f} %".replace(".", ","), "experiencia")] + r
        except Exception:
            log.exception("No pude armar los datos del modo")
            r = []
        m = int(time.time() - run.desde) // 60
        return [(f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d}", "andando")] + r[:2]

    def lagrima_por_cuenta(self) -> str:
        """« · cuentas: 711 + 389» mientras se mina con las dos; si no, nada."""
        d = lagrima_de_las_dos() if self.pareja and self.active_id == "minar" else None
        return " · cuentas: " + " + ".join(f"{c['total']:,}".replace(",", ".") for c in d["cuentas"]) if d and len(d["cuentas"]) > 1 else ""

    # -- pausa por foco ------------------------------------------------------

    _sigue_desde: Optional[float] = None

    @property
    def pausado(self) -> bool:
        return bool(self._run and self._run.pausado and not self._run.stop.is_set())

    def perdio_foco(self, causa: str) -> None:
        """El guardia vio que el juego perdió el foco con un modo que usa el mouse (Mateo, 27/12: antes se frenaba y no volvía). Corta
        la corrida y deja otra del mismo modo en pausa: si volvés al juego dentro de 5 min, avisa y sigue; si no, frena."""
        run = self._run
        if run is None or run.stop.is_set() or run.pausado:
            return
        if run.mode_id not in MODES:                       # la tienda no se retoma sola
            self.parar(causa)
            return
        run.stop.set()
        soltar_todo()
        nueva = Run(run.mode, run.mode_id)
        nueva.pausado = True
        self._run = nueva
        log.info("%s en pausa: %s", run.mode.name, causa)
        if self.vigia:
            self.vigia.avisar("foco", f"⏸ {run.mode.name} en pausa: saliste del juego. Si volvés en menos de "
                                      f"{ESPERA_FOCO_S / 60:.0f} min, sigue solo.", cooldown=60)
        threading.Thread(target=self._pausa_loop, args=(nueva, causa), daemon=True).start()

    def _pausa_loop(self, run: Run, causa: str) -> None:
        limite, volvio, paso = time.monotonic() + ESPERA_FOCO_S, None, 0.25
        while not run.stop.wait(paso):
            ahora = time.monotonic()
            if not en_el_juego():
                volvio = None
                if ahora >= limite:
                    self.parar(f"{causa} y no volvió en {ESPERA_FOCO_S / 60:.0f} min")
                    return
            elif volvio is None:
                volvio = ahora
                log.info("%s: volviste al juego, sigo en %.0f s", run.mode.name, AVISO_FOCO_S)
                if self.vigia:
                    self.vigia.avisar("foco_vuelve", f"▶ Volviste al juego: en {AVISO_FOCO_S:.0f} s sigo con {run.mode.name}. "
                                                     f"Con {STOP_HOTKEY} lo frenás.", cooldown=10)
            elif ahora - volvio >= AVISO_FOCO_S and not self._usuario():
                break
        if run.stop.is_set():
            return
        modo = self._al_volver(run.mode_id, run.stop) if self.vigia else run.mode_id
        if run.stop.is_set() or self._run is not run:      # lo frenaste en la cuenta, o prendiste otro
            return
        self._sigue_desde = getattr(self, "_pesca_desde", None) if modo == "pesca" else None
        run.stop.set()
        self.toggle(modo)
        if not self.active:                                # no se pudo prender (por ejemplo, se cerró el juego)
            self._sigue_desde = None

    # -- autocaza trabada ----------------------------------------------------

    def destrabar_autocaza(self) -> bool:
        """Mucho rato sin subir la EXP: detiene el auto caza del juego y lo vuelve a encender. False si ahora no se puede tocar."""
        run = self._run
        if run is None or run.stop.is_set() or run.mode_id != "exp" or not run.arrancado.is_set():
            return False
        if not game_focused() or self._usuario():
            return False
        tecla = next((str(a[1]) for a in run.mode.on_start if a[0] == "autocaza"), None)
        if tecla is None:
            return False

        def correr() -> None:
            run.attacks.clear()
            try:
                rev = self.vigia.reviver()
                if rev.traer_juego() and rev.detener_autocaza(tecla) and not run.stop.is_set():
                    time.sleep(1.5)
            except Exception:
                log.exception("Falló el reinicio del auto caza")
            finally:
                run.attacks.set()
            if not run.stop.is_set():
                self._autocaza(run, tecla)
        threading.Thread(target=correr, daemon=True).start()
        return True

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
        canal = getattr(getattr(self, "_minero_actual", None), "canal", None) or getattr(self.vigia, "canal_visto", None)
        self.stop()
        run = self._run = Run(RECONECTAR, "reconectar")
        self.vigia.cambiando_canal = True                  # «Elegir Servidor» es esperado: el vigía no tiene que frenar esto
        threading.Thread(target=self._reconectar_loop, args=(run, modo_id, canal if canal in range(1, 7) else _ultimo_canal()),
                         daemon=True).start()
        return True

    def _reconectar_loop(self, run: Run, modo_id: str, canal: int) -> None:
        motivo, entro = "", None
        try:
            esperas = ESPERAS_BANDEROLAS if modo_id == "banderolas" else ESPERAS_RECONEXION
            for n, espera in enumerate(esperas, 1):
                log.info("Reconexión: intento %d de %d en %d s.", n, len(esperas), espera)
                if n == len(ESPERAS_RAPIDAS) + 1:
                    self.vigia.avisar("reconexion", "🔌 Sigo sin poder entrar: pruebo cada 10 minutos, hasta "
                                      f"{round(sum(esperas[len(ESPERAS_RAPIDAS):]) / 3600)} horas. Con 0 lo frenás.",
                                      cooldown=0, grave=True)
                if run.stop.wait(espera):
                    return
                entro, motivo, seguir = self._volver_a_entrar(run, canal)
                if run.stop.is_set():
                    return
                if entro:
                    modo_id = self._al_volver(modo_id, run.stop)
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
        self.toggle(modo_id)
        self.vigia.avisar("reconexion", f"🔌 Me reconecté ({entro}) y sigo con {MODES[modo_id].name}.", cooldown=0)

    AFUERA = ("servidores", "personajes", "lleno", "sesion", "cancelar")

    def _al_volver(self, modo_id: str, parado: threading.Event) -> str:
        """Ya está de nuevo en el juego: deja todo como lo necesita el modo. Pesca y Cajas de pez usan el inventario abierto, y al
        entrar está cerrado. Devuelve el modo que sigue: si la hora de corte de la pesca pasó mientras estaba afuera, los baúles."""
        if modo_id == "exp":
            parado.wait(4.0)                               # recién cargado el mundo, el juego tarda en abrir la ventana de la K (28/12)
        if modo_id not in ("pesca", "puzzle"):
            return modo_id
        from core import limpieza_pesca, ventanas
        for _ in range(3):                                 # a veces el juego no toma la I
            if parado.wait(2.0) or ventanas.abierta(self.vigia.capture.capture(), "inventario"):
                break
            self.tocar("i")
        cfg = load_config().get("pesca", {})
        corte = str(cfg.get("corte_a_baules") or "") if isinstance(cfg, dict) else ""
        if modo_id == "pesca" and limpieza_pesca.toca_corte(corte, getattr(self, "_pesca_desde", time.time()), time.time()):
            log.info("Reconexión: pasó la hora de corte (%s) mientras estaba afuera, sigo con Cajas de pez", corte)
            return "puzzle"
        return modo_id

    def _cortar(self, run: Run, causa: str) -> None:
        """Un modo no puede seguir. Si es porque el juego quedó afuera (se desconectó y el modo se dio cuenta antes que el vigía),
        reconecta; si no, frena y avisa."""
        if run.stop.is_set():
            return
        try:
            from core.cambio_canal import UMBRAL, pantalla
            f = self.vigia.capture.capture()
            afuera = any(pantalla(f, k) >= UMBRAL for k in self.AFUERA)
        except Exception:
            log.exception("No pude mirar si el juego se desconectó")
            afuera = False
        if afuera and self._run is run:
            log.warning("%s: %s, y el juego está afuera: reconecto", run.mode.name, causa)
            registrar_parada(f"se desconectó ({causa})", run.mode.name)
            self.reconectar(run.mode_id)
        else:
            self.parar(causa)

    def _volver_a_entrar(self, run: Run, canal: int) -> Tuple[Optional[str], str, bool]:
        with self.turno_prestado(run.stop.is_set) as ok:
            return self._volver_a_entrar_ya(run, canal) if ok else (None, "lo frenaron.", False)

    def _volver_a_entrar_ya(self, run: Run, canal: int) -> Tuple[Optional[str], str, bool]:
        """Un intento. (dónde entró o None, por qué no, ¿vale la pena otro intento?)."""
        from core.cambio_canal import JUGAR, UMBRAL, Cambiador, _Cancelado, boton_ok, es_mundo, pantalla
        if not self.vigia.reviver().traer_juego():
            return None, "no pude traer el juego al frente.", True
        foto = self.vigia.capture.capture
        c = Cambiador(foto, self._clic_menu, self.tocar, lambda t: log.info("%s", t), run.stop.wait, cancelar=run.stop.is_set)
        guardar = getattr(self.vigia, "guardar_captura", lambda f, nombre: None)
        c.al_ver_cartel = lambda f: guardar(f, "cartel_al_entrar")
        try:
            with self._mouse_lock:
                f = foto()
                if boton_ok(f) and not es_mundo(f):        # un cartel puesto (el de cuenta desconectada, 28/12): tapa los botones de atrás
                    log.info("Reconexión: hay un cartel puesto, le doy OK.")
                    guardar(f, "cartel_reconexion")
                    c._cerrar_aviso()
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
                mayuscula = c.isupper() and self._send_keys      # `keyboard` aprieta la tecla sin Shift: «V» salía «v»
                try:
                    if mayuscula:
                        key_down("shift")
                        time.sleep(random.uniform(0.04, 0.08))
                    if c.isascii() or not self._send_keys:
                        self.tocar("space" if c == " " else c.lower())
                    else:                                    # «á» no es una tecla: va como texto
                        vigia_mod.marcar_envio()
                        with self._lock:
                            keyboard.write(c)
                finally:
                    if mayuscula:
                        key_up("shift")
                time.sleep(random.uniform(0.05, 0.11))
        finally:
            self._escribio = time.time() + 1.0

    tienda_publica = False

    def tienda(self, publicar: bool = False, ventana: Optional[int] = None, cerrar: bool = False) -> str:
        """Arma la tienda en un hilo. Sin `publicar=True` se detiene antes del OK que la publica. `ventana`: la cuenta de la
        tienda recién abierta desde el launcher. `cerrar`: antes cierra la que está publicada (Mateo, 31/12)."""
        if self.active:
            raise Rechazo(f"está prendido «{self.active}»: frenalo primero")
        if self._cambiando_canal or not self.vigia:
            raise Rechazo("ahora no: está cambiando de canal")
        previa = windows.ventana_fija() if windows.ventana_fija_viva() else None
        self._tomar_ventana(ventana)
        if ventana and previa != ventana:                  # al terminar vuelve a la de antes: la autocaza no tiene que ir a la tienda
            self._ventana_previa = (previa,)
        self.tienda_publica = publicar is True             # para pintar la fila que corresponde en el HUD
        run = self._run = Run(TIENDA, "tienda")
        self.vigia.cambiando_canal = True                  # arranca en «Elegir Servidor»: el vigía no tiene que tomarlo por desconexión
        log.info("Tienda: arranco (%s).", "PUBLICA al final" if publicar is True else "prueba, sin publicar")
        threading.Thread(target=self._tienda_loop, args=(run, publicar is True, cerrar is True), daemon=True).start()
        return "arrancó la tienda " + ("y la PUBLICA al final" if publicar is True else "en prueba: no la publica")

    RECARGA_CADA, RECARGA_OTRA_VEZ = 3600.0, 3.0       # una mirada por hora (Mateo, 31/12); vacía, dos más seguidas para confirmarlo

    def recargar_tienda_loop(self, stop: threading.Event) -> None:
        """Cuando la tienda publicada quedó vacía, la cierra, la vuelve a abrir y carga lo que haya (Mateo, 31/12). Solo mira, con una captura por
        hora, y solo la toca sin ningún modo prendido. `"tienda": {"recargar": false}` en config.json lo apaga."""
        while not stop.wait(self.RECARGA_CADA):
            try:
                self._recargar_si_vacia(stop)
            except Rechazo as e:
                log.info("Tienda: no la pude recargar ahora: %s.", e)
            except Exception:
                log.exception("Tienda: no pude mirar si quedó vacía")

    def _recargar_si_vacia(self, stop: threading.Event) -> bool:
        from auto_m2 import clientes
        from core.tienda import cartel_propio, ver_publicada
        if not (load_config().get("tienda") or {}).get("recargar", False):
            return False

        def vacia(h: int) -> bool:
            f = clientes.foto(GAME_WINDOW, str(h))
            casilleros = ver_publicada(f) if f is not None else None
            if casilleros is not None:
                self._tienda_tapada = False
            elif f is not None and not self._tienda_tapada and cartel_propio(f):     # publicada pero con la ventana cerrada: no se ve qué queda
                self._tienda_tapada = True
                self.vigia.avisar("tienda_tapada", "🛒 La tienda está publicada pero con su ventana cerrada: no veo si se vació. "
                                                   "Abrila con un clic en su cartel y la sigo mirando.", cooldown=0)
            return casilleros is not None and not any(casilleros)
        for h in clientes.ventanas_del_juego(GAME_WINDOW):
            if not vacia(h) or stop.wait(self.RECARGA_OTRA_VEZ) or not vacia(h) or stop.wait(self.RECARGA_OTRA_VEZ) or not vacia(h):
                continue
            if self.active or self._cuenta_en_curso or self._usuario():
                que = f"está prendido «{self.active}»" if self.active else "la PC está en uso"
                self.vigia.avisar("tienda_vacia", f"🛒 La tienda quedó vacía. No la recargo porque {que}; vuelvo a mirar en una hora.", cooldown=0)
                return False
            log.info("Tienda: quedó vacía, la cierro y la vuelvo a cargar.")
            self.tienda(publicar=True, ventana=h, cerrar=True)
            return True
        return False

    def _soltar_la_tienda(self) -> None:
        """Después de armar la tienda en otra ventana, el bot vuelve a la que manejaba. Si no tenía, a la única otra que haya; si no, a ninguna."""
        previa, self._ventana_previa = self._ventana_previa, None
        if not previa or not GAME_WINDOW:
            return
        h = previa[0]
        if not h or not windows.existe(h):
            from auto_m2 import clientes
            otras = [v for v in clientes.ventanas_del_juego(GAME_WINDOW) if v != windows.ventana_fija()]
            h = otras[0] if len(otras) == 1 else None
        windows.fijar_ventana(h, GAME_WINDOW)

    def _tienda_loop(self, run: Run, publicar: bool, cerrar: bool = False) -> None:
        from core.tienda import Frenado, Problema
        texto, grave = "", True
        try:
            with self._mouse_lock:
                texto, grave = self._armar_tienda(run, publicar, cerrar) if cerrar else self._armar_tienda(run, publicar), False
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
            self._soltar_la_tienda()
            self._ultima_tienda = texto
            self.vigia.avisar("tienda", f"🛒 Tienda: {texto}.", cooldown=0, grave=grave)

    def _armar_tienda(self, run: Run, publicar: bool, cerrar: bool = False) -> str:
        from auto_m2 import mouse
        from core.tienda import Problema, Tendero, precios_de_baules
        baules = precios_de_baules(load_config().get("tienda"))      # antes de tocar nada: un precio mal escrito frena acá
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

        if not cerrar:                                     # con la tienda abierta ya está en su lugar
            self._llegar_a_la_tienda(run, foto, clic)
        self.vigia.cambiando_canal = False
        t = Tendero(foto, clic, lambda x, y: mouse.clic_derecho(*en_pantalla((x, y))),
                    lambda a, b: mouse.arrastrar(en_pantalla(a), en_pantalla(b)), lambda x, y: mouse.mover(*en_pantalla((x, y))),
                    self.tocar, lambda s: self._escribir(s, run), lambda s: log.info("%s", s), run.stop.wait,
                    frenado=lambda: run.stop.is_set() or not game_focused(), publicar=publicar,
                    baules=baules, solo=("lagrima",) if cerrar else ())      # el nombre de ahora dice Lágrimas (Mateo, 31/12)
        if cerrar:
            return t.renovar(lambda f: self.vigia.guardar_captura(f, "tienda_cerrar"))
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
                if action[0] == "preparar":
                    self._preparar(run, tuple(action[1]))
                elif action[0] == "autocaza":  # fuera de _do: usa el mouse y toca teclas por su cuenta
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
        with self.turno_prestado() as ok:
            if ok:
                with self._lock:
                    self._tap(key, 0.08)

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
        if not MODES[mode_id].mineria and self.pareja and not soy_la_segunda():       # la segunda cuenta es solo para Minar
            self._segunda.apagar()
            self._poner_pareja(None)
        run = self._run = Run(MODES[mode_id], mode_id)
        log.info("%s activado", run.mode.name)
        if run.mode.pesca:
            threads = [lambda: self._pesca_loop(run), lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
        elif run.mode.puzzle:
            threads = [lambda: self._puzzle_loop(run), lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
        elif run.mode.mineria:
            threads = [lambda: self._segunda_loop(run) if soy_la_segunda() else self._mineria_loop(run), lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
        elif run.mode.banderolas:
            threads = [lambda: self._recolector_loop(run), lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
        else:
            threads = [lambda: self._attack_loop(run), lambda: self._start_actions(run),
                       lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
            threads += [lambda i=i, a=a: self._timer_loop(run, i, a) for i, a in run.mode.timers]
            if mode_id == "exp":
                threads += [lambda: self._area_loop(run), lambda: self._invocar_loop(run),
                            lambda: self._baules_loop(run), lambda: self._munecos_loop(run), lambda: self._pocion_larga_loop(run),
                            lambda: self._efectos_loop(run), lambda: self._sin_rojas_loop(run)]
        self._item_hp_vivo = False
        if not (run.mode.pesca or run.mode.puzzle or run.mode.mineria or run.mode.banderolas) and self._preparar_item_hp(run):
            threads.append(lambda: self._item_hp_loop(run))
        for target in threads:
            threading.Thread(target=target, daemon=True).start()

    def frenar(self) -> None:
        """Freno manual (tecla 0, botón del HUD o volver a apretar el modo): además del bot,
        detiene el auto caza del juego, que si no sigue caminando y atacando solo."""
        run = self._run
        activo = run.mode if run and not run.stop.is_set() else None
        self._frenado_en = time.time()
        self._segunda.apagar()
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

    def _mouse_aparte(self) -> None:
        """El mouse al medio de la pantalla: encima de un ítem o de una pestaña del inventario, su cartelito tapa el título."""
        from auto_m2.mouse import mover
        destino = self.vigia.reviver().a_pantalla(400, 330)
        if destino and game_focused():
            mover(*destino)

    def con_inventario(self, hacer: Callable, parado: Callable[[], bool] = lambda: False, pausa: float = 15.0):
        with self.turno_prestado() as ok:
            if not ok:
                raise Rechazo("ahora no: el juego no está adelante o la otra cuenta está usando el mouse")
            return self._con_inventario_ya(hacer, parado, pausa)

    EQUIPO_POSADO = 0.4

    def ver_equipo(self, carpeta: str) -> str:
        """Lo que lleva puesto, pieza por pieza (Mateo, 31/12): abre el equipamiento, se posa en cada casilla sin hacer clic y guarda una captura
        con su cartel. Deja las ventanas como estaban. Sirve con la autocaza prendida: las pociones van por otro lado."""
        import cv2
        from auto_m2.mouse import mover
        from core import ventanas
        if self._cambiando_canal:
            raise Rechazo("ahora no: está cambiando de canal")
        with self.turno_prestado() as ok:
            if not ok or not self.vigia.reviver().traer_juego():
                raise Rechazo("ahora no: el juego no está adelante o la otra cuenta está usando el mouse")
            foto = self.vigia.capture.capture
            with self._mouse_lock:
                estaba = ventanas.abierta(foto(), "inventario")
                try:
                    for _ in range(4):                     # la I abre y cierra las dos: con solo el inventario a la vista, primero lo cierra
                        if ventanas.abierta(foto(), "equipamiento"):
                            break
                        self.tocar("i")
                        time.sleep(0.7)
                    t = ventanas.titulo(foto(), "equipamiento")
                    if t is None:
                        raise RuntimeError("no se abrió la ventana de equipamiento (probá de nuevo)")
                    os.makedirs(carpeta, exist_ok=True)
                    for n, (dx, dy) in enumerate(ventanas.EQUIPO):
                        d = self.vigia.reviver().a_pantalla(t[0] + dx, t[1] + dy)
                        if not d or not game_focused():
                            raise RuntimeError("el juego perdió el foco: no terminé de mirar el equipo")
                        mover(*d)
                        time.sleep(self.EQUIPO_POSADO)
                        cv2.imwrite(os.path.join(carpeta, f"pieza_{n:02d}.png"), foto())
                finally:
                    if game_focused():
                        c = ventanas.cruz(foto(), "equipamiento")
                        if c:
                            self._clic_menu(*c)
                            time.sleep(0.5)
                        if ventanas.abierta(foto(), "inventario") != estaba:
                            self.tocar("i")
        return carpeta

    def _con_inventario_ya(self, hacer: Callable, parado: Callable[[], bool], pausa: float):
        """Abre el inventario, cierra la ventana de equipamiento de arriba (con el mouse encima de un ítem su cartel tapaba todo, Mateo
        15/12), corre el mouse a un lugar vacío, llama a `hacer(foto)` y lo cierra. Tiene el mouse todo ese rato: el minero espera para
        hacer clic, y por `pausa` s no le cierra la ventana. Con la tienda publicada lo deja abierto: así se ve, en el juego y en el
        celular, lo que queda sin vender. `parado()`: si lo frenan, no toca nada más."""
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

        reposo = self._mouse_aparte

        def esperar(nombre: str, abierta: bool) -> bool:
            for _ in range(8):
                time.sleep(0.25)
                if ventanas.abierta(foto(), nombre) == abierta:
                    return True
            return False

        with self._mouse_lock:
            if m:
                m.pausar_ventana(pausa)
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
                return hacer(foto)
            finally:
                cerrar = ("equipamiento",) if publicada else ("inventario", "equipamiento")
                for nombre in () if parado() else cerrar:                                  # cerrar por la cruz: la I abre las dos de nuevo
                    c = ventanas.cruz(foto(), nombre)
                    if c:
                        self._clic_menu(*c)
                        esperar(nombre, False)
                if m:
                    m.pausar_ventana(0.0)

    def _contar_lagrima(self, run: Run, evento: Callable[..., None]) -> None:
        """Suma las pilas de Mineral Lágrima de Cielo de las cuatro páginas y lo guarda. Lo llama el minero cuando no está picando."""
        import json
        from core import lagrima, tienda, ventanas
        if not self._send_keys or not en_el_juego():
            return
        ruta = LAGRIMA_SEGUNDA if soy_la_segunda() else LAGRIMA
        por_que = [""]

        def no(motivo: str, foto) -> None:                 # queda la captura para saber por qué (28 y 29/12: falló todas las veces)
            import cv2
            por_que[0] = f" ({motivo})"
            with contextlib.suppress(Exception):
                cv2.imwrite(os.path.join(BASE_DIR, "control", "contar_fallo_segunda.png" if soy_la_segunda() else "contar_fallo.png"), foto())

        def leer(foto):
            paginas = []
            for n in range(4):
                e = ventanas.titulo(foto(), "inventario")
                if run.stop.is_set() or e is None:
                    return no(f"página {n + 1}: no veo el inventario", foto)
                if tienda.pestana_activa(foto(), e) != n:
                    self._clic_menu(e[0] + tienda.INV_PESTANA[0] + tienda.PASO_PESTANA * n, e[1] + tienda.INV_PESTANA[1])
                    self._mouse_aparte()                   # 29/12: el cartelito «Inventario 2» tapaba el título; ni contaba ni lo cerraba
                antes = None
                for _ in range(10):                        # dos lecturas iguales: un cartelito puede tapar un número
                    if run.stop.wait(0.2):
                        return None
                    p = lagrima.leer(foto())
                    if p is not None and p.numero == n and p == antes:
                        break
                    antes = p
                else:
                    return no(f"página {n + 1}: leí {p}", foto)
                paginas.append(p)
            e = ventanas.titulo(foto(), "inventario")
            if e and not run.stop.is_set():                # que quede en la primera, como estaba
                self._clic_menu(e[0] + tienda.INV_PESTANA[0], e[1] + tienda.INV_PESTANA[1])
                self._mouse_aparte()
            return paginas

        try:
            paginas = self.con_inventario(leer, parado=run.stop.is_set, pausa=40.0)
            if not paginas:
                log.info("Minar: no pude contar la Lágrima esta vez%s", por_que[0])
                return
            d = lagrima.resumen(paginas, leer_lagrima(ruta), time.time(), time.strftime("%Y-%m-%d"))
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(ruta + ".tmp", ruta)
        except Exception as e:                             # contar es un extra: nunca corta la minería
            log.warning("Minar: no pude contar la Lágrima: %s", e)
            return
        log.info("Minar: hay %d de Lágrima de Cielo en %d pilas (+%d hoy)%s", d["total"], d["pilas"], d["hoy"],
                 f" · {d['dudosas']} pilas sin leer" if d["dudosas"] else "")
        evento("lagrima", mensaje=str(d["total"]), resultado=f"+{d['hoy']}")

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
            r = {"modo": self.active, "modo_id": self.active_id, "pausa": self.pausado, "cifras": self.cifras(), "foco": en_el_juego(), "teclas_apretadas": sorted(apretadas()), "vida": hp,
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
            """El inventario fotografiado, para el celular."""
            import cv2
            from core import ventanas

            def guardar(foto):
                f = foto()
                cv2.imwrite(os.path.join(BASE_DIR, "control", "inventario_pantalla.png"), f)
                recorte = ventanas.recorte_inventario(f)
                ruta = os.path.join(BASE_DIR, "control", "inventario.png")
                cv2.imwrite(ruta, recorte if recorte is not None else f)
                return ruta
            return self.con_inventario(guardar)

        def ver_equipo(_a):
            return self.ver_equipo(os.path.join(BASE_DIR, "control", "equipo"))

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
            """`prueba` (o nada) carga todo y no publica; para publicar hay que pedir `publicar`, con todas las letras. `renovar <id>`: en esa
            ventana del juego, cierra la tienda publicada, arma otra y la publica."""
            m = re.fullmatch(r"renovar (\d+)", str(a))
            if m:
                from auto_m2 import clientes
                h = int(m.group(1))
                if h not in clientes.ventanas_del_juego(GAME_WINDOW):
                    raise Rechazo(f"no encuentro la ventana {h} del juego")
                return self.tienda(publicar=True, ventana=h, cerrar=True)
            if a not in (None, "prueba", "publicar"):
                raise ValueError(f"tienda: «prueba» o «publicar», no {a!r}")
            if self._cuenta_en_curso:
                raise Rechazo(f"estoy abriendo la cuenta «{self._cuenta_en_curso}»: probá cuando termine")
            return self.tienda(publicar=a == "publicar")

        def abrir_cuenta(a):
            return self.pedir_cuenta(str(a or ""))

        return {"salir": salir, "tienda": tienda, "estado": estado, "prender": prender, "apagar": apagar, "panico": panico, "captura": captura,
                "inventario": inventario, "ver_inventario": ver_inventario, "ver_equipo": ver_equipo,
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
        self._segunda.apagar()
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

# Los mismos colores que el celular (ui/movil/index.html): jade = anda, oro = espera, coral = frenar o problema.
FONDO, PLANO, ALTO, LINEA, TINTA, SUAVE = "#180a0c", "#291417", "#382023", "#33211f", "#f8ecd6", "#cdb29a"
JADE, ORO, CORAL = "#74dfb2", "#f2cb7d", "#ff937e"
FILA_DE = {"run": "#12382c", "pausa": "#40301a", "alerta": "#48201c"}
ANCHO_HUD = 330
GRUPOS_HUD = (("Farmear", ("minar", "exp", "pesca")), ("Eventos", ("banderolas", "puzzle")), ("Tienda", ()), ("Más", ()))
RESUMEN = {"exp": "Pega, junta y usa pociones", "minar": "Busca Lágrima de Cielo", "pesca": "Pesca y limpia el inventario",
           "puzzle": "Arma los baúles solo", "banderolas": "Junta las del piso"}


def _fuente_hud() -> str:
    """Carga la letra del panel solo para este programa (no la instala en Windows). Sin los archivos, la de siempre."""
    try:
        import ctypes
        carpeta = os.path.join(BASE_DIR, "ui", "fuentes")
        n = sum(ctypes.windll.gdi32.AddFontResourceExW(os.path.join(carpeta, f"AlegreyaSans-{p}.ttf"), 0x10, 0) for p in ("Regular", "Bold"))
        return "Alegreya Sans" if n >= 2 else "Segoe UI"
    except Exception:
        return "Segoe UI"


def create_hud(bot: Bot, sample_requested: Optional[threading.Event] = None) -> tk.Tk:
    """Ventana chica, siempre arriba, con el diseño del celular (Mateo, 27/12): una tira con lo que está haciendo y el botón de
    frenar, y abajo los modos por grupo. La flecha deja solo la tira."""
    root = tk.Tk()
    root.title("Auto M2")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    root.configure(bg=FONDO)
    cfg_hud = load_config()
    pos = cfg_hud.get("hud_auto_pos")
    root.geometry(pos if isinstance(pos, str) and pos.startswith("+") else "+20+20")
    letra = _fuente_hud()
    F, FB, FC = (letra, 12), (letra, 13, "bold"), (letra, 11)
    imagenes: Dict[str, Optional[tk.PhotoImage]] = {}

    def icono(nombre: str) -> Optional[tk.PhotoImage]:
        if nombre not in imagenes:
            try:
                imagenes[nombre] = tk.PhotoImage(master=root, file=os.path.join(BASE_DIR, "ui", "hud", f"{nombre}.png"))
            except tk.TclError:                            # sin el archivo, queda el texto solo
                imagenes[nombre] = None
        return imagenes[nombre]

    def poner(w: tk.Label, nombre: str) -> None:
        if getattr(w, "icono", None) != nombre:
            w.configure(image=icono(nombre) or "")
            w.icono = nombre                               # type: ignore[attr-defined]

    tira = tk.Frame(root, bg=FONDO, width=ANCHO_HUD)
    tira.pack(fill="x", padx=8, pady=8)
    sello = tk.Label(tira, bg=FONDO, bd=0)
    sello.pack(side="left")
    flecha = tk.Label(tira, bg=FONDO, bd=0, cursor="hand2")
    flecha.pack(side="right")
    freno = tk.Label(tira, bg=FONDO, bd=0, cursor="hand2")
    textos = tk.Frame(tira, bg=FONDO)
    textos.pack(side="left", fill="x", expand=True, padx=(10, 6))
    titulo = tk.Label(textos, font=FB, bg=FONDO, fg=TINTA, anchor="w", bd=0, pady=0)
    titulo.pack(fill="x")
    status = tk.Label(textos, font=FC, bg=FONDO, fg=SUAVE, anchor="w", justify="left", wraplength=ANCHO_HUD - 150, bd=0, pady=0)
    status.pack(fill="x")
    aviso = tk.Label(root, font=FC, bg=ALTO, fg=TINTA, anchor="w", justify="left", wraplength=ANCHO_HUD - 20, padx=10, pady=6)
    cuerpo = tk.Frame(root, bg=FONDO)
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
    freno.bind("<Button-1>", lambda _e: bot.frenar())
    poner(freno, "stop_freno")

    rail = tk.Frame(cuerpo, bg=PLANO)
    rail.pack(fill="x", pady=(0, 6))
    caja = tk.Frame(cuerpo, bg=PLANO)                      # los grupos van uno encima del otro: la ventana no cambia de tamaño
    caja.pack(fill="x")
    caja.columnconfigure(0, weight=1, minsize=ANCHO_HUD)
    pie = tk.Label(cuerpo, font=FC, bg=FONDO, fg=SUAVE, anchor="w", justify="left", wraplength=ANCHO_HUD - 8)
    pie.pack(fill="x", padx=4, pady=(6, 0))
    ayudas = {"Farmear": f"La misma tecla prende y apaga. Con {STOP_HOTKEY} se frena todo.",
              "Eventos": "Dejá el inventario abierto en la página de las cajas.",
              "Tienda": "Carga los ítems en el canal 1 y la publica.",
              "Más": f"{PANICO_HOTKEY.capitalize()} corta todo de golpe."}
    grupos: Dict[str, tk.Frame] = {}
    solapas: Dict[str, tk.Label] = {}

    def elegir(g: str) -> None:
        for k, w in solapas.items():
            w.configure(bg=ALTO if k == g else PLANO, fg=TINTA if k == g else SUAVE, font=(letra, 12, "bold") if k == g else F)
        grupos[g].tkraise()
        pie.configure(text=ayudas[g])

    for n, (g, _ids) in enumerate(GRUPOS_HUD):
        solapas[g] = tk.Label(rail, text=g, bg=PLANO, fg=SUAVE, font=F, cursor="hand2", pady=5)
        solapas[g].grid(row=0, column=n, sticky="ew", padx=3, pady=3)
        solapas[g].bind("<Button-1>", lambda _e, g=g: elegir(g))
        rail.columnconfigure(n, weight=1, uniform="r")
        grupos[g] = tk.Frame(caja, bg=PLANO)
        grupos[g].grid(row=0, column=0, sticky="nsew")

    def make_row(g: str, dibujo: str, tecla: str, nombre: str, desc: str, command) -> tk.Frame:
        padre = grupos[g]
        if padre.winfo_children():
            tk.Frame(padre, bg=LINEA, height=1).pack(fill="x", padx=(10, 0))
        fila = tk.Frame(padre, bg=PLANO, cursor="hand2")
        fila.pack(fill="x")
        img = tk.Label(fila, bg=PLANO, bd=0)
        img.pack(side="left", padx=(8, 10), pady=6)
        poner(img, f"{dibujo}_base")
        partes = [fila, img]
        if tecla:
            k = tk.Label(fila, text=tecla, font=(letra, 11, "bold"), bg=ALTO, fg=SUAVE, padx=7, pady=1)
            k.pack(side="right", padx=10)
            k.bind("<Button-1>", lambda _e: command())
        txt = tk.Frame(fila, bg=PLANO)
        txt.pack(side="left", fill="x", expand=True)
        arriba = tk.Label(txt, text=nombre, font=FB, bg=PLANO, fg=TINTA, anchor="w", bd=0, pady=0)
        abajo = tk.Label(txt, text=desc, font=FC, bg=PLANO, fg=SUAVE, anchor="w", bd=0, pady=0)
        arriba.pack(fill="x")
        abajo.pack(fill="x")
        partes += [txt, arriba, abajo]
        for w in partes:
            w.bind("<Button-1>", lambda _e: command())
        antes = {"st": None}

        def paint(st: Optional[str], detalle: str = "") -> None:
            if antes["st"] == (st, detalle):
                return
            antes["st"] = (st, detalle)
            for w in partes:
                w.configure(bg=FILA_DE.get(st or "", PLANO))
            poner(img, f"{dibujo}_{st or 'base'}")
            abajo.configure(text=detalle or desc)
        fila.paint = paint                                 # type: ignore[attr-defined]
        return fila

    rows = {}
    for g, ids in GRUPOS_HUD:
        for mode_id in ids:
            mode = MODES[mode_id]
            rows[mode_id] = make_row(g, mode_id, mode.hotkey, mode.name, RESUMEN.get(mode_id, ""), lambda m=mode_id: bot.toggle(m))

    def armar_tienda() -> None:
        try:
            bot.tienda(publicar=True)
        except Rechazo as e:
            if bot.vigia:
                bot.vigia.avisar("tienda", f"🛒 Tienda: {e}.", cooldown=0)

    fila_tienda = make_row("Tienda", "tienda", "", "Publicar tienda", "Con los precios cargados", armar_tienda)
    sample_requested = sample_requested or threading.Event()
    make_row("Más", "muestra", SAMPLE_HOTKEY.upper(), "Guardar muestra", "Una foto del juego en muestras", sample_requested.set)
    sample_msg = tk.Label(cuerpo, font=FC, bg=FONDO, fg=JADE, anchor="w", justify="left", wraplength=ANCHO_HUD - 8)

    abierto = {"v": bool(cfg_hud.get("hud_abierto", True))}

    def mostrar_cuerpo() -> None:
        poner(flecha, "sube_plano" if abierto["v"] else "aba_plano")
        if abierto["v"]:
            cuerpo.pack(fill="x", padx=8, pady=(0, 8))
        else:
            cuerpo.pack_forget()

    def plegar(_event=None) -> None:
        abierto["v"] = not abierto["v"]
        mostrar_cuerpo()
    flecha.bind("<Button-1>", plegar)
    elegir("Farmear")
    mostrar_cuerpo()

    screen = None  # se crea en este hilo: mss no se puede compartir entre hilos

    def take_sample() -> None:
        nonlocal screen
        from core.samples import save_sample
        from core.screen_capture import ScreenCaptureService
        try:
            screen = screen or ScreenCaptureService(load_config())
            frame = screen.capture()
            path, text = save_sample(frame, screen.source, screen.covered)
            sample_msg.pack(fill="x", padx=4)
            sample_msg.configure(text=f"📸 {os.path.basename(path)} · {text}",
                                 fg=ORO if screen.covered else JADE)
            log.info("Muestra guardada: %s · %s", path, text)
        except Exception as e:
            sample_msg.pack(fill="x", padx=4)
            sample_msg.configure(text=f"No pude guardar la muestra: {e}", fg=CORAL)
            log.exception("Falló la muestra")
        finally:
            root.deiconify()
            root.after(15000, sample_msg.pack_forget)

    def situacion(active: Optional[str]) -> Tuple[str, str, str, str]:
        """(clase de color, ícono, título, detalle) de lo que está pasando."""
        propio = bot.active_id if bot.active_id in MODES else "tienda" if active == TIENDA.name else "rep"
        if admin_needed():  # primero: si no, «andando» mentiría (las teclas no llegan)
            return "alerta", "alerta", "Falta permiso", "El juego corre como administrador: tocá acá para reiniciarme así."
        if active and bot.pausado:
            return "pausa", propio, active, "En pausa: volvé al juego y sigue solo"
        if active and not en_el_juego():
            return "pausa", propio, active, "Esperando que vuelvas al juego"
        if active and bot._usuario():
            return "pausa", propio, active, "En pausa: estás usando la PC"
        if active == RECONECTAR.name:
            return "pausa", "rep", active, "Volviendo a entrar"
        if active:
            c = bot.cifras()
            hp = bot.vigia.hp_actual() if bot.vigia else None
            c = c + [(f"{hp:.0%}", "vida")] if hp is not None and len(c) < 3 else c
            return "run", propio, active, (" · ".join([v if n == "andando" else f"{v} {n}" for v, n in c]) or "Andando") + bot.lagrima_por_cuenta()
        if GAME_WINDOW and windows.ventana_fija_cerrada():
            return "alerta", "alerta", "Se cerró el juego", "Prendé el modo con su tecla en el juego nuevo"
        if GAME_WINDOW and not windows.find_window(GAME_WINDOW):
            return "alerta", "alerta", "Detenido", f"No veo la ventana «{GAME_WINDOW}»"
        return "base", "stop", "Detenido", "Elegí un modo para arrancar"

    def refresh() -> None:
        # Los hotkeys corren en otro hilo; la UI se actualiza solo desde acá.
        if sample_requested.is_set():
            sample_requested.clear()
            root.withdraw()  # que el HUD no salga en la muestra
            root.after(200, take_sample)
        active = bot.active
        st, dib, tit, det = situacion(active)
        for mode_id, row in rows.items():
            row.paint(st if active == MODES[mode_id].name else None, {"run": "Andando", "pausa": "En pausa"}.get(st, "") if active == MODES[mode_id].name else "")
        fila_tienda.paint(st if active == TIENDA.name else None)
        poner(sello, f"{dib}_{'pausa' if dib == 'rep' else 'alerta' if dib == 'alerta' else st}")
        titulo.configure(text=tit)
        status.configure(text=det, fg={"run": JADE, "pausa": ORO, "alerta": CORAL}.get(st, SUAVE), cursor="hand2" if tit == "Falta permiso" else "")
        if active and not freno.winfo_manager():
            freno.pack(side="right", padx=(0, 2), before=textos)
        elif not active and freno.winfo_manager():
            freno.pack_forget()
        ua = bot.vigia.ultimo_aviso if bot.vigia else None
        if ua and not bot.pausado and time.time() - ua[0] < 900:  # el último aviso queda 15 min para verlo al volver
            aviso.configure(text=f"{time.strftime('%H:%M', time.localtime(ua[0]))} · {ua[1]}")
            if not aviso.winfo_manager():
                aviso.pack(fill="x", padx=8, pady=(0, 8), after=tira)
        elif aviso.winfo_manager():
            aviso.pack_forget()
        root.after(250, refresh)

    def on_close() -> None:
        bot.stop()
        try:  # que la próxima vez aparezca donde la dejaste (en el monitor que sea)
            update_config_keys(hud_auto_pos=f"+{root.winfo_x()}+{root.winfo_y()}", hud_abierto=abierto["v"])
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
    if soy_la_segunda():                      # atada a la ventana que le dio la líder: nunca elige una sola
        windows.fijar_ventana(int(os.environ["M2_HWND"]), GAME_WINDOW)
        bot._poner_pareja(Pareja(SEGUNDA, game_hwnd, int(os.environ["M2_PAREJA"])))
        cerrar_con_el_padre(soltar_todo)
    if vigia:
        vigia.bot = bot
        vigia.iniciar()
    if cfg.get("teclas_modo", True) and not soy_la_segunda():          # con false, el 0/7/8/9 no hacen nada (con dos clientes abiertos, las teclas del otro lo frenaban)
        for key, mode_id in HOTKEYS.items():
            keyboard.add_hotkey(key, lambda m=mode_id: bot.tecla_modo(m))     # solo con un cliente del juego adelante (ver tecla_modo)
        keyboard.add_hotkey(STOP_HOTKEY, lambda: en_el_juego() and not bot.escribiendo() and bot.frenar())          # (Pause sigue global)
    cfg_guardia = cfg.get("guardia") if isinstance(cfg.get("guardia"), dict) else {}
    guardia = None
    if cfg_guardia.get("activo", True):
        panico = str(cfg_guardia.get("tecla_panico", PANICO_HOTKEY)).lower()
        keyboard.add_hotkey(panico, bot.panico)
        guardia = Guardia(activo=lambda: bot.active_id or ("correrse" if bot.corriendose else None), es_radar=lambda m: usa_el_mouse(m) and not bot.pausado, foco=foco_para_guardia,
                          apretadas=apretadas, soltar=soltar_todo, parar=bot.perdio_foco,
                          periodo=float(cfg_guardia.get("periodo", 0.5)), lecturas=int(cfg_guardia.get("lecturas", 2)),
                          gracia=float(cfg_guardia.get("gracia", 10.0)))
        guardia.iniciar()
        log.info("Guardia activo · %s → pánico.", panico.upper())
    control = None
    cfg_control = cfg.get("control") if isinstance(cfg.get("control"), dict) else {}
    if (cfg_control.get("activo", False) or soy_la_segunda()) and vigia:
        control = Control(bot.manejadores_de_control())
        control.iniciar()
        log.warning("CONTROL POR ARCHIVO ACTIVO: el bot acepta órdenes de control/orden.json (apagalo con control.activo=false).")
    if vigia and not soy_la_segunda():
        if bot.cuenta_banderolas().url:
            threading.Thread(target=bot.cuenta_banderolas().correr, args=(threading.Event().wait,), daemon=True, name="cuenta-banderolas").start()
        threading.Thread(target=bot.recargar_tienda_loop, args=(threading.Event(),), daemon=True, name="recarga-tienda").start()
    chat_vigia = None if soy_la_segunda() else iniciar_vigia_chat(bot, vigia, cfg.get("chat_ocr") if isinstance(cfg.get("chat_ocr"), dict) else {})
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
