"""Paso 6: buscar en el minimapa, ir, no llegar y destrabarse, con un templo simulado (mapa de verdad, teclas y mouse falsos)."""
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core import minero as m
from core.caminante import ABAJO, ARRIBA, Caminante, largo, seccion
from core.mapa import Mapa
from core.minero import BUSCAR, EVALUAR, IR, MINAR, Config, Minero
from core.radar import CENTRO, CURSOR_CASA

MAPA = Path(__file__).resolve().parent.parent / "mapas" / "templo_hwang.json"
EBANO, CRISTAL, LAGRIMA = "Veta de Ébano", "Veta de Cristal", "Veta de Lágrima de Cielo"


class Templo:
    """Personaje con rumbo propio: W y S avanzan y retroceden, A y D lo corren de costado, Q y E giran la cámara (y con ella el rumbo)."""

    def __init__(self, monkeypatch, pos, *vetas, rumbo=40.0, pared=None, mapa=None, **cfg):
        self.t, self.pos, self.rumbo, self.vetas, self.pared = 0.0, pos, math.radians(rumbo), list(vetas), pared
        self.teclas, self.usadas, self.mouse, self.clics, self.hovers, self.camino = set(), [], (0, 0), [], [], [pos]
        self.eventos, self.casos, self.corte, self.entra, self.ilegible = [], [], None, [], False
        monkeypatch.setattr(m.posicion, "leer_posicion", lambda f: self._lee())
        mapa = mapa or Mapa.cargar(MAPA)
        self.cam = Caminante(ver=self.ver, apretar=self._apretar, soltar=self.teclas.discard, mapa=mapa, dormir=self.dormir,
                             reloj=lambda: self.t, medir_imagen=False)
        self.m = Minero(ver=self.ver, clic=lambda x, y: self.clics.append((x, y)), clic_der=lambda x, y: None, tecla=lambda k: None,
                        parado=lambda: False, config=Config(**cfg), dormir=self.dormir, reloj=lambda: self.t, seguir=self._seguir,
                        interrupcion=lambda: self.corte, evento=lambda n, **d: self.eventos.append((self.t, n, d)),
                        caso=lambda motivo, f, **d: self.casos.append(motivo), lector=SimpleNamespace(leer=self._chat), caminante=self.cam)
        self.m._leer_cartel = self._cartel
        self.m._leer_canal = lambda f: 6
        self.m._buscar_roca = lambda f: (400, 300)
        self.m._medir_inicio = lambda f: m.GOLPEA

    def _apretar(self, k):
        self.teclas.add(k)
        self.usadas.append(k)

    def _seguir(self, x, y):
        self.mouse = (x, y)

    def _lee(self):
        return tuple(round(v) for v in self.pos) if self.mouse == CURSOR_CASA else None

    def _chat(self, f):
        clases, self.entra = self.entra, []
        return [SimpleNamespace(clase=c) for c in clases]

    def _px(self, v):
        return CENTRO[0] + (v[0] - self.pos[0]) / 2, CENTRO[1] + (v[1] - self.pos[1]) / 2

    def _cartel(self, f, punto):
        self.hovers.append(punto)
        v = next((v for v in self.vetas if math.hypot(self._px(v)[0] - punto[0], self._px(v)[1] - punto[1]) <= 3), None)
        return None if v is None or self.ilegible else {"nombre": v[2], "x": v[0], "y": v[1]}

    def ver(self):
        f = np.zeros((600, 800, 3), np.uint8)
        for v in self.vetas:
            x, y = (round(c) for c in self._px(v))
            if math.hypot(x - CENTRO[0], y - CENTRO[1]) <= 51 and math.hypot(x - CENTRO[0], y - CENTRO[1]) > 4:
                f[y - 1:y + 2, x - 1:x + 2] = (20, 240, 20)
        if self.mouse == CURSOR_CASA:
            f[68:84, 640:731] = 0                          # el cartel de la posición tapa los puntos de la izquierda
        return f

    def dormir(self, s):
        while s > 1e-9:
            dt = min(0.05, s)
            s, self.t = s - dt, self.t + dt
            self.rumbo += math.radians(50) * dt * (("e" in self.teclas) - ("q" in self.teclas))
            ad, co = ("w" in self.teclas) - ("s" in self.teclas), ("d" in self.teclas) - ("a" in self.teclas)
            if ad or co:
                q = (self.pos[0] + 7 * dt * (math.cos(self.rumbo) * ad - math.sin(self.rumbo) * co),
                     self.pos[1] + 7 * dt * (math.sin(self.rumbo) * ad + math.cos(self.rumbo) * co))
                if not (self.pared and self.pared(self.pos, q)):
                    self.pos = q
                    self.camino.append(q)

    def hasta(self, condicion, tope=120.0):
        fin = self.t + tope
        while not condicion():
            assert self.t < fin, f"estado {self.m.estado}, en {self.pos}, últimos {[(round(t), n, d['resultado'], d['mensaje']) for t, n, d in self.eventos[-8:]]}"
            self.m.paso()
            self.dormir(0.1)
        return self

    def motivos(self, nombre):
        return [d["resultado"] for _, n, d in self.eventos if n == nombre]


def _a(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


# -- buscar ---------------------------------------------------------------------------------

@pytest.mark.parametrize("rumbo", [0, 90, 200, 300])
def test_lee_el_cartel_va_a_la_veta_y_la_pica(monkeypatch, rumbo):
    j = Templo(monkeypatch, (165, 846), (216, 846, EBANO), rumbo=rumbo)
    j.hasta(lambda: j.m.estado == MINAR)
    assert _a(j.pos, (216, 846)) <= 11 and j.clics and not j.teclas
    assert len(j.hovers) == 1                              # la caché: no se vuelve a pasar el mouse por la misma
    assert j.motivos("veta_identificada") == ["216,846"] and j.motivos("llegada") == [""]
    assert not {"a", "d"} & set(j.usadas)                  # para girar, solo Q/E


def test_una_veta_que_no_sirve_no_se_elige_salvo_que_se_la_pida_para_una_prueba(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (200, 849, CRISTAL))
    for _ in range(60):
        j.m.paso()
        j.dormir(0.1)
    assert j.m.estado == BUSCAR and "elegida" not in j.motivos("estado")
    j = Templo(monkeypatch, (161, 849), (200, 849, CRISTAL), tipos_extra="cristal")
    j.hasta(lambda: j.m.estado == MINAR)


def test_un_punto_ilegible_se_prueba_tres_veces_y_no_frena_al_bot(monkeypatch):
    j = Templo(monkeypatch, (185, 849), (215, 849, EBANO))
    j.ilegible = True
    j.hasta(lambda: "llego" in j.motivos("punto_medio"))
    assert len(j.hovers) >= 3 and j.casos == ["veta_sin_nombre"]       # desde el punto medio se vuelve a probar (15/12)


def test_un_destello_no_es_una_veta(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (200, 849, EBANO))
    j.hasta(lambda: j.m.vetas)
    j.vetas = []
    for _ in range(50):
        j.m.paso()
        j.dormir(0.1)
    assert j.hovers == [] and j.m.vetas == []


def test_la_veta_bajo_la_flecha_o_bajo_el_cartel_de_la_posicion_no_desaparecio(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (120, 852, EBANO))            # a la izquierda: con el mouse en la flecha no se ve
    j.hasta(lambda: j.m.estado == MINAR)
    for _ in range(80):                                    # y pegado a ella la tapa la flecha
        j.m.paso()
        j.dormir(0.1)
    assert j.m.estado == MINAR and j.motivos("deja_veta") == []


# -- punto medio ------------------------------------------------------------------------------

def test_sin_vetas_va_al_punto_medio_y_espera_mirando_con_el_mouse_lejos(monkeypatch):
    j = Templo(monkeypatch, (215, 846))
    j.hasta(lambda: "llego" in j.motivos("punto_medio"))
    assert _a(j.pos, (161, 849)) <= 8
    for _ in range(10):
        j.m.paso()
        j.dormir(0.1)
    assert j.mouse == j.m.cfg.reposo and not j.teclas
    donde = j.pos
    j.vetas = [(125, 850, EBANO)]                          # nace del lado que tapa el cartel
    j.hasta(lambda: j.m.estado == IR, tope=5)
    assert j.pos == donde


def test_si_aparece_una_veta_camino_al_medio_va_a_ella(monkeypatch):
    j = Templo(monkeypatch, (225, 846))
    dormir = j.dormir
    j.cam.camino.dormir = lambda s: (j.vetas or (j.t > 8 and j.vetas.append((215, 856, EBANO))), dormir(s))
    j.hasta(lambda: j.m.estado == MINAR)
    assert "punto_nuevo" in j.motivos("camino") and "llego" not in j.motivos("punto_medio")


def test_una_lagrima_que_aparece_en_el_camino_va_primero(monkeypatch):
    j = Templo(monkeypatch, (165, 846), (235, 846, EBANO))
    dormir = j.dormir
    j.cam.camino.dormir = lambda s: (len(j.vetas) == 1 and j.pos[0] > 180 and j.vetas.append((205, 825, LAGRIMA)), dormir(s))
    j.hasta(lambda: j.m.estado == MINAR)
    assert j.m.veta.tipo == LAGRIMA and j.motivos("deja_veta") == ["aparecio_mejor"]


def test_si_no_puede_leer_la_posicion_avisa_una_vez_y_no_se_mueve(monkeypatch):
    j = Templo(monkeypatch, (161, 849))
    j._lee = lambda: None
    for _ in range(300):
        j.m.paso()
        j.dormir(0.1)
    assert j.motivos("aviso") == ["no_puedo_leer_la_posicion"] and j.casos == ["sin_posicion"] and j.usadas == []


# -- acantilado (provisional hasta el 5b) --------------------------------------------------------

def test_la_seccion_sale_de_la_linea_y_no_de_una_y_fija():
    assert [seccion(p) for p in ((161, 849), (180, 862), (130, 868), (90, 870), (162, 886))] == [ARRIBA, ARRIBA, ABAJO, ARRIBA, ABAJO]


def test_una_veta_del_otro_lado_del_acantilado_no_se_elige_y_queda_anotada(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (190, 880, EBANO))
    for _ in range(80):
        j.m.paso()
        j.dormir(0.1)
    assert j.m.estado == BUSCAR and len(j.motivos("otra_seccion")) == 1
    assert all(seccion(p) == ARRIBA for p in j.camino)


def test_abajo_no_intenta_subir_al_punto_medio(monkeypatch):
    j = Templo(monkeypatch, (162, 895))
    for _ in range(80):
        j.m.paso()
        j.dormir(0.1)
    assert j.motivos("punto_medio") == ["otra_seccion"] and j.usadas == []


@pytest.mark.parametrize("veta", [(130, 860), (200, 858), (180, 862)])
def test_caminando_no_cruza_la_linea_ni_para_una_veta_pegada(monkeypatch, veta):
    j = Templo(monkeypatch, (161, 835), (*veta, EBANO))
    j.hasta(lambda: j.m.estado == MINAR)
    assert all(seccion(p) == ARRIBA for p in j.camino)


def test_ninguna_ruta_pasa_por_el_agujero_ni_por_los_extremos():
    mapa = Mapa.cargar(MAPA)
    cam = Caminante(ver=lambda: None, apretar=None, soltar=None, mapa=mapa, dormir=None, reloj=lambda: 0.0)
    for a, b in (((171, 848), (171, 895)), ((100, 860), (100, 890)), ((235, 860), (235, 890)), ((161, 849), (162, 890))):
        assert cam.largo(a, b) == float("inf")


# -- no llegar ------------------------------------------------------------------------------------

def _encerrado(x):
    return lambda a, b: (a[0] < x) != (b[0] < x)           # una pared que el mapa no conoce


def test_una_buena_inalcanzable_se_intenta_desde_los_cuatro_lados_y_se_descarta(monkeypatch):
    j = Templo(monkeypatch, (165, 846), (235, 846, EBANO), rumbo=0, pared=_encerrado(200))
    j.hasta(lambda: "inalcanzable" in j.motivos("deja_veta"), tope=300)
    assert j.motivos("inalcanzable") == ["reintenta"] * 3 and 75 <= j.t <= 300 and not j.teclas
    assert j.m._descartadas


def test_la_lagrima_inalcanzable_se_reintenta_desde_otro_lado(monkeypatch):
    j = Templo(monkeypatch, (165, 846), (235, 846, LAGRIMA), rumbo=0, pared=_encerrado(200))
    j.hasta(lambda: len(j.motivos("inalcanzable")) == 3, tope=200)
    assert j.m._lado == 3 and j.motivos("deja_veta") == []
    destinos = [d["mensaje"].split()[0] for _, n, d in j.eventos if n == "camino"]
    assert len(set(destinos)) >= 2


def test_el_destrabe_prueba_w_a_d_s_sin_esc_y_anota_cada_intento(monkeypatch):
    j = Templo(monkeypatch, (165, 846), rumbo=0, pared=lambda a, b: "s" not in j.teclas)       # solo se sale retrocediendo
    j.mouse = CURSOR_CASA
    j.cam.usar(j._lee, lambda: False, lambda n, **d: j.eventos.append((j.t, n, d)))
    assert j.cam.destrabar()
    assert j.usadas == ["w", "a", "d", "s"] and j.motivos("destrabe") == ["sigue"] * 3 + ["salio"]
    assert [d["mensaje"].split()[1] for _, _, d in j.eventos] == ["tecla=w", "tecla=a", "tecla=d", "tecla=s"]


def test_si_quedo_adentro_de_una_zona_ya_pisada_sale_y_sigue(monkeypatch):
    mapa = Mapa.cargar(MAPA)
    mapa.visitar(199, 834)                                 # adentro de marca_8
    j = Templo(monkeypatch, (199, 834), (235, 849, EBANO), mapa=mapa)
    j.hasta(lambda: j.m.estado == MINAR)
    assert j.motivos("deja_veta") == []


def test_lo_que_falta_se_mide_por_la_ruta():
    cam = Caminante(ver=lambda: None, apretar=None, soltar=None, mapa=Mapa("x"), dormir=None, reloj=lambda: 0.0)
    assert cam.falta((0, 0)) is None
    cam.ruta = [(0, 0), (10, 0), (10, 10)]
    assert cam.falta((0, 0)) == 20 and cam.falta((5, 2)) == 17 and cam.falta((10, 10)) == 0
    assert largo(cam.ruta) == 20


# -- mientras camina sigue mirando ------------------------------------------------------------------

def test_caminando_no_pierde_el_chat_y_una_interrupcion_lo_frena(monkeypatch):
    j = Templo(monkeypatch, (165, 846), (235, 846, EBANO))
    dormir = j.dormir

    def muere(s):
        if j.pos[0] > 190 and j.corte is None:
            j.corte, j.entra = "muerte", ["satisfactoria"]
        dormir(s)
    j.cam.camino.dormir = muere
    j.hasta(lambda: j.corte is not None)
    assert j.motivos("deja_veta") == ["muerte"] and j.m.estado == BUSCAR and not j.teclas
    assert any(n == "chat" and d["mensaje"] == "satisfactoria" for _, n, d in j.eventos)
    donde = j.pos
    for _ in range(20):
        j.m.paso()
        j.dormir(0.1)
    assert j.pos == donde


def test_terminada_una_veta_sigue_con_la_otra_sin_volver_a_calibrar(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (200, 849, EBANO), (135, 849, EBANO))
    j.hasta(lambda: j.m.estado == MINAR)
    primera = j.m.veta
    j.vetas = [v for v in j.vetas if abs(v[0] - primera.x) > 5]
    j.entra = ["nada"]
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta is not primera)
    assert len(j.motivos("calibracion")) == 1


# -- la escalera (con `por_escalera`) ---------------------------------------------------------

def _cruces(camino):
    """En qué X pasó de una sección a la otra."""
    return [b[0] for a, b in zip(camino, camino[1:]) if seccion(a) != seccion(b)]


@pytest.mark.parametrize("desde, veta, rumbo", [((162, 847), (193, 900), 40), ((205, 840), (130, 905), 200), ((190, 900), (204, 817), 90),
                                                ((128, 900), (216, 846), 300)])
def test_con_por_escalera_baja_o_sube_y_pica(monkeypatch, desde, veta, rumbo):
    j = Templo(monkeypatch, desde, (*veta, EBANO), rumbo=rumbo, por_escalera=True, parada=3.0, llegada=1.5)
    j.hasta(lambda: j.m.estado == MINAR, tope=180)
    assert _a(j.pos, veta) <= 8 and not j.teclas
    cruces = _cruces(j.camino)
    assert len(cruces) % 2 == 1 and all(156 <= x <= 165 for x in cruces), cruces
    assert "llego" in j.motivos("escalera") and "inalcanzable" not in j.motivos("camino")


def test_con_por_escalera_vuelve_solo_al_punto_medio(monkeypatch):
    j = Templo(monkeypatch, (190, 900), por_escalera=True)
    j.hasta(lambda: "llego" in j.motivos("punto_medio"), tope=120)
    assert _a(j.pos, (161, 849)) <= 6 and all(156 <= x <= 165 for x in _cruces(j.camino))


def test_parado_en_la_escalera_sigue_derecho_a_la_salida(monkeypatch):
    j = Templo(monkeypatch, (161, 872), (193, 900, EBANO), rumbo=90, por_escalera=True)
    j.hasta(lambda: j.m.estado == MINAR, tope=120)
    assert min(y for _, y in j.camino) > 862               # no volvió a la cabeza


def test_la_distancia_a_una_veta_de_la_otra_seccion_pasa_por_la_escalera():
    cam = Caminante(ver=lambda: None, apretar=lambda k: None, soltar=lambda k: None, mapa=Mapa.cargar(MAPA), dormir=lambda s: None, reloj=lambda: 0.0)
    assert cam.largo((216, 858), (216, 890)) == float("inf")
    cam.por_escalera = True
    assert cam.largo((216, 858), (216, 890)) > 120


def test_un_mob_mas_cerca_que_la_roca_no_se_prueba_primero(monkeypatch):
    j = Templo(monkeypatch, (165, 846), (170, 846, EBANO))
    del j.m._buscar_roca
    j.m.posicion, j.m.veta = (165, 846), m.Veta("v", 170, 846, EBANO, 0.0, 0.0)
    mirados = []
    j.m.seguir = lambda x, y: mirados.append((x, y))
    monkeypatch.setattr(m.vetas, "candidatas_roca", lambda f, radio: [(400, 365), (430, 255), (400, 150)])     # a 60, 58 y 155 px; la veta, a 5 u
    monkeypatch.setattr(m.vetas, "leer_nombre", lambda f, p: EBANO if p == (400, 150) else None)
    assert j.m._buscar_roca(None) == (400, 150) and mirados == [(400, 150)]


@pytest.mark.parametrize("tipo", [EBANO, LAGRIMA])
def test_una_veta_adentro_de_un_carrusel_se_ignora_y_va_a_la_otra(monkeypatch, tipo):
    j = Templo(monkeypatch, (161, 850), (131, 824, tipo), (204, 817, CRISTAL), tipos_extra="cristal")      # la de Ébano del 12/12
    j.hasta(lambda: j.m.estado == MINAR)
    assert _a(j.pos, (204, 817)) <= 6 and j.motivos("sin_lugar") == [""] and "inalcanzable" not in j.motivos("deja_veta")


def test_al_costado_de_la_escalera_no_es_la_escalera():
    from core.caminante import en_escalera
    assert en_escalera((160, 875)) and en_escalera((163, 868)) and not en_escalera((167, 875)) and not en_escalera((156, 880))
    assert seccion((160, 867)) == seccion((156, 865)) == ARRIBA and seccion((160, 883)) == ABAJO


def test_con_un_mob_encima_encuentra_la_roca_por_el_aro(monkeypatch):
    import math
    from pathlib import Path
    import cv2
    from core import vetas
    f = cv2.imread(str(Path(__file__).parent / "fixtures" / "roca_con_mob_encima.png"))
    assert [math.hypot(x - 346, y - 307) <= 3 for x, y in vetas.aros(f, radio=320)] == [True]
    j = Templo(monkeypatch, (161, 850), (170, 850, EBANO))
    del j.m._buscar_roca
    monkeypatch.setattr(j.m, "ver", lambda: f)
    monkeypatch.setattr(m.vetas, "candidatas_roca", vetas.candidatas_roca)
    monkeypatch.setattr(m.vetas, "leer_nombre", lambda _f, p: EBANO if math.hypot(p[0] - 334, p[1] - 297) <= 10 else None)      # lo que el mob no tapa
    p = j.m._buscar_roca(f)
    assert p and math.hypot(p[0] - 346, p[1] - 307) <= 22


def _paredes(gente=()):
    """Las barandas medidas por Mateo (X 158 y 163, de Y 868 a 881), el acantilado y `gente` parada en la escalera."""
    def pared(a, b):
        if seccion(a) != seccion(b) and not 157.5 < b[0] < 163.5:
            return True
        if 868 < b[1] < 881 and any((a[0] < x) != (b[0] < x) for x in (157.5, 163.5)):
            return True
        return any(_a(b, g) < 1.2 and _a(b, g) < _a(a, g) for g in gente)
    return pared


@pytest.mark.parametrize("gente", [(), ((160.5, 875),), ((161, 872),), ((160, 879),)])
@pytest.mark.parametrize("desde, veta", [((160, 852), (178, 880)), ((178, 882), (204, 817))])
def test_cruza_entre_las_barandas_y_esquiva_al_que_esta_parado(monkeypatch, desde, veta, gente):
    j = Templo(monkeypatch, desde, (*veta, EBANO), pared=_paredes(gente), por_escalera=True, parada=3.0, llegada=1.5)
    j.hasta(lambda: j.m.estado == MINAR, tope=180)
    assert _a(j.pos, veta) <= 8 and all(157.5 <= x <= 163.5 for x in _cruces(j.camino)) and len(_cruces(j.camino)) % 2 == 1


def test_si_no_pudo_volver_al_medio_espera_y_camina_de_nuevo(monkeypatch):
    j = Templo(monkeypatch, (161, 876), rumbo=270, pared=lambda a, b: j.t < 70, por_escalera=True)      # 70 s encerrado en la escalera
    j.hasta(lambda: "llego" in j.motivos("punto_medio"), tope=180)
    assert "inalcanzable" in j.motivos("punto_medio")


def test_una_veta_ilegible_de_cerca_se_vuelve_a_leer_desde_otro_lugar(monkeypatch):
    # 15/12 02:08: parado encima de una Lágrima la flecha tapaba el punto; desde el medio se leía bien, pero ya no se probaba
    j = Templo(monkeypatch, (185, 849), (215, 849, EBANO))
    j.ilegible = True
    j.hasta(lambda: j.casos == ["veta_sin_nombre"])
    v = j.m.vetas[0]
    assert not j.m._sin_nombre()                           # desde el mismo lugar no se insiste
    v.leida_desde = (v.x, v.y)                             # como si las tres lecturas hubieran sido encima de la veta
    assert j.m._sin_nombre() == [v] and v.lecturas == 0
    j.ilegible = False
    j.hasta(lambda: j.motivos("veta_identificada"))
