"""Arma un set de entrenamiento (formato YOLO) para un detector de mobs y jugadores, desde capturas con los nombres
prendidos: el cartel dice dónde está cada uno y qué es; la imagen se guarda con los carteles borrados, como se ve
en vivo con los nombres apagados.

    python tools/dataset_detector.py scratchpad_capturas/*.png --salida datasets/hwang

Clases: 0 mob, 1 jugador, 2 propio (el personaje del centro, para que no lo cuente como ajeno).
"""
import argparse
import random
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import vista  # noqa: E402
from core.minado import mascara_cuerpos  # noqa: E402
from tools.sembrar_muestrario import _en_hud, _sin_carteles  # noqa: E402

CLASES = ["mob", "jugador", "propio"]
PROPIO_CAJA = (vista.YO[0] - 22, vista.YO[1] - 40, vista.YO[0] + 22, vista.YO[1] + 15)


def _caja(mascara: np.ndarray, e: vista.Etiqueta) -> Optional[Tuple[int, int, int, int]]:
    """Caja (x0, y0, x1, y1) de la mancha oscura que hay debajo del cartel."""
    cx = int(e.x + e.w / 2)
    x0, x1 = max(0, cx - 40), min(mascara.shape[1], cx + 40)
    y0, y1 = e.y + e.h, min(mascara.shape[0], e.y + e.h + 75)
    sub = mascara[y0:y1, x0:x1]
    if sub.sum() < 150:
        return None
    n, et, st, _ = cv2.connectedComponentsWithStats(sub)
    i = 1 + int(np.argmax(st[1:, 4]))                     # la mancha más grande: el cuerpo
    x, y, w, h = (int(v) for v in st[i][:4])
    if w < 12 or h < 15:
        return None
    return x0 + x, y0 + y, x0 + x + w, y0 + y + h


def etiquetas(frame: np.ndarray) -> List[Tuple[int, Tuple[int, int, int, int]]]:
    v = vista.detectar(frame)
    masc = mascara_cuerpos(frame)
    out = []
    for clase, grupo in ((0, v.mobs), (1, v.desconocidos)):
        for e in grupo:
            c = _caja(masc, e)
            if c is None or _en_hud((c[0] + c[2]) / 2, (c[1] + c[3]) / 2):
                continue
            if abs((c[0] + c[2]) / 2 - vista.YO[0]) < 30 and abs((c[1] + c[3]) / 2 - vista.YO[1]) < 45:
                continue                                    # es el propio: va con su propia clase
            out.append((clase, c))
    out.append((2, PROPIO_CAJA))
    return out


def armar(rutas: List[Path], salida: Path, val: float = 0.2, semilla: int = 0) -> dict:
    random.Random(semilla).shuffle(rutas)
    corte = int(len(rutas) * (1 - val))
    cuenta = {"train": 0, "val": 0, "cajas": [0, 0, 0]}
    for i, r in enumerate(rutas):
        parte = "train" if i < corte else "val"
        f = cv2.imread(str(r))
        if f is None:
            continue
        cajas = etiquetas(f)
        limpio = _sin_carteles(f, vista.detectar(f))
        limpio[530:] = 0                                    # sin la barra de abajo (chat y habilidades)
        (salida / "images" / parte).mkdir(parents=True, exist_ok=True)
        (salida / "labels" / parte).mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(salida / "images" / parte / f"{r.stem}.png"), limpio)
        alto, ancho = f.shape[:2]
        filas = []
        for clase, (x0, y0, x1, y1) in cajas:
            filas.append(f"{clase} {(x0 + x1) / 2 / ancho:.5f} {(y0 + y1) / 2 / alto:.5f} "
                         f"{(x1 - x0) / ancho:.5f} {(y1 - y0) / alto:.5f}")
            cuenta["cajas"][clase] += 1
        (salida / "labels" / parte / f"{r.stem}.txt").write_text("\n".join(filas) + "\n", encoding="utf-8")
        cuenta[parte] += 1
    (salida / "datos.yaml").write_text(
        f"path: {salida.resolve().as_posix()}\ntrain: images/train\nval: images/val\n"
        f"names:\n" + "".join(f"  {i}: {n}\n" for i, n in enumerate(CLASES)), encoding="utf-8")
    return cuenta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("capturas", nargs="+")
    ap.add_argument("--salida", default="datasets/hwang")
    a = ap.parse_args()
    print(armar(sorted(Path(c) for c in a.capturas), Path(a.salida)))
