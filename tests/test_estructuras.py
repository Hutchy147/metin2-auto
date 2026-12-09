import math

from tools.estructuras import agrupar, caja, choques_de_traza, obstaculo


def test_un_choque_es_la_w_apretada_con_la_posicion_quieta_despues_de_avanzar():
    filas = [(0.0, 100, 100, "w"), (0.5, 102, 100, "w"), (1.0, 104, 100, "w"),
             (1.5, 104, 100, "w"), (2.0, 104, 100, "w"), (2.6, 104, 100, "w"), (3.0, 104, 100, "")]
    c = choques_de_traza(filas)
    assert len(c) == 1
    x, y, rumbo = c[0]
    assert (x, y) == (104, 100) and abs(rumbo) < 1e-6


def test_parado_sin_la_w_o_sin_haber_avanzado_no_es_un_choque():
    assert choques_de_traza([(t * 0.5, 100, 100, "w") for t in range(8)]) == []      # nunca avanzó: no hay rumbo
    assert choques_de_traza([(0, 100, 100, "w"), (1, 103, 100, "w")] + [(2 + t, 103, 100, "") for t in range(5)]) == []


def test_el_obstaculo_queda_por_delante_en_el_rumbo_del_empuje():
    x, y = obstaculo((100, 100, math.pi / 2))
    assert abs(x - 100) < 1e-6 and y > 100


def test_agrupa_los_cercanos_y_separa_los_lejanos():
    g = agrupar([(100, 100), (104, 100), (108, 101), (200, 50)])
    assert sorted(len(x) for x in g) == [1, 3]


def test_la_caja_deja_margen_y_un_tamano_minimo():
    x0, y0, x1, y1 = caja([(100, 100), (110, 104)], margen=3)
    assert (x0, x1) == (97, 113) and (y0, y1) == (97, 107)
    x0, y0, x1, y1 = caja([(100, 100)], margen=1, minimo=6)
    assert x1 - x0 >= 6 and y1 - y0 >= 6
