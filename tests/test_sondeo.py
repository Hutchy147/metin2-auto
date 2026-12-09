import csv
import math

from core.mapa import Mapa
from core import sondeo as S


def mapa_chico():
    m = Mapa("t")
    for x in range(0, 40, 4):
        for y in range(0, 40, 4):
            m.visitar(x, y)
    m.zonas["portal_x"] = [(100, 100), (110, 100), (110, 110), (100, 110)]
    return m


def test_los_objetivos_son_solo_lo_no_pisado_y_lejos_del_portal():
    m = mapa_chico()
    pts = S.objetivos(m, paso=12)
    assert pts
    assert all(m.celdas.get((int(x // 4), int(y // 4))) != "p" for x, y in pts)
    assert not any(S._cerca_de_poligono(m.zonas["portal_x"], x, y, S.MARGEN_PELIGRO) for x, y in pts)


def test_pasa_por_peligro_detecta_la_recta_que_roza_el_portal():
    m = mapa_chico()
    assert S.pasa_por_peligro(m, (90, 80), (90, 130))          # a 10 u del portal: dentro del margen de 12
    assert not S.pasa_por_peligro(m, (0, 0), (0, 60))


def test_siguiente_es_el_mas_cercano():
    assert S.siguiente([(50, 50), (3, 4), (20, 20)], (0, 0)) == (3, 4)
    assert S.siguiente([], (0, 0)) is None


class CaminoFalso:
    """Camina derecho salvo una pared en x=30: ahí se queda."""
    def __init__(self):
        self.p = (20.0, 20.0)
        self.teclas = []
        self.dormir = lambda s: None

    def _leer_estable(self, n=6):
        return (round(self.p[0]), round(self.p[1]))

    def _ir_directo(self, d, tol, tmax):
        self.p = (min(d[0], 30.0), d[1])
        return "llego" if self.p[0] == d[0] else "timeout"

    def soltar_todo(self):
        pass

    def _mantener(self, teclas, seg):
        self.teclas.append((set(teclas), seg))


def test_el_sondeo_anota_el_choque_contra_la_pared(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    cam = CaminoFalso()
    msgs = []
    s = S.Sondeo(cam, m, str(tmp_path), avisar=msgs.append, paso=12, captura=lambda r: open(r, "w").close())
    fin = s.correr()
    assert fin == "terminado" and s.hechos > 0
    obst = list(csv.DictReader(open(tmp_path / "obstaculos.csv")))
    assert obst and all(abs(float(o["x"]) - 30) <= 1 for o in obst)
    assert all(float(o["dir_x"]) > 0.9 for o in obst)              # empujaba hacia +x
    assert (tmp_path / "caso_1.png").exists() and (tmp_path / "estado.json").exists()
    assert any(t == {"s"} for t, _ in cam.teclas)


def test_el_sondeo_se_corta_si_no_hay_posicion(tmp_path):
    m = mapa_chico()
    cam = CaminoFalso()
    cam._leer_estable = lambda n=6: None
    s = S.Sondeo(cam, m, str(tmp_path), avisar=lambda t: None)
    assert s.correr() == "sin_posicion"
