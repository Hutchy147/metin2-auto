"""La poción del 4: una al arrancar la autocaza y otra cada 30 min (Mateo, 31/12)."""
import json
import threading
import time

from pathlib import Path

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from core import enemigos, pesca
from tests.test_invocacion import poner_numero

X = pesca.ACCESO_X["4"]


def cuadro(cantidad):
    f = np.full((600, 800, 3), 40, np.uint8)
    f[568:577, X + 1:X + 14] = 255                                  # el rótulo de la casilla
    if cantidad:
        f[578:584, X + 10:X + 22] = 200                             # el dibujo de la poción
        poner_numero(f, "4", cantidad)
    return f


class Escena:
    def __init__(self, monkeypatch, tmp_path, cantidad=6, baja=True, cfg=None):
        self.cantidad, self.baja, self.tomadas, self.avisos, self.foto = cantidad, baja, [], [], None
        self.json = tmp_path / "pocion.json"
        monkeypatch.setattr(auto, "GAME_WINDOW", "")
        monkeypatch.setattr(auto, "load_config", lambda *a, **k: {"pocion_larga": cfg or {}})
        for k, v in (("POCION_LARGA_MIRA", 0.01), ("POCION_LARGA_REINTENTO", 0.02), ("POCION_LARGA_JSON", str(self.json))):
            monkeypatch.setattr(auto.Bot, k, v)
        self.capture = type("Cap", (), {"covered": False, "capture": staticmethod(lambda: self.foto if self.foto is not None else cuadro(self.cantidad))})()
        self.bot = auto.Bot(send_keys=False, vigia=self)
        self.bot._do = self.tomar
        self.run = auto.Run(auto.MODES["exp"], "exp")
        espera = self.run.stop.wait
        self.run.stop.wait = lambda s=None: espera(min(s, 0.02))

    def usuario_activo(self): return False
    def avisar(self, clave, texto, cooldown=0, grave=False): self.avisos.append(texto)

    def tomar(self, run, accion):
        self.tomadas.append(accion)
        self.cantidad -= self.baja

    def correr(self, seg=0.4, arrancado=True):
        if arrancado:
            self.run.arrancado.set()
        h = threading.Thread(target=self.bot._pocion_larga_loop, args=(self.run,), daemon=True)
        h.start(); time.sleep(seg); self.run.stop.set(); h.join(3)
        assert not h.is_alive()
        return self


def test_toma_una_al_arrancar_y_no_otra_hasta_la_media_hora(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path).correr()
    assert e.tomadas == [("tecla", "4")] and e.cantidad == 5 and not e.avisos


def test_espera_a_que_la_autocaza_haya_arrancado(monkeypatch, tmp_path):
    assert Escena(monkeypatch, tmp_path).correr(arrancado=False).tomadas == []


@pytest.mark.parametrize("hace_min, toma", [(10, 0), (29, 0), (31, 1)])
def test_revivir_o_reiniciar_no_gasta_otra_antes_de_tiempo(monkeypatch, tmp_path, hace_min, toma):
    e = Escena(monkeypatch, tmp_path)
    e.json.write_text(json.dumps({"t": time.time() - hace_min * 60}))
    assert len(e.correr().tomadas) == toma


def test_se_repite_cada_tanto(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cfg={"cada_min": 0.1 / 60}).correr(seg=1.0)
    assert 3 <= len(e.tomadas) <= 6


def test_la_ultima_tambien_cuenta_y_despues_avisa(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cantidad=1, cfg={"cada_min": 0.1 / 60}).correr(seg=0.8)
    assert len(e.tomadas) == 1 and len(e.avisos) == 1 and "No quedan" in e.avisos[0]


def test_si_la_repone_despues_de_acabarse_la_vuelve_a_tomar(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cantidad=0)
    h = threading.Timer(0.3, lambda: setattr(e, "cantidad", 5)); h.start()
    e.correr(seg=0.9)
    assert len(e.tomadas) == 1 and e.cantidad == 4 and len(e.avisos) == 1


def test_si_la_cantidad_no_baja_no_sigue_apretando(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, baja=False).correr(seg=0.8)
    assert len(e.tomadas) == auto.Bot.POCION_LARGA_FALLOS and len(e.avisos) == 1 and "no bajó" in e.avisos[0]


def test_un_intento_que_no_se_tomo_no_corre_la_media_hora(monkeypatch, tmp_path):
    """31/12, 10:42: tres intentos con el efecto activo corrían la próxima 12 minutos."""
    monkeypatch.setattr(auto.Bot, "POCION_LARGA_PAUSA", 0.3)
    e = Escena(monkeypatch, tmp_path, baja=False)
    h = threading.Timer(0.35, lambda: setattr(e, "baja", True)); h.start()
    e.correr(seg=1.2)
    assert e.cantidad == 5 and time.time() - json.loads(e.json.read_text())["t"] < 1.2 and len(e.avisos) == 1


def test_a_ciegas_o_apagada_no_toma(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path)
    e.foto = np.zeros((600, 800, 3), np.uint8)                      # la barra no se ve
    assert e.correr().tomadas == []
    assert Escena(monkeypatch, tmp_path, cfg={"activo": False}).correr().tomadas == []


def test_distingue_todas_las_cantidades():
    n = [enemigos.numero_acceso(cuadro(c), t) for t in ("4",) for c in range(1, 201)]
    assert n == list(range(1, 201)) and all(enemigos.se_gasto(b, a) and not enemigos.se_gasto(a, a) for a, b in zip(n, n[1:]))


def test_del_6_al_5_en_el_juego():
    """31/12, 00:07: se tomó y el bot no lo vio: entre el 6 y el 5 cambia un solo píxel."""
    barra = cv2.imread(str(Path(__file__).parent / "fixtures" / "barra_pocion_6_y_5.png"))
    f = np.zeros((600, 800, 3), np.uint8)
    leidos = []
    for z in (barra[:40], barra[40:]):
        f[560:600, 400:600] = z
        leidos.append([enemigos.numero_acceso(f, t) for t in ("4", "f1", "f2", "f3")])
    assert leidos == [[6, 2, 12, 124], [5, 2, 11, 124]] and enemigos.se_gasto(leidos[0][0], leidos[1][0])
