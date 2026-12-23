"""Abrir cuentas del launcher desde el celular (Mateo, 23/12): quieto, ya; minando, en el tiempo muerto (sin vetas, antes de
cambiar de canal) y después sigue minando; la de la tienda arma la tienda primero; el bot vuelve a su ventana."""
import threading
import time

import pytest

from auto_m2 import automatizador as auto
from auto_m2 import clientes
from core import windows

PRINCIPAL, TIENDA, NUEVA = 10, 30, 50
CUENTAS = [{"nombre": "hutchy", "rol": "principal", "pos": [0, 0]}, {"nombre": "hutchyDos", "rol": "chamana", "pos": [1104, 0]},
           {"nombre": "tienda123", "rol": "tienda", "pos": [-816, 0]}, {"nombre": "minero01"}]      # inventadas (las reales, en config.json)


class VigiaFalso:
    def __init__(self):
        self.avisos, self.cambiando_canal = [], False
        self.capture = type("C", (), {"capture": lambda _c: None})()

    def avisar(self, clave, texto, cooldown=0, grave=False):
        self.avisos.append((clave, texto, grave))

    def usuario_activo(self):
        return False

    def hp_actual(self):
        return None


@pytest.fixture
def bot(monkeypatch):
    e = {"abiertas": {PRINCIPAL: "METIN2", TIENDA: "METIN2"}}
    monkeypatch.setattr(windows, "list_windows", lambda: list(e["abiertas"].items()))
    monkeypatch.setattr(windows, "existe", lambda h: h in e["abiertas"])
    monkeypatch.setattr(windows, "window_pid", lambda h: h)
    monkeypatch.setattr(windows, "window_title", lambda h: e["abiertas"].get(h, ""))
    monkeypatch.setattr(windows, "client_rect", lambda h: {"left": 0, "top": 0, "width": 800, "height": 600} if h in e["abiertas"] else None)
    monkeypatch.setattr(windows, "bring_to_front", lambda h: True)
    monkeypatch.setattr(windows, "mover", lambda h, x, y: e.setdefault("movidas", []).append((h, x, y)))
    monkeypatch.setattr(auto, "GAME_WINDOW", "metin2")
    monkeypatch.setattr(auto, "cuentas_conocidas", lambda: CUENTAS)
    monkeypatch.setattr(auto.time, "sleep", lambda s: None)
    b = auto.Bot(send_keys=False, vigia=VigiaFalso())
    b.pc = e
    yield b
    b.stop()


def esperar(cond, tope=5.0):
    fin = time.time() + tope
    while not cond() and time.time() < fin:
        time.sleep(0.02)
    return cond()


def test_una_cuenta_que_no_esta_en_la_lista_no():
    b = auto.Bot(send_keys=False, vigia=VigiaFalso())
    with pytest.raises(auto.Rechazo, match="no conozco"):
        b.pedir_cuenta("cualquiera")


def test_con_el_bot_quieto_la_abre_ya_y_avisa(bot, monkeypatch):
    abiertas = []
    monkeypatch.setattr(bot, "_abrir_cuenta", lambda n: abiertas.append(n) or "abierta y entré al CH3")
    assert bot.pedir_cuenta("HUTCHY") == "abriendo «hutchy»"
    assert esperar(lambda: bot._cuenta_en_curso is None and abiertas)
    assert abiertas == ["hutchy"] and bot.vigia.avisos[-1][:2] == ("cuenta", "🎮 Cuenta «hutchy»: abierta y entré al CH3.")
    assert next(c for c in bot.estado_cuentas() if c["nombre"] == "hutchy")["detalle"] == "abierta y entré al CH3"


def test_minando_espera_el_tiempo_muerto_y_despues_sigue_minando(bot, monkeypatch):
    orden = []
    monkeypatch.setattr(bot, "_abrir_cuenta", lambda n: orden.append(("abre", n, bot.active)) or "abierta")
    monkeypatch.setattr(bot, "reanudar", lambda m: orden.append(("reanuda", m)) or True)
    monkeypatch.setattr(bot, "_cambiar_canal", lambda *a: orden.append(("cambia_canal",)) or 3)
    windows.fijar_ventana(PRINCIPAL, "metin2")
    run = bot._run = auto.Run(auto.MODES["minar"], "minar")             # minando (sin hilos: solo el estado)
    assert "cuando el minero no vea más vetas" in bot.pedir_cuenta("hutchyDos")
    assert not bot.atender_cuentas() and orden == []                    # el vigía no la abre mientras mina
    assert bot._cambiar_o_atender(4, None, None, run) is None          # sin vetas: en vez de cambiar de canal...
    assert run.stop.is_set() and bot._run is None
    assert esperar(lambda: ("reanuda", "minar") in orden)
    assert orden == [("abre", "hutchyDos", None), ("reanuda", "minar")]           # ...la abre, y vuelve a minar
    assert windows.ventana_fija() == PRINCIPAL


def test_sin_nada_en_cola_el_minero_cambia_de_canal_como_siempre(bot, monkeypatch):
    monkeypatch.setattr(bot, "_cambiar_canal", lambda *a: 5)
    run = bot._run = auto.Run(auto.MODES["minar"], "minar")
    assert bot._cambiar_o_atender(5, None, None, run) == 5 and not run.stop.is_set()


def test_mientras_abre_una_cuenta_no_se_prende_ningun_modo(bot):
    bot._cuenta_en_curso = "hutchy"
    bot.toggle("exp")
    assert bot.active is None and "después" in bot.vigia.avisos[-1][1]
    with pytest.raises(auto.Rechazo):
        bot.manejadores_de_control()["tienda"]("publicar")


class LanzadorFalso:
    def __init__(self, bot, resultado="lanzada"):
        self.bot, self.resultado, self.pedidas = bot, resultado, []

    def abrir(self, nombre):
        self.pedidas.append(nombre)
        if self.resultado == "lanzada":
            self.bot.pc["abiertas"][NUEVA] = "METIN2"                   # aparece la ventana del juego
        return self.resultado


def test_la_cuenta_de_la_tienda_arma_la_tienda_en_su_ventana_y_el_bot_vuelve_a_la_suya(bot, monkeypatch):
    lz = LanzadorFalso(bot)
    monkeypatch.setattr(bot, "_lanzador", lambda: lz)
    monkeypatch.setattr(bot, "_esperar_pantalla", lambda nombres, tope: windows.find_window("metin2") == NUEVA)
    tiendas = []

    def tienda(publicar=False, ventana=None):
        tiendas.append((publicar, ventana, windows.find_window("metin2")))
        bot._ultima_tienda = "Tienda publicada: 6 Diamante"
        return "arrancó"
    monkeypatch.setattr(bot, "tienda", tienda)
    windows.fijar_ventana(PRINCIPAL, "metin2")
    assert bot._abrir_cuenta("tienda123") == "abierta; tienda: Tienda publicada: 6 Diamante"
    assert lz.pedidas == ["tienda123"] and tiendas == [(True, NUEVA, NUEVA)]
    assert (NUEVA, -816, 0) in bot.pc["movidas"]                        # al segundo monitor
    assert windows.ventana_fija() == PRINCIPAL                          # el bot sigue con la suya
    assert bot.manejadores_de_control()["estado"](None)["ventanas_cuentas"] == {str(NUEVA): "tienda123"}


def test_otra_cuenta_entra_al_juego_con_jugar(bot, monkeypatch):
    monkeypatch.setattr(bot, "_lanzador", lambda: LanzadorFalso(bot))
    monkeypatch.setattr(bot, "_esperar_pantalla", lambda nombres, tope: True)
    vistas = []
    monkeypatch.setattr(bot, "manejadores_de_control",
                        lambda: {"jugar": lambda a: vistas.append(windows.find_window("metin2")) or "entré al CH2"})
    assert bot._abrir_cuenta("hutchyDos") == "abierta y entré al CH2"
    assert vistas == [NUEVA] and (NUEVA, 1104, 0) in bot.pc["movidas"] and windows.ventana_fija() is None


def test_si_el_launcher_dice_que_ya_estaba_abierta_no_espera_ventana(bot, monkeypatch):
    monkeypatch.setattr(bot, "_lanzador", lambda: LanzadorFalso(bot, "ya_abierta"))
    assert "ya estaba abierta" in bot._abrir_cuenta("hutchy")


def test_si_no_aparece_la_ventana_frena(bot, monkeypatch):
    monkeypatch.setattr(bot, "_lanzador", lambda: LanzadorFalso(bot, "lanzada_sin_ventana"))
    monkeypatch.setattr(auto, "ESPERA_VENTANA_NUEVA", 0.0)
    with pytest.raises(RuntimeError, match="no apareció"):
        bot._abrir_cuenta("hutchy")


def test_un_problema_del_launcher_llega_al_celular_como_aviso_grave(bot, monkeypatch):
    from core.launcher import Problema

    def falla(n):
        raise Problema("no encuentro «Library» en el launcher")
    monkeypatch.setattr(bot, "_abrir_cuenta", falla)
    bot.pedir_cuenta("hutchy")
    assert esperar(lambda: bot._cuenta_en_curso is None and bot.vigia.avisos)
    assert bot.vigia.avisos[-1] == ("cuenta", "🎮 Cuenta «hutchy»: frené: no encuentro «Library» en el launcher.", True)
    assert not bot.vigia.cambiando_canal


def test_dos_pedidos_de_la_misma_cuenta_van_una_vez(bot, monkeypatch):
    bot._run = auto.Run(auto.MODES["minar"], "minar")
    bot.pedir_cuenta("hutchy")
    assert "ya está en camino" in bot.pedir_cuenta("hutchy") and bot._cola_cuentas == ["hutchy"]
    assert [c["estado"] for c in bot.estado_cuentas() if c["nombre"] == "hutchy"] == ["en_cola"]


def test_sin_cuentas_en_config_no_hay_ninguna(monkeypatch):
    """Los nombres de cuenta no van en el código (el repo es público): sin "cuentas" en config.json, la lista está vacía."""
    monkeypatch.setattr(auto, "load_config", lambda: {})
    assert auto.cuentas_conocidas() == []
