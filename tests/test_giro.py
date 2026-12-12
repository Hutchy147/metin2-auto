import math

import cv2
import numpy as np

from core.giro import rotacion_entre


def _escena():
    rng = np.random.default_rng(3)
    img = (rng.random((600, 800)) * 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), 2.0)
    img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX)
    for _ in range(300):                                          # manchas con forma: puntos que ORB reconoce
        cv2.circle(img, (int(rng.integers(0, 800)), int(rng.integers(0, 600))), int(rng.integers(3, 10)), int(rng.integers(0, 255)), -1)
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


def test_mide_la_rotacion_de_la_imagen_alrededor_del_personaje():
    a = _escena()
    for grados in (-30, -15, 10, 40):
        M = cv2.getRotationMatrix2D((400, 305), grados, 1.0)        # OpenCV: positivo = antihorario
        b = cv2.warpAffine(a, M, (800, 600))
        r = rotacion_entre(a, b)
        assert r is not None
        # el signo de atan2 sobre la matriz de OpenCV es el opuesto al ángulo de getRotationMatrix2D
        assert abs(abs(math.degrees(r)) - abs(grados)) < 2.0, (grados, math.degrees(r))
        assert (math.degrees(r) > 0) != (grados > 0)


def test_sin_textura_no_inventa_un_giro():
    liso = np.full((600, 800, 3), 90, np.uint8)
    assert rotacion_entre(liso, liso) is None


def test_una_ventana_abierta_no_tapa_el_giro():
    """El inventario abierto no gira: el 12/12 el medidor se enganchaba de él y daba 0° habiendo girado."""
    azar, piso = np.random.default_rng(4), _escena()
    ventana = np.kron(azar.integers(0, 255, (62, 50, 3), dtype=np.uint8), np.ones((6, 6, 1), np.uint8))       # con más detalle que el piso

    def cuadro(grados):
        g = cv2.warpAffine(piso, cv2.getRotationMatrix2D((400, 305), grados, 1.0), (800, 600))
        g[90:462, 385:685] = ventana
        return g
    r = rotacion_entre(cuadro(0), cuadro(40))
    assert r is not None and abs(abs(math.degrees(r)) - 40) < 2
    assert abs(math.degrees(rotacion_entre(cuadro(0), cuadro(0)))) < 1
