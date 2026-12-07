"""Radar de vetas con registro. No mueve el personaje; solo mira el minimapa.

Antes: juego al frente a 800×600 y el mouse quieto sobre la flecha del minimapa
(la posición se lee de ahí). Cuando aparece una veta nueva, el mouse pasa un
instante por encima del punto para que el juego muestre su nombre, se guarda el
recorte en `vetas/carteles/` y el mouse vuelve a la flecha. Si no querés que se
mueva, usá --sin-hover.

  python -m tools.radar_vetas --canal 6 [--sin-hover]     (F12 para salir)
"""
import argparse
import random
import time
from pathlib import Path

import keyboard

from auto_m2.mouse import mover
from core import windows
from core.config import load_config
from core.posicion import leer_posicion
from core.radar import CENTRO, CROP_CARTEL, Radar, Registro
from core.screen_capture import ScreenCaptureService

RAIZ = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--canal", default="")
    ap.add_argument("--sin-hover", action="store_true")
    ap.add_argument("--cada", type=float, default=1.5, help="segundos entre escaneos")
    a = ap.parse_args()
    cfg = load_config()
    cap = ScreenCaptureService(cfg)

    def a_pantalla(px, py):
        hwnd = windows.find_window(str(cfg.get("game_window", "")))
        r = windows.client_rect(hwnd) if hwnd else None
        return (r["left"] + int(px), r["top"] + int(py)) if r else None

    def hover(punto):
        destino, casa = a_pantalla(*punto), a_pantalla(*CENTRO)
        if not destino or not casa:
            return None
        mover(*destino)
        time.sleep(random.uniform(0.45, 0.7))   # el cartel tarda un poco en salir
        x, y, w, h = CROP_CARTEL
        img = cap.capture()[y:y + h, x:x + w].copy()
        mover(*casa)
        return img

    reg = Registro(RAIZ / "vetas" / "vetas.csv", a.canal)
    radar = Radar(cap.capture, reg, leer_posicion, None if a.sin_hover else hover, RAIZ / "vetas" / "carteles")
    print(f"Radar activo (canal {a.canal or '?'}). F12 para salir. Registro: {reg.ruta}")
    sin_pos = 0
    while not keyboard.is_pressed("f12"):
        r = radar.ciclo()
        if r["jugador"] is None:
            sin_pos += 1
            if sin_pos == 10:
                print("No leo tu posición: ¿el mouse está sobre la flecha del minimapa y el juego al frente?")
        else:
            sin_pos = 0
        time.sleep(a.cada)


if __name__ == "__main__":
    main()
