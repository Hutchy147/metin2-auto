import pytest

from auto_m2 import automatizador as auto
from auto_m2 import guardia as g


class Mundo:
    """Un juego simulado: foco, teclas apretadas, modo activo y reloj a mano."""

    def __init__(self):
        self.foco = True
        self.apretadas = set()
        self.activo = None
        self.t = 100.0
        self.paradas = []

    def soltar(self):
        self.apretadas.clear()

    def parar(self, causa):
        self.paradas.append(causa)
        self.activo = None

    def guardia(self, **kw):
        return g.Guardia(activo=lambda: self.activo, es_radar=lambda i: i == "minar", foco=lambda: self.foco,
                         apretadas=lambda: set(self.apretadas), soltar=self.soltar, parar=self.parar,
                         reloj=lambda: self.t, **kw)

    def pasar(self, guardia, segundos, paso=0.5):
        causa = None
        for _ in range(int(segundos / paso)):
            self.t += paso
            causa = guardia.revisar() or causa
        return causa


@pytest.fixture(autouse=True)
def sin_archivo(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "PARADAS_LOG", str(tmp_path / "paradas.log"))


def test_sin_foco_en_radar_suelta_las_teclas_y_frena():
    m = Mundo()
    gd = m.guardia(gracia=0)
    m.activo = "minar"
    gd.revisar()
    m.apretadas = {"w", "d"}
    m.foco = False
    causa = m.pasar(gd, 1.5)
    assert causa == "el juego perdió el foco"
    assert m.apretadas == set()
    assert m.paradas == ["el juego perdió el foco"]
    assert m.activo is None


def test_un_parpadeo_de_foco_no_corta():
    m = Mundo()
    gd = m.guardia(gracia=0)
    m.activo = "minar"
    gd.revisar()
    m.foco = False
    m.t += 0.5
    assert gd.revisar() is None      # una sola lectura sin foco no alcanza
    m.foco = True
    assert m.pasar(gd, 3) is None
    assert m.paradas == []


def test_gracia_al_prender_desde_el_hud():
    m = Mundo()
    gd = m.guardia(gracia=10)
    m.foco = False                    # recién clic en el HUD: el foco no está en el juego
    m.activo = "minar"
    assert m.pasar(gd, 8) is None
    assert m.activo == "minar"
    assert m.pasar(gd, 4) == "el juego perdió el foco"


def test_el_modo_autocaza_no_se_corta_por_foco():
    m = Mundo()
    gd = m.guardia(gracia=0)
    m.activo = "exp"
    gd.revisar()
    m.foco = False
    assert m.pasar(gd, 5) is None
    assert m.paradas == []


def test_teclas_huerfanas_sin_modo_se_sueltan():
    m = Mundo()
    gd = m.guardia()
    m.apretadas = {"w"}
    m.t += 0.5
    assert gd.revisar() is None       # la primera lectura puede ser un toque en curso
    m.t += 0.5
    assert "huérfanas" in gd.revisar()
    assert m.apretadas == set()


def test_teclas_con_un_modo_andando_no_son_huerfanas():
    m = Mundo()
    gd = m.guardia(gracia=0)
    m.activo = "minar"
    m.apretadas = {"w"}
    assert m.pasar(gd, 10) is None
    assert m.apretadas == {"w"}


def test_registrar_parada_escribe_modo_y_causa(tmp_path):
    ruta = tmp_path / "p.log"
    g.registrar_parada("prueba", "Minar", str(ruta))
    linea = ruta.read_text(encoding="utf-8")
    assert "| Minar | prueba" in linea


def test_registrar_parada_no_levanta_si_no_puede_escribir(tmp_path):
    g.registrar_parada("x", None, str(tmp_path / "no_existe" / "p.log"))


def test_key_down_up_llevan_la_cuenta_y_soltar_todo_las_suelta(monkeypatch):
    llamadas = []
    monkeypatch.setattr(auto, "BACKGROUND", False)
    monkeypatch.setattr(auto.keyboard, "press", lambda k: llamadas.append(("dn", k)))
    monkeypatch.setattr(auto.keyboard, "release", lambda k: llamadas.append(("up", k)))
    auto._APRETADAS.clear()
    auto.key_down("w")
    auto.key_down("d")
    auto.key_up("d")
    assert auto.apretadas() == {"w"}
    auto.soltar_todo()
    assert auto.apretadas() == set()
    assert ("up", "w") in llamadas


def test_parar_anota_suelta_y_frena(monkeypatch, tmp_path):
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    anotadas = []
    monkeypatch.setattr(auto, "registrar_parada", lambda causa, modo=None: anotadas.append((causa, modo)))
    monkeypatch.setattr(auto.keyboard, "release", lambda k: None)
    monkeypatch.setattr(auto.keyboard, "press", lambda k: None)
    bot = auto.Bot(send_keys=False)
    bot._run = auto.Run(auto.MODES["minar"], "minar")
    auto.key_down("w")
    bot.parar("prueba")
    assert anotadas == [("prueba", "Minar")]
    assert bot.active is None
    assert auto.apretadas() == set()
