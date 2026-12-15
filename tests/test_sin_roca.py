"""Corridas del 13 y 14/12: sin ver la roca alternaba PICAR y REUBICAR para siempre (74 y 73 min quieto). Yendo a una Lágrima, un punto
sin leer cortaba cada viaje al medio segundo. Pegado al acantilado, una celda bloqueada en la corrida lo dejó 2 h sin ruta."""
from pathlib import Path

from core.caminante import PIE, Caminante, seccion
from core.mapa import Mapa
from core.minero import BUSCAR, IR, PICAR
from tests.test_minero import Juego, comun, lagrima

MAPA = Path(__file__).resolve().parent.parent / "mapas" / "templo_hwang.json"


def _sin_roca(j, tope=120.0):
    j.roca = None
    j.hasta(PICAR)
    fin = j.t + tope
    while j.estado != BUSCAR and j.t < fin:
        j.pasos(j.cfg.cada)
    return j


def test_al_lado_sin_ver_la_roca_la_da_por_ida_y_no_se_queda_quieto():
    j = _sin_roca(lagrima())
    assert j.estado == BUSCAR and "se_fue" in j.motivos("sin_roca")
    assert j.motivos("deja_veta")[-1] == "desaparecio"
    assert any(n == "pasito" for n, _d in j.eventos)       # antes de darla por ida se corrió un poco, por si alguien la tapaba
    assert len(j.clics) == 1                               # el del paso al costado: nunca un clic en la roca


def test_tarda_menos_de_un_minuto_en_dejarla():
    j = lagrima()
    j.roca = None
    t0 = j.hasta(PICAR).t
    j.hasta(BUSCAR, tope=60)
    assert j.t - t0 < 60


def test_la_segunda_vez_en_el_mismo_lugar_la_veta():
    j = _sin_roca(comun())
    assert "se_fue" in j.motivos("sin_roca")
    _sin_roca(j)                                           # el minimapa la sigue mostrando: se la elige otra vez y tampoco se ve
    assert "vetada" in j.motivos("sin_roca")
    j.pasos(1)
    assert j._elegir() is None and j.veta is None


def test_con_la_roca_a_la_vista_no_cuenta():
    j = lagrima()
    j.roca = None
    j.hasta(PICAR).pasos(10)
    j.roca = (400, 300)
    j.pasos(20)
    assert j.estado not in (BUSCAR,) and j.veta is not None and j._sin_roca == 0


def test_lejos_para_verla_prueba_otro_lado_y_despues_la_deja():
    j = Juego((515, 500, "Veta de Ébano"))                 # 15 u: la roca no entra en la pantalla
    j.caminante = object()                                 # solo para que pueda volver a caminar; `_caminar` es del juego falso
    j._lejos = lambda v: j.distancia(v)
    j._hay_parada = lambda v: True
    j.roca = None
    j.hasta(PICAR)
    fin = j.t + 300
    while j.estado != BUSCAR and j.t < fin:
        j.pasos(j.cfg.cada)
    assert j.motivos("sin_roca").count("otro_lado") == 3 and j.motivos("sin_roca")[-1] == "inalcanzable"
    assert j.estado == BUSCAR and j._elegir() is None      # vetada: no se la vuelve a elegir enseguida


def test_yendo_a_una_lagrima_un_punto_sin_leer_no_corta_el_viaje():
    j = lagrima()
    j.puntos.append((540, 520, ""))                         # un punto nuevo que no se puede leer mientras camina
    j.hasta(IR)
    j._viaje_de = j.veta
    j.caminante = type("C", (), {"falta": lambda self, p: 10.0})()
    j._mejor_distancia, j._mejoro = float("inf"), j.t
    j.t += 5
    assert j._por_que_cortar("cuadro") is None


def test_pegado_al_acantilado_con_la_celda_de_adelante_bloqueada_encuentra_ruta():
    mapa = Mapa.cargar(MAPA, "templo_hwang")
    c = Caminante(ver=lambda: None, apretar=lambda k: None, soltar=lambda k: None, mapa=mapa, dormir=lambda s: None,
                  reloj=lambda: 0.0, medir_imagen=False)
    c.por_escalera, pos = True, (201, 870)
    c._de = seccion(pos)
    mapa.bloquear(201.5, 873)                              # lo que marcó el 13/12 a las 16:13
    assert not c.camino._trazar(pos, PIE)
    assert c.olvidar_bloqueos(pos) == 1
    assert c.camino._trazar(pos, PIE)


def test_las_bloqueadas_del_archivo_no_se_olvidan():
    mapa = Mapa.cargar(MAPA, "templo_hwang")
    fijas = [k for k, e in mapa.celdas.items() if e == "b"]
    c = Caminante(ver=lambda: None, apretar=lambda k: None, soltar=lambda k: None, mapa=mapa, dormir=lambda s: None,
                  reloj=lambda: 0.0, medir_imagen=False)
    k = fijas[0]
    assert c.olvidar_bloqueos(((k[0] + 0.5) * mapa.celda, (k[1] + 0.5) * mapa.celda)) == 0
    assert mapa.celdas[k] == "b"


def test_cierra_la_ventana_de_equipamiento_solo_si_esta_abierta_y_confirma():
    import numpy as np
    from core import ventanas
    j = comun()
    teclas, abierta = [], [True, True, False]
    j._tecla = lambda k: teclas.append(k)
    j._ventana_abierta = lambda f: abierta.pop(0) if abierta else False
    j.pasos(5)
    assert teclas.count("i") == 2                          # la primera no la tomó: otra vez, y al verla cerrada, ninguna más
    assert "cerrada" in j.motivos("ventana_equipamiento")
    assert not ventanas.equipamiento_abierto(np.zeros((600, 800, 3), np.uint8))


def test_al_entrar_a_un_canal_mira_la_ventana_enseguida():
    j = comun()
    j.pasos(1)
    vistas = []
    j._ventana_abierta = lambda f: vistas.append(j.t) or False
    j.ch = 4
    j.pasos(2.5)
    assert vistas                                          # antes de los 3 s de siempre


def test_encuentra_las_cruces_y_recorta_el_inventario():
    import cv2
    from pathlib import Path
    from core import ventanas
    f = cv2.imread(str(Path(__file__).parent / "datos" / "inventario_abierto.png"))
    assert ventanas.cruz(f, "equipamiento") == (782, 17) and ventanas.cruz(f, "inventario") == (782, 205)
    assert ventanas.recorte_inventario(f).shape[:2] == (702, 354)          # hasta el borde derecho del cuadro
