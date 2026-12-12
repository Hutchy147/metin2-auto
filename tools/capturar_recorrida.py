"""Guarda cuadros PNG (sin pérdida) de un cliente durante la recorrida, para armar el set del detector.

    python -m tools.capturar_recorrida --ventana 0 --cada 0.2 --minutos 10 --salida datasets/recorrida_png/a

Solo mira la pantalla: no toca el mouse ni el teclado. Mientras corre, los nombres se prenden y se apagan a mano cada
pocos segundos; después `python tools/dataset_desde_video.py datasets/recorrida_png/a` empareja cada cuadro con
nombres con el cuadro limpio más cercano. En PNG y no del video de OBS: la compresión borra los carteles (con JPEG 85
no se lee ninguno; en PNG, todos).
"""
import argparse
import time
from pathlib import Path

import cv2
import mss
import numpy as np

from core import windows

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ventana", type=int, default=0, help="0 = cliente de la izquierda (A), 1 = derecha (B)")
    ap.add_argument("--cada", type=float, default=0.2)
    ap.add_argument("--minutos", type=float, default=10)
    ap.add_argument("--salida", default="datasets/recorrida_png/a")
    a = ap.parse_args()
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    hwnd = windows.find_window("METIN2", a.ventana)
    if not hwnd:
        raise SystemExit("No encuentro la ventana METIN2 pedida.")
    fin, n, t0 = time.monotonic() + a.minutos * 60, 0, time.monotonic()
    with mss.mss() as sct:
        while time.monotonic() < fin:
            proximo = time.monotonic() + a.cada
            r = windows.client_rect(hwnd)
            if r:
                img = np.asarray(sct.grab(r))[:, :, :3]
                cv2.imwrite(str(salida / f"{int((time.monotonic() - t0) * 1000):08d}.png"), img)
                n += 1
            time.sleep(max(0.0, proximo - time.monotonic()))
    print(f"{n} cuadros en {salida}")
