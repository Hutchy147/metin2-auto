"""Las rutas se abren de los carruseles sin dar una vuelta larga (Mateo, 12/12). Con el mapa real."""
import pytest

from core.caminante import Caminante, largo
from core.minero import MINAR
from tests.test_minero_camina import EBANO, LAGRIMA, MAPA, Mapa, Templo

MEDIO = (161, 849)


def _caminante():
    return Caminante(ver=lambda: None, apretar=lambda k: None, soltar=lambda k: None, mapa=Mapa.cargar(MAPA), dormir=lambda s: None, reloj=lambda: 0.0)


@pytest.mark.parametrize("a, b", [(MEDIO, (227, 828)), (MEDIO, (95, 834)), (MEDIO, (109, 812)), (MEDIO, (186, 798)), ((218, 854), (106, 788))])
def test_se_aleja_del_carrusel_sin_dar_una_vuelta_larga(a, b):
    c = _caminante().camino
    zonas, c.alejarse = c.alejarse, ()
    antes = c._trazar(a, b)
    c.alejarse = zonas
    ahora = c._trazar(a, b)
    cerca = lambda r: min(c._cerca_en(x, y) for x, y in zip([a] + r, r))
    assert cerca(ahora) > cerca(antes) and cerca(ahora) >= 8
    assert largo([a] + ahora) <= largo([a] + antes) * 1.15 + 4


def test_a_una_veta_pegada_al_carrusel_igual_va():
    c = _caminante().camino
    ruta = c._trazar(MEDIO, (210, 827))
    assert ruta and ruta[-1] == (210, 827)


def test_bajo_el_techo_no_y_en_la_orilla_si():
    cam = _caminante()
    for p in ((195, 825), (131, 824)):                     # la Lágrima de las 22:01 y el Ébano de la tarde
        assert cam.bajo_techo(p)
    for p in ((204, 817), (200, 816), (213, 826), (161, 849)):      # estas se pican desde afuera
        assert not cam.bajo_techo(p)


def test_una_lagrima_adentro_del_carrusel_no_se_elige_aunque_haya_una_esquina_libre(monkeypatch):
    j = Templo(monkeypatch, MEDIO, (195, 825, LAGRIMA), (235, 846, EBANO))
    j.hasta(lambda: j.m.estado == MINAR)
    assert j.m.veta.tipo == EBANO
