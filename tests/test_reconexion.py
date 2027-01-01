"""Se corta la conexión mientras mina (Mateo, 18/12): vuelve a entrar al mismo canal y sigue minando."""
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from auto_m2 import automatizador as auto
from auto_m2 import vigia as v
from core import cambio_canal as cc

F = Path(__file__).parent
IM = {p.stem: cv2.imread(str(p)) for p in (F / "fixtures" / "canal").glob("*.png")}
IM["aviso"] = cv2.imread(str(F / "datos" / "sesion_vencida.png"))
MUNDO = IM["mundo_ch1_piso_claro"]


class Juego:
    """«Elegir Servidor» tras la desconexión. `salidas`: qué pasa con cada OK («personajes», «aviso», «conectando», «lleno»)."""

    def __init__(self, *salidas):
        self.p, self.salidas, self.canales, self.fila = "servidores", list(salidas), [], None

    def foto(self):
        if self.p == "lleno":
            f = IM["servidores"].copy()
            f[255:350, 255:525] = IM["lleno"][255:350, 255:525]
            return f
        return MUNDO if self.p == "mundo" else IM[self.p]

    def clic(self, x, y):
        if self.p in ("aviso", "conectando", "lleno"):
            if (x, y) == cc.ACEPTAR_LLENO:
                self.p = "servidores"
        elif (x, y) == cc.JUGAR and self.p == "personajes":
            self.p = "mundo"
        elif (x, y) == cc.OK:
            self.canales.append(self.fila)
            self.p = self.salidas.pop(0) if self.salidas else "personajes"
        elif x == 500:
            self.fila = (y - 178) // 17 + 1
        return True


class Vigia:
    cambiando_canal = False

    def __init__(self, juego):
        self.avisos = []
        self.capture = type("C", (), {"capture": staticmethod(juego.foto)})

    def avisar(self, clave, texto, **k): self.avisos.append(texto)
    def usuario_activo(self): return False
    def reviver(self): return type("R", (), {"traer_juego": staticmethod(lambda: True)})


def _bot(monkeypatch, juego, canal=5):
    monkeypatch.setattr(auto, "GAME_WINDOW", "")
    monkeypatch.setattr(auto, "_ultimo_canal", lambda: canal)
    b = auto.Bot(send_keys=False, vigia=Vigia(juego))
    b.prendidos = []
    monkeypatch.setattr(b, "toggle", b.prendidos.append)
    monkeypatch.setattr(b, "_clic_menu", juego.clic)
    return b


def _corre(b, canal=5, frena_en=None, modo="minar"):
    """El bucle sin esperas de verdad. `frena_en`: en qué espera larga lo frenan."""
    run, largas = auto.Run(auto.RECONECTAR, "reconectar"), []
    b._run, b.vigia.cambiando_canal = run, True

    def wait(s=None):
        if s in auto.ESPERAS_RECONEXION:
            largas.append(s)
            if len(largas) == frena_en:
                run.stop.set()
        return run.stop.is_set()
    run.stop.wait = wait
    t = [0.0]
    real = cc.Cambiador

    def cambiador(ver, clic, tecla, avisar, dormir, **k):
        return real(ver, clic, tecla, avisar, lambda s: t.__setitem__(0, t[0] + s), lambda: t[0], **k)
    cc.Cambiador = cambiador
    try:
        b._reconectar_loop(run, modo, canal)
    finally:
        cc.Cambiador = real
    assert b.vigia.cambiando_canal is False and b.active is None
    return largas


def test_entra_al_mismo_canal_y_sigue_minando(monkeypatch):
    j = Juego()
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5] and j.canales == [5] and b.prendidos == ["minar"]
    assert "Me reconecté (CH5)" in b.vigia.avisos[-1]


def test_con_el_canal_lleno_entra_a_otro(monkeypatch):
    j = Juego("lleno")
    b = _bot(monkeypatch, j)
    _corre(b)
    assert j.canales == [5, 1] and b.prendidos == ["minar"]


def test_una_conexion_colgada_se_cancela_y_se_reintenta_mas_tarde(monkeypatch):
    assert cc.pantalla(IM["conectando"], "cancelar") >= 0.95
    assert all(cc.pantalla(IM[n], "cancelar") < cc.UMBRAL for n in IM if n != "conectando")
    j = Juego("conectando", "conectando")
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5, 30, 60] and j.canales == [5, 5, 5] and b.prendidos == ["minar"]


def test_el_aviso_del_lanzador_tres_veces_corta_y_avisa(monkeypatch):
    j = Juego(*["aviso"] * 9)
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5] and j.canales == [5] * 3 and b.prendidos == []
    assert "No pude reconectar" in b.vigia.avisos[-1] and "lanzador" in b.vigia.avisos[-1]


def test_sin_internet_insiste_dos_horas_y_avisa(monkeypatch):
    b = _bot(monkeypatch, Juego(*["conectando"] * 40))
    assert _corre(b) == list(auto.ESPERAS_RECONEXION) and b.prendidos == [] and "No pude" in b.vigia.avisos[-1]
    assert len([a for a in b.vigia.avisos if "cada 10 minutos" in a]) == 1 and sum(auto.ESPERAS_RECONEXION) >= 7200


def test_el_recolector_de_banderolas_insiste_un_dia_entero(monkeypatch):
    b = _bot(monkeypatch, Juego(*["conectando"] * 40))
    assert len(_corre(b, modo="banderolas")) == 41 and b.prendidos == ["banderolas"]
    assert sum(auto.ESPERAS_BANDEROLAS) >= 24 * 3600 and any("hasta 24 horas" in a for a in b.vigia.avisos)


def test_si_internet_vuelve_en_la_etapa_lenta_sigue(monkeypatch):
    b = _bot(monkeypatch, Juego(*["conectando"] * 7))
    assert _corre(b)[-1] == 600 and b.prendidos == ["minar"]


def test_si_lo_frenan_no_vuelve_a_entrar(monkeypatch):
    j = Juego("conectando")
    b = _bot(monkeypatch, j)
    _corre(b, frena_en=2)
    assert j.canales == [5] and b.prendidos == [] and b.vigia.avisos == []


def test_si_ya_entraron_a_mano_no_toca_nada(monkeypatch):
    j = Juego()
    j.p = "mundo"
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5] and j.canales == [] and b.prendidos == []


def test_demasiadas_desconexiones_en_una_hora_no_insiste(monkeypatch):
    b = _bot(monkeypatch, Juego())
    b._reconexiones = [time.time()] * auto.RECONEXIONES_POR_HORA
    assert b.reconectar("minar") is False and b.active is None and "no reconecto más" in b.vigia.avisos[-1]


@pytest.mark.parametrize("modo, reconecta", [("minar", ["minar"]), ("exp", ["exp"]), ("pesca", ["pesca"]), ("puzzle", ["puzzle"]),
                                             ("tienda", []), (None, [])])
def test_el_vigia_reconecta_todos_los_modos(monkeypatch, modo, reconecta):
    class Det:
        def process_frame(self, frame, now, cb): cb({"id": "desconexion_menu"}, 1.0, frame)

    class Bot:
        active_id, active, pedidos = modo, modo, []
        def stop(self): self.active = self.active_id = None
        def reconectar(self, m): self.pedidos.append(m)
    b = Bot()
    b.pedidos = []
    vg = v.Vigia({}, bot=b, detector=Det(), clock=lambda: 0.0)
    for n in ("guardar_captura", "avisar"):
        monkeypatch.setattr(vg, n, lambda *a, **k: None)
    monkeypatch.setattr("core.scale.read_exp", lambda f: None)
    vg.procesar(np.zeros((600, 800, 3), np.uint8))
    assert b.pedidos == reconecta


def _afuera(monkeypatch, juego):
    b = _bot(monkeypatch, juego)
    b.pedidos, b.paradas = [], []
    monkeypatch.setattr(b, "reconectar", lambda m: b.pedidos.append(m))
    monkeypatch.setattr(b, "parar", lambda c: b.paradas.append(c))
    monkeypatch.setattr(auto, "registrar_parada", lambda *a, **k: None)
    return b


@pytest.mark.parametrize("pantalla, reconecta", [("servidores", True), ("personajes", True), ("lleno", True), ("mundo", False)])
def test_si_el_modo_se_da_cuenta_antes_que_el_vigia_tambien_reconecta(monkeypatch, pantalla, reconecta):
    j = Juego()
    j.p = pantalla
    b = _afuera(monkeypatch, j)
    run = b._run = auto.Run(auto.MODES["pesca"], "pesca")
    b._cortar(run, "3 lanzamientos sin ventana")
    assert (b.pedidos, b.paradas) == ((["pesca"], []) if reconecta else ([], ["3 lanzamientos sin ventana"]))
    run.stop.set()
    b._cortar(run, "otra")
    assert len(b.pedidos) + len(b.paradas) == 1               # ya frenado: nada


def _vuelve(monkeypatch, corte, desde, modo="pesca"):
    b = _bot(monkeypatch, Juego())
    b._pesca_desde, abierto, teclas = desde, [False], []
    monkeypatch.setattr("core.ventanas.abierta", lambda f, n: abierto[0])
    monkeypatch.setattr(b, "tocar", lambda k: (teclas.append(k), abierto.__setitem__(0, len(teclas) >= 2)))
    monkeypatch.setattr(auto, "load_config", lambda: {"pesca": {"corte_a_baules": corte}})
    parado = type("E", (), {"wait": lambda self, s: False})()
    return b._al_volver(modo, parado), teclas


def test_al_volver_abre_el_inventario_y_respeta_la_hora_de_corte(monkeypatch):
    ahora = time.time()
    hace = time.strftime("%Y-%m-%d %H:%M", time.localtime(ahora - 120))
    assert _vuelve(monkeypatch, "", ahora - 900) == ("pesca", ["i", "i"])          # la primera I no la tomó
    assert _vuelve(monkeypatch, hace, ahora - 900)[0] == "puzzle"                  # la hora pasó mientras estaba afuera
    assert _vuelve(monkeypatch, "", ahora, "puzzle") == ("puzzle", ["i", "i"])
    assert _vuelve(monkeypatch, hace, ahora - 900, "exp") == ("exp", [])


def test_quedar_en_seleccionar_personaje_vale_como_desconexion():
    class Bot:
        active = "Autocaza"
    reloj, vistos = [0.0], []
    vg = v.Vigia({}, bot=Bot(), clock=lambda: reloj[0])
    def mira(im):
        reloj[0] += 2.5
        vg._mirar_si_quedo_afuera(im, reloj[0], lambda ev, *_: vistos.append(ev["id"]))
    mira(IM["personajes"]); mira(MUNDO); mira(IM["personajes"])
    assert vistos == []
    mira(IM["personajes"])
    assert vistos == ["desconexion_menu"]
    vg.cambiando_canal = True
    for _ in range(4):
        mira(IM["personajes"])
    assert len(vistos) == 1


# -- un cartel que el bot no conoce («tu cuenta está desconectada», Mateo, 28/12) -----

def _cartel(fondo="servidores"):
    """Un cartel con otro texto: el marco y el botón del juego, sin las letras del que ya se conoce."""
    f = IM[fondo].copy()
    f[250:350, 262:538] = IM["aviso"][250:350, 262:538]
    f[270:302, 275:525] = IM["aviso"][303:308, 275:525].mean(axis=(0, 1)).astype(np.uint8)
    return f


IM["cartel"] = _cartel()


def test_reconoce_cualquier_cartel_por_su_boton_ok():
    assert all(cc.pantalla(IM["cartel"], n) < cc.UMBRAL for n in ("lleno", "sesion", "cancelar"))
    assert cc.boton_ok(IM["cartel"]) == (400, 321) and cc.boton_ok(IM["aviso"]) == (400, 321)
    for n in IM:
        if n not in ("cartel", "aviso", "lleno"):
            assert cc.boton_ok(IM[n]) is None, n


class ConCartel(Juego):
    """El cartel desconocido sale al dar OK; hay que cerrarlo o los clics siguientes no hacen nada."""

    def clic(self, x, y):
        if self.p == "cartel":
            if abs(x - 400) <= 3 and abs(y - 321) <= 3:
                self.p = "servidores"
            return True
        return super().clic(x, y)


def test_le_da_ok_y_vuelve_a_probar_hasta_que_entra(monkeypatch):
    j = ConCartel("cartel", "cartel")
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5] and j.canales == [5, 5, 5] and b.prendidos == ["minar"]


def test_si_el_cartel_sigue_saliendo_espera_y_no_abandona(monkeypatch):
    j = ConCartel(*["cartel"] * 7)
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5, 30, 60] and len(j.canales) == 8 and b.prendidos == ["minar"]


def test_si_el_cartel_ya_estaba_puesto_lo_cierra_antes_de_entrar(monkeypatch):
    j = ConCartel()
    j.p = "cartel"
    b = _bot(monkeypatch, j)
    assert _corre(b) == [5] and j.canales == [5] and b.prendidos == ["minar"]


def test_guarda_la_captura_del_cartel_que_no_conoce(monkeypatch):
    b = _bot(monkeypatch, ConCartel("cartel"))
    guardadas = []
    b.vigia.guardar_captura = lambda f, nombre: guardadas.append(nombre)
    _corre(b)
    assert guardadas == ["cartel_al_entrar"]


def test_al_volver_a_la_autocaza_espera_a_que_cargue_el_juego(monkeypatch):
    b, esperas = _bot(monkeypatch, Juego()), []
    parado = type("E", (), {"wait": lambda self, s: esperas.append(s) or False})()
    assert b._al_volver("exp", parado) == "exp" and sum(esperas) >= 3
