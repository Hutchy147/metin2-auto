import json
from pathlib import Path

import numpy as np
import pytest

from auto_m2 import vigia_chat
from auto_m2.vigia import anotar_aviso


@pytest.mark.parametrize("linea", ["jugador : pinches bots", "alguien : ese es BOT", "x : lo voy a reportar",
                                   "y : boteando en el templo", "z : ban a esos macros",
                                   "x : hay un gm mirando", "y : el gm abierto a banear bots"])
def test_detecta_charla_de_bots(linea):
    assert vigia_chat.habla_de_bots(linea)


@pytest.mark.parametrize("linea", ["La minería falló.", "Tus puntos de minería han aumentado! (1.270/12.000)",
                                   "Regresando a la ventana de identificación. Por favor, espera.", "x : robot lindo", "y : vendo botas",
                                  "As aplicações GM e Moderator estão abertas:"])
def test_no_se_asusta_con_cualquier_cosa(linea):
    assert not vigia_chat.habla_de_bots(linea)


class OcrFalso:
    def __init__(self, txts, scores):
        self.r = type("R", (), {"txts": txts, "scores": scores})

    def __call__(self, img):
        return self.r


def test_avisa_una_sola_vez_por_linea_y_anota_las_de_jugadores(tmp_path):
    reg = tmp_path / "chat.csv"
    v = vigia_chat.VigiaChat(capturar=lambda: None, avisar=lambda *a: None, registro=str(reg),
                             ocr=OcrFalso(("jugador : pinches bots", "0", "La minería falló."), (0.99, 0.9, 0.97)))
    f = np.zeros((600, 800, 3), np.uint8)
    assert v.revisar(f) == ["jugador : pinches bots"]
    assert v.revisar(f) == []
    assert reg.read_text(encoding="utf-8").count("pinches bots") == 1


def test_lee_el_chat_real():
    ocr = vigia_chat.motor_ocr()
    if ocr is None:
        pytest.skip("sin RapidOCR")
    import cv2
    recorte = cv2.imread(str(Path(__file__).parent / "datos" / "chat_pinches_bots.png"))
    f = np.zeros((600, 800, 3), np.uint8)
    x0, y0, x1, y1 = vigia_chat.ZONA
    f[y0:y1, x0:x1] = recorte
    v = vigia_chat.VigiaChat(capturar=lambda: f, avisar=lambda *a: None, ocr=ocr, registro=None)
    assert any("pinches bots" in l for l in v.revisar(f))


def test_los_avisos_quedan_para_el_celular(tmp_path):
    from auto_m2 import movil
    ruta = tmp_path / "avisos.jsonl"
    anotar_aviso("chat_bots", "💬 hablan de bots", True, ruta=str(ruta))
    anotar_aviso("mineria", "terminó", ruta=str(ruta))
    a = movil.avisos(str(ruta))
    assert [x["clave"] for x in a] == ["mineria", "chat_bots"] and a[1]["grave"]


def test_avisa_cuando_aparece_un_icono_de_aviso_una_sola_vez(tmp_path):
    import cv2
    from core import iconos
    rng = np.random.default_rng(1)
    icono = rng.integers(0, 255, (16, 20, 3), dtype=np.uint8)
    cv2.imwrite(str(tmp_path / "mensaje_directo.png"), icono)
    f = np.zeros((600, 800, 3), np.uint8)
    assert iconos.visibles(f, tmp_path) == []
    f[300:316, 40:60] = icono
    assert iconos.visibles(f, tmp_path) == ["mensaje_directo"]
    a = iconos.Aparicion()
    assert a.nuevos(["mensaje_directo"]) == ["mensaje_directo"] and a.nuevos(["mensaje_directo"]) == []
    assert a.nuevos([]) == [] and a.nuevos(["mensaje_directo"]) == ["mensaje_directo"]
    assert "mensaje directo" in iconos.texto("mensaje_directo")


def test_el_fragmento_de_piedra_dragon_leido_cortado_no_es_un_gm():
    from auto_m2.vigia_chat import habla_de_bots as h
    assert not any(h(t) for t in ("gm. de piedra dragón", "agm. de piedra dragón", "Fragm. de piedra dragón", "gm de piedra dragon"))
    assert all(h(t) for t in ("ahí viene el gm", "gm: hola", "Pepe : llamen a un GM", "gm. de piedra dragón de un bot"))


def test_el_anuncio_del_servidor_sobre_comprar_yang_no_es_un_jugador():
    from auto_m2.vigia_chat import habla_de_bots as h
    assert not h("icomprar Yang a bots arruina la economía del") and not h("¡comprar Yang a bots arruina la economía del")
    assert not h("e irá resultar num ban na tua conta!") and not h("comprar yang a bots arruína a economia do servidor")      # 31/12, 10:00
    assert h("Pepe : vas a comer un ban en tu conta") and h("Pepe : e irá resultar num ban na tua conta")
    assert h("Pepe : comprar Yang a bots es de rata") and h("Pepe : ese es un bot")
