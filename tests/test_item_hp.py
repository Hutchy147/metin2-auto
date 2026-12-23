"""El Elixir del Sol (M), 3 000 000 HP (Mateo, 23/12): mientras esté en el inventario, la autocaza no toma pociones y deja el mouse
encima (su cartel muestra la cantidad restante); cuando desaparece, vuelven las pociones, avisa al celular y la opción se apaga
sola (era para una noche). Con el inventario cerrado no se sabe: lo vuelve a abrir, y no lo da por terminado."""
import os

import cv2
import pytest

from auto_m2 import automatizador as auto
from core import item_hp

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
CON = cv2.imread(os.path.join(FIX, "item_hp_inventario.png"))  # el juego con el inventario abierto (página I) y el elixir
GASTADO = cv2.imread(os.path.join(FIX, "item_hp_gastado.png"))  # lo mismo, con el lugar del elixir vacío
CERRADO = cv2.imread(os.path.join(FIX, "item_hp_cerrado.png"))  # sin el inventario abierto


def test_ve_el_elixir_y_no_lo_confunde_con_las_pociones_rojas():
    assert item_hp.buscar(CON) == (633, 305, 35, 30)
    assert item_hp.buscar(GASTADO) is None and item_hp.buscar(CERRADO) is None and item_hp.buscar(None) is None
    assert item_hp.inventario(CON) == 0 and item_hp.inventario(CERRADO) is None


def test_lo_da_por_terminado_recien_con_el_inventario_a_la_vista_y_varias_veces():
    s = item_hp.Seguimiento(faltas=3)
    assert s.mirar(CON) == "esta"
    assert s.mirar(CERRADO) == "cerrado" and s.mirar(CERRADO) == "cerrado"      # cerrado no cuenta
    assert s.mirar(GASTADO) == "falta" and s.mirar(CON) == "esta"                # lo tapó el mouse un momento: sigue
    assert [s.mirar(GASTADO) for _ in range(3)] == ["falta", "falta", "terminado"]


class VigiaFalso:
    def __init__(self, frames):
        self.frames, self.avisos = list(frames), []
        self.capture = type("C", (), {"capture": lambda _c: self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]})()

    def avisar(self, clave, texto, cooldown=0, grave=False):
        self.avisos.append((clave, texto))

    def usuario_activo(self):
        return False

    def reviver(self):
        return type("R", (), {"a_pantalla": staticmethod(lambda x, y: None)})()


@pytest.fixture
def bot(monkeypatch):
    cfg = {"pocion_vida": {"tecla": "f4"}, "item_hp": {"activo": True}}
    monkeypatch.setattr(auto, "load_config", lambda: cfg)
    guardado = []
    monkeypatch.setattr(auto, "update_config_keys", lambda **k: guardado.append(k))
    monkeypatch.setattr(auto, "game_focused", lambda: True)
    monkeypatch.setattr(auto.time, "sleep", lambda s: None)
    b = auto.Bot(send_keys=False)
    b.teclas, b.guardado, b.cfg = [], guardado, cfg
    monkeypatch.setattr(b, "_tap", lambda k, hold=0.05: b.teclas.append(k))
    monkeypatch.setattr(b, "tocar", lambda k: b.teclas.append("toca " + k))
    yield b
    b.stop()


def test_con_el_elixir_no_toma_pociones_y_las_demas_teclas_si(bot):
    bot.vigia = VigiaFalso([CON])
    run = auto.Run(auto.MODES["exp"], "exp")
    assert bot._preparar_item_hp(run) and "no tomo pociones" in bot.vigia.avisos[-1][1]
    for t in ("f4", "4", "F4", "3"):
        bot._do(run, ("tecla", t))
    assert bot.teclas == ["4", "3"]


def test_al_arrancar_solo_mira_y_espera_a_que_arranque_la_autocaza(bot, monkeypatch):
    """23/12: el mouse yendo al elixir le cortaba los clics a la autocaza del juego (Atacar, Empezar) al arrancar."""
    monkeypatch.setattr(auto.Bot, "ITEM_HP_CADA", 0.001)
    from auto_m2 import mouse
    movidas = []
    monkeypatch.setattr(mouse, "mover", lambda x, y, *a, **k: movidas.append((x, y)))
    bot.vigia = VigiaFalso([CERRADO] * 3 + [CON] * 3 + [GASTADO] * 10)
    bot.vigia.reviver = lambda: type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x + 5000, y))})()
    run = auto.Run(auto.MODES["exp"], "exp")
    assert bot._preparar_item_hp(run) and bot.teclas == []              # no apretó la I antes de la autocaza
    import threading
    hilo = threading.Thread(target=bot._item_hp_loop, args=(run,), daemon=True)
    hilo.start()
    hilo.join(0.3)
    assert hilo.is_alive() and bot.teclas == [] and movidas == []      # esperando el arranque
    run.arrancado.set()
    hilo.join(5)
    assert not hilo.is_alive() and "toca i" in bot.teclas and movidas and "Se terminó" in bot.vigia.avisos[-1][1]


def test_cuando_se_termina_vuelven_las_pociones_avisa_y_se_apaga(bot, monkeypatch):
    monkeypatch.setattr(auto.Bot, "ITEM_HP_CADA", 0.001)
    bot.vigia = VigiaFalso([CON, CON, CERRADO, CON] + [GASTADO] * 10)
    run = auto.Run(auto.MODES["exp"], "exp")
    run.arrancado.set()
    assert bot._preparar_item_hp(run)
    bot._item_hp_loop(run)                                             # vuelve cuando se terminó el elixir
    assert "toca i" in bot.teclas                                      # el inventario se había cerrado: lo abrió
    assert not bot._item_hp_vivo and bot.guardado == [{"item_hp": {"activo": False}}]
    assert "Se terminó el Elixir del Sol" in bot.vigia.avisos[-1][1]
    bot.teclas.clear()
    bot._do(run, ("tecla", "f4"))
    assert bot.teclas == ["f4"]


def test_si_al_arrancar_no_lo_ve_lo_sigue_buscando(bot, monkeypatch):
    """23/12: al apretar 8 no lo vio (la ventana recién movida) y no volvió a mirar: tomó pociones con el elixir activo."""
    monkeypatch.setattr(auto.Bot, "ITEM_HP_CADA", 0.001)
    bot.vigia = VigiaFalso([GASTADO, GASTADO, GASTADO, CON, CON] + [GASTADO] * 10)
    run = auto.Run(auto.MODES["exp"], "exp")
    assert bot._preparar_item_hp(run) and not bot._item_hp_vivo and "Todavía no veo" in bot.vigia.avisos[-1][1]
    bot._do(run, ("tecla", "f4"))
    assert bot.teclas == ["f4"]                                        # mientras no lo ve, pociones
    run.arrancado.set()
    bot._item_hp_loop(run)
    textos = [t for _, t in bot.vigia.avisos]
    assert any("Ahora sí veo" in t for t in textos) and "Se terminó" in textos[-1]


def test_con_la_opcion_apagada_todo_como_siempre(bot):
    run = auto.Run(auto.MODES["exp"], "exp")
    bot.cfg["item_hp"] = {"activo": False}
    bot.vigia = VigiaFalso([CON])
    assert not bot._preparar_item_hp(run) and bot.vigia.avisos == []
    bot._do(run, ("tecla", "f4"))
    assert bot.teclas == ["f4"]


def test_si_el_inventario_esta_en_otra_pagina_vuelve_a_la_i(bot, monkeypatch):
    """23/12: el inventario quedó en la página II y el bot no veía el elixir (está en la I)."""
    otra = cv2.imread(os.path.join(FIX, "item_hp_pagina2.png"))
    assert item_hp.inventario(otra) == 1 and item_hp.Seguimiento().mirar(otra) == "otra_pagina"
    assert item_hp.pestana(otra) == (652, 231) and item_hp.pestana(CERRADO) is None
    clics = []
    monkeypatch.setattr(auto.Bot, "ITEM_HP_CADA", 0.001)
    from auto_m2 import mouse
    monkeypatch.setattr(mouse, "clic", lambda x, y, *a, **k: clics.append((x, y)))
    bot.vigia = VigiaFalso([otra, otra, CON, CON] + [GASTADO] * 10)
    bot.vigia.reviver = lambda: type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x + 1000, y))})()
    run = auto.Run(auto.MODES["exp"], "exp")
    assert bot._preparar_item_hp(run) and not bot._item_hp_vivo
    run.arrancado.set()
    bot._item_hp_loop(run)
    assert clics == [(1652, 231)] and "Se terminó" in bot.vigia.avisos[-1][1]


def test_si_el_cartel_tapa_el_inventario_saca_el_mouse_en_vez_de_apretar_la_i(bot, monkeypatch):
    """23/12: con el mouse encima, el cartel del elixir tapa el título «Inventario»; el bot creía que estaba cerrado, apretaba
    la I y lo cerraba de verdad."""
    monkeypatch.setattr(auto.Bot, "ITEM_HP_CADA", 0.001)
    movidas = []
    from auto_m2 import mouse
    monkeypatch.setattr(mouse, "mover", lambda x, y, *a, **k: movidas.append((x, y)))
    monkeypatch.setattr(auto.Bot, "_mouse_en", lambda self, p: p != item_hp.LEJOS and (not movidas or movidas[-1] != item_hp.LEJOS))
    # CERRADO hace de «tapado por el cartel»: después de sacar el mouse se ve de nuevo el elixir
    bot.vigia = VigiaFalso([CON, CON, CERRADO, CON, CERRADO, CON] + [GASTADO] * 20)
    bot.vigia.reviver = lambda: type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x, y))})()
    run = auto.Run(auto.MODES["exp"], "exp")
    run.arrancado.set()
    assert bot._preparar_item_hp(run)
    bot._item_hp_loop(run)
    assert "toca i" not in bot.teclas and item_hp.LEJOS in movidas
    assert "Se terminó" in bot.vigia.avisos[-1][1]


def test_lo_ve_activo_con_la_aureola_que_gira():
    """23/12: activo, el casillero se pone blanco y lila y la plantilla entera no lo reconocía (0,6)."""
    activo = cv2.imread(os.path.join(FIX, "item_hp_activo.png"))
    assert item_hp.buscar(activo)[:2] == (633, 305) and item_hp.inventario(activo) == 0
