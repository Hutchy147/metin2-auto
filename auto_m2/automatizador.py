"""Automatizador de teclas con HUD.  python -m auto_m2.automatizador

Tres secciones, una por actividad, cada una definida como datos (ver MODES):
  8  Autocaza (EXP). Enciende el auto caza (K), Z, habilidades y pociones por tiempo.
  7  Minar. Hoy: Mapeo del terreno (el mouse va al minimapa y se dibuja el mapa mientras caminás).
     Con `minar_modo: explorar` recorre solo el interior; con `radar`, el radar de vetas.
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
from typing import Callable, List, Optional, Sequence, Tuple

import keyboard

from core import windows
from auto_m2 import vigia as vigia_mod
from auto_m2.guardia import Guardia, registrar_parada
from core.defensa import Defensa, minar_defendiendo
from auto_m2.control import Control
from core.diario import nueva_sesion
from core.radar import BONUS_POR_VALOR, elegir_veta, valor_de
from core.config import BASE_DIR, PERFIL, load_config, update_config_keys

log = logging.getLogger("automatizador")

# Parte del título de la ventana del juego (config.json o M2_VENTANA del .env).
# Vacío = mandar teclas siempre, a cualquier ventana.
GAME_WINDOW = str(load_config().get("game_window", "")).lower()
# "segundo_plano": true en config.json = las teclas van por mensaje a la ventana del juego
# y siguen aunque tengas otra app al frente. Solo escriben en esa ventana. Puede que el juego las ignore.
BACKGROUND = bool(load_config().get("segundo_plano", False)) and bool(GAME_WINDOW)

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


MODES = {
    "exp": Mode(
        "Autocaza", "8",
        "Enciende el auto caza (K) · Z sin parar · F4 según la vida · 3 cada 15 s · F3 y 1 cada 60 s · 2 cada 113 s",
        zps=(2, 3, 4), jitter=(0.7, 1.3),
        on_start=[("autocaza", "k"), ("tecla", "1"), ("espera", 2), ("tecla", "2")],
        timers=[(60, ("tecla", "1")), (113, ("tecla", "2")), (2, ("tecla", "f4")), (60, ("tecla", "f3")), (15, ("tecla", "3"))],
    ),
    "minar": Mode("Minar", "7", "Mapeo: el mouse va al minimapa y se dibuja el mapa mientras caminás (F6 contorno · F7/F8 zona prohibida)",
                  zps=(1,), jitter=(1.0, 1.0), radar=True),
    "pesca": Mode("Pesca", "9", "Cebo (clic der.) → ESPACIO → 3 toques al pez cuando el círculo se pone rosado, en bucle",
                  zps=(1,), jitter=(1.0, 1.0), pesca=True),
}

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
    return windows.title_matches(windows.foreground_title(), GAME_WINDOW)


class Run:
    """Una activación de un modo. Muere entera cuando se setea `stop`."""

    def __init__(self, mode: Mode, mode_id: Optional[str] = None) -> None:
        self.mode = mode
        self.mode_id = mode_id
        self.stop = threading.Event()
        self.attacks = threading.Event()  # se limpia mientras el bot usa el mouse (auto caza)
        self.attacks.set()


class Bot:
    def __init__(self, send_keys: bool = True, vigia=None) -> None:
        self.vigia = vigia  # None = sin vigilancia (tests); ver auto_m2/vigia.py
        self._diario_actual = None  # el diario de la sesión de minado en curso (core/diario.py)
        self._lock = threading.Lock()  # una secuencia de teclas por vez
        self._run: Optional[Run] = None
        self._send_keys = send_keys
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
            if hp is not None and hp < limite and time.time() - ultima >= espera:
                ultima = time.time()
                log.info("Vida %.0f %% → poción (%s)%s", hp * 100, cfg["tecla"], " [envenenado]" if limite != umbral else "")
                self._do(run, ("tecla", str(cfg["tecla"]).lower()))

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

    def _mapeo_loop(self, run: Run) -> None:
        """Modo Minar en «mapear»: el mouse va a la flecha del minimapa, vos caminás y se dibuja el mapa."""
        if not self.vigia:
            log.warning("Sin vigía no puedo leer el minimapa")
            return
        from pathlib import Path
        from auto_m2.mapeo import Mapeador, correr_visor, registrar_teclas
        from auto_m2.mouse import mover
        from core.mapa import Mapa
        from core.posicion import leer_posicion
        from core.radar import CURSOR_CASA

        cfg = load_config()
        nombre = str(cfg.get("mapa", "templo_hwang"))
        ruta = Path(BASE_DIR) / "mapas" / f"{nombre}.json"
        rev, cap = self.vigia.reviver(), self.vigia.capture

        def avisar(texto: str) -> None:
            log.info("Mapeo: %s", texto)
            self.vigia.avisar("mapeo", f"🗺️ {texto}", cooldown=0)

        from core.mosaico import Mosaico
        terreno = ruta.with_name(f"{nombre}_terreno.png")
        Mosaico.respaldar(terreno, "antes_de_mapear")
        mapeador = Mapeador(Mapa.cargar(ruta, nombre), ruta, avisar, Mosaico.cargar(terreno))
        sacar_teclas = registrar_teclas(mapeador)
        pos_visor = cfg.get("mapa_visor_pos")
        threading.Thread(target=correr_visor, args=(mapeador, run.stop, tuple(pos_visor) if pos_visor else None),
                         daemon=True).start()

        def a_la_flecha() -> None:
            casa = rev.a_pantalla(*CURSOR_CASA)
            if casa and game_focused():
                mover(*casa)

        avisar(f"Mapeo encendido: {mapeador.mapa.resumen()}. Caminá; F6 contorno · F7/F8 zona prohibida · F9 cancelar.")
        a_la_flecha()
        ultimo_guardado, sin_lectura = time.time(), 0
        try:
            while not run.stop.wait(0.2):
                if not game_focused():
                    continue
                frame = cap.capture()
                pos = leer_posicion(frame)
                if pos is None:
                    sin_lectura += 1
                    if sin_lectura % 15 == 0:
                        a_la_flecha()      # el mouse se corrió: volver a la flecha
                    if sin_lectura == 30:
                        avisar("No leo la posición: ¿el mouse está sobre la flecha del minimapa?")
                else:
                    sin_lectura = 0
                    mapeador.paso(pos)
                    mapeador.terreno(pos, frame)
                if time.time() - ultimo_guardado > 30:
                    mapeador.guardar()
                    ultimo_guardado = time.time()
        finally:
            sacar_teclas()
            mapeador.guardar()
            avisar(f"Mapa guardado: {mapeador.mapa.resumen()}")

    def _explorar_loop(self, run: Run) -> None:
        """Modo Minar en «explorar»: el bot recorre solo el interior ya contorneado, en barridos."""
        if not self.vigia:
            log.warning("Sin vigía no puedo leer el minimapa")
            return
        from pathlib import Path
        from auto_m2.mapeo import Mapeador, correr_visor
        from auto_m2.mouse import mover
        from core.camino import Camino
        from core.explorador import Explorador
        from core.mapa import Mapa
        from core.posicion import leer_posicion
        from core.radar import CURSOR_CASA

        cfg = load_config()
        nombre = str(cfg.get("mapa", "templo_hwang"))
        ruta = Path(BASE_DIR) / "mapas" / f"{nombre}.json"
        rev, cap = self.vigia.reviver(), self.vigia.capture
        copia = Mapa.respaldar(ruta, "antes_de_explorar")
        mapa = Mapa.cargar(ruta, nombre)

        def avisar(texto: str) -> None:
            log.info("Exploración: %s", texto)
            self.vigia.avisar("explora", f"🧭 {texto}", cooldown=0)

        from core.mosaico import Mosaico
        terreno = ruta.with_name(f"{nombre}_terreno.png")
        Mosaico.respaldar(terreno, "antes_de_explorar")
        mapeador = Mapeador(mapa, ruta, avisar, Mosaico.cargar(terreno))
        pos_visor = cfg.get("mapa_visor_pos")
        threading.Thread(target=correr_visor, args=(mapeador, run.stop, tuple(pos_visor) if pos_visor else None),
                         daemon=True).start()

        def leer():
            frame = cap.capture()
            p = leer_posicion(frame)
            if p is not None:
                mapeador.pos = p
                mapeador.terreno(p, frame)
            return p

        casa = rev.a_pantalla(*CURSOR_CASA)
        if not casa or not game_focused():
            avisar("Poné el juego al frente y volvé a prender el 7.")
            return
        mover(*casa)
        run.stop.wait(0.6)
        if copia:
            avisar(f"Respaldo del mapa: {copia.name}")
        from core.vista import detectar as ver_vista

        def hay_alguien_cerca() -> bool:
            return ver_vista(cap.capture()).hay_alguien_cerca()

        camino = Camino(leer, key_down, key_up, mapa, abortar=lambda: run.stop.is_set() or not game_focused(),
                        avisar=avisar, cerca=hay_alguien_cerca)
        try:
            for intento in range(1, 4):
                avisar(f"Calibrando el movimiento ({intento}/3): avanza, gira un poco y avanza de nuevo…")
                if camino.calibrar():
                    break
                run.stop.wait(3)
                if run.stop.is_set():
                    return
            else:
                avisar("No pude calibrar tras 3 intentos: probá en un lugar despejado y sin gente al lado.")
                return
            exp = Explorador(camino, mapa, avisar, abortar=lambda: run.stop.is_set() or not game_focused(),
                             guardar=mapeador.guardar)
            resultado = exp.correr()
            avisar(f"Exploración: {resultado}. {mapa.resumen()}. Saltados: {len(exp.saltados)}")
        finally:
            camino.soltar_todo()
            mapeador.guardar()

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

    def _radar_loop(self, run: Run) -> None:
        """Modo Minar: radar de vetas (core/radar.py). El mouse espera lejos del minimapa; va al punto verde y vuelve."""
        if not self.vigia:
            log.warning("Sin vigía no puedo leer el minimapa")
            return
        import cv2
        from pathlib import Path
        from auto_m2.mouse import mover
        from core.posicion import leer_posicion
        from core.camino import Camino
        from core.mapa import Mapa
        from core.radar import CROP_CARTEL, CURSOR_CASA, Radar, Registro

        cfg = load_config().get("radar", {})
        cfg = cfg if isinstance(cfg, dict) else {}
        # Defensa ante mobs mientras se mina (core/defensa.py): enciende el auto caza, espera y lo apaga.
        cfg_def = load_config().get("defensa", {})
        cfg_def = cfg_def if isinstance(cfg_def, dict) else {}
        defender_on = bool(cfg_def.get("activo", False))   # apagada: se decidió resolver con el giro de cámara
        cfg_eq = load_config().get("equipo", {})
        cfg_eq = cfg_eq if isinstance(cfg_eq, dict) else {}
        from auto_m2 import equipo as equipo_mod
        plantillas_eq = equipo_mod.cargar_plantillas()
        if defender_on and len(plantillas_eq) < len(equipo_mod.NOMBRES):
            falta = ", ".join(n for n in equipo_mod.NOMBRES if n not in plantillas_eq)
            log.warning("Defensa apagada: falta la captura de: %s (python -m tools.capturar_equipo <arma|pico>)", falta)
            self.vigia.avisar("defensa", f"Defensa apagada: falta la captura de {falta}. Corré tools.capturar_equipo.",
                              cooldown=3600)
            defender_on = False
        cfg_rev = load_config().get("revivir", {})
        tecla_autocaza = str(cfg_rev.get("tecla_autocaza", "k") if isinstance(cfg_rev, dict) else "k")
        cap, rev = self.vigia.capture, self.vigia.reviver()
        carpeta = Path(BASE_DIR) / "vetas"
        # Lo que el bot ve cuando algo sale raro, para revisarlo después (core/diario.py): solo escribe en disco.
        # Una carpeta por sesión en vetas/sesiones/: se revisa entera y se borra (python -m tools.limpiar_sesiones).
        diario = nueva_sesion(str(carpeta / "sesiones")) if cfg.get("diario", True) else None
        self._diario_actual = diario
        linea_seg = float(cfg.get("linea_seg", 30))
        if diario and linea_seg > 0:
            def linea_de_tiempo() -> None:
                while not run.stop.wait(linea_seg):
                    try:
                        diario.linea(cap.capture())
                    except Exception:
                        log.exception("Falló un cuadro de la línea de tiempo")
            threading.Thread(target=linea_de_tiempo, daemon=True).start()

        reposo = cfg.get("reposo", [400, 330])   # dónde espera el mouse: lejos del minimapa, que si no el texto tapa vetas
        estado = {"pos": None, "leida": float("-inf")}

        def a_reposo():
            destino = rev.a_pantalla(int(reposo[0]), int(reposo[1]))
            if destino and game_focused():
                mover(*destino)

        def hover(punto):
            destino = rev.a_pantalla(*map(int, punto))
            if not destino or not game_focused():
                return None
            mover(*destino)
            run.stop.wait(random.uniform(0.45, 0.7))   # el cartel tarda un poco en salir
            x, y, w, h = CROP_CARTEL
            img = cap.capture()[y:y + h, x:x + w].copy()
            a_reposo()
            return img

        def leer_pos(_frame):
            """La posición solo sale con el mouse sobre la flecha: se va a mirar cada tanto y se vuelve al reposo."""
            if time.time() - estado["leida"] >= float(cfg.get("leer_posicion_cada", 6)):
                casa = rev.a_pantalla(*CURSOR_CASA)
                if casa and game_focused():
                    mover(*casa)
                    run.stop.wait(0.4)
                    estado["pos"] = leer_posicion(cap.capture()) or estado["pos"]
                    estado["leida"] = time.time()
                    if bitacora["b"] and estado["pos"]:
                        bitacora["b"].posicion(estado["pos"], cap.capture)
                    a_reposo()
            return estado["pos"]

        bitacora: dict = {"b": None}

        def avisar(texto: str) -> None:
            log.info("Radar: %s", texto)
            if bitacora["b"]:
                bitacora["b"].evento("aviso", texto, estado["pos"])
            self.vigia.avisar("veta", f"⛏️ {texto}", cooldown=0)

        radar = Radar(lambda: cap.capture(), Registro(carpeta / "vetas.csv", str(cfg.get("canal", ""))), leer_pos,
                      hover if cfg.get("hover", True) else None, carpeta / "carteles", avisar)

        # -- caminar hasta la veta (paso 1 de Minar; el clic para minar todavía no está) --
        mapa_nombre = str(cfg.get("mapa", "templo_hwang"))
        ruta_mapa = Path(BASE_DIR) / "mapas" / f"{mapa_nombre}.json"
        mapa = Mapa.cargar(ruta_mapa, mapa_nombre)
        if diario:
            from core.bitacora import Bitacora
            bitacora["b"] = Bitacora(os.path.dirname(diario.carpeta.rstrip("/\\")), mapa, lambda: radar.registro.canal)

            def cerrar_bitacora() -> None:
                run.stop.wait()
                bitacora["b"].cerrar("frenado")
            threading.Thread(target=cerrar_bitacora, daemon=True).start()
        traza: list = []      # (segundos, posición, teclas apretadas) de cada lectura al caminar: sesión/camino_*.csv

        mapeador = None       # el visor del mapa (ventana «Mapa»): muestra la ruta antes de caminarla

        def leer_con_traza():
            p = leer_posicion(cap.capture())
            if p is not None:
                estado["pos"] = p                      # la que usa el diario: no la vieja de antes de caminar
                if mapeador is not None:
                    mapeador.pos = p
                if bitacora["b"]:
                    bitacora["b"].posicion(p, cap.capture)
            traza.append((round(time.monotonic(), 2), p, "+".join(sorted(apretadas()))))
            return p

        def guardar_traza() -> None:
            if not diario or not traza:
                return
            try:
                import csv
                base = os.path.dirname(diario.carpeta.rstrip("/\\"))
                os.makedirs(base, exist_ok=True)
                with open(os.path.join(base, time.strftime("camino_%H%M%S.csv")), "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["t", "x", "y", "teclas"])
                    t0 = traza[0][0]
                    w.writerows([round(t - t0, 2), *(p if p else ("", "")), k] for t, p, k in traza)
            except Exception:
                log.exception("No pude guardar la traza del camino")
            traza.clear()

        viaje: dict = {"v": None, "t": 0.0, "fallos": 0}

        def punto_de_veta_en_minimapa(v) -> Optional[bool]:
            """¿Su punto verde está en el minimapa? None si no se lee la posición o la veta queda fuera del alcance."""
            from core.radar import a_mundo, puntos_verdes
            frame = cap.capture()
            pos = leer_posicion(frame)
            if pos is None or math.hypot(pos[0] - v.x, pos[1] - v.y) > 70:
                return None
            return any(math.hypot(a_mundo(pos, p)[0] - v.x, a_mundo(pos, p)[1] - v.y) <= 8 for p in puntos_verdes(frame))

        def veta_se_fue() -> bool:
            """Mientras camina a una veta, cada ~4 s mira si su punto sigue en el minimapa (solo si está dentro del
            alcance del minimapa); si falta 2 veces seguidas, la veta ya no está y no se sigue caminando."""
            v = viaje["v"]
            if v is None or getattr(v, "solo_ir", False) or time.time() - viaje["t"] < 4.0:
                return False
            viaje["t"] = time.time()
            hay = punto_de_veta_en_minimapa(v)
            if hay is None:
                viaje["fallos"] = 0
                return False
            viaje["fallos"] = 0 if hay else viaje["fallos"] + 1
            if viaje["fallos"] >= 2:
                v.desaparecio = True
                avisar(f"La veta {v.nombre} en ({v.x}, {v.y}) ya no está en el minimapa: dejo de caminar.")
                return True
            return False

        camino = Camino(leer_con_traza, key_down, key_up, mapa,
                        abortar=lambda: run.stop.is_set() or not game_focused() or veta_se_fue(), avisar=avisar)
        from core.vista import detectar as _ver_mobs
        from core.minado import cuerpo_pegado
        camino.hay_mobs = lambda: (lambda f: _ver_mobs(f).cuenta > 0 or cuerpo_pegado(f))(cap.capture())   # nombres apagados: por la forma

        def contar_traba(ctx: dict) -> None:
            avisar(f"Traba #{ctx['intento']} en {ctx['pos']} rumbo {ctx['rumbo_grados']}° hacia {tuple(round(v) for v in ctx['destino'])}: "
                   f"cambio_imagen={ctx.get('cambio_imagen')}, mobs={'sí' if ctx['mobs'] else 'no'}, celda_bloqueada={'sí' if ctx['celda_bloqueada'] else 'no'}, zona={ctx['zona'] or '-'}.")
            if diario:
                diario.caso("traba", cap.capture(), **{k: v for k, v in ctx.items() if k != "destino"}, destino=str(ctx["destino"]))
                diario.evento("traba", **{k: str(v) for k, v in ctx.items()})
        camino.al_trabarse = contar_traba

        _previo = {"g": None}

        def cambio_de_imagen() -> float:
            """Diferencia media (0-255) entre este cuadro y el anterior, en gris y chico, sin el HUD ni el minimapa."""
            import cv2
            f = cap.capture()
            g = cv2.resize(cv2.cvtColor(f[120:520, 0:640], cv2.COLOR_BGR2GRAY), (80, 50)).astype("float32")
            antes, _previo["g"] = _previo["g"], g
            return 0.0 if antes is None else float(abs(g - antes).mean())
        camino.medir_imagen = cambio_de_imagen
        camino.traba_por_imagen = float(cfg.get("traba_imagen", 6.0))
        def medir_giro(tecla: str, seg: float):
            """Aprieta `tecla` `seg` segundos y devuelve cuánto giró la vista (rad, positivo = como D); None si no se pudo medir."""
            from core.giro import rotacion_entre
            if not game_focused():
                return None
            antes = cap.capture()
            key_down(tecla)
            try:
                run.stop.wait(seg)
            finally:
                key_up(tecla)
            run.stop.wait(0.3)
            r = rotacion_entre(antes, cap.capture())
            return None if r is None else -r             # la imagen gira al revés que el personaje

        camino.medir_giro = medir_giro
        camino.humano = bool(cfg.get("caminar_humano", True))   # pure pursuit con deriva; false = el modo de siempre
        # Ruta primero: se traza entera, se ve en el visor y recién ahí se camina con W + Q/E (sin A/D, sin recalcular).
        camino.ruta_primero = bool(cfg.get("ruta_primero", True))
        camino.solo_marcha = camino.ruta_primero          # ruta primero camina solo con W + Q/E: no se calibra A/D
        camino.espera_ruta = float(cfg.get("espera_ruta", 2.5))
        if cfg.get("visor", True):
            from auto_m2.mapeo import Mapeador, correr_visor
            from core.mosaico import Mosaico
            mapeador = Mapeador(mapa, ruta_mapa, lambda t: None, Mosaico.cargar(ruta_mapa.with_name(f"{mapa_nombre}_terreno.png")))
            pos_visor = cfg.get("mapa_visor_pos") or [810, 0]       # a la derecha del juego: que no lo tape
            threading.Thread(target=correr_visor, args=(mapeador, run.stop, tuple(pos_visor)), daemon=True).start()
            run.stop.wait(1.5)
            rev.traer_juego()                                       # la ventana nueva no se queda con el foco del juego

            def mostrar_ruta(pos, ruta) -> None:
                if mapeador is not None:
                    mapeador.mostrar_ruta(pos, ruta, texto="Ruta lista: arranca en unos segundos" if ruta else "Sin ruta")
            camino.al_planear = mostrar_ruta
        self._radar_ctx = {"radar": radar}
        llegada = float(cfg.get("llegada", 3))      # pegado a la veta: hay que estar al lado para minar
        parada = float(cfg.get("parada", 3))        # se frena a estas unidades ANTES de la veta: encima de la roca el clic no entra

        def punto_de_parada(v) -> tuple:
            """El punto a `parada` unidades de la veta, sobre la línea desde donde está el personaje."""
            aqui = leer_posicion(cap.capture()) or estado["pos"]
            if not aqui or parada <= 0:
                return (v.x, v.y)
            dx, dy = aqui[0] - v.x, aqui[1] - v.y
            d = math.hypot(dx, dy)
            if d <= parada + llegada:
                return (aqui[0], aqui[1])                 # ya está a tiro: no camina de más
            punto = (v.x + dx / d * parada, v.y + dy / d * parada)
            c = mapa.celda
            if not camino._celda_libre(int(punto[0] // c), int(punto[1] // c)):
                # la veta está pegada a una zona prohibida (p. ej. la escalera norte): se para en el punto libre más cercano
                mejor = None
                for r in (3.0, 4.5, 6.0, 8.0, 10.0, 12.0):
                    for k in range(24):
                        a = k * math.pi / 12
                        q = (v.x + math.cos(a) * r, v.y + math.sin(a) * r)
                        if camino._celda_libre(int(q[0] // c), int(q[1] // c)):
                            dq = math.hypot(q[0] - aqui[0], q[1] - aqui[1])
                            if mejor is None or dq < mejor[0]:
                                mejor = (dq, q)
                    if mejor:
                        break
                if mejor:
                    avisar(f"El punto de parada cae en una zona prohibida: me paro en ({mejor[1][0]:.0f}, {mejor[1][1]:.0f}).")
                    return mejor[1]
            avisar(f"Parada en ({punto[0]:.0f}, {punto[1]:.0f}), a {parada:.0f} u de la veta; salgo de ({aqui[0]}, {aqui[1]}).")
            return punto

        from auto_m2.mouse import clic as hacer_clic
        from core.minado import Minero

        def a_juego(x: int, y: int):
            destino = rev.a_pantalla(int(x), int(y))
            return destino if destino and game_focused() else None

        def mover_en_juego(x: int, y: int) -> None:
            d = a_juego(x, y)
            if d:
                mover(*d)

        def clic_en_juego(x: int, y: int) -> None:
            d = a_juego(x, y)
            if d:
                hacer_clic(*d)

        def tocar_tecla(k: str) -> None:
            if game_focused():
                key_down(k)
                run.stop.wait(0.08)
                key_up(k)

        def vista_aerea() -> None:
            """G sostenida: sube la cámara lo más posible (vista desde arriba) para no errar el clic."""
            seg = float(cfg.get("vista_g_seg", 3))
            if seg <= 0 or not game_focused():
                return
            avisar(f"Vista aérea: mantengo G {seg:g} s.")
            key_down("g")
            try:
                run.stop.wait(seg)
            finally:
                key_up("g")
            run.stop.wait(0.6)

        def guardar_chat(img) -> str:
            carpeta_chat = carpeta / "chat_nuevo"
            carpeta_chat.mkdir(parents=True, exist_ok=True)
            ruta_img = carpeta_chat / f"chat_{time.strftime('%Y%m%d_%H%M%S')}.png"
            cv2.imwrite(str(ruta_img), img)
            return str(ruta_img)

        base = cfg.get("punto_base", [161, 849])         # desde acá se ve todo el terreno y cualquier veta nueva

        def pasar_escalera(destino_y: float) -> bool:
            """Cruzar la línea del acantilado (norte ↔ sur) solo se puede por la escalera: si el destino queda del otro lado,
            primero se va al pie (o a la cabeza) de la escalera ya marcada y recién ahí se sigue. False si no se pudo."""
            cruce = float(cfg.get("escalera_cruce_y", 872))
            pie, cabeza = cfg.get("escalera_pie", [162, 886]), cfg.get("escalera_cabeza", [162, 860])
            aqui = leer_posicion(cap.capture())
            if not aqui:
                return True
            if aqui[1] < cruce <= destino_y:
                pasos, que = [cabeza, pie], "bajar"
            elif aqui[1] >= cruce > destino_y:
                pasos, que = [pie, cabeza], "subir"            # primero al PIE: directo a la cabeza el plan rodeaba el
            else:                                              # acantilado por el oeste y se trababa contra él (11/12)
                return True
            entrada, salida = pasos
            if abs(aqui[0] - pie[0]) <= 8 and min(pie[1], cabeza[1]) - 2 <= aqui[1] <= max(pie[1], cabeza[1]) + 2:
                avisar(f"Ya estoy sobre la escalera en {tuple(aqui)}: voy derecho a {tuple(salida)}.")   # volver al pie choca con la baranda (11/12)
                r = camino.recto((float(salida[0]), float(salida[1])), tolerancia=4.0)
                avisar(f"Resultado de {que} por la escalera: {r}")
                return r == "llego"
            avisar(f"Para {que} uso la escalera: paso por {tuple(pasos[0])} y después por {tuple(pasos[1])}.")
            r = camino.ir_a((float(entrada[0]), float(entrada[1])), tolerancia=4.0, tiempo_max=float(cfg.get("tiempo_max", 90)))
            if r in ("trabado", "timeout"):
                camino.liberar()
                r = camino.ir_a((float(entrada[0]), float(entrada[1])), tolerancia=4.0, tiempo_max=float(cfg.get("tiempo_max", 90)))
            if r == "llego":                                   # la escalera en sí, derecho: el plan la da por cerrada
                r = camino.recto((float(salida[0]), float(salida[1])), tolerancia=4.0)
            avisar(f"Resultado de {que} por la escalera: {r}")
            return r == "llego"

        def calibrar_si_falta() -> bool:
            """Tras minar el rumbo queda sin medir: antes de volver al punto medio hay que calibrar W (y Q/E), como en caminar_a."""
            if camino.adelante is not None:
                return True
            for _ in range(3):
                if (camino.calibrar_solo_w() if camino.solo_marcha else camino.calibrar()):
                    break
                camino.liberar()
                run.stop.wait(1.0)
            else:
                return False
            if cfg.get("giro_por_imagen", True):
                camino.calibrar_giro_imagen()
            if not camino.teclas_marcha and cfg.get("giro_qe", True):
                camino.calibrar_marcha()
            return bool(camino.teclas_marcha) or not camino.ruta_primero

        def volver_a_base() -> str:
            """Con la veta agotada, vuelve al punto de vigilancia."""
            fases.entrar(BASE)
            casa = rev.a_pantalla(*CURSOR_CASA)
            if not base or not casa or not game_focused():
                return "sin_foco"
            mover(*casa)                                 # el mouse sobre la flecha: así se lee la posición al caminar
            run.stop.wait(0.5)
            avisar(f"Vuelvo al punto de vigilancia {tuple(base)}.")
            if not calibrar_si_falta():
                return "sin_calibrar"
            if not pasar_escalera(float(base[1])):
                return "escalera"
            res = camino.ir_a((float(base[0]), float(base[1])), tolerancia=float(cfg.get("tolerancia_base", 3)),
                              tiempo_max=float(cfg.get("tiempo_max", 90)))
            if res in ("trabado", "timeout"):
                avisar(f"Resultado de volver a la base: {res}. Salgo de la esquina y reintento una vez.")
                camino.liberar()
                res = camino.ir_a((float(base[0]), float(base[1])), tolerancia=float(cfg.get("tolerancia_base", 3)),
                                  tiempo_max=float(cfg.get("tiempo_max", 90)))
            camino.soltar_todo()
            avisar(f"Resultado de volver a la base: {res}")
            if res in ("sin_posicion", "sin_calibrar", "trabado", "timeout"):
                camino.rumbo = None                       # perdió el rumbo o la posición: se recalibra en el próximo viaje
                avisar("No llegué al punto medio: recalibro en el próximo viaje.")
            return res

        def girar_camara(tecla: str) -> None:
            """Un toque corto de Q/E: gira un poco la cámara (con las teclas registradas, el guardia las suelta si algo se cuelga)."""
            if not game_focused():
                return
            key_down(tecla)
            try:
                run.stop.wait(float(cfg.get("giro_camara_seg", 0.35)))
            finally:
                key_up(tecla)

        veta_actual: dict = {"v": None}

        def donde_esta_la_veta():
            """Dónde debería verse la veta en pantalla: por la posición del personaje, su rumbo y la posición de la veta."""
            from core.minado import esperada_en_pantalla
            v, aqui = veta_actual["v"], leer_posicion(cap.capture())
            if v is None or aqui is None or camino.rumbo is None:
                return None
            return esperada_en_pantalla(aqui, (v.x, v.y), camino.rumbo)

        def mantener_camara(tecla: str, seg: float) -> None:
            """R acerca, F aleja, G sube, T baja: la tecla se mantiene `seg` s (un toque corto de R abre la Alquimia)."""
            if not game_focused():
                return
            key_down(tecla)
            try:
                run.stop.wait(seg)
            finally:
                key_up(tecla)

        def pulso_de_tecla(tecla: str, seg: float) -> None:
            """Un toque corto de W/Q/E para el servo visual (con las teclas registradas, el guardia las suelta si se cuelgan)."""
            if not game_focused():
                return
            key_down(tecla)
            try:
                run.stop.wait(seg)
            finally:
                key_up(tecla)

        def veta_en_minimapa_dos_lecturas() -> Optional[bool]:
            """Para la roca que no aparece: True si el minimapa todavía muestra la veta, False solo si falta en dos lecturas."""
            v = veta_actual["v"]
            if v is None:
                return None
            a1 = punto_de_veta_en_minimapa(v)
            if a1:
                return True
            run.stop.wait(0.8)
            a2 = punto_de_veta_en_minimapa(v)
            if a2:
                return True
            return False if (a1 is False and a2 is False) else None

        from core.catalogo import Catalogo
        catalogo_vetas = Catalogo("vetas") if cfg.get("catalogo_imagenes", True) else None
        from core import juez as juez_ia                       # IA de la 3060 (Ollama): si no está, contesta None y sigue igual
        juez_veta = juez_ia.es_veta if cfg.get("juez_ia", True) else None

        def minar_veta(nombre: Optional[str] = None) -> str:
            """Vista aérea, nombres apagados: roca oscura junto al personaje, mouse encima para ver el nombre, clic."""
            minero = Minero(lambda: cap.capture(), mover_en_juego, clic_en_juego, run.stop.wait, avisar, catalogo=catalogo_vetas,
                            abortar=lambda: run.stop.is_set() or not game_focused(), turno=turno,
                            girar=girar_camara if int(cfg.get("giros_camara", 3)) > 0 else None,
                            max_giros=int(cfg.get("giros_camara", 3)), teclas_giro=tuple(cfg.get("teclas_giro", ["e", "q"])),
                            reposo=(int(reposo[0]), int(reposo[1])),
                            registrar=(lambda motivo, frame, ctx: diario.caso(motivo, frame, veta=nombre, pos=estado["pos"], **ctx)) if diario else None,
                            nombre_esperado=nombre, max_esperas_mob=int(cfg_def.get("esperas_mob", 4)) if defender_on else 10,
                            espera=float(cfg.get("espera_minado", 120)), reintentos=int(cfg.get("reintentos_minado", 60)),
                            preparar=vista_aerea, guardar_desconocido=guardar_chat, donde=donde_esta_la_veta,
                            veta_en_minimapa=veta_en_minimapa_dos_lecturas, pulso=pulso_de_tecla, servo_pulsos=int(cfg.get("servo_pulsos", 0)),
                            servo_px_ok=float(cfg.get("servo_px_ok", 60)), giros_rescate=int(cfg.get("giros_rescate", 4)), radio_roca_cerca=int(cfg.get("radio_roca_cerca", 100)),
                            camara=mantener_camara, zoom_revision=bool(cfg.get("zoom_revision", False)),
                            al_confirmar=lambda: (viaje.get("publicar") or (lambda: None))(),
                            huecos_por_camara=bool(cfg.get("huecos_por_camara", True)), ocupada_roca=float(cfg.get("ocupada_roca", 0.35)),
                            eventos=(lambda n, d: diario.evento(n, veta=nombre, **d)) if diario else None, tecla=tocar_tecla, z_max=int(cfg.get("z_max", 20)), z_cada=float(cfg.get("z_cada", 0.7)), juez=juez_veta)
            inicio_minado = time.monotonic()
            resultado_minado = minero.minar()
            avisar(f"Minado: {resultado_minado}")
            if diario:
                diario.veta(veta=nombre or "?", pos=estado["pos"], resultado=resultado_minado,
                            segundos=round(time.monotonic() - inicio_minado), **minero.stats)
            camino.rumbo = None                          # los giros de cámara dejaron el rumbo viejo: se recalibra en el próximo viaje
            a_reposo()
            return resultado_minado

        def minar_con_defensa(v) -> str:
            """Mina; si un mob se queda encima de la veta, pelea con el auto caza, vuelve y reintenta."""
            nombre = v.nombre if v.nombre and not v.nombre.startswith("(") else None
            veta_actual["v"] = v
            if not defender_on:
                return minar_veta(nombre)
            equipo = self.hacer_equipo(avisar, run.stop.wait, a_reposo)
            defensa = Defensa(lambda: cap.capture(),
                              lambda: rev.traer_juego() and rev.encender_autocaza(tecla_autocaza),
                              lambda: rev.detener_autocaza(tecla_autocaza), run.stop.wait, avisar,
                              abortar=lambda: run.stop.is_set() or not game_focused(),
                              radio=float(cfg_def.get("radio", 250)), tope=float(cfg_def.get("tope", 90)),
                              calma=int(cfg_def.get("calma", 3)),
                              armar=lambda: rev.traer_juego() and equipo.armar(),
                              picar=lambda: rev.traer_juego() and equipo.picar())

            def volver_a_la_veta() -> bool:
                r = camino.ir_a(punto_de_parada(v), tolerancia=llegada, tiempo_max=float(cfg.get("tiempo_max", 90)))
                camino.soltar_todo()
                avisar(f"Vuelta a la veta tras defender: {r}")
                return r == "llego"

            def defender() -> str:
                if diario:
                    diario.caso("defensa_inicio", cap.capture(), veta=nombre, pos=estado["pos"])
                resultado = defensa.defender()
                if diario:
                    diario.caso(f"defensa_{resultado}", cap.capture(), veta=nombre, pos=estado["pos"])
                return resultado

            return minar_defendiendo(lambda: minar_veta(nombre), defender, volver_a_la_veta, self.parar,
                                     max_defensas=int(cfg_def.get("max_defensas", 2)), avisar=avisar)

        def caminar_a(v) -> None:
            v.visitada = True
            fases.entrar(CAMINAR)
            casa = rev.a_pantalla(*CURSOR_CASA)
            if not casa or not game_focused():
                return
            mover(*casa)                         # mouse sobre la flecha: así se lee la posición mientras camina
            run.stop.wait(0.5)
            if mapeador is not None:
                mapeador.mostrar_ruta(None, [], veta=(v.x, v.y))      # la cruz amarilla marca a dónde va
            try:
                if camino.adelante is None:
                    for k in range(3):                  # la calibración mide con ±1 de ruido: se repite antes de rendirse
                        if (camino.calibrar_solo_w() if camino.solo_marcha else camino.calibrar()):
                            break
                        avisar("Pruebo salir de donde estoy (puede ser una esquina o un choque).")
                        camino.liberar()
                        run.stop.wait(1.0)
                    else:
                        avisar("No pude calibrar el movimiento tras 3 intentos: no camino hasta la veta.")
                        return
                    if cfg.get("giro_por_imagen", True):
                        camino.calibrar_giro_imagen()            # lo primero: Q/E por la rotación de la imagen
                    if not camino.teclas_marcha and cfg.get("giro_qe", True) and not camino.calibrar_marcha():
                        avisar("Q/E no giran con la W apretada o no se pudo medir.")
                if camino.ruta_primero and not camino.teclas_marcha:
                    avisar("Para caminar necesito W + Q/E calibrados y no se pudo medir: no camino (cerrá y reintentá en un lugar despejado).")
                    camino.rumbo = None                       # se vuelve a calibrar en el próximo intento
                    return
                avisar(f"Camino hasta {v.nombre} en ({v.x}, {v.y})")
                if not pasar_escalera(float(v.y)):
                    return
                viaje.update(v=v, t=time.time(), fallos=0)
                if rol == "lider" and vig is not None and vig.canal is not None and not getattr(v, "solo_ir", False):
                    canal_v = vig.canal

                    def publicar(v=v, canal_v=canal_v) -> None:
                        # Recién con la veta confirmada y a punto de minar: mientras la líder espera cada resultado suelta
                        # el mouse y la seguidora puede caminar. Si caminaban las dos a la vez, el mouse compartido les
                        # arruinaba la lectura de la posición («sin_posicion») a las dos (11/12).
                        if not viaje.get("tablero"):
                            viaje["tablero"] = tablero.publicar(canal_v, v.x, v.y, v.nombre or "veta")
                            avisar(f"Aviso a las demás: {v.nombre} en el CH{canal_v} ({v.x}, {v.y}), ya la estoy minando.")
                    viaje["publicar"] = publicar
                resultado = camino.ir_a(punto_de_parada(v), tolerancia=llegada, tiempo_max=float(cfg.get("tiempo_max", 90)))
                if resultado in ("trabado", "timeout"):
                    avisar(f"Resultado de caminar a ({v.x}, {v.y}): {resultado}. Salgo de la esquina y reintento una vez.")
                    camino.liberar()
                    resultado = camino.ir_a(punto_de_parada(v), tolerancia=llegada, tiempo_max=float(cfg.get("tiempo_max", 90)))
                viaje["v"] = None
                avisar(f"Resultado de caminar a ({v.x}, {v.y}): {resultado}")
                if getattr(v, "desaparecio", False) and vig and vig.canal is not None:
                    vig.descartar(vig.canal, int(v.x), int(v.y), time.time(), float(cfg.get("negra_ttl_min", 20)) * 60)
                v.resuelta = getattr(v, "desaparecio", False) or (resultado == "llego" and not cfg.get("minar", True))   # si se fue, no hay qué reintentar
                v.llego = resultado == "llego"
                if resultado == "llego" and cfg.get("minar", True) and not getattr(v, "solo_ir", False):
                    camino.soltar_todo()
                    fases.entrar(MINAR)
                    fin = minar_con_defensa(v)
                    if fin == "minada":
                        v.resuelta = True
                    if vig and fin in ("sin_veta", "no_es_veta") and vig.canal is not None:
                        vig.descartar(vig.canal, int(v.x), int(v.y), time.time(), float(cfg.get("negra_ttl_min", 20)) * 60)
                        avisar(f"La veta {v.nombre} en ({v.x}, {v.y}) no estaba: la saco de las notas y no vuelvo por ella.")
                    if fin != "abortado":                     # terminó (se agotó o no se pudo): al medio y a seguir
                        volver_a_base()
            finally:
                viaje.pop("publicar", None)
                if viaje.get("tablero"):
                    tablero.cerrar(viaje.pop("tablero"))        # terminó con esa veta: las demás dejan de ir
                fases.entrar(LEER)
                viaje["v"] = None
                camino.soltar_todo()
                guardar_traza()
                mapa.guardar(ruta_mapa)
                a_reposo()

        a_reposo()
        log.info("Radar de vetas encendido")
        vig = None
        if cfg.get("vigilante", False):
            from core import canal as canal_mod, vista
            from core.vigilante import BUSCAR, COSECHAR, ESPERAR, Vigilante
            vig = Vigilante(tuple(cfg.get("canales", (1, 2, 3, 4, 5, 6))), float(cfg.get("vencen_min", 15)) * 60,
                            float(cfg.get("lectura_s", 14)), cfg.get("prioridad") if isinstance(cfg.get("prioridad"), dict) else None)
            vig.lectura_vacia = float(cfg.get("lectura_vacia_s", vig.lectura_vacia))
            if cfg.get("esperar_oleada", True):
                def _hasta_la_oleada(ahora: float) -> float:
                    import csv
                    from core.visitas import fin_de_espera, inicios_de_oleada
                    ruta = os.path.join(BASE_DIR, "vetas", "visitas.csv")
                    try:
                        with open(ruta, encoding="utf-8") as f:
                            inicios = inicios_de_oleada(csv.DictReader(f))
                    except OSError:
                        inicios = []
                    return fin_de_espera(ahora, inicios, float(cfg.get("oleada_margen_min", 10)) * 60,
                                         float(cfg.get("oleada_sin_datos_min", 20)) * 60)
                vig.esperar_oleada = _hasta_la_oleada
            actual = canal_mod.leer_canal(cap.capture())
            if actual:
                vig.llego(actual, time.time())
                radar.registro.canal = f"CH{actual}"
            avisar(f"Vigilante de canales: {'estoy en CH' + str(actual) if actual else 'no sé en qué canal estoy: arranco por el CH1'}.")

        def reponer_pendientes() -> None:
            for v in radar.registro.vetas:
                if v.exacta and not v.visitada and vig.valor(v.nombre) > 0 and v not in radar.pendientes:
                    radar.pendientes.append(v)

        def vigilar() -> None:
            """Mientras se busca solo se camina a la lágrima: el resto se anota (core/vigilante.py)."""
            if vig.fase in (BUSCAR, ESPERAR):              # esperando la oleada también: solo la lágrima se camina
                for v in list(radar.pendientes):
                    if v.nombre == "(nombre nuevo)" and not getattr(v, "avisada", False):
                        v.avisada = True                       # excepción (Mateo, 11/12): una mascota parada sobre la lágrima
                        avisar(f"No pude leer el nombre de la veta en ({v.x}, {v.y}): voy a ver qué es.")   # tapa su nombre
                        continue
                    if v.nombre == "(nombre nuevo)":
                        continue
                    if not vig.es_top(v.nombre):
                        radar.pendientes.remove(v)
                        if v.nombre and not v.nombre.startswith("(") and vig.valor(v.nombre) > 0:
                            vig.anotar(v.nombre, v.x, v.y, time.time())
                            avisar(f"Anoto {v.nombre} en ({v.x}, {v.y}) del CH{vig.canal}: sigo buscando lágrima.")

        from core.fases import BASE, CAMINAR, CANAL, ESPERA, LEER, MINAR, Fases
        fases = Fases({k: float(v) for k, v in (cfg.get("fase_deadline_s") or {}).items()})
        global _TURNO
        from core.turno import Turno
        turno = _TURNO = Turno(PERFIL or "unico", str(Path(BASE_DIR) / "control" / "turno"), hwnd=game_hwnd,
                               activo=os.getenv("M2_VENTANA_N", "").strip().isdigit(), abortar=run.stop.is_set)
        if turno.activo:
            def ceder_y_volver() -> None:
                """Caminando no se retiene el turno: el otro cliente puede hacer su clic. Pero su clic se lleva el mouse
                (es uno solo) y la posición se lee con el mouse sobre la flecha del minimapa: al recuperar el turno se
                vuelve a la flecha. Sin esto, A daba «sin_posicion» cuando B se estacionaba mientras ella caminaba (11/12)."""
                if turno.ceder():
                    casa = rev.a_pantalla(*CURSOR_CASA)
                    if casa:
                        mover(*casa)
                        run.stop.wait(0.3)
            camino.ceder = ceder_y_volver
        turno.adquirir()                                # el turno desde el arranque: lo de antes del bucle también usa mouse y teclado
        from core.tablero import Tablero
        rol = str(cfg.get("rol", "")).lower()           # "lider": busca y anota la veta · "seguidor": espera en la selección y va a ella
        tablero = Tablero(str(Path(BASE_DIR) / "control" / "tablero"))

        def vigia_de_fases() -> None:
            """Hilo aparte: si una fase pasa de su tope, suelta las teclas y avisa; a la 2.ª vez seguida, frena."""
            while not run.stop.wait(5.0):
                if fases.vencida():
                    soltar_todo()
                    self.vigia.avisar("fase", f"⚠️ La fase «{fases.fase}» lleva {fases.segundos() / 60:.0f} min sin terminar: suelto las teclas.",
                                      cooldown=60, grave=True)
                    if fases.avisos >= 2 and cfg.get("recuperacion", True):
                        self.parar(f"la fase «{fases.fase}» lleva {fases.segundos() / 60:.0f} min colgada")
                        return

        threading.Thread(target=vigia_de_fases, name="vigia-fases", daemon=True).start()

        ultimo_hito = {"t": time.time(), "que": "arranque"}

        def hito(que: str) -> None:
            ultimo_hito["t"], ultimo_hito["que"] = time.time(), que

        def vigilar_progreso() -> None:
            """Sin ningún hito (llegó, picó, cambió de canal, vio una veta) en N min, avisa fuerte: algo lo tiene parado."""
            quieto = time.time() - ultimo_hito["t"]
            if quieto > float(cfg.get("sin_progreso_min", 5)) * 60:
                self.vigia.avisar("progreso", f"⚠️ Hace {quieto / 60:.0f} min que no avanza (último hito: {ultimo_hito['que']}).",
                                  cooldown=300, grave=True)

        def en_el_mundo() -> bool:
            from core import canal as canal_mod
            return canal_mod.es_mundo(cap.capture())

        def registrar_visita() -> None:
            """Una fila por canal leído: sin el denominador (visitas sin veta) no hay tasas ni predicción."""
            try:
                import csv
                ruta = os.path.join(BASE_DIR, "vetas", "visitas.csv")
                os.makedirs(os.path.dirname(ruta), exist_ok=True)
                nuevo = not os.path.exists(ruta)
                from core.visitas import COLUMNAS, fila_visita
                with open(ruta, "a", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    if nuevo:
                        w.writerow(COLUMNAS)
                    w.writerow(fila_visita(radar.registro.canal, time.time() - vig.llegada, radar.registro.vetas))
            except Exception:
                log.exception("No pude anotar la visita")

        def huir(cuando: str) -> None:
            """Le pegan: se aleja corriendo a un punto ya pisado a 25-45 u y espera a que la vida se quede quieta. No
            se cambia de canal bajo ataque: la cuenta regresiva de 10 s la deja en el mapa recibiendo golpes (murió
            dos veces así en la 3060, 11/12)."""
            from core.ataque import elegir_refugio
            from core.mapa import PISABLE
            avisar(f"⚠️ Me están pegando ({cuando}: la vida bajó {self.golpes.caida():.0%} en 8 s). Me alejo antes de seguir.")
            fases.entrar(CAMINAR)
            desde = None
            for vez in range(int(cfg.get("huidas_max", 3))):   # el mob la persigue: si le vuelven a pegar, más lejos
                casa = rev.a_pantalla(*CURSOR_CASA)
                if not (casa and game_focused()) or run.stop.is_set():
                    break
                mover(*casa)
                run.stop.wait(0.4)
                pos = leer_posicion(cap.capture())
                if not pos:
                    break
                pisables = [((cx + 0.5) * mapa.celda, (cy + 0.5) * mapa.celda)
                            for (cx, cy), e in mapa.celdas.items() if e == PISABLE]
                anillo = (25.0, 45.0) if vez == 0 else (35.0, 60.0)
                refugio = elegir_refugio(pos, pisables, lambda x, y: mapa.en_zona_prohibida(x, y), lejos=anillo,
                                         evitar=desde or pos)
                if not refugio:
                    avisar("No encontré a dónde alejarme: espero a que pare.")
                    break
                self.golpes.olvidar()                        # desde acá cuentan solo los golpes nuevos
                r = camino.ir_a(refugio, tolerancia=llegada, tiempo_max=float(cfg.get("huida_max_s", 25)))
                camino.soltar_todo()
                avisar(f"Huida {vez + 1} a ({refugio[0]:.0f}, {refugio[1]:.0f}): {r}.")
                desde = pos
                t0 = time.time()                             # se queda mirando unos segundos: ¿la siguieron?
                while not run.stop.is_set() and time.time() - t0 < float(cfg.get("huida_observar_s", 8)):
                    if self.golpes.bajo_ataque(0.15):
                        break
                    run.stop.wait(0.5)
                if not self.golpes.bajo_ataque(0.15):
                    break
                avisar("Me siguieron hasta acá: me alejo más.")
            t0 = time.time()
            while not run.stop.is_set() and time.time() - t0 < float(cfg.get("huida_calma_s", 30)) and not self.golpes.calma():
                run.stop.wait(1.0)
            avisar("La vida está quieta: sigo." if self.golpes.calma() else "Sigo recibiendo golpes, pero no me quedo quieta: sigo.")
            self.golpes.olvidar()
            camino.rumbo = None
            fases.entrar(ESPERA if vig and vig.fase == ESPERAR else LEER)

        def siguiente_canal() -> None:
            ahora = time.time()
            from core.radar import MAX_INTENTOS_LECTURA
            sin_leer = sum(1 for v in radar.registro.vetas if not v.exacta and v.intentos < MAX_INTENTOS_LECTURA)
            if run.stop.is_set() or radar.pendientes or not vig.lectura_lista(ahora, sin_leer, len(radar.registro.vetas)):
                return
            if not game_focused():
                return
            esperaba = vig.fase == ESPERAR
            destino = vig.proximo(ahora, bool(radar.registro.vetas))
            if destino is not None or (vig.fase == ESPERAR and not esperaba):
                registrar_visita()                      # una fila por canal leído (no una por ciclo mientras espera)
            if destino is None:
                if vig.fase == COSECHAR:
                    avisar(f"Cosecho lo que hay en el CH{vig.canal}.")
                    reponer_pendientes()
                elif vig.fase == ESPERAR:
                    hito("esperando la oleada")         # esperar no es estar trabada
                    if not esperaba:
                        fases.entrar(ESPERA)
                        avisar(f"Vuelta entera sin ninguna veta: estamos entre oleadas. Espero en el CH{vig.canal} mirando "
                               f"el minimapa hasta que salga una (como mucho hasta las {time.strftime('%H:%M', time.localtime(vig.espera_hasta))}).")
                return
            if self.golpes.bajo_ataque():
                huir("antes de cambiar de canal")
            if esperaba:
                fases.entrar(LEER)
                avisar("Salió una veta en el minimapa: empezó la oleada, sigo buscando." if radar.registro.vetas
                       else "Se pasó la hora estimada de la oleada sin vetas acá: doy una vuelta igual.")
            fases.entrar(CANAL)
            for intento in range(3):
                avisar(f"Vigilante: {'cosecha en' if vig.fase == COSECHAR else 'sigo buscando en'} el CH{destino}.")
                if self.cambiar_canal(destino, avisar, run.stop.is_set):
                    destino = self.canal_real or destino
                    vig.llego(destino, time.time())
                    radar.registro.vetas.clear()
                    radar.pendientes.clear()
                    radar.ultimo_hover = float("-inf")
                    radar.registro.canal = f"CH{destino}"
                    camino.rumbo = None                         # el personaje entra mirando para otro lado: se recalibra
                    try:                                        # primero se mira el minimapa desde donde se entró: puede haber una lágrima a la vista
                        t_lectura = time.time()
                        while not run.stop.is_set() and time.time() - t_lectura < 6.0:
                            radar.ciclo()
                            run.stop.wait(1.0)
                            sin_nombre = [v for v in radar.registro.vetas if not v.exacta and v.intentos < 4]
                            if time.time() - t_lectura >= 2.0 and not sin_nombre:
                                break               # ya se leyeron todos los carteles: no hace falta esperar más
                    except Exception:
                        log.exception("No pude leer el minimapa al entrar")
                    if any(vig.es_top(v.nombre) for v in radar.registro.vetas if v.nombre):
                        avisar(f"Lágrima a la vista al entrar al CH{destino}: voy directo, sin pasar por el punto medio.")
                        hito("cambié de canal")
                        fases.entrar(LEER)
                        return
                    if base and cfg.get("base_tras_canal", True):
                        # se entra por un rincón: desde el punto medio se ve todo el terreno, y de ahí se lee el minimapa
                        from core.radar import Veta
                        ahora2 = time.time()
                        centro = Veta(id=-2, x=int(base[0]), y=int(base[1]), visto=ahora2, primero=ahora2,
                                      nombre="(punto medio)", exacta=True)
                        centro.solo_ir = True
                        pos_ini = None
                        casa_ini = rev.a_pantalla(*CURSOR_CASA)
                        if casa_ini and game_focused():
                            mover(*casa_ini)                    # mouse sobre la flecha: así se lee la posición
                            run.stop.wait(0.5)
                            pos_ini = leer_posicion(cap.capture())
                        if pos_ini and math.hypot(pos_ini[0] - base[0], pos_ini[1] - base[1]) <= llegada:
                            avisar(f"Entré al CH{destino} y ya estoy en el punto medio {tuple(pos_ini)}: no camino ni calibro.")
                        else:
                            avisar(f"Entré al CH{destino}: voy al punto medio {tuple(base)} antes de leer el minimapa.")
                            caminar_a(centro)
                        vig.llegada = time.time()                # los 14 s de lectura cuentan desde que llegó
                        radar.ultimo_hover = float("-inf")
                    hito("cambié de canal")
                    fases.entrar(LEER)
                    return
                if run.stop.is_set():                        # lo frenaron: no se toca nada más
                    return
                if getattr(self, "cambio_por_golpes", False):  # el canal no tiene la culpa: primero escaparse
                    huir("en el cambio de canal")
                    fases.entrar(LEER)
                    return                                   # se reintenta en la próxima vuelta del bucle
                vig.fallo(destino)
                avisar(f"No pude entrar al CH{destino}: lo salteo en esta vuelta.")
                destino = vig.proximo(time.time())
                if destino is None:
                    break
            fases.entrar(LEER)
            if not en_el_mundo():
                avisar("No logré volver al mundo tras varios cambios de canal fallidos: freno para no dejarlo en el menú.")
                self.parar("no pude volver al mundo tras un cambio de canal fallido")

        def seguidor() -> None:
            """Espera estacionada en «Elegir Servidor»; cuando la líder anota una veta, entra a ese canal y va a ella."""
            from core.radar import Veta
            vistas, estacionado = set(), False
            dx, dy = (cfg.get("seguidor_offset") or [0, 0])[:2]          # a la veta misma: al llegar, el hueco libre se elige por la cámara (con 5,4 la roca quedaba fuera de pantalla)
            while not run.stop.wait(1.0):
                if not estacionado:
                    if not turno.adquirir():
                        continue
                    try:
                        avisar("Seguidora: me estaciono en la selección de canal.")
                        estacionado = self.cambiar_canal(0, avisar, cancelar=run.stop.is_set, modo="estacionar")
                    finally:
                        turno.soltar()
                    continue
                if fases.fase != ESPERA:
                    fases.entrar(ESPERA)                     # esperar a la líder no es estar colgada (frenaba a los 3 min)
                self.vigia.cambiando_canal = True            # estacionada en «Elegir Servidor» a propósito: que el vigía no la dé por caída
                t = tablero.vigente()
                if not t or t["id"] in vistas:
                    continue
                vistas.add(t["id"])
                if not turno.adquirir():
                    continue
                try:
                    avisar(f"Seguidora: la líder va a {t['nombre']} en el CH{t['canal']} ({t['x']:.0f}, {t['y']:.0f}): entro.")
                    estacionado = False                      # sale de la selección haya o no entrado: después se vuelve a estacionar
                    if not self.cambiar_canal(int(t["canal"]), avisar, cancelar=run.stop.is_set, modo="entrar"):
                        continue
                    ahora = time.time()
                    if base:
                        centro = Veta(id=-2, x=int(base[0]), y=int(base[1]), visto=ahora, primero=ahora, nombre="(punto medio)", exacta=True)
                        centro.solo_ir = True
                        caminar_a(centro)                    # desde el punto medio se ve todo el terreno: de ahí a la veta
                    if tablero.vigente() and tablero.vigente()["id"] == t["id"] and not run.stop.is_set():
                        v = Veta(id=-3, x=int(t["x"] + dx), y=int(t["y"] + dy), visto=ahora, primero=ahora, nombre=t["nombre"], exacta=True)
                        caminar_a(v)
                except Exception:
                    log.exception("Falló un ciclo de la seguidora")
                finally:
                    turno.soltar()

        if rol == "seguidor":
            seguidor()
            turno.soltar()
            return

        while not run.stop.wait(float(cfg.get("cada", 1.5))):
            if not turno.adquirir():                    # sin turno no se toca el mouse ni el teclado
                continue
            if fases.fase == LEER:
                fases.entrar(LEER)                      # el bucle sigue girando: el reloj de «leer» se reinicia solo si se cuelga
            if not game_focused():
                continue
            try:
                if fases.fase in (LEER, ESPERA) and self.golpes.bajo_ataque():
                    huir("parada mirando el minimapa")      # parada en el punto medio o esperando la oleada
                radar.ciclo()
                if len(radar.registro.vetas) != ultimo_hito.get("n", 0):
                    ultimo_hito["n"] = len(radar.registro.vetas)
                    hito("cambió lo que se ve en el minimapa")
                vigilar_progreso()
                if vig:
                    vigilar()
                if cfg.get("caminar", True) and radar.pendientes:
                    pos = estado["pos"] or (0, 0)
                    valores = cfg.get("prioridad") if isinstance(cfg.get("prioridad"), dict) else None
                    for inutil in [x for x in radar.pendientes if valor_de(x.nombre, valores) <= 0]:
                        radar.pendientes.remove(inutil)                     # no sirve: no se va (decisión de Mateo)
                        avisar(f"Ignoro {inutil.nombre} en ({inutil.x}, {inutil.y}): no está en la lista de las que sirven.")
                    if not radar.pendientes:
                        if vig:
                            siguiente_canal()
                        continue
                    v = elegir_veta(radar.pendientes, pos, valores, float(cfg.get("bonus_por_valor", BONUS_POR_VALOR)))
                    if len(radar.pendientes) > 1:
                        avisar(f"Elijo {v.nombre or 'veta'} entre {len(radar.pendientes)} pendientes.")
                    radar.pendientes.remove(v)
                    caminar_a(v)
                    hito("terminé de caminar/minar una veta")
                    if vig and vig.es_top(v.nombre) and not getattr(v, "resuelta", False) and not getattr(v, "llego", False) and not run.stop.is_set():
                        v.reintentos = getattr(v, "reintentos", 0) + 1       # una lágrima no se deja por un viaje fallido
                        if v.reintentos <= 2:
                            avisar(f"No llegué a {v.nombre}: la reintento ({v.reintentos}/2) antes de cambiar de canal.")
                            v.visitada = False
                            radar.pendientes.append(v)
                if vig:
                    siguiente_canal()
            except Exception:
                log.exception("Falló un ciclo del radar")
                self.vigia.avisar("ciclo_radar", "⚠️ Falló un ciclo del radar (mirá el log).", cooldown=120)
            finally:
                turno.ceder()                           # fin de vuelta, sin teclas apretadas: si el otro cliente espera, le toca
        turno.soltar()                                  # el modo terminó: el otro cliente no se queda esperando

    def _start_actions(self, run: Run) -> None:
        for action in run.mode.on_start:
            if run.stop.is_set():
                return
            if action[0] == "autocaza":  # fuera de _do: usa el mouse y toca teclas por su cuenta
                self._autocaza(run, str(action[1]))
            else:
                self._do(run, action)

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

    FRENO_RESPETA_S = 120.0     # un freno manual reciente gana sobre el revivir (que tarda ~15 s en volver)

    def frenado_hace_poco(self) -> bool:
        return time.time() - getattr(self, "_frenado_en", float("-inf")) < self.FRENO_RESPETA_S

    def reanudar(self, mode_id: str) -> bool:
        """Prende el modo si no hay ninguno andando (a diferencia de `toggle`, nunca lo apaga). Si alguien lo frenó a
        mano mientras estaba muerto, no lo retoma: el revivir volvía a minar después de un «apagar» (3060, 11/12)."""
        if self.frenado_hace_poco():
            log.info("Revivido, pero lo frenaron a mano hace poco: no retomo el modo.")
            return False
        if not self.active:
            self.toggle(mode_id)
        return True

    def _sondeo_loop(self, run: Run) -> None:
        """Modo Minar en «sondeo» (`"minar_modo": "sondeo"`): camina derecho a los puntos que el mapa no sabe si se pisan
        y anota los choques en `mapas/sondeo/<fecha>/` (ver core/sondeo.py). No mina ni cambia de canal."""
        if not self.vigia:
            log.warning("Sin vigía no puedo leer el minimapa")
            return
        import cv2
        from pathlib import Path
        from auto_m2.mouse import mover
        from core.camino import Camino
        from core.mapa import Mapa
        from core.posicion import leer_posicion
        from core.radar import CURSOR_CASA
        from core.sondeo import Sondeo, cargar_probados, cargar_choques
        from core.vista import detectar as ver_vista

        cfg = load_config()
        nombre = str(cfg.get("mapa", "templo_hwang"))
        ruta = Path(BASE_DIR) / "mapas" / f"{nombre}.json"
        rev, cap = self.vigia.reviver(), self.vigia.capture
        copia = Mapa.respaldar(ruta, "antes_del_sondeo")
        mapa = Mapa.cargar(ruta, nombre)
        scfg = cfg.get("sondeo", {}) or {}

        def avisar(texto: str) -> None:
            log.info("Sondeo: %s", texto)
            self.vigia.avisar("sondeo", f"🧭 {texto}", cooldown=0)

        casa = rev.a_pantalla(*CURSOR_CASA)
        if not casa or not game_focused():
            avisar("Poné el juego al frente y volvé a prender el 7.")
            return
        mover(*casa)
        run.stop.wait(0.6)
        if copia:
            avisar(f"Respaldo del mapa: {copia.name}")
        parar = lambda: run.stop.is_set() or not game_focused()
        camino = Camino(lambda: leer_posicion(cap.capture()), key_down, key_up, mapa, abortar=parar, avisar=avisar)
        from core.minado import cuerpo_pegado
        camino.hay_mobs = lambda: (lambda f: ver_vista(f).cuenta > 0 or cuerpo_pegado(f))(cap.capture())   # nombres apagados: por la forma
        carpeta = Path(BASE_DIR) / "mapas" / "sondeo" / time.strftime("%Y%m%d_%H%M%S")
        previos, choques_prev = [], []
        for pv in scfg.get("previos", []) or []:                    # corridas anteriores: [{"carpeta": "...", "filas": N}]
            previos += cargar_probados(str(Path(BASE_DIR) / "mapas" / "sondeo" / pv["carpeta"]), pv.get("filas"))
            choques_prev += cargar_choques(str(Path(BASE_DIR) / "mapas" / "sondeo" / pv["carpeta"]), pv.get("filas"))

        def captura(destino: str) -> None:
            cv2.imwrite(destino, cap.capture())

        try:
            for intento in range(1, 6):
                avisar(f"Calibrando el movimiento ({intento}/5)…")
                if camino.calibrar():
                    break
                camino._mantener({"s"}, 1.0)                  # puede estar de cara a una pared: atrás y un giro distinto cada vez
                camino._mantener({"d"}, 0.5 + 0.3 * intento)
                camino.soltar_todo()
                run.stop.wait(1)
                if run.stop.is_set():
                    return
            else:
                avisar("No pude calibrar tras 5 intentos: probá en un lugar despejado.")
                return
            if scfg.get("zonas"):
                import csv
                from core.verificar_zonas import VerificadorZonas
                hechas = []
                for pv in scfg.get("zonas_previas", []) or []:
                    rz = Path(BASE_DIR) / "mapas" / "sondeo" / pv / "zonas.csv"
                    if rz.exists():
                        with open(rz, newline="", encoding="utf-8") as fz:
                            hechas += [(r["zona"], float(r["sx"]), float(r["sy"])) for r in csv.DictReader(fz)]
                VerificadorZonas(camino, mapa, str(carpeta), avisar=avisar, abortar=parar, captura=captura, hechas=hechas, solo=scfg.get("zonas_solo")).correr()
                return
            s = Sondeo(camino, mapa, str(carpeta), avisar=avisar, abortar=parar, captura=captura,
                       hay_mobs=camino.hay_mobs, probados=previos, choques_previos=choques_prev, paso=int(scfg.get("paso", 12)), tiempo_punto=float(scfg.get("tiempo_punto", 25.0)))
            s.correr()
        finally:
            camino.soltar_todo()
            mapa.guardar(ruta)
            avisar(f"Mapa guardado: {mapa.resumen()}")

    def toggle(self, mode_id: str) -> None:
        """Prende el modo; si ya estaba prendido, lo apaga."""
        if not MODES[mode_id].listo:  # no se toca lo que esté andando
            log.info("%s todavía no está armado", MODES[mode_id].name)
            if self.vigia:
                self.vigia.avisar("modo", f"{MODES[mode_id].name} todavía no está armado.", cooldown=5)
            return
        if self.active == MODES[mode_id].name:
            self.frenar()
            return
        self.stop()
        run = self._run = Run(MODES[mode_id], mode_id)
        log.info("%s activado", run.mode.name)
        if run.mode.pesca:
            threads = [lambda: self._pesca_loop(run), lambda: self._hp_loop(run)]
        elif run.mode.radar:
            minar = str(load_config().get("minar_modo", "mapear"))   # «mapear» (por defecto), «explorar» o «radar»
            bucle = {"mapear": self._mapeo_loop, "explorar": self._explorar_loop, "sondeo": self._sondeo_loop}.get(minar, self._radar_loop)
            threads: List[Callable[[], None]] = [lambda: bucle(run), lambda: self._hp_loop(run)]
        else:
            threads = [lambda: self._attack_loop(run), lambda: self._start_actions(run),
                       lambda: self._hp_loop(run), lambda: self._veneno_loop(run)]
            threads += [lambda i=i, a=a: self._timer_loop(run, i, a) for i, a in run.mode.timers]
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

    def hacer_equipo(self, avisar, dormir, apartar):
        """El `Equipo` (arma/pico) con la config actual. Lo usan la defensa y las órdenes de control."""
        from auto_m2 import equipo as equipo_mod
        from auto_m2.mouse import clic_derecho, doble_clic
        cfg_eq = load_config().get("equipo", {})
        cfg_eq = cfg_eq if isinstance(cfg_eq, dict) else {}
        zona = cfg_eq.get("region")
        rev = self.vigia.reviver()
        return equipo_mod.Equipo(
            lambda: self.vigia.capture.capture(), rev.a_pantalla,
            {"clic_derecho": clic_derecho, "doble_clic": doble_clic}, self.tocar, apartar, dormir, avisar,
            equipo_mod.cargar_plantillas(), region=tuple(int(n) for n in zona) if zona else None,
            orden=cfg_eq.get("acciones"), umbral=float(cfg_eq.get("umbral", equipo_mod.UMBRAL)),
            tecla=str(cfg_eq.get("tecla_inventario", "i")))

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
            return {"modo": self.active, "foco": game_focused(), "teclas_apretadas": sorted(apretadas()), "vida": hp}

        def prender(a):
            if a not in MODES or not MODES[a].listo:
                raise ValueError(f"modo desconocido o sin armar: {a!r}")
            if self.active_id != a:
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

        def equipo(a):
            if a not in ("armar", "picar"):
                raise ValueError("equipo: 'armar' o 'picar'")
            rev = self.vigia.reviver()
            if not rev.traer_juego():
                return "no pude traer el juego al frente"
            e = self.hacer_equipo(avisar, time.sleep, reposo)
            if not e.listo():
                return "faltan las capturas del arma o del pico (tools.capturar_equipo)"
            return "ok" if (e.armar() if a == "armar" else e.picar()) else "no se pudo"

        def giro(a):
            if a not in ("e", "q", "a", "d"):
                raise ValueError("giro: e, q, a o d")
            if not self.vigia.reviver().traer_juego():
                return "no pude traer el juego al frente"
            key_down(a)
            try:
                time.sleep(0.35)
            finally:
                key_up(a)
            return f"giré con {a.upper()}"

        def ir(a):
            """Manda al radar (modo Minar prendido) a caminar a 'x,y' sin minar: para probar el movimiento sin vetas."""
            ctx = getattr(self, "_radar_ctx", None)
            if not ctx or self.active_id != "minar":
                return "prendé el modo Minar primero (orden prender minar)"
            from core.radar import Veta
            x, y = (int(float(n)) for n in str(a).split(","))
            ahora = time.time()
            v = Veta(id=-1, x=x, y=y, visto=ahora, primero=ahora, nombre="(destino de prueba)", exacta=True)
            v.solo_ir = True
            ctx["radar"].pendientes.append(v)
            return f"voy a ({x}, {y})"

        def camara(a):
            """Orden de prueba: `camara r|f|g|t [segundos]` mantiene esa tecla de cámara (R acerca, F aleja, G sube, T baja)."""
            partes = str(a or "").split()
            if not partes or partes[0] not in ("r", "f", "g", "t"):
                raise ValueError("camara: r (acerca), f (aleja), g (sube) o t (baja), y opcional los segundos (máx. 5)")
            seg = min(5.0, float(partes[1])) if len(partes) > 1 else 0.5
            if not self.vigia.reviver().traer_juego():
                return "no pude traer el juego al frente"
            key_down(partes[0])
            try:
                time.sleep(seg)
            finally:
                key_up(partes[0])
            return f"mantuve {partes[0].upper()} {seg:g} s"

        def inventario(_a):
            if not self.vigia.reviver().traer_juego():
                return "no pude traer el juego al frente"
            self.tocar("i")
            return "apreté i"

        def canal(a):
            """Cambia de canal (1 a 6): Esc, Salir, Elegir Servidor, OK, Jugar. Frena el modo activo antes."""
            n = int(a)
            if not self.vigia.reviver().traer_juego():
                return "no pude traer el juego al frente"
            if self.active:
                self.stop()
            threading.Thread(target=lambda: self.cambiar_canal(n, print), daemon=True).start()
            return f"cambiando al CH{n} (mirá el log)"

        def salir(_a):
            """Cierra el bot entero (suelta las teclas y frena antes). Sin esto, un bot abierto como administrador no se puede cerrar desde afuera."""
            def cerrar():
                time.sleep(0.5)                      # deja escribir la respuesta
                self.stop()
                soltar_todo()
                os._exit(0)
            threading.Thread(target=cerrar, daemon=True).start()
            return "cerrando"

        return {"salir": salir, "estado": estado, "prender": prender, "apagar": apagar, "panico": panico, "captura": captura,
                "equipo": equipo, "giro": giro, "inventario": inventario, "ir": ir, "canal": canal, "camara": camara}

    def cambiar_canal(self, n: int, avisar, cancelar=lambda: False, modo: str = "todo") -> bool:
        """Esc → Salir → CHn → OK → Jugar (core/canal.py). True si terminó en el mundo; aprende el dígito del canal."""
        import ctypes
        from auto_m2.mouse import mover
        from core.canal import Cambiador, aprender_canal
        rev = self.vigia.reviver()

        def clic(x, y):
            d = rev.a_pantalla(int(x), int(y))
            avisar(f"Cambio de canal: clic en ({x}, {y}) → pantalla {d}.")
            if not d:
                return
            traer_mi_ventana()
            for _ in range(25):                       # sin foco el clic caería en otra ventana: se espera (hasta 5 s)
                if game_focused() or cancelar():
                    break
                time.sleep(0.2)
            if not game_focused() or cancelar():
                avisar("Cambio de canal: el juego perdió el foco, no hago el clic.")
                return
            mover(*d)
            time.sleep(0.4)                           # los botones del menú piden que el mouse se pose antes
            u = ctypes.windll.user32
            for dx, dy in ((4, 2), (-3, -1), (-2, 1), (1, -2)):   # movimiento RELATIVO, como un mouse físico (suma 0,0)
                u.mouse_event(0x0001, dx, dy, 0, 0)
                time.sleep(0.08)
            time.sleep(0.3)
            u.mouse_event(0x0002, 0, 0, 0, 0)
            time.sleep(0.15)
            u.mouse_event(0x0004, 0, 0, 0, 0)

        cap = self.vigia.capture.capture
        self.vigia.cambiando_canal = True            # el vigía no debe frenar todo al ver «Elegir Servidor»
        try:
            def tecla(k):
                traer_mi_ventana()                    # el Esc va a la ventana de ESTA instancia, no a la que tenga el foco
                self.tocar(k)

            def dormir(s):
                """Las esperas del cambio de canal (cuenta regresiva, cargas: ~25 s) no tocan nada: el turno queda
                libre. Antes lo retenía y la líder no podía picar la Lágrima mientras la seguidora entraba (3060, 11/12:
                36 s entre clic y clic, y la veta se fue)."""
                if _TURNO is not None and _TURNO.activo and _TURNO.tengo and s >= 0.5:
                    with _TURNO.libre():
                        time.sleep(s)
                else:
                    time.sleep(s)

            cambiador = Cambiador(cap, clic, tecla, avisar, dormir, cancelar=cancelar,
                                  golpeado=(lambda: False) if modo == "estacionar" else self.golpes.bajo_ataque)
            self.cambio_por_golpes = False
            ok = (cambiador.estacionar() if modo == "estacionar" else
                  cambiador.entrar(n) if modo == "entrar" else cambiador.cambiar(n))
            self.cambio_por_golpes = bool(not ok and cambiador.por_golpes)
            if not ok and not cancelar():                 # sin captura no se sabe qué pantalla había: queda para revisar
                try:
                    from core.canal import pantalla as _p
                    f = cap()
                    puntajes = {k: round(float(_p(f, k)), 2) for k in ("mundo", "menu", "servidores", "personajes", "lleno")}
                    avisar(f"Cambio de canal fallido (CH{n}): {cambiador.motivo} Puntajes de pantalla: {puntajes}.")
                    if self._diario_actual is not None:
                        self._diario_actual.caso("canal_fallo", f, canal=n, razon=str(cambiador.motivo), **puntajes)
                except Exception:
                    log.exception("No pude guardar el caso del canal fallido")
        finally:
            if not (modo == "estacionar" and ok):         # estacionado en «Elegir Servidor» el vigía no debe creer que se cayó
                self.vigia.cambiando_canal = False
        if modo == "estacionar":
            return ok
        self.canal_real = None
        if ok:
            from core.canal import leer_canal
            real = leer_canal(cap())                      # se lee ANTES de aprender: si no, el recorte se aprendería con el número equivocado
            if real is not None and real != n:
                avisar(f"Pedí el CH{n} pero el cartel dice CH{real}: me quedo con lo que dice el cartel.")
                self.canal_real = real
            else:
                aprender_canal(cap(), n)
        return ok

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
    if not PERFIL or os.name != "nt":
        return
    import ctypes
    h = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\m2_instancia_{PERFIL}")
    if ctypes.windll.kernel32.GetLastError() == 183:                     # ERROR_ALREADY_EXISTS
        print(f"Ya hay una instancia del perfil «{PERFIL}» corriendo: no abro otra (cerrá la vieja).", flush=True)
        raise SystemExit(3)
    globals()["_MUTEX_PERFIL"] = h                                         # vive mientras viva el proceso


def main() -> None:
    _una_sola_instancia_por_perfil()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        handlers=[logging.StreamHandler(),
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
        dos_cuentas = os.getenv("M2_VENTANA_N", "").strip().isdigit()
        for key, mode_id in HOTKEYS.items():
            if dos_cuentas and mode_id != "minar":   # lo de dos cuentas es solo minería: pesca y autocaza los maneja el bot de una cuenta
                continue                             # (si no, con dual.py vivo, el 9 arrancaba dos pescas en la misma ventana)
            keyboard.add_hotkey(key, lambda m=mode_id: game_focused() and bot.toggle(m))   # solo con el juego en foco
        keyboard.add_hotkey(STOP_HOTKEY, lambda: game_focused() and bot.frenar())          # (Pause sigue global)
    cfg_guardia = cfg.get("guardia") if isinstance(cfg.get("guardia"), dict) else {}
    guardia = None
    if cfg_guardia.get("activo", True):
        panico = str(cfg_guardia.get("tecla_panico", PANICO_HOTKEY)).lower()
        keyboard.add_hotkey(panico, bot.panico)
        guardia = Guardia(activo=lambda: bot.active_id, es_radar=lambda i: MODES[i].radar or MODES[i].pesca, foco=foco_para_guardia,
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
        bot.stop()
        soltar_todo()
        keyboard.unhook_all_hotkeys()


if __name__ == "__main__":
    main()
