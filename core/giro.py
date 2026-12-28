"""Cuánto giró la vista entre dos capturas (la cámara sigue al personaje: girar con A/D/Q/E rota toda la imagen).

Sirve para calibrar la velocidad de giro SIN depender de la posición del minimapa (±1-2 u de ruido: daba 23°/s
cuando lo real eran 43°/s). Solo lee pantalla."""
import math
from typing import Optional

import cv2
import numpy as np

_MIN_COINCIDENCIAS = 40


def rotacion_entre(antes: np.ndarray, despues: np.ndarray) -> Optional[float]:
    """Rotación de la imagen en radianes (convención de OpenCV: positivo = antihorario en pantalla) o None si no se puede medir.
    Mira solo el centro del cuadro: sin HUD, minimapa ni barras."""
    def gris(f: np.ndarray) -> np.ndarray:
        return cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f

    a, b = gris(antes), gris(despues)
    if a.shape != b.shape:
        return None
    h, w = a.shape
    mascara = np.zeros(a.shape, np.uint8)
    mascara[int(h * 0.10):int(h * 0.78), int(w * 0.15):int(w * 0.85)] = 255
    # Una ventana abierta (el inventario) no gira y tiene más detalle que el piso: ganaba y daba 0° habiendo girado (12/12). Si la
    # escena cambió, lo que quedó igual es interfaz y no cuenta.
    quieto = cv2.absdiff(a, b) <= 3
    if float(quieto[mascara > 0].mean()) < 0.9:
        fijo = cv2.erode(quieto.astype(np.uint8), np.ones((7, 7), np.uint8))
        mascara[cv2.dilate(fijo, np.ones((25, 25), np.uint8)) > 0] = 0
    orb = cv2.ORB_create(2000)
    ka, da = orb.detectAndCompute(a, mascara)
    kb, db = orb.detectAndCompute(b, mascara)
    if da is None or db is None or len(ka) < 10 or len(kb) < 10:
        return None
    pares = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    if len(pares) < _MIN_COINCIDENCIAS:
        return None
    pa = np.float32([ka[p.queryIdx].pt for p in pares])
    pb = np.float32([kb[p.trainIdx].pt for p in pares])
    M, bien = cv2.estimateAffinePartial2D(pa, pb, ransacReprojThreshold=3)
    if M is None or int(bien.sum()) < _MIN_COINCIDENCIAS:
        return None
    return math.atan2(M[1, 0], M[0, 0])
