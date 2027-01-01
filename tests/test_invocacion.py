"""F2: los muñecos de nieve, rodeado de enemigos (Mateo, 28/12)."""
import threading
import time

import cv2
import numpy as np

from auto_m2 import automatizador as auto
from core import enemigos, lagrima, pesca


def cartel(f, x, y, nombre=enemigos.NOMBRE, nivel=enemigos.NIVEL):
    cv2.putText(f, "Lv 68", (x, y), cv2.FONT_HERSHEY_PLAIN, 0.7, nivel, 1, cv2.LINE_8)
    cv2.putText(f, "Soldado Veneno", (x + 36, y), cv2.FONT_HERSHEY_PLAIN, 0.7, nombre, 1, cv2.LINE_8)


def poner_numero(f, tecla, cantidad):
    """La cantidad en la casilla, con la letra del juego."""
    x = pesca.ACCESO_X[tecla] + 22
    for k, d in enumerate(reversed(str(cantidad))):
        f[589:594, x - 5 * k:x - 5 * k + 3][lagrima._PATRON[d]] = 255


def cuadro(cerca=0, lejos=0, cantidad="12"):
    f = np.full((600, 800, 3), 40, np.uint8)
    cartel(f, 320, 275, nombre=(230, 160, 50))                     # el propio: nivel verde y nombre celeste
    for i in range(cerca):
        cartel(f, 300 + 20 * (i % 3), 200 + 25 * i if i < 3 else 215 + 25 * i)
    for i in range(lejos):
        cartel(f, 30, 200 + 30 * i)
    f[568:577, 491:504] = 255                                       # el rótulo de la casilla F2
    if cantidad:
        f[575:588, 499:514] = enemigos._dibujo_invocador()
        poner_numero(f, "f2", cantidad)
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



def con_banderolas(*donde):
    from core import baules
    f = np.zeros((600, 800, 3), np.uint8)
    h, w = baules._BANDEROLA.shape
    for x, y in donde:
        f[y - h // 2:y - h // 2 + h, x - w // 2:x - w // 2 + w] = baules._BANDEROLA[..., None]
    return f


def test_lee_la_banderola_del_piso_y_no_la_que_tapa_una_ventana():
    from pathlib import Path
    from core import baules
    f = np.zeros((600, 800, 3), np.uint8)
    f[225:305, 260:400] = cv2.imread(str(Path(__file__).parent / "fixtures" / "banderola_piso.png"))
    assert baules.banderolas(f) == [(317, 259)] and baules.en_el_piso(f) == []
    assert baules.banderolas(con_banderolas((200, 300), (700, 300), (420, 310))) == [(420, 310), (200, 300)]
    assert baules.banderolas(con_baules((450, 310))) == []


def _banderolas(monkeypatch, tmp_path, piso, **k):
    e, h, clics = _baules(monkeypatch, tmp_path, [], **k)
    e.foto = lambda: con_banderolas(*piso)
    return e, h, clics


def test_va_a_buscar_la_banderola_que_la_z_no_levanto(monkeypatch, tmp_path):
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.5)
    e, h, clics = _banderolas(monkeypatch, tmp_path, [(200, 300), (420, 310)], responde=False)
    time.sleep(0.3)
    assert not clics                                               # primero le da tiempo a la Z
    assert hasta(lambda: clics)
    e.cerrar(h)
    assert clics[0] == (420, 310)


def duenio(f, x, y):
    f[y - 18:y - 12, x - 15:x + 15] = (0, 255, 255)
    return f


def test_ve_si_la_banderola_tiene_duenio():
    from pathlib import Path
    from core import baules
    f = np.zeros((600, 800, 3), np.uint8)
    f[270:310, 285:345] = cv2.imread(str(Path(__file__).parent / "fixtures" / "banderola_con_duenio.png"))
    (b,), g = baules.banderolas(f), con_banderolas((420, 310))
    assert baules.con_duenio(f, *b) and not baules.con_duenio(g, 420, 310)


def test_va_primero_a_las_que_no_tienen_duenio_y_enseguida(monkeypatch, tmp_path):
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.05)         # BANDEROLA_ESPERA queda en 3 s
    e, h, clics = _banderolas(monkeypatch, tmp_path, [], responde=False)
    e.foto = lambda: duenio(con_banderolas((200, 300), (420, 310)), 420, 310)
    assert hasta(lambda: clics)
    e.cerrar(h)
    assert clics[0] == (200, 300)


def test_si_no_puede_con_una_libre_prueba_con_la_otra(monkeypatch, tmp_path):
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.02)
    e, h, clics = _banderolas(monkeypatch, tmp_path, [(200, 300), (420, 310)], responde=False)
    time.sleep(1.5)
    e.cerrar(h)
    assert clics == [(420, 310)] * 3 + [(200, 300)] * 3


def test_recien_vuelto_al_area_no_sale_a_buscar_banderolas(monkeypatch, tmp_path):
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.02)
    monkeypatch.setattr(auto.Bot, "BANDEROLA_VUELTA", 0.8)
    e, h, clics = _banderolas(monkeypatch, tmp_path, [], responde=False)
    e.run.volvio = time.monotonic()
    e.foto = lambda: con_banderolas((420, 310))
    time.sleep(0.4)
    assert not clics
    assert hasta(lambda: clics)
    e.cerrar(h)


def test_con_una_banderola_que_no_puede_juntar_no_insiste(monkeypatch, tmp_path):
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.05)
    e, h, clics = _banderolas(monkeypatch, tmp_path, [(420, 310)], responde=False)
    time.sleep(1.5)
    e.cerrar(h)
    assert len(clics) == auto.Bot.BANDEROLA_CLICS


def chat_lleno(f):
    from pathlib import Path
    f[495:568, 95:420] = cv2.imread(str(Path(__file__).parent / "fixtures" / "chat_inventario_lleno.png"))
    return f


def test_reconoce_el_mensaje_de_inventario_lleno():
    from core import baules
    assert baules.inventario_lleno(chat_lleno(con_baules())) and not baules.inventario_lleno(con_baules((450, 310), chat=True))
    assert not baules.inventario_lleno(np.zeros((10, 10, 3), np.uint8))


def test_avisa_que_el_inventario_esta_lleno(monkeypatch, tmp_path):
    e, h, _ = _baules(monkeypatch, tmp_path, [])
    claves = []
    e.avisar = lambda clave, *a, **k: claves.append((clave, k.get("cooldown")))
    e.foto = lambda: chat_lleno(con_baules())
    assert hasta(lambda: claves)
    e.cerrar(h)
    assert set(claves) == {("inventario_lleno", 1800)}


def test_solo_reconoce_el_invocador():
    for nombre, es in (("invocador", True), ("violeta", False)):    # capturas del 31/12
        f = np.zeros((600, 800, 3), np.uint8)
        f[562:600, 440:590] = cv2.imread(f"tests/fixtures/acceso_f2_{nombre}.png")
        assert enemigos.es_invocador(f, "f2") is es and not enemigos.es_invocador(f, "f4")


def test_otro_objeto_en_f2_no_se_gasta_y_avisa_una_vez(monkeypatch, tmp_path):
    e = Escena(monkeypatch, tmp_path, cerca=6)
    monkeypatch.setattr(enemigos, "es_invocador", lambda f, t: False)
    h = e.correr()
    assert hasta(lambda: e.avisos)
    time.sleep(0.4)
    e.cerrar(h)
    assert not e.tiradas and len(e.avisos) == 1 and "otro objeto" in e.avisos[0]


def test_la_autocaza_cuenta_las_que_levanta_y_en_la_meta_deja_de_ir(monkeypatch, tmp_path):
    from core import baules
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.02)
    recibido = cv2.imread(f"{baules.TEMPLATES_DIR}/invocacion/recibido_banderola.png")
    e, h, clics = _banderolas(monkeypatch, tmp_path, [], responde=False)
    e.bot.cuenta_banderolas()._meta_propia = 1
    time.sleep(0.2)
    f = con_banderolas((420, 310))
    f[549:562, 107:197] = recibido
    e.foto = lambda: f
    assert hasta(lambda: e.bot.cuenta_banderolas().cuenta.total == 1)
    time.sleep(0.4)
    e.cerrar(h)
    assert e.bot.cuenta_banderolas().cuenta.total == 1 and not clics


def test_con_juntar_banderolas_en_false_no_se_desvia_pero_cuenta_las_de_la_z(monkeypatch, tmp_path):
    from core import baules
    monkeypatch.setattr(auto.Bot, "BANDEROLA_LIBRE", 0.02)
    poner = monkeypatch.setattr

    def con_la_config(donde, *a, **k):                             # la Escena pone su config: se le agrega lo de este test
        if donde is auto and a[0] == "load_config":
            leer = a[1]
            a = ("load_config", lambda *x, **y: {**leer(*x, **y), "juntar_banderolas": False})
        return poner(donde, *a, **k)
    monkeypatch.setattr = con_la_config
    recibido = cv2.imread(f"{baules.TEMPLATES_DIR}/invocacion/recibido_banderola.png")
    e, h, clics = _banderolas(monkeypatch, tmp_path, [(420, 310)], responde=False)
    assert auto.load_config()["juntar_banderolas"] is False
    time.sleep(0.3)
    f = con_banderolas((420, 310))
    f[549:562, 107:197] = recibido
    e.foto = lambda: f
    assert hasta(lambda: e.bot.cuenta_banderolas().cuenta.total == 1)
    e.cerrar(h)
    assert not clics
