"""Camina hasta una coordenada del mapa con WASD (primer paso del modo Minar).

  python -m tools.caminar 231 825            (Ctrl+C o F12 para frenar)
  python -m tools.caminar --calibrar         (solo calibra: avanza con W, gira un poco con D y avanza de nuevo)

Antes: juego al frente a 800×600, cámara fija en el ángulo en que vas a minar, el
personaje parado en un lugar despejado. El mouse se pone solo sobre la flecha del
minimapa (así el juego muestra tu posición). Respeta las zonas prohibidas de
`mapas/<mapa>.json` y va anotando por dónde pasó.
Corré esto como administrador si el juego corre como administrador (si no, las teclas no llegan).
No sabe subir ni bajar escaleras (eso lo hace el bot en el modo Minar): no lo arranques sobre una escalera ni le
pidas cruzar una (escalera_* en mapas/templo_hwang.json).
"""
import argparse
import time
from pathlib import Path

import keyboard

from auto_m2.mouse import mover
from core import windows
from core.camino import Camino
from core.config import load_config
from core.mapa import Mapa
from core.posicion import leer_posicion
from core.radar import CURSOR_CASA
from core.screen_capture import ScreenCaptureService

RAIZ = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("x", nargs="?", type=float)
    ap.add_argument("y", nargs="?", type=float)
    ap.add_argument("--mapa", default="templo_hwang")
    ap.add_argument("--calibrar", action="store_true")
    ap.add_argument("--tiempo", type=float, default=90.0, help="segundos máximos")
    a = ap.parse_args()
    if not a.calibrar and (a.x is None or a.y is None):
        ap.error("pasá x e y, o --calibrar")

    cfg = load_config()
    cap = ScreenCaptureService(cfg)
    ventana = str(cfg.get("game_window", ""))
    ruta = RAIZ / "mapas" / f"{a.mapa}.json"
    mapa = Mapa.cargar(ruta, a.mapa)
    print(f"Mapa «{a.mapa}»: {mapa.resumen()}")

    hwnd = windows.find_window(ventana)
    rect = windows.client_rect(hwnd) if hwnd else None
    if not rect:
        raise SystemExit("No encuentro la ventana del juego.")
    if not windows.title_matches(windows.foreground_title(), ventana):
        raise SystemExit("Poné el juego al frente y volvé a correrlo.")
    mover(rect["left"] + CURSOR_CASA[0], rect["top"] + CURSOR_CASA[1])
    time.sleep(0.6)

    c = Camino(lambda: leer_posicion(cap.capture()), keyboard.press, keyboard.release, mapa,
               abortar=lambda: keyboard.is_pressed("f12"))
    from core.minado import cuerpo_pegado
    from core.vista import detectar as ver_mobs
    # Como el bot: un mob o jugador pegado traba aunque no se vea su nombre (nombres apagados): se ve por la forma.
    c.hay_mobs = lambda: (lambda f: ver_mobs(f).cuenta > 0 or cuerpo_pegado(f))(cap.capture())
    try:
        print("Calibrando (el personaje va a avanzar, girar un poco y avanzar de nuevo)...")
        if not c.calibrar():
            raise SystemExit("No pude calibrar.")
        if a.calibrar:
            return
        print(f"Voy a ({a.x:.0f}, {a.y:.0f}). F12 para frenar.")
        resultado = c.ir_a((a.x, a.y), tiempo_max=a.tiempo)
        print(f"Resultado: {resultado}")
    finally:
        c.soltar_todo()
        mapa.guardar(ruta)
        print(f"Mapa guardado: {mapa.resumen()}")


if __name__ == "__main__":
    main()
