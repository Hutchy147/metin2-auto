"""Saliste del juego con un modo andando (Mateo, 27/12): queda en pausa y sigue solo si volvés dentro de 5 minutos."""
import threading
import time

import pytest

from auto_m2 import automatizador as auto


class Vigia:
    def __init__(self): self.avisos, self.usuario = [], False
    def avisar(self, clave, texto, **k): self.avisos.append(clave)
    def usuario_activo(self): return self.usuario
    def hp_actual(self): return None


@pytest.fixture
def mundo(monkeypatch):
    m = type("M", (), {})()
    m.foco, m.t = False, [0.0]
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto, "game_focused", lambda: m.foco)
    monkeypatch.setattr(auto, "soltar_todo", lambda: None)
    monkeypatch.setattr(auto.time, "monotonic", lambda: m.t[0])
    m.b = auto.Bot(send_keys=False, vigia=Vigia())
    m.prendidos, m.paradas = [], []

    def toggle(modo):
        m.prendidos.append(modo)
        m.b._run = auto.Run(auto.MODES[modo], modo)
    monkeypatch.setattr(m.b, "toggle", toggle)
    monkeypatch.setattr(m.b, "_al_volver", lambda modo, parado: modo)

    def parar(causa):
        m.paradas.append(causa)
        m.b.stop()
    monkeypatch.setattr(m.b, "parar", parar)
    return m


def _pausa(m, modo="minar", guion=()):
    """Corre la pausa con reloj de mentira. `guion`: {segundo: acción}."""
    vieja = m.b._run = auto.Run(auto.MODES[modo], modo)
    hilos, Hilo = [], threading.Thread
    auto.threading.Thread = lambda target, args=(), daemon=None: type("H", (), {"start": lambda s: hilos.append((target, args))})()
    try:
        m.b.perdio_foco("el juego perdió el foco")
    finally:
        auto.threading.Thread = Hilo
    nueva, guion = m.b._run, dict(guion)
    assert vieja.stop.is_set() and nueva is not vieja and m.b.pausado and m.b.active_id == modo

    def wait(s=None):
        m.t[0] += s
        for k in [k for k in guion if m.t[0] >= k]:
            guion.pop(k)()
        return nueva.stop.is_set()
    nueva.stop.wait = wait
    (loop, args), = hilos
    loop(*args)


def test_si_volves_avisa_espera_cinco_segundos_y_sigue(mundo):
    _pausa(mundo, guion={60: lambda: setattr(mundo, "foco", True)})
    assert mundo.prendidos == ["minar"] and mundo.paradas == [] and not mundo.b.pausado
    assert 65 <= mundo.t[0] <= 66 and mundo.b.vigia.avisos == ["foco", "foco_vuelve"]


def test_si_no_volves_en_cinco_minutos_frena(mundo):
    _pausa(mundo)
    assert mundo.prendidos == [] and "5 min" in mundo.paradas[0] and 300 <= mundo.t[0] <= 301 and mundo.b.active is None


def test_con_0_en_la_cuenta_no_sigue(mundo):
    _pausa(mundo, guion={10: lambda: setattr(mundo, "foco", True), 13: mundo.b.stop})
    assert mundo.prendidos == [] and mundo.paradas == []


def test_un_paso_corto_por_el_juego_no_alcanza(mundo):
    f = lambda v: lambda: setattr(mundo, "foco", v)
    _pausa(mundo, guion={10: f(True), 13: f(False), 100: f(True)})
    assert mundo.prendidos == ["minar"] and mundo.t[0] >= 105


def test_mientras_usas_el_mouse_espera(mundo):
    mundo.b.vigia.usuario = mundo.foco = True
    _pausa(mundo, guion={40: lambda: setattr(mundo.b.vigia, "usuario", False)})
    assert mundo.prendidos == ["minar"] and mundo.t[0] >= 40


def test_la_pesca_conserva_la_hora_en_que_empezo(mundo):
    mundo.b._pesca_desde, mundo.foco = 1234.0, True
    _pausa(mundo, "pesca")
    assert mundo.prendidos == ["pesca"] and mundo.b._sigue_desde == 1234.0


def test_la_tienda_se_frena_como_siempre(mundo):
    mundo.b._run = auto.Run(auto.TIENDA, "tienda")
    mundo.b.perdio_foco("x")
    assert mundo.paradas == ["x"] and not mundo.b.pausado


def test_destrabar_solo_toca_la_autocaza_con_el_juego_adelante(mundo, monkeypatch):
    hecho = []
    rev = type("R", (), {"traer_juego": lambda s: True, "detener_autocaza": lambda s, t: hecho.append("detener") or True,
                         "encender_autocaza": lambda s, t: hecho.append("encender") or True})()
    mundo.b.vigia.reviver = lambda: rev
    monkeypatch.setattr(auto.time, "sleep", lambda s: None)
    for modo, foco, arrancada, sale in (("pesca", True, True, False), ("exp", False, True, False), ("exp", True, False, False),
                                        ("exp", True, True, True)):
        run = mundo.b._run = auto.Run(auto.MODES[modo], modo)
        mundo.foco = foco
        if arrancada:
            run.arrancado.set()
        assert mundo.b.destrabar_autocaza() is sale
    for _ in range(200):
        if hecho == ["detener", "encender"]:
            break
        threading.Event().wait(0.01)
    assert hecho == ["detener", "encender"]


def test_las_cifras_del_modo(monkeypatch):
    b = auto.Bot(send_keys=False, vigia=Vigia())
    assert b.cifras() == []
    run = b._run = auto.Run(auto.MODES["pesca"], "pesca")
    run.desde, run.contadores = time.time() - 6305, lambda: [("312", "aciertos"), ("318", "tiros")]
    assert b.cifras() == [("1 h 45", "andando"), ("312", "aciertos"), ("318", "tiros")]
    run = b._run = auto.Run(auto.MODES["minar"], "minar")
    monkeypatch.setattr(auto, "leer_lagrima", lambda: {"total": 3213, "hoy": 40, "dudosas": 1})
    assert b.cifras() == [("0 min", "andando"), ("3.213+", "Lágrima"), ("+40", "hoy")]


def test_cada_modo_y_estado_tiene_su_dibujo_en_la_ventanita():
    from pathlib import Path
    hud = Path(auto.BASE_DIR) / "ui" / "hud"
    en_grupos = [m for _g, ids in auto.GRUPOS_HUD for m in ids]
    assert sorted(en_grupos) == sorted(auto.MODES)           # un modo nuevo tiene que entrar en un grupo
    faltan = [f"{m}_{e}" for m in en_grupos + ["tienda"] for e in ("base", "run", "pausa", "alerta") if not (hud / f"{m}_{e}.png").exists()]
    assert not faltan
