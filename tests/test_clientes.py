"""Las ventanas del juego en el panel del celular: una por cliente abierto, con lo que se ve en cada una."""
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest

from auto_m2 import clientes, movil

F = Path(__file__).parent / "fixtures"
IM = {n: cv2.imread(str(F / c / f"{n}.png")) for c, n in (("tienda", "publicada"), ("tienda", "personajes"), ("canal", "servidores"),
                                                          ("canal", "conectando"), ("canal", "mundo_ch5"))}
IZQ, DER, MINI, OTRA = 30, 10, 20, 99


@pytest.fixture
def pc(monkeypatch):
    """Dos clientes (la tienda a la izquierda, la caza a la derecha), uno minimizado y el Explorador en «metin2-auto»."""
    e = {"rects": {IZQ: {"left": -1919, "top": 36, "width": 800, "height": 600}, DER: {"left": 40, "top": 75, "width": 800, "height": 600},
                   OTRA: {"left": 0, "top": 0, "width": 900, "height": 700}},
         "titulos": [(OTRA, "metin2-auto"), (DER, "METIN2"), (MINI, "METIN2"), (IZQ, "METIN2")], "visible": {}}
    w = clientes.windows
    monkeypatch.setattr(w, "list_windows", lambda: e["titulos"])
    monkeypatch.setattr(w, "client_rect", lambda h: e["rects"].get(h))
    monkeypatch.setattr(w, "visible_fraction", lambda h, r: e["visible"].get(h, 1.0))
    monkeypatch.setattr(w, "find_window", lambda t: DER)
    monkeypatch.setattr(clientes, "_monitor", lambda r: 2 if r["left"] < 0 else 1)
    e["capturar"] = lambda r: IM["publicada"] if r["left"] < 0 else IM["mundo_ch5"]
    return e


def test_una_entrada_por_ventana_con_lo_que_hace_cada_una(pc):
    tienda, caza, mini = clientes.listar("metin2", "Autocaza", capturar=pc["capturar"])
    assert (tienda["id"], tienda["monitor"], tienda["titulo"], tienda["bot"]) == ("30", 2, "Tienda abierta", False)
    assert "Diamante" in tienda["detalle"] and tienda["imagen"]
    assert (caza["id"], caza["monitor"], caza["titulo"], caza["detalle"], caza["bot"]) == ("10", 1, "Autocaza", "CH5", True)
    assert mini["titulo"] == "Minimizada" and not mini["imagen"]


def test_sin_modo_prendido_ninguna_es_del_bot(pc):
    vs = clientes.listar("metin2", None, capturar=pc["capturar"])
    assert not any(v["bot"] for v in vs) and vs[1]["titulo"] == "En el juego"


def test_una_tapada_no_se_captura(pc):
    pc["visible"][DER] = 0.3
    v = clientes.listar("metin2", capturar=lambda r: IM["publicada"] if r["left"] < 0 else pytest.fail("capturó otra ventana"))[1]
    assert v["tapada"] and not v["imagen"] and clientes.foto("metin2", "10", capturar=lambda r: pytest.fail("capturó")) is None


def test_si_una_falla_las_otras_se_ven_igual(pc):
    def capturar(r):
        if r["left"] > 0:
            raise OSError("mss")
        return IM["publicada"]
    vs = clientes.listar("metin2", capturar=capturar)
    assert [v["titulo"] for v in vs] == ["Tienda abierta", "No pude mirarla", "Minimizada"]


@pytest.mark.parametrize("ident", ["99", "20", "12345", "", "x"])
def test_solo_da_fotos_de_ventanas_del_juego(pc, ident):
    assert clientes.foto("metin2", ident, capturar=lambda r: pytest.fail("capturó")) is None


@pytest.mark.parametrize("pantalla, titulo, clase", [
    ("servidores", "Eligiendo canal", "mal"), ("personajes", "Eligiendo personaje", "mal"), ("conectando", "Conectando…", "espera"),
    ("mundo_ch5", "En el juego", "ok"), ("publicada", "Tienda abierta", "ok")])
def test_que_se_ve(pantalla, titulo, clase):
    r = clientes.que_se_ve(IM[pantalla])
    assert (r["titulo"], r["clase"]) == (titulo, clase)


def test_una_pantalla_desconocida_lo_dice():
    for f in (None, np.zeros((600, 800, 3), np.uint8), np.zeros((100, 100, 3), np.uint8)):
        assert clientes.que_se_ve(f)["titulo"] == "No reconozco la pantalla"


def test_el_panel_da_el_estado_y_la_foto_de_cada_una(monkeypatch):
    monkeypatch.setattr(movil, "token", lambda: "codigo-de-prueba-123456")
    monkeypatch.setattr(movil, "ordenar", lambda *a, **k: {"ok": True, "detalle": {"modo": "Autocaza"}})
    monkeypatch.setattr(clientes, "listar", lambda t, modo, hp, **k: [{"id": "10", "titulo": modo}])
    monkeypatch.setattr(clientes, "foto", lambda t, i: IM["mundo_ch5"] if i == "10" else None)
    srv, _ = movil.servir(0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def pedir(ruta, clave="codigo-de-prueba-123456"):
        return urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{ruta}", headers={"X-Token": clave}))

    def codigo(ruta, **k):
        with pytest.raises(urllib.error.HTTPError) as e:
            pedir(ruta, **k)
        return e.value.code
    ancho = lambda ruta: cv2.imdecode(np.frombuffer(pedir(ruta).read(), np.uint8), 1).shape[1]       # noqa: E731
    try:
        assert json.load(pedir("/api/estado"))["ventanas"] == [{"id": "10", "titulo": "Autocaza"}]
        assert ancho("/api/ventana?id=10") == 800 and ancho("/api/ventana?id=10&chica=1") == 400
        assert codigo("/api/ventana?id=77") == 404 and codigo("/api/ventana?id=10", clave="otra") == 401
        monkeypatch.setattr(clientes, "listar", lambda *a, **k: 1 / 0)
        assert json.load(pedir("/api/estado"))["ventanas"] == []          # si falla, el resto del panel sigue
    finally:
        srv.shutdown()
