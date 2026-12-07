import math

from core.camino import Camino
from core.explorador import Explorador, interior_encerrado, puntos_de_barrido
from core.mapa import Mapa
from tests.test_camino import Mundo


def mapa_con_anillo(x0=100, y0=800, x1=160, y1=848, hueco=False):
    m = Mapa("t")
    for x in range(x0, x1 + 1, 2):
        for y in (y0, y1):
            m.visitar(x, y)
    for y in range(y0, y1 + 1, 2):
        for x in (x0, x1):
            m.visitar(x, y)
    if hueco:
        for y in range(y0, y0 + 24, 2):
            m.celdas.pop((x0 // 4, y // 4), None)
    return m


def test_el_interior_sale_de_lo_que_encierra_el_anillo():
    celdas, fuga = interior_encerrado(mapa_con_anillo())
    assert not fuga and len(celdas) > 100
    assert all(100 < c[0] * 4 + 2 < 160 and 800 < c[1] * 4 + 2 < 848 for c in celdas)


def test_un_anillo_con_hueco_se_detecta_como_fuga():
    _, fuga = interior_encerrado(mapa_con_anillo(hueco=True))
    assert fuga


def test_el_barrido_alterna_el_sentido_de_cada_carril():
    celdas = [(cx, cy) for cy in range(0, 8) for cx in range(0, 10)]
    pts = puntos_de_barrido(celdas, 4)
    por_y = {}
    for x, y in pts:
        por_y.setdefault(y, []).append(x)
    carriles = [v for _, v in sorted(por_y.items())]
    assert carriles[0] == sorted(carriles[0]) and carriles[1] == sorted(carriles[1], reverse=True)


def test_el_explorador_recorre_el_interior_en_un_mundo_simulado():
    mapa = mapa_con_anillo()
    m = Mundo(pos=(104, 804), rumbo=0)
    c = Camino(m.leer, m.apretar, m.soltar, mapa, m.dormir, m.reloj, avisar=lambda s: None)
    assert c.calibrar()
    e = Explorador(c, mapa, avisar=lambda s: None)
    assert e.correr() == "completo"
    resto, _ = interior_encerrado(mapa)
    # lo que quedó sin pisar tiene que estar a una celda de algo pisado (carriles cada 2 celdas)
    sueltas = [c for c in resto if all(mapa.celdas.get(v) != "p" for v in
                                       ((c[0], c[1] - 1), (c[0], c[1] + 1), (c[0] - 1, c[1]), (c[0] + 1, c[1])))]
    assert len(sueltas) <= len(resto) * 0.15, (len(sueltas), len(resto))
    assert not m.teclas


def test_aborta_si_se_lo_piden():
    mapa = mapa_con_anillo()
    m = Mundo(pos=(104, 804), rumbo=0)
    c = Camino(m.leer, m.apretar, m.soltar, mapa, m.dormir, m.reloj, avisar=lambda s: None)
    c.calibrar()
    e = Explorador(c, mapa, avisar=lambda s: None, abortar=lambda: m.t > 30)
    assert e.correr() == "abortado"
