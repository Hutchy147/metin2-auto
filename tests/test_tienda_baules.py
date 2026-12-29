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


def lineas(*textos):
    return [(t, 100.0, 20.0 * i) for i, t in enumerate(textos)]


def cartelito(clave):
    """Lo que leyó el bot el 27/12 en el (G) y el (M); el del (P) se supone igual, con 1."""
    letra, n = T.BAULES[clave]
    dice = {3: ("Este baúl contiene tres valiosas", "recompensas para ti."), 2: ("Este baúl contiene dos valiosas", "recompensas para ti."),
            1: ("Este baúl contiene una valiosa", "recompensa para ti.")}[n]
    return lineas("Inventario", "X", f"Baúl de pez dorado ({letra.upper()})", "13", *dice, f"Restante: {n}", "161")


class Baules(Juego):
    """El juego de la tienda, con baúles que solo se distinguen apoyando el mouse. `lee(clave, vez)`: lo que devuelve el lector."""

    def __init__(self, *claves, lee=lambda clave, vez: cartelito(clave), otros=()):
        super().__init__(paginas=[[None, *otros, *claves] + [None] * (44 - len(otros) - len(claves)), VACIA, VACIA, VACIA])
        self.lee, self.mouse, self.vistas = lee, None, {}

    @staticmethod
    def poner(f, c, q):
        Juego.poner(f, c, T.dibujo(q) if q else q)

    def leer_texto(self, imagen):
        i = casillero(self.mouse, INV, T.INV_CELDA, 9)
        assert imagen.size
        self.vistas[i] = self.vistas.get(i, 0) + 1
        return self.lee(self.paginas[self.pagina][i], self.vistas[i])

    def tendero(self, precios=PRECIOS, dice=None, **k):
        t = super().tendero(baules=precios, leer_texto=self.leer_texto, **k)
        t._mover = lambda x, y: setattr(self, "mouse", (x, y))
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

@pytest.mark.parametrize("clave, textos", [      # tal cual quedó en los registros de la pesca del 27/12
    ("baul_g", ("Inventario", "X", "I", "II", "III", "I'V", "2", "Baúl de pez dorado (G)", "Este baúl contiene,tres valiosas", "recompensas para ti.",
                "3", "Restante:3", "146")),
    ("baul_m", ("Baúl de pez dorado (M)", "13", "Este baúl contiene dos valiosas", "recompensas para ti.", "Restante: 2", "200", "161"))])
def test_lee_los_cartelitos_reales(clave, textos):
    assert T.que_baul(lineas(*textos)) == clave


@pytest.mark.parametrize("textos", [
    (), ("Baúl de pez dorado (G)",),                                                # sin las aperturas no alcanza
    ("Baúl de pez dorado", "Restante: 3"), ("Baúl de pez dorado (6)", "Restante: 3"), ("Baúl de pez dorado (C)", "Restante: 3"),
    ("Baúl de pez dorado (G)", "Restante: 1"), ("Baúl de pez dorado (P)", "Restante: 3"),      # la letra y el número no coinciden
    ("Baúl de pez dorado (G)", "Restante: 2"),                                      # un (G) empezado: ya no vale lo mismo
    ("Baúl de pez dorado (P)", "Este baúl contiene tres valiosas", "Restante: 1"),
    ("Baúl de pez dorado (G)", "Baúl de pez dorado (P)", "Restante: 3"),
    ("Recibirás: Baúl de pez dorado (P) - 1", "Restante: 1")])
def test_ante_la_duda_no_dice_nada(textos):
    assert T.que_baul(lineas(*textos)) is None


# -- la carga ---------------------------------------------------------------------------------------------

def test_cada_baul_queda_con_su_precio_y_no_se_publica():
    j = Baules("baul_p", "baul_g", "baul_m", "baul_g", "baul_p", otros=("ebano", "lagrima"))
    r = j.tendero().armar()
    assert cargado(j) == [("lagrima", 8999999), ("ebano", 4888888), ("baul_g", 25317600), ("baul_g", 25317600), ("baul_m", 16500000),
                          ("baul_p", 7250000), ("baul_p", 7250000)]
    assert "sin publicar" in r and "2 Baúl de pez (G) a 25.317.600" in r and not j.publicada


def test_el_que_no_se_lee_queda_afuera_y_lo_dice():
    j, dice = Baules("baul_g", "baul_p", "baul_m", lee=lambda c, v: lineas("Baúl de pez dorado") if c == "baul_p" else cartelito(c)), []
    r = j.tendero(dice=dice).armar()
    assert [c for c, _ in cargado(j)] == ["baul_g", "baul_m"] and "1 baúles de pez que no pude leer" in r
    assert any("no sé qué baúl es" in t and "fila 1, columna 3" in t for t in dice)


def test_si_la_segunda_lectura_da_otra_cosa_no_lo_pone():
    j = Baules("baul_g", "baul_p", lee=lambda c, v: cartelito("baul_g" if c == "baul_p" and v == 1 else c))      # la primera vez lee el del vecino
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


def test_sin_lector_de_texto_quedan_afuera():
    j = Baules("baul_g", otros=("lagrima",))
    t = j.tendero()
    t.leer_texto = None
    assert "falta el lector" in t.armar() and [c for c, _ in cargado(j)] == ["lagrima"]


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
