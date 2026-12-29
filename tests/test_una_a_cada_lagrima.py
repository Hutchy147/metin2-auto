"""Dos Lágrimas en el mismo canal: una cuenta a cada una; si una veta se termina, se mueve solo la que estaba ahí (Mateo, 29/12)."""
import time

import pytest

from core.minero import MINAR
from core.tablero import VOY, Tablero, destino
from tests.test_pareja import LAGRIMA, TurnoFalso, hasta, minero, segunda

CERCA, LEJOS = (505, 500, LAGRIMA), (530, 500, LAGRIMA)


def en(j):
    return j.veta and (j.veta.x, j.veta.y)


# -- el tablero --------------------------------------------------------------------------------------------

def test_la_segunda_va_primero_a_la_otra_y_despues_a_la_de_la_lider(tmp_path):
    a = Tablero(str(tmp_path))
    n = a.publicar(3, 104, 851, LAGRIMA, (105, 816, LAGRIMA))
    t = a.vigente()
    assert destino(t, []) == (105, 816, LAGRIMA)
    assert destino(t, [(3, 106, 815)]) == (104, 851, LAGRIMA)       # la misma, leída con un poco de diferencia
    assert destino(t, [(3, 105, 816), (3, 104, 851)]) is None
    assert destino(t, [(4, 105, 816)]) == (105, 816, LAGRIMA)       # la de otro canal no cuenta
    assert a.publicar(3, 104, 851, LAGRIMA) == n and destino(a.vigente(), []) == (104, 851, LAGRIMA)      # la otra ya no está


def test_cada_una_sabe_a_cual_va_la_otra(tmp_path):
    t = [1000.0]
    a, b = Tablero(str(tmp_path), lambda: t[0]), Tablero(str(tmp_path), lambda: t[0])
    a.voy("lider", 3, 104, 851)
    assert b.de_la_otra("segunda", 3, 105, 850) and not b.de_la_otra("segunda", 3, 105, 816) and not b.de_la_otra("segunda", 4, 104, 851)
    assert not a.de_la_otra("lider", 3, 104, 851)                   # la mía no es de la otra
    a.voy("lider", 3, None, None)
    assert not b.de_la_otra("segunda", 3, 104, 851)
    a.voy("lider", 3, 104, 851)
    t[0] += VOY + 1                                                 # se colgó o se cerró: no la reserva para siempre
    assert not b.de_la_otra("segunda", 3, 104, 851)


# -- el minero ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ocupada, va", [(None, 505), (505, 530), (530, 505)])
def test_elige_la_que_la_otra_no_esta_picando(ocupada, va):
    j = minero(TurnoFalso())
    j.puntos, j.de_la_otra = [CERCA, LEJOS], lambda v: v.x == ocupada
    j.pasos(3)
    assert en(j)[0] == va


def test_con_una_sola_van_las_dos():
    j = minero(TurnoFalso())
    j.de_la_otra = lambda v: True
    j.hasta(MINAR)
    assert en(j) == (505, 500)


def test_se_agota_la_suya_y_va_a_la_de_la_otra():
    j = minero(TurnoFalso())
    j.puntos, j.de_la_otra = [CERCA, LEJOS], lambda v: v.x == 530
    j.hasta(MINAR)
    assert en(j) == (505, 500) and (j.otra_lagrima().x, j.otra_lagrima().y) == (530, 500)
    j.puntos = [LEJOS]
    j.pasos(3, "nada")
    assert en(j) == (530, 500) and j.otra_lagrima() is None


def test_la_que_sigue_picando_no_se_mueve_cuando_llega_la_otra():
    j = minero(TurnoFalso())
    j.puntos = [CERCA, LEJOS]
    j.hasta(MINAR)
    j.puntos, j.de_la_otra = [CERCA], lambda v: True                # se terminó la lejos y la otra cuenta viene a esta
    j.pasos(10)
    assert en(j) == (505, 500)


# -- el bucle de la segunda ----------------------------------------------------------------------------------

def _minas(s):
    return [x[1] for x in s.hizo if x[0] == "mina"]


def test_la_segunda_termina_la_suya_y_acompana_a_la_lider(monkeypatch, tmp_path):
    s = segunda(monkeypatch, tmp_path)
    s.tablero.publicar(3, 104, 851, LAGRIMA, (105, 816, LAGRIMA))
    s.hilo.start()
    hasta(lambda: len(_minas(s)) == 2)
    s.run.stop.wait(0.1)
    s.run.stop.set()
    s.hilo.join(3)
    assert _minas(s) == [(105, 816), (104, 851)] and s.hizo[0] == ("canal", 3) and s.hizo.count(("canal", 3)) == 1


def test_la_lider_se_pasa_a_la_de_la_segunda_y_no_la_hace_volver(monkeypatch, tmp_path):
    """La líder terminó la suya y anotó la otra con un número nuevo; cuando la segunda la agota, no tiene que ir otra vez."""
    s = segunda(monkeypatch, tmp_path)
    s.tablero.publicar(3, 104, 851, LAGRIMA, (105, 816, LAGRIMA))
    minar = s.bot._mineria_loop

    def y_mientras(run, objetivo=None):
        s.tablero.cerrar()
        s.tablero.publicar(3, 105, 816, LAGRIMA)
        return minar(run, objetivo=objetivo)
    monkeypatch.setattr(s.bot, "_mineria_loop", y_mientras)
    s.hilo.start()
    hasta(lambda: _minas(s))
    time.sleep(0.3)
    s.run.stop.set()
    s.hilo.join(3)
    assert _minas(s) == [(105, 816)]


def test_si_en_la_misma_salida_termino_las_dos_no_vuelve(monkeypatch, tmp_path):
    s = segunda(monkeypatch, tmp_path)
    s.tablero.publicar(3, 104, 851, LAGRIMA, (105, 816, LAGRIMA))
    minar = s.bot._mineria_loop

    def las_dos(run, objetivo=None):
        s.bot._dejadas += [(105, 816), (104, 851)]
        return minar(run, objetivo=objetivo)
    monkeypatch.setattr(s.bot, "_mineria_loop", las_dos)
    s.hilo.start()
    hasta(lambda: _minas(s))
    time.sleep(0.3)
    s.run.stop.set()
    s.hilo.join(3)
    assert _minas(s) == [(105, 816)]
