import csv

from core.mapa import Mapa
from core import verificar_zonas as V


def mapa_con_zona():
    m = Mapa("t")
    for cx in range(10, 240, 4):                      # suelo conocido alrededor de la zona
        for cy in range(90, 150, 4):
            m.visitar(cx, cy)
    m.zonas["marca_x"] = [(100, 100), (140, 100), (140, 140), (100, 140)]
    return m


class CaminoMuro:
    """Camina derecho hasta que algo lo frena: un muro a `muro` unidades del borde del dibujo (positivo = más afuera)."""
    def __init__(self, muro_x):
        self.p = (60.0, 120.0)
        self.muro_x = muro_x
        self.dormir = lambda s: None

    def _leer_estable(self, n=6):
        return (round(self.p[0]), round(self.p[1]))

    def ir_a(self, d, tol, tmax):
        self.p = d
        return "llego"

    def _ir_directo(self, d, tol, tmax):
        # el muro solo existe del lado oeste de la zona (x creciente hacia adentro)
        self.p = (min(d[0], self.muro_x), d[1]) if d[0] > self.p[0] else d
        return "llego" if self.p == d else "timeout"

    def soltar_todo(self):
        pass

    def _mantener(self, teclas, seg):
        pass


def test_las_muestras_salen_con_la_normal_hacia_afuera():
    m = mapa_con_zona()
    for (sx, sy), (nx, ny) in V.muestras_de_zona(m.zonas["marca_x"]):
        assert not V._dentro(m.zonas["marca_x"], sx + nx * 3, sy + ny * 3)
        assert V._dentro(m.zonas["marca_x"], sx - nx * 3, sy - ny * 3)


def test_clasificar():
    assert V.clasificar(1.0, False) == "ok"
    assert V.clasificar(8.0, False) == "ampliar"
    assert V.clasificar(-8.0, False) == "achicar"
    assert V.clasificar(-14.0, True) == "libre"


def test_un_muro_afuera_del_dibujo_se_mide_como_ampliar(tmp_path):
    m = mapa_con_zona()
    cam = CaminoMuro(muro_x=94.0)                  # el borde oeste está en x=100: el muro real está 6 u más afuera
    v = V.VerificadorZonas(cam, m, str(tmp_path), avisar=lambda t: None)
    v.correr()
    filas = list(csv.DictReader(open(tmp_path / "zonas.csv")))
    oeste = [f for f in filas if float(f["nx"]) < -0.9]
    assert oeste and all(f["resultado"] == "ampliar" and abs(float(f["desvio"]) - 6.0) <= 1.5 for f in oeste)


def test_no_se_toca_ninguna_escalera_ni_se_mide_su_borde(tmp_path):
    m = mapa_con_zona()
    m.zonas["escalera_x"] = [(94, 110), (104, 110), (104, 130), (94, 130)]      # pegada al borde oeste de la zona
    v = V.VerificadorZonas(CaminoMuro(94.0), m, str(tmp_path), avisar=lambda t: None)
    tareas = v._tareas()
    assert tareas and all(t[0] == "marca_x" for t in tareas)
    assert not any(abs(t[2][0]) > 0.9 and t[2][0] < 0 and 105 <= t[1][1] <= 135 for t in tareas)   # el lado oeste queda sin muestras


def test_solo_las_zonas_pedidas(tmp_path):
    m = mapa_con_zona()
    m.zonas["marca_y"] = [(200, 100), (220, 100), (220, 120), (200, 120)]
    v = V.VerificadorZonas(CaminoMuro(94.0), m, str(tmp_path), avisar=lambda t: None, solo=["marca_y"])
    assert {t[0] for t in v._tareas()} == {"marca_y"}
