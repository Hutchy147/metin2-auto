"""IA de la 3060: servidor de visión ↔ core/detector.py, y el juez (Ollama) con respuestas simuladas."""
import io
import json
import threading

import numpy as np
import pytest

from core import detector, juez


class _DetectorFalso:
    nombre, dispositivo, clases = "falso.pt", "cpu", ["mob", "jugador", "propio"]

    def __init__(self):
        self.recibidos = []

    def detectar(self, frame, conf):
        self.recibidos.append((frame.shape, conf))
        return [["mob", 120.0, 200.0, 30.0, 40.0, 0.9], ["propio", 400.0, 300.0, 30.0, 40.0, 0.95]]


@pytest.fixture
def servidor(monkeypatch):
    from ia.servidor_vision import armar_servidor
    det = _DetectorFalso()
    srv = armar_servidor(det, puerto=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(detector, "URL", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setattr(detector, "_caido_hasta", 0.0)
    yield det
    srv.shutdown()


def test_el_bot_le_pide_las_cajas_al_servidor_y_descarta_al_propio(servidor):
    f = np.zeros((600, 800, 3), np.uint8)
    assert detector.disponible()
    assert detector.cuerpos(f) == [(120.0, 200.0)]
    assert servidor.recibidos == [((600, 800, 3), 0.45)]


def test_sin_servidor_da_none_y_no_vuelve_a_preguntar_enseguida(monkeypatch):
    monkeypatch.setattr(detector, "URL", "http://127.0.0.1:9")       # puerto cerrado
    monkeypatch.setattr(detector, "_caido_hasta", 0.0)
    f = np.zeros((600, 800, 3), np.uint8)
    assert detector.cuerpos(f) is None
    assert detector._caido_hasta > 0
    llamadas = []
    monkeypatch.setattr(detector.urllib.request, "urlopen", lambda *a, **k: llamadas.append(1))
    assert detector.cuerpos(f) is None and llamadas == []


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _ollama(monkeypatch, contenido):
    pedidos = []

    def urlopen(req, timeout=None):
        pedidos.append(json.loads(req.data.decode("utf-8")))
        return _Resp(json.dumps({"message": {"content": contenido}}).encode("utf-8"))
    monkeypatch.setattr(juez.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(juez, "_caido_hasta", 0.0)
    return pedidos


def test_el_juez_contesta_una_de_las_opciones_con_la_imagen(monkeypatch):
    pedidos = _ollama(monkeypatch, '{"respuesta": "si"}')
    f = np.full((600, 800, 3), 120, np.uint8)
    assert juez.es_veta(f, (400, 300)) is True
    p = pedidos[0]
    assert p["model"] == juez.MODELO and p["messages"][0]["images"] and p["format"]["properties"]["respuesta"]["enum"] == ["si", "no"]


def test_si_el_juez_contesta_otra_cosa_o_no_esta_da_none(monkeypatch):
    _ollama(monkeypatch, '{"respuesta": "quizas"}')
    f = np.full((600, 800, 3), 120, np.uint8)
    assert juez.es_veta(f, (400, 300)) is None
    monkeypatch.setattr(juez, "URL", "http://127.0.0.1:9")
    monkeypatch.setattr(juez.urllib.request, "urlopen", __import__("urllib.request").request.urlopen)
    assert juez.es_veta(f, (400, 300)) is None and not juez.disponible()
