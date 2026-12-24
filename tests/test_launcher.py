"""Abrir una cuenta desde el launcher de Gameforge (Mateo, 23/12). Las pantallas son lo que el OCR de Windows leyó de verdad en el
video que grabó Mateo: la página de Metin2 y las dos páginas de la lista de cuentas."""
import os
import sys

import pytest

from core import launcher as L
from core import ocr
from core.ocr import Linea

CAPTURA_LAUNCHER = os.path.join(os.path.dirname(__file__), "fixtures", "launcher_cuentas_p2.png")

METIN2 = [Linea("Home", 153, 25, 40, 14), Linea("Library", 221, 23, 50, 16), Linea("Metin2", 73, 76, 45, 14),
          Linea("AION", 72, 224, 34, 14), Linea("Play", 355, 96, 30, 14), Linea("tienda123 v", 749, 24, 80, 14),
          Linea("• hutchy", 315, 184, 65, 14), Linea("Settings", 438, 184, 53, 14), Linea("Support", 552, 185, 52, 14)]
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
        elif cerca and "hutchy" in cerca.texto:              # el botón de la cuenta elegida abre la lista
            self.pantalla = "cuentas1"
        elif cerca and cerca.texto == "Settings":
            raise AssertionError("tocó «Settings»: en el video no se toca")


def lanzador(falso):
    return L.Lanzador(falso.capturar, falso.clic, leer=falso.leer, dormir=lambda s: None, reloj=iter(range(10 ** 6)).__next__,
                      espera=5.0, publicidad=getattr(falso, "publicidad", lambda im: None))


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


def junta(*palabras):
    """Una línea del OCR con varias palabras."""
    x, y = palabras[0].x, palabras[0].y
    return Linea(" ".join(p.texto for p in palabras), x, y, palabras[-1].x + palabras[-1].w - x, palabras[0].h, tuple(palabras))


@pytest.mark.parametrize("leido", [
    [junta(Linea("•", 315, 184, 7, 14), Linea("hutchy", 336, 184, 44, 14), Linea("Settings", 437, 184, 53, 15))],     # todo junto
    [junta(Linea("•", 314, 184, 8, 14), Linea("hutchy", 336, 184, 44, 14)), Linea("Settings", 438, 186, 52, 13)],
    [Linea("Settings", 438, 186, 52, 13), Linea("utchy", 345, 185, 35, 14)],                                         # el mouse encima
    [junta(Linea("•", 314, 184, 8, 14), Linea("minero01", 336, 184, 60, 14)), Linea("Settings", 455, 186, 52, 13)],  # otra cuenta
    [junta(Linea("O", 412, 184, 14, 14), Linea("Settings", 438, 184, 52, 14))],                                      # solo el engranaje
])
def test_el_boton_de_la_cuenta_es_el_de_la_personita(leido):
    """Lo que leyó el OCR en el video y en vivo (24/12). El botón va de x=298 a 394; «4Story» es de la lista de juegos."""
    ls = [Linea("4Story", 73, 175, 39, 13), Linea("Support", 551, 185, 53, 13)] + leido
    x, y = L.boton_cuenta(ls).centro
    assert 300 <= x <= 390 and 180 <= y <= 205


def test_sin_la_fila_de_botones_no_hay_boton_de_la_cuenta():
    assert L.boton_cuenta(HOME) is None and L.boton_cuenta(LIBRERIA) is None


def test_si_el_ocr_junta_los_botones_los_separa_igual(monkeypatch):
    """24/12: leyó «• hutchy Settings» en una sola línea y el bot frenó con el botón a la vista."""
    home, library, hutchy, settings = METIN2[0], METIN2[1], Linea("hutchy", 330, 184, 45, 14), Linea("Settings", 437, 184, 53, 15)
    resto = [Linea("Metin2", 73, 76, 42, 11), Linea("Support", 551, 185, 53, 13)]
    assert L.boton_settings([junta(hutchy, settings)] + resto) == settings
    assert L.boton_library([junta(home, library)]) == library
    noticia = junta(Linea("New", 299, 490, 30, 14), Linea("settings", 335, 490, 50, 14))
    assert L.boton_settings([noticia] + resto) is None                    # la palabra en una noticia no es el botón
    monkeypatch.setattr(sys.modules[__name__], "METIN2", [junta(home, library), junta(hutchy, settings)] + resto)
    f = LauncherFalso("metin2")
    clic = f.clic
    f.clic = lambda x, y: setattr(f, "pantalla", "cuentas1") if (x, y) == hutchy.centro else clic(x, y)
    assert lanzador(f).abrir("hutchyDos") == "lanzada" and f.jugadas == ["hutchyDos"]


@pytest.mark.skipif(sys.platform != "win32", reason="el OCR es el de Windows")
def test_el_ocr_da_el_lugar_de_cada_palabra():
    import cv2
    import numpy as np
    im = np.zeros((80, 400, 3), np.uint8)
    cv2.putText(im, "Forum Settings", (20, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1, cv2.LINE_AA)
    (s,), (f,) = (ocr.buscar_palabra(ocr.leer(im), t) for t in ("Settings", "Forum"))
    assert f.x < 30 and f.x + f.w < s.x and s.w < 120


class ConPublicidad(LauncherFalso):
    """Con la publicidad encima: tapa «Settings» y se come los clics, menos el de su X. `sale_tras`: con cuántos clics aparece."""
    X = (776, 89)

    def __init__(self, pantalla="metin2", sale_tras=0, se_cierra=True):
        super().__init__(pantalla)
        self.sale_tras, self.se_cierra, self.tapado, self.cierres = sale_tras, se_cierra, sale_tras == 0, 0

    def publicidad(self, im):
        return self.X if self.tapado else None

    def leer(self, pantalla):
        ls = super().leer(pantalla)
        return [l for l in ls if l.texto != "Settings"] if self.tapado else ls

    def clic(self, x, y):
        if self.tapado:
            if (x, y) == self.X:
                self.cierres += 1
                self.tapado = not self.se_cierra
            return
        if self.sale_tras and len(self.clics) + 1 == self.sale_tras:       # aparece justo antes de este clic, que se pierde
            self.clics.append((x, y))
            self.tapado, self.sale_tras = True, 0
            return
        super().clic(x, y)


@pytest.mark.parametrize("pantalla", ["home", "metin2"])
def test_cierra_la_publicidad_y_sigue(pantalla):
    f = ConPublicidad(pantalla)
    assert lanzador(f).abrir("hutchyDos") == "lanzada"
    assert f.cierres == 1 and f.jugadas == ["hutchyDos"]


@pytest.mark.parametrize("clic", [1, 2, 3])                              # el de Library, el de Metin2 o el de la cuenta
def test_si_la_publicidad_sale_en_el_medio_repite_el_clic_que_se_perdio(clic):
    f = ConPublicidad("home", sale_tras=clic)
    assert lanzador(f).abrir("hutchyDos") == "lanzada"
    assert f.cierres == 1 and f.jugadas == ["hutchyDos"]


def test_si_la_publicidad_no_se_cierra_frena():
    f = ConPublicidad(se_cierra=False)
    with pytest.raises(L.Problema, match="publicidad"):
        lanzador(f).abrir("hutchy")
    assert f.cierres == L.CIERRES_MAX and f.clics == []


def test_recien_abierto_espera_a_que_aparezca_library():
    f = LauncherFalso("home")
    vacia = [Linea("Loading", 480, 340, 60, 14)]
    leer, veces = f.leer, iter([vacia, vacia])                            # las primeras miradas: la ventana todavía sin menú
    f.leer = lambda p: next(veces, None) or leer(p)
    assert lanzador(f).abrir("hutchy") == "lanzada"


def test_encuentra_la_x_de_la_publicidad_en_la_captura_real():
    """Captura del 24/12, recortada (sin la barra de arriba, que tiene el usuario). El aviso celeste tiene otra X: no es esa."""
    import cv2
    im = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "launcher_publicidad.png"))
    assert L.cerrar_publicidad(im) == (216, 30)
    im[15:45, 200:232] = 40                                              # sin la X de la publicidad queda solo la del aviso
    assert L.cerrar_publicidad(im) is None


@pytest.mark.skipif(not os.path.exists(CAPTURA_LAUNCHER), reason="la captura tiene los nombres de cuenta: solo en la PC de Mateo")
def test_la_lista_de_cuentas_no_se_confunde_con_una_publicidad():
    import cv2
    assert L.cerrar_publicidad(cv2.imread(CAPTURA_LAUNCHER)) is None


def test_pagina_y_nombres():
    assert L.pagina([Linea("2 / 2", 0, 0, 1, 1)]) == (2, 2) and L.pagina([Linea("12 days ago", 0, 0, 1, 1)]) is None
    assert L.fila_de(cuentas(2), "tienda123").texto == "tienda123"
    assert ocr.normal("pabl00508") == ocr.normal("pablo0508") and ocr.normal("hutchyDos") != ocr.normal("hutchy")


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
