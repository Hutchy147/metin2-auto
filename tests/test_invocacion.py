"""F2: los muñecos de nieve, rodeado de enemigos (Mateo, 28/12)."""
import threading
import time

import cv2
import numpy as np

from auto_m2 import automatizador as auto
from core import enemigos


def cartel(f, x, y, nombre=enemigos.NOMBRE, nivel=enemigos.NIVEL):
    cv2.putText(f, "Lv 68", (x, y), cv2.FONT_HERSHEY_PLAIN, 0.7, nivel, 1, cv2.LINE_8)
    cv2.putText(f, "Soldado Veneno", (x + 36, y), cv2.FONT_HERSHEY_PLAIN, 0.7, nombre, 1, cv2.LINE_8)


def cuadro(cerca=0, lejos=0, cantidad="12"):
    f = np.full((600, 800, 3), 40, np.uint8)
    cartel(f, 320, 275, nombre=(230, 160, 50))                     # el propio: nivel verde y nombre celeste
    for i in range(cerca):
        cartel(f, 300 + 20 * (i % 3), 200 + 25 * i if i < 3 else 215 + 25 * i)
    for i in range(lejos):
        cartel(f, 30, 200 + 30 * i)
    f[568:577, 491:504] = 255                                       # el rótulo de la casilla F2
    if cantidad:
        f[578:584, 500:512] = 200                                   # el dibujo del objeto
        cv2.putText(f, cantidad, (499, 595), cv2.FONT_HERSHEY_PLAIN, 0.7, (255, 255, 255), 1, cv2.LINE_8)
    return f


def test_cuenta_los_de_encima_y_no_a_los_lejanos_ni_a_el_mismo():
    assert enemigos.encima(cuadro()) == 0
    assert enemigos.encima(cuadro(cerca=1)) == 1 and enemigos.encima(cuadro(cerca=4)) == 4
    f = cuadro(cerca=2, lejos=3)
    assert enemigos.encima(f) == 2 and len(enemigos.carteles(f)) == 5


def test_los_carteles_apagados_no_cuentan_y_otra_pantalla_da_cero():
    f = cuadro()
    cartel(f, 330, 220, nombre=(5, 12, 120), nivel=(25, 130, 76))
    assert enemigos.encima(f) == 0 and enemigos.encima(np.zeros((300, 400, 3), np.uint8)) == 0


def test_sabe_si_se_gasto_uno():
    n = [enemigos.numero_acceso(cuadro(cantidad=c), "f2") for c in ("12", "12", "11")]
    assert not enemigos.se_gasto(n[0], n[1]) and enemigos.se_gasto(n[1], n[2])
    assert enemigos.numero_acceso(np.zeros((600, 800, 3), np.uint8), "f2") is None


class Escena:
    """La autocaza con la pantalla de mentira: `cerca` enemigos encima y `cantidad` invocaciones; `lista` = ya pasó la espera del objeto."""

    def __init__(self, monkeypatch, tmp_path, cerca, lista=True, cantidad=12, cfg=None):
        self.cerca, self.lista, self.cantidad, self.tiradas, self.avisos = cerca, lista, cantidad, [], []
        self.foto = lambda: cuadro(self.cerca, cantidad=str(self.cantidad) if self.cantidad else "")
        monkeypatch.setattr(auto, "GAME_WINDOW", "")
        monkeypatch.setattr(auto, "load_config", lambda *a, **k: {"invocacion": cfg or {}})
        for k, v in (("INVOCAR_MIRA", 0.01), ("INVOCAR_REINTENTO", 0.05), ("INVOCACION_JSON", str(tmp_path / "inv.json"))):
            monkeypatch.setattr(auto.Bot, k, v)
        self.bot = auto.Bot(send_keys=False, vigia=self)
        self.bot._do = self.tirar
        self.run = auto.Run(auto.MODES["exp"], "exp")
        self.run.arrancado.set()
        espera = self.run.stop.wait
        self.run.stop.wait = lambda s=None: espera(min(s, 0.05))    # los 1,5 s de mirar el número, más cortos

    def usuario_activo(self): return False
    def avisar(self, clave, texto, cooldown=0, grave=False): self.avisos.append(texto)
    def guardar_captura(self, frame, nombre): pass

    def tirar(self, run, accion):
        self.tiradas.append((accion, self.cerca))
        if self.lista:
            self.cantidad -= 1

    def correr(self):
        self.capture = type("Cap", (), {"covered": False, "capture": staticmethod(lambda: self.foto())})()
        h = threading.Thread(target=self.bot._invocar_loop, args=(self.run,), daemon=True)
        h.start()
        return h

    def cerrar(self, h):
        self.run.stop.set(); h.join(3)
        assert not h.is_alive()


def hasta(cond, seg=4.0):
    fin = time.monotonic() + seg
    while time.monotonic() < fin and not cond():
        time.sleep(0.01)
    return cond()


def test_espera_a_estar_rodeado_y_la_tira_una_sola_vez(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cerca=2)
    h = e.correr()
    time.sleep(0.3)
    assert e.tiradas == []                                          # 2 todavía es poco
    e.cerca = 4
    assert hasta(lambda: e.avisos)
    time.sleep(0.3)
    e.cerrar(h)
    assert e.tiradas == [(("tecla", "f2"), 4)] and "4 enemigos" in e.avisos[0]
    assert e.run.junta_rapido_hasta > time.monotonic() + 60         # y junta más rápido


def test_si_no_se_gasto_prueba_de_nuevo(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cerca=5, lista=False)
    h = e.correr()
    assert hasta(lambda: len(e.tiradas) >= 2) and e.avisos == []
    e.lista = True
    assert hasta(lambda: e.avisos)
    e.cerrar(h)
    assert e.cantidad == 11


def test_revivir_o_reiniciar_no_la_adelanta(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cerca=5)
    e.bot._anotar_invocacion()
    h = e.correr()
    time.sleep(0.4)
    e.cerrar(h)
    assert e.tiradas == []


def test_despues_de_esperar_mucho_acepta_menos_pero_nunca_uno(monkeypatch, tmp_path):
    monkeypatch.setattr(auto.Bot, "INVOCAR_AFLOJA", ((0, 0), (0.05, 1), (0.1, 2)))
    e = Escena(monkeypatch, tmp_path, cerca=1)
    h = e.correr()
    time.sleep(0.5)
    assert e.tiradas == []
    e.cerca = 2
    assert hasta(lambda: e.avisos)
    e.cerrar(h)


def test_si_se_terminaron_avisa_y_no_aprieta(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cerca=5, cantidad=0)
    h = e.correr()
    assert hasta(lambda: e.avisos) and "No queda" in e.avisos[0]
    e.cerrar(h)
    assert e.tiradas == []


def test_se_puede_apagar(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cerca=5, cfg={"activo": False})
    e.capture = None
    e.bot._invocar_loop(e.run)
    assert e.tiradas == []


# -- los baúles que dejan (28/12: de cinco, la Z dejó dos en el piso) -----

def con_baules(*donde, chat=False):
    from core import baules
    f = np.full((600, 800, 3), 30, np.uint8)
    h, w = baules._CARTEL.shape
    for x, y in donde + (((180, 555),) if chat else ()):
        f[y - h // 2:y - h // 2 + h, x - w // 2:x - w // 2 + w][baules._CARTEL > 0] = 255
    return f


def test_encuentra_los_baules_del_piso_y_no_los_del_chat():
    from core import baules
    assert baules.en_el_piso(con_baules(chat=True)) == []
    assert baules.en_el_piso(con_baules((200, 150), (450, 310), chat=True)) == [(450, 310), (200, 150)]      # primero el más cerca


def test_con_el_mouse_encima_el_cartel_es_verde_y_lo_sigue_viendo():
    from core import baules
    f = con_baules((450, 310))
    f[(f == 255).all(axis=2)] = (60, 255, 60)
    assert baules.en_el_piso(f) == [(450, 310)]


def _baules(monkeypatch, tmp_path, piso, responde=True):
    e = Escena(monkeypatch, tmp_path, cerca=0)
    clics = []
    e.foto = lambda: con_baules(*piso)
    e.reviver = lambda: type("R", (), {"a_pantalla": staticmethod(lambda x, y: (x, y))})()
    monkeypatch.setattr("auto_m2.mouse.clic", lambda x, y: (clics.append((x, y)), responde and piso.remove((x, y))))
    monkeypatch.setattr(auto.Bot, "BAULES_CADA", 0.01)
    e.capture = type("Cap", (), {"covered": False, "capture": staticmethod(lambda: e.foto())})()
    h = threading.Thread(target=e.bot._baules_loop, args=(e.run,), daemon=True)
    h.start()
    return e, h, clics


def test_junta_todos_con_un_clic_en_cada_uno(monkeypatch, tmp_path):
    piso = [(200, 150), (450, 310)]
    e, h, clics = _baules(monkeypatch, tmp_path, piso)
    assert hasta(lambda: not piso)
    time.sleep(0.1)
    e.cerrar(h)
    assert clics == [(450, 310), (200, 150)]


def test_si_no_lo_puede_juntar_descansa(monkeypatch, tmp_path):
    e, h, clics = _baules(monkeypatch, tmp_path, [(450, 310)], responde=False)
    e.run.stop.wait = (lambda s=None, w=e.run.stop.wait: w(s) or (s == auto.Bot.BAULES_PAUSA and e.run.stop.set()) or
                               e.run.stop.is_set())
    h.join(4)
    assert len(clics) == auto.Bot.BAULES_CLICS

