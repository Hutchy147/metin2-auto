import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from core.rumbo import leer_rumbo

FIX = Path(__file__).parent / "fixtures" / "cartel"


def _frame(nombre):
    f = np.zeros((600, 800, 3), np.uint8)
    f[0:160, 540:800] = cv2.imread(str(FIX / nombre))
    return f


def test_sin_marcador_no_hay_rumbo():
    assert leer_rumbo(np.zeros((600, 800, 3), np.uint8)) is None


def test_resolucion_distinta_no_se_lee():
    assert leer_rumbo(np.zeros((720, 1280, 3), np.uint8)) is None


@pytest.mark.parametrize("archivo", ["oro_blanco_231_825.png", "cristal_214_854.png", "conchas_91_805.png"])
def test_lee_un_angulo_de_cuadros_reales(archivo):
    a = leer_rumbo(_frame(archivo))
    assert a is not None and -math.pi <= a <= math.pi


def test_cristal_mira_al_este():
    # a ojo en el cartel de Cristal la flechita apunta a la derecha
    assert abs(math.degrees(leer_rumbo(_frame("cristal_214_854.png")))) < 35
