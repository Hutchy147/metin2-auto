import random

from core import pesca
from core.pescador import Config, Pescador


class Sim:
    """Pantalla falsa con reloj propio: la ventana abre `abre_en` s después del ESPACIO y cierra tras `dura` s."""

    def __init__(self, monkeypatch, abre_en=1.0, dura=4.0, cuenta_final=3, pez_dentro=True, hay_pez=True):
        self.t = 0.0
        self.lanzado_en = None
        self.abre_en, self.dura, self.cuenta_final = abre_en, dura, cuenta_final
        self.pez_dentro, self.hay_pez = pez_dentro, hay_pez
        self.clics, self.clics_der, self.teclas, self.t_clics = [], [], [], []
        monkeypatch.setattr(pesca, "ventana_abierta", lambda f: self.abierta())
        monkeypatch.setattr(pesca, "contador", lambda f: self.n() if self.abierta() else None)
        monkeypatch.setattr(pesca, "pez", lambda f: (150 + int(self.t * 10), 120) if self.hay_pez else None)
        monkeypatch.setattr(pesca, "circulo_blanco", lambda f: not self.pez_dentro)
        self.golpe = lambda: False
        monkeypatch.setattr(pesca, "hit", lambda f: self.golpe())

    def abierta(self):
        return self.lanzado_en is not None and self.abre_en <= self.t - self.lanzado_en < self.abre_en + self.dura

    def n(self):
        frac = (self.t - self.lanzado_en - self.abre_en) / self.dura
        return min(self.cuenta_final, int(frac * (self.cuenta_final + 1)))

    def ver(self):
        self.t += 0.03                                  # lo que tarda una captura
        return object()

    def dormir(self, s):
        self.t += s

    def tecla(self, k):
        self.teclas.append(k)
        self.lanzado_en = self.t

    def pescador(self, **cfg):
        return Pescador(ver=self.ver, clic=lambda x, y: (self.clics.append((x, y)), self.t_clics.append(self.t), self.dormir(0.03)),
                        clic_der=lambda x, y: self.clics_der.append((x, y)), tecla=self.tecla, cebo=(620, 235),
                        parado=lambda: False, config=Config(**cfg), dormir=self.dormir, reloj=lambda: self.t,
                        rng=random.Random(1))


def test_ronda_con_acierto(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    assert s.pescador().ronda() == "acierto"
    assert s.teclas == ["f1", "space"] and s.clics_der == []      # el cebo se engancha con F1, sin tocar el inventario
    assert s.clics                                    # tocó al pez


def test_no_toca_si_el_pez_esta_afuera_del_circulo(monkeypatch):
    s = Sim(monkeypatch, pez_dentro=False)
    s.pescador().ronda()
    assert s.clics == []


def test_ronda_perdida_si_el_contador_no_llega(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=0)
    assert s.pescador().ronda() == "fallo"


def test_sin_ventana_frena_por_seguridad(monkeypatch):
    s = Sim(monkeypatch, abre_en=999.0)
    p = s.pescador(max_sin_ventana=3, espera_ventana=2.0)
    p.parado = lambda: len(p.res.historial) >= 10
    r = p.correr()
    assert r.rondas == 3 and "sin ventana" in (r.motivo_parada or "")


def test_fallos_seguidos_frenan(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=0)
    p = s.pescador(max_fallos=2)
    p.parado = lambda: p.res.rondas >= 10
    r = p.correr()
    assert r.fallos == 2 and "perdidas seguidas" in (r.motivo_parada or "")


def test_un_acierto_corta_la_racha_de_fallos(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    p = s.pescador(max_fallos=2)
    p.parado = lambda: p.res.rondas >= 4
    r = p.correr()
    assert r.aciertos == 4 and r.motivo_parada is None


def test_parado_corta_en_cualquier_punto(monkeypatch):
    s = Sim(monkeypatch)
    p = s.pescador()
    p.parado = lambda: True
    assert p.ronda() == "parado" and s.teclas == []


def test_sin_pez_visible_no_hace_clics(monkeypatch):
    s = Sim(monkeypatch, hay_pez=False)
    s.pescador().ronda()
    assert s.clics == []


def test_apunta_adelante_del_pez_en_movimiento(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    monkeypatch.setattr(pesca, "pez", lambda f: (100 + int(s.t * 100), 120))   # 100 px/s hacia la derecha
    s.pescador(jitter=0).ronda()
    assert len(s.clics) >= 2
    x, t = s.clics[-1][0], s.t_clics[-1]
    # el clic cae ~30 ms después de registrarse: debe apuntar a donde el pez está cuando cae, no al cuadro viejo
    assert abs(x - (100 + (t + 0.03) * 100)) < 8, (x, t)


def test_tres_golpes_son_acierto_aunque_no_se_vea_el_3_de_3(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=0, dura=6.0)
    s.golpe = lambda: int((s.t - s.lanzado_en) * 5) % 5 == 0       # pulsos del «Hit»: sube y baja varias veces
    p = s.pescador()
    assert p.ronda() == "acierto" and p.res.golpes[-1] >= 3


def test_tiempo_agotado_corta_aunque_la_ventana_siga_abierta(monkeypatch):
    s = Sim(monkeypatch, dura=999.0, cuenta_final=0)
    s.pez_dentro = False                                          # nunca toca nada
    p = s.pescador(minijuego_max=5.0)
    assert p.ronda() == "fallo" and s.t < 20


def test_foco_perdido_en_pleno_minijuego_frena_sin_mas_clics(monkeypatch):
    s = Sim(monkeypatch, dura=30.0)
    p = s.pescador()
    p.parado = lambda: len(s.clics) >= 1                          # la guardia frena apenas hubo un clic
    p.ronda()
    assert len(s.clics) == 1


def test_el_diario_recibe_eventos_y_casos(monkeypatch):
    s = Sim(monkeypatch, abre_en=999.0)
    ev, cs = [], []
    p = s.pescador(max_sin_ventana=1, espera_ventana=1.0)
    p.evento = lambda n, **d: ev.append((n, d))
    p.caso = lambda m, f, **c: cs.append(m)
    p.correr()
    assert ev and ev[0][0] == "ronda" and ev[0][1]["resultado"] == "sin_ventana"
    assert cs == ["pesca_sin_ventana"]


def test_completar_el_minijuego_no_es_haber_pescado(monkeypatch):
    for veredicto, capturas, sin_pez in ((True, 1, 0), (False, 0, 1), (None, 0, 0)):
        s = Sim(monkeypatch, cuenta_final=2)
        p = s.pescador()
        p.capturado = lambda f, v=veredicto: v
        assert p.ronda() == "acierto"
        assert (p.res.capturas, p.res.sin_pez) == (capturas, sin_pez)


def test_sin_detector_no_se_cuentan_capturas(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    p = s.pescador()
    p.ronda()
    assert (p.res.capturas, p.res.sin_pez) == (0, 0)


def test_sin_tecla_de_cebo_usa_el_clic_derecho_del_inventario(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    s.pescador(tecla_cebo="").ronda()
    assert s.clics_der == [(620, 235)] and s.teclas == ["space"]


def test_tras_un_golpe_espera_antes_de_tocar_de_nuevo(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=0, dura=12.0)
    golpes_t = []
    s.golpe = lambda: any(g <= s.t - s.lanzado_en < g + 0.4 for g in (3.0, 7.0))     # dos «Hit» de 0,4 s
    p = s.pescador(enfriar_tras_golpe=1.35)
    p.ronda()
    inicio = s.lanzado_en + s.abre_en
    for g in (3.0, 7.0):
        t_hit = s.lanzado_en + g
        entre = [t for t in s.t_clics if t_hit <= t < t_hit + 1.3]
        assert entre == [], (g, entre)                    # nada de clics dentro del bloqueo
    assert any(t > s.lanzado_en + 4.5 for t in s.t_clics)   # y después sigue tocando


def test_el_cebo_y_el_espacio_no_van_pegados(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    marcas = []
    p = s.pescador(espera_cebo=2.0)
    p.tecla = lambda k: (marcas.append((k, s.t)), s.tecla(k))
    p.ronda()
    (_k1, t1), (_k2, t2) = marcas[:2]
    assert 1.6 <= t2 - t1 <= 2.5


def _tele(s, **cfg):
    p = s.pescador(**cfg)
    s.sigue, s.pulsos = [], []
    p.seguir = lambda x, y: s.sigue.append((x, y, s.t))
    p.pulsar = lambda: (s.pulsos.append(s.t), s.dormir(0.02))
    return p


def test_teledirigido_el_cursor_persigue_al_pez_en_cada_cuadro(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=0, dura=4.0)
    monkeypatch.setattr(pesca, "pez", lambda f: (100 + int(s.t * 50), 120))
    p = _tele(s)
    p.ronda()
    assert len(s.sigue) >= 40                                   # una posición por cuadro, no solo al clic
    xs = [x for x, _y, _t in s.sigue]
    assert xs == sorted(xs) and xs[-1] - xs[0] > 100            # sigue la trayectoria del pez
    assert s.clics == []                                        # no usa el clic con curva


def test_teledirigido_pulsa_solo_con_el_circulo_rosado_y_respeta_el_enfriamiento(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=0, dura=6.0)
    s.pez_dentro = False
    p = _tele(s)
    p.ronda()
    assert s.pulsos == [] and s.sigue                           # persigue igual, pero no toca con el círculo blanco
    s2 = Sim(monkeypatch, cuenta_final=0, dura=8.0)
    s2.golpe = lambda: 3.0 <= s2.t - s2.lanzado_en < 3.4
    p2 = _tele(s2, enfriar_tras_golpe=1.35)
    p2.ronda()
    t_hit = s2.lanzado_en + 3.0
    assert not [t for t in s2.pulsos if t_hit <= t < t_hit + 1.3]
    assert any(t > t_hit + 1.3 for t in s2.pulsos)


def test_si_una_tecla_de_cebo_no_engancha_prueba_con_la_otra(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    sin_cebo = {"f1"}                                     # F1 ya no tiene cebo: ESPACIO no abre la ventana
    orig = s.tecla
    ultima = {}

    def tecla(k):
        if k in ("f1", "f2"):
            ultima["cebo"] = k
        if k == "space" and ultima.get("cebo") in sin_cebo:
            s.lanzado_en = None                           # no hay ventana
        else:
            orig(k)
        if k != "space":
            s.teclas.append(k)
    p = s.pescador(tecla_cebo_alternas=("f2",), espera_ventana=3.0)
    p.tecla = tecla
    assert p.ronda() == "sin_ventana"                     # F1 vacía
    assert p.ronda() == "acierto"                         # pasó a F2 (los peces pequeños)
    assert ultima["cebo"] == "f2"


def test_con_dos_teclas_el_tope_de_sin_ventana_se_duplica(monkeypatch):
    s = Sim(monkeypatch, abre_en=999.0)
    p = s.pescador(tecla_cebo_alternas=("f2",), max_sin_ventana=2, espera_ventana=1.0)
    p.parado = lambda: p.res.rondas >= 20
    r = p.correr()
    assert r.rondas == 4 and "sin ventana" in (r.motivo_parada or "")


def test_usa_el_pez_pequeno_como_cebo_si_esta_en_el_inventario(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    p = s.pescador()
    p.buscar_pez = lambda f: (700, 300)
    assert p.ronda() == "acierto"
    assert s.clics_der == [(700, 300)] and s.teclas == ["space"]     # clic der. sobre el pez, sin tocar F1


def test_sin_pez_pequeno_usa_la_tecla_de_siempre(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    p = s.pescador()
    p.buscar_pez = lambda f: None
    p.ronda()
    assert s.clics_der == [] and s.teclas == ["f1", "space"]


def test_si_el_pez_no_engancha_se_descarta_y_vuelve_a_las_teclas(monkeypatch):
    s = Sim(monkeypatch, abre_en=999.0)
    ev = []
    p = s.pescador(espera_ventana=1.0)
    p.buscar_pez = lambda f: (700, 300)
    p.evento = lambda n, **d: ev.append(n)
    assert p.ronda() == "sin_ventana"
    p.ronda()
    assert "cebo_pez_descartado" in ev and s.teclas[-2:] == ["f1", "space"]


def test_cebo_pez_apagado_no_mira_el_inventario(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    p = s.pescador(cebo_pez=False)
    p.buscar_pez = lambda f: (700, 300)
    p.ronda()
    assert s.clics_der == [] and s.teclas == ["f1", "space"]


def test_atun_dorado_elige_la_opcion_configurada(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    vistas = []
    estado = {"hay": True}

    def atun(frame, opcion):
        vistas.append(opcion)
        if estado["hay"]:
            estado["hay"] = False                       # al hacer clic la ventana se cierra
            return (401, 170)
        return None
    p = s.pescador()
    p.buscar_atun = atun
    assert p.ronda() == "acierto"
    assert p.res.atunes == 1 and (401, 170) in s.clics and set(vistas) == {"abrir"}


def test_atun_dorado_con_otra_opcion_y_si_tapa_la_pantalla_sigue_esperando(monkeypatch):
    s = Sim(monkeypatch, cuenta_final=2)
    vistas = []
    p = s.pescador(atun_dorado="liberar")
    p.buscar_atun = lambda f, o: (vistas.append(o), None)[1]
    p.ronda()
    assert set(vistas) == {"liberar"} and p.res.atunes == 0


def test_sin_carnada_lo_dice_al_primer_lanzamiento(monkeypatch):
    """Mateo, 27/12: que avise cuando se queda sin carnada (el aviso va al celular con el motivo de la parada)."""
    s = Sim(monkeypatch, abre_en=999.0)
    p = s.pescador(espera_ventana=2.0)
    p.tecla_vacia = lambda f, k: True
    r = p.correr()
    assert r.rondas == 1 and "sin carnada (F1" in r.motivo_parada


def test_con_carnada_a_la_vista_no_dice_que_falta(monkeypatch):
    for ve in (False, None):                               # hay, o no se sabe: sigue el freno de siempre
        s = Sim(monkeypatch, abre_en=999.0)
        p = s.pescador(max_sin_ventana=3, espera_ventana=2.0)
        p.tecla_vacia = lambda f, k: ve
        r = p.correr()
        assert r.rondas == 3 and "carnada" not in r.motivo_parada
    s = Sim(monkeypatch, abre_en=999.0)                     # F1 vacía, pero queda un pez pequeño para usar de cebo
    p = s.pescador()
    p.tecla_vacia, p.buscar_pez = (lambda f, k: True), (lambda f: (650, 300))
    assert not p.sin_carnada()


def test_casilla_del_acceso_rapido_vacia_o_con_carnada():
    from pathlib import Path
    import cv2
    import numpy as np
    f = np.zeros((600, 800, 3), np.uint8)
    assert pesca.acceso_vacio(f, "f1") is None              # la barra no se ve
    f[560:600, 450:600] = cv2.imread(str(Path(__file__).parent / "fixtures" / "pesca" / "barra_accesos.png"))
    assert [pesca.acceso_vacio(f, k) for k in ("f1", "f2", "f3", "f4", "5")] == [False, True, False, True, None]


LUGAR = "Antes de ir a pescar, asegúrate de que tienes suficiente espacio en el inventario."


def test_que_dice_el_juego():
    from core.mensajes_pesca import LLENO, OTRO, que_dice
    assert que_dice(["Has enganchado Gusano al anzuelo como cebo.", LUGAR]) == (LLENO, LUGAR)
    assert que_dice(["Cambias el actual Cebo por Gusano.", "La longitud del pez capturado es de 5.30cm."]) is None
    assert que_dice(["Pepe : no tengo suficiente espacio en el inventario", "Ana : vamos a pescar"]) is None      # jugadores
    assert que_dice(["Necesitas una caña de pescar."])[0] == OTRO and que_dice([]) is None


def test_sin_lugar_limpia_y_sigue_y_si_no_alcanza_lo_dice(monkeypatch):
    from core.mensajes_pesca import LLENO
    for libera in (True, False):
        s = Sim(monkeypatch, abre_en=999.0)
        p, limpiezas = s.pescador(espera_ventana=4.0), []

        def limpiar():
            limpiezas.append(p.res.rondas)
            if libera:
                s.abre_en = 1.0
        p.limpiar, p.cada_limpieza = limpiar, 70
        p.mensaje = lambda cuadros: (LLENO, LUGAR) if len(cuadros) == 3 else None
        p._ult_limpieza = 0
        p.parado = lambda: p.res.aciertos >= 2
        r = p.correr()
        assert limpiezas[0] == 1
        assert (r.motivo_parada is None and r.aciertos == 2) if libera else (r.rondas == 2 and "está lleno" in r.motivo_parada)


def test_la_parada_dice_lo_que_dijo_el_juego(monkeypatch):
    s = Sim(monkeypatch, abre_en=999.0)
    p = s.pescador(espera_ventana=2.0)
    p.mensaje = lambda cuadros: ("otro", "Necesitas una caña de pescar.")
    assert "Necesitas una caña" in p.correr().motivo_parada
