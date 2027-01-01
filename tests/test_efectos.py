"""La 1 y la 2 se repiten hasta ver su efecto (31/12: al revivir, la 2 estuvo casi 4 minutos sin salir)."""
import threading
from pathlib import Path

import cv2
import numpy as np

from auto_m2 import automatizador as auto
from core import efectos, pesca
from tests.test_invocacion import hasta

FILAS = cv2.imread(str(Path(__file__).parent / "fixtures" / "efectos_con_y_sin.png"))


def cuadro(puestos=(), barra=True):
    f = np.full((600, 800, 3), 40, np.uint8)
    for n, t in enumerate(puestos):
        f[13:29, 12 + 25 * n:28 + 25 * n] = efectos._ICONOS[t]
    if barra:
        f[568:577, pesca.ACCESO_X["f4"] + 1:pesca.ACCESO_X["f4"] + 14] = 255
    return f


def test_los_reconoce_en_el_juego():
    f = cuadro()
    leidos = []
    for z in (FILAS[:30], FILAS[30:]):                                # 01:07, cazando, y 01:41, recién muerto
        f[6:36, 4:262] = z
        leidos.append(efectos.activos(f))
    assert leidos == [{"1": True, "2": True}, {"1": False, "2": False}]
    assert efectos.activos(np.zeros((10, 10, 3), np.uint8)) is None


class Escena:
    def __init__(self, monkeypatch, sale_al=None, puestos=(), barra=True, tope=40):
        self.puestos, self.barra, self.sale_al, self.teclas = list(puestos), barra, sale_al or {}, []
        monkeypatch.setattr(auto, "GAME_WINDOW", "")
        for k, v in (("EFECTOS_MIRA", 0.01), ("EFECTOS_CADA", 0.0), ("EFECTOS_TOPE", tope)):
            monkeypatch.setattr(auto.Bot, k, v)
        self.capture = type("Cap", (), {"covered": False, "capture": staticmethod(lambda: cuadro(self.puestos, self.barra))})()
        self.bot = auto.Bot(send_keys=False, vigia=self)
        self.bot._do = self.apretar
        self.run = auto.Run(auto.MODES["exp"], "exp")
        self.run.arrancado.set()
        self.h = threading.Thread(target=self.bot._efectos_loop, args=(self.run,), daemon=True)
        self.h.start()

    def usuario_activo(self): return False

    def apretar(self, run, accion):
        self.teclas.append(accion[1])
        if self.teclas.count(accion[1]) == self.sale_al.get(accion[1]):
            self.puestos.append(accion[1])

    def cerrar(self, seg=0.0):
        self.run.stop.wait(seg); self.run.stop.set(); self.h.join(3)
        assert not self.h.is_alive()
        return self.teclas


def test_insiste_hasta_que_salen_y_ahi_para(monkeypatch):
    e = Escena(monkeypatch, sale_al={"1": 1, "2": 3})
    assert hasta(lambda: len(e.puestos) == 2)
    t = e.cerrar(0.3)
    assert (t.count("1"), t.count("2")) == (1, 3)


def test_con_los_dos_puestos_no_aprieta_nada(monkeypatch):
    assert Escena(monkeypatch, puestos=("1", "2")).cerrar(0.4) == []


def test_si_no_se_ve_la_barra_no_aprieta(monkeypatch):
    assert Escena(monkeypatch, barra=False).cerrar(0.4) == []


def test_si_nunca_aparece_deja_de_insistir(monkeypatch):
    t = Escena(monkeypatch, tope=5).cerrar(1.5)
    assert (t.count("1"), t.count("2")) == (5, 5)
