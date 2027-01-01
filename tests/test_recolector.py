"""El recolector de Banderolas (core/recolector.py) sobre un piso de mentira, y su cableado con el bot."""
import os
import random
import time
from pathlib import Path

import cv2

import numpy as np
import pytest

from auto_m2 import automatizador as auto
from core import area_caza, baules, recolector
from core.recolector import Recolector


RECIBIDO = cv2.imread(os.path.join(baules.TEMPLATES_DIR, "invocacion", "recibido_banderola.png"))


def cuadro(libres=(), ajenas=(), chat=0):
    f = np.zeros((600, 800, 3), np.uint8)
    h, w = baules._BANDEROLA.shape
    for x, y in [*libres, *ajenas]:
        f[y - h // 2:y - h // 2 + h, x - w // 2:x - w // 2 + w] = baules._BANDEROLA[..., None]
    for x, y in ajenas:
        f[y - 18:y - 12, x - 15:x + 15] = (0, 255, 255)
    for n in range(chat):
        f[549 - 15 * n:562 - 15 * n, 107:197] = RECIBIDO
    return f


class Piso:
    """Un clic en una Banderola la levanta a los `tarda` segundos, salvo las `imposibles`. Las de `despues` aparecen tras N teclas de caminar."""

    def __init__(self, libres=(), ajenas=(), imposibles=(), despues=None, tarda=1.0, pos=(500, 500), tope=120.0, radio=0):
        self.libres, self.ajenas, self.imposibles, self.despues = list(libres), list(ajenas), set(imposibles), despues or {}
        self.t, self.tarda, self.pos, self.tope = 0.0, tarda, pos, tope
        self.clics, self.teclas, self.abajo, self.camino = [], [], set(), None
        self.foco, self.revisiones, self.recibidas, self.siempre, self.avisos = True, 0, 0, False, []
        self.ultimo = None
        piso = self

        class Cuidador:
            def __init__(self, area, **k): piso.area = area

            def revisar(self):
                piso.revisiones += 1
                return piso.estado
        self.estado = area_caza.ADENTRO
        self.r = Recolector(foto=self.foto, clic=self.clic, leer=lambda: self.pos, apretar=self.apretar, soltar=self.abajo.discard,
                            dormir=self.dormir, reloj=lambda: self.t, puede=lambda: self.foco, parar=lambda: self.t >= self.tope,
                            rng=random.Random(1), cambio_entre=lambda a, b: 30.0 if self.camino or self.ultimo == "w" else 0.0, cuidador=Cuidador, radio=radio,
                            avisar=lambda t: self.avisos.append(t))

    def foto(self):
        return cuadro(self.libres, self.ajenas, min(3, self.recibidas))

    def clic(self, p):
        p = (p[0] - recolector.AL_COSTADO[0], p[1] - recolector.AL_COSTADO[1])
        self.clics.append(p)
        self.ultimo = "clic"
        self.camino = None if p in self.imposibles else (p, self.t + self.tarda)
        return True

    def apretar(self, k):
        self.teclas.append(k)
        self.ultimo = k
        self.abajo.add(k)
        self.libres += self.despues.pop(len(self.teclas), [])

    def dormir(self, s):
        self.t += s
        if self.camino and self.t >= self.camino[1]:
            if self.camino[0] in self.libres:
                self.recibidas += 1
                if not self.siempre:
                    self.libres.remove(self.camino[0])
            self.camino = None


def test_junta_todas_de_la_mas_cerca_a_la_mas_lejos_y_no_toca_las_de_otro():
    p = Piso(libres=[(200, 300), (420, 310)], ajenas=[(390, 250)])
    assert p.r.juntar() and p.r.juntadas == 2
    assert p.clics == [(420, 310), (200, 300)] and not p.teclas
    assert p.t < 2 * p.tarda + 1                                   # apenas la recibe va por la otra


def test_lee_el_piso_del_video_de_mateo():
    """1/1/2027, 00:34: el desierto lleno. Las de «Digo52» y «Betu12» son de otro."""
    f = cv2.imread(str(Path(__file__).parent / "fixtures" / "banderolas_desierto.png"))
    vistas = recolector.a_la_vista(f)
    assert vistas[0] == (440, 318) and len(vistas) == 10 and len(baules.banderolas(f)) == 12
    assert not any(baules.con_duenio(f, *b) for b in vistas) and len(baules.recibidas(f)) == 1


def test_cuenta_las_recibidas_por_el_chat():
    uno, dos = baules.recibidas(cuadro(chat=1)), baules.recibidas(cuadro(chat=2))
    assert baules.nuevas([], uno) == 1 and baules.nuevas(uno, dos) == 1 and baules.nuevas(dos, dos) == 0 and baules.nuevas(dos, uno) == 0
    apagado = [(549, 120)]
    assert baules.nuevas(apagado, uno) == 1 and baules.nuevas(uno, apagado) == 0        # se fue el viejo y llegó otro


def test_con_zona_y_el_piso_lleno_igual_mira_cada_tanto_si_se_fue():
    p = Piso(libres=[(420, 310)], tope=150.0, radio=80)
    p.siempre = True
    p.r.correr()
    assert p.revisiones >= 2


def test_si_no_puede_con_una_prueba_con_la_otra_y_sigue():
    p = Piso(libres=[(420, 310), (200, 300)], imposibles=[(420, 310)])
    p.r.juntar()
    assert p.r.juntadas == 1 and p.clics.count((200, 300)) == 1 and p.libres == [(420, 310)]
    assert p.t < 30                                                # no se queda insistiendo


def test_sin_banderolas_mira_alrededor_y_despues_camina():
    p = Piso(tope=150.0)
    assert p.r.correr() == recolector.FRENADO
    assert p.teclas[:2] == ["e"] * 2 and p.teclas[3] == "w" and "w" in p.teclas and p.r.tramos >= 3 and not p.revisiones
    assert not p.abajo and not p.clics                             # no deja ninguna tecla apretada
    assert "z" not in p.teclas


def test_apenas_ve_una_deja_de_girar_y_va():
    p = Piso(despues={2: [(200, 300)]}, tope=10.0)
    p.r.correr()
    assert p.clics[0] == (200, 300) and p.r.juntadas == 1 and p.teclas[:2] == ["e", "e"]


def test_con_radio_la_zona_es_alrededor_de_donde_se_prende():
    p = Piso(tope=150.0, radio=80)
    p.r.correr()
    assert tuple(p.area) == (420, 420, 580, 580) and p.revisiones >= 2


def test_ve_el_monton_de_bolsitas_a_lo_lejos():
    fix = Path(__file__).parent / "fixtures"
    assert 330 <= baules.bolsitas_lejos(cv2.imread(str(fix / "bolsitas_lejos.png"))) <= 420
    assert baules.bolsitas_lejos(cv2.imread(str(fix / "banderolas_desierto.png"))) is None
    assert baules.bolsitas_lejos(cuadro([(420, 310)])) is None


def test_sin_banderolas_va_hacia_el_monton_y_no_da_vueltas(monkeypatch):
    p = Piso()
    monkeypatch.setattr(baules, "bolsitas_lejos", lambda f: 600)
    p.r.buscar()
    assert p.teclas == ["e", "w"]
    monkeypatch.setattr(baules, "bolsitas_lejos", lambda f: 410)
    p.r.buscar()
    assert p.teclas == ["e", "w", "w"]                             # ya está al frente


def test_si_gira_para_el_lado_equivocado_lo_aprende(monkeypatch):
    p, xs = Piso(), [600, 700, 600, 500]
    monkeypatch.setattr(baules, "bolsitas_lejos", lambda f: xs.pop(0))
    p.r.buscar()
    p.r.buscar()
    assert p.teclas == ["e", "w", "q", "w"]


def test_un_monton_al_que_nunca_llega_no_lo_deja_clavado(monkeypatch):
    p = Piso(tope=200.0)
    monkeypatch.setattr(baules, "bolsitas_lejos", lambda f: 400)
    p.r.correr()
    assert p.teclas[:Recolector.LEJOS_MAX] == ["w"] * Recolector.LEJOS_MAX and "e" in p.teclas


def test_avisa_si_pasa_mucho_sin_juntar():
    p = Piso(tope=350.0)
    p.r.correr()
    assert len(p.avisos) == 1 and "5 minutos" in p.avisos[0]


def test_se_frena_si_aparece_en_otro_lado_o_se_llena_el_inventario(monkeypatch):
    p = Piso(radio=80)
    p.estado = area_caza.LEJOS
    assert p.r.correr() == recolector.OTRO_LADO
    p = Piso(libres=[(420, 310)])
    monkeypatch.setattr(baules, "inventario_lleno", lambda f: True)
    assert p.r.correr() == recolector.LLENO and not p.clics


def test_sin_el_juego_adelante_no_toca_nada():
    p = Piso(libres=[(420, 310)], tope=5.0)
    p.foco = False
    assert p.r.correr() == recolector.FRENADO and not p.clics and not p.teclas


def test_contra_una_pared_da_la_vuelta():
    p = Piso()
    p.r.cambio_entre = lambda a, b: 0.0
    p.r.caminar()
    assert p.teclas[0] in "qe" and p.teclas[1] == "w" and p.teclas[2] in "ad" and p.teclas[3] == "e"


# -- el cableado con el bot --------------------------------------------------------

@pytest.fixture
def mesa(monkeypatch, tmp_path):
    from auto_m2 import mouse
    from core import posicion
    m = type("M", (), {})()
    m.mouse, m.clics, m.teclas, m.avisos, m.piso = [10, 10], [], [], [], [(420, 310)]
    dx, dy = recolector.AL_COSTADO

    class Vig:
        capture = type("C", (), {"covered": False, "capture": staticmethod(lambda: cuadro(m.piso, chat=1 - len(m.piso)))})
        def usuario_activo(self): return False
        def hp_actual(self): return 1.0
        def envenenado(self): return False
        def avisar(self, clave, texto, **k): m.avisos.append(clave)
        def reviver(self): return type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x, y))})

    def clic(x, y):
        m.mouse[:] = [x, y]
        m.clics.append((x - dx, y - dy))
        m.piso[:] = [p for p in m.piso if p != (x - dx, y - dy)]
    monkeypatch.setattr(mouse, "mover", lambda x, y: m.mouse.__setitem__(slice(None), [x, y]))
    monkeypatch.setattr(mouse, "posicion", lambda: tuple(m.mouse))
    monkeypatch.setattr(mouse, "clic", clic)
    monkeypatch.setattr(posicion, "leer_posicion", lambda f: (500, 500) if tuple(m.mouse) == (731, 68) else None)
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    m.cfg = {}
    monkeypatch.setattr(auto, "load_config", lambda: m.cfg)
    monkeypatch.setattr(auto.Bot, "BANDEROLAS_JSON", str(tmp_path / "control" / "banderolas.json"))
    monkeypatch.setattr(auto, "key_down", lambda k: m.teclas.append(k))
    monkeypatch.setattr(auto, "key_up", lambda k: None)
    m.bot = auto.Bot(send_keys=True, vigia=Vig())
    yield m
    m.bot.stop()


def hasta(f, s=5.0):
    fin = time.monotonic() + s
    while time.monotonic() < fin and not f():
        time.sleep(0.02)
    return f()


def test_el_modo_junta_y_no_aprieta_z_ni_habilidades(mesa):
    mesa.bot.toggle("banderolas")
    run = mesa.bot._run
    assert hasta(lambda: run.contadores() == [("1", "banderolas"), ("1", "hoy")]) and mesa.clics == [(420, 310)]
    assert hasta(lambda: "e" in mesa.teclas)
    assert set(mesa.teclas) <= set("eqwad") and auto.usa_el_mouse("banderolas")


def test_con_el_inventario_lleno_avisa_y_se_frena(mesa, monkeypatch):
    monkeypatch.setattr(baules, "inventario_lleno", lambda f: True)
    mesa.bot.toggle("banderolas")
    assert hasta(lambda: not mesa.bot.active) and mesa.avisos == ["inventario_lleno"]


def test_al_llegar_a_la_meta_avisa_y_se_frena_y_no_vuelve_a_arrancar(mesa):
    mesa.cfg = {"banderolas": {"meta": 1}}
    mesa.bot.toggle("banderolas")
    assert hasta(lambda: not mesa.bot.active) and mesa.avisos == ["banderolas"] and len(mesa.clics) == 1
    mesa.piso[:] = [(420, 310)]
    mesa.bot.toggle("banderolas")                                  # la cuenta quedó guardada: ya está
    assert hasta(lambda: not mesa.bot.active) and len(mesa.clics) == 1


def test_la_cuenta_sobrevive_al_reinicio_y_la_de_hoy_empieza_de_cero_cada_dia(tmp_path):
    ruta, dia = str(tmp_path / "x" / "b.json"), ["2027-01-01"]
    c = recolector.Cuenta(ruta, lambda: dia[0])
    c.sumar(2)
    c = recolector.Cuenta(ruta, lambda: dia[0])
    c.sumar(1)
    assert (c.total, c.dia) == (3, 3)
    dia[0] = "2027-01-02"
    c.sumar(1)
    assert (c.total, c.dia) == (4, 1)
    dia[0] = "2027-01-03"
    assert recolector.Cuenta(ruta, lambda: dia[0]).dia == 0
    Path(ruta).write_text("roto", encoding="utf-8")
    assert recolector.Cuenta(ruta).total == 0
