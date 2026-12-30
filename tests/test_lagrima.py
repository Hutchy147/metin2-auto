"""La cuenta de Lágrima de Cielo del inventario (Mateo, 27/12). La captura es el panel real del 26/12."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from core import lagrima as L, tienda, ventanas

F = Path(__file__).parent / "fixtures"


def cuadro(pagina=0, vacio=False):
    f = np.zeros((600, 800, 3), np.uint8)
    f[190:532, 625:800] = cv2.imread(str(F / "inventario_mineral.png"))
    e = ventanas.titulo(f, "inventario")
    if vacio:
        f[e[1] + 47:e[1] + 336, e[0] - 14:e[0] + 148] = 0
    if pagina:
        for n in range(4):
            x, y = e[0] + tienda.INV_PESTANA[0] + tienda.PASO_PESTANA * n, e[1] + tienda.INV_PESTANA[1]
            f[y - 7:y + 7, x - 14:x + 14] = 160 if n == pagina else 60
    return f


def test_suma_las_pilas_de_la_captura_real():
    assert L.leer(cuadro()) == L.Pagina(0, 16 * 200 + 13, 17, 0, ())       # ni el diamante ni el ébano, que tienen pilas iguales
    assert L.leer(cuadro(2, vacio=True)) == L.Pagina(2, 0, 0, 0, ())
    assert L.leer(np.zeros((600, 800, 3), np.uint8)) is None


@pytest.mark.parametrize("casilla, n", [((1, 0), 200), ((1, 1), 95), ((2, 3), 153), ((1, 4), 86), ((4, 5), 150), ((0, 8), 13), ((1, 8), 1)])
def test_lee_las_cantidades(casilla, n):
    f = cuadro()
    x, y = tienda.centro(ventanas.titulo(f, "inventario"), tienda.INV_CELDA, *casilla)
    assert L.cantidad(f[y - 15:y + 17, x - 15:x + 15]) == n


def test_un_numero_tapado_queda_dudoso_y_no_se_suma():
    f = cuadro()
    x, y = tienda.centro(ventanas.titulo(f, "inventario"), tienda.INV_CELDA, 0, 8)
    f[y + 7:y + 12, x + 8:x + 11] = 255
    p = L.leer(f)
    assert p.mineral == 3200 and p.dudosas == ((x, y),)


def test_las_refinadas_van_aparte():
    p = L.leer(cv2.imread(str(F / "tienda" / "inventario.png")))
    assert (p.mineral, p.refinadas) == (0, 10)


def test_lo_juntado_hoy_no_baja_al_guardar_en_el_almacen():
    def r(n, antes, dia="2026-12-27"):
        return L.resumen([L.Pagina(0, n, 1, 0, ())], antes, 0.0, dia)
    a = r(100, None)
    b = r(130, a)
    c = r(5, b)
    d = r(25, c)
    assert [k["hoy"] for k in (a, b, c, d)] == [0, 30, 30, 50] and d["total"] == 25
    assert r(40, d, "2026-12-28")["hoy"] == 0


class Pantalla:
    """El inventario del juego: la I lo abre, la cruz lo cierra y las pestañas cambian de página."""

    def __init__(self, en=0):
        self.abierto, self.pagina, self.clics, self.en_pestana = False, en, 0, False

    def foto(self):
        f = self.sin_cartelito()
        if self.abierto and self.en_pestana:               # con el mouse en una pestaña sale «Inventario 2» encima del título (29/12)
            e = ventanas.titulo(f, "inventario")
            f[e[1]:e[1] + 20, e[0]:e[0] + 90] = 30
        return f

    def sin_cartelito(self):
        if not self.abierto:
            return np.zeros((600, 800, 3), np.uint8)
        return cuadro(self.pagina, vacio=self.pagina in (2, 3))

    def aparte(self):
        self.en_pestana = False

    def clic(self, x, y):
        self.clics += 1
        f = self.sin_cartelito()
        e = ventanas.titulo(f, "inventario")
        self.en_pestana = (x, y) != ventanas.cruz(f, "inventario")
        if not self.en_pestana:
            self.abierto = False
        else:
            self.pagina = round((x - e[0] - tienda.INV_PESTANA[0]) / tienda.PASO_PESTANA)
        return True

    def tecla(self, k):
        assert k == "i"
        self.abierto = not self.abierto


def _bot(monkeypatch, tmp_path, p):
    class Rev:
        traer_juego = staticmethod(lambda: True)
        a_pantalla = staticmethod(lambda x, y: None)
    vig = type("V", (), {"capture": type("C", (), {"capture": staticmethod(p.foto)}), "reviver": staticmethod(lambda: Rev)})()
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto, "game_focused", lambda: True)
    monkeypatch.setattr(auto, "LAGRIMA", str(tmp_path / "lagrima.json"))
    monkeypatch.setattr("core.canal.leer_canal", lambda f: 1)
    b = auto.Bot(send_keys=True, vigia=vig)
    monkeypatch.setattr(b, "_clic_menu", p.clic)
    monkeypatch.setattr(b, "tocar", p.tecla)
    monkeypatch.setattr(b, "_mouse_aparte", p.aparte)
    return b


@pytest.mark.parametrize("en", [0, 3])
def test_recorre_las_cuatro_paginas_guarda_y_cierra(monkeypatch, tmp_path, en):
    p, ev = Pantalla(en), []
    b = _bot(monkeypatch, tmp_path, p)
    b._contar_lagrima(auto.Run(auto.MODES["minar"], "minar"), lambda n, **d: ev.append((n, d["mensaje"])))
    d = json.loads((tmp_path / "lagrima.json").read_text(encoding="utf-8"))
    assert d["total"] == 2 * 3213 and d["pilas"] == 34 and ev == [("lagrima", "6426")]
    assert not p.abierto and p.pagina == 0 and auto.lagrima_en_texto("hay ") == "hay 6.426"


def test_si_no_corre_el_mouse_el_cartelito_tapa_el_titulo(monkeypatch, tmp_path):
    """Lo que pasaba del 28 al 29/12: no contó nunca y dejó el inventario abierto. Queda la captura para verlo."""
    monkeypatch.setattr(auto, "BASE_DIR", str(tmp_path))
    (tmp_path / "control").mkdir()
    p = Pantalla()
    b = _bot(monkeypatch, tmp_path, p)
    monkeypatch.setattr(b, "_mouse_aparte", lambda: None)
    b._contar_lagrima(auto.Run(auto.MODES["minar"], "minar"), lambda *a, **k: None)
    assert not (tmp_path / "lagrima.json").exists() and p.abierto and (tmp_path / "control" / "contar_fallo.png").exists()


def test_si_lo_frenan_mientras_cuenta_no_toca_mas(monkeypatch, tmp_path):
    p = Pantalla()
    b, run = _bot(monkeypatch, tmp_path, p), auto.Run(auto.MODES["minar"], "minar")

    def clic(x, y):
        run.stop.set()
        return p.clic(x, y)
    monkeypatch.setattr(b, "_clic_menu", clic)
    b._contar_lagrima(run, lambda *a, **k: None)
    assert p.clics == 1 and not (tmp_path / "lagrima.json").exists()


def test_la_segunda_cuenta_guarda_lo_suyo_aparte(monkeypatch, tmp_path):
    p = Pantalla()
    b = _bot(monkeypatch, tmp_path, p)
    monkeypatch.setattr(auto, "LAGRIMA_SEGUNDA", str(tmp_path / "segunda.json"))
    (tmp_path / "lagrima.json").write_text('{"total": 711, "hoy": 256, "dia": "%s"}' % time.strftime("%Y-%m-%d"), encoding="utf-8")
    monkeypatch.setattr(auto, "soy_la_segunda", lambda: True)
    b._contar_lagrima(auto.Run(auto.MODES["minar"], "minar"), lambda *a, **k: None)
    d = json.loads((tmp_path / "segunda.json").read_text(encoding="utf-8"))
    assert d["total"] == 6426 and d["hoy"] == 0                       # la primera vez no hay con qué comparar: no toma la de la otra cuenta
    assert auto.leer_lagrima()["total"] == 711
    assert auto.lagrima_en_texto() == "711" and auto.lagrima_en_texto(dos=True) == "7.137"


def test_los_paneles_muestran_cada_cuenta_y_el_total(monkeypatch, tmp_path):
    from auto_m2 import movil
    hoy = time.strftime("%Y-%m-%d")
    monkeypatch.setattr(movil, "CONTROL", str(tmp_path))
    monkeypatch.setattr(auto, "LAGRIMA", str(tmp_path / "lagrima.json"))
    monkeypatch.setattr(auto, "LAGRIMA_SEGUNDA", str(tmp_path / "lagrima_segunda.json"))
    (tmp_path / "lagrima.json").write_text(json.dumps({"total": 711, "hoy": 256, "dia": hoy, "t": 5.0}), encoding="utf-8")
    corrida = tmp_path / "corrida"
    corrida.mkdir()
    assert [c["nombre"] for c in movil.resumen_mineria(str(corrida))["lagrima"]["cuentas"]] == ["Principal"]
    b = auto.Bot(send_keys=False)
    b._run = auto.Run(auto.MODES["minar"], "minar")
    b.pareja = object()
    assert b.lagrima_por_cuenta() == ""                               # la otra todavía no se contó
    (tmp_path / "lagrima_segunda.json").write_text(json.dumps({"total": 389, "hoy": 40, "dia": "2020-01-01", "t": 6.0}), encoding="utf-8")
    d = movil.resumen_mineria(str(corrida))["lagrima"]
    assert (d["total"], d["hoy"]) == (1100, 256)                      # lo de «hoy» de otro día no suma
    assert [(c["nombre"], c["total"], c["hoy"]) for c in d["cuentas"]] == [("Principal", 711, 256), ("Segunda", 389, 0)]
    assert b.cifras()[1:] == [("1.100", "Lágrima"), ("+256", "hoy")] and b.lagrima_por_cuenta() == " · cuentas: 711 + 389"
    b.pareja = None                                                   # con una sola, como siempre
    assert b.cifras()[1:] == [("711", "Lágrima"), ("+256", "hoy")] and b.lagrima_por_cuenta() == ""


def test_lo_primero_despues_de_medianoche_cuenta_para_el_dia_nuevo():
    """30/12 00:42: 225 y 139 de la primera veta del día, y el panel decía +0."""
    def r(n, antes, t, dia):
        return L.resumen([L.Pagina(0, n, 1, 0, ())], antes, t, dia)
    noche = {"total": 2159, "hoy": 1704, "dia": "2026-12-29", "t": 1000.0}
    a = r(2384, noche, 1000.0 + 3300, "2026-12-30")
    assert a["hoy"] == 225
    assert r(2400, a, 1000.0 + 6000, "2026-12-30")["hoy"] == 241
    assert r(2384, noche, 1000.0 + 9 * 3600, "2026-12-30")["hoy"] == 0         # estuvo apagado: no se sabe de cuándo es
    assert r(2384, {k: v for k, v in noche.items() if k != "t"}, 5000.0, "2026-12-30")["hoy"] == 0
