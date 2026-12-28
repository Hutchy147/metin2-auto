from pathlib import Path

import cv2
import numpy as np
import pytest

from core import posicion

FIX = Path(__file__).parent / "fixtures" / "posicion"


def _frame(roi):
    f = np.zeros((600, 800, 3), np.uint8)
    x, y, w, h = posicion.ROI
    f[y:y + h, x:x + w] = roi
    return f


@pytest.mark.parametrize("archivo", sorted(FIX.glob("*.png")), ids=lambda p: p.stem)
def test_lee_cuadros_reales(archivo):
    esperado = tuple(int(v) for v in archivo.stem.split("_"))
    assert posicion.leer_posicion(_frame(cv2.imread(str(archivo)))) == esperado


def test_sin_cartel_devuelve_none():
    assert posicion.leer_posicion(np.zeros((600, 800, 3), np.uint8)) is None


def test_resolucion_distinta_devuelve_none():
    assert posicion.leer_posicion(np.zeros((720, 1280, 3), np.uint8)) is None


@pytest.mark.parametrize("dy", [-1, 1])
def test_tolera_que_el_cartel_este_un_pixel_mas_arriba_o_abajo(dy):
    roi = cv2.imread(str(FIX / "96_893.png"))
    movido = np.roll(roi, dy, axis=0)
    assert posicion.leer_posicion(_frame(movido)) == (96, 893)


@pytest.mark.parametrize("archivo", sorted((FIX.parent / "posicion_dudosa").glob("*.png")), ids=lambda p: p.stem)
def test_un_6_con_pixeles_de_mas_no_se_lee_como_8(archivo):
    esperado = tuple(int(v) for v in archivo.stem.split("_")[1:])                 # 164 y 163, que se leían 184 y 183
    assert posicion.leer_posicion(_frame(cv2.imread(str(archivo)))) == esperado
