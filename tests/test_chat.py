"""El chat: clase de cada línea por su texto, y solo las que entraron. Las líneas son recortes de capturas reales."""
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import chat

RAIZ = Path(__file__).resolve().parent.parent
LINEAS = Path(__file__).resolve().parent / "fixtures" / "chat" / "lineas"
# las 105 capturas contadas a mano; están solo en la PC principal, no se suben
REALES = [p for p in sorted((RAIZ / "vetas" / "chat_nuevo").glob("*.png")) if p.stem < "chat_20261212"]
ABAJO, PASO = 551, 15


def _texto(nombre):
    m = cv2.imread(str(LINEAS / f"{nombre}.png"), cv2.IMREAD_GRAYSCALE) > 127
    if nombre != "online":
        return m
    linea = np.zeros((8, 452), bool)                                # «… está online.» con un nombre inventado
    linea[:, 2:30:3] = True
    linea[:, 34:34 + m.shape[1]] = m
    return linea


def pantalla(*nombres, semilla=0, color=chat.COLOR, apagado=1.0):
    """Cuadro de 800×600 con esas líneas, la última abajo de todo. None deja el lugar de una línea de otro color."""
    f = np.random.default_rng(semilla).integers(20, 150, (600, 800, 3), np.uint8)
    for i, n in enumerate(reversed(nombres)):
        m, c = (_texto("grupo"), (120, 255, 120)) if n is None else (_texto(n), color)
        y = ABAJO - i * PASO
        zona = f[y:y + m.shape[0], 108:560]
        zona[m] = (apagado * np.array(c) + (1 - apagado) * zona[m]).astype(np.uint8)
    return f


def clases(lineas):
    return [l.clase for l in lineas]


def leer(*cuadros, diario=None):
    """Clases nuevas que da cada cuadro después del primero."""
    lector = chat.LectorChat(diario)
    return [clases(lector.leer(pantalla(*c, semilla=i))) for i, c in enumerate(cuadros)][1:]


@pytest.mark.parametrize("nombre, clase", [
    ("fallo", "fallo"), ("satisfactoria", "satisfactoria"), ("nada", "nada"), ("finalizada", "finalizada"),
    ("no_es_tuyo", "no_es_tuyo"), ("puntos_1", "puntos"), ("puntos_5", "puntos"), ("recibido_lagrima", "recibido"),
    ("recibido_ebano", "recibido"), ("recibido_diamante", "recibido"), ("online", "ajena"), ("grupo", "ajena"),
    ("satisfactoria_tapada", "satisfactoria"), ("puntos_tapada", "puntos"),
])
def test_cada_linea_da_su_clase(nombre, clase):
    assert clases(chat.leer_lineas(pantalla(nombre))) == [clase]


def test_el_bug_un_recibido_nuevo_con_un_fallo_viejo_a_la_vista():
    lleno = ("fallo", "puntos_1", "fallo", "puntos_2")
    assert leer(lleno, lleno[1:] + ("recibido_lagrima",)) == [["recibido"]]


def test_lo_que_ya_estaba_al_arrancar_no_es_nuevo():
    assert leer(("fallo", "puntos_1"), ("fallo", "puntos_1")) == [[]]


def test_resultado_y_puntos_entran_juntos_y_salen_los_dos():
    assert leer(("fallo", "puntos_2"), ("satisfactoria", "puntos_3")) == [["satisfactoria", "puntos"]]
    assert leer(("fallo", "puntos_2"), ("fallo", "puntos_2", "fallo", "puntos_3")) == [["fallo", "puntos"]]


def test_con_el_chat_lleno_otro_intento_igual_se_distingue_por_el_numero_de_puntos():
    assert leer(("fallo", "puntos_2"), ("fallo", "puntos_3")) == [["fallo", "puntos"]]


def test_la_misma_linea_repetida_abajo_es_nueva():
    assert leer(("nada",), ("nada", "nada")) == [["nada"]]


def test_el_chat_de_otro_jugador_empuja_las_lineas_pero_no_las_hace_nuevas():
    assert leer(("fallo", "puntos_1"), ("fallo", "puntos_1", None), ("puntos_1", None, None, "nada")) == [[], ["nada"]]


def test_las_lineas_que_se_van_por_arriba_no_cuentan_y_una_repetida_despues_si():
    assert leer(("nada", "finalizada"), ("finalizada",), (), ("nada",)) == [[], [], ["nada"]]


def test_abrir_el_chat_muestra_lineas_viejas_que_no_son_nuevas():
    viejas = ("fallo", "puntos_1", "nada")
    assert leer(viejas, ("nada",), viejas) == [[], []]
    assert leer(viejas, (), viejas, viejas + ("finalizada",)) == [[], [], ["finalizada"]]


def test_una_linea_que_se_apaga_no_se_lee_como_nueva():
    lector = chat.LectorChat()
    lector.leer(pantalla("fallo", "puntos_1"))
    for paso in range(1, 21):
        assert lector.leer(pantalla("fallo", "puntos_1", semilla=paso, apagado=1 - paso / 20)) == []


def test_un_cartel_que_tapa_el_principio_no_genera_lineas_nuevas():
    assert leer(("satisfactoria",), ("satisfactoria_tapada",), ("satisfactoria",)) == [[], []]


def test_la_ajena_se_guarda_una_sola_vez_y_las_conocidas_no():
    class Falso:
        casos = []

        def caso(self, motivo, frame, **contexto):
            self.casos.append((motivo, frame.shape))
    diario = Falso()
    assert leer((), ("online",), ("online", "nada"), ("online", "nada", "online"), ("grupo",), diario=diario) == \
        [["ajena"], ["nada"], ["ajena"], ["ajena"]]
    assert [m for m, _ in diario.casos] == ["chat_ajena_1", "chat_ajena_2"]
    assert all(alto < 20 for _, (alto, _ancho, _c) in diario.casos)      # solo la línea, no el chat entero


def test_un_cuadro_que_no_llega_no_borra_la_referencia():
    lector = chat.LectorChat()
    lector.leer(pantalla("nada"))
    assert lector.leer(None) == []
    assert lector.leer(pantalla("nada", "finalizada"))[0].clase == "finalizada"


@pytest.mark.skipif(not REALES, reason="las capturas reales están solo en la PC principal")
def test_capturas_reales():
    total = Counter()
    for p in REALES:
        im = cv2.imdecode(np.fromfile(str(p), np.uint8), 1)
        f = np.zeros((600, 800, 3), np.uint8)
        f[300:300 + im.shape[0], :560] = im
        total.update(clases(chat.leer_lineas(f)))
    assert dict(total) == {"fallo": 63, "puntos": 74, "nada": 12, "finalizada": 10, "satisfactoria": 8, "recibido": 8,
                           "no_es_tuyo": 2, "ajena": 6}
