"""La tienda (core/tienda.py) contra un juego simulado con las ventanas reales de la demostración del 18/12."""
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from auto_m2.control import Rechazo
from core import cambio_canal as cc
from core import tienda as T
from core import ventanas
from tools import tienda as cli

F = Path(__file__).parent / "fixtures" / "tienda"
IM = {p.stem: cv2.imread(str(p)) for p in F.glob("*.png")}
INV, TIENDA, PRECIO, NOMBRE = (645, 196), (335, 122), (325, 236), (300, 266)
OK_FINAL = T._mas(TIENDA, T.TIENDA_OK)
VIEJO = {n: IM[n].copy() for n in ("vacia", "publicada")}      # con el nombre de la demostración, «refinados que sirven»


def escribir_nombre(f, x, y, letras=None):
    """Pone las letras del nombre de ahora en `f`, donde el juego las pondría."""
    letras = T.plantilla("nombre_tienda")[:, :, 0] if letras is None else letras
    f[y:y + letras.shape[0], x:x + letras.shape[1]][letras > 0] = 215


for _n in ("vacia", "llena"):
    IM[_n][149:163, 323:469] = 0
    escribir_nombre(IM[_n], 322, 149)
_z = IM["publicada"][260:340, 320:480]
_z[_z.min(axis=2) > 120] = 60                                  # borra el cartel viejo
escribir_nombre(IM["publicada"], 330, 290)


def cerca(a, b, dx=16, dy=9):
    return abs(a[0] - b[0]) <= dx and abs(a[1] - b[1]) <= dy


def casillero(p, esquina, primera, filas):
    c, f = round((p[0] - esquina[0] - primera[0]) / 32), round((p[1] - esquina[1] - primera[1]) / 32)
    return f * 5 + c if 0 <= c < 5 and 0 <= f < filas else None


class Juego:
    """Guarda qué ventanas están abiertas y dibuja el cuadro; los clics caen donde caerían en el juego."""

    def __init__(self, pegado=False, come=None, paginas=None):
        self.inv = self.nombre = self.tienda = self.precio = self.publicada = False
        self.texto, self.campo, self.pagina, self.agarrado, self.t = "", "", 0, None, 0.0
        self.pegado, self.come = pegado, come            # pegado: al soltar el botón, el ítem sigue en el cursor; come: (n.º de ítem, texto que queda en vez del precio)
        base = [T.que_hay(IM["inventario"], T.centro(INV, T.INV_CELDA, i % 5, i // 5)) for i in range(45)]
        self.paginas = paginas or [base, [None] * 45, [None] * 45, [None] * 45]
        self.paquete = True
        self.slots, self.clics, self.destino = [None] * 40, [], None
        self.ventana = self.sin_acentos = self.pregunta = False       # la de la tienda publicada; si el juego no toma la «á»; «¿Deseas cerrar…?»
        self.pregunta_sale, self.si_perdidos = True, 0
        self.arrastres, self.no_agarra = 0, ()                       # los arrastres que no agarran el ítem
        self.ok_perdidos, self.cartel = 0, True          # clics en el OK final que no toman; si al publicar sale el cartel

    def cuadro(self):
        f = np.zeros((600, 800, 3), np.uint8)
        if self.inv:
            z = np.s_[0:545, 625:800]
            f[z] = IM["inventario"][z]
            for n in range(4):                           # la pestaña elegida es la clara
                x, y = INV[0] + 7 + 39 * n, INV[1] + 35
                f[y - 7:y + 7, x - 14:x + 14] = 150 if n == self.pagina else 70
            for i, q in enumerate(self.paginas[self.pagina]):
                if not (i == 0 and self.pagina == 0 and self.paquete):
                    self.poner(f, T.centro(INV, T.INV_CELDA, i % 5, i // 5), q)
        if self.tienda:
            z = np.s_[110:488, 308:492]
            f[z] = IM["vacia"][z]
            if self.texto == T.NOMBRE_SIN:
                f[149:163, 323:469] = 0
                escribir_nombre(f, 322, 149, T.plantilla("nombre_tienda_sin")[:, :, 0])
            for i, s in enumerate(self.slots):
                if s:
                    self.poner(f, T.centro(TIENDA, T.TIENDA_SLOT, i % 5, i // 5), s[0])
        if self.nombre:
            z = np.s_[258:342, 250:550]
            f[z] = IM["nombre"][z]
            f[290:306, 299:502] = 0
            for n, dibujo in T.NOMBRES.items():
                if self.texto == n:
                    escribir_nombre(f, 299, 290, T.plantilla(dibujo)[:, :, 0])
        if self.publicada and self.cartel:
            z = np.s_[260:340, 320:480]
            f[z] = IM["publicada"][z]
        if self.ventana:
            b = T.plantilla("cerrar_tienda")
            f[333:333 + b.shape[0], 452:452 + b.shape[1]] = b
        if self.pregunta:                                    # tapa el botón
            f[254:346, 264:536] = 20
            q = T.plantilla("cerrar_pregunta")
            f[277:277 + q.shape[0], 324:324 + q.shape[1]] = q
        if self.precio:
            z = np.s_[225:375, 300:500]
            f[z] = IM["precio"][z]
            x, y = T._mas(PRECIO, T.PRECIO_CAMPO)
            f[y - 2:y + 9, x:x + 80] = 0
            for k, d in enumerate(self.campo):
                f[y:y + 7, x + 5 * k:x + 5 * k + 5][T._PATRON[d]] = 230
        return f

    @staticmethod
    def poner(f, c, q):
        x, y = c
        f[y - 13:y + 13, x - 13:x + 13] = T.plantilla(q) if q else 8

    def clic(self, x, y):
        p = (x, y)
        self.clics.append(p)
        if self.ventana:
            if self.pregunta and cerca(p, (360, 314), 26) and abs(p[0] - 360) > 8:       # sobre la palabra «Sí» no toma el clic
                self.si_perdidos -= 1
                if self.si_perdidos < 0:
                    self.ventana = self.publicada = self.pregunta = False
            elif not self.pregunta and cerca(p, (492, 341)):
                self.pregunta = self.pregunta_sale
        elif self.publicada and cerca(p, (400, 297), 90, 12):      # el cartel de la propia tienda abre su ventana
            self.ventana = True
        elif self.precio:
            if cerca(p, T._mas(PRECIO, T.PRECIO_OK)):
                self.slots[self.destino] = (self.agarrado, int(self.campo))
                self.precio, self.campo, self.agarrado = False, "", None
        elif self.nombre:
            if cerca(p, T._mas(NOMBRE, T.NOMBRE_OK)) and self.texto in T.NOMBRES:
                self.nombre, self.tienda = False, True
        elif self.tienda and cerca(p, OK_FINAL, 30, 10):
            if self.ok_perdidos:
                self.ok_perdidos -= 1
            else:
                self.tienda, self.publicada = False, True
        elif self.tienda and cerca(p, (OK_FINAL[0] + 83, OK_FINAL[1]), 28, 9) and not cerca(p, (OK_FINAL[0] + 83, OK_FINAL[1]), 14, 9):
            self.tienda, self.slots, self.texto = False, [None] * 40, ""
        elif self.agarrado and self.tienda and casillero(p, TIENDA, T.TIENDA_SLOT, 8) is not None:
            self.soltar(p)
        elif self.inv and abs(y - INV[1] - 35) < 9 and x > INV[0] - 10:
            self.pagina = round((x - INV[0] - 7) / 39)

    def en(self, p):
        i = casillero(p, INV, T.INV_CELDA, 9)
        return self.paginas[self.pagina][i] if i is not None else None

    def soltar(self, p):
        self.destino = casillero(p, TIENDA, T.TIENDA_SLOT, 8)
        self.precio, self.campo = True, ""

    def arrastrar(self, a, b):
        self.arrastres += 1
        if self.arrastres in self.no_agarra:
            return
        self.agarrado = self.en(a)
        if not self.pegado:
            self.soltar(b)

    def derecho(self, x, y):
        if self.paquete and self.pagina == 0 and casillero((x, y), INV, T.INV_CELDA, 9) == 0 and not self.publicada:
            self.nombre = True

    def escribir(self, s):
        if self.nombre:
            self.texto += s.replace("á", "") if self.sin_acentos else s
        elif self.precio:
            n = sum(x is not None for x in self.slots)
            self.campo += self.come[1] if self.come and self.come[0] == n else s

    def tecla(self, k):
        if k == "i":
            self.inv = not self.inv
        if k == "backspace":
            self.texto = self.texto[:-1]

    def dormir(self, s):
        self.t += s

    def tendero(self, **k):
        return T.Tendero(self.cuadro, self.clic, self.derecho, self.arrastrar, lambda x, y: None, self.tecla, self.escribir,
                         lambda s: None, self.dormir, lambda: self.t, **k)


ESPERADO = ([("lagrima", 8999999)] * 10 + [("diamante", 8888888)] * 14 + [("ebano", 4888888)] * 12 + [("oro_blanco", 8999999)] * 2)


# -- lo que se ve, con las capturas reales ---------------------------------------------------------------

def test_reconoce_las_ventanas_y_lo_que_hay_en_ellas():
    assert T.titulo(IM["nombre"], "nombre") == NOMBRE and T.titulo(IM["precio"], "precio") == PRECIO
    assert T.titulo(IM["vacia"], "tienda") == TIENDA and T.titulo(IM["inventario"], "tienda") is None
    inv = ventanas.titulo(IM["inventario"], "inventario")
    sueltos, apilados = T.ver_inventario(IM["inventario"], inv)
    assert [i.clave for i in sueltos] == [c for c, _ in ESPERADO] and apilados == 0
    assert T.pestana_activa(IM["inventario"], inv) == 0 and T.buscar_paquete(IM["inventario"], inv)
    assert T.ver_tienda(IM["llena"], TIENDA) == [c for c, _ in ESPERADO] + [None, None]
    assert T.ver_tienda(IM["vacia"], TIENDA) == [None] * 40 and T.nombre_bien(IM["vacia"], TIENDA)


def test_cierra_la_publicada_y_arma_la_nueva():
    """Mateo, 31/12: cerrar la tienda, volver a abrirla con otro nombre y cargar todo."""
    j, fotos = Juego(), []
    j.publicada = j.ventana = j.inv = True
    t = j.tendero(publicar=True)
    t.cerrar(fotos.append)
    assert not j.publicada and not j.pregunta and len(fotos) == 2 and T.boton_cerrar(fotos[0]) and not T.boton_cerrar(fotos[1])
    assert "«Refinados de Lágrimas de Cielo» publicada" in t.armar() and j.publicada and j.texto == T.NOMBRE


def test_si_cerrar_no_la_cierra_frena_sin_tocar_mas():
    j = Juego()
    j.publicada = j.ventana = True
    j.pregunta_sale = False
    with pytest.raises(T.Problema, match="no salió la pregunta"):
        j.tendero().cerrar()
    assert len(j.clics) == 1
    j = Juego()
    j.publicada = j.ventana = j.pregunta = True              # la pregunta había quedado abierta, y el primer «Sí» se pierde
    j.si_perdidos = 1
    j.tendero().cerrar()
    assert not j.publicada and j.clics == [(342, 314)] * 2
    j = Juego()
    with pytest.raises(T.Problema, match="no veo el botón"):
        j.tendero().cerrar()
    assert not j.clics


def test_un_arrastre_que_no_agarra_se_repite():
    """31/12, 13:07: el 24 de 38 no agarró la Lágrima y quedó todo a medio cargar."""
    j = Juego()
    j.no_agarra = (2, 3)
    j.tendero(publicar=True).armar()
    assert [s for s in j.slots if s] == ESPERADO and j.publicada
    j = Juego()
    j.no_agarra = range(2, 99)
    with pytest.raises(T.Problema, match="4 ítems seguidos"):
        j.tendero(publicar=True).armar()
    assert j.arrastres == 13 and not j.publicada


def test_si_no_lo_agarra_sigue_con_los_demas_y_lo_prueba_al_final():
    j = Juego()
    j.no_agarra = (2, 3, 4)                                  # el segundo ítem, las tres veces
    r = j.tendero(publicar=True).armar()
    assert sorted(s for s in j.slots if s) == sorted(ESPERADO) and j.publicada and "no pude agarrar" not in r
    j = Juego()
    j.no_agarra = (2, 3, 4) + tuple(range(len(ESPERADO) + 3, 99))      # tampoco al final: publica el resto y lo dice
    r = j.tendero(publicar=True).armar()
    assert sum(x is not None for x in j.slots) == len(ESPERADO) - 1 and j.publicada and "1 baúl" not in r and "no pude agarrar" in r


def test_renovar_que_se_traba_empieza_de_cero():
    j = Juego()
    j.publicada = j.ventana = True
    j.no_agarra = range(4, 16)                               # cuatro ítems seguidos: descarta y vuelve a empezar
    j.tendero(publicar=True).renovar()
    assert [s for s in j.slots if s] == ESPERADO and j.publicada
    j = Juego()
    j.publicada = j.ventana = True
    j.no_agarra = range(1, 999)
    with pytest.raises(T.Problema, match="seguidos"):
        j.tendero(publicar=True).renovar()
    assert j.arrastres == 36 and not j.publicada


def test_descarta_la_que_quedo_a_medio_cargar():
    j = Juego()
    j.no_agarra = range(4, 16)
    with pytest.raises(T.Problema):
        j.tendero(publicar=True).armar()
    assert j.tienda and sum(x is not None for x in j.slots) == 3
    t = j.tendero(publicar=True)
    t.cerrar()
    assert not j.tienda and not j.publicada
    t.armar()
    assert [s for s in j.slots if s] == ESPERADO and j.publicada


def test_solo_lo_que_se_pide():
    j = Juego(paginas=[["lagrima"] * 6 + ["diamante"] * 3 + [None] * 36] + [[None] * 45] * 3)
    r = j.tendero(publicar=True, solo=("lagrima",)).armar()
    assert {s[0] for s in j.slots if s} == {"lagrima"} and "Diamante" not in r


def test_si_el_juego_no_toma_la_a_con_acento_va_sin_acento():
    j = Juego()
    j.sin_acentos = True
    assert "«Refinados de Lagrimas de Cielo» publicada" in j.tendero(publicar=True).armar() and j.texto == T.NOMBRE_SIN


def test_con_la_tienda_ya_publicada_no_toca_nada():
    assert not any(T.ya_publicada(IM[n]) for n in ("inventario", "nombre", "vacia", "precio", "llena"))
    j = Juego()
    j.cuadro = lambda: IM["publicada"]
    with pytest.raises(T.Problema, match="abierta al público"):
        j.tendero().armar()
    assert not j.clics and not j.inv


def test_el_nombre_tiene_que_quedar_exacto():
    assert T.nombre_bien(IM["vacia"], TIENDA) and not T.nombre_bien(VIEJO["vacia"], TIENDA)
    bien = T.plantilla("nombre_tienda")[:, :, 0]
    sin_la_a = bien.copy()
    sin_la_a[:, -7:] = 0
    minuscula = bien.copy()
    minuscula[:6, :8] = 0                                  # la R pierde lo que sobresale
    for mal in (sin_la_a, minuscula, bien * 0):
        f = IM["vacia"].copy()
        f[149:163, 323:469] = 0
        escribir_nombre(f, 322, 149, mal)
        assert not T.nombre_bien(f, TIENDA)


def test_reconoce_el_cartel_nuevo_y_el_anterior():
    assert T.ya_publicada(IM["publicada"]) and T.ya_publicada(VIEJO["publicada"])
    f = IM["nombre"].copy()                                # el nombre a medio poner no es una tienda publicada
    f[293:307, 299:397] = 0
    escribir_nombre(f, 299, 293)
    assert T._nombre_escrito(f[150:420, 250:550]) >= 0.9 and not T.ya_publicada(f)


def test_un_item_con_cantidad_se_deja_afuera():
    f = IM["inventario"].copy()
    inv = ventanas.titulo(f, "inventario")
    x, y = T.centro(inv, T.INV_CELDA, 1, 0)
    px, py = T.centro(inv, T.INV_CELDA, 0, 0)
    f[y + 4:y + 14, x:x + 14] = f[py + 4:py + 14, px:px + 14]        # el «14» del Paquete, encima de una Lágrima
    assert T.que_hay(f, (x, y)) == "apilado:lagrima"


@pytest.mark.parametrize("escrito, lee", [("8999999", 8999999), ("8888888", 8888888), ("4888888", 4888888), ("899999", 899999), ("", None)])
def test_lee_el_precio_exacto(escrito, lee):
    j = Juego()
    j.precio, j.campo = True, escrito
    assert T.leer_precio(j.cuadro(), PRECIO) == lee


def test_elige_a_hutchystore():
    f = IM["personajes"]
    p = T.buscar_personaje(f)
    assert p and T.elegido(f, p) and not T.elegido(f, (p[0], p[1] + 44))
    clics = []
    assert T.elegir_personaje(lambda: f, lambda x, y: clics.append((x, y)), lambda s: None) and not clics
    gris = cv2.cvtColor(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)       # sin elegir: hay que hacerle clic
    assert T.elegir_personaje(lambda: f if clics else gris, lambda x, y: clics.append((x, y)), lambda s: None) and len(clics) == 1
    assert not T.elegir_personaje(lambda: f * 0, lambda x, y: None, lambda s: None)


# -- la corrida entera -----------------------------------------------------------------------------------

@pytest.mark.parametrize("pegado", [False, True])
def test_prueba_arrastra_todo_con_sus_precios_y_no_publica(pegado):
    j = Juego(pegado)
    r = j.tendero().armar()
    assert [s for s in j.slots if s] == ESPERADO and "sin publicar" in r
    assert j.tienda and not j.publicada and not any(cerca(c, OK_FINAL, 34, 14) for c in j.clics)


def test_si_el_ok_final_no_toma_lo_aprieta_una_vez_mas():
    j = Juego()
    j.ok_perdidos = 1
    assert "publicada" in j.tendero(publicar=True).armar() and j.publicada and j.clics[-3:-1] == [OK_FINAL] * 2 and j.ventana


@pytest.mark.parametrize("pasa, dice", [("no toma", "no se publicó"), ("sin cartel", "no vi el cartel"), ("frenan", "fijate si quedó")])
def test_si_no_confirma_que_se_publico_lo_dice(pasa, dice):
    j = Juego()
    j.ok_perdidos, j.cartel = (9 if pasa == "no toma" else 0), pasa != "sin cartel"
    with pytest.raises(T.Problema, match=dice):
        j.tendero(publicar=True, frenado=lambda: pasa == "frenan" and j.publicada).armar()
    assert j.clics.count(OK_FINAL) == (2 if pasa == "no toma" else 1)


def test_el_panel_tiene_un_solo_boton_de_tienda_y_publica(monkeypatch):
    tk = pytest.importorskip("tkinter")
    pedidos, clics = [], {}

    class Oculta(tk.Tk):                                 # nunca se muestra: no le puede sacar el foco al juego
        def __init__(self):
            super().__init__()
            self.withdraw()

    def bind(w, evento=None, fn=None, add=None):
        if isinstance(w, tk.Label) and evento == "<Button-1>":
            clics[w.cget("text")] = fn
    monkeypatch.setattr(tk, "Tk", Oculta)
    monkeypatch.setattr(tk.Misc, "bind", bind)
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto.windows, "needs_admin_for", lambda t: False)
    b = auto.Bot(send_keys=False)
    monkeypatch.setattr(b, "tienda", lambda publicar=False: pedidos.append(publicar))
    try:
        root = auto.create_hud(b)
    except tk.TclError:
        pytest.skip("sin pantalla")
    try:
        clics["Publicar tienda"](None)
        assert "Prueba" not in clics                       # Mateo, 27/12: «quita el probar tienda»
    finally:
        root.destroy()
    assert pedidos == [True]


def test_publica_solo_si_se_pide():
    j = Juego()
    assert "publicada" in j.tendero(publicar=True).armar() and j.publicada and j.clics[-2] == OK_FINAL and j.ventana
    assert not Juego().tendero(publicar="prueba").publicar                # nada que no sea True


def test_en_prueba_un_clic_en_el_ok_final_se_corta():
    j = Juego()
    t = j.tendero()
    t.armar()
    with pytest.raises(T.Problema):
        t.clic(OK_FINAL)
    with pytest.raises(T.Problema):
        t._publicar()
    assert not j.publicada


@pytest.mark.parametrize("queda", ["899999", "89999999", "8888888", ""])
@pytest.mark.parametrize("publicar", [False, True])
def test_un_precio_mal_escrito_no_se_acepta(queda, publicar):
    j = Juego(come=(3, queda))
    with pytest.raises(T.Problema, match="no lo acepté"):
        j.tendero(publicar=publicar).armar()
    assert sum(s is not None for s in j.slots) == 3 and j.precio and not j.publicada


def test_carga_por_prioridad_entre_pestanas_hasta_llenar():
    vacia = [None] * 45
    uno, dos = ["ebano"] * 30 + [None] * 15, ["lagrima"] * 5 + ["diamante"] * 10 + [None] * 30
    uno[0] = None                                        # el Paquete
    j = Juego(paginas=[uno, dos, vacia, vacia])
    j.tendero().armar()
    assert [s[0] for s in j.slots] == ["lagrima"] * 5 + ["diamante"] * 10 + ["ebano"] * 25


def test_frenar_corta_en_el_acto():
    j = Juego()
    with pytest.raises(T.Frenado):
        j.tendero(frenado=lambda: sum(s is not None for s in j.slots) >= 5).armar()
    assert sum(s is not None for s in j.slots) == 5 and not j.publicada


@pytest.mark.parametrize("cambia, dice", [
    (lambda j: setattr(j, "paquete", False), "Paquete"), (lambda j: setattr(j, "tienda", True), "ya hay una ventana"),
    (lambda j: setattr(j, "publicada", True), "ya está abierta al público"),
    (lambda j: setattr(j, "paginas", [[None] * 45] * 4), "nada para vender")])
def test_si_algo_no_es_lo_esperado_lo_dice(cambia, dice):
    j = Juego()
    cambia(j)
    with pytest.raises(T.Problema, match=dice):
        j.tendero().armar()


# -- conectado al bot ------------------------------------------------------------------------------------

class Vigia:
    cambiando_canal = False

    def __init__(self): self.avisos = []
    def avisar(self, clave, texto, **k): self.avisos.append((clave, texto, k.get("grave")))
    def guardar_captura(self, *a): pass
    def usuario_activo(self): return False


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    b = auto.Bot(send_keys=False, vigia=Vigia())
    b._cambiando_canal = False
    yield b
    b.stop()


def _espera(bot):
    fin = time.time() + 3
    while not bot.vigia.avisos and time.time() < fin:
        time.sleep(0.02)
    return bot.vigia.avisos[-1]


@pytest.mark.parametrize("arg, publica", [(None, False), ("prueba", False), ("publicar", True)])
def test_la_orden_publica_solo_con_la_palabra_publicar(bot, monkeypatch, arg, publica):
    pedidos = []
    monkeypatch.setattr(bot, "_armar_tienda", lambda run, publicar: pedidos.append(publicar) or "listo")
    bot.manejadores_de_control()["tienda"](arg)
    assert _espera(bot) == ("tienda", "🛒 Tienda: listo.", False) and pedidos == [publica]
    assert bot.active is None and bot.vigia.cambiando_canal is False


@pytest.mark.parametrize("previa, abiertas, queda", [(11, [11, 22], 11), (None, [11, 22], 11), (None, [11, 22, 33], None), (22, [11, 22], 22)])
def test_despues_de_la_tienda_vuelve_a_la_ventana_que_manejaba(bot, monkeypatch, previa, abiertas, queda):
    """31/12: después de renovar la tienda, prender la autocaza desde el celular habría ido a la ventana de la tienda."""
    from auto_m2 import clientes
    fija = [previa]
    monkeypatch.setattr(auto, "GAME_WINDOW", "metin2")
    monkeypatch.setattr(clientes, "ventanas_del_juego", lambda t: abiertas)
    monkeypatch.setattr(auto.windows, "existe", lambda h: h in abiertas)
    monkeypatch.setattr(auto.windows, "ventana_fija", lambda: fija[0])
    monkeypatch.setattr(auto.windows, "ventana_fija_viva", lambda: bool(fija[0]))
    monkeypatch.setattr(auto.windows, "fijar_ventana", lambda h, t: fija.__setitem__(0, h))
    monkeypatch.setattr(bot, "_armar_tienda", lambda run, publicar, cerrar: f"en {fija[0]}")
    bot.tienda(publicar=True, ventana=22, cerrar=True)
    assert "en 22" in _espera(bot)[1] and fija[0] == queda


def test_renovar_cierra_y_publica_solo_en_una_ventana_del_juego(bot, monkeypatch):
    from auto_m2 import clientes
    pedidos = []
    monkeypatch.setattr(clientes, "ventanas_del_juego", lambda t: [11, 22])
    monkeypatch.setattr(bot, "_tomar_ventana", lambda v=None: pedidos.append(v))
    monkeypatch.setattr(bot, "_armar_tienda", lambda run, publicar, cerrar=False: pedidos.append((publicar, cerrar)) or "listo")
    with pytest.raises(Rechazo):
        bot.manejadores_de_control()["tienda"]("renovar 33")
    bot.manejadores_de_control()["tienda"]("renovar 22")
    assert _espera(bot)[1] == "🛒 Tienda: listo." and pedidos == [22, (True, True)]


def publicada_con(n):
    """La ventana de la tienda publicada, con `n` ítems sin vender."""
    f = np.zeros((600, 800, 3), np.uint8)
    b = T.plantilla("cerrar_tienda")
    f[333:333 + b.shape[0], 452:452 + b.shape[1]] = b
    for i in range(n):
        Juego.poner(f, (428 + 32 * (i % 5), 62 + 32 * (i // 5)), "lagrima")
    return f


@pytest.mark.parametrize("quedan, modo, prendida, recarga, avisa", [
    (0, None, True, True, False), (1, None, True, False, False), (40, None, True, False, False), (None, None, True, False, False),
    (0, "exp", True, False, True), (0, None, False, False, False)])
def test_se_recarga_solo_vacia_y_sin_ningun_modo(bot, monkeypatch, quedan, modo, prendida, recarga, avisa):
    from auto_m2 import clientes
    pedidos, fotos = [], []
    caza = np.zeros((600, 800, 3), np.uint8)
    monkeypatch.setattr(auto, "load_config", lambda *a, **k: {"tienda": {"recargar": prendida}})
    monkeypatch.setattr(clientes, "ventanas_del_juego", lambda t: [11, 22])
    monkeypatch.setattr(clientes, "foto", lambda t, h: fotos.append(h) or (caza if h == "11" or quedan is None else publicada_con(quedan)))
    monkeypatch.setattr(auto.Bot, "RECARGA_OTRA_VEZ", 0.0)
    monkeypatch.setattr(bot, "tienda", lambda **k: pedidos.append(k))
    if modo:
        bot._run = auto.Run(auto.MODES[modo], modo)
    assert bot._recargar_si_vacia(threading.Event()) is recarga
    assert pedidos == ([{"publicar": True, "ventana": 22, "cerrar": True}] if recarga else []) and bool(bot.vigia.avisos) is avisa
    assert fotos.count("22") == (3 if quedan == 0 and prendida else 1 if prendida else 0)


def test_con_la_ventana_de_la_tienda_cerrada_avisa_una_sola_vez(bot, monkeypatch):
    """31/12, 14:14: la tienda estaba publicada con su ventana cerrada y la mirada de cada hora no vio nada ni lo dijo."""
    from auto_m2 import clientes
    cerrada = np.zeros((600, 800, 3), np.uint8)
    t = T.plantilla(next(iter(T.NOMBRES.values())))
    cerrada[230:230 + t.shape[0], 330:330 + t.shape[1]] = t
    ahora = [cerrada]
    monkeypatch.setattr(auto, "load_config", lambda *a, **k: {"tienda": {"recargar": True}})
    monkeypatch.setattr(clientes, "ventanas_del_juego", lambda t: [22])
    monkeypatch.setattr(clientes, "foto", lambda t, h: ahora[0])
    monkeypatch.setattr(bot, "tienda", lambda **k: pytest.fail("no se sabe si está vacía"))
    avisos = []
    monkeypatch.setattr(bot.vigia, "avisar", lambda clave, *a, **k: avisos.append(clave))
    for f, van in ((cerrada, 1), (cerrada, 1), (publicada_con(3), 1), (cerrada, 2)):     # al abrirla y cerrarla de nuevo, vuelve a avisar
        ahora[0] = f
        assert bot._recargar_si_vacia(threading.Event()) is False
        assert avisos == ["tienda_tapada"] * van


def test_otra_palabra_o_un_modo_prendido_se_rechazan(bot, monkeypatch):
    monkeypatch.setattr(bot, "_armar_tienda", lambda *a: pytest.fail("no tenía que arrancar"))
    with pytest.raises(ValueError):
        bot.manejadores_de_control()["tienda"]("si")
    bot.toggle("exp")
    with pytest.raises(Rechazo):
        bot.tienda()


def test_un_problema_se_avisa_y_suelta_el_modo(bot, monkeypatch):
    def falla(*a): raise T.Problema("no encuentro el Paquete en el inventario")
    monkeypatch.setattr(bot, "_armar_tienda", falla)
    bot.vigia.capture = type("C", (), {"capture": staticmethod(lambda: None)})
    bot.tienda()
    clave, texto, grave = _espera(bot)
    assert "Paquete" in texto and grave and bot.active is None


def test_los_numeros_del_precio_no_prenden_modos(bot):
    assert not bot.escribiendo()
    bot._escribir("89", auto.Run(auto.TIENDA, "tienda"))
    assert bot.escribiendo()                               # y por 1 s más: el atajo llega desde otro hilo
    assert auto.usa_el_mouse("tienda") and auto.usa_el_mouse("minar") and not auto.usa_el_mouse("exp")
    assert bot.reanudar("tienda") is False


def test_las_mayusculas_van_con_shift(bot, monkeypatch):
    teclas = []
    monkeypatch.setattr(auto, "key_down", lambda k: teclas.append("+" + k))
    monkeypatch.setattr(auto, "key_up", lambda k: teclas.append("-" + k))
    monkeypatch.setattr(auto, "game_focused", lambda: True)
    monkeypatch.setattr(bot, "_send_keys", True)
    bot._escribir("Ve 8", auto.Run(auto.TIENDA, "tienda"))
    assert teclas == ["+shift", "+v", "-v", "-shift", "+e", "-e", "+space", "-space", "+8", "-8"]


def test_el_cambiador_no_entra_si_no_esta_el_personaje():
    canal = Path(__file__).parent / "fixtures" / "canal"
    serv, pers = (cv2.imread(str(canal / f"{n}.png")) for n in ("servidores", "personajes"))
    clics, t = [], [0.0]
    c = cc.Cambiador(lambda: pers if cc.OK in clics else serv, lambda x, y: clics.append((x, y)), lambda k: None, lambda s: None,
                     lambda s: t.__setitem__(0, t[0] + s), lambda: t[0], antes_de_jugar=lambda: False)
    assert not c.cambiar(1) and "personaje" in c.motivo and cc.JUGAR not in clics


@pytest.mark.parametrize("args, orden", [([], "prueba"), (["--publicar"], "publicar")])
def test_la_consola_pide_prueba_salvo_que_se_diga_publicar(monkeypatch, args, orden):
    pedidos = []
    monkeypatch.setattr(cli, "ordenar", lambda *a: pedidos.append(a) or {"ok": False, "detalle": "x"})
    assert cli.main(args) == 1 and pedidos == [("tienda", orden)]
    assert cli.main(["--publica"]) == 2 and len(pedidos) == 1


# -- llegar al canal 1 con hutchyStore ---------------------------------------------------------------------

CANAL = {p.stem: cv2.imread(str(p)) for p in (Path(__file__).parent / "fixtures" / "canal").glob("*.png")}


def _llegar(bot, monkeypatch, pantallas, cambio=1):
    """`pantallas`: lo que se ve antes de cada clic en Jugar. Devuelve (clics, canales pedidos)."""
    clics, pedidos = [], []

    def cambiar(n, ver, listo, run, personaje):
        pedidos.append((n, personaje is not None))
        return cambio
    monkeypatch.setattr(bot, "_cambiar_canal", cambiar)
    run = auto.Run(auto.TIENDA, "tienda")
    monkeypatch.setattr(run.stop, "wait", lambda s=None: False)
    bot._llegar_a_la_tienda(run, lambda: pantallas[min(clics.count(cc.JUGAR), len(pantallas) - 1)], lambda x, y: clics.append((x, y)))
    return clics, pedidos


CRUZ = (782, 205)            # la captura trae el inventario abierto: lo cierra para leer el canal


def test_en_el_canal_1_solo_cierra_el_inventario(bot, monkeypatch):
    assert _llegar(bot, monkeypatch, [CANAL["mundo_ch1_piso_claro"]]) == ([CRUZ], [])


@pytest.mark.parametrize("pantalla", ["servidores", "mundo_ch5"])
def test_desde_los_canales_u_otro_canal_va_al_1_eligiendo_el_personaje(bot, monkeypatch, pantalla):
    assert _llegar(bot, monkeypatch, [CANAL[pantalla]]) == ([], [(1, True)])


def test_desde_la_seleccion_de_personaje_elige_y_entra(bot, monkeypatch):
    assert _llegar(bot, monkeypatch, [IM["personajes"], CANAL["mundo_ch1_piso_claro"]]) == ([cc.JUGAR, CRUZ], [])


@pytest.mark.parametrize("cambio, dice", [("lleno", "lleno"), (None, "no pude entrar"), (3, "no pude entrar")])
def test_si_no_entra_al_1_no_sigue(bot, monkeypatch, cambio, dice):
    with pytest.raises(T.Problema, match=dice):
        _llegar(bot, monkeypatch, [CANAL["servidores"]], cambio)


def test_en_una_pantalla_desconocida_no_toca_nada(bot, monkeypatch):
    with pytest.raises(T.Problema, match="no reconozco"):
        _llegar(bot, monkeypatch, [np.zeros((600, 800, 3), np.uint8)])
