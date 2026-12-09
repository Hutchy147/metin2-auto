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

    def liberar(self, n):
        pass

    def _mantener(self, teclas, seg):
        self.teclas.append((set(teclas), seg))
        if set(teclas) == {"s"}:
            self.p = (self.p[0] - 3.0, self.p[1])                   # retroceder: mirando hacia +x, se va hacia -x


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


class CaminoClavado(CaminoFalso):
    """No se mueve con ningún intento hasta que `liberar` lo suelta (o nunca)."""
    def __init__(self, libera_en=None):
        super().__init__()
        self.libre = False
        self.llamadas_liberar = 0
        self.libera_en = libera_en

    def _ir_directo(self, d, tol, tmax):
        if not self.libre:
            return "trabado_directo"
        self.p = (d[0], d[1])
        return "llego"

    def _mantener(self, teclas, seg):
        self.teclas.append((set(teclas), seg))                     # clavado: ni retrocediendo se mueve

    def liberar(self, intentos=6):
        self.llamadas_liberar += 1
        if self.libera_en is not None and self.llamadas_liberar >= self.libera_en:
            self.libre = True
        return self.libre


def test_clavado_para_y_no_llena_el_registro_de_choques_falsos(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    cam = CaminoClavado(libera_en=None)
    s = S.Sondeo(cam, m, str(tmp_path), avisar=lambda t: None)
    assert s.correr() == "atascado"
    assert cam.llamadas_liberar >= S.MAX_ESCAPES
    obst = list(csv.DictReader(open(tmp_path / "obstaculos.csv")))
    assert len(obst) == 1                                         # el mismo lugar se anota una sola vez


def test_si_logra_liberarse_sigue_y_vuelve_a_probar_los_puntos_fallados(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    cam = CaminoClavado(libera_en=1)
    s = S.Sondeo(cam, m, str(tmp_path), avisar=lambda t: None)
    assert s.correr() == "terminado" and cam.llamadas_liberar == 1
    pasos = list(csv.DictReader(open(tmp_path / "pasos.csv")))
    assert sum(1 for p in pasos if p["resultado"] == "llego") >= len(pasos) // 2


def test_los_puntos_ya_probados_se_excluyen_aunque_la_grilla_se_corra(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    todos = S.objetivos(m, 12)
    probados = [(x + 3, y - 2) for x, y in todos[:5]]               # casi los mismos, corridos unas unidades
    cam = CaminoFalso()
    s = S.Sondeo(cam, m, str(tmp_path), avisar=lambda t: None, probados=probados)
    s.correr()
    pasos = list(csv.DictReader(open(tmp_path / "pasos.csv")))
    destinos = {(float(p["dest_x"]), float(p["dest_y"])) for p in pasos}
    assert not destinos & set(todos[:5])


def test_tras_el_choque_el_rumbo_queda_medido_con_el_retroceso(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    cam = CaminoFalso()
    cam.rumbo = 99.0
    s = S.Sondeo(cam, m, str(tmp_path), avisar=lambda t: None, paso=12)
    s.correr()
    assert abs(cam.rumbo) < 1e-6                                   # mira hacia +x (ángulo 0), medido del retroceso


class CaminoEnganche(CaminoFalso):
    """No pasa por x=30 salvo que antes se corra de costado (y distinto de 20): un enganche, no un muro."""
    def _ir_directo(self, d, tol, tmax):
        if abs(d[1] - 20.0) > 5 or abs(self.p[1] - 20.0) > 5:
            self.p = (d[0], d[1])
            return "llego"
        return super()._ir_directo(d, tol, tmax)


def test_el_choque_que_se_salva_de_costado_no_se_anota(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    s = S.Sondeo(CaminoEnganche(), m, str(tmp_path), avisar=lambda t: None, paso=12)
    s.correr()
    assert s.choques < 3


def test_los_vecinos_de_un_clavado_se_dejan_para_el_final_y_se_reintentan(tmp_path):
    m = mapa_chico()
    m.zonas.clear()
    avisos = []
    cam = CaminoFalso()
    s = S.Sondeo(cam, m, str(tmp_path), avisar=avisos.append, paso=12)
    s.correr()
    assert s.descartados > 0 or any("reintento" in a for a in avisos)


def test_los_puntos_detras_del_muro_se_descartan():
    s = S.Sondeo.__new__(S.Sondeo)
    pend = [(30.0, 50.0), (30.0, 70.0), (30.0, 200.0), (0.0, 20.0), (60.0, 30.0)]
    tras = s._tras_el_muro(pend, (30.0, 40.0), (30.0, 60.0))
    assert set(tras) == {(30.0, 50.0), (30.0, 70.0)}                # lo de adelante y cerca; lo lejano o de costado no
