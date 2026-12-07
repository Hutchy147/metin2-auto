import numpy as np
import pytest

from auto_m2 import equipo as eq


def icono(seed):
    return np.random.default_rng(seed).integers(0, 255, (24, 24, 3), dtype=np.uint8)


ARMA, PICO = icono(1), icono(2)
SLOT = (300, 200)


class Inventario:
    """El juego simulado: «i» abre y cierra; clic derecho o doble clic sobre el ícono intercambian arma y pico."""

    def __init__(self, abierto=False, arma_en_mochila=True, funciona=("clic_derecho",), pagina_ok=True):
        self.abierto, self.arma_en_mochila, self.funciona, self.pagina_ok = abierto, arma_en_mochila, set(funciona), pagina_ok
        self.teclas, self.clics, self.apartado = [], [], 0
        self.fondo = np.random.default_rng(99).integers(0, 255, (600, 800, 3), dtype=np.uint8)

    def capturar(self):
        f = self.fondo.copy()
        if self.abierto and self.pagina_ok:
            x, y = SLOT
            f[y:y + 24, x:x + 24] = ARMA if self.arma_en_mochila else PICO
        return f

    def tocar(self, tecla):
        self.teclas.append(tecla)
        self.abierto = not self.abierto

    def accion(self, nombre):
        def hacer(x, y):
            self.clics.append((nombre, x, y))
            if self.abierto and nombre in self.funciona and abs(x - (SLOT[0] + 12)) <= 4 and abs(y - (SLOT[1] + 12)) <= 4:
                self.arma_en_mochila = not self.arma_en_mochila
        return hacer

    def equipo(self, **kw):
        acciones = {n: self.accion(n) for n in ("clic_derecho", "doble_clic")}
        return eq.Equipo(self.capturar, lambda x, y: (x, y), acciones, self.tocar,
                         lambda: setattr(self, "apartado", self.apartado + 1), lambda s: None, lambda t: None,
                         {"arma": ARMA, "pico": PICO}, **kw)


def test_arma_con_clic_derecho_y_deja_el_inventario_cerrado():
    inv = Inventario()
    e = inv.equipo()
    assert e.armar() is True
    assert inv.arma_en_mochila is False       # el arma está puesta
    assert inv.abierto is False               # abrió con «i» y cerró con «i»
    assert inv.teclas == ["i", "i"]
    assert [c[0] for c in inv.clics] == ["clic_derecho"]


def test_si_el_clic_derecho_no_equipa_prueba_el_doble_clic():
    inv = Inventario(funciona=("doble_clic",))
    assert inv.equipo().armar() is True
    assert [c[0] for c in inv.clics] == ["clic_derecho", "doble_clic"]
    assert inv.abierto is False


def test_si_ninguna_forma_funciona_devuelve_false_y_cierra():
    inv = Inventario(funciona=())
    assert inv.equipo().armar() is False
    assert inv.abierto is False
    assert inv.arma_en_mochila is True


def test_volver_al_pico_despues_de_armar():
    inv = Inventario()
    e = inv.equipo()
    assert e.armar() and e.picar()
    assert inv.arma_en_mochila is True        # el pico quedó puesto
    assert inv.abierto is False


def test_si_ya_esta_puesta_no_hace_clic():
    inv = Inventario(arma_en_mochila=False)    # en la mochila se ve el pico: el arma ya está puesta
    assert inv.equipo().armar() is True
    assert inv.clics == []
    assert inv.abierto is False


def test_con_el_inventario_ya_abierto_no_lo_alterna_de_mas():
    inv = Inventario(abierto=True)
    assert inv.equipo().armar() is True
    assert inv.teclas == ["i"]                # solo el cierre del final


def test_si_los_iconos_no_aparecen_deja_el_inventario_como_estaba():
    for abierto in (False, True):
        inv = Inventario(abierto=abierto, pagina_ok=False)
        assert inv.equipo().armar() is False
        assert inv.abierto is abierto, abierto
        assert inv.clics == []


def test_el_clic_cae_sobre_el_icono():
    inv = Inventario()
    inv.equipo().armar()
    _, x, y = inv.clics[0]
    assert abs(x - (SLOT[0] + 12)) <= 4 and abs(y - (SLOT[1] + 12)) <= 4


def test_la_region_evita_confundir_con_un_icono_igual_fuera_del_inventario():
    inv = Inventario(abierto=True, funciona=())
    base = inv.capturar

    def con_atajo():
        f = base()
        f[560:584, 20:44] = ARMA                # el mismo ícono en la barra de atajos
        return f

    inv.capturar = con_atajo
    e = inv.equipo(region=(250, 150, 200, 150))  # solo la ventana del inventario
    assert e._buscar("arma", con_atajo()) == (SLOT[0] + 12, SLOT[1] + 12)
    sin_region = inv.equipo()
    assert sin_region._buscar("arma", con_atajo()) is not None


def test_listo_pide_las_dos_capturas():
    inv = Inventario()
    assert inv.equipo().listo()
    solo_arma = eq.Equipo(inv.capturar, lambda x, y: (x, y), {"clic_derecho": inv.accion("clic_derecho")}, inv.tocar,
                          lambda: None, lambda s: None, lambda t: None, {"arma": ARMA})
    assert not solo_arma.listo()


def test_cargar_plantillas_lee_solo_las_que_existen(tmp_path):
    import cv2
    cv2.imwrite(str(tmp_path / "arma.png"), ARMA)
    assert set(eq.cargar_plantillas(str(tmp_path))) == {"arma"}
