"""Marca la barra de vida una vez.  python -m tools.calibrar_vida [muestra.png]

Sin argumento usa la última foto de muestras/ (con F10 en el automatizador) o saca una captura
del juego en ese momento. Se abre la imagen: arrastrá un rectángulo SOLO sobre la parte roja de
la barra de vida (de punta a punta, con la barra llena) y apretá Enter. Se guarda en config.json.
"""
import glob
import os
import sys

import cv2

from core.config import BASE_DIR, load_config, update_config_keys
from core.vitals import read_bar


def cargar():
    if len(sys.argv) > 1:
        return cv2.imread(sys.argv[1])
    fotos = sorted(glob.glob(os.path.join(BASE_DIR, "muestras", "*.png")))
    if fotos:
        print("Usando", fotos[-1])
        return cv2.imread(fotos[-1])
    from core.screen_capture import ScreenCaptureService
    return ScreenCaptureService(load_config()).capture()


def main() -> None:
    frame = cargar()
    if frame is None:
        sys.exit("No pude cargar la imagen.")
    x, y, w, h = cv2.selectROI("Barra de vida: arrastrá y Enter", frame, showCrosshair=False)
    cv2.destroyAllWindows()
    if not w or not h:
        sys.exit("No marcaste nada.")
    fh, fw = frame.shape[:2]
    roi = [round(x / fw, 5), round(y / fh, 5), round(w / fw, 5), round(h / fh, 5)]
    lectura = read_bar(frame, roi)
    print(f"Lectura sobre esta imagen: {lectura if lectura is None else f'{lectura:.0%}'} (con la barra llena tiene que dar ~100 %)")
    if lectura is None:
        sys.exit("No vi rojo ahí: no guardo nada. Probá marcando más ajustado sobre lo rojo.")
    update_config_keys(hp_bar=roi)
    print("Guardado en config.json como hp_bar =", roi)


if __name__ == "__main__":
    main()
