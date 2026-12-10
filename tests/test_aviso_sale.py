import cv2
import numpy as np

from core import aviso_sale, chat


def _frame(nombre):
    p = cv2.imread(f"vetas/chat_nuevo/{nombre}")
    return cv2.copyMakeBorder(p, 300, 8, 0, 240, cv2.BORDER_CONSTANT)


def test_sin_cartel_no_hay_x():
    assert aviso_sale.buscar(np.zeros((600, 800, 3), np.uint8)) is None


def test_plantilla_nada_se_lee_en_el_chat():
    assert "nada" in chat.plantillas()
