import os
import random

import cv2
import numpy as np

from auto_m2 import humano, revivir
from core.config import TEMPLATES_DIR


class FakeBot:
    def __init__(self):
        self.teclas, self.reanudado = [], None

    def tocar(self, k):
        self.teclas.append(k)

    def reanudar(self, modo):
        self.reanudado = modo


class FakeVigia:
    def __init__(self):
        self.avisos = []

    def avisar(self, clave, texto, cooldown=0, grave=False):
        self.avisos.append(texto)


def armar(cfg_revivir, frames):
    """Reviver con todo lo de afuera (pantalla, mouse, relojes) reemplazado."""
    t = [0.0]
    v, b = FakeVigia(), FakeBot()
    r = revivir.Reviver({"game_window": "x", "revivir": cfg_revivir}, v, b)
    clics, cola = [], list(frames)
    r.rng = random.Random(1)
    r.reloj = lambda: t[0]
    r.dormir = lambda s: t.__setitem__(0, t[0] + s)
    r.capturar = lambda: cola.pop(0) if len(cola) > 1 else cola[0]
    r.a_pantalla = lambda x, y: (x + 100, y + 50)
    r.traer_juego = lambda: True
    r.clic = lambda x, y: clics.append((x, y))
    return r, v, b, clics


def con_menu():
    tmpl = cv2.imread(os.path.join(TEMPLATES_DIR, revivir.PLANTILLA))
    frame = np.zeros((600, 800, 3), np.uint8)
    h, w = tmpl.shape[:2]
    frame[99:99 + h, 64:64 + w] = tmpl
    return frame


SIN_MENU = np.zeros((600, 800, 3), np.uint8)


def test_revive_reintenta_si_el_menu_sigue_y_retoma_el_modo():
    r, v, b, clics = armar({"despues": ["k"], "reanudar": True}, [con_menu(), con_menu(), SIN_MENU])
    assert r.revivir("m3") is True
    assert len(clics) == 2                       # el primer clic no alcanzó: «todavía no es posible»
    x, y = clics[0]
    assert abs(x - (100 + 64 + 87)) <= 4 and abs(y - (50 + 99 + 11 - 30)) <= 4   # sobre el botón «Aquí»
    assert b.teclas == ["k"] and b.reanudado == "m3"


def test_no_retoma_el_modo_si_reanudar_esta_apagado():
    r, v, b, clics = armar({"reanudar": False}, [con_menu(), SIN_MENU])
    assert r.revivir("m3") is True and b.reanudado is None and b.teclas == []


def test_si_el_menu_nunca_aparece_avisa_y_no_hace_clic():
    r, v, b, clics = armar({}, [SIN_MENU])
    assert r.revivir("m3") is False and clics == [] and "no logré revivir" in v.avisos[-1]


def test_tope_de_muertes_por_hora():
    r, v, b, clics = armar({"max_muertes_hora": 2}, [con_menu(), SIN_MENU] * 3)
    assert r.revivir("m3") and r.revivir("m3")
    assert r.revivir("m3") is False and "no revivo más" in v.avisos[-1]


def test_apagado_no_hace_nada():
    r, v, b, clics = armar({"activo": False}, [con_menu()])
    assert r.disparar("m3") is False and clics == []


def test_curva_termina_en_el_destino_y_no_es_recta():
    rng = random.Random(3)
    pts = humano.curva((10, 10), (400, 300), rng=rng)
    assert pts[-1] == (400, 300) and len(pts) >= 8
    # alguna vez se aparta de la recta que une los dos puntos
    desvio = max(abs((300 - 10) * (x - 10) - (400 - 10) * (y - 10)) / 486 for x, y in pts)
    assert desvio > 2


def test_jitter_y_espera_quedan_en_rango():
    rng = random.Random(5)
    for _ in range(50):
        x, y = humano.jitter((100, 100), 4, rng)
        assert 96 <= x <= 104 and 96 <= y <= 104
        assert 1.0 <= humano.espera(1.0, 2.0, rng) <= 2.0


def con_ventana(encendido=True, x=340, y=64):
    """Cuadro con la ventana Autocaza (título + botón Atacar en el estado pedido)."""
    f = np.zeros((600, 800, 3), np.uint8)
    t = cv2.imread(os.path.join(TEMPLATES_DIR, revivir.TITULO_AUTOCAZA))
    h, w = t.shape[:2]
    f[y:y + h, x:x + w] = t
    b = cv2.imread(os.path.join(TEMPLATES_DIR, revivir.ATACAR_ENCENDIDO if encendido else revivir.ATACAR_APAGADO))
    bh, bw = b.shape[:2]
    bx, by = x + revivir.OFFSET_ATACAR_CAJA[0], y + revivir.OFFSET_ATACAR_CAJA[1]
    f[by:by + bh, bx:bx + bw] = b
    return f


def test_si_atacar_esta_apagado_lo_enciende_y_despues_aprieta_empezar():
    # revivir; K; ventana con Atacar apagado; clic en Atacar; ahora encendido; clic en Empezar; ventana cerrada
    r, v, b, clics = armar({"autocaza": True, "reanudar": False},
                           [con_menu(), SIN_MENU, con_ventana(False), con_ventana(True), SIN_MENU])
    assert r.revivir("m3") is True
    assert b.teclas == ["k"] and len(clics) == 3     # Aquí, Atacar, Empezar
    ax, ay = clics[1]; ex, ey = clics[2]
    assert abs(ax - (100 + 340 + 149)) <= 3 and abs(ay - (50 + 64 + 328)) <= 3
    assert abs(ex - (100 + 340 + 59)) <= 3 and abs(ey - (50 + 64 + 461)) <= 3


def test_si_atacar_ya_esta_encendido_no_lo_toca():
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU, con_ventana(True), SIN_MENU])
    assert r.revivir("m3") and len(clics) == 2       # Aquí y Empezar, nada más


def test_cierra_la_ventana_si_queda_abierta():
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU, con_ventana(True), con_ventana(True), SIN_MENU])
    assert r.revivir("m3") and b.teclas == ["k", "k"]   # K abre, K cierra


def test_si_atacar_no_se_enciende_no_aprieta_empezar_y_avisa():
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU, con_ventana(False)])
    assert r.revivir("m3") and "no pude encender" in v.avisos[-1]
    assert len(clics) == 1 + 3                       # Aquí + 3 intentos sobre Atacar, ningún Empezar


def test_si_la_ventana_nunca_se_abre_avisa():
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU])
    assert r.revivir("m3") and b.teclas == ["k", "k"] and "no pude encender" in v.avisos[-1]


def test_al_reanudar_el_modo_no_enciende_el_autocaza_dos_veces():
    # el modo, al arrancar, ya hace K → Atacar → Empezar: el revivir solo hace clic en «Aquí»
    r, v, b, clics = armar({"autocaza": True, "reanudar": True}, [con_menu(), SIN_MENU])
    assert r.revivir("exp") is True
    assert b.teclas == [] and len(clics) == 1 and b.reanudado == "exp"


def test_detener_autocaza_hace_k_y_clic_en_detener():
    r, v, b, clics = armar({}, [con_ventana(True), SIN_MENU])
    assert r.detener_autocaza("k") is True
    assert b.teclas == ["k"] and len(clics) == 1
    x, y = clics[0]
    assert abs(x - (100 + 340 + 137)) <= 3 and abs(y - (50 + 64 + 461)) <= 3


def test_detener_autocaza_falla_si_no_aparece_la_ventana():
    r, v, b, clics = armar({}, [SIN_MENU])
    assert r.detener_autocaza("k") is False and clics == []


def test_un_freno_manual_mientras_estaba_muerta_gana_sobre_el_revivir():
    """El revivir retomaba el modo a los 6 s de un «apagar» y la volvía a mandar a minar (3060, 11/12)."""
    from auto_m2.automatizador import Bot as Automatizador
    bot = Automatizador(send_keys=False)
    prendidos = []
    bot.toggle = prendidos.append
    bot.frenar()
    bot.reanudar("7")
    assert prendidos == []
    bot._frenado_en -= Automatizador.FRENO_RESPETA_S + 1          # frenado hace rato: el revivir sí retoma
    bot.reanudar("7")
    assert prendidos == ["7"]


def test_frenada_a_mano_no_revive_sola():
    """3060, 11/12: tras el «apagar» clickeó «Volver a Empezar Aquí» al lado del Segador y murió otra vez a los 10 s."""
    r, v, b, clics = armar({"reanudar": True}, [con_menu(), SIN_MENU])
    b.frenado_hace_poco = lambda: True
    assert r.revivir("7") is False and clics == [] and "no revivo" in v.avisos[-1]
