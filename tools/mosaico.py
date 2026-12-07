"""Arma el mosaico del terreno desde videos del juego (el minimapa siempre al mismo zoom).

Uso: python -m tools.mosaico <salida.png> <video.mp4> [video2.mp4 ...] [--cada N]

OJO: los videos tienen que estar grabados con el minimapa en el zoom de hoy (1 px = 2 unidades) y con el
mouse sobre la flecha, para que se lea la posición. Los del 05/12 a las 11:25 estaban en otro zoom (4 u/px) y
estropean el mosaico.
"""
import sys
from pathlib import Path
from typing import Iterable

import cv2

from core.mosaico import Mosaico


def frames_de(videos: Iterable, cada: int):
    for ruta in videos:
        v = cv2.VideoCapture(str(ruta))
        i = 0
        while True:
            ok, f = v.read()
            if not ok:
                break
            if i % cada == 0:
                yield f
            i += 1
        v.release()


def main(argv) -> None:
    cada = 4
    if "--cada" in argv:
        k = argv.index("--cada")
        cada = int(argv[k + 1])
        del argv[k:k + 2]
    salida, videos = Path(argv[0]), argv[1:]
    m = Mosaico()
    for f in frames_de(videos, cada):
        m.agregar_frame(f)
    if not m.cuadros:
        raise SystemExit("No pude leer ninguna posición en los videos.")
    m.guardar(salida)
    print(f"{m.cuadros} cuadros -> {salida}  (px = x - {m.x0}, y - {m.y0}; 1 px = 1 unidad)")


if __name__ == "__main__":
    main(sys.argv[1:])
