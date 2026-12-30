"""29/12 13:33: la Lágrima se agotó y las dos cuentas se pasaron el mouse más de dos minutos buscándola, seis veces cada una."""
import os

import cv2
import numpy as np

from core.minero import BUSCAR, CONFIRMAR_INICIO, GOLPEA, MINAR, PICAR, REUBICAR, TRABADO, Minero
from core.tablero import RECIENTE, SE_FUE, Tablero
from tests.test_minero import lagrima


def dos(tmp_path):
    t = [1000.0]
    return t, Tablero(str(tmp_path), reloj=lambda: t[0]), Tablero(str(tmp_path), reloj=lambda: t[0])


def test_cada_cuenta_sabe_cuantas_veces_no_la_vio_la_otra(tmp_path):
    t, a, b = dos(tmp_path)
    assert a.sin_verla("lider", 1, 173, 826, 1) == 0
    assert b.sin_verla("segunda", 1, 173, 827, 1) == 1     # la misma veta, leída con una unidad de diferencia
    assert a.sin_verla("lider", 1, 173, 826, 2) == 1
    assert b.sin_verla("segunda", 2, 173, 827, 1) == 0     # otro canal
    assert b.sin_verla("segunda", 1, 212, 861, 1) == 0     # otra veta
    t[0] += RECIENTE + 1
    assert b.sin_verla("segunda", 1, 173, 827, 1) == 0     # viejo
    assert a.sin_verla("lider", None, 173, 826, 1) == 0


def test_un_archivo_roto_de_la_otra_no_molesta(tmp_path):
    _t, a, _b = dos(tmp_path)
    (tmp_path / "sin_roca_segunda.json").write_text("{", encoding="utf-8")
    assert a.sin_verla("lider", 1, 173, 826, 1) == 0


def sola(otra):
    """Una Lágrima que ya picó y que desaparece; `otra` es lo que dice la segunda cuenta."""
    j, dicho = lagrima(), []
    j.sin_verla = lambda v, n: dicho.append(n) or otra
    j.hasta(MINAR)
    j.roca = None
    return j, dicho


def veces(j):
    j._entrar(PICAR, "test")
    fin = j.t + 120
    while j.estado != BUSCAR and j.t < fin:
        j.pasos(j.cfg.cada)
    assert j.estado == BUSCAR
    return [m for m, _d in j.casos].count("sin_roca")


def test_si_ninguna_la_ve_alcanza_con_dos_veces_cada_una():
    j, dicho = sola(otra=2)
    assert veces(j) == 2 and dicho == [0, 1, 2, SE_FUE]
    assert j.motivos("deja_veta") == ["desaparecio"]


def test_si_la_otra_ya_la_dejo_alcanza_con_una():
    assert veces(sola(otra=SE_FUE)[0]) == 1


def test_si_la_otra_la_esta_picando_se_insiste_como_antes():
    assert veces(sola(otra=0)[0]) == 6


def test_nada_para_extraer_tambien_le_avisa_a_la_otra():
    j, dicho = sola(otra=0)
    j.pasos(1, "nada")
    assert dicho[-1] == SE_FUE


def test_lejos_de_la_veta_no_la_da_por_ida_por_lo_que_diga_la_otra():
    j, _d = sola(otra=SE_FUE)
    j.pos, j.posicion, j._sin_roca = (520, 500), (520, 500), 1
    j.distancia = lambda v: 15.0
    j.veta.en_pantalla = False
    assert not j._sin_roca_salida(True) and j.veta is not None


def test_cierra_el_inventario_que_quedo_abierto():
    """La líder minó cinco minutos con el inventario abierto: el título de equipamiento no estaba y nadie lo cerraba."""
    f = cv2.imread(os.path.join(os.path.dirname(__file__), "datos", "inventario_abierto.png")).copy()
    f[:190, 600:] = 0                                      # la ventana de equipamiento, ya cerrada
    j = lagrima()
    j.pasos(1)
    clics = len(j.clics)
    assert j._cerrar_inventario(f) and [c[1:] for c in j.clics[clics:]] == [(782, 205)]
    assert not j._cerrar_inventario(np.zeros((600, 800, 3), np.uint8))


def test_mientras_se_cuenta_la_lagrima_no_se_lo_cierra():
    j, vistos = lagrima(), []
    j._cerrar_inventario = lambda f: vistos.append(1) or False
    j.pausar_ventana(40.0)
    j.pasos(10)
    assert not vistos
    j.pausar_ventana(0.0)
    j._ventana_mirada = float("-inf")
    j.pasos(1)
    assert vistos


def test_mira_cuando_la_termino_la_otra(tmp_path):
    t, a, b = dos(tmp_path)
    b.sin_verla("segunda", 5, 122, 807, 2)
    assert a.la_dejo("lider", 5, 122, 806) is None         # no la ve, pero no la terminó
    b.sin_verla("segunda", 5, 122, 807, SE_FUE)
    t[0] += 7
    assert a.la_dejo("lider", 5, 122, 806) == 7 and b.la_dejo("segunda", 5, 122, 807) is None
    assert a.la_dejo("lider", 4, 122, 806) is None and a.la_dejo("lider", 5, 160, 806) is None
    t[0] += RECIENTE
    assert a.la_dejo("lider", 5, 122, 806) is None


def picando(la_dejo):
    j = lagrima()
    j.sin_verla, j.la_dejo = lambda v, n: SE_FUE, lambda v: la_dejo(j)
    return j.hasta(MINAR)


def test_si_la_otra_la_termino_no_se_queda_esperando_un_mensaje():
    """29/12 16:36: el «Nada para extraer» le salió solo a la segunda."""
    j = picando(lambda j: 1.0)
    j.roca = None                                          # el punto del minimapa sigue un rato
    t = j.t
    while j.estado != BUSCAR and j.t < t + 60:
        j.pasos(j.cfg.cada)
    assert j.estado == BUSCAR and j.t - t < 25
    assert "la_otra_la_termino" in j.motivos("sin_resultado")


def test_si_despues_de_eso_tuvo_un_resultado_sigue_picando():
    """La otra se fue porque no veía la roca; esta la sigue picando con éxito."""
    j = picando(lambda j: 50.0)
    j.pasos(12)
    assert j.estado == MINAR and j.motivos("sin_resultado") == []


def test_cuenta_la_lagrima_aunque_el_chat_no_diga_que_se_agoto():
    """29/12 16:37: se fue porque la roca ya no estaba y el panel siguió mostrando el total de antes."""
    for exito in (True, False):
        contó = []
        j = lagrima().hasta(MINAR)
        j.contar = lambda c=contó: c.append(1)
        j.sin_verla = lambda v, n: SE_FUE
        if exito:
            j.pasos(0.1, "satisfactoria")
        j.roca = None
        veces(j)
        j.pasos(1.0)
        assert j.motivos("deja_veta") == ["desaparecio"] and len(contó) == int(exito)


def test_contar_no_cuenta_como_no_poder_leer_la_posicion():
    """29/12 17:46 y 18:35: avisó «no puedo leer la posición» por los 14 s que tardó en contar."""
    j = lagrima().hasta(MINAR)
    j.contar = lambda: j._pasar(14.0)
    j._entrar(BUSCAR, "test")
    j._toca_contar = True
    antes = j.t
    j.paso()
    assert j.t - antes >= 14.0 and j.reloj() - j._desde < 1.0


def callado(antes):
    """La ve picar, pero el chat no contesta; `antes`: si ya le había contestado en esa veta."""
    j = lagrima()
    j.cfg.intento_largo = 33.0
    j.hasta(MINAR)
    if antes:
        j.pasos(20)
        j.pasos(0.1, "fallo", "puntos")
        j.hasta(MINAR)
    j.eventos.clear()
    fin = j.t + 45
    while not j.motivos("sin_resultado") and j.t < fin:
        j.pasos(j.cfg.cada)
    j.pasos(j.cfg.cada)
    return j


def test_sin_ninguna_respuesta_en_la_veta_se_cambia_de_lugar():
    """29/12 20:35: con diez alrededor tomó por suyos los golpes de los vecinos, tres intentos de 33 s en el mismo lugar."""
    j = callado(antes=False)
    assert j.motivos("sin_resultado") == ["sin_causa"] and "reubicar" in j.estados()


def test_si_ya_le_habia_contestado_prueba_una_vez_mas_ahi():
    j = callado(antes=True)
    assert j.motivos("sin_resultado") == ["sin_causa"] and "reubicar" not in j.estados()


def test_si_no_hay_otro_lugar_libre_vuelve_a_picar_donde_esta():
    """29/12 21:26: con 8 alrededor se quedó 50 s buscando un hueco, sin picar."""
    j = lagrima()
    j.cfg.intento_largo = 33.0
    j.hasta(MINAR)
    j.otro = False
    fin = j.t + 45
    while not j.motivos("sin_resultado") and j.t < fin:
        j.pasos(j.cfg.cada)
    clics = len(j.clics)
    j.pasos(5)
    assert len(j.clics) == clics + 1 and j.estado == MINAR


def buscando_lugar():
    """Se creyó trabado al lado de la roca y no hay otro lugar libre."""
    j = lagrima()
    j.otro = False
    j.hasta(CONFIRMAR_INICIO)
    j.medida = TRABADO
    j.hasta(REUBICAR)
    j.medida = GOLPEA
    return j


def test_si_responde_mientras_busca_lugar_estaba_picando():
    """29/12 21:28: «fallo» a los 22 s de creerse trabado, y siguió buscando lugar sin picar."""
    j = buscando_lugar()
    j.pasos(3)
    assert j.estado == REUBICAR
    j.pasos(0.1, "fallo", "puntos")
    assert "respondio" in [d.get("resultado") for n, d in j.eventos if n == "estado"] and j.estado != REUBICAR


def test_si_se_agota_mientras_busca_lugar_la_deja():
    j = buscando_lugar()
    j.pasos(3)
    j.pasos(0.1, "nada")
    assert j.motivos("deja_veta") == ["agotada"]


def test_trabado_sin_otro_lugar_prueba_de_nuevo_a_los_diez_segundos():
    j = buscando_lugar()
    clics = len(j.clics)
    j.pasos(6)
    assert j.estado == REUBICAR and len(j.clics) == clics
    j.pasos(9)
    assert len(j.clics) == clics + 1 and j.estado == MINAR


def test_si_deja_de_ver_la_roca_al_buscar_para_donde_correrse_no_se_rompe():
    """29/12 21:37: con veinte alrededor se cortó la minería de las dos cuentas por un error."""
    j = lagrima().hasta(MINAR)
    j._roca, j._pasitos = (430, 300), 0
    j._alrededor = lambda f: setattr(j, "_roca", None)
    assert Minero._hacerse_a_un_lado(j, np.zeros((600, 800, 3), np.uint8)) is False


def test_si_conto_hace_poco_queda_pendiente():
    """30/12 01:46: contó a las 01:43, sacó uno más en la veta siguiente y no lo sumó."""
    j, veces_ = lagrima().hasta(MINAR), []
    j.contar = lambda: veces_.append(j.t)
    j.puntos, j._contado, j._toca_contar = [], j.t - 160, True
    j._dejar("test")
    j._toca_contar, t = True, j.t
    j.pasos(120)
    assert veces_ == []
    j.pasos(40)
    assert len(veces_) == 1 and 139 <= veces_[0] - t <= 145
    j.pasos(400)
    assert len(veces_) == 1


def test_una_lagrima_a_la_que_no_se_llega_no_lo_deja_girando():
    """30/12 02:41, CH2 (209,876): una pared que no se ve y la líder chocando sin tope, sin mirar los otros canales."""
    j = lagrima(llega=False).pasos(150)
    assert j.estado == "ir" and j.motivos("deja_veta") == []
    j.pasos(60)
    assert j.motivos("deja_veta") == ["inalcanzable"] and len(j.motivos("inalcanzable")) == 8
    j.pasos(120)
    assert j.estado == BUSCAR and j.motivos("deja_veta") == ["inalcanzable"]     # no la vuelve a elegir enseguida
