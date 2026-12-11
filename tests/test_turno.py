import threading
import time

from core.turno import Turno


def _par(tmp_path, nombre):
    return (Turno("a", str(tmp_path), nombre=nombre), Turno("b", str(tmp_path), nombre=nombre))


def test_solo_uno_tiene_el_turno(tmp_path):
    a, b = _par(tmp_path, "Local\\m2_test_1")
    assert a.adquirir(1)
    res = {}
    t = threading.Thread(target=lambda: res.update(b=b.adquirir(0.5)))   # otro hilo = otro dueño del mutex
    t.start(); t.join()
    assert res["b"] is False
    a.soltar()


def test_libre_suelta_y_recupera(tmp_path):
    a, b = _par(tmp_path, "Local\\m2_test_2")
    res = {}
    a.adquirir(1)

    def otro():
        res["b"] = b.adquirir(2)
        b.soltar()
    with a.libre():
        t = threading.Thread(target=otro); t.start(); t.join()
    assert res["b"] is True
    assert a.tengo


def test_inactivo_no_bloquea(tmp_path):
    t = Turno("a", str(tmp_path), activo=False)
    assert t.adquirir() and t.ceder() is False
