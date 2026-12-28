"""El cartel «SALE» tapa el chat (28/12 12:56: las dos cuentas siguieron picando una veta que ya no estaba)."""
import cv2
import numpy as np

from core import aviso_sale
from core.minero import BUSCAR, MINAR
from tests.test_minero import Juego

LAGRIMA = "Veta de Lágrima de Cielo"


def cuadro(con_cartel):
    f = np.full((600, 800, 3), 60, np.uint8)
    if con_cartel:
        t = cv2.imdecode(np.fromfile(str(aviso_sale.RUTA), np.uint8), cv2.IMREAD_COLOR)
        f[410:410 + t.shape[0], 118:118 + t.shape[1]] = t
    return f


def test_encuentra_la_cruz_solo_si_esta_el_cartel():
    assert aviso_sale.cruz(cuadro(True)) == (203, 418)
    assert aviso_sale.cruz(cuadro(False)) is None and aviso_sale.cruz(None) is None and aviso_sale.cruz("cuadro") is None


def picando(se_cierra=True, turno=None):
    j = Juego((505, 500, LAGRIMA))
    j.turno, j.cartel, j.con_turno = turno, False, []
    j._mouse_a_casa = lambda: None
    j.ver = lambda: cuadro(j.cartel)

    def clic(x, y):
        j.clics.append((j.t, x, y))
        if (x, y) == (203, 418) and se_cierra:
            j.cartel = False
    j.clic = clic
    j.hasta(MINAR)
    j.pasos(3)
    j.clics.clear()
    j.cartel = True
    return j


def test_picando_lo_cierra_enseguida_y_sigue_leyendo_el_chat():
    j = picando().pasos(3)
    assert [c[1:] for c in j.clics] == [(203, 418)] and j.estado == MINAR
    j.pasos(1, "nada")
    assert j.estado == BUSCAR


def test_si_no_se_cierra_no_se_queda_haciendo_clic():
    j = picando(se_cierra=False).pasos(20)
    cruces = [c for c in j.clics if c[1:] == (203, 418)]
    assert len(cruces) == 5 and any(n == "aviso" for n, _ in j.eventos)
