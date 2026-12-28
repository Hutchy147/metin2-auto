"""Visor de lo que ve la IA, con recuadros (estilo overlay): personajes y mobs del detector YOLO, las rocas del detector de rocas si ya
se entrenó, y lo que se mueve (cómo el minero sabe que un lugar está ocupado). Solo mira: no toca el juego ni el mouse.

    .venv-ia\\Scripts\\python.exe -m tools.ver_ia [--monitor -1920,40] [--grabar archivo.mp4] [--cada 0.25]

La ventana se abre en el otro monitor y le devuelve el foco al juego (sin foco el bot se frena). Q o Esc la cierra.
"""
import argparse
import sys
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from core import windows                                    # noqa: E402
from core.config import load_config                         # noqa: E402
from core.screen_capture import ScreenCaptureService         # noqa: E402

COLORES = {"mob": (40, 40, 230), "jugador": (230, 160, 40), "propio": (80, 220, 80), "roca": (0, 215, 255)}
PERSONAJES = RAIZ / "datasets" / "corridas" / "hwang" / "weights" / "best.pt"
ROCAS = RAIZ / "datasets" / "corridas" / "rocas" / "weights" / "best.pt"


def _modelo(ruta: Path):
    if not ruta.exists():
        return None
    from ultralytics import YOLO
    return YOLO(str(ruta))


def _cajas(modelo, frame, conf):
    if modelo is None:
        return []
    r = modelo.predict(frame, imgsz=800, conf=conf, verbose=False)[0]
    return [(modelo.names[int(c)], float(p), [int(v) for v in b]) for b, c, p in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist())]


def _movimiento(cuadros):
    if len(cuadros) < 4:
        return None
    g = [cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (3, 3), 0) for f in cuadros]
    veces = sum((cv2.absdiff(a, b) > 18).astype(np.uint8) for a, b in zip(g, g[1:]))
    m = (veces >= 2).astype(np.uint8)
    return None if m[60:480, 130:620].mean() > 0.30 else m


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--monitor", default="-1900,40", help="x,y de la ventana (el otro monitor)")
    a.add_argument("--grabar", default="")
    a.add_argument("--cada", type=float, default=0.25)
    a.add_argument("--conf", type=float, default=0.35)
    args = a.parse_args(argv)
    cap = ScreenCaptureService(load_config())
    pers, rocas = _modelo(PERSONAJES), _modelo(ROCAS)
    print(f"personajes: {'sí' if pers else 'no'} · rocas: {'sí' if rocas else 'todavía no (faltan muestras)'}")
    juego = windows.find_window(str(load_config().get("game_window", "metin2")))
    nombre = "IA - lo que ve el bot"
    cv2.namedWindow(nombre, cv2.WINDOW_AUTOSIZE)
    x, y = (int(v) for v in args.monitor.split(","))
    cv2.moveWindow(nombre, x, y)
    primero, grab, ultimos = True, None, deque(maxlen=6)
    try:
        while True:
            t0 = time.time()
            f = cap.capture()
            ultimos.append(f)
            vista = f.copy()
            mov = _movimiento(list(ultimos))
            if mov is not None:                            # lo que se mueve, en violeta tenue
                capa = np.zeros_like(vista)
                capa[mov > 0] = (200, 60, 200)
                vista = cv2.addWeighted(vista, 1.0, capa, 0.45, 0)
            for clase, p, (x0, y0, x1, y1) in _cajas(pers, f, args.conf) + [("roca", p, b) for _c, p, b in _cajas(rocas, f, args.conf)]:
                c = COLORES.get(clase, (255, 255, 255))
                cv2.rectangle(vista, (x0, y0), (x1, y1), c, 2)
                cv2.putText(vista, f"{clase} {p:.2f}", (x0, max(12, y0 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, c, 1, cv2.LINE_AA)
            cv2.putText(vista, time.strftime("%H:%M:%S"), (8, 590), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.imshow(nombre, vista)
            if args.grabar:
                if grab is None:
                    grab = cv2.VideoWriter(args.grabar, cv2.VideoWriter_fourcc(*"mp4v"), max(1, round(1 / args.cada)), (vista.shape[1], vista.shape[0]))
                grab.write(vista)
            k = cv2.waitKey(1) & 0xFF
            if primero:                                    # la ventana nueva se queda con el foco: se lo devuelve al juego
                primero = False
                if juego:
                    windows.bring_to_front(juego)
            if k in (ord("q"), 27) or cv2.getWindowProperty(nombre, cv2.WND_PROP_VISIBLE) < 1:
                break
            time.sleep(max(0.0, args.cada - (time.time() - t0)))
    finally:
        if grab is not None:
            grab.release()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
