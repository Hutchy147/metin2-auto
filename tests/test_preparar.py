"""Antes de la autocaza: todo activo primero (Mateo, 31/12). Y lo único que la corta: quedarse sin rojas o una persona que lo mate sin parar."""
import threading
import time

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from core import efectos, enemigos, pesca
from tests.test_invocacion import hasta, poner_numero


def cuadro(puestos=(), rojas=120, larga=5, mobs=0, persona=None):
    f = np.full((600, 800, 3), 40, np.uint8)
    for n, t in enumerate(puestos):
        f[13:29, 12 + 25 * n:28 + 25 * n] = efectos._ICONOS[t]
    for tecla, n in (("f4", rojas), ("4", larga)):
        x = pesca.ACCESO_X[tecla]
        f[568:594, x:x + 30] = 0
        f[568:577, x + 1:x + 14] = 255
        if n:
            f[578:584, x + 10:x + 22] = 200
            poner_numero(f, tecla, n)
    for k in range(mobs):
        cv2.putText(f, "Lv 68", (330, 230 + 25 * k), cv2.FONT_HERSHEY_PLAIN, 0.8, enemigos.NIVEL, 1, cv2.LINE_8)
        cv2.putText(f, "Arana", (372, 230 + 25 * k), cv2.FONT_HERSHEY_PLAIN, 0.8, enemigos.NOMBRE, 1, cv2.LINE_8)
    if persona:
        cv2.putText(f, "AlguienMalo", persona, cv2.FONT_HERSHEY_PLAIN, 0.8, enemigos.REINOS[0], 2, cv2.LINE_8)
    return f


class Escena:
    """`sale_al`: a la cuántas pulsaciones sale cada habilidad (0: nunca)."""

    def __init__(self, monkeypatch, tmp_path, sale_al=None, puestos=(), vida=1.0, larga=5, tope=5.0):
        self.puestos, self.sale_al, self.vida = list(puestos), {"1": 1, "2": 1, **(sale_al or {})}, vida
        self.larga, self.rojas, self.orden, self.avisos = larga, 120, [], []
        monkeypatch.setattr(auto, "GAME_WINDOW", "")
        monkeypatch.setattr(auto, "load_config", lambda *a, **k: {"pocion_vida": {"tecla": "f4"}})
        monkeypatch.setattr(auto, "registrar_parada", lambda *a: self.orden.append(("parada", a[0])))
        self.json = tmp_path / "p.json"
        for k, v in (("PREPARAR_MIRA", 0.01), ("PREPARAR_PULSO", 0.02), ("PREPARAR_TOPE", tope), ("PREPARAR_CORTO", 0.2), ("ROJAS_MIRA", 0.01),
                     ("POCION_LARGA_JSON", str(self.json))):
            monkeypatch.setattr(auto.Bot, k, v)
        self.capture = type("Cap", (), {"covered": False, "capture": staticmethod(lambda: cuadro(self.puestos, self.rojas, self.larga))})()
        self.bot = auto.Bot(send_keys=False, vigia=self)
        self.bot._do = self.apretar
        self.bot._autocaza = lambda run, k: self.orden.append(("autocaza", k))
        self.bot._detener_autocaza = lambda k: self.orden.append(("detener", k))
        self.run = self.bot._run = auto.Run(auto.MODES["exp"], "exp")

    def usuario_activo(self): return False
    def hp_actual(self): return self.vida
    def avisar(self, clave, texto, cooldown=0, grave=False): self.avisos.append(texto)

    def apretar(self, run, accion):
        self.orden.append(accion)
        t = accion[1]
        if t == "4":
            self.larga -= 1
        if t in self.sale_al and self.teclas.count(t) == self.sale_al[t]:
            self.puestos.append(t)

    @property
    def teclas(self): return [a[1] for a in self.orden if a[0] == "tecla"]

    def arrancar(self):
        self.bot._start_actions(self.run)
        assert self.run.arrancado.is_set()
        return self


def test_primero_todo_activo_y_recien_despues_la_autocaza(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, sale_al={"1": 2, "2": 3}).arrancar()
    assert e.orden[-1] == ("autocaza", "k") and [a[0] for a in e.orden].count("autocaza") == 1
    assert e.teclas[:2] == ["f3", "4"] and e.teclas.count("1") == 2 and e.teclas.count("2") == 3 and sorted(e.puestos) == ["1", "2"]


def test_con_todo_puesto_no_aprieta_las_habilidades(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, puestos=("1", "2"))
    e.bot._anotar_vez(str(e.json))                                    # la del 4 se tomó recién
    assert e.arrancar().teclas == ["f3"] and e.orden[-1][0] == "autocaza"


def test_si_una_no_sale_nunca_arranca_igual_y_la_proxima_no_espera_tanto(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, sale_al={"2": 0}, tope=1.0)
    t = time.monotonic(); e.arrancar(); primera = time.monotonic() - t
    e.run = auto.Run(auto.MODES["exp"], "exp")
    t = time.monotonic(); e.arrancar(); segunda = time.monotonic() - t
    assert 1.0 <= primera < 2.5 and segunda < 0.8 and [a[0] for a in e.orden].count("autocaza") == 2


def test_con_poca_vida_arranca_ya(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, sale_al={"2": 0}, vida=0.3, tope=30.0)
    e.bot._anotar_vez(str(e.json))
    real = time.monotonic
    monkeypatch.setattr(auto.time, "monotonic", lambda: real() * 20)
    t = real(); e.arrancar()
    assert real() - t < 1.5 and e.orden[-1][0] == "autocaza"


@pytest.mark.parametrize("hace_min, toma", [(12, 0), (31, 1)])
def test_la_pocion_del_4_solo_si_paso_la_media_hora(monkeypatch, tmp_path, hace_min, toma):
    """31/12, 10:41: después de morir el juego contestó «El efecto ya está activado»: morir no la quita."""
    import json
    e = Escena(monkeypatch, tmp_path)
    e.json.write_text(json.dumps({"t": time.time() - hace_min * 60}))
    assert e.arrancar().teclas.count("4") == toma


def test_sin_rojas_frena_y_apaga_la_autocaza_del_juego(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path)
    h = threading.Thread(target=e.bot._sin_rojas_loop, args=(e.run,), daemon=True); h.start()
    time.sleep(0.3)
    assert not e.run.stop.is_set()
    e.rojas = 0
    assert hasta(lambda: ("detener", "k") in e.orden)
    h.join(3)
    assert e.run.stop.is_set() and "pociones rojas" in e.orden[0][1] and "pociones rojas" in e.avisos[0]


def test_quien_mato():
    assert enemigos.quien_mato(cuadro(mobs=3)) == "mob"
    assert enemigos.quien_mato(cuadro(mobs=3, persona=(420, 300))) == "persona"
    assert enemigos.quien_mato(cuadro(mobs=3, persona=(20, 470))) == "mob"            # pasaba lejos
    assert enemigos.quien_mato(cuadro()) == "no se sabe"
    assert enemigos.personas(cuadro(persona=(370, 275))) == [] and enemigos.personas(cuadro(persona=(370, 275)), muerto=True)
