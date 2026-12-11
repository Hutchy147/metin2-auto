from pathlib import Path

import cv2
import pytest

from core.canal import ZONAS, Cambiador, fila_canal, pantalla

F = Path(__file__).parent / "fixtures" / "canal"
IM = {n: cv2.imread(str(F / f"{n}.png")) for n in ("menu", "servidores", "personajes", "mundo_con_menu")}


def test_cada_pantalla_se_reconoce_y_no_se_confunde_con_las_otras():
    esperado = {"menu": {"menu", "mundo"}, "servidores": {"servidores"}, "personajes": {"personajes"}}
    for fx, validas in esperado.items():
        for n in ZONAS:
            p = pantalla(IM[fx], n)
            assert (p >= 0.6) == (n in validas), (fx, n, p)


def test_filas_de_canal():
    assert fila_canal(1) == (500, 178) and fila_canal(6) == (500, 263)
    with pytest.raises(ValueError):
        fila_canal(7)


def _simulador(salta=None):
    """Una secuencia de pantallas: cada clic/tecla avanza a la siguiente."""
    orden = ["mundo_con_menu", "menu", "servidores", "personajes", "mundo_con_menu"]
    est = {"i": 0, "log": [], "t": 0.0}
    sig = {"esc": 1, "salir": 2, "ok": 3, "jugar": 4}

    def ir(que):
        if salta != que:
            est["i"] = sig[que]
    capt = lambda: IM[orden[est["i"]]] if est["i"] != 0 else IM["servidores"] * 0
    return est, capt, ir


def test_recorrido_feliz_y_corta_si_no_llega():
    from core import canal
    est, capt, ir = _simulador()
    def clic(x, y):
        est["log"].append((x, y))
        ir({canal.SALIR: "salir", canal.OK: "ok", canal.JUGAR: "jugar"}.get((x, y), "nada")) if (x, y) in (canal.SALIR, canal.OK, canal.JUGAR) else None
    c = Cambiador(capt, clic, lambda k: ir("esc"), lambda s: None, lambda s: est.__setitem__("t", est["t"] + s),
                  lambda: est["t"])
    assert c.cambiar(4) and (500, 229) in est["log"] and est["log"][0] == canal.SALIR
    est2, capt2, ir2 = _simulador(salta="salir")
    c2 = Cambiador(capt2, lambda x, y: ir2("salir") if (x, y) == canal.SALIR else None, lambda k: ir2("esc"),
                   lambda s: None, lambda s: est2.__setitem__("t", est2["t"] + s), lambda: est2["t"])
    assert not c2.cambiar(2) and "Elegir Servidor" in c2.motivo


def test_lee_el_canal_del_cartel_y_no_confunde_otro():
    from core.canal import leer_canal
    assert leer_canal(cv2.imread(str(F / "mundo_ch5.png"))) == 5
    assert leer_canal(IM["mundo_con_menu"]) is None             # CH3: todavía sin plantilla aprendida


def test_reconoce_el_aviso_de_canal_lleno_y_no_se_confunde():
    lleno = cv2.imread(str(F / "lleno.png"))
    assert pantalla(lleno, "lleno") >= 0.6
    for fx in ("menu", "servidores", "personajes"):
        assert pantalla(IM[fx], "lleno") < 0.6


def test_si_frenan_no_sale_ningun_clic_ni_tecla():
    from core.canal import Cambiador
    salidas = []
    c = Cambiador(lambda: __import__("numpy").zeros((600, 800, 3), "uint8"), lambda x, y: salidas.append(("clic", x, y)), lambda t: salidas.append(("tecla", t)),
                  lambda m: None, lambda s: None, cancelar=lambda: True)
    assert c.cambiar(3) is False and c.cancelado and salidas == []


def test_es_mundo_acepta_score_flojo_si_no_hay_menus(monkeypatch):
    import numpy as np
    from core import canal
    puntajes = {"mundo": 0.5, "menu": 0.1, "servidores": 0.1, "personajes": 0.1, "lleno": 0.1}
    monkeypatch.setattr(canal, "pantalla", lambda f, n, p=None: puntajes[n])
    monkeypatch.setattr(canal, "leer_canal", lambda f: None)
    frame = np.zeros((600, 800, 3), dtype="uint8")
    assert canal.es_mundo(frame)
    puntajes["personajes"] = 0.9                       # con «Seleccionar personaje» a la vista, no es el mundo
    assert not canal.es_mundo(frame)
    puntajes.update(personajes=0.1, mundo=0.2)         # score muy bajo (pantalla de carga): no
    assert not canal.es_mundo(frame)


def test_si_le_pegan_en_la_cuenta_regresiva_abandona_el_cambio_sin_culpar_al_canal():
    """3060, 11/12: los golpes cortan la cuenta de 10 s; esperaba 30 s recibiendo golpes y salteaba el canal."""
    from core import canal
    est, capt, ir = _simulador(salta="salir")        # el «Salir» no avanza: la cuenta regresiva no termina
    teclas = []
    c = Cambiador(capt, lambda x, y: ir("salir") if (x, y) == canal.SALIR else None,
                  lambda k: (teclas.append(k), ir("esc")), lambda s: None,
                  lambda s: est.__setitem__("t", est["t"] + s), lambda: est["t"], golpeado=lambda: est["t"] > 5)
    assert not c.cambiar(3) and c.por_golpes and "pegando" in c.motivo
    assert est["t"] < 10                              # no se queda los 30 s
