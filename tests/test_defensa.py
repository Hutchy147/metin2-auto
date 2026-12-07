from types import SimpleNamespace

import pytest

from core import defensa, vista


class Mundo:
    """Un mob que se queda `mobs_hasta` lecturas; el auto caza se enciende y se apaga (o falla)."""

    def __init__(self, mobs_hasta=3, enciende=True, apaga=True, jugador=False):
        self.lecturas, self.mobs_hasta, self.jugador = 0, mobs_hasta, jugador
        self.enciende, self.apaga = enciende, apaga
        self.autocaza = False
        self.t = 0.0
        self.avisos = []

    def capturar(self):
        self.lecturas += 1
        return self.lecturas

    def detectar(self, lectura):
        hay = lectura <= self.mobs_hasta and not self.jugador
        return SimpleNamespace(mobs_cerca=lambda radio: ["mob"] if hay else [])

    def encender(self):
        self.autocaza = self.enciende
        return self.enciende

    def apagar(self):
        if self.apaga:
            self.autocaza = False
        return self.apaga

    def dormir(self, s):
        self.t += s

    def defensa(self, **kw):
        return defensa.Defensa(self.capturar, self.encender, self.apagar, self.dormir, self.avisos.append,
                               reloj=lambda: self.t, **kw)


@pytest.fixture(autouse=True)
def mundo_simulado(monkeypatch):
    monkeypatch.setattr(vista, "detectar", lambda frame: MUNDO.detectar(frame))


MUNDO = None


def preparar(**kw):
    global MUNDO
    MUNDO = Mundo(**kw)
    return MUNDO


def test_sin_mobs_no_enciende_nada():
    m = preparar(mobs_hasta=0)
    assert m.defensa().defender() == "sin_mobs"
    assert not m.autocaza and m.t == 0


def test_un_jugador_cerca_no_dispara_la_defensa():
    m = preparar(mobs_hasta=99, jugador=True)
    assert m.defensa().defender() == "sin_mobs"


def test_pelea_hasta_que_se_va_el_mob_y_apaga_el_auto_caza():
    m = preparar(mobs_hasta=4)
    assert m.defensa(calma=3).defender() == "limpio"
    assert m.autocaza is False


def test_tope_de_tiempo_apaga_igual():
    m = preparar(mobs_hasta=10_000)
    assert m.defensa(tope=20, cada=2).defender() == "tope"
    assert m.autocaza is False
    assert m.t <= 22


def test_si_no_enciende_no_pelea():
    m = preparar(mobs_hasta=99, enciende=False)
    assert m.defensa().defender() == "no_encendio"


def test_si_no_apaga_lo_dice_y_reintenta():
    m = preparar(mobs_hasta=2, apaga=False)
    veces = []
    d = m.defensa()
    d.apagar = lambda: veces.append(1) or False
    assert d.defender() == "no_apago"
    assert len(veces) == 2
    assert any("No pude dejar todo" in a for a in m.avisos)


def test_apagar_que_levanta_excepcion_cuenta_como_fallo():
    m = preparar(mobs_hasta=2)
    d = m.defensa()

    def explota():
        raise RuntimeError("ventana cerrada")

    d.apagar = explota
    assert d.defender() == "no_apago"


def test_abortar_a_mitad_apaga_el_auto_caza():
    m = preparar(mobs_hasta=99)
    d = m.defensa(abortar=lambda: m.t >= 4)
    assert d.defender() == "abortado"
    assert m.autocaza is False


def test_minar_defendiendo_reintenta_tras_limpiar():
    resultados = iter(["mob", "minada"])
    paradas = []
    r = defensa.minar_defendiendo(lambda: next(resultados), lambda: "limpio", lambda: True, paradas.append)
    assert r == "minada" and paradas == []


def test_minar_defendiendo_respeta_el_tope_de_defensas():
    llamadas = []

    def minar():
        llamadas.append("minar")
        return "mob"

    r = defensa.minar_defendiendo(minar, lambda: "limpio", lambda: True, lambda c: None, max_defensas=2)
    assert r == "mob" and len(llamadas) == 3     # el original y 2 reintentos


def test_si_el_auto_caza_no_se_apaga_se_frena_todo():
    paradas = []
    r = defensa.minar_defendiendo(lambda: "mob", lambda: "no_apago", lambda: True, paradas.append)
    assert r == "abortado"
    assert len(paradas) == 1 and "pico" in paradas[0]


@pytest.mark.parametrize("d", ["tope", "no_encendio", "abortado", "sin_mobs"])
def test_si_la_defensa_no_dejo_limpio_no_reintenta(d):
    n = []
    r = defensa.minar_defendiendo(lambda: n.append(1) or "mob", lambda: d, lambda: True, lambda c: None)
    assert r == "mob" and len(n) == 1


def test_si_no_puede_volver_a_la_veta_no_reintenta():
    n = []
    r = defensa.minar_defendiendo(lambda: n.append(1) or "mob", lambda: "limpio", lambda: False, lambda c: None)
    assert r == "mob" and len(n) == 1


def test_la_minada_normal_ni_toca_la_defensa():
    d = []
    r = defensa.minar_defendiendo(lambda: "minada", lambda: d.append(1) or "limpio", lambda: True, lambda c: None)
    assert r == "minada" and d == []


def test_equipa_el_arma_antes_del_auto_caza_y_vuelve_al_pico_al_final():
    m = preparar(mobs_hasta=3)
    orden = []
    d = m.defensa(armar=lambda: orden.append("arma") or True, picar=lambda: orden.append("pico") or True)
    d.encender = lambda: orden.append("caza_on") or True
    d.apagar = lambda: orden.append("caza_off") or True
    assert d.defender() == "limpio"
    assert orden == ["arma", "caza_on", "caza_off", "pico"]


def test_si_no_puede_equipar_el_arma_no_pelea_y_deja_el_pico():
    m = preparar(mobs_hasta=99)
    orden = []
    d = m.defensa(armar=lambda: False, picar=lambda: orden.append("pico") or True)
    d.encender = lambda: orden.append("caza_on") or True
    assert d.defender() == "no_equipo"
    assert "caza_on" not in orden and "pico" in orden


def test_si_el_auto_caza_no_enciende_vuelve_al_pico():
    m = preparar(mobs_hasta=99, enciende=False)
    orden = []
    d = m.defensa(picar=lambda: orden.append("pico") or True)
    assert d.defender() == "no_encendio"
    assert orden == ["pico"]


def test_si_no_puede_volver_a_equipar_el_pico_hay_que_frenar_todo():
    m = preparar(mobs_hasta=2)
    d = m.defensa(picar=lambda: False)
    assert d.defender() == "no_apago"
    assert m.autocaza is False        # el auto caza sí se apagó


def test_picar_se_reintenta_una_vez():
    m = preparar(mobs_hasta=2)
    intentos = []
    d = m.defensa(picar=lambda: intentos.append(1) or len(intentos) == 2)
    assert d.defender() == "limpio"
    assert len(intentos) == 2
