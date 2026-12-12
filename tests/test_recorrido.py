"""Recorrer los canales buscando una Lágrima (reglas de Mateo, 12/12) y el cambiador rescatado."""
from pathlib import Path

import cv2
import pytest

from core import cambio_canal as cc
from core.minero import MINAR
from core.recorrido import COSECHAR, ESPERAR, Recorrido
from tests.test_minero_camina import CRISTAL, EBANO, LAGRIMA, Templo

DIAMANTE = "Veta de Diamante"
F = Path(__file__).parent / "fixtures" / "canal"
IM = {n: cv2.imread(str(F / f"{n}.png")) for n in ("menu", "servidores", "personajes", "mundo_con_menu", "lleno")}


class Canales:
    """Un templo por canal: `hay[n]` son sus vetas."""

    def __init__(self, monkeypatch, hay, canal=1, falla=()):
        self.hay, self.canal, self.falla, self.viajes = {n: list(hay.get(n, [])) for n in range(1, 7)}, canal, set(falla), []
        j = self.j = Templo(monkeypatch, (161, 849), cambia_canal=True, mirar_canal=1.0)
        j.vetas = self.hay[canal]
        from core.recorrido import Recorrido
        j.m.recorrido, j.m.cambiar = Recorrido(), self.cambiar
        j.m._leer_canal = lambda f: self.canal

    def cambiar(self, n):
        self.viajes.append(n)
        self.j.dormir(35)
        if n in self.falla:
            return None
        self.canal, self.j.vetas = n, self.hay[n]
        return n

    def corre(self, s):
        fin = self.j.t + s
        while self.j.t < fin:
            self.j.m.paso()
            self.j.dormir(0.1)

    def termina(self):
        """La veta que pica se agota."""
        v = self.j.m.veta
        self.hay[self.canal][:] = [o for o in self.hay[self.canal] if (o[0], o[1]) != (v.x, v.y)]
        self.j.entra = ["nada"]


def test_frena_en_el_primer_canal_con_una_lagrima(monkeypatch):
    c = Canales(monkeypatch, {1: [(200, 849, EBANO)], 3: [(200, 849, LAGRIMA)], 5: [(200, 849, LAGRIMA)]})
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=300)
    assert c.viajes == [2, 3] and c.j.m.veta.lagrima       # el Ébano del 1 solo se anotó


def test_sin_lagrimas_va_al_canal_de_la_mejor_y_despues_recorre_de_nuevo(monkeypatch):
    c = Canales(monkeypatch, {2: [(200, 849, EBANO)], 4: [(200, 849, DIAMANTE)], 6: [(200, 849, CRISTAL)]})
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=500)
    assert c.viajes == [2, 3, 4, 5, 6, 2] and c.j.m.veta.tipo == EBANO
    c.corre(5)
    c.termina()
    c.j.hasta(lambda: c.j.m.estado == MINAR and c.j.m.veta.tipo == DIAMANTE, tope=600)
    assert c.viajes[6:] == [3, 4, 5, 6, 1, 4] and "no_puedo_leer_la_posicion" not in c.j.motivos("aviso")


def test_sin_nada_espera_en_el_canal_1_y_sale_cuando_aparecen(monkeypatch):
    c = Canales(monkeypatch, {1: [(190, 870, CRISTAL)]}, canal=4)
    c.corre(500)
    assert c.viajes == [5, 6, 1, 2, 3, 1] and c.j.m.recorrido.fase == ESPERAR     # el Cristal ya estaba: no cuenta
    c.hay[1].append((130, 849, EBANO))
    c.hay[2].append((200, 849, LAGRIMA))
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=200)
    assert c.viajes[6:] == [2] and c.j.m.veta.lagrima      # otra vuelta: primero se busca una Lágrima


def test_despues_de_una_lagrima_mina_lo_que_queda_en_ese_canal(monkeypatch):
    c = Canales(monkeypatch, {2: [(200, 849, LAGRIMA), (216, 846, EBANO)]})
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=300)
    c.corre(3)
    c.termina()
    c.j.hasta(lambda: c.j.m.estado == MINAR and c.j.m.veta.tipo == EBANO, tope=120)
    assert c.viajes == [2]


def test_un_canal_lleno_se_saltea(monkeypatch):
    c = Canales(monkeypatch, {4: [(200, 849, LAGRIMA)]}, falla=(2, 3))
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=400)
    assert c.viajes == [2, 3, 4]


def test_si_no_entra_a_ninguno_avisa_y_termina(monkeypatch):
    c = Canales(monkeypatch, {}, falla=range(1, 7))
    c.j.hasta(lambda: c.j.m.terminado, tope=900)
    assert c.j.m.terminado == "no_pude_cambiar_de_canal"


def test_si_le_pegan_se_queda_y_prueba_mas_tarde(monkeypatch):
    c = Canales(monkeypatch, {2: [(200, 849, LAGRIMA)]})
    real, veces = c.j.m.cambiar, []
    c.j.m.cambiar = lambda n: (veces.append(c.j.t), "golpes")[1] if len(veces) < 2 else real(n)
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=300)
    assert veces[1] - veces[0] >= 20 and c.viajes == [2]


def test_una_que_no_se_pudo_minar_no_se_vuelve_a_anotar():
    r = Recorrido()
    r.fase = COSECHAR
    r.descartar(2, 200, 849, 0.0)
    assert r.leido(2, 1.0, [(8, EBANO, 203, 850)], [(203, 850)]) == 3 and r.notas[2] == []
    assert r._sirve(2, 203, 850, 1300.0) and r._sirve(3, 203, 850, 1.0)


# -- el cambiador, con las pantallas reales ------------------------------------------------------------

def _juego(salta=None, golpes=False):
    est, t = ["mundo"], [0.0]
    sig = {"esc": "menu", cc.SALIR: "servidores", cc.OK: "personajes", cc.JUGAR: "mundo_con_menu"}
    log = []

    def toca(que):
        log.append(que)
        if que in sig and que != salta:
            est[0] = sig[que]
    ver = lambda: IM["servidores"] * 0 if est[0] == "mundo" else IM[est[0]]
    return log, cc.Cambiador(ver, lambda x, y: toca((x, y)), toca, lambda s: None, lambda s: t.__setitem__(0, t[0] + s), lambda: t[0],
                             golpeado=lambda: golpes)


def test_hace_todo_el_camino_hasta_el_canal():
    log, c = _juego()
    assert c.cambiar(4) and log == ["esc", cc.SALIR, (500, 229), cc.OK, cc.JUGAR]


@pytest.mark.parametrize("golpes, dice", [(False, "Elegir Servidor"), (True, "pegando")])
def test_si_no_sale_del_mundo_lo_dice(golpes, dice):
    log, c = _juego(salta=cc.SALIR, golpes=golpes)
    assert not c.cambiar(2) and dice in c.motivo and c.por_golpes is golpes


def test_reconoce_el_canal_lleno():
    assert cc.pantalla(IM["lleno"], "lleno") >= cc.UMBRAL and all(cc.pantalla(IM[n], "lleno") < cc.UMBRAL for n in ("servidores", "personajes", "menu"))
