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
    assert auto.HOTKEYS == {"5": "banderolas", "6": "puzzle", "7": "minar", "8": "exp", "9": "pesca"}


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
    monkeypatch.setattr(auto.Bot, "PREPARAR_PULSO", 0.01)
    b = auto.Bot(send_keys=False, vigia=Vig())
    teclas = []
    monkeypatch.setattr(b, "_do", lambda run, action: teclas.append(action))
    b.toggle("exp")
    time.sleep(0.5)
    b.stop()
    assert llamadas[0] == ("autocaza", "k") and ("aviso", "autocaza", False) in llamadas
    assert ("tecla", "1") in teclas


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


def test_tiempos_de_la_autocaza_que_dio_mateo():
    m = auto.MODES["exp"]
    cada = {a[1]: s for s, a in m.timers}
    assert (cada["1"], cada["2"], cada["3"]) == (63, 113, 15)      # 28/12
    assert "4" not in cada and ("tecla", "4") not in m.on_start        # es una poción cada 30 min: tests/test_pocion_larga.py
    assert "f2" not in cada and ("tecla", "f2") not in m.on_start      # espera a estar rodeado: tests/test_invocacion.py


def test_lo_que_se_toca_al_arrancar_cuenta_su_tiempo_desde_ahi(bot, monkeypatch):
    tocadas, t0 = [], time.monotonic()

    def do(run, action):
        if action[0] == "espera":
            run.stop.wait(action[1])
        else:
            tocadas.append((action[1], time.monotonic() - t0))
    monkeypatch.setattr(bot, "_do", do)
    monkeypatch.setitem(auto.MODES, "t", auto.Mode("T", "5", "", zps=(1,), jitter=(1, 1), on_start=[("espera", 0.6), ("tecla", "f2")],
                                                   timers=[(0.4, ("tecla", "f2")), (0.2, ("tecla", "3"))]))
    bot.toggle("t")
    time.sleep(1.3)
    bot.stop()
    f2 = [t for k, t in tocadas if k == "f2"]
    assert f2[0] >= 0.55 and f2[1] - f2[0] >= 0.38
    assert min(t for k, t in tocadas if k == "3") < 0.5           # las demás no esperan al arranque


def _prende_al(monkeypatch, bien_al, foco=lambda: True):
    """Cuántas veces prueba la autocaza y qué avisa, si recién sale bien en el intento `bien_al`."""
    intentos, avisos = [], []

    class Rev:
        def traer_juego(self): return True
        def encender_autocaza(self, tecla): intentos.append(tecla); return len(intentos) >= bien_al

    class Vig:
        def reviver(self): return Rev()
        def avisar(self, clave, texto, cooldown=0, grave=False): avisos.append(grave)
        def usuario_activo(self): return False
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto, "game_focused", foco)
    monkeypatch.setattr(auto, "ESPERAS_AUTOCAZA", (0.01, 0.01, 0.01))
    b = auto.Bot(send_keys=False, vigia=Vig())
    run = auto.Run(auto.MODES["exp"], "exp")
    b._autocaza(run, "k")
    assert run.attacks.is_set()
    return len(intentos), avisos


def test_si_la_autocaza_no_prende_insiste_y_avisa_una_sola_vez(monkeypatch):
    assert _prende_al(monkeypatch, 1) == (1, [False])
    assert _prende_al(monkeypatch, 3) == (3, [False])
    assert _prende_al(monkeypatch, 99) == (4, [True])
