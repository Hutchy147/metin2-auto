import math
from pathlib import Path

import cv2
import numpy as np

from core.vetas import buscar_roca, buscar_roca_cerca, buscar_veta, candidatas_roca, confirma_nombre, leer_nombre

DIR = Path(__file__).parent / "fixtures" / "minado"
SIN = cv2.imread(str(DIR / "roca_sin_nombre.png"))        # vista aérea, nombres apagados, mouse lejos
CON = cv2.imread(str(DIR / "roca_con_nombre.png"))        # igual, con el mouse encima: sale «Veta de Ébano»
VACIO = np.full(SIN.shape, (225, 225, 225), np.uint8)
CENTRO = (160, 115)


def test_encuentra_la_roca_por_la_forma():
    x, y = buscar_roca(SIN, CENTRO)
    assert abs(x - 148) <= 6 and abs(y - 115) <= 6          # no confunde la roca con el personaje de al lado


def test_sin_roca_no_encuentra_nada():
    assert buscar_roca(VACIO, CENTRO) is None


def test_el_nombre_aparece_solo_con_el_mouse_encima():
    assert not confirma_nombre(SIN, (148, 115))
    assert confirma_nombre(CON, (150, 104))
    assert buscar_veta(CON, (150, 104)) is not None


def test_encuentra_la_roca_grande_de_la_vista_aerea_con_g_sostenida():
    im = cv2.imread(str(DIR / "conchas_aerea.png"))
    x, y = buscar_roca(im, (262, 160))
    assert abs(x - 160) <= 8 and abs(y - 117) <= 8


def test_encuentra_la_roca_lejos_del_personaje_y_no_confunde_el_arbol_cortado_por_el_borde():
    im = cv2.imread(str(DIR / "captura_lejos.png"))[:425]      # el árbol oscuro de arriba toca el borde del cuadro
    x, y = buscar_roca(im, (190, 170))                          # el personaje, a ~250 px de la roca
    assert abs(x - 350) <= 12 and abs(y - 367) <= 12
AMATISTA = cv2.imread(str(DIR / "veta_amatista_3d.png"))


def test_lee_el_nombre_de_la_veta_por_la_tipografia():
    assert leer_nombre(AMATISTA, (405, 115)) == "Veta de Amatista"               # nombre conocido, igual a la plantilla
    assert leer_nombre(CON, (150, 104)) == "Veta de Ébano"                      # ya está en la biblioteca
    assert leer_nombre(cv2.imread(str(DIR / "veta_aerea.png")), (209, 155)) == "Veta de Ébano"
    assert leer_nombre(AMATISTA, (60, 300)) is None                             # el cursor está lejos del cartel


def test_un_enemigo_o_un_jugador_no_pasa_por_veta():
    for n in ("13", "17", "22", "35"):
        v = cv2.imread(str(Path(__file__).parent / "fixtures" / "vista" / f"vista_21-43-{n}.png"))
        for x in range(50, 760, 70):
            for y in (100, 250, 400):
                assert leer_nombre(v, (x, y), radio=500) is None


def _roca_clara_en_su_lugar():
    import os

    import cv2
    import numpy as np
    crop = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "roca_clara_sobre_piedra.png"))
    lienzo = np.full((600, 800, 3), 120, np.uint8)
    lienzo[0:140, 230:480] = crop                 # roca sobre empedrado (caso real del 07/12), pegada a un mob
    return lienzo


def test_la_forma_estricta_no_ve_la_roca_clara_pero_la_busqueda_cerca_de_lo_previsto_si():
    import math

    frame = _roca_clara_en_su_lugar()
    assert buscar_roca(frame) is None
    for previsto in ((370, 44), (328, 53), (418, 43)):          # aunque el rumbo esté algo corrido
        r = buscar_roca_cerca(frame, previsto)
        assert r is not None and math.hypot(r[0] - 340, r[1] - 52) < 30, (previsto, r)
    assert buscar_roca_cerca(frame, (600, 450)) is None         # lejos de la roca no inventa nada


def test_candidatas_incluyen_la_roca_clara_cerca_de_mobs_y_la_primera_es_la_mas_cercana(monkeypatch):
    import os

    import cv2

    crop = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "roca_clara_con_mobs.png"))
    lienzo = np.full((600, 800, 3), 120, np.uint8)
    lienzo[0:260, 250:560] = crop                              # caso real de las 11:13: roca a (319,178), mobs arriba
    assert buscar_roca(lienzo) is None                         # la forma estricta la descartaba por 9 px de área
    c = candidatas_roca(lienzo)
    assert c and math.hypot(c[0][0] - 319, c[0][1] - 178) < 15, c   # la más cercana al personaje es la roca
    assert any(math.hypot(x - 419, y - 26) < 25 for x, y in c)       # los mobs también son candidatos (los descarta el cartel)


def test_la_roca_a_la_sombra_de_un_arbol_es_la_primera_candidata():
    crop = cv2.imread(str(Path(__file__).parent / "fixtures" / "roca_bajo_arbol.png"))      # prueba del 12/12, 13:00:32: no la encontraba
    lienzo = np.full((600, 800, 3), 120, np.uint8)
    lienzo[100:530, 170:600] = crop
    c = candidatas_roca(lienzo, radio=200)
    assert c and np.hypot(c[0][0] - 404, c[0][1] - 249) < 12, c
