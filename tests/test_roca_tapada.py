"""28/12, dos cuentas: paradas al lado de la Lágrima sin encontrar la roca (un árbol encima, o pegada al personaje)."""
import math

import numpy as np
import pytest

from core import minero as m
from core import vista
from core.minero import Config, Minero, Veta

LAGRIMA = "Veta de Lágrima de Cielo"


def parado(monkeypatch, pos, veta, roca=None, arriba=None, aros=(), piques=0):
    """Un Minero de verdad mirando un cuadro donde no se distingue nada; el cartel sale solo con el mouse a menos de 20 px de `roca`."""
    mouse, puntos = [(0, 0)], []

    def seguir(x, y):
        mouse[0] = (x, y)
        puntos.append((x, y))
    monkeypatch.setattr(m.vetas, "leer_nombre", lambda f, p: LAGRIMA if roca and math.dist(p, roca) <= 20 else None)
    monkeypatch.setattr(m.vetas, "candidatas_roca", lambda f, radio: [])
    monkeypatch.setattr(m.vetas, "aros", lambda f, radio: list(aros))
    monkeypatch.setattr(m.detector_rocas, "detectar", lambda f: [])
    eventos = []
    j = Minero(ver=lambda: np.zeros((600, 800, 3), np.uint8), clic=lambda x, y: None, clic_der=lambda x, y: None, tecla=lambda k: None,
               parado=lambda: False, dormir=lambda s: None, reloj=lambda: 0.0, seguir=seguir, config=Config(),
               evento=lambda n, **d: eventos.append((n, d)))
    v = Veta("v", *veta, LAGRIMA, 0.0, 0.0)
    v.piques = piques
    j.vetas, j.veta, j.posicion, j._arriba, j.puntos, j.eventos = [v], v, pos, arriba, puntos, eventos
    return j


def en_pantalla(pos, veta, arriba, u=31.0):
    dx, dy = veta[0] - pos[0], veta[1] - pos[1]
    return (vista.YO[0] + u * (-dx * math.sin(arriba) + dy * math.cos(arriba)), vista.YO[1] - u * (dx * math.cos(arriba) + dy * math.sin(arriba)))


def test_caminando_hacia_la_veta_queda_arriba_en_la_pantalla():
    x, y = en_pantalla((100, 800), (104, 800), 0.0)         # camina al este y la veta está al este
    assert round(x) == vista.YO[0] and y < vista.YO[1]
    x, y = en_pantalla((100, 800), (100, 804), 0.0)         # al sur, yendo al este: a la derecha
    assert x > vista.YO[0] and round(y) == vista.YO[1]


@pytest.mark.parametrize("arriba", [0.0, 0.9, 2.3, -1.8, 3.1])
def test_tapada_por_el_arbol_la_encuentra_enseguida_si_sabe_para_que_lado_mira(monkeypatch, arriba):
    pos, veta = (93, 812), (90, 810)
    j = parado(monkeypatch, pos, veta, roca=en_pantalla(pos, veta, arriba), arriba=arriba)
    p = j._buscar_roca(j.ver())
    assert p and math.dist(p, en_pantalla(pos, veta, arriba)) <= 20 and len(j.puntos) == 1
    assert j.eventos[-1][0] == "roca_prevista"


@pytest.mark.parametrize("grados", range(0, 360, 30))
def test_sin_saber_el_lado_da_la_vuelta_en_dos_veces(monkeypatch, grados):
    a = math.radians(grados)
    d = math.hypot(3, 2) * 31
    j = parado(monkeypatch, (93, 812), (90, 810), roca=(vista.YO[0] + d * math.cos(a), vista.YO[1] + d * math.sin(a)))
    assert j._buscar_roca(j.ver()) or j._buscar_roca(j.ver())


@pytest.mark.parametrize("roca", [(394, 280), (430, 300), (400, 340), (365, 330)])
def test_pegada_al_personaje_tambien(monkeypatch, roca):
    """La chamana en (91, 810), a 1 u: el buscador descartaba todo lo que está a menos de 30 px."""
    j = parado(monkeypatch, (91, 810), (90, 810), roca=roca)
    assert j._buscar_roca(j.ver()) or j._buscar_roca(j.ver())


def test_lejos_no_pasa_el_mouse_a_ciegas(monkeypatch):
    j = parado(monkeypatch, (100, 830), (90, 810))
    assert j._buscar_roca(j.ver()) is None and len(j.puntos) == 1          # solo vuelve a la flecha


def test_si_ya_la_picaba_y_sigue_elegida_vuelve_a_hacer_clic(monkeypatch):
    j = parado(monkeypatch, (90, 811), (90, 810), aros=[(395, 275)], piques=1)
    assert j._buscar_roca(j.ver()) == (395, 275)
    j = parado(monkeypatch, (90, 811), (90, 810), aros=[(395, 275)], piques=0)
    assert j._buscar_roca(j.ver()) is None                  # sin haberla picado, ese aro puede ser de un mob
