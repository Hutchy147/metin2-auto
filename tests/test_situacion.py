import os
from dataclasses import replace

import cv2
import numpy as np

from core import situacion
from core.diario import Diario
from core.minado import Minero
from core.situacion import Accion, Situacion, decidir_refresco


def _d(s, esperas=1, maximo=4, girar=True):
    return decidir_refresco(s, esperas, maximo, girar)


# ---- la tabla de decisión, sin pantalla ---------------------------------------------------------------------

def test_el_mouse_sobre_la_veta_gana_a_todo():
    s = Situacion(mouse=(488, 176), cartel_en_mouse=True, cartel=(432, 246), roca=(300, 100), alguien_cerca=True)
    assert _d(s) == (Accion.SEGUIR, (488, 176))


def test_si_el_mouse_quedo_lejos_el_cartel_del_personaje_manda():
    s = Situacion(mouse=(488, 176), cartel=(432, 246))                      # caso real de las 11:37
    accion, punto = _d(s)
    assert accion is Accion.SEGUIR and punto == (432, 260)


def test_sin_cartel_una_roca_por_forma_se_pone_a_prueba_con_el_mouse():
    assert _d(Situacion(roca=(300, 100))) == (Accion.POSAR, (300, 100))


def test_nada_a_la_vista_y_nadie_cerca_es_una_ausencia():
    assert _d(Situacion()) == (Accion.AUSENTE, None)


def test_con_alguien_cerca_gira_si_puede_si_no_espera_y_al_final_se_rinde():
    s = Situacion(alguien_cerca=True)
    assert _d(s, esperas=1, girar=True)[0] is Accion.GIRAR
    assert _d(s, esperas=1, girar=False)[0] is Accion.ESPERAR
    assert _d(s, esperas=5, maximo=4)[0] is Accion.RENDIRSE          # no la da por agotada: se va con «mob»


def test_un_mob_encima_nunca_vale_como_veta_agotada():
    # la veta no se ve y hay un mob cerca: jamás AUSENTE (eso la daría por agotada tras 3 vueltas)
    for esperas in range(1, 8):
        assert _d(Situacion(alguien_cerca=True), esperas=esperas)[0] is not Accion.AUSENTE


# ---- la lectura de un cuadro real ---------------------------------------------------------------------------

def test_leer_el_caso_real_de_las_11_37_ve_el_cartel_pegado_al_personaje():
    crop = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "cartel_pegado_al_personaje.png"))
    lienzo = np.full((600, 800, 3), 120, np.uint8)
    lienzo[200:340, 270:560] = crop
    s = situacion.leer(lienzo, mouse=(488, 176))                      # el mouse quedó donde se hizo clic, antes de caminar
    assert s.cartel is not None and abs(s.cartel[0] - 432) < 25 and abs(s.cartel[1] - 246) < 15
    assert not s.cartel_en_mouse and not s.alguien_cerca
    accion, punto = decidir_refresco(s, 1, 4, True)
    assert accion is Accion.SEGUIR and abs(punto[0] - 432) < 25


# ---- el registro de eventos ---------------------------------------------------------------------------------

def test_el_diario_guarda_los_eventos_con_hora(tmp_path):
    d = Diario(str(tmp_path / "ses" / "casos"))
    d.evento("clic", punto=(1, 2), n=1)
    d.evento("resultado", valor="fallo")
    filas = (tmp_path / "ses" / "eventos.csv").read_text(encoding="utf-8").splitlines()
    assert filas[0] == "hora,evento,datos" and len(filas) == 3 and ",clic," in filas[1] and ",resultado," in filas[2]


def test_refrescar_emite_la_veta_a_la_vista_y_la_ausencia():
    vista_con_cartel = np.full((600, 800, 3), 110, np.uint8)
    vista_con_cartel[242:251, 395:470] = (93, 231, 122)
    vacio = np.full((600, 800, 3), 110, np.uint8)
    for frame, esperado in ((vista_con_cartel, ["veta_a_la_vista"]), (vacio, ["veta_ausente"] * 3 + ["agotada"])):
        log = []
        m = Minero(lambda f=frame: f, lambda x, y: None, lambda x, y: None, lambda s: None, eventos=lambda n, d: log.append(n))
        m._mouse = (488, 176)
        m._refrescar()
        assert log == esperado, (log, esperado)
