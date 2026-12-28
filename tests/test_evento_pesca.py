import pytest

from core import evento_pesca as E
from core import puzzle_pesca as P


def test_abrir_da_pieza_y_suma_intento():
    ev = E.Evento(comunes=2, semilla=1)
    assert ev.abrir("comun") in P.COMUNES and ev.cantidad == 1 and ev.comunes == 1
    with pytest.raises(E.JugadaInvalida):
        ev.abrir("comun")                                   # ya hay una pieza en la mano
    ev.descartar()
    assert ev.descartes == 1 and ev.cantidad == 1          # descartar también cuenta como intento


def test_sin_cajas_no_abre():
    ev = E.Evento(comunes=0, lujo=0)
    for caja in ("comun", "lujo"):
        with pytest.raises(E.JugadaInvalida):
            ev.abrir(caja)


def test_la_de_lujo_es_siempre_3x2():
    ev = E.Evento(comunes=0, lujo=1)
    assert ev.abrir("lujo") == "lujo"
    ev.poner(3, 0)
    assert ev.tablero == P.desde_celdas([[c, f] for f in (0, 1) for c in (3, 4, 5)])


def test_no_deja_poner_fuera_ni_encima():
    ev = E.Evento(comunes=0, lujo=2)
    ev.abrir("lujo")
    with pytest.raises(E.JugadaInvalida):
        ev.poner(4, 0)                                      # 3 de ancho desde la columna 4 se sale
    ev.poner(0, 0)
    ev.abrir("lujo")
    with pytest.raises(E.JugadaInvalida):
        ev.poner(2, 1)                                      # pisa la columna 2, fila 1


def test_tablero_lleno_da_cofre_y_empieza_otro():
    ev = E.Evento(comunes=0, lujo=4)
    for c, f in ((0, 0), (3, 0), (0, 2)):
        ev.abrir("lujo")
        assert ev.poner(c, f) is None
    ev.abrir("lujo")
    assert ev.poner(3, 2) == {"intentos": 4, "rerolls": 0, "cofre": "grande"}
    assert ev.tablero == 0 and ev.cantidad == 0


def test_cofre_por_intentos():
    assert [E.tipo_cofre(n) for n in (10, 11, 24, 25)] == ["grande", "mediano", "mediano", "chico"]


def test_partida_entera_cierra_las_cuentas():
    ev = E.Evento(comunes=40, semilla=3)
    r = E.jugar(ev, E.Jugador())
    assert sum(r["salidas"].values()) == 40                # se abrieron todas las cajas
    assert sum(r["intentos"]) + r["sin_terminar"]["intentos"] == 40
    assert r["tableros"] >= 1 and r["aperturas"] == sum(E.APERTURAS[t] * n for t, n in r["cofres"].items())


def test_la_de_lujo_se_usa_si_cierra_el_tablero_y_al_final():
    j = E.Jugador()
    hueco = P.LLENO & ~P.desde_celdas([[c, f] for f in (2, 3) for c in (0, 1, 2)])
    assert j.caja(hueco, cantidad=8, comunes=50, lujo=1) == "lujo"
    assert j.caja(0, cantidad=0, comunes=0, lujo=1) == "lujo"
    assert j.caja(0, cantidad=0, comunes=0, lujo=0) is None
    lleno_sin_lugar = P.LLENO & ~P.bit(0, 0)
    assert j.caja(lleno_sin_lugar, cantidad=5, comunes=10, lujo=3) == "comun"


def test_cuenta_rerolls_por_tablero():
    ev = E.Evento(comunes=0, lujo=5)
    ev.abrir("lujo"); ev.descartar()
    for c, f in ((0, 0), (3, 0), (0, 2), (3, 2)):
        ev.abrir("lujo"); cofre = ev.poner(c, f)
    assert cofre == {"intentos": 5, "rerolls": 1, "cofre": "grande"}
    r = E.contar([{"intentos": 5, "rerolls": 1}, {"intentos": 12, "rerolls": 0}])
    assert r["sin_rerolls"] == 1 and r["cofres"] == {"grande": 1, "mediano": 1, "chico": 0} and r["aperturas_por_tablero"] == 2.5
