"""Abrir una cuenta desde el launcher de Gameforge (Mateo, 23/12). Las pantallas son lo que el OCR de Windows leyó de verdad en el
video que grabó Mateo: la página de Metin2 y las dos páginas de la lista de cuentas."""
import os
import sys

import pytest

from core import launcher as L
from core import ocr
from core.ocr import Linea

METIN2 = [Linea("Home", 153, 25, 40, 14), Linea("Library", 221, 23, 50, 16), Linea("Metin2", 73, 76, 45, 14),
          Linea("AION", 72, 224, 34, 14), Linea("Play", 355, 96, 30, 14), Linea("tienda123 v", 749, 24, 80, 14),
          Linea("• hutchy", 230, 184, 60, 14), Linea("Settings", 315, 184, 55, 14), Linea("Support", 552, 185, 52, 14)]
HOME = [Linea("Home", 153, 25, 40, 14), Linea("Library", 221, 23, 50, 16), Linea("CURRENT EVENTS", 282, 242, 120, 14)]
LIBRERIA = [Linea("Home", 153, 25, 40, 14), Linea("Library", 221, 23, 50, 16), Linea("Metin2", 73, 76, 45, 14),
            Linea("OGame", 73, 101, 45, 14)]


def cuentas(pagina, running=()):
    filas = {1: ["minero01", "hutchy", "hutchyDos", "pabl00508"],          # así lee el OCR «pablo0508»
             2: ["minero02", "tienda123", "tienda12345678"]}[pagina]
    ls = [Linea("SETTINGS", 135, 96, 80, 14), Linea("GAME ACCOUNT", 324, 247, 110, 14), Linea("Game account name", 450, 311, 130, 12),
          Linea(f"{pagina}/2", 348, 506, 22, 13), Linea("Last played", 784, 310, 70, 12)]
    for i, n in enumerate(filas):
        y = 347 + 38 * i
        ls.append(Linea(n, 434, y, 9 * len(n), 13))
        ls.append(Linea("Running" if ocr.normal(n) in {ocr.normal(r) for r in running} else "12 days ago", 768, y, 60, 13))
    return ls


class LauncherFalso:
    """La ventana del launcher: lo que se ve cambia con los clics, como en el video."""

    def __init__(self, pantalla="metin2", running=()):
        self.pantalla, self.running, self.clics, self.jugadas = pantalla, set(running), [], []

    def capturar(self):
        return self.pantalla

    def leer(self, pantalla):
        return {"home": HOME, "libreria": LIBRERIA, "metin2": METIN2}.get(pantalla) or cuentas(int(pantalla[-1]), self.running)

    def clic(self, x, y):
        self.clics.append((x, y))
        ls = self.leer(self.pantalla)
        cerca = next((l for l in ls if l.x - 3 <= x <= l.x + l.w + 3 and l.y - 3 <= y <= l.y + l.h + 3), None)
        if self.pantalla.startswith("cuentas"):
            lab = next(l for l in ls if "/" in l.texto)
            if abs(y - lab.centro[1]) <= 3 and x == lab.x + L.PAGINA_DX["siguiente"]:
                self.pantalla = "cuentas2"
            elif abs(y - lab.centro[1]) <= 3 and x == lab.x + L.PAGINA_DX["anterior"]:
                self.pantalla = "cuentas1"
            else:
                fila = next((l for l in ls if l.x == 434 and abs(l.centro[1] - y) <= 3 and x == l.x + L.JUGAR_DX), None)
                if fila:                                    # el botón de jugar de esa fila
                    self.jugadas.append(fila.texto)
                    self.running.add(fila.texto)
            return
        if cerca and cerca.texto == "Library":
            self.pantalla = "libreria"
        elif cerca and cerca.texto == "Metin2":
            self.pantalla = "metin2"
        elif cerca and cerca.texto == "Settings":
            self.pantalla = "cuentas1"


def lanzador(falso):
    return L.Lanzador(falso.capturar, falso.clic, leer=falso.leer, dormir=lambda s: None, reloj=iter(range(10 ** 6)).__next__,
                      espera=5.0)


def test_abre_la_cuenta_de_la_tienda_que_esta_en_la_pagina_2():
    f = LauncherFalso()
    assert lanzador(f).abrir("tienda123") == "lanzada"
    assert f.jugadas == ["tienda123"]                                   # no tienda12345678, que empieza igual


def test_si_ya_dice_running_no_aprieta_nada():
    f = LauncherFalso(running={"hutchy"})
    assert lanzador(f).abrir("hutchy") == "ya_abierta" and f.jugadas == []


def test_desde_el_inicio_va_por_library_y_metin2():
    f = LauncherFalso("home")
    assert lanzador(f).abrir("hutchyDos") == "lanzada" and f.jugadas == ["hutchyDos"]


def test_si_quedo_en_la_pagina_2_vuelve_a_la_1():
    f = LauncherFalso("cuentas2")
    lanzador(f).abrir("pablo0508")                                      # el OCR lee «pabl00508»
    assert f.jugadas == ["pabl00508"]


def test_una_cuenta_que_no_esta_frena_y_dice_que_miro():
    f = LauncherFalso()
    with pytest.raises(L.Problema, match="no encuentro la cuenta «otra».*\\[1, 2\\]"):
        lanzador(f).abrir("otra")
    assert f.jugadas == []


def test_sin_la_ventana_del_launcher_frena():
    f = LauncherFalso()
    f.capturar = lambda: None
    with pytest.raises(L.Problema, match="no veo la ventana"):
        lanzador(f).abrir("hutchy")


def test_si_library_no_carga_frena_sin_tocar_nada_mas():
    f = LauncherFalso("home")
    f.leer = lambda p: HOME                                             # «a veces tarda»: Library no termina de cargar
    with pytest.raises(L.Problema, match="Metin2"):
        lanzador(f).abrir("hutchy")
    assert len(f.clics) == 1                                            # solo el clic en Library


def test_pagina_y_nombres():
    assert L.pagina([Linea("2 / 2", 0, 0, 1, 1)]) == (2, 2) and L.pagina([Linea("12 days ago", 0, 0, 1, 1)]) is None
    assert L.fila_de(cuentas(2), "tienda123").texto == "tienda123"
    assert ocr.normal("pabl00508") == ocr.normal("pablo0508") and ocr.normal("hutchyDos") != ocr.normal("hutchy")


CAPTURA_LAUNCHER = os.path.join(os.path.dirname(__file__), "fixtures", "launcher_cuentas_p2.png")


@pytest.mark.skipif(sys.platform != "win32", reason="el OCR es el de Windows")
@pytest.mark.skipif(not os.path.exists(CAPTURA_LAUNCHER), reason="la captura tiene los nombres de cuenta: solo en la PC de Mateo")
def test_el_ocr_de_windows_lee_la_lista_de_cuentas():
    """Con la captura real de la página 2/2 (no se sube: el repo es público). Las cuentas que tiene que leer son las de config.json
    que no están en la página 1."""
    import cv2
    from core.config import load_config
    ls = ocr.leer(cv2.imread(CAPTURA_LAUNCHER))
    nombres = [c["nombre"] for c in load_config().get("cuentas") or []]
    leidas = {ocr.normal(l.texto) for l in ls}
    assert sum(ocr.normal(n) in leidas for n in nombres) >= 3
    assert L.pagina(ls) == (2, 2)
