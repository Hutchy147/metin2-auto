"""Los baúles del rompecabezas de pez en la tienda (Mateo, 29/12): mismo dibujo, precio distinto. Lo único que no puede pasar es que un baúl
quede con el precio de otro."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import tienda as T
from core import ventanas
from tests.test_tienda import INV, PRECIO, Juego, casillero

F = Path(__file__).parent / "fixtures" / "baules"
PRECIOS = {"baul_g": 25_317_600, "baul_m": 16_500_000, "baul_p": 7_250_000}
VACIA = [None] * 45


CARTELITO = {k: cv2.imread(str(F / f"cartelito_{l}.png")) for k, (l, _) in T.BAULES.items()}      # reales, del 27/12: 212×106


def con_cartelito(imagen, f=None, x=60, y=400):
    """`f` (o un cuadro negro) con un cartelito, como si el mouse estuviera sobre un baúl."""
    f = np.zeros((600, 800, 3), np.uint8) if f is None else f
    f[y:y + imagen.shape[0], x:x + imagen.shape[1]] = imagen
    return f


class Baules(Juego):
    """El juego de la tienda, con baúles que solo se distinguen apoyando el mouse. `sale(clave, vez)`: de qué baúl es el
    cartelito que se ve, o None."""

    def __init__(self, *claves, sale=lambda clave, vez: clave, otros=()):
        super().__init__(paginas=[[None, *otros, *claves] + [None] * (44 - len(otros) - len(claves)), VACIA, VACIA, VACIA])
        self.sale, self.visto, self.vistas = sale, None, {}

    @staticmethod
    def poner(f, c, q):
        Juego.poner(f, c, T.dibujo(q) if q else q)

    def mover(self, x, y):
        i = casillero((x, y), INV, T.INV_CELDA, 9)
        clave = self.paginas[self.pagina][i] if i is not None else None
        self.visto = None
        if clave in T.BAULES:
            self.vistas[i] = self.vistas.get(i, 0) + 1
            self.visto = self.sale(clave, self.vistas[i])

    def cuadro(self):
        f = super().cuadro()
        return con_cartelito(CARTELITO[self.visto], f) if self.visto else f

    def tendero(self, precios=PRECIOS, dice=None, **k):
        t = super().tendero(baules=precios, **k)
        t._mover = self.mover
        t.avisar = (dice if dice is not None else []).append
        return t


def cargado(j):
    return [s for s in j.slots if s]


# -- lo que se ve, con capturas reales --------------------------------------------------------------------

def test_reconoce_los_baules_en_una_captura_real():
    f = cv2.imread(str(F / "inventario.png"))
    sueltos, _ = T.ver_inventario(f, ventanas.titulo(f, "inventario"))
    donde = {(i.columna, i.fila) for i in sueltos if i.clave == T.BAUL}
    assert donde == {(1, 0), (2, 0), (0, 1), (1, 1), (2, 1), (3, 1), (0, 2), (1, 2), (2, 2), *((c, f) for f in (5, 6) for c in range(5)), (0, 7), (1, 7)}
    assert all(i.clave == T.BAUL for i in sueltos)          # la caja roja, los libros y lo demás, no


def test_reconoce_los_de_la_tienda_con_sus_colores():
    """30/12: los 27 pasaron por apilados y no se cargó ninguno."""
    f = cv2.imread(str(F / "inventario_30_12.png"))
    sueltos, apilados = T.ver_inventario(f, ventanas.titulo(f, "inventario"))
    assert [i.clave for i in sueltos].count(T.BAUL) == 27 and apilados == 0
    assert {i.clave for i in sueltos} == {T.BAUL, "diamante"}


@pytest.mark.parametrize("captura,columna,fila", [("inventario_30_12.png", 1, 0), ("inventario.png", 0, 5), ("inventario.png", 1, 0)])
@pytest.mark.parametrize("cantidad", ["1", "2", "7", "22", "200"])
def test_uno_con_cantidad_no_pasa_por_suelto(captura, columna, fila, cantidad):
    f = cv2.imread(str(F / captura))
    c = T.centro(ventanas.titulo(f, "inventario"), T.INV_CELDA, columna, fila)
    assert T.que_hay(f, c) == T.BAUL
    numero = np.zeros((32, 32), np.uint8)                   # blanco con borde negro, abajo a la derecha, como en el inventario
    for k, d in enumerate(reversed(cantidad)):
        p = T._PATRON[d]
        numero[20:20 + p.shape[0], 21 - 6 * k:21 - 6 * k + p.shape[1]] = p
    z = f[c[1] - 15:c[1] + 17, c[0] - 15:c[0] + 17]
    z[cv2.dilate(numero, np.ones((3, 3), np.uint8)) > 0] = 0
    z[numero > 0] = 255
    assert T.que_hay(f, c) == f"apilado:{T.BAUL}"


@pytest.mark.parametrize("monto", ["81.105.886", "186.273.927"])
def test_los_numeros_calzan_con_montos_reales(monto):
    luz = cv2.cvtColor(cv2.imread(str(F / f"yang_{monto}.png")), cv2.COLOR_BGR2GRAY) > 110
    x = 54                                                  # el borde derecho del último dígito, y de ahí para atrás
    for c in reversed(monto):
        ancho = 3 if c == "." else 5
        if c != ".":
            assert np.array_equal(luz[3:10, x - 5:x], T._PATRON[c]), c
        x -= ancho


@pytest.mark.parametrize("n", ["1234567890", "25317600", "7000000", "11111111"])
def test_lee_cualquier_precio(n):
    j = Juego()
    j.precio, j.campo = True, n
    assert T.leer_precio(j.cuadro(), PRECIO) == int(n)


# -- qué baúl es ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("clave", list(T.BAULES))
def test_lee_los_cartelitos_reales(clave):
    assert T.que_baul(con_cartelito(CARTELITO[clave])) == clave


@pytest.mark.parametrize("clave", list(T.BAULES))
@pytest.mark.parametrize("dy", [0, 9, 21, 34])
def test_lee_el_cartelito_encima_de_otros_baules(clave, dy):
    """30/12: con los baúles de atrás, el lector de texto leía «Restante:21»."""
    f = (cv2.imread(str(F / "inventario_30_12.png")) * 0.5).astype(np.uint8)        # el cartelito oscurece lo de atrás a la mitad
    c = CARTELITO[clave]
    z = f[250 + dy:250 + dy + c.shape[0], 585:585 + c.shape[1]]
    z[c.max(axis=2) > 200] = c[c.max(axis=2) > 200]
    assert T.que_baul(f) == clave


def test_lo_que_dice_el_chat_no_confunde():
    """27/12: en el chat decía «Baúl de pez dorado (M)» con el cartelito de otro a la vista."""
    f = con_cartelito(CARTELITO["baul_m"][:30], con_cartelito(CARTELITO["baul_p"], x=560, y=290), x=100, y=535)
    assert T.que_baul(f) == "baul_p"
    assert T.que_baul(con_cartelito(CARTELITO["baul_m"][:30], x=100, y=535)) is None


def test_ante_la_duda_no_dice_nada():
    g, m, p = (CARTELITO[k] for k in ("baul_g", "baul_m", "baul_p"))
    nada = np.zeros((60, 212, 3), np.uint8)
    for mal in ([nada], [g[:60]], [nada, g[60:]],                                    # falta el cartelito, las aperturas o el nombre
                [g[:60], p[60:]], [p[:60], g[60:]], [g[:60], m[60:]],                 # no coinciden; el último, un (G) empezado
                [g[:60], nada, g[60:]]):                                              # las aperturas, de otro lado
        assert T.que_baul(con_cartelito(np.vstack(mal), y=300)) is None
    assert T.que_baul(con_cartelito(p, con_cartelito(g), x=400)) is None              # dos a la vez


# -- la carga ---------------------------------------------------------------------------------------------

def test_cada_baul_queda_con_su_precio_y_no_se_publica():
    j = Baules("baul_p", "baul_g", "baul_m", "baul_g", "baul_p", otros=("ebano", "lagrima"))
    r = j.tendero().armar()
    assert cargado(j) == [("lagrima", 8999999), ("ebano", 4888888), ("baul_g", 25317600), ("baul_g", 25317600), ("baul_m", 16500000),
                          ("baul_p", 7250000), ("baul_p", 7250000)]
    assert "sin publicar" in r and "2 Baúl de pez (G) a 25.317.600" in r and not j.publicada


def test_el_que_no_se_lee_queda_afuera_y_lo_dice():
    j, dice = Baules("baul_g", "baul_p", "baul_m", sale=lambda c, v: None if c == "baul_p" else c), []
    r = j.tendero(dice=dice).armar()
    assert [c for c, _ in cargado(j)] == ["baul_g", "baul_m"] and "1 baúles de pez que no pude leer" in r
    assert any("no sé qué baúl es" in t and "fila 1, columna 3" in t for t in dice)


def test_si_la_segunda_lectura_da_otra_cosa_no_lo_pone():
    j = Baules("baul_g", "baul_p", sale=lambda c, v: "baul_g" if c == "baul_p" and v == 1 else c)      # la primera vez lee el del vecino
    r = j.tendero().armar()
    assert cargado(j) == [("baul_g", 25317600)] and "sin poder confirmar" in r


def test_sin_precio_no_se_carga_ni_se_mira():
    j = Baules("baul_g", "baul_p", otros=("lagrima",))
    r = j.tendero(precios={}).armar()
    assert [c for c, _ in cargado(j)] == ["lagrima"] and not j.vistas and "2 baúles de pez sin precio" in r
    j = Baules("baul_g", "baul_p", "baul_g")
    r = j.tendero(precios={"baul_p": 7_250_000}).armar()
    assert cargado(j) == [("baul_p", 7250000)] and "2 baúles de pez (G) sin precio" in r


def test_si_solo_hay_baules_sin_precio_explica_por_que_no_arma():
    j = Baules("baul_g")
    with pytest.raises(T.Problema, match="nada para vender.*sin precio"):
        j.tendero(precios={}).armar()
    assert not j.tienda and not j.nombre


def test_si_el_cartelito_no_sale_a_la_primera_prueba_otra_vez():
    j = Baules("baul_g", "baul_m", sale=lambda c, v: None if c == "baul_g" and v == 1 else c)
    j.tendero().armar()
    assert [c for c, _ in cargado(j)] == ["baul_g", "baul_m"]


def test_no_toma_el_cartelito_del_anterior():
    """El primer cuadro después de mover el mouse todavía muestra el del baúl de al lado."""
    j = Baules("baul_g", "baul_p", "baul_m")
    t = j.tendero()
    mostrar, mover = j.cuadro, j.mover
    atrasado = [None]

    def mover_con_atraso(x, y):
        atrasado[0] = mostrar()
        mover(x, y)

    def cuadro():
        f, atrasado[0] = atrasado[0], None
        return mostrar() if f is None else f
    t._mover, t._capturar, j.inv = mover_con_atraso, cuadro, True
    leidos = t._elegir_baules([T.Item(T.BAUL, 0, columna, 0) for columna in (1, 2, 3)], 40)
    assert [i.clave for i in leidos] == ["baul_g", "baul_p", "baul_m"]
    assert set(j.vistas.values()) == {1}                    # y a la primera, sin repetir ninguno


def test_con_la_tienda_llena_no_lee_los_que_no_entran():
    j = Baules(*["baul_m"] * 6, otros=["lagrima"] * 38)
    j.tendero().armar()
    assert [c for c, _ in cargado(j)] == ["lagrima"] * 38 + ["baul_m"] * 2 and len(j.vistas) == 2


# -- config.json ------------------------------------------------------------------------------------------

def test_los_precios_salen_de_la_configuracion():
    assert T.precios_de_baules(None) == T.precios_de_baules({}) == {}
    assert T.precios_de_baules({"precios": {"baul_g": None, "baul_m": "", "baul_p": 7000000}}) == {"baul_p": 7000000}


@pytest.mark.parametrize("precios", [{"baul_g": "25.000.000"}, {"baul_g": 2.5}, {"baul_g": -1}, {"baul_g": 0}, {"baul_g": True}, {"baul_x": 5}])
def test_un_precio_mal_puesto_frena(precios):
    with pytest.raises(T.Problema, match="config.json"):
        T.precios_de_baules({"precios": precios})
