"""Una sola meta de Banderolas entre todas las PC (core/cuenta_comun.py): los bots, el panel y los cortes de red."""
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from auto_m2 import automatizador as auto
from auto_m2 import movil
from core import cuenta_comun
from core.cuenta_comun import Comun, Enlace
from core.recolector import Cuenta


class Red:
    """El panel y el cable: con `corte` nadie llega."""

    def __init__(self, tmp_path, meta):
        self.ruta, self.meta, self.corte, self.hora = str(tmp_path / "panel" / "comun.json"), meta, False, 1000.0
        self.tmp, self.avisos = tmp_path, []
        self.prender()

    def prender(self):
        self.comun = Comun(self.ruta, self.meta, reloj=lambda: self.hora)

    def pedir(self, url, clave, datos):
        if self.corte:
            raise OSError("sin red")
        return self.comun.reportar(json.loads(json.dumps(datos)))

    def pc(self, nombre, **k):
        return Enlace(Cuenta(str(self.tmp / nombre / "b.json")), "http://panel", "x", nombre, pedir=self.pedir,
                      al_llegar=lambda: self.avisos.append(nombre), **k)


def test_suma_las_tres_y_todas_se_enteran_de_la_meta(tmp_path):
    red = Red(tmp_path, 10)
    grande, chica, servidor = (red.pc(n) for n in ("grande", "chica", "servidor"))
    for p, n in ((grande, 5), (chica, 3), (servidor, 1)):
        p.cuenta.sumar(n)
        p.sincronizar()
    grande.sincronizar()
    chica.sincronizar()
    assert [p.total() for p in (grande, chica, servidor)] == [9, 9, 9] and not chica.llego()
    chica.cuenta.sumar(1)                                          # la propia cuenta enseguida, sin esperar al panel
    assert chica.llego() and not grande.llego()
    chica.sincronizar()
    grande.sincronizar()
    assert grande.llego()
    e = red.comun.estado()
    assert (e["total"], e["meta"], e["hoy"]) == (10, 10, 10) and [(p["nombre"], p["total"]) for p in e["pcs"]] == [
        ("grande", 5), ("chica", 4), ("servidor", 1)]


def test_avisar_dos_veces_lo_mismo_no_cuenta_doble(tmp_path):
    red = Red(tmp_path, 10)
    p = red.pc("chica")
    p.cuenta.sumar(4)
    assert p.sincronizar() and p.sincronizar() and p.total() == 4


def test_sin_red_sigue_contando_y_despues_se_pone_al_dia(tmp_path):
    red = Red(tmp_path, 10)
    grande, chica = red.pc("grande"), red.pc("chica")
    grande.cuenta.sumar(6)
    grande.sincronizar()
    chica.sincronizar()
    red.corte = True
    chica.cuenta.sumar(2)
    assert not chica.sincronizar() and chica.total() == 8 and not chica.llego()
    chica = red.pc("chica")                                        # se reinició el bot con el panel apagado: se acuerda de la meta y de las otras
    assert (chica.total(), chica.meta) == (8, 10)
    chica.cuenta.sumar(2)
    assert chica.llego()
    red.prender()                                                  # el panel también se reinició
    red.corte = False
    assert chica.sincronizar() and red.comun.estado()["total"] == 10 and len(red.comun.estado()["pcs"]) == 2


def test_la_cuenta_de_antes_sin_id_no_se_pierde_ni_se_duplica(tmp_path):
    (tmp_path / "grande").mkdir()
    (tmp_path / "grande" / "b.json").write_text(json.dumps({"total": 521, "hoy": 0, "fecha": "2027-01-01"}), encoding="utf-8")
    red = Red(tmp_path, 11550)
    assert red.pc("grande").sincronizar() and red.pc("grande").sincronizar()
    assert red.comun.estado()["total"] == 521


def test_avisa_una_vez_cuando_cruza_la_meta_y_no_si_ya_estaba(tmp_path):
    red = Red(tmp_path, 3)
    p, vueltas = red.pc("chica"), []

    def esperar(_s):
        vueltas.append(1)
        p.cuenta.sumar(1)
        return len(vueltas) > 5
    p.correr(esperar)
    assert red.avisos == ["chica"]
    p = red.pc("chica")
    p.correr(lambda _s: True)
    assert red.avisos == ["chica"]


def test_sin_panel_vale_la_meta_de_esta_pc(tmp_path):
    p = Enlace(Cuenta(str(tmp_path / "b.json")), meta_propia=2)
    p.cuenta.sumar(2)
    assert not p.sincronizar() and p.llego() and p.total() == 2


def test_las_de_hoy_empiezan_de_cero_y_dice_cual_esta_sin_conexion(tmp_path):
    dia, hora = ["2027-01-01"], [1000.0]
    c = Comun(str(tmp_path / "c.json"), 10, reloj=lambda: hora[0], dia=lambda: dia[0])
    c.reportar({"id": "abcd1", "nombre": "chica", "total": 5, "hoy": 5})
    assert c.estado()["hoy"] == 5 and c.estado()["pcs"][0]["conectada"]
    dia[0], hora[0] = "2027-01-02", 2000.0
    assert (c.estado()["hoy"], c.estado()["total"]) == (0, 5) and not c.estado()["pcs"][0]["conectada"]


@pytest.mark.parametrize("malo", [{}, {"id": "abcd", "total": -1}, {"id": "../../x", "total": 1}, {"id": "abcd", "total": "x"},
                                  {"id": "abcd", "total": 1, "hoy": 2}, {"id": "abcd", "total": 10 ** 9}])
def test_el_panel_no_acepta_cualquier_cosa(tmp_path, malo):
    c = Comun(str(tmp_path / "c.json"), 10)
    with pytest.raises(ValueError):
        c.reportar(malo)
    assert c.estado()["pcs"] == []


@pytest.fixture
def panel(monkeypatch, tmp_path):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    comun = Comun(str(tmp_path / "comun.json"), 7)
    monkeypatch.setattr(movil, "banderolas_comun", lambda: comun)
    monkeypatch.setattr(movil, "ordenar", lambda *a, **k: pytest.fail("no tenía que llegar al bot"))
    srv, _ = movil.servir(0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{srv.server_address[1]}", comun
    srv.shutdown()


def test_el_bot_de_otra_pc_habla_con_el_panel_de_verdad(panel, monkeypatch):
    donde, comun = panel
    cfg = {"banderolas": {"panel": donde, "codigo": cuenta_comun.codigo("codigo-de-prueba-123456"), "nombre": "compu chica"}}
    monkeypatch.setattr(auto, "load_config", lambda: cfg)
    e = auto.Bot().cuenta_banderolas()
    e.cuenta.sumar(3)
    assert e.sincronizar() and (e.total(), e.meta) == (3, 7) and comun.estado()["pcs"][0]["nombre"] == "compu chica"


def test_la_pc_del_panel_no_necesita_codigo(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    monkeypatch.setattr(auto, "load_config", lambda: {"banderolas": {"meta_comun": 11550}})
    e = auto.Bot().cuenta_banderolas()
    assert e.url == "http://127.0.0.1:8766/api/banderolas" and e.clave == cuenta_comun.codigo("codigo-de-prueba-123456")


def test_el_codigo_de_la_cuenta_no_sirve_para_nada_mas(panel):
    donde, _ = panel
    clave = cuenta_comun.codigo("codigo-de-prueba-123456")
    for ruta, datos in (("/api/frenar", b"{}"), ("/api/prender", b"{}"), ("/api/apagar_pc", b"{}"), ("/api/estado", None), ("/api/pantalla", None)):
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(f"http://{donde}{ruta}", data=datos, headers={"X-Token": clave}))
        assert e.value.code == 401, ruta
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(urllib.request.Request(f"http://{donde}/api/banderolas", data=b"{}", headers={"X-Token": "otro"}))
    assert e.value.code == 401


def test_el_panel_lee_la_meta_de_config(monkeypatch, tmp_path):
    monkeypatch.setattr(movil, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(movil, "CONTROL", str(tmp_path / "control"))
    monkeypatch.setattr(movil, "_comun", None)
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    assert movil.banderolas_comun() is None
    (tmp_path / "config.json").write_text('{"banderolas": {"meta_comun": 11550}}', encoding="utf-8")
    assert movil.banderolas_comun().meta == 11550
