"""Trabado contra otro jugador sin llegar a la roca (Mateo, 12/12): cuadros reales del Ébano de las 21:06 y un juego simulado."""
import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import lugar, vetas, vista
from core.minero import MINAR
from tests.test_lugar import _mapa
from tests.test_minero import comun
from tests.test_minero_al_lado import Juego

FIX = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("cual, sin_alcance", [("trabado", True), ("picando", False)])
def test_distingue_correr_contra_alguien_de_picar(cual, sin_alcance):
    f = np.zeros((600, 800, 3), np.uint8)
    f[200:360, 320:560] = cv2.imread(str(FIX / f"alcance_{cual}.png"))
    assert comun()._sin_alcance(f) is sin_alcance


class Atascado(Juego):
    """La roca está fija en el mundo y la cámara sigue al personaje. `gente`: cuerpos que no se pueden atravesar."""
    CUERPO = 25

    def __init__(self, gente, desde=(-110, 25), **kw):
        self.yo, self.gente, self.elegida, self.llego, self.piso = desde, list(gente), False, False, []
        super().__init__(["satisfactoria", "nada"], roca=self._px(), **kw)

    def _px(self):
        return round(vista.YO[0] - self.yo[0]), round(vista.YO[1] - self.yo[1])

    def _va(self, destino, frena):
        """Camina derecho hasta quedar a `frena` px del destino o chocar con alguien."""
        for _ in range(400):
            dx, dy = destino[0] - self.yo[0], destino[1] - self.yo[1]
            d = math.hypot(dx, dy)
            if d <= max(frena, 1):
                return True
            p = self.yo[0] + dx / d, self.yo[1] + dy / d
            if any(math.hypot(p[0] - x, p[1] - y) < self.CUERPO and math.hypot(p[0] - x, p[1] - y) < math.hypot(self.yo[0] - x, self.yo[1] - y)
                   for x, y in self.gente):
                return False
            self.yo = p
        return False

    def clic(self, x, y):
        self.mouse = (x, y)
        self.clics.append((round(self.t, 1), x, y))
        self.minando_hasta = None
        if self.sobre_la_roca():
            self.elegida, self.llego = True, self._va((0, 0), 50)
            if self.llego:
                self.minando_hasta = self.t + self.tarda
        else:
            self.piso.append((x, y))
            self.llego = self.elegida = False
            self._va((self.yo[0] + x - vista.YO[0], self.yo[1] + y - vista.YO[1]), 0)
        if self.roca:
            self.roca = self._px()

    def ver(self):
        f = super().ver()
        if self.elegida and self.roca:
            if not self.sobre_la_roca():                   # con el mouse encima va el cartel
                cv2.circle(f, self.roca, 22, (40, 60, 250), 3)
            if not self.llego:                             # corre en el lugar: mueve las piernas como si picara
                cv2.circle(f, (400 + [-18, 0, 18, 0][int(self.t * 9) % 4], 312), 9, (60, 60, 60), -1)
        return f


def _en(k, r=50):
    return lugar._en((0, 0), k, r)


@pytest.mark.parametrize("gente", [[_en(7.5)], [_en(7.5), _en(5.5)], [_en(7.5), _en(9.5)]])
def test_trabado_prueba_al_costado_de_a_poco_y_llega(gente, monkeypatch):
    j = Atascado(gente)
    monkeypatch.setattr(lugar, "movimiento", lambda c: _mapa(*[round(math.atan2(y, x) * 16 / (2 * math.pi)) % 16 for x, y in gente], roca=j._px()))
    j.correr()
    pasitos = [e for e in j.eventos if e[1] == "pasito"]
    assert 1 <= len(pasitos) <= j.m.cfg.max_pasitos and j.de("chat")
    assert all(math.hypot(x - vista.YO[0], y - vista.YO[1]) <= 60 for x, y in j.piso)        # moviéndose muy poco
    assert any(e[1] == "chat" and e[2]["mensaje"] == "satisfactoria" for e in j.eventos)
    assert next(t for t, n, d in j.eventos if n == "chat") - pasitos[0][0] <= 45


def test_sin_nadie_en_el_medio_no_da_pasitos():
    j = Atascado([])
    j.correr()
    assert j.de("chat") and not j.de("pasito") and not j.piso


def test_un_vecino_que_se_queda_quieto_sigue_contando(monkeypatch):
    j = comun()
    roca, gente = (400, 250), [(7,)]
    j._roca, j._buscar_roca = roca, lambda f: roca
    monkeypatch.setattr(lugar, "movimiento", lambda c: _mapa(*gente[0], roca=roca))
    f = np.zeros((600, 800, 3), np.uint8)
    assert j._alrededor(f)[1][7].ocupado
    gente[0] = ()
    assert j._alrededor(f)[1][7].ocupado
    j.dormir(20)
    assert not j._alrededor(f)[1][7].ocupado


def test_si_el_paso_no_lo_movio_prueba_el_otro_lado_enseguida(monkeypatch):
    # 15/12 07:55: tres pasos a la izquierda sin moverse (un jugador y un bicho tapaban); recién al cuarto probó la derecha
    j = comun()
    monkeypatch.setattr(j, "_alrededor", lambda f: None)
    clics = []
    monkeypatch.setattr(j, "clic", lambda x, y: clics.append((x, y)))
    f = np.zeros((600, 800, 3), np.uint8)
    cv2.circle(f, (333, 268), 22, (40, 60, 250), 3)                   # la roca, siempre en el mismo lugar: no se movió
    assert vetas.aros(f, radio=j.cfg.radio_roca)
    j._roca = None
    assert j._hacerse_a_un_lado(f) and j._hacerse_a_un_lado(f)
    lados = [x > vista.YO[0] for x, y in clics]
    assert lados[0] != lados[1]                                       # el segundo paso ya va para el otro lado
    j._hacerse_a_un_lado(f)
    assert [x > vista.YO[0] for x, y in clics][2] == lados[1]         # y no vuelve a cambiar
