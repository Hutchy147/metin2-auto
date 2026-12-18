import numpy as np

from core import radar
from core.radar import a_mundo, puntos_verdes


def frame_con(*puntos, texto=False):
    f = np.full((600, 800, 3), 60, np.uint8)
    for (x, y) in puntos:
        f[y:y + 3, x:x + 3] = (100, 245, 128)
    if texto:  # trazos finos como un cartel
        for k in range(10):
            f[80, 680 + k * 4] = (100, 245, 128)
    return f


def test_detecta_el_punto_y_lo_ubica():
    p = puntos_verdes(frame_con((740, 70)))
    assert len(p) == 1 and abs(p[0][0] - 741) < 1 and abs(p[0][1] - 71) < 1


def test_ignora_trazos_de_cartel_y_puntos_fuera_del_circulo():
    assert puntos_verdes(frame_con(texto=True)) == []
    assert puntos_verdes(frame_con((680, 100))) == []   # fuera del radio


def test_a_mundo_usa_2_unidades_por_pixel():
    assert a_mundo((200, 800), (radar.CENTRO[0] + 10, radar.CENTRO[1] - 4)) == (220, 792)


def test_coincide_con_los_carteles_reales():
    # (posición del jugador, punto verde en px, coordenada que decía el cartel)
    for jug, dot, real in [((158, 841), (759.5, 75.5), (214, 854)), ((158, 846), (768.5, 58.5), (231, 825))]:
        x, y = a_mundo(jug, dot)
        assert abs(x - real[0]) <= 3 and abs(y - real[1]) <= 3


def test_detecta_la_veta_oscura_de_una_captura_real():
    import cv2
    from pathlib import Path
    mm = cv2.imread(str(Path(__file__).parent / "fixtures" / "radar" / "minimapa_veta_oscura.png"))
    f = np.zeros((600, 800, 3), np.uint8)
    f[18:18 + mm.shape[0], 653:653 + mm.shape[1]] = mm      # el flechazo queda en el centro (731, 68)
    p = puntos_verdes(f)
    assert len(p) == 1 and abs(p[0][0] - 764) < 2 and abs(p[0][1] - 72) < 2
    assert 160 < a_mundo((100, 800), p[0])[0] < 175   # unas 33 px = ~66 unidades al este


def test_separa_dos_vetas_pegadas_en_diagonal():
    import cv2
    from pathlib import Path
    p = Path(__file__).parent / "fixtures" / "radar" / "pantalla_dos_vetas.png"
    pantalla = cv2.imread(str(p))
    f = np.zeros((600, 800, 3), np.uint8)
    f[:pantalla.shape[0], :min(800, pantalla.shape[1])] = pantalla[:, :800]
    assert len(puntos_verdes(f)) == 2


from core.radar import Veta, elegir_veta, valor_de


def _v(nombre, x, y):
    v = Veta.__new__(Veta)
    v.nombre, v.x, v.y = nombre, x, y
    return v


def test_el_valor_se_busca_por_parte_del_nombre():
    assert valor_de("Veta de Lágrima de Cielo") == 4 and valor_de("Veta de Ébano") == 2
    assert valor_de("Veta de Diamante") == 3 and valor_de("veta de oro blanco") == 0      # 18/12: Mateo lo sacó
    assert valor_de("Veta de Conchas fósiles") == 0 and valor_de("Veta de Cristal") == 0
    assert valor_de("(nombre nuevo)") == 1


def test_sin_diferencia_de_valor_va_a_la_mas_cercana():
    cerca, lejos = _v("Veta de Diamante", 10, 10), _v("Veta de Diamante", 200, 200)
    assert elegir_veta([lejos, cerca], (0, 0)) is cerca


def test_las_que_no_sirven_no_se_eligen():
    assert elegir_veta([_v("Veta de Cristal", 1, 1), _v("Veta de Amatista", 2, 2)], (0, 0)) is None


def test_un_diamante_gana_a_un_ebano_algo_mas_cerca():
    ebano, diamante = _v("Veta de Ébano", 20, 0), _v("Veta de Diamante", 100, 0)
    assert elegir_veta([ebano, diamante], (0, 0)) is diamante


def test_una_lagrima_demasiado_lejos_pierde_contra_una_veta_pegada():
    diamante, lagrima = _v("Veta de Diamante", 5, 0), _v("Veta de Lágrima de Cielo", 900, 0)
    assert elegir_veta([diamante, lagrima], (0, 0)) is diamante


def test_los_valores_se_pueden_pisar_desde_la_config():
    cristal, diamante = _v("Veta de Cristal", 20, 0), _v("Veta de Diamante", 200, 0)
    assert elegir_veta([cristal, diamante], (0, 0), {"cristal": 10}) is cristal
