"""Una veta pegada al personaje: la flecha del minimapa la tapa y se la encuentra en la pantalla (caso real del 12/12)."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import minero as m
from core import vetas
from core.minero import BUSCAR, MINAR
from tests.test_minero_camina import CRISTAL, EBANO, LAGRIMA, Templo

FIX = cv2.imread(str(Path(__file__).parent / "fixtures" / "roca_pegada.png"))
ROCA = (572, 205)


def _pantalla(roca=True, mob=None):
    f = np.full((600, 800, 3), 110, np.uint8)
    if roca:
        f[150:260, 500:630] = FIX
    if mob:
        cv2.ellipse(f, mob, (18, 24), 0, 0, 360, (20, 20, 30), -1)
    return f


def _juego(monkeypatch, tipo=EBANO, **cfg):
    j = Templo(monkeypatch, (161, 849), **cfg)
    j.hay, j.miradas, dibuja = True, [], j.ver
    def ver():
        f = _pantalla(j.hay)
        mini = dibuja()
        f[:160, 640:] = mini[:160, 640:]
        return f
    def nombre(f, p, radio=45):
        j.miradas.append(p)
        return tipo if j.hay and abs(p[0] - ROCA[0]) < 25 and abs(p[1] - ROCA[1]) < 25 else None
    j.m.ver = j.cam.ver = ver
    monkeypatch.setattr(vetas, "leer_nombre", nombre)
    return j


def _deja_correr(j, s):
    for _ in range(round(s / 0.15)):
        j.m.paso()
        j.dormir(0.1)


def test_un_bulto_quieto_se_revisa_una_vez_y_uno_que_se_mueve_nunca():
    b, pedidos = vetas.BultosQuietos(), []
    for i in range(60):
        t = i * 0.5
        p = b.mirar(_pantalla(mob=(300 + i % 2 * 30, 420)), t, 260)
        if p:
            pedidos.append((t, p))
            b.revisado(p, t)
    assert len(pedidos) == 1 and pedidos[0][0] == pytest.approx(3.0) and abs(pedidos[0][1][0] - ROCA[0]) < 10
    assert b.sigue(pedidos[0][1])
    b.mirar(_pantalla(roca=False), 40, 260)
    assert not b.sigue(pedidos[0][1])


@pytest.mark.parametrize("tipo", [EBANO, LAGRIMA])
def test_la_veta_que_tapa_la_flecha_se_encuentra_en_la_pantalla_y_se_pica(monkeypatch, tipo):
    j = _juego(monkeypatch, tipo)
    j.hasta(lambda: j.m.estado == MINAR, tope=20)
    assert j.motivos("veta_pegada") == [""] and j.m.veta.tipo == tipo
    assert not j.usadas                                    # no hace falta caminar: el clic en la roca lo acerca
    _deja_correr(j, 20)
    assert j.m.veta is not None and "desaparecio" not in j.motivos("deja_veta")       # que el minimapa no la muestre no la borra


def test_una_que_no_sirve_se_mira_una_vez_y_se_sigue_esperando(monkeypatch):
    j = _juego(monkeypatch, CRISTAL)
    _deja_correr(j, 30)
    assert j.m.estado == BUSCAR and len(j.miradas) == 1 and len(j.m.vetas) == 1
    j.hay = False
    _deja_correr(j, 10)
    assert j.m.vetas == []                                 # se fue: la pantalla ya no la muestra


def test_si_la_roca_ya_no_esta_se_deja_aunque_sea_lagrima(monkeypatch):
    j = _juego(monkeypatch, LAGRIMA)
    j.hasta(lambda: j.m.estado == MINAR, tope=20)
    j.m._buscar_roca = lambda f: None
    j.m._entrar(m.PICAR)
    j.hasta(lambda: j.m.estado == BUSCAR, tope=20)
    assert j.motivos("deja_veta") == ["desaparecio"]
