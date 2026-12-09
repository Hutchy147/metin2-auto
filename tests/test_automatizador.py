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
    bot.toggle("exp")
    assert bot.active == auto.MODES["exp"].name
    bot.toggle("exp")
    assert bot.active is None


def test_cambiar_de_modo_mata_la_corrida_anterior(bot, monkeypatch):
    monkeypatch.setitem(auto.MODES, "otro", auto.Mode("Otro", "5", "", zps=(3,), jitter=(1, 1)))
    bot.toggle("otro")
    vieja = bot._run
    bot.toggle("exp")
    assert vieja.stop.is_set()
    assert bot.active == auto.MODES["exp"].name


def test_las_secciones_sin_armar_no_hacen_nada_ni_frenan_lo_que_anda(bot, monkeypatch):
    monkeypatch.setitem(auto.MODES, "reservado", auto.Mode("Reservado", "6", "", zps=(1,), jitter=(1, 1), listo=False))
    bot.toggle("exp")
    bot.toggle("reservado")
    assert bot.active == auto.MODES["exp"].name


def test_pesca_esta_armada_y_corre_su_bucle_sin_atacar(bot, monkeypatch):
    llamado = []
    monkeypatch.setattr(bot, "_pesca_loop", lambda run: llamado.append(run.mode.name))
    monkeypatch.setattr(bot, "_attack_loop", lambda run: llamado.append("ataque"))
    assert auto.MODES["pesca"].listo and auto.MODES["pesca"].pesca
    bot.toggle("pesca")
    time.sleep(0.2)
    assert llamado == ["Pesca"]


@pytest.mark.parametrize("modo,esperado", [("mapear", "mapeo"), ("explorar", "explorar"), ("radar", "radar")])
def test_minar_corre_su_bucle_y_no_ataca_ni_manda_teclas(bot, monkeypatch, modo, esperado):
    llamadas = []
    real = auto.load_config
    monkeypatch.setattr(auto, "load_config", lambda: {**real(), "minar_modo": modo})
    for nombre, marca in (("_mapeo_loop", "mapeo"), ("_explorar_loop", "explorar"), ("_radar_loop", "radar")):
        monkeypatch.setattr(bot, nombre, lambda run, m=marca: llamadas.append(m))
    monkeypatch.setattr(bot, "_attack_loop", lambda run: llamadas.append("ataque"))
    monkeypatch.setattr(bot, "_start_actions", lambda run: llamadas.append("acciones"))
    bot.toggle("minar")
    time.sleep(0.2)
    assert auto.MODES["minar"].listo and auto.MODES["minar"].radar
    assert llamadas == [esperado]
    bot.stop()


def test_apagar_y_prender_rapido_no_revive_timers_viejos(bot, monkeypatch):
    acciones = []
    monkeypatch.setattr(bot, "_do", lambda run, action: acciones.append((run, action)))
    monkeypatch.setitem(auto.MODES, "test", auto.Mode("test", "t", "", zps=(5,), jitter=(1, 1), timers=[(0.05, ("tecla", "1"))]))
    bot.toggle("test")
    vieja = bot._run
    bot.stop()
    bot.toggle("test")
    time.sleep(0.3)
    bot.stop()
    assert not [a for run, a in acciones if run is vieja], "un timer de la corrida apagada siguió actuando"


def test_cada_modo_tiene_su_tecla_y_no_se_pisan():
    teclas = [m.hotkey for m in auto.MODES.values()]
    assert len(set(teclas)) == len(teclas)
    assert auto.STOP_HOTKEY not in teclas
    assert auto.SAMPLE_HOTKEY not in teclas + [auto.STOP_HOTKEY]
    assert all(m.desc for m in auto.MODES.values()), "el HUD muestra la descripción de cada modo"
    assert auto.HOTKEYS == {"8": "exp", "7": "minar", "9": "pesca"}


def test_a_pie_enciende_el_autocaza_al_arrancar_y_despues_sigue_con_las_teclas(monkeypatch):
    llamadas = []

    class Rev:
        def traer_juego(self):
            return True

        def encender_autocaza(self, tecla):
            llamadas.append(("autocaza", tecla))
            return True

    class Vig:
        def reviver(self):
            return Rev()

        def avisar(self, clave, texto, cooldown=0, grave=False):
            llamadas.append(("aviso", clave, grave))

        def hp_actual(self):
            return None

        def usuario_activo(self):
            return False

        def envenenado(self):
            return False

    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    b = auto.Bot(send_keys=False, vigia=Vig())
    teclas = []
    monkeypatch.setattr(b, "_do", lambda run, action: teclas.append(action))
    b.toggle("exp")
    time.sleep(0.5)
    b.stop()
    assert llamadas[0] == ("autocaza", "k") and ("aviso", "autocaza", False) in llamadas
    assert ("tecla", "1") in teclas      # el resto de on_start sigue después


def test_envenenado_toma_la_pocion_con_mas_vida(monkeypatch):
    estado = {"hp": 0.85, "veneno": False}

    class Vig:
        def hp_actual(self): return estado["hp"]
        def envenenado(self): return estado["veneno"]
        def usuario_activo(self): return False
        def avisar(self, *a, **k): pass

    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto, "load_config", lambda: {"pocion_vida": {"tecla": "f4", "umbral": 0.8, "espera": 0.1, "umbral_veneno": 0.9}})
    b = auto.Bot(send_keys=False, vigia=Vig())
    teclas = []
    monkeypatch.setattr(b, "_do", lambda run, action: teclas.append(action))
    monkeypatch.setitem(auto.MODES, "t", auto.Mode("T", "5", "", zps=(1,), jitter=(1, 1)))
    b.toggle("t"); time.sleep(0.9)
    assert teclas == []                       # 85 % y sano: sin poción
    estado["veneno"] = True; time.sleep(0.9)
    b.stop()
    assert ("tecla", "f4") in teclas          # 85 % pero envenenado: sí


def test_frenar_a_mano_detiene_tambien_el_autocaza_del_juego(monkeypatch):
    llamadas = []

    class Rev:
        def traer_juego(self): return True
        def detener_autocaza(self, tecla): llamadas.append(tecla); return True

    class Vig:
        def reviver(self): return Rev()
        def avisar(self, *a, **k): llamadas.append(a[0])
        def hp_actual(self): return None
        def envenenado(self): return False
        def usuario_activo(self): return False

    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto.Bot, "_autocaza", lambda self, run, tecla: None)   # no probar el encendido acá
    b = auto.Bot(send_keys=False, vigia=Vig())
    b.toggle("exp"); time.sleep(0.2)
    b.frenar(); time.sleep(0.4)
    assert b.active is None and "k" in llamadas
    llamadas.clear()
    b.stop(); time.sleep(0.2)          # el freno automático (muerte, desconexión) NO toca el mouse
    assert llamadas == []
