"""Mirar lo que lleva puesto, pieza por pieza, sin hacer clic en ninguna (Mateo, 31/12)."""
import contextlib

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from core import ventanas as V

EQUIPO, INVENTARIO = (640, 8), (640, 196)


class Juego:
    """La I abre y cierra las dos ventanas; la cruz cierra solo la de arriba."""
    def __init__(self, equipo, inventario, sorda=False):
        self.equipo, self.inventario, self.sorda, self.mouse, self.clics, self.posadas = equipo, inventario, sorda, None, [], []

    def foto(self):
        f = np.zeros((600, 800, 3), np.uint8)
        for abierta, nombre, (x, y) in ((self.equipo, "equipamiento", EQUIPO), (self.inventario, "inventario", INVENTARIO)):
            if abierta:
                t = V._plantilla(nombre)
                f[y:y + t.shape[0], x:x + t.shape[1]] = t
        return f

    def tecla(self, t):
        assert t == "i"
        if not self.sorda:
            abrir = not (self.equipo or self.inventario)
            self.equipo = self.inventario = abrir

    def clic(self, x, y):
        self.clics.append((x, y))
        self.equipo = False
        return True


@pytest.fixture
def armar(monkeypatch):
    def _armar(j):
        rev = type("R", (), {"traer_juego": lambda s: True, "a_pantalla": lambda s, x, y: (x + 1000, y)})()
        vig = type("V", (), {"capture": type("C", (), {"capture": staticmethod(j.foto)})(), "reviver": lambda s: rev})()
        bot = auto.Bot(send_keys=False, vigia=vig)
        bot.tocar, bot._clic_menu, bot.turno_prestado = j.tecla, j.clic, lambda: contextlib.nullcontext(True)
        monkeypatch.setattr(auto, "game_focused", lambda: True)
        monkeypatch.setattr(auto.time, "sleep", lambda s: None)
        monkeypatch.setattr("auto_m2.mouse.mover", lambda x, y, *a, **k: j.posadas.append((x - 1000, y)))
        return bot
    return _armar


@pytest.mark.parametrize("equipo, inventario", [(False, True), (False, False), (True, True)])
def test_se_posa_en_cada_casilla_y_deja_el_inventario_como_estaba(armar, tmp_path, equipo, inventario):
    j = Juego(equipo, inventario)
    armar(j).ver_equipo(str(tmp_path / "equipo"))
    assert j.posadas == [(EQUIPO[0] + x, EQUIPO[1] + y) for x, y in V.EQUIPO] and len(j.posadas) == 16
    assert len(list((tmp_path / "equipo").glob("pieza_*.png"))) == 16
    assert not j.equipo and j.inventario is inventario
    assert j.clics == [(EQUIPO[0] + V.CRUZ["equipamiento"][0], EQUIPO[1] + V.CRUZ["equipamiento"][1])]      # un solo clic: la cruz


def test_si_no_se_abre_lo_dice_y_no_hace_clic(armar, tmp_path):
    j = Juego(False, True, sorda=True)
    with pytest.raises(RuntimeError, match="no se abrió"):
        armar(j).ver_equipo(str(tmp_path))
    assert not j.clics and not j.posadas and j.inventario


def test_la_orden_existe(armar):
    assert "ver_equipo" in armar(Juego(False, False)).manejadores_de_control()
