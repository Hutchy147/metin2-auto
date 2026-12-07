from pathlib import Path

import cv2
import pytest

from core import cartel

FIX = Path(__file__).parent / "fixtures" / "cartel"
CASOS = [("oro_blanco_231_825.png", (228.5, 58.5), "Veta de Oro Blanco", 231, 825),
         ("cristal_214_854.png", (219.5, 75.5), "Veta de Cristal", 214, 854)]


@pytest.mark.parametrize("archivo,punto,nombre,x,y", CASOS)
def test_lee_nombre_y_coordenada_de_carteles_reales(archivo, punto, nombre, x, y):
    r = cartel.leer_cartel(cv2.imread(str(FIX / archivo)), punto)
    assert (r["nombre"], r["x"], r["y"]) == (nombre, x, y)


def test_x_de_dos_cifras_conchas_fosiles(monkeypatch):
    monkeypatch.setattr(cartel, "_nombres", {})   # nombre todavía no aprendido
    r = cartel.leer_cartel(cv2.imread(str(FIX / "conchas_91_805.png")), (156.5, 51.5))
    assert (r["x"], r["y"]) == (91, 805) and r["nombre"] is None and r["recorte"] is not None


def test_un_nombre_que_no_conoce_vuelve_como_none_pero_con_recorte(monkeypatch):
    monkeypatch.setattr(cartel, "_nombres", {})
    r = cartel.leer_cartel(cv2.imread(str(FIX / CASOS[0][0])), CASOS[0][1])
    assert r["nombre"] is None and r["recorte"] is not None and (r["x"], r["y"]) == (231, 825)


def test_una_imagen_sin_cartel_no_se_lee():
    import numpy as np
    assert cartel.leer_cartel(np.zeros((160, 260, 3), np.uint8), (228.5, 58.5)) is None
