"""El área de la autocaza (Mateo, 28/12): si el personaje sale del cuadrado, vuelve con W/S y Q/E sin cortar la autocaza del juego."""
import math
import random
import threading
import time

import pytest

from auto_m2 import automatizador as auto
from core import area_caza as ac

ESQUINAS = [[163, 649], [210, 697]]
AREA = ac.Area(163, 649, 210, 697)


class Juego:
    """W/S van hacia donde mira la cámara o al revés, Q/E la giran, A/D van al costado. La autocaza tira hacia `presa` todo el tiempo:
    a paso completo si no hay teclas, y a `pelea` veces ese paso si las hay."""

    def __init__(self, pos, camara=40.0, presa=None, pelea=0.35, giro=90.0, vel=6.0, pared=None, demora=0.0):
        self.pos, self.t, self.camara, self.presa, self.pelea = list(pos), 0.0, math.radians(camara), presa, pelea
        self.giro, self.vel, self.pared, self.demora = math.radians(giro), vel, pared, demora
        self.teclas, self.usadas, self.historia, self.foco = set(), set(), [(0.0, tuple(pos))], True

    def apretar(self, t):
        self.teclas.add(t)
        self.usadas.add(t)

    def soltar(self, t): self.teclas.discard(t)
    def reloj(self): return self.t

    def dormir(self, s):
        self.camara += self.giro * s * (("e" in self.teclas) - ("q" in self.teclas))
        vx = vy = 0.0
        for tecla, ang in (("w", 0.0), ("s", math.pi), ("d", math.pi / 2), ("a", -math.pi / 2)):
            if tecla in self.teclas:
                vx, vy = vx + math.cos(self.camara + ang) * self.vel, vy + math.sin(self.camara + ang) * self.vel
        if self.presa:
            dx, dy = self.presa[0] - self.pos[0], self.presa[1] - self.pos[1]
            d = math.hypot(dx, dy)
            if d > 1:
                k = self.vel * (self.pelea if self.teclas & set("wasd") else 1.0) / d
                vx, vy = vx + dx * k, vy + dy * k
        n = [self.pos[0] + vx * s, self.pos[1] + vy * s]
        if not (self.pared and self.pared(*n)):
            self.pos = n
        self.t += s
        self.historia.append((self.t, tuple(self.pos)))

    def leer(self):
        """La posición en enteros, como el cartel del minimapa, y `demora` segundos vieja."""
        p = next(p for t, p in reversed(self.historia) if t <= self.t - self.demora + 1e-9) if self.t > self.demora else self.historia[0][1]
        return round(p[0]), round(p[1])

    def cuidador(self, **k):
        return ac.Cuidador(AREA, leer=self.leer, apretar=self.apretar, soltar=self.soltar, dormir=self.dormir, reloj=self.reloj,
                           puede=lambda: self.foco, **k)


# -- el rectángulo ----------------------------------------------------------------

def test_el_area_sale_de_dos_esquinas_en_cualquier_orden():
    for e in (ESQUINAS, ESQUINAS[::-1], [[163, 697], [210, 649]]):
        assert ac.de_config({"activo": True, "esquinas": e}) == AREA


@pytest.mark.parametrize("cfg", [None, {}, {"esquinas": ESQUINAS}, {"activo": False, "esquinas": ESQUINAS}, {"activo": True},
                                 {"activo": True, "esquinas": [[1, 2]]}, {"activo": True, "esquinas": [[1, 2], ["a", 3]]},
                                 {"activo": True, "esquinas": [[163, 649], [165, 697]]}])
def test_apagada_o_mal_escrita_no_hay_area(cfg):
    assert ac.de_config(cfg) is None


def test_el_borde_cuenta_como_adentro():
    assert AREA.distancia((163, 649)) == AREA.distancia((210, 697)) == 0
    assert AREA.distancia((160, 670)) == 3
    assert AREA.medio == (186.5, 673)


# -- volver -----------------------------------------------------------------------

def test_adentro_no_toca_ninguna_tecla():
    j = Juego((180, 670))
    assert j.cuidador().revisar() == ac.ADENTRO and not j.usadas


@pytest.mark.parametrize("pos", [(155, 670), (218, 670), (185, 641), (185, 705), (156, 642), (216, 704)])
@pytest.mark.parametrize("camara", [0, 100, 190, 285])
def test_vuelve_desde_cualquier_lado_mirando_para_cualquier_lado(pos, camara):
    j = Juego(pos, camara)
    assert j.cuidador().revisar() == ac.VOLVIO
    assert AREA.al_medio(j.pos) <= 8 and not j.teclas and j.t < 20


@pytest.mark.parametrize("pos,presa", [((155, 670), (140, 670)), ((218, 690), (235, 700)), ((185, 641), (185, 625)), ((170, 705), (165, 720))])
@pytest.mark.parametrize("demora", [0.0, 0.4])
def test_vuelve_aunque_la_autocaza_tire_para_afuera(pos, presa, demora):
    for camara in range(0, 360, 45):
        for giro in (70, 90, 110):
            j = Juego(pos, camara, presa=presa, giro=giro, demora=demora)
            assert j.cuidador().revisar() == ac.VOLVIO, (camara, giro)
            assert AREA.al_medio(j.pos) <= 10 and not j.teclas and j.t < 40


def test_la_segunda_vez_ya_sabe_hacia_donde_mira_y_no_prueba_a_ciegas():
    j = Juego((155, 670), 200)
    c = j.cuidador()
    assert c.revisar() == ac.VOLVIO
    j.pos, t = [218.0, 670.0], j.t
    j.historia.append((j.t, tuple(j.pos)))
    lejos = []
    dormir = j.dormir
    c._dormir = lambda s: (dormir(s), lejos.append(j.pos[0]))
    assert c.revisar() == ac.VOLVIO and j.t - t < 10
    assert max(lejos) < 220


def test_si_giraron_la_camara_a_mano_se_da_cuenta():
    j = Juego((155, 670), 0)
    c = j.cuidador()
    assert c.revisar() == ac.VOLVIO
    j.t += 120
    j.camara += math.radians(150)
    j.pos = [155.0, 670.0]
    j.historia.append((j.t, tuple(j.pos)))
    t = j.t
    assert c.revisar() == ac.VOLVIO and j.t - t < 20


def test_una_pared_se_rodea_con_un_paso_al_costado():
    j = Juego((150, 670), 0, pared=lambda x, y: 156 <= x <= 158 and 667 <= y <= 673)
    assert j.cuidador().revisar() == ac.VOLVIO
    assert j.usadas & {"a", "d"} and not j.teclas


def test_si_algo_tapa_el_medio_se_queda_adentro_lo_mas_cerca_que_pudo():
    j = Juego((155, 670), 0, pared=lambda x, y: math.hypot(x - 186.5, y - 673) < 12)
    assert j.cuidador().revisar() == ac.VOLVIO
    assert AREA.distancia(j.pos) == 0 and AREA.al_medio(j.pos) < 22 and not j.teclas and j.t <= 42


def test_el_giro_se_mide_con_la_imagen():
    """La cámara gira a 45°/s y se la supone a 90: con la imagen sabe enseguida cuánto giró."""
    j = Juego((155, 670), 120, giro=45)
    vistos = []

    def giro(a, b):
        vistos.append(ac._envolver(b - a))
        return vistos[-1]
    c = j.cuidador(foto=lambda: j.camara, giro_entre=giro, cambio_entre=lambda a, b: 30.0)
    c.rumbo, c._t_rumbo = j.camara, j.t
    assert c.revisar() == ac.VOLVIO and vistos
    assert abs(math.degrees(c.giro)) < 80


def test_una_medida_de_imagen_disparatada_no_se_usa():
    j = Juego((155, 670), 120)
    c = j.cuidador(foto=lambda: 0, giro_entre=lambda a, b: math.pi, cambio_entre=lambda a, b: 30.0)
    c.rumbo, c._t_rumbo = j.camara, j.t
    assert c.revisar() == ac.VOLVIO and AREA.al_medio(j.pos) <= 8


def test_con_la_imagen_quieta_esquiva_la_pared_sin_probar_dos_veces():
    tardo = {}
    for cambio in (None, 1.0):
        j = Juego((150, 670), 0, pared=lambda x, y: x > 152 and "a" not in j.usadas)
        c = j.cuidador(foto=lambda: 0, giro_entre=lambda a, b: None, cambio_entre=lambda a, b, v=cambio: v)
        c.rumbo, c._t_rumbo = j.camara, j.t
        apretar, visto = j.apretar, []
        c._apretar = lambda t: (apretar(t), visto.append(j.t) if t == "a" else None)
        assert c.revisar() == ac.VOLVIO
        tardo[cambio] = visto[0]
    assert tardo[1.0] < tardo[None]


def test_las_medidas_de_imagen_con_cuadros_de_verdad():
    import numpy as np
    azar = np.random.default_rng(1)
    f = azar.integers(0, 255, (600, 800, 3), np.uint8)
    assert ac.cambio_entre(f, f) == 0.0 and ac.cambio_entre(f, 255 - f) > 1 and ac.cambio_entre(None, f) is None
    assert ac.giro_entre(None, f) is None


def test_encerrado_se_rinde_y_suelta_todo():
    j = Juego((150, 670), 0, pared=lambda x, y: True)
    assert j.cuidador(tope=15).revisar() == ac.NO_PUDO
    assert not j.teclas and j.t < 20


def test_sin_foco_suelta_las_teclas_en_el_momento():
    j = Juego((150, 670), 0)
    c, dormir = j.cuidador(), j.dormir

    def dormir_y_salir(s):
        dormir(s)
        if j.t > 1.0:
            j.foco = False
    c._dormir = dormir_y_salir
    assert c.revisar() == ac.CORTADO and not j.teclas and j.t < 1.3


def test_un_digito_mal_leido_no_lo_mueve():
    j = Juego((164, 670))
    lecturas = [(104, 670), (164, 670)]
    c = j.cuidador()
    c._leer = lambda: lecturas.pop(0)
    assert c.revisar() == ac.ADENTRO and not j.usadas
    lecturas[:] = [(104, 670), (154, 670)]
    assert c.revisar() == ac.DUDOSA and not j.usadas


def test_en_otro_mapa_no_camina():
    j = Juego((160, 870))                                          # el Templo Hwang
    assert j.cuidador().revisar() == ac.LEJOS and not j.usadas


def test_sin_lectura_no_camina():
    c = Juego((150, 670)).cuidador()
    c._leer = lambda: None
    assert c.revisar() == ac.SIN_LECTURA


# -- el cableado con el bot --------------------------------------------------------

class Mesa:
    """El bot con el teclado, el mouse y la pantalla de mentira."""

    def __init__(self, monkeypatch, lecturas, cfg=None, resultado=ac.VOLVIO):
        self.mouse, self.movidas, self.avisos, self.vueltas = [10, 10], [], [], []
        mesa = self

        class Vig:
            capture = type("C", (), {"capture": staticmethod(lambda: "cuadro")})
            def usuario_activo(self): return False
            def avisar(self, clave, texto, **k): mesa.avisos.append((clave, texto))
            def reviver(self): return type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x, y))})

        def mover(x, y):
            self.mouse[:] = [x, y]
            self.movidas.append((x, y))

        def volver(cuidador, p):
            self.vueltas.append(p)
            return resultado
        from auto_m2 import mouse
        from core import posicion
        monkeypatch.setattr(mouse, "mover", mover)
        monkeypatch.setattr(mouse, "posicion", lambda: tuple(self.mouse))
        monkeypatch.setattr(posicion, "leer_posicion", lambda f: (lecturas.pop(0) if len(lecturas) > 1 else lecturas[0])
                            if tuple(self.mouse) == (731, 68) else None)
        monkeypatch.setattr(ac.Cuidador, "volver", volver)
        monkeypatch.setattr(auto, "GAME_WINDOW", "")
        monkeypatch.setattr(auto, "load_config", lambda: {"area_caza": cfg or {"activo": True, "esquinas": ESQUINAS}})
        monkeypatch.setattr(auto, "key_down", lambda k: None)
        monkeypatch.setattr(auto, "key_up", lambda k: None)
        monkeypatch.setattr(auto.Bot, "AREA_CADA", 0.02)
        monkeypatch.setattr(auto.Bot, "AREA_MOUSE_QUIETO", 0.3)
        self.bot = auto.Bot(send_keys=True, vigia=Vig())
        self.run = auto.Run(auto.MODES["exp"], "exp")
        self.bot._run = self.run

    def correr(self, segundos=1.0, arrancado=True):
        if arrancado:
            self.run.arrancado.set()
        h = threading.Thread(target=self.bot._area_loop, args=(self.run,), daemon=True)
        h.start()
        time.sleep(segundos)
        self.run.stop.set()
        h.join(2)
        assert not h.is_alive()


def test_pone_el_mouse_en_el_minimapa_y_trae_al_que_salio(monkeypatch):
    m = Mesa(monkeypatch, [(180, 670), (155, 670), (155, 670), (180, 670)])
    m.correr()
    assert m.movidas == [(731, 68)] and m.vueltas == [(155, 670)]
    assert m.run.contadores() == [("1", "vueltas")]


def test_espera_a_que_la_autocaza_haya_arrancado(monkeypatch):
    m = Mesa(monkeypatch, [(155, 670)])
    m.correr(0.4, arrancado=False)
    assert not m.movidas and not m.vueltas


def test_no_le_saca_el_mouse_a_quien_lo_esta_usando(monkeypatch):
    m = Mesa(monkeypatch, [(180, 670)])
    fin = threading.Event()

    def mano():
        while not fin.wait(0.03):
            m.mouse[:] = [random.randint(100, 400), random.randint(100, 400)]
    m.run.arrancado.set()
    h = threading.Thread(target=m.bot._area_loop, args=(m.run,), daemon=True)
    h.start()
    time.sleep(0.8)                                                # el primer viaje al minimapa es al arrancar
    threading.Thread(target=mano, daemon=True).start()
    time.sleep(0.1)
    antes = len(m.movidas)
    time.sleep(0.8)
    assert len(m.movidas) == antes
    fin.set()
    time.sleep(1.2)
    assert len(m.movidas) == antes + 1                             # la soltó: vuelve al minimapa
    m.run.stop.set()
    h.join(2)


def test_si_el_mouse_queda_corrido_un_par_de_pixeles_lo_acomoda(monkeypatch):
    """31/12, 23:19: quedó a 2 px, se daba por bueno y no leyó nada en 6 min: se fue lejos del área y ahí lo mataron."""
    m = Mesa(monkeypatch, [(180, 670)])
    m.run.arrancado.set()
    h = threading.Thread(target=m.bot._area_loop, args=(m.run,), daemon=True)
    h.start()
    time.sleep(0.3)
    m.mouse[:] = [730, 69]
    time.sleep(0.9)
    m.run.stop.set()
    h.join(2)
    assert m.movidas == [(731, 68)] * 2 and m.mouse == [731, 68]


def test_si_no_puede_leer_la_posicion_saca_el_mouse_lo_vuelve_a_poner_y_avisa(monkeypatch):
    monkeypatch.setattr(auto.Bot, "AREA_SIN_LEER", 3)
    m = Mesa(monkeypatch, [None])
    m.correr(2.5)
    assert m.movidas[:4] == [(731, 68), (671, 128), (731, 68), (671, 128)]
    assert [c for c, _ in m.avisos][:1] == ["area_sin_leer"] and not m.vueltas


def test_en_otro_mapa_avisa_una_sola_vez(monkeypatch):
    m = Mesa(monkeypatch, [(160, 870)])
    m.correr(1.5)
    assert not m.vueltas and [c for c, _ in m.avisos] == ["area_lejos"]


def test_si_no_puede_volver_avisa_al_tercer_intento(monkeypatch):
    monkeypatch.setattr(auto.Bot, "AREA_DESCANSO", 0.01)
    m = Mesa(monkeypatch, [(155, 670)], resultado=ac.NO_PUDO)
    m.correr(2.5)
    assert len(m.vueltas) >= 3 and [c for c, _ in m.avisos][:1] == ["area_trabado"]


def test_sin_area_configurada_no_toca_el_mouse(monkeypatch):
    m = Mesa(monkeypatch, [(155, 670)], cfg={"activo": False, "esquinas": ESQUINAS})
    m.correr(0.3)
    assert not m.movidas and not m.avisos


# -- el inventario y el equipamiento abiertos (Mateo, 31/12) --------------------------

def con_ventanas(monkeypatch, abiertas, quieto=0.6, cierra=True):
    """La Mesa con ventanas del juego: un clic en la cruz de equipamiento la cierra (si `cierra`)."""
    import numpy as np
    from core import ventanas
    m = Mesa(monkeypatch, [(180, 670)])
    m.abiertas, m.clics = set(abiertas), []

    def foto():
        f = np.zeros((600, 800, 3), np.uint8)
        for n, (x, y) in {"equipamiento": (640, 8), "inventario": (645, 196)}.items():
            if n in m.abiertas:
                t = ventanas._plantilla(n)
                f[y:y + t.shape[0], x:x + t.shape[1]] = t
        return f

    def clic(x, y):
        m.mouse[:] = [x, y]
        m.clics.append((x, y))
        if cierra and abs(x - 782) <= 4 and abs(y - 17) <= 4:
            m.abiertas.discard("equipamiento")
        return True
    m.bot.vigia.capture = type("C", (), {"capture": staticmethod(foto)})
    monkeypatch.setattr(m.bot, "_clic_menu", clic)
    monkeypatch.setattr(auto.Bot, "VENTANA_QUIETO", quieto)
    return m


def test_si_el_equipamiento_ya_estaba_abierto_lo_cierra_y_recien_ahi_va_al_minimapa(monkeypatch):
    m = con_ventanas(monkeypatch, ["equipamiento", "inventario"])
    m.correr(1.2)
    assert m.clics == [(782, 17)] and m.abiertas == {"inventario"} and m.movidas == [(731, 68)]


def test_no_toca_el_mouse_mientras_usas_el_inventario(monkeypatch):
    m = con_ventanas(monkeypatch, [])
    m.run.arrancado.set()
    h = threading.Thread(target=m.bot._area_loop, args=(m.run,), daemon=True)
    h.start()
    time.sleep(0.4)
    assert m.movidas == [(731, 68)]
    m.abiertas |= {"equipamiento", "inventario"}                     # la abrís con el mouse todavía en el minimapa
    time.sleep(0.3)
    for _ in range(12):                                              # y movés cosas, con pausas
        m.mouse[:] = [random.randint(650, 780), random.randint(230, 500)]
        time.sleep(0.12)
    assert not m.clics and len(m.movidas) == 1
    time.sleep(1.6)                                                  # la dejaste: cierra la de arriba y vuelve al minimapa
    assert m.clics == [(782, 17)] and m.movidas[1:] == [(731, 68)] and m.abiertas == {"inventario"}
    m.run.stop.set()
    h.join(2)


def test_si_no_la_puede_cerrar_no_apoya_el_mouse_encima_y_avisa_una_vez(monkeypatch):
    m = con_ventanas(monkeypatch, ["equipamiento"], cierra=False)
    monkeypatch.setattr(auto.Bot, "VENTANA_CLICS", 2)
    m.run.stop.wait = lambda s, _w=m.run.stop.wait: _w(min(s, 0.02))
    m.correr(1.0)
    assert len(m.clics) == 2 and not m.movidas and [c for c, _ in m.avisos] == ["minimapa_tapado"]


def test_al_revivir_tambien_despeja_el_minimapa(monkeypatch):
    m = con_ventanas(monkeypatch, ["equipamiento"])
    assert m.bot.donde_estoy(lambda s: None) == (180, 670) and m.clics == [(782, 17)]


def test_una_ventana_corrida_a_otro_lado_no_tapa_el_minimapa():
    import numpy as np
    from core import ventanas
    f, t = np.zeros((600, 800, 3), np.uint8), ventanas._plantilla("equipamiento")
    f[300:300 + t.shape[0], 600:600 + t.shape[1]] = t
    assert ventanas.abierta(f, "equipamiento") and ventanas.tapa_el_minimapa(f) is None
