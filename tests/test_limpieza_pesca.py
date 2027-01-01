"""El orden del inventario al pescar, con recortes reales (27/12) y un juego simulado encima."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from core import limpieza_pesca as L, pesca, tienda

FIX = Path(__file__).parent / "fixtures" / "pesca"
IMG = {n: cv2.imread(str(FIX / f"{n}.png")) for n in ("inventario_peces", "inventario_muertos", "cartel_tirar", "barra_accesos")}
NOMBRES = {"lucioperca_muerto": "Lucioperca Muerto", "mandarin_muerto": "Pez Mandarín Muerto", "raro_muerto": "Trucha de Río Muerta"}


def cartelito(*renglones, piso=()):
    """Renglones centrados como los del juego, cada 20 px; `piso` = carteles de ítems tirados cerca."""
    return [(t, 170.0, 40.0 + 20 * i) for i, t in enumerate(renglones)] + list(piso)


CARTELITOS = {"raro": cartelito("Trucha de Río", "Un pez de río.", "Altura: 29.76cm", piso=[("Lv 35", 40, 60), ("Carpa Dorada Muerta", 20, 41)]),
              "raro_muerto": cartelito("Trucha de Río Muerta", "Un pez perfecto para asar", "en una hoguera."),
              "valioso": cartelito("Yabby", "Un pez raro.", "Altura: 40.10cm", piso=[("Lucioperca", 170, 20)]),
              "libro": cartelito("Giro de espada Manual de Habilidad", piso=[("Carpa Muerta", 20, 90)])}
DIBUJOS = {n: cv2.imread(str(FIX / f"pez_{n}.png")) for n in ("raro", "valioso")}
DIBUJOS["raro_muerto"] = cv2.cvtColor(cv2.cvtColor(DIBUJOS["raro"], cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR) // 5 * 4
DIBUJOS["libro"] = IMG["inventario_peces"][149:179, 7:37]


def pantalla(panel="inventario_peces"):
    f = np.full((600, 800, 3), 60, np.uint8)
    f[190:600, 625:800] = IMG[panel]
    return f


class Juego:
    def __init__(self, casillas, f1=True, texto=None, sordo=0):
        self.pag, self.paginas = 0, [dict(casillas) if n == 0 else {} for n in range(4)]
        self.f1, self.texto, self.sordo = f1, texto, sordo
        self.cartel, self.t, self.tirados, self.gestos = None, 0.0, [], []
        base = pantalla()
        self.fondo = base.copy()
        for f in range(9):
            for c in range(5):
                self.fondo[243 + 32 * f:273 + 32 * f, 632 + 32 * c:662 + 32 * c] = 12

    def ver(self):
        f = self.fondo.copy()
        for n in range(4):
            x, y = 645 + tienda.INV_PESTANA[0] + tienda.PASO_PESTANA * n, 196 + tienda.INV_PESTANA[1]
            f[y - 7:y + 7, x - 14:x + 14] = 150 if n == self.pag else 60
        for (c, r), n in self.paginas[self.pag].items():
            z = f[243 + 32 * r:273 + 32 * r, 632 + 32 * c:662 + 32 * c]
            z[:] = DIBUJOS[n] if n in DIBUJOS else L._plantilla(n)[0]
        f[560:600, 450:600] = IMG["barra_accesos"]
        if not self.f1:
            f[577:596, 458:488] = 10
        if self.cartel:
            f[250:345, 248:552] = IMG["cartel_tirar"]
        return f

    def casilla(self, x, y):
        return (x - 632) // 32, (y - 243) // 32

    def clic(self, x, y):
        self.gestos.append(("clic", x, y))
        if self.sordo:
            self.sordo -= 1
        elif self.cartel and (x, y) in (L.SI, L.NO):
            if (x, y) == L.SI:
                self.tirados.append(self.paginas[self.pag].pop(self.cartel))
            self.cartel = None
        elif y == 196 + tienda.INV_PESTANA[1]:
            self.pag = round((x - 645 - tienda.INV_PESTANA[0]) / tienda.PASO_PESTANA)

    def clic_der(self, x, y):
        c = self.casilla(x, y)
        self.gestos.append(("der", self.paginas[self.pag].get(c)))
        n = self.paginas[self.pag].get(c)
        if n in ("lucioperca", "mandarin", "raro"):
            self.paginas[self.pag][c] = n + "_muerto"
        elif n in L.VIVOS:
            del self.paginas[self.pag][c]                   # quedó en espinas, que se apilan en otro lado

    def arrastrar(self, a, b):
        c = self.casilla(*a)
        n = self.paginas[self.pag].get(c)
        self.gestos.append(("arrastra", n))
        if b[0] < 625 and b[1] < 550:
            self.cartel = c
        elif b[1] > 565 and n == L.GUSANO:
            self.f1 = True

    def leer(self, z):
        """El lector: el cartel de tirar, o el cartelito de lo que está bajo el mouse."""
        if self.cartel:
            q = self.paginas[self.pag][self.cartel]
            return [(self.texto if self.texto is not None else f"¿Deseas tirar {NOMBRES.get(q, 'Baúl')}?", 130.0, 10.0)]
        q = self.paginas[self.pag].get(self.casilla(*self.pos))
        return CARTELITOS.get(q, [("Iberia, CH2", 10.0, 10.0), ("Inventario", 200.0, 10.0)])

    def dormir(self, s):
        self.t += s

    def limpieza(self, **cfg):
        self.avisos, self.eventos = [], []
        self.pos = (0, 0)
        return L.Limpieza(ver=self.ver, mover=lambda x, y: setattr(self, "pos", (x, y)), clic=self.clic, clic_der=self.clic_der, arrastrar=self.arrastrar,
                          leer_texto=self.leer,
                          parado=lambda: self.t > 900, config=L.Config(**cfg), dormir=self.dormir, reloj=lambda: self.t,
                          aviso=self.avisos.append, evento=lambda n, **d: self.eventos.append(n))


def test_reconoce_solo_peces_y_gusanos_en_el_inventario_real():
    i = L.leer(pantalla("inventario_peces"))
    assert i.pagina == 0 and i.casillas == {
        (0, 1): "lucioperca", (1, 1): "lucioperca_grande", (2, 1): "lucioperca", (3, 1): "lucioperca", (4, 0): "anguila",
        (0, 2): "lucioperca", (1, 2): "mandarin", (2, 2): "mandarin", (1, 8): "gusano", (2, 8): "gusano"}
    m = L.leer(pantalla("inventario_muertos")).casillas
    assert m[0, 1] == "lucioperca_muerto" and m[1, 2] == "mandarin_muerto"      # libros, cajas, cofre, pico y caballo: nada
    assert set(m.values()) <= {"lucioperca_muerto", "mandarin_muerto", "anguila", "gusano"}


def test_el_cartel():
    f = pantalla()
    assert not L.cartel_abierto(f)
    f[250:345, 248:552] = IMG["cartel_tirar"]
    assert L.cartel_abierto(f)


@pytest.mark.parametrize("texto,ok", [
    ("¿Deseas tirar Lucioperca Muerto?", True), ("¿Deseas tirar Pez Mandarín Muerto?", True), ("Deseas tirar Pez Mandarin Muerto", True),
    ("¿Deseas tirar Baúl de pez dorado (G)?", False), ("¿Deseas tirar Caja rompecabezas de pez?", False), ("¿Deseas tirar Gusano?", False),
    ("¿Deseas tirar Carpa Muerta?", True), ("¿Deseas tirar Espinas de Pescado 3?", False),
    ("¿Deseas tirar Carpa Dorada Muerta?", False), ("¿Deseas tirar Lucioperca?", False), ("Lucioperca Muerto", False), ("", False)])
def test_que_carteles_acepta(texto, ok):
    assert L.se_puede_tirar(texto) is ok


def test_mata_los_vivos_y_tira_solo_los_muertos():
    j = Juego({(0, 0): "libro", (0, 1): "lucioperca", (1, 1): "lucioperca_grande", (1, 2): "mandarin", (2, 8): "gusano"})
    j.paginas[1] = {(3, 3): "mandarin_muerto", (0, 0): "libro"}
    l = j.limpieza()
    l.limpiar()
    assert j.paginas[0] == {(0, 0): "libro", (2, 8): "gusano"} and j.paginas[1] == {(0, 0): "libro"} and j.pag == 0
    assert sorted(j.tirados) == ["lucioperca_muerto", "mandarin_muerto", "mandarin_muerto"] and l.res.matados == 3 and l.res.tirados == 3
    assert not [g for g in j.gestos if g[0] in ("der", "arrastra") and g[1] in ("libro", "gusano", None)]


@pytest.mark.parametrize("texto", ["¿Deseas tirar Baúl de pez dorado (G)?", ""])
def test_si_el_cartel_nombra_otra_cosa_dice_que_no_y_no_tira_mas(texto):
    j = Juego({(0, 1): "lucioperca_muerto", (1, 1): "mandarin_muerto"}, texto=texto)
    l = j.limpieza()
    l.limpiar()
    l.limpiar()
    assert not j.tirados and len(j.paginas[0]) == 2 and j.cartel is None
    assert [g for g in j.gestos if g[0] == "arrastra"] == [("arrastra", "lucioperca_muerto")] and any("no tiré nada" in a for a in j.avisos)


def test_sin_lector_de_texto_no_arrastra_nada_al_piso():
    j = Juego({(0, 1): "lucioperca_muerto"})
    l = j.limpieza()
    l.leer_texto = None
    l.limpiar()
    assert not [g for g in j.gestos if g[0] == "arrastra"]


def test_tope_para_la_primera_prueba_y_clic_perdido():
    j = Juego({(0, 1): "lucioperca_muerto", (1, 1): "mandarin_muerto"}, sordo=1)
    j.limpieza(max_tirar=1).limpiar()
    assert j.tirados == ["lucioperca_muerto"] and len(j.paginas[0]) == 1


def test_repone_gusanos_en_f1_solo_si_esta_vacia():
    j = Juego({(0, 0): "libro", (2, 8): "gusano"}, f1=False)
    assert j.limpieza().reponer("f1") and j.f1 and j.gestos == [("arrastra", "gusano")]
    j = Juego({(2, 8): "gusano"}, f1=True)
    assert not j.limpieza().reponer("f1") and not j.gestos
    j = Juego({(0, 0): "libro", (0, 1): "lucioperca"}, f1=False)          # sin gusanos en ninguna página
    assert not j.limpieza().reponer("f1") and not [g for g in j.gestos if g[0] == "arrastra"] and j.pag == 0
    j = Juego({(0, 0): "libro"}, f1=False)
    j.paginas[2] = {(1, 4): "gusano"}
    assert j.limpieza().reponer("f1") and j.pag == 0                       # estaban en la página III


def test_el_pescador_repone_antes_de_lanzar_y_limpia_cada_tanto(monkeypatch):
    from tests.test_pescador import Sim
    s = Sim(monkeypatch)
    p, hechos = s.pescador(), []
    vacia = [True]
    p.tecla_vacia = lambda f, k: vacia[0]
    p.reponer = lambda k: (hechos.append(k), vacia.__setitem__(0, False))[0] is None
    p.limpiar, p.cada_limpieza = (lambda: hechos.append(p.res.rondas)), 3
    p.parado = lambda: p.res.rondas >= 8
    p.correr()
    assert hechos == ["f1", 1, 4, 7]


@pytest.mark.parametrize("lineas,es", [
    (cartelito("Pez Mandarín", "Un pescado muy sabroso.", "Altura: 29.76cm"), "vivo"),
    (cartelito("Pez Mandarín", "Lv 35 Un pescado muy sabroso.", "Altura: 29.76cm"), "vivo"),       # el nivel de alguien se ve detrás
    (cartelito("Lucioperca Grande", "Un ejemplar de Lucioperca bastante", "gordo", "Altura: 31.73cm"), "vivo"),
    (cartelito("Lucioperca Muerto", "Un pez que es perfecto para asar en", "una hoguera."), "muerto"),
    (cartelito("Salmón Muerto", "Este pez puede ser asado en una", "hoguera."), "muerto"),          # los tres, del juego real
    (cartelito("Trucha de Arroyo", "Un pez que está emparentado con el", "Salmón.", "Altura: 64.07cm"), "vivo"),
    (cartelito("Perca", 'Un pez conocido como el -"tiburón de', 'los mares".', "Altura: 36.06cm"), "vivo"),
    (cartelito("Perca Muerta", "Sabe muy bien cuando se asa en una", "hoguera."), "muerto"),
    (cartelito("Yabby Muerto", "Este pez puede ser asado en una", "hoguera."), "conservar"),
    (cartelito("Caja rompecabezas de pez", "Contiene una pieza aleatoria del", "rompecabezas de pez."), "otro"),
    (cartelito("Baúl de pez dorado (G)", "Este baúl contiene tres valiosas"), "otro"),
    (cartelito("Espinas de Pescado", "Las espinas de un pez"), "otro"),
    (cartelito("Pez Pequeño", "Un pez diminuto.", "Altura: 5.10cm"), "conservar"),
    ([("Carpa", 150.0, 40.0), ("Dorada", 190.0, 40.0), ("Un pez raro.", 170.0, 60.0), ("Altura: 9.10cm", 170.0, 80.0)], "conservar"),
    (cartelito("Bogavante", "Un pez raro.", "Altura: 9.10cm", piso=[("Lucioperca", 170.0, 20.0)]), "conservar"),   # nombre desconocido
    (cartelito("Lucioperca", "Texto que no conozco", "Altura: 9.10cm"), ""), ([], "")])
def test_que_dice_el_cartelito(lineas, es):
    assert L.que_dice(lineas) == es


def test_ningun_pez_a_conservar_esta_entre_los_comunes():
    assert not [(c, n) for c in L.CONSERVAR for n in L.COMUNES if c in n]
    for n in ("Yabby", "Langosta", "Carpa Dorada", "Carpa Espejo", "Cangrejo Real", "Ayu", "Shiri", "Eperlano", "Miracielo"):
        assert not L.se_puede_tirar(f"¿Deseas tirar {n} Muerto?") and L.que_dice(cartelito(n, "Un pez raro.", "Altura: 9.10cm")) == "conservar"


def test_aprende_un_pez_nuevo_y_no_toca_lo_demas():
    j = Juego({(0, 0): "libro", (1, 0): "libro", (2, 0): "raro", (3, 0): "valioso", (0, 1): "raro"})
    l = j.limpieza()
    l.limpiar()
    assert j.tirados == ["raro_muerto", "raro_muerto"] and j.paginas[0] == {(0, 0): "libro", (1, 0): "libro", (3, 0): "valioso"}
    assert [g[1] for g in j.gestos if g[0] == "der"] == ["raro", "raro"] and len(l.aprendido) == 4
    n = len(j.eventos)
    l.limpiar()                                                     # ya sabe qué es cada cosa: no vuelve a mirar
    assert j.eventos[n:] == []


def test_hora_de_corte(monkeypatch):
    import time
    t = time.mktime((2026, 12, 27, 19, 30, 0, 0, 0, -1))
    c = "2026-12-27 19:30"
    assert not L.toca_corte(c, t - 3600, t - 1) and L.toca_corte(c, t - 3600, t + 1)
    assert not L.toca_corte(c, t + 5, t + 60)                       # prendida después: no corta
    assert not L.toca_corte("", t - 3600, t + 1) and not L.toca_corte("mal escrito", t - 3600, t + 1)
    from tests.test_pescador import Sim
    p = Sim(monkeypatch).pescador()
    p.terminar = lambda: p.res.rondas >= 3
    r = p.correr()
    assert r.rondas == 3 and r.terminado and r.motivo_parada is None


def test_limpia_cuando_queda_poco_lugar(monkeypatch):
    from tests.test_pescador import Sim
    p, hechos = Sim(monkeypatch).pescador(), []
    p.limpiar, p.cada_limpieza = (lambda: hechos.append(p.res.rondas)), 70
    p.poco_lugar = lambda: p.res.rondas >= 15
    p.parado = lambda: p.res.rondas >= 40
    p.correr()
    assert hechos == [1, 15, 25, 35]
    j = Juego({(c, f): "libro" for c in range(5) for f in range(8)})
    assert not j.limpieza().poco_lugar()                            # quedan 5
    j.paginas[0][0, 8] = "gusano"
    assert j.limpieza().poco_lugar()                                # quedan 4


def test_se_acuerda_de_lo_que_ya_miro(tmp_path):
    j = Juego({(0, 0): "libro", (3, 0): "valioso"})
    l = j.limpieza()
    l.memoria = tmp_path / "pesca" / "vistos.npz"
    l.limpiar()
    assert len([e for e in j.eventos if e == "cartelito"]) >= 2
    otra = L.Limpieza(ver=j.ver, mover=l.mover, clic=j.clic, clic_der=j.clic_der, arrastrar=j.arrastrar, leer_texto=j.leer, parado=lambda: False,
                      dormir=j.dormir, reloj=lambda: j.t, evento=lambda n, **d: j.eventos.append(n), memoria=l.memoria)
    n = len(j.eventos)
    otra.limpiar()
    assert len(otra.aprendido) == 2 and "cartelito" not in j.eventos[n:]
    (tmp_path / "roto.npz").write_bytes(b"nada")
    otra.memoria = tmp_path / "roto.npz"
    assert otra._recordar() == []


def test_cerca_de_la_hora_de_corte():
    import time
    t = time.mktime((2026, 12, 27, 19, 30, 0, 0, 0, -1))
    c = "2026-12-27 19:30"
    assert L.cerca_de_corte(c, t - 5) and L.cerca_de_corte(c, t - 600)
    assert not L.cerca_de_corte(c, t - 3600) and not L.cerca_de_corte(c, t + 5) and not L.cerca_de_corte("", t)


def test_de_fabrica_solo_pesca():
    """Mateo, 1/1/2027: «que solo pesque». Sin nada en config.json no revisa el inventario ni mata o tira; los gusanos sí los repone."""
    assert L.Config().cada == 0
    assert L.Config().reponer is True
