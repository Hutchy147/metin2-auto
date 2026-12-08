from core.filtro_pos import FiltroPos


class Reloj:
    def __init__(self):
        self.t = 0.0


def armar(lecturas, w=True, vel=4.0, rumbo=0.0, **kw):
    r, it = Reloj(), iter(lecturas)
    f = FiltroPos(lambda: next(it), lambda: r.t, lambda: w, lambda: vel, lambda: rumbo, **kw)
    return f, r


def test_una_lectura_normal_pasa():
    f, r = armar([(10, 10), (12, 10)])
    assert f.leer() == (10, 10)
    r.t = 1.0
    assert f.leer() == (12, 10)


def test_un_salto_imposible_se_descarta():
    f, r = armar([(10, 10), (60, 10)])
    f.leer()
    r.t = 0.5
    assert f.leer() == (12, 10) and f.stats["rechazadas"] == 1      # predice con W apretada: 4 u/s × 0,5 s


def test_si_el_salto_se_repite_es_real_y_se_acepta():
    f, r = armar([(10, 10), (60, 10), (60, 10), (60, 10), (60, 10)])
    f.leer()
    for i in range(1, 5):
        r.t = i * 0.1
        res = f.leer()
    assert res == (60, 10)


def test_lectura_nula_con_w_predice_y_a_los_3_segundos_da_none():
    f, r = armar([(0, 0), None, None], prediccion_s=2.5)
    f.leer()
    r.t = 1.0
    assert f.leer() == (4, 0)
    r.t = 3.0
    assert f.leer() is None


def test_lectura_nula_sin_w_o_sin_lectura_previa_da_none():
    f, r = armar([None])
    assert f.leer() is None
    f2, r2 = armar([(0, 0), None], w=False)
    f2.leer()
    r2.t = 1.0
    assert f2.leer() is None


def test_sin_velocidad_medida_no_filtra_nada():
    f, r = armar([(0, 0), (100, 100)], vel=0.0)
    f.leer()
    r.t = 0.1
    assert f.leer() == (100, 100)
