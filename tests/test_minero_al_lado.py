"""Picar al lado de la veta (paso 4), con un juego falso que dibuja la roca, el cartel bajo el mouse y el chat.

El Minero usa sus ojos de verdad (roca, cartel «Veta de …», chat, canal y posición): acá solo se simula el juego."""
import random
import threading

import cv2
import numpy as np
import pytest

from core import minero as m
from core import posicion, vetas
from core.cartel import DIR_NOMBRES
from core.minero import MINAR, Config, Minero
from tests.test_chat import pantalla

ROCA, MOB = (470, 330), (350, 270)


def _nombre(nombre):
    return cv2.imdecode(np.fromfile(str(DIR_NOMBRES / f"{nombre}.png"), np.uint8), 0) > 127


class Juego:
    """`resultados`: cómo termina cada intento («satisfactoria», «fallo» o «nada»). Cada uno tarda `tarda` s."""

    def __init__(self, resultados, tipo="Veta de Ébano", roca=ROCA, tarda=15.0, junta=True, config=None, pegan=lambda: False, camina=0.0, sordos=()):
        self.camina, self.sordos, self.camina_hasta = camina, set(sordos), 0.0      # sordos: n.º de clics que no arrancan nada
        self.t, self.mouse = 0.0, (0, 0)
        self.resultados, self.tipo, self.roca, self.tarda, self.junta = list(resultados), tipo, roca, tarda, junta
        self.lineas, self.puntos = [], 0
        self.minando_hasta, self.mineral = None, False
        self.clics, self.zetas, self.eventos, self.casos, self.filas, self.avisos = [], [], [], [], [], []
        self.guion = []                                    # (cuándo, qué) cosas que pasan solas
        self.m = Minero(ver=self.ver, clic=self.clic, clic_der=lambda x, y: pytest.fail("clic derecho"), tecla=self.tecla,
                        seguir=self.mover, parado=lambda: self.t > 3000, dormir=self.dormir, reloj=lambda: self.t,
                        config=config, evento=lambda n, **d: self.eventos.append((round(self.t, 1), n, d)),
                        caso=lambda motivo, f, **d: self.casos.append((motivo, d)), ciclo_veta=lambda **d: self.filas.append(d),
                        al_lado=True, pegan=pegan, aviso=self.avisos.append, rng=random.Random(1))

    def dormir(self, s):
        self.t += s
        if self.minando_hasta is not None and self.t >= self.minando_hasta:
            self.minando_hasta = None
            r = self.resultados.pop(0) if self.resultados else "nada"
            if r == "nada":
                self.roca = None
                self.decir("nada")
            else:
                self.mineral = self.mineral or r == "satisfactoria"
                self.puntos = self.puntos % 5 + 1
                self.decir(r, f"puntos_{self.puntos}")
        while self.guion and self.t >= self.guion[0][0]:
            self.guion.pop(0)[1]()

    def decir(self, *lineas):
        self.lineas = (self.lineas + list(lineas))[-4:]

    def mover(self, x, y):
        self.mouse = (x, y)

    def sobre_la_roca(self):
        return self.roca is not None and np.hypot(self.mouse[0] - self.roca[0], self.mouse[1] - self.roca[1]) < 16

    def clic(self, x, y):
        self.mouse = (x, y)
        self.clics.append((round(self.t, 1), x, y))
        if self.minando_hasta is not None:                 # un clic mientras pica corta la minería
            self.minando_hasta = None
            self.decir("finalizada")
        elif self.sobre_la_roca() and len(self.clics) not in self.sordos:
            self.camina_hasta = self.t + self.camina
            self.minando_hasta = self.camina_hasta + self.tarda

    def tecla(self, k):
        assert k == "z"
        self.zetas.append(self.t)
        if self.mineral and self.junta:
            self.mineral = False
            self.decir("recibido_ebano")

    def ver(self):
        self.dormir(0.03)
        f = pantalla(*self.lineas, semilla=1)
        f[:530] = np.maximum(f[:530], 120)                 # piso claro
        if self.t < self.camina_hasta:                     # caminando se corre todo el piso
            f[int(self.t * 40) % 8:530:8, 170:640] = 170
        elif self.minando_hasta is not None:               # el pico sube y baja
            cv2.circle(f, (400 + [-18, 0, 18, 0][int(self.t * 9) % 4], 312), 9, (60, 60, 60), -1)
        cv2.circle(f, MOB, 17, (20, 20, 20), -1)           # un bulto oscuro que no es la veta, más cerca que la roca
        if self.roca:
            cv2.circle(f, self.roca, 18, (25, 25, 25), -1)
        if self.sobre_la_roca():
            t = _nombre(self.tipo)
            y, x = self.mouse[1] - 30, self.mouse[0] - t.shape[1] // 2
            f[y:y + t.shape[0], x:x + t.shape[1]][t] = vetas.VERDE_VETA
        return f

    def correr(self):
        self.m.correr()
        return self

    def de(self, nombre):
        return [d["resultado"] for _t, n, d in self.eventos if n == nombre]


def test_pica_hasta_que_se_agota_sin_hacer_clics_de_mas():
    j = Juego(["fallo", "satisfactoria", "fallo", "nada"]).correr()
    assert j.m.terminado == "agotada"
    assert len(j.clics) == 4 and {c[1:] for c in j.clics} == {ROCA}          # uno por intento, siempre en la roca y nunca en el otro bulto
    fila = j.filas[0]
    assert (fila["tipo_veta"], fila["piques"], fila["exitos"], fila["fallas"], fila["recolecciones"], fila["fin"]) == \
        ("Veta de Ébano", 4, 1, 2, 1, "agotada")
    assert "finalizada" not in [d["mensaje"] for _t, _n, d in j.eventos]
    assert fila["visto_hace"] < 1 and fila["aparecio_hace"] > 55             # si no, `vetas.csv` dice que duró 0 s


def test_recibido_mientras_pica_no_hace_clic():
    j = Juego(["satisfactoria", "fallo", "nada"]).correr()
    recibido = next(t for t, _n, d in j.eventos if d["mensaje"] == "recibido")
    assert not [c for c in j.clics if recibido < c[0] < recibido + 10]


def test_la_z_corre_todo_el_tiempo_que_mina_y_nunca_hace_clic():
    j = Juego(["satisfactoria", "satisfactoria", "nada"], junta=False).correr()      # el mineral no se levanta nunca
    assert len(j.clics) == 3 and j.casos == []             # ni un clic ni una alerta por eso
    huecos = np.diff(j.zetas)
    assert 0.3 < np.median(huecos) < 0.6 and huecos.max() < 1.5


def test_si_algo_corta_la_mineria_vuelve_a_picar_enseguida_y_guarda_que_paso():
    j = Juego(["nada"])
    j.guion = [(8.0, lambda: j.clic(*ROCA))]               # un clic de más, como el de Mateo
    j.correr()
    assert [c[0] for c in j.casos] == ["mineria_finalizada"] and len(j.clics) == 3
    assert j.clics[2][0] - j.clics[1][0] < 1.5 and all("tecla z" in a for a in j.casos[0][1]["antes"])


def test_sin_cartel_no_hace_clic_y_termina():
    j = Juego([], roca=None).correr()                      # solo está el otro bulto
    assert j.clics == [] and j.m.terminado == "sin_picar" and j.casos[0][0] == "sin_roca"


def test_sin_respuesta_del_chat_busca_la_causa_y_deja_la_de_prueba_pero_no_las_buenas():
    j = Juego([], tipo="Veta de Cristal", tarda=9999).correr()
    assert j.de("sin_resultado") == ["sin_causa"] and j.m.terminado == "sin_resultado"
    for tipo in ("Veta de Lágrima de Cielo", "Veta de Ébano"):
        j = Juego(["nada"], tipo=tipo, tarda=200)
        j.m.parado = lambda: j.t > 150
        j.correr()
        assert j.m.terminado is None and j.filas[0]["tipo_veta"] == tipo


def test_si_le_pegan_al_lado_de_la_veta_lo_anota_y_sigue():
    j = Juego(["fallo", "nada"])
    j.m.pegan = lambda: 5 < j.t < 8
    j.correr()
    assert j.de("le_pegan") == ["empieza", "termina"] and j.m.terminado == "agotada"


def test_lee_la_posicion_con_el_mouse_en_el_minimapa_y_la_recuerda_un_rato(monkeypatch):
    j = Juego(["nada"])
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: (161, 849) if j.mouse == m.CURSOR_CASA else None)
    j.correr()
    assert j.filas[0]["id_veta"] == "templo_hwang_161_849"
    assert all(d["posicion"] == (161, 849) for _t, _n, d in j.eventos)


def test_frenarlo_corta_sin_mas_clics():
    j = Juego(["fallo"] * 50)
    j.m.parado = lambda: j.t > 20
    j.correr()
    assert j.t < 25 and j.m.terminado is None and j.filas[0]["fin"] == "fin_de_corrida"


# -- cableado en el bot ------------------------------------------------------------------------

@pytest.fixture
def bot(monkeypatch, tmp_path, request):
    al_lado = getattr(request, "param", True)
    from auto_m2 import automatizador as auto
    from auto_m2 import mouse
    monkeypatch.setattr(auto, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(auto, "load_config", lambda: {"mineria": {"al_lado": al_lado, "z_cada": 0.05, "espera_cartel": 0.01, "min_minado": 0.0,
                                                                   "confirmar": 0.1, "antirrebote": 0.0, "cada": 0.02}})
    j = Juego(["fallo", "nada"], tarda=0.6)
    import time
    t0 = time.monotonic()

    def ver():
        j.dormir(max(0.0, time.monotonic() - t0 - j.t))    # el juego falso va con el reloj real
        return j.__class__.ver(j)

    for nombre, f in (("clic", j.clic), ("mover", j.mover), ("clic_derecho", lambda x, y: None)):
        monkeypatch.setattr(mouse, nombre, f)
    avisos = []
    vigia = type("V", (), {"capture": type("C", (), {"capture": staticmethod(ver)}), "hp_actual": lambda s: None, "envenenado": lambda s: False,
                           "reviver": lambda s: type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x, y))}),
                           "avisar": lambda s, clave, texto, **k: avisos.append(texto)})()
    foco = threading.Event()
    foco.set()
    monkeypatch.setattr(auto, "game_focused", foco.is_set)
    monkeypatch.setattr(auto, "registrar_parada", lambda *a: None)
    monkeypatch.setattr(auto, "key_down", lambda k: j.tecla(k) if k == "z" else None)
    monkeypatch.setattr(auto, "key_up", lambda k: None)
    b = auto.Bot(vigia=vigia)
    b.juego, b.foco, b.avisos, b.carpeta = j, foco, avisos, tmp_path
    yield b
    b.stop()


def _esperar(que, tope=15.0):
    import time
    fin = time.monotonic() + tope
    while not que() and time.monotonic() < fin:
        time.sleep(0.05)
    assert que()


def test_el_modo_7_pica_hasta_agotar_avisa_y_se_apaga_solo(bot):
    bot.toggle("minar")
    _esperar(lambda: bot.active is None)
    assert len(bot.juego.clics) == 2 and bot.juego.zetas and "agotada" in bot.avisos[-1]
    sesion = next((bot.carpeta / "vetas" / "mineria").iterdir())
    assert (sesion / "eventos.csv").exists() and "agotada" in (sesion / "vetas.csv").read_text(encoding="utf-8")
    assert bot._muestras_roca().carpeta == bot.carpeta / "datasets" / "rocas"       # no en el datasets/rocas real


def test_sin_foco_espera_sin_tocar_nada(bot):
    bot.foco.clear()
    bot.toggle("minar")
    threading.Event().wait(0.6)
    assert bot.juego.clics == [] and bot.juego.zetas == [] and bot.active == "Minar"
    bot.foco.set()
    _esperar(lambda: bot.juego.clics)


@pytest.mark.parametrize("bot", [False], indirect=True)
def test_por_defecto_busca_y_sin_vetas_espera_en_el_punto_medio(bot, monkeypatch):
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: (161, 849))
    bot.toggle("minar")
    eventos = lambda: "".join(p.read_text(encoding="utf-8") for p in bot.carpeta.rglob("eventos.csv"))
    _esperar(lambda: "punto_medio" in eventos())
    assert "llego" in eventos() and bot.juego.clics == [] and bot.active == "Minar"


def test_despues_de_morir_al_lado_de_una_veta_no_retoma(bot):
    assert bot.reanudar("minar") is False and bot.active is None         # con `al_lado` no camina


@pytest.mark.parametrize("bot", [False], indirect=True)
def test_siempre_que_se_prende_minar_acomoda_la_camara(bot, monkeypatch):
    from auto_m2 import automatizador as auto
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: (161, 849))
    bot._send_keys, teclas = True, []
    monkeypatch.setattr(auto, "key_down", lambda k: teclas.append(k))
    monkeypatch.setattr(auto, "key_up", lambda k: teclas.append(k + "^"))
    assert bot.reanudar("minar") is True and bot.active == "Minar"
    eventos = lambda: "".join(p.read_text(encoding="utf-8") for p in bot.carpeta.rglob("eventos.csv"))
    camara = lambda: [k for k in teclas if k[0] in "fg"]
    _esperar(lambda: "punto_medio" in eventos())           # al retomar después de morir
    assert camara() == ["f", "f^", "g", "g^"]
    bot.stop()
    teclas.clear()
    bot.toggle("minar")                                    # y prendido a mano o desde el celular (Mateo, 24/12)
    _esperar(lambda: "g^" in teclas)
    assert camara() == ["f", "f^", "g", "g^"]
    bot.stop()
    teclas.clear()
    bot.toggle("minar")
    _esperar(lambda: "f" in teclas)
    bot.stop()                                             # frenado a la mitad: suelta la tecla y no sigue con la otra
    _esperar(lambda: "f^" in teclas)
    threading.Event().wait(0.3)
    assert "g" not in teclas


# -- paso 5: ¿está picando? -----------------------------------------------------------------------

def _confirmadas(j):
    return [(d["resultado"], d["mensaje"]) for _t, n, d in j.eventos if n == "confirmar"]


def test_ve_el_golpe_y_no_hace_clics_de_mas():
    j = Juego(["fallo", "satisfactoria", "nada"]).correr()
    assert [r for r, _ in _confirmadas(j)] == [m.GOLPEA] * 3 and len(j.clics) == 3
    assert "golpe=0." in _confirmadas(j)[0][1] and "tras_clic=" in _confirmadas(j)[0][1]


def test_si_el_clic_no_arranco_nada_lo_ve_enseguida_y_hace_uno_mas():
    j = Juego(["nada"], sordos=[1]).correr()
    assert [r for r, _ in _confirmadas(j)] == [m.SIN_GOLPE, m.GOLPEA] and len(j.clics) == 2
    assert j.clics[1][0] - j.clics[0][0] < 4 and j.casos[0][0] == "sin_golpe"      # antes tardaba un minuto


def test_mientras_camina_hacia_la_roca_espera_sin_confundirlo_con_el_golpe():
    j = Juego(["nada"], camina=3.0).correr()
    assert [r for r, _ in _confirmadas(j)] == [m.GOLPEA] and len(j.clics) == 1
    entro = next(t for t, n, d in j.eventos if n == "estado" and d["resultado"] == m.GOLPEA)
    assert entro - j.clics[0][0] > 3.5


def test_si_camina_y_no_llega_nunca_se_reubica():
    j = Juego(["nada"], camina=9999)
    j.m.parado = lambda: j.t > 12
    j.correr()
    assert _confirmadas(j)[0][0] == m.SE_ACERCA and "reubicar" in [d["estado"] for _t, _n, d in j.eventos]


def test_quieto_y_lejos_de_la_veta():
    j = Juego(["nada"])
    j.m.empezar_al_lado()
    j.m.veta.x, j.m.veta.y, j.m._leer_posicion = 500, 500, lambda f: (530, 500)
    while not _confirmadas(j):
        j.m.paso()
        j.dormir(0.1)
    assert _confirmadas(j)[0][0] == m.LEJOS
