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
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU] + [con_ventana(True)] * 3 + [SIN_MENU])
    assert r.revivir("m3") and b.teclas == ["k", "k"]   # K abre, K cierra


def test_si_atacar_no_se_enciende_no_aprieta_empezar_y_avisa():
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU, con_ventana(False)])
    assert r.revivir("m3") and "no pude encender" in v.avisos[-1]
    assert len(clics) == 1 + 3                       # Aquí + 3 intentos sobre Atacar, ningún Empezar


def test_si_la_ventana_nunca_se_abre_avisa():
    r, v, b, clics = armar({"autocaza": True}, [con_menu(), SIN_MENU])
    assert r.revivir("m3") and b.teclas == ["k", "k", "k"] and "no pude encender" in v.avisos[-1]


def test_al_reanudar_el_modo_no_enciende_el_autocaza_dos_veces():
    # el modo, al arrancar, ya hace K → Atacar → Empezar: el revivir solo hace clic en «Aquí»
    r, v, b, clics = armar({"autocaza": True, "reanudar": True}, [con_menu(), con_menu(), SIN_MENU])     # la primera, para ver quién lo mató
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


# -- la ventana de verdad (28/12 01:04: quedó abierta, con Atacar apagado y sin empezar) -----

APAGADA = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "autocaza_apagada.png"))


class Autocaza:
    """La ventana del juego: K la abre y la cierra (tarda `lenta` s en verse, e ignora las primeras `sordas`), y los tres botones."""

    def __init__(self, lenta=0.3, sordas=0, clics_perdidos=0):
        self.lenta, self.sordas, self.perdidos = lenta, sordas, clics_perdidos
        self.abierta_en, self.atacar, self.andando, self.empezares = None, False, False, 0
        self.r, self.v, self.b, _ = armar({}, [SIN_MENU])
        self.r.capturar, self.r.clic, self.b.tocar = self.foto, self.clic, self.tecla

    def tecla(self, k):
        self.b.teclas.append(k)
        if self.sordas:
            self.sordas -= 1
        else:
            self.abierta_en = self.r.reloj() + self.lenta if self.abierta_en is None else None

    def foto(self):
        if self.abierta_en is None or self.r.reloj() < self.abierta_en:
            return SIN_MENU
        f = APAGADA.copy()
        if self.atacar:
            on = cv2.imread(os.path.join(TEMPLATES_DIR, revivir.ATACAR_ENCENDIDO))
            x, y = 340 + revivir.OFFSET_ATACAR_CAJA[0], 64 + revivir.OFFSET_ATACAR_CAJA[1]
            f[y:y + on.shape[0], x:x + on.shape[1]] = on
        if self.andando:                                    # «Empezar» hundido y «Detener» levantado
            a, b = f[514:536, 362:438].copy(), f[514:536, 440:516].copy()
            f[514:536, 362:438], f[514:536, 440:516] = b, a
        return f

    def clic(self, x, y):
        x, y = x - 100, y - 50
        if abs(x - 489) < 12 and abs(y - 392) < 8:
            self.atacar = not self.atacar
        elif abs(x - 399) < 30 and abs(y - 525) < 8:
            self.empezares += 1
            if self.perdidos:
                self.perdidos -= 1
            else:
                self.andando = True


def test_lee_si_la_autocaza_esta_andando():
    j = Autocaza(lenta=0)
    j.tecla("k")
    assert j.r._andando(j.foto(), (340, 64)) is False
    j.andando = True
    assert j.r._andando(j.foto(), (340, 64)) is True
    assert j.r._andando(SIN_MENU, (340, 64)) is None


def test_prende_atacar_y_empezar_y_cierra_la_ventana():
    j = Autocaza()
    assert j.r.encender_autocaza("k") is True
    assert j.atacar and j.andando and j.empezares == 1 and j.abierta_en is None and j.b.teclas == ["k", "k"]


def test_recien_entrado_la_ventana_tarda_y_no_la_cierra_con_otra_k():
    for lenta in (1.0, 2.0, 2.8):
        j = Autocaza(lenta=lenta)
        assert j.r.encender_autocaza("k") and j.andando and j.b.teclas == ["k", "k"], lenta


def test_si_el_juego_no_toma_la_primera_k_insiste():
    j = Autocaza(sordas=2)
    assert j.r.encender_autocaza("k") and j.andando


def test_si_empezar_no_responde_lo_aprieta_de_nuevo():
    j = Autocaza(clics_perdidos=1)
    assert j.r.encender_autocaza("k") and j.andando and j.empezares == 2


def test_si_no_empieza_nunca_lo_dice_y_no_deja_la_ventana_abierta():
    j = Autocaza(clics_perdidos=99)
    assert j.r.encender_autocaza("k") is False and j.empezares == 3 and j.abierta_en is None


# -- curarse antes de seguir (Mateo, 28/12: revivía, arrancaba la autocaza y lo volvían a matar) -----

BARRA = [0.07375, 0.9483333333333334, 0.12, 0.008333333333333333]     # la de config.json, a 800×600


def con_vida(vida, pendiente=0.0, menu=False):
    """La barra como la pinta el juego: rojo claro (255) la vida, rojo oscuro (114) lo que falta curar de la poción, gris el resto."""
    f = con_menu() if menu else SIN_MENU.copy()
    x, y, w, h = 59, 569, 96, 5
    f[y:y + h, x:x + w] = (44, 44, 44)
    f[y:y + h, x:x + round(w * min(vida + pendiente, 1))] = (30, 28, 114)
    f[y:y + h, x:x + round(w * vida)] = (90, 90, 255)
    return f


class Juego:
    """Muerto en el menú hasta el clic en «Aquí». Cada poción deja 25 % pendiente, que se cura a `cura` por segundo; le pegan `golpe`
    por segundo, y a los `lo_matan` s de cada una de las primeras vidas muere de nuevo."""

    def __init__(self, cura=0.05, golpe=0.0, lo_matan=(), pociones=999, cfg=None):
        self.cura, self.golpe, self.lo_matan, self.quedan = cura, golpe, list(lo_matan), pociones
        self.muerto, self.vida, self.pend, self.t, self.muere_en = True, 0.0, 0.0, 0.0, None
        self.r, self.v, self.b, self.clics = armar({"reanudar": True, "autocaza": True, "max_muertes_hora": 3}, [SIN_MENU])
        self.r.cfg.update({"hp_bar": BARRA, "pocion_vida": {"tecla": "f4", "espera": 1.5}} if cfg is None else cfg)
        self.adelante, self.al_reanudar = True, []
        self.r.capturar, self.r.clic, self.b.tocar = self.foto, self.clic, self.tecla
        self.r.puede_tocar, self.r.en_juego = lambda: self.adelante, lambda f: True
        self.b.reanudar = lambda modo: self.al_reanudar.append((modo, self.vida))
        self.r.dormir = self.dormir

    def dormir(self, s):
        self.t += s
        if not self.muerto:
            c = min(self.pend, self.cura * s)
            self.pend, self.vida = self.pend - c, max(min(self.vida + c - self.golpe * s, 1.0), 0.03)
            if self.muere_en is not None and self.t >= self.muere_en:
                self.muerto, self.muere_en = True, None

    def foto(self):
        self.r.reloj = lambda: self.t
        return con_vida(0 if self.muerto else self.vida, self.pend, self.muerto)

    def clic(self, x, y):
        self.clics.append((x, y))
        self.muerto, self.vida, self.pend = False, 0.05, 0.0
        self.muere_en = self.t + self.lo_matan.pop(0) if self.lo_matan else None

    def tecla(self, k):
        self.b.teclas.append(k)
        if k == "f4" and self.quedan:
            self.quedan, self.pend = self.quedan - 1, min(self.pend + 0.25, 1 - self.vida)


def test_revivido_se_cura_al_maximo_antes_de_arrancar():
    j = Juego()
    assert j.r.revivir("exp") is True
    assert len(j.al_reanudar) == 1 and j.al_reanudar[0][0] == "exp" and j.al_reanudar[0][1] >= 0.97
    assert set(j.b.teclas) == {"f4"}                  # ni la K ni nada más hasta estar curado


def test_lo_que_falta_curar_de_la_pocion_no_cuenta_como_vida():
    """28/12 02:24: con el rojo oscuro llegando al 83 % el personaje estaba muerto. Con la poción cubriendo toda la barra no arranca, ni
    gasta más pociones: espera a que cure."""
    j = Juego(cura=0.02)
    assert j.r.revivir("exp") is True and j.al_reanudar[0][1] >= 0.97
    assert len(j.b.teclas) <= 6                       # 4 alcanzan para el 95 % que faltaba


def test_si_lo_matan_mientras_se_cura_revive_y_se_cura_de_nuevo():
    j = Juego(lo_matan=[8, 9])
    assert j.r.revivir("exp") is True
    assert len(j.clics) == 3 and len(j.r.muertes) == 3 and len(j.al_reanudar) == 1 and j.al_reanudar[0][1] >= 0.97


def test_los_demas_modos_siguen_con_el_tope_por_hora():
    j = Juego(lo_matan=[8] * 10)
    assert j.r.revivir("minar") is False
    assert len(j.clics) == 3 and j.al_reanudar == [] and "no revivo más" in j.v.avisos[-1]


def culpable(monkeypatch, quien):
    from core import enemigos
    monkeypatch.setattr(enemigos, "quien_mato", lambda f: quien)


def test_la_autocaza_no_para_por_muertes_de_mobs(monkeypatch):
    """Mateo, 31/12: a la cuarta muerte de la hora quedó parada toda la mañana."""
    culpable(monkeypatch, "mob")
    j = Juego(lo_matan=[8] * 14)
    assert j.r.revivir("exp") is True and len(j.clics) == 15 and len(j.al_reanudar) == 1


def test_una_persona_que_lo_mata_sin_parar_la_corta(monkeypatch):
    culpable(monkeypatch, "persona")
    j = Juego(lo_matan=[8] * 14)
    assert j.r.revivir("exp") is False and len(j.clics) == 9 and j.al_reanudar == []      # la décima ya no revive
    assert "10 veces en 10 min" in j.v.avisos[-1] and "otra persona" in j.v.avisos[-1]


def test_muertes_espaciadas_por_personas_no_la_cortan(monkeypatch):
    culpable(monkeypatch, "persona")
    j = Juego()
    for _ in range(12):
        j.muerto = True
        assert j.r.revivir("exp") is True
        j.t += 120
    assert len(j.al_reanudar) == 12


def test_sin_pociones_rojas_no_sigue(monkeypatch):
    j = Juego(pociones=2)
    monkeypatch.setattr(j.r, "sin_pociones", lambda f: j.quedan == 0)
    assert j.r.revivir("exp") is False and j.al_reanudar == [] and "pociones rojas" in j.v.avisos[-1] and j.t < 60
    j.muerto = True
    assert j.r.revivir("exp") is False and len(j.clics) == 1                                # ya sin ninguna, ni revive


def test_con_pociones_la_autocaza_arranca_aunque_no_llegue_al_maximo(monkeypatch):
    monkeypatch.setattr(revivir, "TOPE_CURA_S", 90.0)
    j = Juego(cura=0.001)
    assert j.r.revivir("exp") is True and len(j.al_reanudar) == 1


def test_si_no_llega_al_maximo_avisa_y_no_arranca(monkeypatch):
    monkeypatch.setattr(revivir, "TOPE_CURA_S", 90.0)
    j = Juego(pociones=2)
    assert j.r.revivir("minar") is False and j.al_reanudar == []
    assert sum("Me sigo curando" in a for a in j.v.avisos) == 1 and "no arranqué" in j.v.avisos[-1]
    assert revivir.TOPE_CURA_S <= j.t < revivir.TOPE_CURA_S + 40


def test_frenarlo_o_prender_un_modo_mientras_se_cura_corta():
    for quien in ("frenado", "modo"):
        j = Juego(cura=0.001)
        j.b.frenado_hace_poco = lambda j=j, q=quien: q == "frenado" and j.t > 30
        type(j.b).active = property(lambda b, j=j, q=quien: "Pesca" if q == "modo" and j.t > 30 else None)
        try:
            assert j.r.revivir("exp") is False and j.al_reanudar == [] and j.t < 35, quien
        finally:
            del type(j.b).active


def test_con_el_juego_atras_no_tira_pociones_y_espera(monkeypatch):
    monkeypatch.setattr(revivir, "TOPE_CURA_S", 50.0)
    j = Juego()
    j.adelante = False
    dormir = j.r.dormir

    def vuelve_a_los_100(s):
        dormir(s)
        if j.t > 100 and not j.adelante:
            assert j.b.teclas == []
            j.adelante = True
    j.r.dormir = vuelve_a_los_100                     # más que TOPE_CURA_S: ese rato no cuenta
    assert j.r.revivir("exp") is True and j.t > 100 and j.al_reanudar[0][1] >= 0.97


def test_una_pantalla_sin_la_interfaz_no_vale_como_vida_llena():
    j = Juego()
    j.r.en_juego = lambda f: j.t > 60
    assert j.r.revivir("exp") is True and j.t > 60


def test_sin_la_barra_calibrada_sigue_como_antes():
    j = Juego(cfg={})
    assert j.r.revivir("exp") is True and len(j.al_reanudar) == 1 and j.b.teclas == []


def test_el_recolector_de_banderolas_revive_siempre_y_aunque_no_tenga_pociones(monkeypatch):
    """Mateo, 1/1: que tenga todas las protecciones de los otros modos, para que no quede parado un día entero."""
    culpable(monkeypatch, "mob")
    j = Juego(lo_matan=[8] * 14)
    assert j.r.revivir("banderolas") is True and len(j.clics) == 15 and len(j.al_reanudar) == 1
    j = Juego(pociones=0)
    monkeypatch.setattr(j.r, "sin_pociones", lambda f: True)
    assert j.r.revivir("banderolas") is True and len(j.al_reanudar) == 1


def test_una_persona_que_mata_sin_parar_al_recolector_lo_corta(monkeypatch):
    culpable(monkeypatch, "persona")
    j = Juego(lo_matan=[8] * 14)
    assert j.r.revivir("banderolas") is False and j.al_reanudar == []
