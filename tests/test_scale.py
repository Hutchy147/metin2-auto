"""Calibración de escala y lectura de EXP con un recorte real del juego.

`fixtures/barra_800x600.png` es la barra de abajo de una captura real a
800×600 (vida, maná y las 4 esferas de EXP: dos llenas, la tercera con un
poquito y la cuarta vacía). Los recortes de `core_templates/` están a otra
escala (1.25), como pasaba en la práctica.
"""
import os

import cv2
import numpy as np

from core.config import TEMPLATES_DIR
from core.detection import EventDetector
from core.scale import TemplateScale, read_exp, resize

BARRA = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "barra_800x600.png"))


def juego(seed=0):
    """Una «captura» de 800×600: ruido con la barra real abajo a la izquierda."""
    frame = np.random.default_rng(seed).integers(0, 255, (600, 800, 3), dtype=np.uint8)
    frame[560:600, 0:300] = BARRA
    return frame


def test_calibra_la_escala_de_los_recortes_con_la_barra_de_exp():
    scale = TemplateScale()
    assert scale.update(juego()) == 0.8


def test_sin_la_barra_no_calibra_y_usa_los_recortes_como_estan():
    scale = TemplateScale()
    ruido = np.random.default_rng(1).integers(0, 255, (600, 800, 3), dtype=np.uint8)
    assert scale.update(ruido) == 1.0 and scale.value is None


def test_lee_el_porcentaje_de_exp():
    _, percent, levels = read_exp(juego())
    assert [round(v * 18) for v in levels] == [18, 18, 4, 0]
    assert 50 <= percent <= 57


def test_ve_la_esfera_recien_empezada():
    """31/12, 10:00: la tercera ya tenía dos líneas de 18 y se leía vacía desde las 09:40; la autocaza se reinició de más."""
    def leer(nombre):
        frame = np.zeros((600, 800, 3), np.uint8)
        frame[560:600, 0:300] = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", nombre))
        return read_exp(frame)
    antes, despues = leer("barra_exp_86.png"), leer("barra_exp_50.png")
    assert antes[2][1] < 1 and antes[2][2:] == [0, 0]
    assert despues[2][:2] == [1, 1] and round(despues[2][2] * 18) == 2 and despues[2][3] == 0
    assert round(antes[2][1] * 18) == 16 and round((despues[1] - antes[1]) * 0.72) == 4


def test_detecta_la_muerte_aunque_el_recorte_este_a_otra_escala():
    frame = juego()
    muerte = cv2.imread(os.path.join(TEMPLATES_DIR, "muerte_template.png"))
    chica = resize(muerte, 0.8)  # como se vería en el juego a 800×600
    frame[250:250 + chica.shape[0], 300:300 + chica.shape[1]] = chica
    fired = EventDetector().process_frame(frame, 0.0, lambda *a: None)
    assert fired == ["muerte"]


def test_el_cache_de_escala_no_confunde_plantillas_que_reusan_el_id():
    """El cache no puede devolver la plantilla de otra imagen aunque CPython le reasigne el mismo id()."""
    scale = TemplateScale()
    scale.value = 0.8
    for i in range(300):
        plantilla = np.full((20, 30, 3), i % 250, dtype=np.uint8)
        esperada = resize(plantilla, 0.8)
        assert np.array_equal(scale.apply(plantilla), esperada), f"vuelta {i}"
        del plantilla
