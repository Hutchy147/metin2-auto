"""Encadenar vetas sin volver al medio, y dejar la actual si aparece una de más prioridad (pedidos de Mateo, 12/12)."""
import math

import pytest

from core.minero import MINAR
from tests.test_minero_camina import CRISTAL, EBANO, LAGRIMA, Templo

DIAMANTE, BLANCO = "Veta de Diamante", "Veta de Oro Blanco"
A, B = (190, 849), (216, 846)


def _minando(monkeypatch, tipo, *otras, **cfg):
    j = Templo(monkeypatch, (161, 849), (*A, tipo), *otras, **cfg)
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.tipo == tipo)
    return j


def _corre(j, s):
    fin = j.t + s
    while j.t < fin:
        j.m.paso()
        j.dormir(0.1)


@pytest.mark.parametrize("actual, nueva", [(EBANO, LAGRIMA), (DIAMANTE, LAGRIMA), (DIAMANTE, EBANO), (CRISTAL, DIAMANTE)])
def test_picando_aparece_una_mejor_y_va_a_esa(monkeypatch, actual, nueva):
    j = _minando(monkeypatch, actual, tipos_extra="cristal")
    _corre(j, 5)
    j.vetas.append((*B, nueva))
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.tipo == nueva, tope=40)
    assert j.motivos("deja_veta") == ["aparecio_mejor"] and "va" not in j.motivos("punto_medio")


@pytest.mark.parametrize("actual, nueva", [(EBANO, DIAMANTE), (EBANO, EBANO), (LAGRIMA, EBANO), (DIAMANTE, CRISTAL), (DIAMANTE, BLANCO)])
def test_picando_aparece_una_igual_o_peor_y_sigue(monkeypatch, actual, nueva):
    j = _minando(monkeypatch, actual)
    j.vetas.append((*B, nueva))
    _corre(j, 15)
    assert j.m.veta.tipo == actual and j.m.estado == MINAR and j.motivos("deja_veta") == []


def test_cuando_termina_la_mejor_vuelve_a_la_que_dejo(monkeypatch):
    j = _minando(monkeypatch, EBANO)
    j.vetas.append((*B, LAGRIMA))
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.lagrima, tope=40)
    j.vetas.pop()
    j.entra = ["nada"]
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.tipo == EBANO, tope=40)
    assert "va" not in j.motivos("punto_medio")


@pytest.mark.parametrize("ritmo", [False, True])
def test_termina_una_y_va_directo_a_la_otra(monkeypatch, ritmo):
    j = _minando(monkeypatch, LAGRIMA, (*B, EBANO), ritmo=ritmo, turno=1.0)        # con el descanso ya vencido
    _corre(j, 5)
    t, j.vetas = j.t, [(*B, EBANO)]
    j.entra = ["nada"]
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.tipo == EBANO, tope=40)
    assert "va" not in j.motivos("punto_medio") and "empieza" not in j.motivos("descanso")
    assert min(math.dist(p, (161, 849)) for p in j.camino[-60:]) > 15


def test_ve_una_mejor_aunque_la_tape_el_cartel_de_la_posicion(monkeypatch):
    """Picando, el mouse está en la flecha y su cartel tapa la franja de la izquierda del minimapa."""
    j = _minando(monkeypatch, EBANO)
    oeste = (round(j.pos[0]) - 40, round(j.pos[1]) + 12)
    j.vetas.append((*oeste, LAGRIMA))
    assert not any(abs(x - oeste[0]) < 5 for x, _y, _t in j.m._leer_vetas(j.ver()) or [])       # con el cartel no se ve
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.lagrima, tope=45)
