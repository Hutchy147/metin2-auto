import os

import cv2

from core.config import TEMPLATES_DIR
from core.samples import LOG_NAME, save_sample
from core.scale import resize
from tests.test_scale import juego


def test_guarda_la_muestra_y_anota_los_puntajes(tmp_path):
    path, text = save_sample(juego(), "ventana «METIN2»", samples_dir=str(tmp_path))
    assert os.path.exists(path) and cv2.imread(path).shape == (600, 800, 3)
    assert "EXP 5" in text and "✓" not in text  # sin eventos en pantalla
    log = (tmp_path / LOG_NAME).read_text(encoding="utf-8")
    assert os.path.basename(path) in log and "escala 0.80" in log


def test_la_muestra_dice_si_el_aviso_de_muerte_habria_saltado(tmp_path):
    frame = juego()
    muerte = resize(cv2.imread(os.path.join(TEMPLATES_DIR, "muerte_template.png")), 0.8)
    frame[250:250 + muerte.shape[0], 300:300 + muerte.shape[1]] = muerte
    _, text = save_sample(frame, "prueba", samples_dir=str(tmp_path))
    assert text.startswith("muerte 1.00 ✓") or "muerte 0.9" in text


def test_si_estaba_tapada_queda_marcado(tmp_path):
    _, text = save_sample(juego(), "prueba", covered=True, samples_dir=str(tmp_path))
    assert text.startswith("TAPADA")
