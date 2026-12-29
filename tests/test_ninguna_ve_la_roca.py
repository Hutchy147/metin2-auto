"""29/12 13:33: la Lágrima se agotó y las dos cuentas se pasaron el mouse más de dos minutos buscándola, seis veces cada una."""
import os

import cv2
import numpy as np

from core.minero import BUSCAR, MINAR, PICAR
from core.tablero import RECIENTE, SE_FUE, Tablero
from tests.test_minero import lagrima


def dos(tmp_path):
    t = [1000.0]
    return t, Tablero(str(tmp_path), reloj=lambda: t[0]), Tablero(str(tmp_path), reloj=lambda: t[0])


def test_cada_cuenta_sabe_cuantas_veces_no_la_vio_la_otra(tmp_path):
    t, a, b = dos(tmp_path)
    assert a.sin_verla("lider", 1, 173, 826, 1) == 0
    assert b.sin_verla("segunda", 1, 173, 827, 1) == 1     # la misma veta, leída con una unidad de diferencia
    assert a.sin_verla("lider", 1, 173, 826, 2) == 1
    assert b.sin_verla("segunda", 2, 173, 827, 1) == 0     # otro canal
    assert b.sin_verla("segunda", 1, 212, 861, 1) == 0     # otra veta
    t[0] += RECIENTE + 1
    assert b.sin_verla("segunda", 1, 173, 827, 1) == 0     # viejo
    assert a.sin_verla("lider", None, 173, 826, 1) == 0


def test_un_archivo_roto_de_la_otra_no_molesta(tmp_path):
    _t, a, _b = dos(tmp_path)
    (tmp_path / "sin_roca_segunda.json").write_text("{", encoding="utf-8")
    assert a.sin_verla("lider", 1, 173, 826, 1) == 0


def sola(otra):
    """Una Lágrima que ya picó y que desaparece; `otra` es lo que dice la segunda cuenta."""
    j, dicho = lagrima(), []
    j.sin_verla = lambda v, n: dicho.append(n) or otra
    j.hasta(MINAR)
    j.roca = None
    return j, dicho


def veces(j):
    j._entrar(PICAR, "test")
    fin = j.t + 120
    while j.estado != BUSCAR and j.t < fin:
        j.pasos(j.cfg.cada)
    assert j.estado == BUSCAR
    return [m for m, _d in j.casos].count("sin_roca")


def test_si_ninguna_la_ve_alcanza_con_dos_veces_cada_una():
    j, dicho = sola(otra=2)
    assert veces(j) == 2 and dicho == [0, 1, 2, SE_FUE]
    assert j.motivos("deja_veta") == ["desaparecio"]


def test_si_la_otra_ya_la_dejo_alcanza_con_una():
    assert veces(sola(otra=SE_FUE)[0]) == 1


def test_si_la_otra_la_esta_picando_se_insiste_como_antes():
    assert veces(sola(otra=0)[0]) == 6


def test_nada_para_extraer_tambien_le_avisa_a_la_otra():
    j, dicho = sola(otra=0)
    j.pasos(1, "nada")
    assert dicho[-1] == SE_FUE


def test_lejos_de_la_veta_no_la_da_por_ida_por_lo_que_diga_la_otra():
    j, _d = sola(otra=SE_FUE)
    j.pos, j.posicion, j._sin_roca = (520, 500), (520, 500), 1
    j.distancia = lambda v: 15.0
    j.veta.en_pantalla = False
    assert not j._sin_roca_salida(True) and j.veta is not None


def test_cierra_el_inventario_que_quedo_abierto():
    """La líder minó cinco minutos con el inventario abierto: el título de equipamiento no estaba y nadie lo cerraba."""
    f = cv2.imread(os.path.join(os.path.dirname(__file__), "datos", "inventario_abierto.png")).copy()
    f[:190, 600:] = 0                                      # la ventana de equipamiento, ya cerrada
    j = lagrima()
    j.pasos(1)
    clics = len(j.clics)
    assert j._cerrar_inventario(f) and [c[1:] for c in j.clics[clics:]] == [(782, 205)]
    assert not j._cerrar_inventario(np.zeros((600, 800, 3), np.uint8))


def test_mientras_se_cuenta_la_lagrima_no_se_lo_cierra():
    j, vistos = lagrima(), []
    j._cerrar_inventario = lambda f: vistos.append(1) or False
    j.pausar_ventana(40.0)
    j.pasos(10)
    assert not vistos
    j.pausar_ventana(0.0)
    j._ventana_mirada = float("-inf")
    j.pasos(1)
    assert vistos
