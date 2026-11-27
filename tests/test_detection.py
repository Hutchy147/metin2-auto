import cv2
import numpy as np
import pytest

from core.config import TEMPLATES_DIR
from core.detection import EventDetector, match_template
from core.inventory import count_matches, crop_by_template


@pytest.fixture
def muerte():
    return cv2.imread(f"{TEMPLATES_DIR}/muerte_template.png", cv2.IMREAD_COLOR)


def noisy_frame(h=720, w=1280, seed=0):
    return np.random.default_rng(seed).integers(0, 255, (h, w, 3), dtype=np.uint8)


def paste(frame, tmpl, x, y):
    frame[y:y + tmpl.shape[0], x:x + tmpl.shape[1]] = tmpl
    return frame


def test_encuentra_el_template_donde_esta(muerte):
    frame = paste(noisy_frame(), muerte, 400, 300)
    found, score, loc = match_template(frame, muerte, 0.85)
    assert found and score > 0.99 and loc == (400, 300)


def test_no_detecta_en_pantalla_sin_el_evento(muerte):
    found, score, _ = match_template(noisy_frame(), muerte, 0.85)
    assert not found and score < 0.5


def test_template_mas_grande_que_la_captura_no_explota(muerte):
    assert match_template(noisy_frame(50, 50), muerte, 0.8) == (False, 0.0, (0, 0))


def test_evento_respeta_cooldown(muerte):
    det = EventDetector()
    frame = paste(noisy_frame(), muerte, 10, 10)
    fired = []
    cb = lambda ev, score, f: fired.append(ev["id"])
    assert det.process_frame(frame, now=1000.0, callback=cb) == ["muerte"]
    assert det.process_frame(frame, now=1010.0, callback=cb) == []      # dentro de los 30 s
    assert det.process_frame(frame, now=1031.0, callback=cb) == ["muerte"]
    assert fired == ["muerte", "muerte"]


def test_cuenta_cada_aparicion_una_sola_vez():
    item = np.random.default_rng(7).integers(0, 255, (32, 32, 3), dtype=np.uint8)
    inv = noisy_frame(466, 210, seed=3)
    for x, y in [(5, 5), (60, 5), (5, 200)]:
        paste(inv, item, x, y)
    assert count_matches(inv, item) == 3


def test_recorta_la_barra_de_exp():
    exp = cv2.imread(f"{TEMPLATES_DIR}/nivel_exp.png", cv2.IMREAD_COLOR)
    crop = crop_by_template(paste(noisy_frame(), exp, 100, 650), "nivel_exp.png")
    assert crop is not None and np.array_equal(crop, exp)
