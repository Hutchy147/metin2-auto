"""La IA de rocas se instala solo si le gana a la búsqueda de siempre (Mateo, 31/12)."""
import cv2
import numpy as np

from core import vetas
from tools import entrenar_rocas as T


def test_pasadas_hasta_la_roca():
    assert T.pasadas([(10, 10), (100, 100), (300, 300)], (110, 95)) == 2
    assert T.pasadas([(10, 10)], (300, 300)) == T.NO_ESTA and T.pasadas([], (1, 1)) == T.NO_ESTA


def test_compara_con_y_sin_ia_en_las_mismas_capturas(monkeypatch, tmp_path):
    im, et = tmp_path / "images" / "val", tmp_path / "labels" / "val"
    im.mkdir(parents=True), et.mkdir(parents=True)
    for i in range(4):
        cv2.imwrite(str(im / f"{i}.jpg"), np.zeros((600, 800, 3), np.uint8))
        (et / f"{i}.txt").write_text(f"0 {430 / 800} {330 / 600} 0.1 0.1")
    monkeypatch.setattr(vetas, "candidatas_roca", lambda f, radio: [(350, 260), (430, 332)])
    acierta = type("D", (), {"detectar": staticmethod(lambda f: [(428, 330, .9)])})
    erra = type("D", (), {"detectar": staticmethod(lambda f: [(380, 380, .9)])})
    r = T.comparar(sorted(im.glob("*.jpg")), {"sin IA": None, "bueno": acierta, "malo": erra})
    assert r["sin IA"] == (2.0, 0.0, 0.0) and r["bueno"] == (1.0, 1.0, 0.0) and r["malo"][0] == 3.0
