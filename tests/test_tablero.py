from core.tablero import Tablero, VIGENCIA


def test_publica_y_cierra(tmp_path):
    t = [1000.0]
    tb = Tablero(str(tmp_path), reloj=lambda: t[0])
    assert tb.vigente() is None
    n = tb.publicar(3, 222.0, 830.0, "Lágrima de Cielo")
    assert tb.vigente()["canal"] == 3
    tb.cerrar(n)
    assert tb.vigente() is None


def test_una_veta_vieja_no_vale(tmp_path):
    t = [1000.0]
    tb = Tablero(str(tmp_path), reloj=lambda: t[0])
    tb.publicar(1, 1, 1, "x")
    t[0] += VIGENCIA + 1
    assert tb.vigente() is None


def test_cerrar_una_vieja_no_cierra_la_nueva(tmp_path):
    tb = Tablero(str(tmp_path))
    a = tb.publicar(1, 1, 1, "a")
    b = tb.publicar(2, 2, 2, "b")
    tb.cerrar(a)
    assert tb.vigente()["id"] == b
