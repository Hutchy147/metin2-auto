"""Las rutas se abren de los carruseles sin dar una vuelta larga (Mateo, 12/12). Con el mapa real."""
import pytest

from core.caminante import Caminante, largo
from tests.test_minero_camina import MAPA, Mapa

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
