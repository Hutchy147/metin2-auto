"""Los muñecos de nieve de la invocación: llevan el cartel de una araña, así que se reconocen por la forma (Mateo, 31/12)."""
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from auto_m2 import mouse
from core import munecos

F = Path(__file__).parent / "fixtures" / "munecos"
IM = {p.stem: cv2.imread(str(p)) for p in F.glob("*.png")}      # 28/12 10:58, 13/12 23:47, 31/12 00:07, 02:09 (chico, lejos y con luz) y 00:37, y 28/12 02:25


def test_ve_los_muñecos_en_capturas_reales_y_no_las_arañas():
    assert [len(munecos.en_pantalla(IM[n])) for n in ("dos", "tres", "cuatro", "escalera", "ninguno")] == [2, 3, 4, 1, 0]
    cerca = munecos.en_pantalla(IM["dos"])
    assert any(abs(x - 378) < 12 and abs(y - 335) < 20 for x, y in cerca)       # el medio del cuerpo, donde va el clic


def test_los_ve_en_la_parte_oscura_de_la_cueva():
    """31/12, 00:37: había 5 a la vista y no vio ninguno."""
    vistos = munecos.en_pantalla(IM["sombra"])
    assert len(vistos) == 5 and any(abs(x - 303) < 12 and abs(y - 415) < 25 for x, y in vistos)


def test_otra_pantalla_da_ninguno():
    assert munecos.en_pantalla(None) == munecos.en_pantalla(np.zeros((300, 400, 3), np.uint8)) == munecos.en_pantalla(np.zeros((600, 800, 3), np.uint8)) == []


class Vig:
    def __init__(self, cuadro):
        self.capture = type("Cap", (), {"covered": False, "capture": staticmethod(cuadro)})()
        self.fotos = 0
    def usuario_activo(self): return False
    def avisar(self, *a, **k): pass
    def guardar_captura(self, frame, nombre): self.fotos += nombre == "munecos"
    def reviver(self): return self
    def a_pantalla(self, x, y): return x, y


@pytest.fixture
def correr(monkeypatch):
    def _correr(cuadro, hasta=60.0, cfg=None, seg=0.5):
        clics = []
        monkeypatch.setattr(auto, "GAME_WINDOW", "")
        monkeypatch.setattr(auto, "load_config", lambda *a, **k: {"invocacion": cfg or {}})
        monkeypatch.setattr(mouse, "clic", lambda x, y: clics.append((x, y)))
        monkeypatch.setattr(auto.Bot, "MUNECOS_MIRA", 0.02)
        monkeypatch.setattr(auto.Bot, "MUNECOS_CLIC", 0.05)
        monkeypatch.setattr(auto.Bot, "MUNECOS_CLICS", 3)
        v = Vig(cuadro)
        b, run = auto.Bot(send_keys=False, vigia=v), auto.Run(auto.MODES["exp"], "exp")
        run.munecos_hasta = time.monotonic() + hasta if hasta else 0.0
        h = threading.Thread(target=b._munecos_loop, args=(run,), daemon=True)
        h.start(); time.sleep(seg); run.stop.set(); h.join(3)
        assert not h.is_alive()
        return clics, v
    return _correr


def test_ataca_a_los_que_ve_con_tope_de_clics_y_guarda_una_captura(correr):
    clics, v = correr(lambda: IM["dos"], seg=1.5)
    assert len(clics) == 3 and clics[0] in munecos.en_pantalla(IM["dos"]) and v.fotos == 1


def test_sin_invocacion_o_sin_muñecos_no_hace_clic(correr):
    assert correr(lambda: IM["dos"], hasta=0)[0] == [] and correr(lambda: IM["ninguno"])[0] == []


def test_uno_que_se_ve_una_sola_vez_no_alcanza(correr):
    cuadros = iter([IM["dos"]])
    assert correr(lambda: next(cuadros, IM["ninguno"]))[0] == []


def test_se_puede_dejar_solo_contando(correr):
    clics, v = correr(lambda: IM["dos"], cfg={"atacar_munecos": False})
    assert clics == [] and v.fotos == 1
