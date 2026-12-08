import cv2
import numpy as np

from core import afk


def test_encuentra_el_cartel_y_da_el_boton_ok():
    t = cv2.imread(str(afk.RUTA))
    frame = np.random.default_rng(1).integers(0, 40, (600, 800, 3), dtype=np.uint8)
    frame[300:300 + t.shape[0], 250:250 + t.shape[1]] = t
    assert afk.buscar(frame) == (250 + 120, 300 + 42)


def test_sin_cartel_no_devuelve_nada():
    frame = np.random.default_rng(2).integers(0, 255, (600, 800, 3), dtype=np.uint8)
    assert afk.buscar(frame) is None
    assert afk.buscar(None) is None
