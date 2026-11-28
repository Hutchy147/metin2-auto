"""Automatizador de teclas con HUD.  python -m auto_m2.automatizador

Tres modos de farmeo, cada uno definido como datos (ver MODES):
  7  Montado. Mantiene Espacio + Z, y cada tanto se baja del
         caballo (Ctrl+G), usa las habilidades 1 y 2 y se vuelve a subir.
         Además, 3 cada 4 s y 4 cada 15 s.
  9  Solo Z, más rápido.
  8  A pie. Z, habilidades 1 y 2 cada tanto, F4 cada 10 s y F3
         cada 3 min.
  0  Frena el modo activo. Cerrar la ventana cierra el programa.

Cada vez que se activa un modo se crea una «corrida» con su propio Event de
stop, así que apagar y prender rápido nunca deja timers viejos vivos.
Las teclas solo se mandan mientras la ventana del juego tiene el foco.
"""
import logging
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
from core.config import BASE_DIR, load_config, update_config_keys

log = logging.getLogger("automatizador")

# Parte del título de la ventana del juego (config.json o M2_VENTANA del .env).
# Vacío = mandar teclas siempre, a cualquier ventana.
GAME_WINDOW = str(load_config().get("game_window", "")).lower()

# Acciones: ("tecla", "f4") aprieta una tecla; ("montura", ["1", "2"]) se baja
# del caballo con Ctrl+G, aprieta las teclas y se vuelve a subir.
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


MODES = {
    "m1": Mode(
        "Montado", "7", "Espacio + Z sin parar · baja del caballo para 1 y 2 · 3 cada 4 s · 4 cada 15 s",
        zps=(2, 3, 4), jitter=(0.7, 1.3), hold_space=True,
        on_start=[("montura", ["1", "2"])],
        timers=[(60, ("montura", ["1"])), (111, ("montura", ["2"])), (4, ("tecla", "3")), (15, ("tecla", "4"))],
    ),
    "m2": Mode("Solo Z", "9", "Z rápido, nada más", zps=(3, 4, 5, 6), jitter=(0.7, 1.2)),
    "m3": Mode(
        "A pie", "8", "Z sin parar · 1 y 2 cada tanto · F4 cada 10 s · F3 cada 3 min",
        zps=(2, 3, 4), jitter=(0.7, 1.3),
        on_start=[("tecla", "1"), ("espera", 2), ("tecla", "2")],
        timers=[(60, ("tecla", "1")), (111, ("tecla", "2")), (10, ("tecla", "f4")), (180, ("tecla", "f3"))],
    ),
}

HOTKEYS = {mode.hotkey: mode_id for mode_id, mode in MODES.items()}
STOP_HOTKEY = "0"
# Guarda una muestra de la pantalla del juego (ver core/samples.py).
SAMPLE_HOTKEY = str(load_config().get("sample_hotkey", "f10")).lower()


def game_focused() -> bool:
    if not GAME_WINDOW:
        return True
    return windows.title_matches(windows.foreground_title(), GAME_WINDOW)


class Run:
    """Una activación de un modo. Muere entera cuando se setea `stop`."""

    def __init__(self, mode: Mode) -> None:
        self.mode = mode
        self.stop = threading.Event()
        self.attacks = threading.Event()  # se limpia mientras dura una secuencia de montura
        self.attacks.set()


class Bot:
    def __init__(self, send_keys: bool = True) -> None:
        self._lock = threading.Lock()  # una secuencia de teclas por vez
        self._run: Optional[Run] = None
        self._send_keys = send_keys

    # -- teclas -------------------------------------------------------------

    def _tap(self, key: str, hold: float = 0.05) -> None:
        if self._send_keys:
            keyboard.press(key)
            time.sleep(hold)
            keyboard.release(key)

    def _release(self, key: str) -> None:
        if self._send_keys:
            keyboard.release(key)

    def _do(self, run: Run, action: Action) -> None:
        kind, arg = action
        if kind == "espera":
            run.stop.wait(float(arg))
            return
        while not game_focused():  # no mandar teclas a otra ventana
            if run.stop.wait(0.5):
                return
        with self._lock:
            if run.stop.is_set():
                return
            if kind == "tecla":
                self._tap(str(arg), 0.08)
            elif kind == "montura":
                run.attacks.clear()
                self._release("space")
                try:
                    for key in ["ctrl+g", *arg, "ctrl+g"]:
                        if run.stop.is_set():
                            return
                        if key == "ctrl+g":
                            if self._send_keys:
                                keyboard.send("ctrl+g")
                        else:
                            self._tap(key)
                        if run.stop.wait(2):
                            return
                finally:
                    run.attacks.set()

    # -- loops de una corrida -----------------------------------------------

    def _attack_loop(self, run: Run) -> None:
        mode, space_down = run.mode, False
        try:
            while not run.stop.is_set():
                if run.attacks.is_set() and game_focused():
                    if mode.hold_space and not space_down:
                        if self._send_keys:
                            keyboard.press("space")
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
            self._do(run, action)

    def _start_actions(self, run: Run) -> None:
        for action in run.mode.on_start:
            if run.stop.is_set():
                return
            self._do(run, action)

    # -- API pública --------------------------------------------------------

    @property
    def active(self) -> Optional[str]:
        return self._run.mode.name if self._run and not self._run.stop.is_set() else None

    def toggle(self, mode_id: str) -> None:
        """Prende el modo; si ya estaba prendido, lo apaga."""
        was_active = self.active == MODES[mode_id].name
        self.stop()
        if was_active:
            return
        run = self._run = Run(MODES[mode_id])
        log.info("%s activado", run.mode.name)
        threads: List[Callable[[], None]] = [lambda: self._attack_loop(run), lambda: self._start_actions(run)]
        threads += [lambda i=i, a=a: self._timer_loop(run, i, a) for i, a in run.mode.timers]
        for target in threads:
            threading.Thread(target=target, daemon=True).start()

    def stop(self) -> None:
        run = self._run
        if run and not run.stop.is_set():
            run.stop.set()
            log.info("%s desactivado", run.mode.name)
        self._run = None
        self._release("space")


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
    make_row(STOP_HOTKEY, "Frenar", "", bot.stop, "#6b2f2f")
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
        elif active:
            status.configure(text=f"▶ {active} · andando", fg=GREEN)
        elif GAME_WINDOW and not windows.find_window(GAME_WINDOW):
            status.configure(text=f"● Detenido · no veo la ventana «{GAME_WINDOW}»", fg=RED)
        else:
            status.configure(text="● Detenido · elegí un modo", fg=MUTED)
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


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(os.path.join(BASE_DIR, "automatizador.log"), encoding="utf-8")])
    windows.enable_dpi_awareness()
    log.info("Arranco %s administrador.", "como" if windows.is_elevated() else "sin ser")
    bot = Bot()
    for key, mode_id in HOTKEYS.items():
        keyboard.add_hotkey(key, bot.toggle, args=(mode_id,))
    keyboard.add_hotkey(STOP_HOTKEY, bot.stop)
    sample_requested = threading.Event()
    keyboard.add_hotkey(SAMPLE_HOTKEY, sample_requested.set)
    teclas = " · ".join(f"{m.hotkey} → {m.name}" for m in sorted(MODES.values(), key=lambda m: m.hotkey))
    log.info("Listo. %s · %s → frenar · %s → muestra. Ventana del juego: %r",
             teclas, STOP_HOTKEY, SAMPLE_HOTKEY.upper(), GAME_WINDOW or "(cualquiera)")
    try:
        create_hud(bot, sample_requested).mainloop()
    finally:
        bot.stop()
        keyboard.unhook_all_hotkeys()


if __name__ == "__main__":
    main()
