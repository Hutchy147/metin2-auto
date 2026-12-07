import json

import cv2
import numpy as np

from core.mapa import Mapa
from tools import zonas_desde_imagen as z


def _img():
    return np.full((80, 120, 3), (90, 100, 110), np.uint8)


def test_una_mancha_roja_pasa_a_un_poligono_en_coordenadas_del_mundo():
    img = _img()
    cv2.rectangle(img, (30, 20), (49, 39), (0, 0, 255), -1)          # BGR rojo puro: x 30..49, y 20..39 (px)
    (poli,) = z.poligonos(img, ox=64, oy=739)
    xs, ys = [p[0] for p in poli], [p[1] for p in poli]
    assert (min(xs), max(xs)) == (64 + 30, 64 + 49) and (min(ys), max(ys)) == (739 + 20, 739 + 39)
    m = Mapa("t")
    z.aplicar(m, [poli])
    assert m.en_zona_prohibida(64 + 40, 739 + 30) == "marca_1"
    assert not m.en_zona_prohibida(64 + 5, 739 + 5)


def test_ignora_el_ruido_el_verde_y_otros_colores():
    img = _img()
    img[5, 5] = (0, 0, 255)                                          # un píxel suelto
    cv2.rectangle(img, (60, 10), (80, 30), (0, 255, 0), -1)          # verde: no se usa
    cv2.rectangle(img, (10, 50), (30, 70), (40, 40, 200), -1)        # rojo apagado del propio terreno
    assert z.poligonos(img, 0, 0) == []


def test_varias_manchas_y_reimportar_no_duplica_ni_toca_las_otras_zonas():
    img = _img()
    cv2.rectangle(img, (10, 10), (25, 25), (0, 0, 255), -1)
    cv2.rectangle(img, (60, 40), (90, 60), (0, 0, 255), -1)
    polis = z.poligonos(img, 0, 0)
    assert len(polis) == 2
    m = Mapa("t")
    m.agregar_zona([(0, 0), (4, 0), (0, 4)], "portal")
    z.aplicar(m, polis)
    z.aplicar(m, polis)
    assert sorted(m.zonas) == ["marca_1", "marca_2", "portal"]


def test_dry_run_no_escribe_y_aplicar_hace_respaldo(tmp_path, monkeypatch, capsys):
    base = tmp_path / "mapas"
    base.mkdir()
    ref = _img()
    cv2.imwrite(str(base / "t_terreno.png"), ref)
    (base / "t_terreno.json").write_text(json.dumps({"ox": 100, "oy": 200}))
    Mapa("t").guardar(base / "t.json")
    editada = ref.copy()
    cv2.rectangle(editada, (30, 20), (49, 39), (0, 0, 255), -1)
    cv2.imwrite(str(tmp_path / "ed.png"), editada)
    monkeypatch.setattr(z, "__file__", str(tmp_path / "tools" / "z.py"))

    z.main([str(tmp_path / "ed.png"), "--mapa", "t"])
    assert json.loads((base / "t.json").read_text())["zonas"] == {}
    assert "no guardé nada" in capsys.readouterr().out

    z.main([str(tmp_path / "ed.png"), "--mapa", "t", "--aplicar", "--grosor", "0"])
    zonas = json.loads((base / "t.json").read_text())["zonas"]
    assert list(zonas) == ["marca_1"] and min(p[0] for p in zonas["marca_1"]) == 130
    assert len(list((base / "backups").glob("t_*_antes_de_importar_marcas.json"))) == 1


def test_una_imagen_recortada_calza_sobre_el_mosaico_y_las_lineas_finas_se_conservan():
    rng = np.random.default_rng(1)
    ref = rng.integers(60, 160, (60, 100, 3)).astype(np.uint8)
    corte = ref[:, 10:70].copy()                                    # recortada por los dos lados
    cv2.line(corte, (5, 30), (50, 30), (0, 0, 255), 2)               # línea roja de 2 px
    dx, dy, err = z.alinear(corte, ref)
    assert (dx, dy) == (10, 0) and err < 1
    (poli,) = z.poligonos(corte, 1000 + dx, 2000 + dy)
    xs, ys = [p[0] for p in poli], [p[1] for p in poli]
    assert abs(min(xs) - (1000 + 10 + 5)) <= 2 and abs(max(xs) - (1000 + 10 + 50)) <= 2       # extremos redondeados del trazo
    assert 2000 + 28 <= min(ys) and max(ys) <= 2000 + 32
    m = Mapa("t")
    z.aplicar(m, [poli])
    assert m.en_zona_prohibida(1000 + 10 + 20, 2000 + 30)
