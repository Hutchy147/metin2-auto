"""El armador contra una pantalla simulada con capturas reales (27/12/2026) y el juego de `core.evento_pesca.Evento`."""
import random
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import pantalla_puzzle as Q
from core import puzzle_pesca as P
from core.armador_puzzle import Armador, Config
from core.evento_pesca import Evento

FIX = Path(__file__).parent / "fixtures" / "puzzle_pesca"
X0, Y0 = 255, 195                       # de dónde se recortaron las capturas de la ventana


def img(n):
    return cv2.imread(str(FIX / f"{n}.png"))


def pantalla(n, x=X0, y=Y0):
    f = np.full((600, 800, 3), (90, 110, 80), np.uint8)
    i = img(n)
    f[y:y + i.shape[0], x:x + i.shape[1]] = i
    return f


def celda(c, f):
    return 290 + 32 * c, 246 + 32 * f


def mosaicos():
    v, donde = img("varias"), {"azul": (0, 1), "verde": (1, 0), "naranja": (2, 0), "rojo": (3, 0), "amarillo": (3, 2), "celeste": (4, 2)}
    return {n: v[celda(*d)[1] - Y0 - 16:celda(*d)[1] - Y0 + 16, celda(*d)[0] - X0 - 16:celda(*d)[0] - X0 + 16].copy() for n, d in donde.items()}


class Juego:
    """La ventana del juego: dibuja lo que se vería y reacciona a los clics, con demora. `perder` = chance de que un clic no llegue."""

    def __init__(self, cajas, semilla=0, perder=0.0, pilas=(), abierta=True):
        self.ev, self.pilas = Evento(comunes=cajas, semilla=semilla), list(pilas)
        self.t, self.pos, self.abierta, self.dialogo, self.destino = 0.0, (600, 500), abierta, None, None
        self.colores, self.cola, self.tapa = {}, [], None
        self.rng, self.perder, self.lista_eventos, self.errores = random.Random(semilla), perder, False, []
        self.base = {n: img(n) for n in ("vacio", "en_mano", "utilizar", "anadir", "soltar", "ok")}
        self.mos = mosaicos()

    def dormir(self, s):
        self.t += s

    def luego(self, s, f):
        self.cola.append((self.t + s, f))

    def ver(self):
        self.t += 0.02
        for c in [c for c in self.cola if c[0] <= self.t]:
            self.cola.remove(c)
            c[1]()
        f = np.full((600, 800, 3), (90, 110, 80), np.uint8)
        if self.pilas:
            i = img("inventario")
            f[195:330, 625:800] = i
        if self.lista_eventos:
            t = Q.plantilla("evento")
            f[139:139 + t.shape[0], 424:424 + t.shape[1]] = t
        if not self.abierta:
            return f
        v = self.base["vacio"].copy()
        if self.ev.comunes <= 0:                               # también con la ficha de la última caja en la mano (visto el 27/12)
            v[111:147, 230:268] = v[60:96, 230:268]
        elif self.ev.en_mano or self.dialogo in ("anadir", "soltar"):
            v[111:147, 230:268] = self.base["en_mano"][111:147, 230:268]
        for (c, fi), n in self.colores.items():
            x, y = celda(c, fi)
            v[y - Y0 - 16:y - Y0 + 16, x - X0 - 16:x - X0 + 16] = self.mos[n]
        f[Y0:Y0 + v.shape[0], X0:X0 + v.shape[1]] = v
        if self.dialogo:
            f[245:332, X0:X0 + v.shape[1]] = self.base[self.dialogo][50:137]
        elif self.ev.en_mano:
            for x, y in P.PIEZAS[self.ev.en_mano]:
                a, b = self.pos[0] + 32 * x - 16, self.pos[1] + 32 * y - 16
                f[b:b + 32, a:a + 32] = self.mos[self.ev.en_mano]
        elif abs(self.pos[0] - 504) < 18 and abs(self.pos[1] - 324) < 18:       # el cartelito de la caja oscurece el tablero
            f[232:308, 390:600] = f[232:308, 390:600] // 2
        return f

    def mover(self, x, y):
        self.pos = (x, y)
        self.t += 0.15

    def _en(self, p, r=(26, 9)):
        return abs(self.pos[0] - p[0]) <= r[0] and abs(self.pos[1] - p[1]) <= r[1]

    def clic(self, x, y):
        self.mover(x, y)
        if self.rng.random() < self.perder:
            return
        if self.lista_eventos and 424 <= x <= 526 and 139 <= y <= 155:
            self.lista_eventos, self.abierta = False, True
            return
        if self.dialogo:
            return self._contestar()
        if self.ev.en_mano:
            c, f = round((x - 290) / 32), round((y - 246) / 32)
            celdas = [(c + a, f + b) for a, b in P.PIEZAS[self.ev.en_mano]]
            if all(0 <= a < 6 and 0 <= b < 4 and (a, b) not in self.colores for a, b in celdas):
                self.destino = (c, f)
                self.luego(0.2, lambda: setattr(self, "dialogo", "anadir"))
            else:
                self.errores.append(("mal puesta", c, f))
        elif self._en((504, 324), (18, 18)) and self.ev.comunes > 0:
            self.luego(0.2, lambda: setattr(self, "dialogo", "utilizar"))

    def _contestar(self):
        d = self.dialogo
        if d == "ok":
            if self._en((400, 321)):
                self.dialogo = None
            return
        if self._en((440, 314)):
            self.dialogo = None
        elif self._en((360, 314)):
            self.dialogo = None
            if d == "utilizar":
                self.luego(0.6, lambda: self.ev.abrir("comun"))
            elif d == "soltar":
                self.ev.descartar()
            else:
                pieza, (c, f) = self.ev.en_mano, self.destino
                cofre = self.ev.poner(c, f)

                def aparece():
                    self.colores.update({(c + a, f + b): pieza for a, b in P.PIEZAS[pieza]})
                    if cofre:
                        self.luego(1.5, lambda: (self.colores.clear(), setattr(self, "dialogo", "ok")))
                self.luego(0.5, aparece)

    def clic_der(self, x, y):
        self.mover(x, y)
        if self.ev.en_mano and not self.dialogo and self.rng.random() >= self.perder:
            self.luego(0.2, lambda: setattr(self, "dialogo", "soltar"))

    def arrastrar(self, a, b):
        self.mover(*b)
        if self.pilas and self._en((504, 324), (18, 18)):
            self.ev.comunes += self.pilas.pop()

    def eventos(self):
        self.lista_eventos = True


def armar(j, **cfg):
    a = Armador(ver=j.ver, mouse=lambda: j.pos, mover=j.mover, clic=j.clic, clic_der=j.clic_der, arrastrar=j.arrastrar,
                abrir_eventos=j.eventos, parado=lambda: j.t > 20000, config=Config(**cfg), dormir=j.dormir, reloj=lambda: j.t,
                rng=random.Random(1))
    return a, a.correr()


@pytest.mark.parametrize("nombre,dialogo,boton", [("utilizar", "utilizar", (360, 314)), ("anadir", "anadir", (360, 314)),
                                                  ("soltar", "soltar", (360, 314)), ("ok", "ok", (400, 321))])
def test_reconoce_cada_cartel_y_su_boton(nombre, dialogo, boton):
    l = Q.leer(pantalla(nombre))
    assert l.dialogo == dialogo and l.tablero is None
    assert abs(l.boton[0] - boton[0]) <= 3 and abs(l.boton[1] - boton[1]) <= 3


@pytest.mark.parametrize("x,y", [(X0, Y0), (40, 300)])
def test_lee_el_tablero_este_donde_este_la_ventana(x, y):
    l = Q.leer(pantalla("varias", x, y))
    assert ["".join("." if c is None else c[0] for c in f) for f in l.celdas] == [".vnrr.", "avvnrr", "avaacc", "avvacc"]
    assert l.caja == "lista" and l.tablero == P.LLENO & ~P.bit(0, 0) & ~P.bit(5, 0)


def test_vacio_sin_ventana_y_ficha_en_la_mano():
    assert Q.leer(pantalla("vacio")).tablero == 0
    assert Q.leer(np.full((600, 800, 3), 90, np.uint8)) is None
    l = Q.leer(pantalla("en_mano"), (358, 319))
    assert l.caja == "en_mano" and l.pieza == "naranja" and l.tablero is None


def test_pilas_del_inventario_sin_la_que_esta_en_uso():
    f = np.full((600, 800, 3), 90, np.uint8)
    f[195:330, 625:800] = img("inventario")
    assert len(Q.pilas_en_inventario(f)) == 2
    f[195:330, 625:800] = img("inventario_en_uso")
    assert len(Q.pilas_en_inventario(f)) == 1


def test_juega_como_la_tabla_exacta():
    from core.evento_pesca import Jugador, jugar
    j = Juego(45, semilla=3)
    _, res = armar(j)
    ideal = Evento(comunes=45, semilla=3)
    jugar(ideal, Jugador())
    assert (res.cajas, res.descartadas, j.ev.cofres, j.ev.tablero) == (45, ideal.descartes, ideal.cofres, ideal.tablero)
    assert not j.errores and "no quedan cajas" in res.motivo_parada
    assert [c["intentos"] for c in res.cofres] == [c["intentos"] for c in ideal.cofres]


@pytest.mark.parametrize("semilla", [1, 2])
def test_con_clics_que_no_llegan_se_recupera_sin_poner_nada_mal(semilla):
    j = Juego(40, semilla=semilla, perder=0.08)
    _, res = armar(j, max_fallos=6)
    assert j.ev.comunes == 0 and not j.errores
    assert len(res.cofres) == len(j.ev.cofres)


def test_carga_otra_pila_cuando_se_termina_la_primera():
    j = Juego(5, semilla=1, pilas=[6])
    armar(j)
    assert j.ev.comunes == 0 and not j.pilas and sum(j.ev.salidas.values()) == 11


def test_abre_la_ventana_si_esta_cerrada_y_respeta_el_maximo():
    j = Juego(20, abierta=False)
    _, res = armar(j, max_cajas=3)
    assert res.cajas == 3 and j.ev.comunes == 17


def test_frena_si_no_puede_abrir_y_resuelve_la_ficha_que_ya_habia():
    j = Juego(20, abierta=False)
    j.eventos = lambda: None
    assert "no pude abrir" in armar(j)[1].motivo_parada
    j = Juego(20)
    j.ev.abrir("comun")
    r = armar(j)[1]
    assert "no quedan cajas" in r.motivo_parada and r.cajas == 19 and r.puestas + r.descartadas == 20 and not j.errores


def test_usa_la_ficha_de_la_ultima_caja():
    """27/12: la última caja dio justo la pieza que completaba el tablero y el bot la dejó en la mano."""
    for semilla in range(3):
        j = Juego(6, semilla=semilla)
        r = armar(j)[1]
        assert r.cajas == 6 and r.puestas + r.descartadas == 6 and j.ev.en_mano is None and not j.errores


def test_un_cartel_que_no_pidio_se_contesta_que_no():
    j = Juego(5)
    j.dialogo = "utilizar"
    a, _ = armar(j, max_cajas=0)
    assert sum(j.ev.salidas.values()) == 5 and not j.errores


def test_el_modo_del_bot_juega_y_frena_en_el_maximo(monkeypatch, tmp_path):
    """El cableado de `_puzzle_loop`: foco, coordenadas de pantalla (la ventana en 8, 31), diario y freno."""
    import time
    from types import SimpleNamespace
    from auto_m2 import automatizador as auto, mouse
    j, dx, dy, avisos = Juego(20, semilla=2), 8, 31, []
    monkeypatch.setattr(auto, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(auto, "game_focused", lambda: True)
    monkeypatch.setattr(auto, "registrar_parada", lambda *a: None)
    monkeypatch.setattr(auto, "load_config", lambda: {"puzzle": {"max_cajas": 4}})
    monkeypatch.setattr(mouse, "posicion", lambda: (j.pos[0] + dx, j.pos[1] + dy))
    for n in ("mover", "clic"):
        monkeypatch.setattr(mouse, n, lambda x, y, n=n: getattr(j, n)(x - dx, y - dy))
    monkeypatch.setattr(mouse, "clic_derecho", lambda x, y: j.clic_der(x - dx, y - dy))
    vigia = SimpleNamespace(capture=SimpleNamespace(capture=j.ver), usuario_activo=lambda: False,
                            reviver=lambda: SimpleNamespace(a_pantalla=lambda x, y: (x + dx, y + dy)),
                            avisar=lambda clave, texto, **k: avisos.append(texto))
    bot = auto.Bot(send_keys=False, vigia=vigia)
    run = bot._run = auto.Run(auto.MODES["puzzle"], "puzzle")
    t = time.time()
    bot._puzzle_loop(run)
    assert j.ev.comunes == 16 and not j.errores and time.time() - t < 60
    assert run.stop.is_set() and any("4 cajas" in a for a in avisos)
    assert auto.usa_el_mouse("puzzle") and list((tmp_path / "vetas" / "puzzle_pesca" / "sesiones").glob("*/eventos.csv"))


def test_sigue_un_tablero_que_ya_tenia_una_ficha_puesta():
    """Mateo, 27/12: tras la prueba de una caja quedó la naranja arriba a la derecha; el bot sigue desde ahí."""
    j = Juego(30, semilla=4)
    j.ev.tablero, j.ev.cantidad = P.bit(5, 0), 1
    j.colores[(5, 0)] = "naranja"
    fichas = []
    a = Armador(ver=j.ver, mouse=lambda: j.pos, mover=j.mover, clic=j.clic, clic_der=j.clic_der, arrastrar=j.arrastrar,
                abrir_eventos=j.eventos, parado=lambda: j.t > 20000, dormir=j.dormir, reloj=lambda: j.t, rng=random.Random(1),
                evento=lambda n, **d: fichas.append(d) if n == "ficha" else None)
    res = a.correr()
    assert fichas[0]["tablero"] == P.bit(5, 0) and not j.errores
    assert j.ev.cofres and len(res.cofres) == len(j.ev.cofres)


def test_cierra_la_lista_de_eventos_que_quedo_encima():
    """27/12, 19:36: el bot la abrió de más, le tapó el cartel y frenó con 183 cajas sin abrir."""
    j = Juego(12, semilla=2)
    tapar, abiertas = j.clic, []

    def eventos():                                         # Ctrl+E la abre y la cierra
        j.lista_eventos = not j.lista_eventos
        abiertas.append(j.lista_eventos)

    def clic(x, y):                                        # con la lista encima, los clics no llegan al rompecabezas
        if j.lista_eventos:
            return j.mover(x, y)
        tapar(x, y)
        if j.ev.comunes == 8 and not abiertas:
            eventos()
    j.eventos, j.clic = eventos, clic
    res = armar(j)[1]
    assert res.cajas == 12 and j.ev.comunes == 0 and not j.errores and abiertas == [True, False]


def test_si_la_lista_de_eventos_no_se_cierra_frena():
    j = Juego(12, semilla=2)
    j.lista_eventos, j.clic = True, j.mover
    j.eventos = lambda: None
    r = armar(j)[1]
    assert "3 pasos seguidos" in r.motivo_parada and r.cajas == 0 and j.t < 60


def test_si_la_ventana_no_se_lee_un_instante_no_abre_los_eventos():
    j = Juego(8, semilla=1)
    leer, veces, abiertas = j.ver, [0], []

    def ver():
        veces[0] += 1
        return np.full((600, 800, 3), 90, np.uint8) if veces[0] in (1, 2, 3) else leer()
    j.ver, j.eventos = ver, lambda: abiertas.append(1)
    assert armar(j)[1].cajas == 8 and not abiertas


def test_si_el_juego_no_toma_el_si_lo_vuelve_a_tocar():
    """27/12: un clic perdido en «Sí» gastaba dos de los tres fallos permitidos."""
    j = Juego(12, semilla=2)
    contestar, vistos, fallos = j._contestar, {}, []

    def sordo():                                           # el primer clic en cada cartel no llega
        vistos[j.dialogo] = vistos.get(j.dialogo, 0) + 1
        if vistos[j.dialogo] % 2 == 0:
            contestar()
    j._contestar = sordo
    a = Armador(ver=j.ver, mouse=lambda: j.pos, mover=j.mover, clic=j.clic, clic_der=j.clic_der, arrastrar=j.arrastrar,
                abrir_eventos=j.eventos, parado=lambda: j.t > 5000, dormir=j.dormir, reloj=lambda: j.t, rng=random.Random(1),
                evento=lambda n, **d: fallos.append(d) if n == "fallo" else None)
    res = a.correr()
    assert res.cajas == 12 and not fallos and not j.errores
