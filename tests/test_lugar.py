"""Lugar libre alrededor de la roca: cuadros reales de la Lágrima del 12/12 (sin nombres) y el rodeo con clics."""
import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import lugar
from core import minero as m
from core import vista
from tests.test_minero import comun, de_prueba, lagrima

FIX = Path(__file__).parent / "fixtures"
ROCA = (374, 261)


def _cuadros(nombre):
    tira = cv2.imread(str(FIX / f"lugar_{nombre}.jpg"))
    r = []
    for i in range(8):
        f = np.zeros((600, 800, 3), np.uint8)
        f[180:350, 290:470] = tira[i * 170:(i + 1) * 170]
        r.append(f)
    return r


def _mapa(*gente, roca=(400, 210)):
    """Mapa con alguien moviéndose en cada punto `k` de `gente`."""
    mapa = np.zeros((600, 800), np.uint8)
    for k in gente:
        cv2.circle(mapa, lugar._en(roca, k, lugar.RADIO), 14, 1, -1)
    return mapa


def test_solo_no_cuenta_vecinos_aunque_el_se_mueva():
    puntos = lugar.anillo(lugar.movimiento(_cuadros("solo")), ROCA)
    assert lugar.vecinos(puntos) == 0 and not any(l.ocupado for l in puntos)
    assert puntos[lugar.mi_k(ROCA)].mio


def test_con_seis_alrededor_los_cuenta_y_elige_el_hueco():
    puntos = lugar.anillo(lugar.movimiento(_cuadros("con_seis")), ROCA)
    assert 4 <= lugar.vecinos(puntos) <= 7
    k = lugar.elegir(puntos, lugar.mi_k(ROCA), {lugar.mi_k(ROCA)})
    assert k is not None and not puntos[k].ocupado


def test_caminando_no_se_puede_mirar():
    azar = np.random.default_rng(1)
    assert lugar.movimiento([azar.integers(0, 255, (600, 800, 3), dtype=np.uint8) for _ in range(6)]) is None
    assert lugar.movimiento(_cuadros("solo")[:2]) is None


def test_el_de_al_lado_de_uno_probado_es_el_mismo_lugar():
    puntos = lugar.anillo(_mapa(), (400, 210))
    assert lugar.elegir(puntos, 4, {4}) in (2, 6)
    assert lugar.elegir(puntos, 4, set(range(0, 16, 2))) is None


def test_la_vuelta_va_por_afuera_y_por_el_lado_despejado():
    roca, yo = (400, 210), vista.YO
    ruta = lugar.camino(_mapa(roca=roca), roca, 4, 12)
    assert all(math.hypot(x - roca[0], y - roca[1]) >= 90 for x, y in ruta[:-1])
    mapa = _mapa(roca=roca)
    cv2.circle(mapa, lugar._en(roca, 6, lugar.RODEO), 16, 1, -1)       # alguien parado en la vuelta corta
    ruta = lugar.camino(mapa, roca, 4, 8)
    assert ruta and all(not lugar.ocupado(mapa, p, yo) for p in ruta) and len(ruta) > 4


def _con_gente(j, *gente, roca=(400, 210)):
    """El juego falso ve la roca en `roca` y a `gente` moviéndose alrededor."""
    del_bot = m.Minero
    j.ver = lambda: np.zeros((600, 800, 3), np.uint8)
    j._roca = roca
    def busca(f):
        j._roca = j._roca or roca
        return j._roca
    j._buscar_roca = busca
    j._hay_lugar = lambda f: del_bot._hay_lugar(j, f)
    j._ir_a_otro_lugar = lambda f: del_bot._ir_a_otro_lugar(j, f)
    j._contar_gente = lambda f: j._vecinos
    return lambda cuadros: _mapa(*gente, roca=j._roca)


def test_con_alguien_en_su_lado_da_la_vuelta_y_pica_desde_el_hueco(monkeypatch):
    j = comun()
    monkeypatch.setattr(lugar, "movimiento", _con_gente(j, 4))
    j.hasta(m.REUBICAR)
    assert j.motivos("lugar") == ["ocupado"]
    j.hasta(m.PICAR)
    x = y = 0
    for *_, cx, cy in j.clics:                               # cada clic lleva ahí al personaje, y la cámara lo sigue
        x, y = x + cx - vista.YO[0], y + cy - vista.YO[1]
    fin = (vista.YO[0] + x, vista.YO[1] + y)
    assert abs(math.hypot(fin[0] - 400, fin[1] - 210) - lugar.RADIO) <= 2
    assert math.hypot(fin[0] - 400, fin[1] - 260) >= 34    # lejos del vecino
    assert math.hypot(j._roca[0] - vista.YO[0], j._roca[1] - vista.YO[1]) == pytest.approx(lugar.RADIO, abs=2)


def test_una_de_prueba_sin_ningun_hueco_se_descarta_y_con_hueco_se_entra(monkeypatch):
    j = de_prueba()
    monkeypatch.setattr(lugar, "movimiento", _con_gente(j, *range(16)))
    j.hasta(m.EVALUAR).pasos(0.2)
    assert j.motivos("deja_veta") == ["mucha_gente"]
    for j in (de_prueba(), comun(), lagrima()):
        monkeypatch.setattr(lugar, "movimiento", _con_gente(j, 4, 8, 12))
        j.hasta(m.REUBICAR).hasta(m.PICAR)
        assert j.motivos("deja_veta") == [] and j.clics
    j = lagrima()
    monkeypatch.setattr(lugar, "movimiento", _con_gente(j, 4, 8, 12))
    j.hasta(m.REUBICAR).hasta(m.PICAR)
    assert j.motivos("deja_veta") == [] and j.clics


def test_toda_rodeada_espera_y_vuelve_a_mirar(monkeypatch):
    j = lagrima()
    monkeypatch.setattr(lugar, "movimiento", _con_gente(j, *range(16)))
    j.hasta(m.REUBICAR).pasos(8)
    assert j.estado == m.REUBICAR and j.motivos("reubica").count("sin_lugar") >= 2 and j.clics == []
