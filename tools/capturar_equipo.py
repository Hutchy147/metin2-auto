"""Captura el arma y el pico para que el bot los reconozca en el inventario.

    python -m tools.capturar_equipo inventario   (1.º: zona de la ventana del inventario)
    python -m tools.capturar_equipo arma         (2.º: el ícono del arma, con el pico puesto)
    python -m tools.capturar_equipo pico         (3.º: el ícono del pico, con el arma puesta)

Con el juego a la vista y el inventario abierto (tecla «i»), corré el comando: tenés 4 segundos para
volver al juego, saca una captura y se abre la imagen. Arrastrá un rectángulo y apretá Enter.
  - inventario: la ventana entera del inventario (sirve para no confundir el ícono con la barra de atajos).
  - arma / pico: SOLO el cuadradito del ícono, ajustado. Se guarda en core_templates/equipo/<nombre>.png.
Como el ícono del que está puesto no se ve en el inventario, hace falta equipar a mano el otro entre la 2.ª y la 3.ª.
Pasale una imagen como segundo argumento (por ejemplo de muestras/) para no sacar captura.
"""
import os
import sys
import time

import cv2

from auto_m2.equipo import CARPETA, NOMBRES, UMBRAL
from core.config import load_config, update_config_keys


def capturar(archivo=None):
    if archivo:
        return cv2.imread(archivo)
    print("Volvé al juego con el inventario abierto: capturo en 4 segundos…")
    time.sleep(4)
    from core.screen_capture import ScreenCaptureService
    return ScreenCaptureService(load_config()).capture()


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in (*NOMBRES, "inventario"):
        sys.exit(__doc__)
    que = sys.argv[1]
    frame = capturar(sys.argv[2] if len(sys.argv) > 2 else None)
    if frame is None:
        sys.exit("No pude sacar la captura.")
    titulo = "Ventana del inventario" if que == "inventario" else f"Ícono del {que}"
    x, y, w, h = cv2.selectROI(f"{titulo}: arrastrá y Enter", frame, showCrosshair=False)
    cv2.destroyAllWindows()
    if not w or not h:
        sys.exit("No marcaste nada.")
    if que == "inventario":
        cfg = dict(load_config().get("equipo") or {})
        cfg["region"] = [int(x), int(y), int(w), int(h)]
        update_config_keys(equipo=cfg)
        print("Guardado en config.json: equipo.region =", cfg["region"])
        return
    os.makedirs(CARPETA, exist_ok=True)
    destino = os.path.join(CARPETA, f"{que}.png")
    recorte = frame[y:y + h, x:x + w]
    cv2.imwrite(destino, recorte)
    # Se prueba sobre la misma captura: tiene que encontrarse a sí mismo.
    r = cv2.matchTemplate(frame, recorte, cv2.TM_CCOEFF_NORMED)
    _, mejor, _, _ = cv2.minMaxLoc(r)
    print(f"Guardado {destino} ({w}×{h} px). Puntaje sobre esta captura: {mejor:.2f} (el bot pide ≥ {UMBRAL}).")
    if w < 16 or h < 16:
        print("⚠️ Es muy chico: probá marcar el ícono entero.")


if __name__ == "__main__":
    main()
