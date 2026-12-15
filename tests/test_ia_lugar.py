"""IA de dónde pararse: rasgos, entrenamiento, elección y lo que anota el minero."""
import random

from core import ia_lugar, lugar
from core import minero as m
from core.minero import MINAR, PICAR, REUBICAR
from tests.test_minero import lagrima


def _lugares(fr):
    return [lugar.Lugar(k, (0, 0), f >= lugar.OCUPADO, False, f) for k, f in enumerate(fr)]


def _sintetico(n=400, semilla=1):
    """Pica si el punto y sus costados están quietos; con alguien al lado, casi nunca."""
    rnd, X, y = random.Random(semilla), [], []
    for _ in range(n):
        fr = [rnd.choice((0.0, 0.0, 0.02, 0.25)) for _ in range(16)]
        k, desde = rnd.randrange(16), rnd.randrange(16)
        x = ia_lugar.rasgos(fr, k, desde)
        X.append(x)
        y.append(int(rnd.random() < (0.9 if x[1] < 0.5 else 0.15)))
    return X, y


def test_texto_y_lectura_van_y_vuelven():
    fr = [i / 100 for i in range(16)]
    k, desde, leido = ia_lugar.leer(ia_lugar.texto(3, 5, fr))
    assert (k, desde) == (3, 5) and leido == [round(v, 3) for v in fr]
    assert "," not in ia_lugar.texto(3, 5, fr)                  # va en una columna del CSV


def test_aprende_que_con_alguien_al_costado_no_pica_y_elige_el_hueco_ancho():
    mod = ia_lugar.entrenar(*_sintetico())
    assert mod.pesos[ia_lugar.NOMBRES.index("costados")] < -1
    fr = [0.0] * 16
    fr[3] = fr[5] = 0.25                                       # 4 está libre pero entre dos que pican
    libres = {k for k, f in enumerate(fr) if f < lugar.OCUPADO}
    assert mod.mejor(_lugares(fr), 4, libres) not in (3, 4, 5)


def test_la_eleccion_usa_el_modelo_si_hay():
    mod = ia_lugar.entrenar(*_sintetico())
    fr = [0.0] * 16
    fr[1] = fr[3] = 0.25
    k = lugar.elegir(_lugares(fr), 2, (), mod)
    assert k not in (1, 2, 3) and fr[(k - 1) % 16] == fr[(k + 1) % 16] == 0.0     # no se mete entre los dos que pican


def test_sin_suficientes_datos_no_se_carga(tmp_path):
    ruta = tmp_path / "m.json"
    ia_lugar.Modelo([0.0] * 9, n=5).guardar(ruta)
    assert ia_lugar.cargar(ruta) is None
    ia_lugar.Modelo([0.0] * 9, n=50).guardar(ruta)
    assert ia_lugar.cargar(ruta) is not None


def _intentos(j):
    return [(d["mensaje"], d["resultado"]) for n, d in j.eventos if n == "intento_lugar"]


def test_el_minero_anota_el_intento_que_pico():
    j = lagrima(ia_lugar=False)
    j.hasta(PICAR)
    j._anillo = (j.t, 4, [0.0] * 16)
    j.hasta(MINAR).pasos(5, m.chat.FALLO, m.chat.PUNTOS)
    (msg, res), = _intentos(j)
    assert res.startswith("pica") and ia_lugar.leer(msg)[2] == [0.0] * 16


def test_el_minero_anota_el_intento_trabado():
    j = lagrima(ia_lugar=False)
    j.medida = m.TRABADO
    j.hasta(PICAR)
    j._anillo = (j.t, 4, [0.0] * 16)
    j.hasta(REUBICAR)
    (_msg, res), = _intentos(j)
    assert res == "no:trabado"


def test_las_muestras_de_roca_se_guardan_cada_tanto_en_formato_yolo(tmp_path):
    import numpy as np
    from core.ia_rocas import Muestras
    t = [0.0]
    mu = Muestras(tmp_path, cada=20.0, tope=2, reloj=lambda: t[0])
    f = np.zeros((600, 800, 3), np.uint8)
    assert mu(f, (400, 300), "Veta de Ébano") and not mu(f, (400, 300))      # la segunda, muy pronto
    t[0] = 30.0
    assert mu(f, (100, 500)) and not (t.__setitem__(0, 60.0) or mu(f, (1, 1)))  # tope
    etiqueta = sorted((tmp_path / "labels").glob("*.txt"))[0].read_text().split()
    assert etiqueta[0] == "0" and float(etiqueta[1]) == 0.5 and float(etiqueta[2]) == 0.5
    assert not mu("cuadro", (1, 1))
