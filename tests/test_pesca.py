from pathlib import Path

import cv2
import numpy as np

from core import pesca

FX = Path(__file__).parent / "fixtures" / "pesca"


def _img(n):
    return cv2.imread(str(FX / f"mini_{n}.png"))


def test_pez_en_posiciones_vistas_en_el_video():
    for n, (x, y) in {"016": (196, 149), "032": (108, 101), "040": (183, 95), "056": (156, 152)}.items():
        p = pesca.pez(_img(n))
        assert p is not None and abs(p[0] - x) <= 4 and abs(p[1] - y) <= 4, (n, p)


def test_sin_pez_en_agua_vacia():
    im = np.zeros((480, 640, 3), np.uint8)
    im[:] = (230, 125, 15)
    assert pesca.pez(im) is None


def test_la_mira_roja_no_es_pez():
    im = np.zeros((480, 640, 3), np.uint8)
    im[:] = (230, 125, 15)
    cv2.circle(im, (150, 120), 7, (0, 0, 220), 2)
    assert pesca.pez(im) is None


def test_circulo_devuelve_bool_o_none():
    assert pesca.circulo_blanco(None) is None
    assert isinstance(pesca.circulo_blanco(_img("032")), bool)


def test_contador_en_cuadros_reales():
    for n in (0, 1, 2):
        im = cv2.imread(str(FX / f"cuenta_{n}.png"))
        assert pesca.ventana_abierta(im) and pesca.contador(im) == n


def test_sin_ventana_no_hay_contador_ni_barra():
    im = np.zeros((480, 640, 3), np.uint8)
    assert not pesca.ventana_abierta(im) and pesca.contador(im) is None and pesca.barra(im) is None


def test_hit_amarillo_en_cuadros_reales():
    assert not pesca.hit(cv2.imread(str(FX / "cuenta_0.png")))
    assert pesca.hit(cv2.imread(str(FX / "cuenta_1.png")))
    assert pesca.hit(cv2.imread(str(FX / "cuenta_2.png")))
    assert not pesca.hit(np.zeros((480, 640, 3), np.uint8))
