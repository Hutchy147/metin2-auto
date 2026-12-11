from core.fases import CAMINAR, LEER, Fases


class Reloj:
    t = 0.0

    def __call__(self):
        return self.t


def test_una_fase_vence_pasado_su_tope_y_vuelve_a_vencer_al_doble():
    r = Reloj()
    f = Fases({CAMINAR: 100.0}, reloj=r)
    f.entrar(CAMINAR)
    r.t = 99
    assert not f.vencida()
    r.t = 101
    assert f.vencida() and f.avisos == 1
    r.t = 150
    assert not f.vencida()
    r.t = 201
    assert f.vencida() and f.avisos == 2


def test_entrar_a_otra_fase_reinicia_el_reloj_y_los_avisos():
    r = Reloj()
    f = Fases({CAMINAR: 10.0}, reloj=r)
    f.entrar(CAMINAR)
    r.t = 11
    assert f.vencida()
    f.entrar(LEER)
    assert f.avisos == 0 and f.segundos() == 0


def test_espera_no_vence_nunca():
    from core.fases import ESPERA, Fases
    t = [0.0]
    f = Fases(reloj=lambda: t[0])
    f.entrar(ESPERA)
    t[0] = 10_000.0
    assert not f.vencida()
