"""Canal: el dígito de «Iberia, CHn». Las capturas son del juego real."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import canal

F = Path(__file__).parent / "fixtures" / "canal"


def _leer(nombre):
    return cv2.imread(str(F / f"{nombre}.png"))


def _con_digito(n, fondo=90):
    """Cuadro de 800×600 con el dígito de `n` en el cartel."""
    f = np.full((600, 800, 3), fondo, np.uint8)
    x0, y0, x1, y1 = canal.DIGITO
    f[y0:y1, x0:x1] = cv2.cvtColor(cv2.imread(str(canal.CARPETA / f"digito_{n}.png"), 0), cv2.COLOR_GRAY2BGR)
    return f


def test_lee_el_canal_de_capturas_del_juego():
    assert canal.leer_canal(_leer("mundo_ch5")) == 5
    for pantalla in ("servidores", "personajes"):      # no hay cartel
        assert canal.leer_canal(_leer(pantalla)) is None


@pytest.mark.parametrize("n", range(1, 7))
def test_estan_los_seis_digitos_y_no_se_confunden(n):
    assert canal.leer_canal(_con_digito(n)) == n


def test_un_cuadro_que_no_sirve_no_rompe():
    assert canal.leer_canal(None) is None and canal.leer_canal(np.zeros((50, 50, 3), np.uint8)) is None


def test_aprende_un_digito_y_no_pisa_uno_que_dice_otra_cosa(tmp_path, monkeypatch):
    cuadro, otro = _con_digito(4), _con_digito(2)
    monkeypatch.setattr(canal, "CARPETA", tmp_path)
    monkeypatch.setattr(canal, "_plantillas", None)
    assert canal.leer_canal(cuadro) is None
    assert canal.aprender_canal(cuadro, 4) and canal.leer_canal(cuadro) == 4
    assert not canal.aprender_canal(cuadro, 3)         # el cartel dice CH4
    assert canal.leer_canal(otro) is None and not canal.aprender_canal(otro, 9)


def test_lee_el_cartel_sobre_piso_claro():
    # 15/12 06:00: tras reabrir el juego, el «1» sobre el piso claro daba 0,80 y no se leía (frenaba «ver inventario»)
    assert canal.leer_canal(_leer("mundo_ch1_piso_claro")) == 1
