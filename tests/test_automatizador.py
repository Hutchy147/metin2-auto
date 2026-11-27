import time

import pytest

from auto_m2 import automatizador as auto


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(auto, "GAME_WINDOW", "")  # sin chequeo de foco
    b = auto.Bot(send_keys=False)
    yield b
    b.stop()


def test_toggle_prende_y_apaga(bot):
    bot.toggle("m2")
    assert bot.active == auto.MODES["m2"].name
    bot.toggle("m2")
    assert bot.active is None


def test_cambiar_de_modo_mata_la_corrida_anterior(bot):
    bot.toggle("m1")
    vieja = bot._run
    bot.toggle("m3")
    assert vieja.stop.is_set()
    assert bot.active == auto.MODES["m3"].name


def test_apagar_y_prender_rapido_no_revive_timers_viejos(bot, monkeypatch):
    acciones = []
    monkeypatch.setattr(bot, "_do", lambda run, action: acciones.append((run, action)))
    monkeypatch.setitem(auto.MODES, "test", auto.Mode("test", zps=(5,), jitter=(1, 1), timers=[(0.05, ("tecla", "1"))]))
    bot.toggle("test")
    vieja = bot._run
    bot.stop()
    bot.toggle("test")
    time.sleep(0.3)
    bot.stop()
    assert not [a for run, a in acciones if run is vieja], "un timer de la corrida apagada siguió actuando"
