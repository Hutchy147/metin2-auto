"""Correrse a un lugar más tranquilo al revivir (Mateo, 28/12)."""
import math

import pytest

from auto_m2 import automatizador as auto
from auto_m2 import revivir
from core import area_caza as ac
from core import enemigos, posicion
from core.zonas import Zonas
from tests.test_area_caza import AREA, Juego as Mapa
from tests.test_revivir import Juego as Pelea


def zonas(ruta=None, t=None):
    """Arriba (Y 690) está lleno, abajo (Y 660) tranquilo."""
    z = Zonas(ruta, reloj=lambda: (t or [1000.0])[0])
    for x in range(170, 206, 5):
        for y, n in ((690, 7), (675, 4), (660, 1)):
            for _ in range(5):
                z.anotar((x, y), n)
    return z


def test_elige_el_lugar_tranquilo_y_por_donde_ya_paso():
    z = zonas()
    x, y = z.elegir(AREA, (190, 690))
    assert y < 668 and math.hypot(x - 190, y - 690) <= 45
    assert Zonas().elegir(AREA, (190, 690)) is None                 # sin nada aprendido no manda a ningún lado


def test_si_ya_esta_en_el_mejor_no_lo_mueve():
    assert zonas().elegir(AREA, (187, 660)) is None


def test_evita_donde_murio_y_con_el_tiempo_lo_olvida():
    t = [1000.0]
    z = zonas(t=t)
    antes = z.elegir(AREA, (190, 690))
    for _ in range(3):
        z.murio(antes)
    otro = z.elegir(AREA, (190, 690))
    assert math.hypot(otro[0] - antes[0], otro[1] - antes[1]) > 8
    t[0] += 25 * 3600
    assert z.riesgo(antes) == pytest.approx(zonas().riesgo(antes))


def test_no_propone_pegado_al_borde():
    z = Zonas()
    for _ in range(5):
        z.anotar((165, 660), 0)
        z.anotar((190, 690), 9)
    assert z.elegir(AREA, (190, 690)) is None


def test_se_guarda_y_un_archivo_roto_no_molesta(tmp_path):
    r = str(tmp_path / "z.json")
    z = zonas(r)
    z.murio((190, 690))
    assert Zonas(r, reloj=lambda: 1000.0).elegir(AREA, (190, 690)) == pytest.approx(z.elegir(AREA, (190, 690)), abs=0.1)
    (tmp_path / "z.json").write_text("{roto", encoding="utf-8")
    assert Zonas(r).celdas == {}


class Vuelta(Pelea):
    """La muerte y la curación de test_revivir, más el mapa de test_area_caza: camina de verdad (teclas, rumbo y reloj de mentira)."""

    def __init__(self, monkeypatch, tmp_path, donde=(190, 690), enemigos_en=lambda p: 6 if p[1] > 672 else 1, camara=100.0, **k):
        super().__init__(**k)
        self.mapa = Mapa(donde, camara)
        self.r.cfg["area_caza"] = {"activo": True, "esquinas": [[163, 649], [210, 697]]}
        self.b.zonas, z = (lambda: z), zonas(str(tmp_path / "z.json"))
        self.z, self.b.caminar_a, self.caminatas = z, self.caminar, 0
        monkeypatch.setattr(enemigos, "encima", lambda f: enemigos_en(self.mapa.pos))
        monkeypatch.setattr(enemigos, "carteles", lambda f: [0] * enemigos_en(self.mapa.pos))
        monkeypatch.setattr(posicion, "leer_posicion", lambda f: self.mapa.leer())

    def caminar(self, destino, dormir, puede, tope=25.0):
        self.caminatas += 1
        x, y = destino

        def dos(s):
            dormir(s)
            self.mapa.dormir(s)
        c = ac.Cuidador(ac.Area(x - 5, y - 5, x + 5, y + 5), leer=self.mapa.leer, apretar=self.mapa.apretar, soltar=self.mapa.soltar,
                        dormir=dos, reloj=self.mapa.reloj, puede=puede, medio=5.0, tope=tope)
        c.volver(self.mapa.leer())
        return c.posicion or self.mapa.leer()


@pytest.mark.parametrize("camara", [0, 100, 190, 285])
def test_revive_rodeado_se_cura_se_corre_y_recien_ahi_arranca(monkeypatch, tmp_path, camara):
    j = Vuelta(monkeypatch, tmp_path, camara=camara)
    assert j.r.revivir("exp") is True
    assert j.caminatas == 1 and j.mapa.pos[1] < 672 and not j.mapa.teclas
    assert len(j.al_reanudar) == 1 and j.al_reanudar[0][1] >= 0.97
    assert j.z.muertes == [(1000.0, 190.0, 690.0)]


def test_si_murio_sin_leer_donde_lo_mira_despues(monkeypatch, tmp_path):
    j = Vuelta(monkeypatch, tmp_path)
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: None)
    pedidas = []
    j.b.donde_estoy = lambda dormir: (pedidas.append(1), j.mapa.leer())[1]
    assert j.r.revivir("exp") is True and pedidas == [1] and j.caminatas == 1 and j.z.muertes == []
    j = Vuelta(monkeypatch, tmp_path)
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: None)
    j.b.donde_estoy = lambda dormir: None                           # ni así: arranca donde está
    assert j.r.revivir("exp") is True and j.caminatas == 0 and len(j.al_reanudar) == 1


def test_si_esta_tranquilo_se_queda(monkeypatch, tmp_path):
    j = Vuelta(monkeypatch, tmp_path, enemigos_en=lambda p: 1)
    assert j.r.revivir("exp") is True and j.caminatas == 0 and len(j.al_reanudar) == 1


def test_si_todo_esta_lleno_no_camina_para_siempre(monkeypatch, tmp_path):
    j = Vuelta(monkeypatch, tmp_path, enemigos_en=lambda p: 6)
    assert j.r.revivir("exp") is True and j.caminatas <= revivir.CORRIDAS and len(j.al_reanudar) == 1


def test_si_lo_matan_en_el_camino_revive_de_nuevo_y_no_arranca_antes(monkeypatch, tmp_path):
    j = Vuelta(monkeypatch, tmp_path, cura=1.0, lo_matan=[9.0])
    assert j.r.revivir("exp") is True
    assert len(j.clics) == 2 and len(j.r.muertes) == 2 and len(j.al_reanudar) == 1 and not j.mapa.teclas


def test_en_otros_modos_o_apagado_no_camina(monkeypatch, tmp_path):
    j = Vuelta(monkeypatch, tmp_path)
    assert j.r.revivir("minar") is True and j.caminatas == 0
    j = Vuelta(monkeypatch, tmp_path)
    j.r.cfg["revivir"]["correrse"] = False
    assert j.r.revivir("exp") is True and j.caminatas == 0


def test_toma_pociones_mientras_camina(monkeypatch, tmp_path):
    j = Vuelta(monkeypatch, tmp_path, golpe=0.03, cura=0.2)
    al_caminar = []
    caminar = j.b.caminar_a
    j.b.caminar_a = lambda *a, **k: (al_caminar.append(len(j.b.teclas)), caminar(*a, **k), al_caminar.append(len(j.b.teclas)))[1]
    assert j.r.revivir("exp") is True and al_caminar[1] > al_caminar[0]


def test_el_bot_camina_con_el_mouse_en_el_minimapa_y_la_guardia_no_le_saca_la_w(monkeypatch):
    m, visto = Mapa((190, 690), 100), []
    monkeypatch.setattr("auto_m2.mouse.mover", lambda x, y: visto.append((x, y)))
    monkeypatch.setattr(auto, "key_down", lambda k: (visto.append(b.corriendose), m.apretar(k)))
    monkeypatch.setattr(auto.time, "monotonic", m.reloj)
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: m.leer())
    vig = type("V", (), {"capture": type("C", (), {"capture": staticmethod(lambda: None)})(),
                         "reviver": lambda self: type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x, y))})()})()
    b = auto.Bot(send_keys=True, vigia=vig)
    monkeypatch.setattr(b, "_release", m.soltar)
    p = b.caminar_a((185, 662), m.dormir, lambda: True)
    assert ac.Area(180, 657, 190, 667).al_medio(p) <= 6 and not m.teclas
    assert visto[0] == (731, 68) and all(visto[1:]) and len(visto) > 1 and b.corriendose is False
    assert b.caminar_a((185, 690), m.dormir, lambda: False) is None
    visto.clear()
    assert b.donde_estoy(m.dormir) == m.leer() and visto == [(731, 68)]
