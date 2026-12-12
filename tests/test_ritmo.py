"""Ritmo de la sesión: tiempos variables, clics repartidos y descansos que una Lágrima corta."""
import math
import random

from core.minero import BUSCAR, MINAR
from core.ritmo import Ritmo
from tests.test_minero import comun
from tests.test_minero_camina import EBANO, LAGRIMA, Templo


def test_los_tiempos_varian_pero_no_se_van():
    r = Ritmo(random.Random(1))
    t = [r.entre_intentos() for _ in range(2000)]
    assert 0.7 < sum(t) / len(t) < 1.3 and max(t) <= 6.0 and min(t) > 0.05      # 1 s cada 20 de picar: un 5 %
    assert len({round(x, 2) for x in t}) > 100
    assert all(0.1 < r.reaccion() <= 4.0 for _ in range(500))
    clics = [r.clic((400, 300)) for _ in range(300)]
    assert len(set(clics)) > 50 and all(math.hypot(x - 400, y - 300) <= 7.1 for x, y in clics)


def test_descansa_despues_del_turno_y_esperar_ya_es_descansar():
    r = Ritmo(random.Random(1), turno=1000, descanso=(100, 100), ocio=300)
    for t in range(0, 1300, 10):
        r.trabaja(t)
    assert r.toca_descanso(1300) and not r.toca_descanso(1301)
    assert r.descansando(1390) and not r.descansando(1401)
    r = Ritmo(random.Random(1), turno=1000, ocio=300)
    for t in [*range(0, 700, 10), *range(1100, 1700, 10)]:             # una oleada, 400 s de espera y otra
        r.trabaja(t)
    assert not r.toca_descanso(1700)
    assert not Ritmo(turno=0).toca_descanso(1e9)


def test_entre_un_intento_y_el_siguiente_hay_una_pausa():
    j = comun(ritmo=True).minando()
    clics, t = len(j.clics), j.t
    j.pasos(0.1, "puntos")
    while len(j.clics) == clics:
        assert j.t < t + 8
        j.pasos(0.1)
    assert j.t - t >= 0.15


def _descansando(monkeypatch, *vetas):
    j = Templo(monkeypatch, (161, 849), *vetas, ritmo=True)
    j.m.ritmo.hasta = j.t + 60
    return j


def test_descansando_una_comun_espera_y_una_lagrima_no(monkeypatch):
    j = _descansando(monkeypatch, (200, 849, EBANO))
    while j.t < 55:
        j.m.paso()
        j.dormir(0.1)
    assert j.m.estado == BUSCAR and not j.clics
    j.hasta(lambda: j.m.estado == MINAR)
    j = _descansando(monkeypatch, (200, 849, LAGRIMA))
    j.hasta(lambda: j.m.estado == MINAR, tope=45)
