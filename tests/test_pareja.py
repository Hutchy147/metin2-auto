"""Minar con dos cuentas (Mateo, 28/12): el turno del mouse, el tablero y la segunda cuenta."""
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from core.tablero import VIGENCIA, Tablero
from core.turno import Turno

RAIZ = Path(__file__).resolve().parent.parent
LAGRIMA = "Veta de Lágrima de Cielo"


# -- turno ------------------------------------------------------------------------------------------

def test_solo_una_cuenta_tiene_el_turno(tmp_path):
    a, b = Turno(str(tmp_path), "a"), Turno(str(tmp_path), "b")
    assert a.tomar() and a.tengo
    tope = time.monotonic() + 0.3
    assert not b.tomar(lambda: time.monotonic() > tope) and not b.tengo
    a.soltar()
    assert b.tomar()
    b.soltar()


def test_la_pocion_usa_el_turno_del_minero_y_no_se_lo_suelta(tmp_path):
    a, b = Turno(str(tmp_path), "a"), Turno(str(tmp_path), "b")
    a.tomar()
    with a.prestado() as ok:
        assert ok
    assert a.tengo and not b._trabar()                      # sigue siendo del minero
    with a.prestado():
        a.soltar()                                          # el minero empieza a picar justo mientras aprieta la poción
        assert not b._trabar()
    assert b.tomar()
    b.soltar()


def test_no_toma_el_turno_si_estas_en_otra_cosa_ni_si_no_pudo_traer_la_ventana(tmp_path):
    mira, trajo = {"puede": False}, {"si": False}
    a = Turno(str(tmp_path), "a", puede=lambda: mira["puede"], al_tomar=lambda: trajo["si"])
    b = Turno(str(tmp_path), "b")
    for prende in (lambda: None, lambda: mira.update(puede=True)):
        prende()
        tope = time.monotonic() + 0.2
        assert not a.tomar(lambda: time.monotonic() > tope)
        assert b.tomar()                                    # nunca lo dejó trabado
        b.soltar()
    trajo["si"] = True
    assert a.tomar()
    a.soltar()


def test_ceder_deja_pasar_a_la_que_espera_y_lo_recupera(tmp_path):
    a, b, paso = Turno(str(tmp_path), "a"), Turno(str(tmp_path), "b"), []
    a.tomar()
    assert not a.ceder(minimo=0)                            # nadie espera: ni lo suelta

    def otra():
        b.tomar()
        paso.append("b")
        time.sleep(0.1)
        b.soltar()
    h = threading.Thread(target=otra)
    h.start()
    while not a.otra_espera():
        time.sleep(0.01)
    assert not a.ceder(minimo=60)                           # recién lo agarró
    assert a.ceder(minimo=0) and paso == ["b"] and a.tengo
    h.join()
    a.soltar()


def test_si_el_otro_bot_se_muere_el_turno_queda_libre(tmp_path):
    codigo = (f"import sys,time; sys.path.insert(0, {str(RAIZ)!r}); from core.turno import Turno; "
              f"Turno({str(tmp_path)!r}, 'b').tomar(); print('ya', flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "ya"
        a = Turno(str(tmp_path), "a")
        assert not a._trabar()
    finally:
        p.kill()
        p.wait()
    tope = time.monotonic() + 5
    assert a.tomar(lambda: time.monotonic() > tope)
    a.soltar()


# -- tablero ----------------------------------------------------------------------------------------

def test_tablero_anota_cierra_y_vence(tmp_path):
    t = [1000.0]
    a, b = Tablero(str(tmp_path), lambda: t[0]), Tablero(str(tmp_path), lambda: t[0])
    assert b.vigente() is None
    n = a.publicar(4, 170, 850, LAGRIMA)
    assert (b.vigente()["id"], b.vigente()["canal"], b.vigente()["x"]) == (n, 4, 170)
    a.cerrar(n - 1)
    assert b.vigente()                                      # era otra
    a.cerrar(n)
    assert b.vigente() is None
    assert a.publicar(4, 170, 850, LAGRIMA) == n + 1        # agotada: en el mismo lugar es otra veta
    t[0] += VIGENCIA + 1
    assert b.vigente() is None


def test_la_misma_veta_dejada_un_rato_conserva_el_numero(tmp_path):
    a = Tablero(str(tmp_path))
    n = a.publicar(4, 170, 850, LAGRIMA)
    a.cerrar(n, agotada=False)
    assert a.publicar(4, 172, 851, LAGRIMA) == n and a.vigente()
    assert a.publicar(5, 172, 851, LAGRIMA) == n + 1


# -- el minero con dos cuentas ------------------------------------------------------------------------

class TurnoFalso:
    """Un turno que el test da y quita."""

    def __init__(self):
        self.tengo, self.libre, self.espera, self.esperado, self.cedidas, self.minimos = False, True, False, 0.0, 0, []

    def tomar(self, parado=lambda: False):
        self.tengo = self.libre
        return self.tengo

    def soltar(self):
        self.tengo = False

    def otra_espera(self):
        return self.espera

    def ceder(self, parado=lambda: False, minimo=3.0):
        self.minimos.append(minimo)
        if not self.espera:
            return False
        self.cedidas, self.espera = self.cedidas + 1, False
        return True


def minero(turno, objetivo=None, **k):
    from tests.test_minero import Juego

    class J(Juego):
        def _caminar_al_medio(self, f):
            assert objetivo is None, "la segunda no va al punto medio"
            super()._caminar_al_medio(f)
    j = J((505, 500, LAGRIMA), **k)
    j.teclas, j.homes = [], 0
    j.turno, j.objetivo = turno, objetivo
    j._tecla = lambda t: j.teclas.append((j.estado, turno.tengo))

    def a_casa(*_):
        j.homes += 1
    j._mouse_a_casa = a_casa
    return j


def test_picando_suelta_el_mouse_y_no_aprieta_nada():
    from core.minero import MINAR
    t = TurnoFalso()
    j = minero(t).hasta(MINAR)
    j.pasos(0.2)
    assert not t.tengo
    j.teclas.clear()
    j.pasos(15)
    assert j.teclas == [] and j.estado == MINAR


def test_al_terminar_el_intento_vuelve_a_pedir_el_mouse_y_pica_de_nuevo():
    from core.minero import MINAR, PICAR
    t = TurnoFalso()
    j = minero(t).minando()
    clics, t.libre = len(j.clics), False                    # lo tiene la otra cuenta
    j.pasos(3, "satisfactoria", "puntos")
    assert j.estado == PICAR and len(j.clics) == clics      # sin turno no toca nada
    t.libre = True
    j.hasta(MINAR)
    assert len(j.clics) == clics + 1 and all(tiene for _, tiene in j.teclas)


def test_al_lado_de_la_veta_retiene_mas_que_buscando():
    """Buscando no hay apuro: si la otra terminó de picar y está quieta, el mouse es para ella (Mateo, 28/12)."""
    t = TurnoFalso()
    j = minero(t)
    j.puntos = []
    j.pasos(3)
    assert set(t.minimos) == {j.cfg.ceder_buscando}
    t.minimos.clear()
    j.puntos, j.roca = [(505, 500, LAGRIMA)], None
    j.pasos(3)
    assert j.cfg.ceder_picando in t.minimos and j.cfg.ceder_buscando < j.cfg.ceder_picando


class TurnoPeleado(TurnoFalso):
    """La otra cuenta lo está esperando siempre."""

    def __init__(self):
        super().__init__()
        self.reloj, self.desde, self.vueltas = lambda: 0.0, 0.0, 0

    def otra_espera(self):
        return True

    def tomar(self, parado=lambda: False):
        if not self.tengo:
            self.tengo, self.desde, self.vueltas = True, self.reloj(), self.vueltas + 1
        return True

    def ceder(self, parado=lambda: False, minimo=3.0):
        if self.reloj() - self.desde < minimo:
            return False
        self.desde, self.vueltas = self.reloj(), self.vueltas + 1
        return True


def peleado(objetivo=None):
    """Un minero al que ya se le agotó la veta, con cuadros que tardan medio segundo, como los de verdad."""
    t = TurnoPeleado()
    j = minero(t, objetivo=objetivo)
    t.reloj = lambda: j.t
    j.ver = lambda: j._pasar(0.5)
    a_casa = j._mouse_a_casa
    j._mouse_a_casa = lambda: (a_casa(), j._pasar(0.3))
    j.puntos = []
    j.vetas = []
    return j, t


def test_sin_veta_y_las_dos_pidiendo_el_mouse_la_lider_sigue_su_camino():
    """28/12 11:56:38: se agotó la Lágrima y las dos se pasaron el mouse más de un minuto sin hacer nada."""
    j, _t = peleado()
    j.pasos(20)
    assert j.caminatas >= 5


def test_la_segunda_sin_nada_que_hacer_no_pide_el_mouse_y_termina():
    j, t = peleado(objetivo=(505, 500, LAGRIMA))
    j.pasos(5)
    assert not t.tengo and t.vueltas <= 2
    j.pasos(j.cfg.sin_nada + 3)
    assert j.terminado == "sin_vetas" and t.vueltas <= 2


def test_cada_cuenta_se_para_de_su_lado():
    assert minero(TurnoFalso())._lado == 0
    j = minero(TurnoFalso(), objetivo=(505, 500, LAGRIMA))
    j._nueva_veta(None)
    assert j._lado == 1


def test_despues_de_ceder_vuelve_a_la_flecha_del_minimapa():
    t = TurnoFalso()
    j = minero(t)
    j.puntos = []
    j.pasos(2)
    antes, t.espera = j.homes, True
    j.pasos(0.2)
    assert t.cedidas == 1 and j.homes == antes + 1


def test_la_lider_avisa_que_veta_pica_y_cuando_la_deja():
    from core.minero import MINAR
    j, visto = minero(TurnoFalso()), []
    j.al_picar, j.al_dejar = lambda v: visto.append(("pica", v.x)), lambda v, motivo: visto.append((motivo, v.x))
    j.hasta(MINAR)
    assert visto == [("pica", 505)]                         # recién cuando pica, no al elegirla
    j.puntos = []
    j.pasos(1, "nada")
    assert visto[-1] == ("agotada", 505)


def test_la_segunda_termina_cuando_se_agota_su_veta():
    from core.minero import MINAR
    j = minero(TurnoFalso(), objetivo=(505, 500, LAGRIMA)).hasta(MINAR)
    j.puntos = []
    j.pasos(1, "nada")
    assert j.terminado is None                              # un rato, por si aparece otra
    j.pasos(j.cfg.sin_nada + 1)
    assert j.terminado == "sin_vetas"


def test_la_segunda_arranca_sabiendo_a_que_veta_va():
    from core.minero import IR, Minero
    j = Minero(ver=lambda: None, clic=lambda x, y: None, clic_der=lambda x, y: None, tecla=lambda k: None, parado=lambda: False,
               objetivo=(170, 850, LAGRIMA))
    j.posicion = (160, 800)
    assert [(v.x, v.y, v.lagrima) for v in j.vetas] == [(170, 850, True)]
    j._en_buscar(None)
    assert j.estado == IR and j.veta.x == 170


def test_dos_mineros_con_el_turno_de_verdad_pican_los_dos(tmp_path):
    """Los dos a la vez, cada uno en su hilo: el mouse nunca lo usan los dos y ninguno queda parado."""
    from core import minero as m
    en_uso, choques, picaron = [], [], {"a": 0, "b": 0}
    fin = time.monotonic() + 12

    def correr(nombre):
        turno = Turno(str(tmp_path), nombre)
        j = minero(turno, ceder_picando=0.2, ceder_buscando=0.05, sin_resultado=999)
        j.dormir = lambda s: time.sleep(min(s, 0.3) / 20)

        def clic(x, y):
            if en_uso or not turno.tengo:
                choques.append(nombre)
            en_uso.append(nombre)
            time.sleep(0.01)
            en_uso.remove(nombre)
        j._clic, j.reloj, j.parado = clic, lambda: time.monotonic() * 20, lambda: time.monotonic() > fin
        while not j.parado() and picaron[nombre] < 8:
            j.paso()
            if j.estado == m.MINAR and j.reloj() - j._ultimo_clic > 10:
                picaron[nombre] += 1
                j.entra = ["puntos"]
            j.dormir(0.1)
        turno.soltar()
    hilos = [threading.Thread(target=correr, args=(n,)) for n in ("a", "b")]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(20)
    assert not choques and picaron == {"a": 8, "b": 8}


# -- la ventana y el proceso de la segunda --------------------------------------------------------------

@pytest.fixture
def ventanas(monkeypatch):
    """hwnd -> (monitor, lo que se ve)."""
    from auto_m2 import clientes, pareja
    from core import windows
    v = {}
    monkeypatch.setattr(clientes, "ventanas_del_juego", lambda t: list(v))
    monkeypatch.setattr(clientes, "_monitor", lambda r: r["monitor"])
    monkeypatch.setattr(clientes, "que_se_ve", lambda f: {"titulo": f})
    monkeypatch.setattr(windows, "client_rect", lambda h: {"monitor": v[h][0], "h": h} if h in v else None)
    monkeypatch.setattr(windows, "visible_fraction", lambda h, r: 1.0)
    return v, lambda mia=1, **k: pareja.buscar_segunda(mia, "metin2", capturar=lambda r: v[r["h"]][1], **k)


def test_la_tienda_nunca_es_la_segunda(ventanas):
    v, buscar = ventanas
    v.update({1: (1, "En el juego"), 2: (1, "Tienda abierta"), 3: (2, "En el juego"), 4: (1, "Eligiendo canal")})
    assert buscar() is None                                 # publicada, en el otro monitor, o afuera: ninguna es segura
    v[5] = (1, "En el juego")
    assert buscar() == 5
    assert buscar(tienda=[5]) is None
    v[6] = (1, "En el juego")
    assert buscar() is None                                 # dos posibles: no adivina


def test_recuerda_la_ventana_solo_si_es_el_mismo_proceso(monkeypatch, tmp_path):
    from auto_m2 import pareja
    from core import windows
    pid = {"n": 77}
    monkeypatch.setattr(windows, "window_pid", lambda h: pid["n"])
    monkeypatch.setattr(windows, "existe", lambda h: True)
    assert pareja.recordada(str(tmp_path)) is None
    pareja.recordar(5, str(tmp_path))
    assert pareja.recordada(str(tmp_path)) == 5
    pid["n"] = 78
    assert pareja.recordada(str(tmp_path)) is None


def test_el_proceso_se_abre_una_vez_y_despues_solo_recibe_ordenes(tmp_path):
    import json

    from auto_m2.pareja import Proceso
    abiertos = []

    class P:
        def __init__(self, *a, env, **k):
            abiertos.append(env)

        def poll(self):
            return None
    p = Proceso(str(tmp_path), abrir=P)
    p.apagar()
    assert not (tmp_path / "orden.json").exists()           # sin proceso no hay a quién apagar
    p.prender(5, 1)
    p.prender(5, 1)
    assert len(abiertos) == 1 and (abiertos[0]["M2_HWND"], abiertos[0]["M2_PAREJA"], abiertos[0]["M2_ROL"]) == ("5", "1", "segunda")
    p.apagar()
    assert json.loads((tmp_path / "orden.json").read_text(encoding="utf-8"))["cmd"] == "apagar"


def test_el_turno_no_te_saca_la_ventana_si_estas_en_otra_cosa(monkeypatch, tmp_path):
    from auto_m2.pareja import Pareja
    from core import windows
    adelante, trajo = {"h": 99}, []
    monkeypatch.setattr(windows, "foreground_hwnd", lambda: adelante["h"])
    monkeypatch.setattr(windows, "bring_to_front", lambda h: (trajo.append(h), adelante.update(h=h)))
    p = Pareja("lider", lambda: 1, 2, str(tmp_path))
    tope = time.monotonic() + 0.2
    assert not p.turno.tomar(lambda: time.monotonic() > tope) and trajo == []
    adelante["h"] = 2                                       # la otra cuenta: ahí sí
    assert p.turno.tomar() and trajo == [1]
    p.turno.soltar()


# -- el bucle de la segunda -------------------------------------------------------------------------------

def segunda(monkeypatch, tmp_path, entra=lambda n: n):
    """Un Bot de la segunda cuenta con el juego de mentira. Devuelve (bot, corrida, tablero, qué hizo)."""
    from types import SimpleNamespace

    from auto_m2 import automatizador as auto
    from auto_m2.pareja import Pareja
    from core import cambio_canal, canal
    juego, hizo = {"canal": 2}, []                          # canal None: en «Elegir Servidor»
    monkeypatch.setattr(cambio_canal, "es_mundo", lambda f, *a: juego["canal"] is not None)
    monkeypatch.setattr(canal, "leer_canal", lambda f, *a: juego["canal"])
    vig = SimpleNamespace(capture=SimpleNamespace(capture=lambda: "cuadro"), cambiando_canal=False, avisos=[])
    vig.avisar = lambda clave, texto, **k: vig.avisos.append(texto)
    bot = auto.Bot(send_keys=False)
    bot.vigia, bot.pareja = vig, Pareja("segunda", lambda: 2, 1, str(tmp_path))
    monkeypatch.setattr(bot.pareja, "adelante", lambda: True)
    run = bot._run = auto.Run(auto.MODES["minar"], "minar")

    def cambiar(n, *a):
        hizo.append(("canal", n))
        r = 0 if n == 0 else entra(n)
        juego["canal"] = None if n == 0 or not isinstance(r, int) else r
        return r

    def minar(run_, objetivo=None):
        assert not vig.cambiando_canal                      # adentro, el vigía tiene que mirar todo
        hizo.append(("mina", objetivo[:2]))
        return "sin_vetas"
    monkeypatch.setattr(bot, "_cambiar_canal", cambiar)
    monkeypatch.setattr(bot, "_mineria_loop", minar)
    esperar = run.stop.wait
    monkeypatch.setattr(run.stop, "wait", lambda s=None: esperar(0.01))
    h = threading.Thread(target=bot._segunda_loop, args=(run,), daemon=True)
    return SimpleNamespace(bot=bot, run=run, vig=vig, hizo=hizo, tablero=bot.pareja.tablero, hilo=h)


def hasta(que, tope=5.0):
    fin = time.monotonic() + tope
    while not que():
        assert time.monotonic() < fin
        time.sleep(0.01)


def test_la_segunda_espera_afuera_y_va_a_la_veta_de_la_lider(monkeypatch, tmp_path):
    s = segunda(monkeypatch, tmp_path)
    s.hilo.start()
    hasta(lambda: s.hizo == [("canal", 0)])                 # sin veta anotada, a «Elegir Servidor»
    hasta(lambda: s.vig.cambiando_canal)                    # y el vigía sabe que está ahí a propósito
    s.tablero.publicar(4, 170, 850, LAGRIMA)
    hasta(lambda: len(s.hizo) == 3)
    time.sleep(0.2)
    assert s.hizo == [("canal", 0), ("canal", 4), ("mina", (170, 850))]      # esa veta ya la hizo: no vuelve
    s.tablero.publicar(4, 200, 700, LAGRIMA)                # otra en el mismo canal: va directo, sin salir
    hasta(lambda: len(s.hizo) == 4)
    assert s.hizo[-1] == ("mina", (200, 700))
    s.run.stop.set()
    s.hilo.join(3)
    assert not s.hilo.is_alive()


def test_canal_lleno_prueba_tres_veces_y_espera_la_proxima(monkeypatch, tmp_path):
    s = segunda(monkeypatch, tmp_path, entra=lambda n: "lleno")
    s.tablero.publicar(4, 170, 850, LAGRIMA)
    s.hilo.start()
    hasta(lambda: s.vig.avisos)
    time.sleep(0.2)
    s.run.stop.set()
    s.hilo.join(3)
    assert s.hizo == [("canal", 4)] * 3 and len(s.vig.avisos) == 1
    assert s.vig.cambiando_canal                            # quedó afuera: que no se avise como desconexión


def test_con_una_sola_cuenta_no_cambia_nada():
    from auto_m2 import automatizador as auto
    bot = auto.Bot(send_keys=False)
    assert bot.pareja is None
    with bot.turno_prestado() as ok:
        assert ok


def test_se_agota_para_las_dos_a_la_vez_y_ninguna_queda_en_bucle(tmp_path):
    """Lo del 28/12 con el turno de verdad: la líder tiene que irse y la segunda terminar, sin pasarse el mouse de más."""
    tomas, fin, hecho = {"lider": 0, "segunda": 0}, time.monotonic() + 15, {}

    def correr(nombre, objetivo):
        def tomo():
            tomas[nombre] += 1
            return True
        turno = Turno(str(tmp_path), nombre, al_tomar=tomo)
        j = minero(turno, objetivo=objetivo, ceder_buscando=0.04, ceder_picando=0.15)
        j.reloj, j.dormir = (lambda: time.monotonic() * 20), (lambda s: time.sleep(s / 20))
        j.ver, a_casa = (lambda: time.sleep(0.01)), j._mouse_a_casa
        j._mouse_a_casa = lambda: (a_casa(), time.sleep(0.01))
        j.puntos, j.vetas = [], []
        listo = (lambda: j.terminado) if objetivo else (lambda: j.caminatas >= 30)
        j.parado = lambda: time.monotonic() > fin
        while not j.parado() and not listo():
            j.paso()
            j.dormir(j.cfg.cada)
        turno.soltar()
        hecho[nombre] = bool(listo())
    hilos = [threading.Thread(target=correr, args=a) for a in (("lider", None), ("segunda", (505, 500, LAGRIMA)))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(20)
    assert hecho == {"lider": True, "segunda": True} and tomas["segunda"] <= 3


def test_la_segunda_cuenta_su_lagrima_antes_de_salir(monkeypatch, tmp_path):
    s = segunda(monkeypatch, tmp_path)
    monkeypatch.setattr(s.bot, "_contar_lagrima", lambda run, evento: s.hizo.append(("cuenta", s.bot.pareja.tablero.vigente() is not None)))
    s.tablero.publicar(4, 170, 850, LAGRIMA)
    s.hilo.start()
    hasta(lambda: ("mina", (170, 850)) in s.hizo)
    time.sleep(0.1)
    assert s.hizo == [("canal", 4), ("mina", (170, 850))]   # recién terminó: espera por si hay otra, sin ocupar el mouse
    s.run.stop.set()
    s.hilo.join(3)


def test_la_segunda_cuenta_una_vez_y_despues_sale(monkeypatch, tmp_path):
    s = segunda(monkeypatch, tmp_path)
    monkeypatch.setattr(s.bot, "_contar_lagrima", lambda run, evento: s.hizo.append(("cuenta",)))
    s.hilo.start()                                          # adentro del mundo y sin veta anotada
    hasta(lambda: len(s.hizo) == 2)
    time.sleep(0.1)
    s.run.stop.set()
    s.hilo.join(3)
    assert s.hizo == [("cuenta",), ("canal", 0)]


def test_picando_33_s_sin_respuesta_vuelve_a_hacer_clic():
    """29/12: ningún intento dura tanto; el mensaje se perdió y se quedaba parado hasta los 45 s."""
    from core.minero import MINAR
    j = minero(TurnoFalso(), intento_largo=33.0).hasta(MINAR)
    clics = len(j.clics)
    j.pasos(30)
    assert len(j.clics) == clics and j.estado == MINAR      # uno largo pero posible: no se corta
    j.pasos(8)
    assert len(j.clics) == clics + 1


def test_en_camino_no_la_da_por_terminada_mientras_la_lider_la_pica(tmp_path):
    """30/12 03:22, CH1: a 78 u no vio el punto en el minimapa 3 s, la soltó y se fue afuera, con la líder picándola."""
    from core.minero import IR, Minero
    from core.tablero import Tablero
    hora = [1000.0]
    t = Tablero(str(tmp_path), reloj=lambda: hora[0])
    n = t.publicar(1, 201, 798, LAGRIMA)
    m = Minero(ver=lambda: None, clic=lambda x, y: None, clic_der=lambda x, y: None, tecla=lambda k: None, parado=lambda: False,
               reloj=lambda: hora[0], objetivo=(201, 798, LAGRIMA))
    m.canal, m.posicion = 1, (123, 801)
    m.la_pica = lambda v: t.la_pica(m.canal, v.x, v.y)

    def sin_el_punto(segundos):
        for _ in range(segundos):
            hora[0] += 1
            m._seguir_vetas([])
    sin_el_punto(10)                                       # 03:26: leyendo el nombre de otro punto, sin haberla elegido todavía
    m._en_buscar(None)
    assert m.estado == IR
    sin_el_punto(30)
    assert m.veta in m.vetas
    t.cerrar(n)                                            # la líder la terminó: ahora sí
    sin_el_punto(6)
    assert m.veta not in m.vetas
    assert not t.la_pica(1, 201, 798)
