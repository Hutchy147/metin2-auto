"""Automatizador de teclas con HUD.  python -m auto_m2.automatizador

Tres modos de farmeo, cada uno definido como datos (ver MODES):
  7 / M  Modo 1: montado. Mantiene Espacio + Z, y cada tanto se baja del
         caballo (Ctrl+G), usa las habilidades 1 y 2 y se vuelve a subir.
         Además, 3 cada 4 s y 4 cada 15 s.
  9 / Z  Modo 2: solo Z, más rápido.
  8 / A  Modo 3: a pie. Z, habilidades 1 y 2 cada tanto, F4 cada 10 s y F3
         cada 3 min.
  0 / S  Frena el modo activo. Cerrar la ventana cierra el programa.

Cada vez que se activa un modo se crea una «corrida» con su propio Event de
stop, así que apagar y prender rápido nunca deja timers viejos vivos.
Las teclas solo se mandan mientras la ventana del juego tiene el foco.
"""
import ctypes
import logging
import os
import random
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

import keyboard
from dotenv import load_dotenv

from core.config import ENV_PATH

log = logging.getLogger("automatizador")
load_dotenv(ENV_PATH)

# Subcadena del título de la ventana del juego. Vacío = mandar teclas siempre.
GAME_WINDOW = os.getenv("M2_VENTANA", "metin2").lower()

# Acciones: ("tecla", "f4") aprieta una tecla; ("montura", ["1", "2"]) se baja
# del caballo con Ctrl+G, aprieta las teclas y se vuelve a subir.
Action = Tuple[str, object]


@dataclass(frozen=True)
class Mode:
    name: str
    zps: Sequence[int]                    # golpes de Z por segundo (se elige al azar)
    jitter: Tuple[float, float]           # variación del intervalo entre golpes
    hold_space: bool = False
    on_start: List[Action] = field(default_factory=list)
    timers: List[Tuple[float, Action]] = field(default_factory=list)


MODES = {
    "m1": Mode(
        "Modo 1 · montado", zps=(2, 3, 4), jitter=(0.7, 1.3), hold_space=True,
        on_start=[("montura", ["1", "2"])],
        timers=[(60, ("montura", ["1"])), (111, ("montura", ["2"])), (4, ("tecla", "3")), (15, ("tecla", "4"))],
    ),
    "m2": Mode("Modo 2 · solo Z", zps=(3, 4, 5, 6), jitter=(0.7, 1.2)),
    "m3": Mode(
        "Modo 3 · a pie", zps=(2, 3, 4), jitter=(0.7, 1.3),
        on_start=[("tecla", "1"), ("espera", 2), ("tecla", "2")],
        timers=[(60, ("tecla", "1")), (111, ("tecla", "2")), (10, ("tecla", "f4")), (180, ("tecla", "f3"))],
    ),
}

HOTKEYS = {"7": "m1", "9": "m2", "8": "m3"}
STOP_HOTKEY = "0"


def game_focused() -> bool:
    if not GAME_WINDOW:
        return True
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return GAME_WINDOW in buf.value.lower()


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

def create_hud(bot: Bot) -> tk.Tk:
    root = tk.Tk()
    root.title("Auto M2")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    root.geometry("+20+20")
    root.configure(bg="#1e1f24")

    style = {"width": 3, "font": ("Segoe UI", 12, "bold"), "relief": "flat", "bd": 0,
             "bg": "#2c2e36", "fg": "#e8e8ea", "activebackground": "#3a3d48", "activeforeground": "#ffffff"}
    bar = tk.Frame(root, bg="#1e1f24")
    bar.pack(padx=6, pady=(6, 2))
    buttons = {}
    for col, (label, mode_id) in enumerate((("M", "m1"), ("Z", "m2"), ("A", "m3"))):
        buttons[mode_id] = tk.Button(bar, text=label, command=lambda m=mode_id: bot.toggle(m), **style)
        buttons[mode_id].grid(row=0, column=col, padx=3)
    tk.Button(bar, text="S", command=bot.stop, **{**style, "bg": "#5a2a2a"}).grid(row=0, column=3, padx=(8, 0))

    status = tk.Label(root, font=("Segoe UI", 9), bg="#1e1f24", fg="#9a9ca5")
    status.pack(padx=6, pady=(0, 6), fill="x")

    def refresh() -> None:
        # Los hotkeys corren en otro hilo; la UI se actualiza solo desde acá.
        active = bot.active
        for mode_id, btn in buttons.items():
            btn.configure(bg="#2f6f4f" if active == MODES[mode_id].name else "#2c2e36")
        if active and not game_focused():
            status.configure(text=f"{active} · esperando la ventana del juego", fg="#d9a441")
        else:
            status.configure(text=active or "Detenido · 7/9/8 modos, 0 frena", fg="#7fd1a3" if active else "#9a9ca5")
        root.after(250, refresh)

    def on_close() -> None:
        bot.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh()
    return root


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    bot = Bot()
    for key, mode_id in HOTKEYS.items():
        keyboard.add_hotkey(key, bot.toggle, args=(mode_id,))
    keyboard.add_hotkey(STOP_HOTKEY, bot.stop)
    log.info("Listo. 7 → Modo 1 · 9 → Modo 2 · 8 → Modo 3 · 0 → frenar. Ventana del juego: %r", GAME_WINDOW or "(cualquiera)")
    try:
        create_hud(bot).mainloop()
    finally:
        bot.stop()
        keyboard.unhook_all_hotkeys()


if __name__ == "__main__":
    main()
