from core.ataque import Golpes, elegir_refugio


def _golpes(lecturas):
    t = {"v": 0.0}
    g = Golpes(reloj=lambda: t["v"])
    for seg, hp in lecturas:
        t["v"] = seg
        g.registrar(hp)
    return g, t


def test_ve_los_golpes_aunque_las_pociones_suban_la_vida():
    """CH5 de la 3060 (11/12): 77 % → 30 % en 3 s, con pociones en el medio."""
    g, _ = _golpes([(0, 0.77), (1, 0.60), (2, 0.79), (3, 0.30), (4, 0.44)])
    assert g.bajo_ataque()


def test_las_pociones_solas_y_las_lecturas_falsas_no_son_golpes():
    g, _ = _golpes([(0, 0.70), (1, 0.75), (2, 0.04), (3, 0.79), (4, 0.80)])   # 4 %: lectura de una pantalla de carga
    assert not g.bajo_ataque()


def test_calma_y_olvidar():
    g, t = _golpes([(0, 0.8), (1, 0.4)] + [(s, 0.75) for s in range(2, 12)])
    assert g.calma()                    # los últimos 6 s sin bajar
    assert g.bajo_ataque() is False     # la bajada de 0→1 ya salió de la ventana de 8 s
    g.olvidar()
    assert not g.calma()                # sin lecturas no se da por tranquila


def test_refugio_lejos_de_donde_pegan_y_fuera_de_zonas():
    pisables = [(161, 849), (170, 830), (130, 849), (190, 849), (200, 900)]
    prohibida = lambda x, y: x < 140               # todo el oeste prohibido
    r = elegir_refugio((161, 849), pisables, prohibida, evitar=(161, 849))
    assert r == (190, 849)                          # (130, 849) está en zona prohibida; (200, 900) queda a más de 45
