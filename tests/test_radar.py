import cv2
import numpy as np

from core import radar
from core.radar import Radar, Registro, a_mundo, puntos_verdes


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


def test_registro_aparece_persiste_y_desaparece(tmp_path):
    reg = Registro(tmp_path / "v.csv", "6")
    n, i = reg.actualizar((0, 0), [(100, 100)], 0.0)
    assert len(n) == 1 and not i
    n, i = reg.actualizar((0, 0), [(104, 98)], 1.5)       # misma veta, otra lectura
    assert not n and not i
    for t in (3, 4.5, 6):
        n, i = reg.actualizar((0, 0), [], t)
    assert len(i) == 1                                    # a los 3 escaneos sin verla
    lineas = (tmp_path / "v.csv").read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 3 and "aparece" in lineas[1] and "desaparece" in lineas[2]


def test_radar_guarda_el_cartel_de_la_veta_nueva(tmp_path):
    f = frame_con((740, 70))
    cartel = np.zeros((10, 10, 3), np.uint8)
    r = Radar(lambda: f, Registro(tmp_path / "v.csv"), lambda fr: (200, 806), lambda px: cartel,
              tmp_path / "c", avisar=lambda s: None)
    res = r.ciclo(10.0)
    assert len(res["nuevas"]) == 1 and len(list((tmp_path / "c").glob("*.png"))) == 1
    assert r.ciclo(11.0)["nuevas"] == []                  # ya conocida: no vuelve a pasar el mouse


def test_sin_leer_la_posicion_igual_pasa_el_mouse_por_la_veta(tmp_path):
    visitas = []
    cartel = np.zeros((10, 10, 3), np.uint8)
    r = Radar(lambda: frame_con((740, 70)), Registro(tmp_path / "v.csv"), lambda fr: None,
              lambda px: visitas.append(px) or cartel, tmp_path / "c", avisar=lambda s: None)
    res = r.ciclo(0.0)
    assert res["jugador"] is None and len(res["nuevas"]) == 1 and len(visitas) == 1


def test_no_vuelve_a_mover_el_mouse_antes_de_la_espera(tmp_path):
    visitas = []
    frames = [frame_con((740, 70)), frame_con((740, 70), (700, 40))]
    it = iter(frames)
    r = Radar(lambda: next(it), Registro(tmp_path / "v.csv"), lambda fr: (200, 806),
              lambda px: visitas.append(px) or None, avisar=lambda s: None)
    r.ciclo(0.0)
    r.ciclo(2.0)                      # veta nueva, pero hace 2 s que pasó el mouse
    assert len(visitas) == 1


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
    assert valor_de("Veta de Lágrima de Cielo") == 4 and valor_de("Veta de Ébano") == 3
    assert valor_de("Veta de Diamante") == 2 and valor_de("veta de oro blanco") == 1
    assert valor_de("Veta de Conchas fósiles") == 0 and valor_de("Veta de Cristal") == 0
    assert valor_de("(nombre nuevo)") == 1


def test_sin_diferencia_de_valor_va_a_la_mas_cercana():
    cerca, lejos = _v("Veta de Diamante", 10, 10), _v("Veta de Diamante", 200, 200)
    assert elegir_veta([lejos, cerca], (0, 0)) is cerca


def test_las_que_no_sirven_no_se_eligen():
    assert elegir_veta([_v("Veta de Cristal", 1, 1), _v("Veta de Amatista", 2, 2)], (0, 0)) is None


def test_un_diamante_gana_a_un_cristal_algo_mas_cerca():
    oro, diamante = _v("Veta de Oro Blanco", 20, 0), _v("Veta de Diamante", 100, 0)
    assert elegir_veta([oro, diamante], (0, 0)) is diamante


def test_un_diamante_demasiado_lejos_pierde_contra_una_veta_pegada():
    oro, lagrima = _v("Veta de Oro Blanco", 5, 0), _v("Veta de Lágrima de Cielo", 900, 0)
    assert elegir_veta([oro, lagrima], (0, 0)) is oro


def test_los_valores_se_pueden_pisar_desde_la_config():
    cristal, diamante = _v("Veta de Cristal", 20, 0), _v("Veta de Diamante", 200, 0)
    assert elegir_veta([cristal, diamante], (0, 0), {"cristal": 10}) is cristal


def test_nombre_tapado_por_un_cartel_del_juego_se_vuelve_a_leer(tmp_path, monkeypatch):
    """Al entrar al canal, «Evento … ha comenzado» tapó medio nombre: no se la da por leída; se reintenta y se identifica."""
    import core.radar as mod
    lecturas = iter([{"nombre": None, "recorte": None, "x": 205, "y": 790},
                     {"nombre": "Veta de Lágrima de Cielo", "recorte": None, "x": 205, "y": 790}])
    monkeypatch.setattr(mod.cartel_mod, "leer_cartel", lambda img, p: next(lecturas))
    cartel = np.zeros((10, 10, 3), np.uint8)
    r = Radar(lambda: frame_con((740, 70)), Registro(tmp_path / "v.csv"), lambda fr: (200, 806), lambda px: cartel,
              tmp_path / "c", avisar=lambda s: None)
    r.ciclo(0.0)
    v = r.registro.vetas[0]
    assert not v.exacta and r.pendientes == []
    r.ciclo(0.0 + mod.ESPERA_ENTRE_HOVERS + 0.1)
    assert v.exacta and v.nombre == "Veta de Lágrima de Cielo" and r.pendientes == [v]
