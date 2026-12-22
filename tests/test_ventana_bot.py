"""El bot se queda con su cliente del juego (Mateo, 22/12): si se cierra, frena y avisa; nunca pasa al otro (la tienda)."""
import pytest

from auto_m2 import automatizador as auto
from auto_m2 import clientes
from auto_m2 import vigia as v
from core import windows

MINADO, TIENDA, EXPLORADOR = 10, 30, 99


@pytest.fixture
def pc(monkeypatch):
    """Dos clientes METIN2 (minado y tienda) y el Explorador en «metin2-auto». `abiertas` se puede tocar en el test."""
    e = {"abiertas": {MINADO: "METIN2", TIENDA: "METIN2", EXPLORADOR: "metin2-auto"}, "pid": {MINADO: 1, TIENDA: 2, EXPLORADOR: 3},
         "adelante": TIENDA}
    monkeypatch.setattr(windows, "list_windows", lambda: list(e["abiertas"].items()))
    monkeypatch.setattr(windows, "existe", lambda h: h in e["abiertas"])
    monkeypatch.setattr(windows, "window_pid", lambda h: e["pid"].get(h, 0) if h in e["abiertas"] else 0)
    monkeypatch.setattr(windows, "window_title", lambda h: e["abiertas"].get(h, ""))
    monkeypatch.setattr(windows, "foreground_hwnd", lambda: e["adelante"])
    monkeypatch.setattr(windows, "foreground_title", lambda: e["abiertas"].get(e["adelante"], ""))
    monkeypatch.setattr(windows, "client_rect", lambda h: {"left": 0, "top": 0, "width": 800, "height": 600} if h in e["abiertas"] else None)
    monkeypatch.setattr(windows, "is_minimized", lambda h: False)
    return e


def test_con_ventana_fija_find_window_da_esa_o_ninguna(pc):
    pc["abiertas"] = {TIENDA: "METIN2", MINADO: "METIN2", EXPLORADOR: "metin2-auto"}
    assert windows.find_window("metin2") == TIENDA                     # sin fijar: la de más arriba, como siempre
    windows.fijar_ventana(MINADO, "metin2")
    assert windows.find_window("metin2") == MINADO
    del pc["abiertas"][MINADO]
    assert windows.find_window("metin2") is None and windows.ventana_fija_cerrada()


def test_si_windows_reusa_el_numero_para_otro_proceso_cuenta_como_cerrada(pc):
    windows.fijar_ventana(MINADO, "metin2")
    pc["pid"][MINADO] = 77
    assert windows.ventana_fija_cerrada() and windows.find_window("metin2") is None


@pytest.fixture
def bot(pc, monkeypatch):
    monkeypatch.setattr(auto, "GAME_WINDOW", "metin2")
    monkeypatch.delenv("M2_VENTANA_N", raising=False)
    b = auto.Bot(send_keys=False)
    yield b
    b.stop()


def test_la_tecla_prende_el_modo_en_el_cliente_donde_se_aprieta(bot, pc):
    pc["adelante"] = MINADO
    bot.tecla_modo("exp")
    assert bot.active == auto.MODES["exp"].name and windows.ventana_fija() == MINADO


def test_con_un_modo_andando_la_tecla_del_otro_cliente_no_lo_frena(bot, pc):
    pc["adelante"] = MINADO
    bot.tecla_modo("exp")
    pc["adelante"] = TIENDA
    bot.tecla_modo("exp")
    assert bot.active == auto.MODES["exp"].name and windows.ventana_fija() == MINADO
    assert not auto.game_focused()                                     # la tienda adelante no es «el juego» del bot


def test_si_se_cerro_su_juego_no_prende_en_el_otro(bot, pc):
    windows.fijar_ventana(MINADO, "metin2")
    del pc["abiertas"][MINADO]
    bot.toggle("exp")                                                  # desde el HUD o el celular, sin ventana
    assert bot.active is None and windows.ventana_fija() == MINADO
    with pytest.raises(auto.Rechazo):
        bot.manejadores_de_control()["prender"]("exp")
    with pytest.raises(auto.Rechazo):
        bot.tienda()
    pc["adelante"] = TIENDA                                            # con la tecla, en un cliente a propósito, sí
    bot.tecla_modo("exp")
    assert bot.active == auto.MODES["exp"].name and windows.ventana_fija() == TIENDA


class FakeBot:
    active, active_id = "Minar", "minar"

    def __init__(self):
        self.paro = False

    def stop(self):
        self.paro, self.active = True, None


def test_el_vigia_frena_y_avisa_si_se_cierra_el_juego_del_bot(pc, monkeypatch):
    avisos = []
    monkeypatch.setattr(v, "anotar_aviso", lambda clave, texto, grave=False: avisos.append((clave, grave)))
    b = FakeBot()
    vg = v.Vigia({}, bot=b, clock=lambda: 0.0)
    windows.fijar_ventana(MINADO, "metin2")
    assert not vg.revisar_ventana() and not b.paro
    del pc["abiertas"][MINADO]
    assert vg.revisar_ventana() and b.paro and avisos == [("juego_cerrado", True)]
    assert "Minar" in vg.ultimo_aviso[1]
    assert not vg.revisar_ventana()                                    # ya frenado: no repite


def test_el_panel_muestra_el_juego_del_bot_cerrado(pc):
    vs = clientes.listar("metin2", None, capturar=lambda r: None, del_bot=str(MINADO), cerrada=True)
    assert [x["titulo"] for x in vs][-1] == "Juego del bot: cerrado" and vs[-1]["bot"] and not vs[-1]["imagen"]
    assert sum(x["bot"] for x in vs) == 2                              # el minado (todavía en la lista de prueba) y la tarjeta


def test_el_panel_marca_la_ventana_que_dice_el_bot(pc):
    vs = clientes.listar("metin2", "Minar", capturar=lambda r: None, del_bot=str(MINADO))
    assert [x["id"] for x in vs if x["bot"]] == [str(MINADO)] and next(x for x in vs if x["bot"])["titulo"] == "Minar"
