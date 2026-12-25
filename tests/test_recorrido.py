"""Recorrer los canales buscando una Lágrima (reglas de Mateo, 12/12) y el cambiador rescatado."""
from pathlib import Path

import cv2
import pytest

from core import cambio_canal as cc
from core.minero import MINAR
from core.recorrido import COSECHAR, ESPERAR, RECORRER, Recorrido
from tests.test_minero_camina import CRISTAL, EBANO, LAGRIMA, Templo

DIAMANTE = "Veta de Diamante"
F = Path(__file__).parent / "fixtures" / "canal"
IM = {n: cv2.imread(str(F / f"{n}.png")) for n in ("menu", "servidores", "personajes", "mundo_con_menu", "lleno")}


class Canales:
    """Un templo por canal: `hay[n]` son sus vetas."""

    def __init__(self, monkeypatch, hay, canal=1, falla=()):
        self.hay, self.canal, self.falla, self.viajes = {n: list(hay.get(n, [])) for n in range(1, 7)}, canal, set(falla), []
        j = self.j = Templo(monkeypatch, (161, 849), cambia_canal=True, mirar_canal=1.0)
        j.vetas = self.hay[canal]
        from core.recorrido import Recorrido
        j.m.recorrido, j.m.cambiar = Recorrido(), self.cambiar
        j.m._leer_canal = lambda f: self.canal

    def cambiar(self, n):
        self.viajes.append(n)
        self.j.dormir(35)
        if n in self.falla:
            return None
        self.canal, self.j.vetas = n, self.hay[n]
        return n

    def corre(self, s):
        fin = self.j.t + s
        while self.j.t < fin:
            self.j.m.paso()
            self.j.dormir(0.1)

    def termina(self):
        """La veta que pica se agota."""
        v = self.j.m.veta
        self.hay[self.canal][:] = [o for o in self.hay[self.canal] if (o[0], o[1]) != (v.x, v.y)]
        self.j.entra = ["nada"]


def test_frena_en_el_primer_canal_con_una_lagrima(monkeypatch):
    c = Canales(monkeypatch, {1: [(200, 849, EBANO)], 3: [(200, 849, LAGRIMA)], 5: [(200, 849, LAGRIMA)]})
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=300)
    assert c.viajes == [2, 3] and c.j.m.veta.lagrima       # el Ébano del 1 solo se anotó


def test_sin_lagrimas_va_al_canal_de_la_mejor_y_despues_recorre_de_nuevo(monkeypatch):
    c = Canales(monkeypatch, {2: [(200, 849, EBANO)], 4: [(200, 849, DIAMANTE)], 6: [(200, 849, CRISTAL)]})
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=500)
    assert c.viajes == [2, 3, 4, 5, 6, 2] and c.j.m.veta.tipo == EBANO
    c.corre(5)
    c.termina()
    c.j.hasta(lambda: c.j.m.estado == MINAR and c.j.m.veta.tipo == DIAMANTE, tope=600)
    assert c.viajes[6:] == [3, 4, 5, 6, 1, 4] and "no_puedo_leer_la_posicion" not in c.j.motivos("aviso")


def test_sin_nada_espera_en_el_canal_1_y_sale_cuando_aparecen(monkeypatch):
    c = Canales(monkeypatch, {1: [(190, 870, CRISTAL)]}, canal=4)
    c.corre(500)
    assert c.viajes == [5, 6, 1, 2, 3, 1] and c.j.m.recorrido.fase == ESPERAR     # el Cristal ya estaba: no cuenta
    c.hay[1].append((130, 849, EBANO))
    c.hay[2].append((200, 849, LAGRIMA))
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=200)
    assert c.viajes[6:] == [2] and c.j.m.veta.lagrima      # otra vuelta: primero se busca una Lágrima


def test_despues_de_una_lagrima_mina_lo_que_queda_en_ese_canal(monkeypatch):
    c = Canales(monkeypatch, {2: [(200, 849, LAGRIMA), (216, 846, EBANO)]})
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=300)
    c.corre(3)
    c.termina()
    c.j.hasta(lambda: c.j.m.estado == MINAR and c.j.m.veta.tipo == EBANO, tope=120)
    assert c.viajes == [2]


def test_un_canal_lleno_se_saltea(monkeypatch):
    c = Canales(monkeypatch, {4: [(200, 849, LAGRIMA)]}, falla=(2, 3))
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=400)
    assert c.viajes == [2, 3, 4]


def test_si_no_entra_a_ninguno_avisa_y_termina(monkeypatch):
    c = Canales(monkeypatch, {}, falla=range(1, 7))
    c.j.hasta(lambda: c.j.m.terminado, tope=900)
    assert c.j.m.terminado == "no_pude_cambiar_de_canal"


def test_si_le_pegan_se_queda_y_prueba_mas_tarde(monkeypatch):
    c = Canales(monkeypatch, {2: [(200, 849, LAGRIMA)]})
    real, veces = c.j.m.cambiar, []
    c.j.m.cambiar = lambda n: (veces.append(c.j.t), "golpes")[1] if len(veces) < 2 else real(n)
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=300)
    assert veces[1] - veces[0] >= 20 and c.viajes == [2]


def test_una_que_no_se_pudo_minar_no_se_vuelve_a_anotar():
    r = Recorrido()
    r.fase = COSECHAR
    r.descartar(2, 200, 849, 0.0)
    assert r.leido(2, 1.0, [(8, EBANO, 203, 850)], [(203, 850)]) == 3 and r.notas[2] == []
    assert r._sirve(2, 203, 850, 1300.0) and r._sirve(3, 203, 850, 1.0)


# -- el cambiador, con las pantallas reales ------------------------------------------------------------

def _juego(salta=None, golpes=False):
    est, t = ["mundo"], [0.0]
    sig = {"esc": "menu", cc.SALIR: "servidores", cc.OK: "personajes", cc.JUGAR: "mundo_con_menu"}
    log = []

    def toca(que):
        log.append(que)
        if que in sig and que != salta:
            est[0] = sig[que]
    ver = lambda: IM["servidores"] * 0 if est[0] == "mundo" else IM[est[0]]
    return log, cc.Cambiador(ver, lambda x, y: toca((x, y)), toca, lambda s: None, lambda s: t.__setitem__(0, t[0] + s), lambda: t[0],
                             golpeado=lambda: golpes)


def test_hace_todo_el_camino_hasta_el_canal():
    log, c = _juego()
    assert c.cambiar(4) and log == ["esc", cc.SALIR, (500, 229), cc.OK, cc.JUGAR]


@pytest.mark.parametrize("golpes, dice", [(False, "Elegir Servidor"), (True, "pegando")])
def test_si_no_sale_del_mundo_lo_dice(golpes, dice):
    log, c = _juego(salta=cc.SALIR, golpes=golpes)
    assert not c.cambiar(2) and dice in c.motivo and c.por_golpes is golpes


def test_reconoce_el_canal_lleno():
    assert cc.pantalla(IM["lleno"], "lleno") >= cc.UMBRAL and all(cc.pantalla(IM[n], "lleno") < cc.UMBRAL for n in ("servidores", "personajes", "menu"))


# -- canal lleno (Mateo, 12/12): se saltea esa vuelta y en la siguiente se prueba de nuevo ---------------

def test_el_canal_1_lleno_se_prueba_una_vez_por_vuelta(monkeypatch):
    c = Canales(monkeypatch, {1: [(200, 849, LAGRIMA)], 2: [(200, 849, EBANO)]}, canal=5, falla=(1,))
    c.j.hasta(lambda: c.j.m.estado == MINAR, tope=600)
    assert c.viajes == [6, 1, 2, 3, 4, 2] and c.j.m.veta.tipo == EBANO       # una sola vez el 1, y mina lo mejor del resto
    c.corre(3)
    c.falla.clear()                                                       # se hizo lugar
    c.termina()
    c.j.hasta(lambda: c.j.m.estado == MINAR and c.j.m.veta.lagrima, tope=600)
    assert c.viajes[6:] == [3, 4, 5, 6, 1]


def test_sin_nada_y_el_1_lleno_espera_donde_esta(monkeypatch):
    c = Canales(monkeypatch, {}, canal=4, falla=(1,))
    c.corre(600)
    assert c.viajes == [5, 6, 1, 2, 3] and c.j.m.recorrido.fase == ESPERAR and not c.j.m.terminado


def test_si_se_llena_el_canal_del_que_salio_entra_a_otro(monkeypatch):
    c = Canales(monkeypatch, {}, canal=2, falla=(1,))
    c.j.hasta(lambda: c.viajes and c.viajes[-1] == 6, tope=400)            # queda en el 6; el único que falta es el 1
    c.falla.add(6)
    c.corre(400)
    assert not c.j.m.terminado and c.canal in (2, 3, 4, 5) and c.j.m.canal == c.canal


def _juego_lleno(llenos, pierde=0):
    """Como `_juego`, desde «Elegir Servidor», con canales llenos. El aviso es modal: tapado, los otros clics no hacen nada."""
    e, t = {"p": "servidores", "fila": None, "pierde": pierde}, [0.0]

    def clic(x, y):
        if e["p"] == "lleno":
            if (x, y) == cc.ACEPTAR_LLENO:
                if e["pierde"]:
                    e["pierde"] -= 1
                else:
                    e["p"] = "servidores"
        elif (x, y) == cc.OK:
            e["p"] = "lleno" if e["fila"] in llenos else "personajes"
        elif (x, y) == cc.JUGAR and e["p"] == "personajes":
            e["p"] = "mundo_con_menu"
        elif x == 500:
            e["fila"] = (y - 178) // 17 + 1

    def ver():
        if e["p"] != "lleno":
            return IM[e["p"]]
        f = IM["servidores"].copy()                                       # el aviso va encima de la lista
        x0, y0, x1, y1 = 255, 255, 525, 350
        f[y0:y1, x0:x1] = IM["lleno"][y0:y1, x0:x1]
        return f
    return e, cc.Cambiador(ver, clic, lambda k: None, lambda s: None, lambda s: t.__setitem__(0, t[0] + s), lambda: t[0])


@pytest.mark.parametrize("pierde", [0, 1, 2])
def test_canal_lleno_cierra_el_aviso_y_entra_al_siguiente(pierde):
    e, c = _juego_lleno({1}, pierde)
    assert not c.cambiar(1) and c.lleno and e["p"] == "servidores"
    assert c.cambiar(2) and not c.lleno and e["fila"] == 2


# -- «No se ha podido abrir el cliente» (15/12 03:45): OK y reconectar; a veces entra al 2.º o 3.er intento (Mateo, 18/12) ---

def test_sesion_vencida_corta_y_lo_dice():
    vencida = cv2.imread(str(Path(__file__).parent / "datos" / "sesion_vencida.png"))
    assert cc.pantalla(vencida, "sesion") >= cc.UMBRAL and cc.pantalla(vencida, "lleno") < cc.UMBRAL
    assert all(cc.pantalla(IM[n], "sesion") < cc.UMBRAL for n in IM)
    t, clics = [0.0], []
    c = cc.Cambiador(lambda: IM["servidores"] if not clics else vencida, lambda x, y: clics.append((x, y)), lambda k: None,
                     lambda s: None, lambda s: t.__setitem__(0, t[0] + s), lambda: t[0])
    assert not c.cambiar(3) and c.sesion and not c.lleno and "lanzador" in c.motivo
    assert t[0] < 30 and cc.JUGAR not in clics                       # el aviso no se cierra nunca: no espera los 40 s ni sigue clicando


def _juego_sin_cliente(falla, puesto=False, cancelar=lambda: False):
    """Desde «Elegir Servidor»: los primeros `falla` intentos de conectar sacan el aviso, que es modal."""
    aviso = cv2.imread(str(Path(__file__).parent / "datos" / "sesion_vencida.png"))
    e, t, dice = {"p": "aviso" if puesto else "servidores", "fila": None, "intentos": 0, "oks": 0}, [0.0], []

    def clic(x, y):
        if e["p"] == "aviso":
            if (x, y) == cc.ACEPTAR_LLENO:
                e["p"], e["oks"] = "servidores", e["oks"] + 1
        elif (x, y) == cc.OK:
            e["intentos"] += 1
            e["p"] = "aviso" if e["intentos"] <= falla else "personajes"
        elif (x, y) == cc.JUGAR and e["p"] == "personajes":
            e["p"] = "mundo_con_menu"
        elif x == 500:
            e["fila"] = (y - 178) // 17 + 1
    ver = lambda: aviso if e["p"] == "aviso" else IM[e["p"]]
    return e, dice, cc.Cambiador(ver, clic, lambda k: None, dice.append, lambda s: t.__setitem__(0, t[0] + s), lambda: t[0], cancelar)


@pytest.mark.parametrize("falla", [0, 1, 2])
def test_no_se_pudo_abrir_el_cliente_le_da_ok_y_vuelve_a_conectar(falla):
    e, dice, c = _juego_sin_cliente(falla)
    assert c.cambiar(3) and not c.sesion and e["p"] == "mundo_con_menu"
    assert e["intentos"] == falla + 1 and e["oks"] == falla and e["fila"] == 3       # siempre al canal pedido
    assert any(f"conectó en el intento {falla + 1}" in d for d in dice) is (falla > 0)


def test_al_tercer_aviso_seguido_no_insiste_mas():
    e, _, c = _juego_sin_cliente(99)
    assert not c.cambiar(3) and c.sesion and e["intentos"] == 3 and "lanzador" in c.motivo


def test_si_el_aviso_ya_estaba_puesto_lo_cierra_y_entra():
    e, _, c = _juego_sin_cliente(0, puesto=True)
    assert c.cambiar(2) and e["oks"] == 1 and e["intentos"] == 1


def test_si_lo_frenan_con_el_aviso_no_reintenta():
    e = {}
    e, _, c = _juego_sin_cliente(99, cancelar=lambda: bool(e) and e["intentos"] >= 1)
    assert not c.cambiar(3) and e["intentos"] == 1


def test_si_la_que_iba_a_cosechar_ya_no_esta_va_a_la_siguiente_anotada():
    # 15/12 06:55: vuelta entera, Ébano en CH1 y Diamante en CH4; al llegar al 1 el Ébano ya no estaba y se daba otra vuelta
    r = Recorrido()
    vistos = {1: [(3.0, "Ébano", 113, 818)], 4: [(2.0, "Diamante", 139, 805)]}
    destino = None
    for c in (6, 1, 2, 3, 4, 5):
        destino = r.leido(c, 10.0, vistos.get(c, []), [])
    assert destino == 1 and r.fase == COSECHAR
    assert r.leido(1, 60.0, [], []) == 4 and r.fase == COSECHAR          # sin picar nada: a la siguiente, sin otra vuelta
    r.picando()
    assert r.leido(4, 600.0, [], []) == 5 and r.fase == RECORRER          # minó y se terminó: otra vuelta


def test_si_la_lagrima_que_corto_la_vuelta_ya_no_esta_sigue_la_vuelta():
    r = Recorrido()
    r.leido(1, 0.0, [(2.0, "Diamante", 139, 805)], [])
    r.eligio_lagrima()                                                     # Lágrima en el 2: se deja de recorrer
    assert r.leido(2, 30.0, [], []) == 3 and r.fase == RECORRER           # se fue: faltan canales por ver


def test_si_lo_frenan_despues_de_salir_termina_de_entrar():
    # 15/12 09:05: Frenar desde el celular justo al salir dejó al personaje en «Elegir Servidor» y el vigía avisó desconexión
    log, c = _juego()
    frenado = [False]
    c._clic = lambda x, y, real=c._clic: (real(x, y), frenado.__setitem__(0, frenado[0] or (x, y) == cc.SALIR))
    c.cancelar = lambda: frenado[0]
    assert c.cambiar(4) and log == ["esc", cc.SALIR, (500, 229), cc.OK, cc.JUGAR] and not c.cancelado


def test_si_lo_frenan_antes_de_salir_no_sale():
    log, c = _juego()
    c._tecla = lambda k, real=c._tecla: (real(k), setattr(c, "cancelar", lambda: True))
    assert not c.cambiar(4) and c.cancelado and cc.SALIR not in log


def test_recorrer_canales_viene_prendido():
    """Mateo, 25/12: un config.json sin `cambia_canal` no puede dejar al bot minando lo primero que ve en un solo canal."""
    from core.minero import Config
    assert Config().cambia_canal
