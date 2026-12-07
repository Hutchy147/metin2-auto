"""Registra el terreno mientras caminás y lo dibuja en vivo. Solo lee la pantalla.

Antes: juego al frente a 800×600 y el mouse quieto sobre la flecha del minimapa
(así el juego muestra `Nombre(x, y)` con tu posición).

Teclas (globales):
  F7   empieza / termina de grabar el CONTORNO (el borde exterior): caminá todo el borde
       y volvé al punto de partida; al terminar, el polígono se cierra solo
  F9   marca un vértice de zona prohibida en tu posición actual
  F10  cierra la zona prohibida (mínimo 3 vértices) y le pone nombre zona_N
  F11  cancela la zona en curso
  F12  guarda y sale
Uso:  python -m tools.registrar_mapa templo_hwang

Ventana «Mapa»: verde = pisable, rojo = bloqueado, rojo con borde = zona prohibida,
celeste = contorno, gris = interior que todavía falta recorrer, blanco = vos.
"""
import math
import sys
import time
from pathlib import Path

import cv2
import keyboard
import numpy as np

from core.config import load_config
from core.mapa import Mapa
from core.mapa_vista import dibujar
from core.posicion import leer_posicion
from core.screen_capture import ScreenCaptureService

RAIZ = Path(__file__).resolve().parent.parent
MIN_ENTRE_PUNTOS = 3  # unidades entre dos puntos del contorno


def main(nombre: str) -> None:
    ruta = RAIZ / "mapas" / f"{nombre}.json"
    mapa = Mapa.cargar(ruta, nombre)
    cap = ScreenCaptureService(load_config())
    estado = {"pos": None, "grabando": False, "aviso": "", "t": 0.0}

    def aviso(txt):
        estado["aviso"], estado["t"] = txt, time.time()
        print(txt, flush=True)

    def f7():
        if not estado["grabando"]:
            mapa.contorno = []
            estado["grabando"] = True
            aviso("Grabando contorno: caminá todo el borde y volvé al inicio; F7 de nuevo para cerrar.")
        else:
            estado["grabando"] = False
            if len(mapa.contorno) < 10:
                mapa.contorno = []
                aviso("Contorno descartado: muy pocos puntos.")
            else:
                aviso(f"Contorno cerrado con {len(mapa.contorno)} puntos. {mapa.resumen()}")

    keyboard.add_hotkey("f7", f7)
    keyboard.add_hotkey("f9", lambda: estado["pos"] and aviso(f"Vértice {mapa.marcar_vertice(*estado['pos'])} en {estado['pos']}"))
    keyboard.add_hotkey("f10", lambda: aviso(f"Zona cerrada: {mapa.cerrar_zona() or 'faltan vértices (mínimo 3)'}"))
    keyboard.add_hotkey("f11", lambda: (mapa.cancelar_zona(), aviso("Zona en curso cancelada")))

    cv2.namedWindow("Mapa", cv2.WINDOW_NORMAL)
    try:
        cv2.setWindowProperty("Mapa", cv2.WND_PROP_TOPMOST, 1)
    except cv2.error:
        pass
    ultimo_guardado, sin_lectura, previo = time.time(), 0, None
    print(f"Mapa «{nombre}»: {mapa.resumen()}. F7 contorno · F9/F10 zona · F11 cancelar · F12 salir")
    try:
        while not keyboard.is_pressed("f12"):
            pos = leer_posicion(cap.capture())
            if pos is None:
                sin_lectura += 1
                if sin_lectura == 20:
                    aviso("No leo la posición: ¿el mouse está sobre la flecha del minimapa y el juego al frente?")
            else:
                sin_lectura = 0
                estado["pos"] = pos
                if previo and math.hypot(pos[0] - previo[0], pos[1] - previo[1]) <= 14:
                    for k in range(1, 5):   # rellenar entre dos lecturas
                        mapa.visitar(previo[0] + (pos[0] - previo[0]) * k / 4, previo[1] + (pos[1] - previo[1]) * k / 4)
                mapa.visitar(*pos)
                previo = pos
                if estado["grabando"] and (not mapa.contorno or math.hypot(
                        pos[0] - mapa.contorno[-1][0], pos[1] - mapa.contorno[-1][1]) >= MIN_ENTRE_PUNTOS):
                    mapa.contorno.append(pos)
            cv2.imshow("Mapa", dibujar(mapa, estado["pos"], estado["grabando"], estado["aviso"], estado["t"]))
            cv2.waitKey(1)
            if time.time() - ultimo_guardado > 30:
                mapa.guardar(ruta)
                ultimo_guardado = time.time()
            time.sleep(0.2)
    finally:
        mapa.guardar(ruta)
        cv2.destroyAllWindows()
        print(f"Guardado en {ruta}: {mapa.resumen()}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "templo_hwang")
