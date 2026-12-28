import math

from core.camino import Camino
from core.mapa import Mapa


class Mundo:
    """Personaje simulado: W avanza hacia donde mira, A/D giran (como en el cliente real)."""

    def __init__(self, pos=(100.0, 800.0), rumbo=40.0, muro_x=None, vel=12.0, giro_d=140.0, giro_e=90.0):
        self.pos, self.t, self.vel, self.muro_x = list(pos), 0.0, vel, muro_x
        self.rumbo = math.radians(rumbo)
        self.giro_e = math.radians(giro_e)       # rad/s con E (Q gira al revés), también con la W apretada
        self.giro_d = math.radians(giro_d)       # rad/s con D
        self.teclas = set()
        self.leyendo = True

    def apretar(self, t): self.teclas.add(t)
    def soltar(self, t): self.teclas.discard(t)
    def reloj(self): return self.t

    def dormir(self, s):
        if "d" in self.teclas: self.rumbo += self.giro_d * s
        if "a" in self.teclas: self.rumbo -= self.giro_d * s
        if "e" in self.teclas: self.rumbo += self.giro_e * s
        if "q" in self.teclas: self.rumbo -= self.giro_e * s
        if "w" in self.teclas:
            nx = self.pos[0] + math.cos(self.rumbo) * self.vel * s
            ny = self.pos[1] + math.sin(self.rumbo) * self.vel * s
            if self.muro_x is None or nx < self.muro_x:
                self.pos = [nx, ny]
        self.t += s

    def leer(self):
        return (round(self.pos[0]), round(self.pos[1])) if self.leyendo else None


def camino(mundo, mapa=None, **kw):
    return Camino(mundo.leer, mundo.apretar, mundo.soltar, mapa, mundo.dormir, mundo.reloj, avisar=lambda s: None, **kw)


def test_calibra_velocidad_y_sentido_de_giro():
    for giro in (140.0, -140.0):
        m = Mundo(giro_d=giro)
        c = camino(m)
        assert c.calibrar()
        assert abs(c.velocidad - 12) < 3
        assert (c.giro_d > 0) == (giro > 0) and abs(math.degrees(abs(c.giro_d)) - 140) < 45
        assert not m.teclas


def test_llega_al_destino_mirando_para_cualquier_lado():
    for rumbo in (0, 40, 130, 250):
        m = Mundo(rumbo=rumbo)
        c = camino(m)
        assert c.calibrar()
        assert c.ir_a((180, 760)) == "llego", rumbo
        assert math.hypot(m.pos[0] - 180, m.pos[1] - 760) <= 9
        assert not m.teclas


def _portal():
    mapa = Mapa("t")
    for v in [(130, 770), (150, 770), (150, 790), (130, 790)]:
        mapa.marcar_vertice(*v)
    mapa.cerrar_zona("portal")
    return mapa


def test_rechaza_un_destino_dentro_de_una_zona_prohibida_sin_moverse():
    m = Mundo(pos=(100, 800))
    c = camino(m, _portal())
    c.rumbo, c.giro_d, c.velocidad = m.rumbo, m.giro_d, m.vel
    inicio = list(m.pos)
    assert c.ir_a((140, 780)) == "ruta_prohibida"
    assert m.pos == inicio and not m.teclas


def test_rodea_una_zona_prohibida_que_cruza_la_recta_sin_pisarla():
    mapa = _portal()
    m = Mundo(pos=(100, 800), rumbo=0)
    c = camino(m, mapa)
    c.rumbo, c.giro_d, c.velocidad = m.rumbo, m.giro_d, m.vel
    pasos = c.planificar((100, 780), (180, 780))
    assert pasos and pasos[-1] == (180, 780)
    ancla = (100, 780)
    for p in pasos:                                   # ningún tramo de la ruta toca la zona
        assert not c.ruta_cruza_zona(ancla, p)
        ancla = p
    r = c.ir_a((180, 780), tiempo_max=120)
    assert r == "llego"
    assert math.hypot(m.pos[0] - 180, m.pos[1] - 780) <= 9
    assert not mapa.en_zona_prohibida(*m.pos)


def test_rodea_una_escalera_angosta():
    mapa = Mapa("t")
    for v in [(138, 700), (142, 700), (142, 760), (138, 760)]:     # una tira de 4 u de ancho
        mapa.marcar_vertice(*v)
    mapa.cerrar_zona("escalera")
    m = Mundo(pos=(100, 730), rumbo=0)
    c = camino(m, mapa)
    pasos = c.planificar((100, 730), (180, 730))
    assert pasos and pasos[-1] == (180, 730)
    ancla = (100, 730)
    for p in pasos:
        assert not c.ruta_cruza_zona(ancla, p)
        ancla = p


def test_si_un_muro_lo_traba_rodea_y_al_final_se_rinde_marcando_celdas_bloqueadas():
    mapa = Mapa("t")
    m = Mundo(pos=(100, 800), rumbo=0, muro_x=130)
    c = camino(m, mapa)
    c.rumbo, c.giro_d, c.velocidad = m.rumbo, m.giro_d, m.vel
    assert c.ir_a((200, 800), tiempo_max=60) == "trabado"
    assert any(v == "b" for v in mapa.celdas.values())
    assert not m.teclas


def test_si_pierde_la_posicion_se_frena():
    m = Mundo(rumbo=0)
    c = camino(m)
    c.rumbo, c.giro_d, c.velocidad = m.rumbo, m.giro_d, m.vel
    m.leyendo = False
    assert c.ir_a((200, 800)) == "sin_posicion"


def test_aborta_cuando_se_lo_piden():
    m = Mundo(rumbo=0)
    c = camino(m, abortar=lambda: m.t > 2)
    c.rumbo, c.giro_d, c.velocidad = m.rumbo, m.giro_d, m.vel
    assert c.ir_a((400, 800)) == "abortado" and not m.teclas


# ---- trabado por un mob: no es terreno, no se marca -------------------------------------------------

def _listo(m, mapa, **kw):
    c = camino(m, mapa, **kw)
    c.rumbo, c.giro_d, c.velocidad = m.rumbo, m.giro_d, m.vel
    return c


def test_trabado_con_un_mob_cerca_no_marca_bloqueo_y_espera():
    mapa = Mapa("t")
    m = Mundo(pos=(100, 800), rumbo=0, muro_x=130)          # el «muro» es el mob parado adelante
    c = _listo(m, mapa, cerca=lambda: True, espera_mob=3.0, max_esperas_mob=4)
    avisos = []
    c.avisar = avisos.append
    assert c.ir_a((200, 800), tiempo_max=120) == "trabado_por_mob"
    assert not any(v == "b" for v in mapa.celdas.values()), "marcó bloqueada una celda por culpa de un mob"
    assert sum("Trabado por mob" in a for a in avisos) == 4
    assert m.t >= 3.0 * 3                                      # esperó entre intento e intento
    assert not m.teclas


def test_si_el_mob_se_va_sigue_y_llega_sin_haber_marcado_nada():
    class MundoMob(Mundo):
        def dormir(self, s):
            super().dormir(s)
            if self.t > 9:                                     # el mob se corre
                self.muro_x = None

    mapa = Mapa("t")
    m = MundoMob(pos=(100, 800), rumbo=0, muro_x=130)
    c = _listo(m, mapa, cerca=lambda: m.muro_x is not None, espera_mob=3.0, max_esperas_mob=8)
    assert c.ir_a((200, 800), tiempo_max=120) == "llego"
    assert not any(v == "b" for v in mapa.celdas.values())


def test_sin_nadie_cerca_se_traba_y_marca_como_siempre():
    mapa = Mapa("t")
    m = Mundo(pos=(100, 800), rumbo=0, muro_x=130)
    c = _listo(m, mapa, cerca=lambda: False)
    assert c.ir_a((200, 800), tiempo_max=60) == "trabado"
    assert any(v == "b" for v in mapa.celdas.values())


def test_si_la_vista_falla_no_frena_ni_inventa_mobs():
    def rota():
        raise RuntimeError("captura caída")

    mapa = Mapa("t")
    m = Mundo(pos=(100, 800), rumbo=0, muro_x=130)
    c = _listo(m, mapa, cerca=rota)
    assert c.ir_a((200, 800), tiempo_max=60) == "trabado"
    assert any(v == "b" for v in mapa.celdas.values())


# ---- zonas angostas (la línea de un acantilado) --------------------------------------------------

def test_una_zona_angosta_no_se_puede_saltar_ni_al_cruzar_en_diagonal():
    mapa = Mapa("t")
    for v in [(100, 800), (140, 800), (140, 803), (100, 803)]:           # una línea de 3 unidades de ancho
        mapa.marcar_vertice(*v)
    mapa.cerrar_zona("acantilado")
    c = camino(Mundo(), mapa)
    for ang in range(0, 360, 15):
        a = math.radians(ang)
        d = (120 + 40 * math.cos(a), 801.5 + 40 * math.sin(a))
        o = (120 - 40 * math.cos(a), 801.5 - 40 * math.sin(a))
        assert c.ruta_cruza_zona(o, d) == "acantilado", f"se coló a {ang}°"


def test_el_hueco_de_la_escalera_en_una_linea_si_se_puede_cruzar():
    mapa = Mapa("t")
    for nombre, (x0, x1) in {"oeste": (84, 158), "este": (165, 244)}.items():
        for v in [(x0, 868), (x1, 868), (x1, 872), (x0, 872)]:
            mapa.marcar_vertice(*v)
        mapa.cerrar_zona(nombre)
    c = camino(Mundo(), mapa)
    assert c.ruta_cruza_zona((161, 850), (161, 890)) is None             # por el hueco de 7 unidades
    assert c.ruta_cruza_zona((120, 850), (120, 890)) == "oeste"
    assert c.ruta_cruza_zona((200, 850), (200, 890)) == "este"


def _pared():
    mapa = Mapa("t")
    for v in [(130, 780), (133, 780), (133, 820), (130, 820)]:           # pared de 3 unidades de ancho
        mapa.marcar_vertice(*v)
    mapa.cerrar_zona("pared")
    return mapa


def test_en_linea_recta_se_frena_antes_de_cruzar_una_zona_angosta():
    m = Mundo(pos=(100, 800), rumbo=0)
    c = _listo(m, _pared())
    assert c._ir_recto((200, 800), tiempo_max=60) == "ruta_prohibida"
    assert m.pos[0] < 130


def test_ir_a_rodea_la_pared_y_llega_sin_pisarla():
    mapa = _pared()
    m = Mundo(pos=(100, 800), rumbo=0)
    c = _listo(m, mapa)
    assert c.ir_a((200, 800), tiempo_max=120) == "llego"
    assert math.hypot(m.pos[0] - 200, m.pos[1] - 800) <= 9
    assert not mapa.en_zona_prohibida(*m.pos)


def test_si_el_rumbo_se_desvia_hacia_la_zona_replanifica_y_llega():
    mapa = _pared()
    m = Mundo(pos=(100, 800), rumbo=0)
    c = _listo(m, mapa)
    c.rumbo += math.radians(25)                         # el rumbo calibrado está corrido: se desvía hacia la pared
    r = c.ir_a((200, 800), tiempo_max=150)
    assert r == "llego" and not mapa.en_zona_prohibida(*m.pos)


def _contando_w(m):
    pulsos = []
    orig = m.apretar
    m.apretar = lambda t: (pulsos.append(m.t) if t == "w" and "w" not in m.teclas else None, orig(t))[1]
    return pulsos


def test_en_campo_abierto_camina_con_pocos_tramos_largos():
    m = Mundo(pos=(100, 800), rumbo=0)
    pulsos = _contando_w(m)
    c = _listo(m, Mapa("t"))
    assert c.ir_a((200, 800), tiempo_max=60) == "llego"
    assert len(pulsos) <= 5, f"{len(pulsos)} tramos: demasiado frena-arranca"


def test_con_una_zona_cerca_del_camino_va_en_tramos_cortos():
    mapa = Mapa("t")
    for v in [(140, 805), (160, 805), (160, 815), (140, 815)]:        # a 5 unidades del camino
        mapa.marcar_vertice(*v)
    mapa.cerrar_zona("cerca")
    m = Mundo(pos=(100, 800), rumbo=0)
    pulsos = _contando_w(m)
    c = _listo(m, mapa)
    assert c.ir_a((200, 800), tiempo_max=90) == "llego"
    assert len(pulsos) > 5
    assert not mapa.en_zona_prohibida(*m.pos)


class MundoConRecorrido(Mundo):
    """Suma cuánto camina de verdad, para detectar vueltas."""
    recorrido = 0.0

    def dormir(self, s):
        antes = tuple(self.pos)
        super().dormir(s)
        self.recorrido += math.hypot(self.pos[0] - antes[0], self.pos[1] - antes[1])


def _directo(rumbo_real, rumbo_creido, giro_creido_factor=1.0, destino=(180.0, 770.0), tol=4.0):
    m = MundoConRecorrido(pos=(100, 800), rumbo=rumbo_real)
    pulsos = _contando_w(m)
    c = camino(m, Mapa("t"))
    c.rumbo, c.giro_d, c.velocidad = math.radians(rumbo_creido), m.giro_d * giro_creido_factor, m.vel
    r = c.ir_a(destino, tolerancia=tol, tiempo_max=60)
    return r, m, pulsos


def test_va_directo_sin_dar_vueltas_aunque_el_rumbo_creido_este_corrido_40_grados():
    r, m, pulsos = _directo(rumbo_real=0, rumbo_creido=40)
    assert r == "llego"
    assert math.hypot(m.pos[0] - 180, m.pos[1] - 770) <= 6
    recta = math.hypot(80, 30)
    assert m.recorrido <= recta * 1.25, f"caminó {m.recorrido:.0f} para {recta:.0f} en línea recta"
    assert len(pulsos) <= 4


def test_va_directo_con_la_calibracion_del_giro_imprecisa():
    for factor in (0.7, 1.3):
        r, m, pulsos = _directo(rumbo_real=200, rumbo_creido=200, giro_creido_factor=factor)
        assert r == "llego", factor
        assert m.recorrido <= math.hypot(80, 30) * 1.7, f"{factor}: caminó {m.recorrido:.0f}"


def test_con_tolerancia_chica_no_orbita_el_destino():
    for rumbo in (0, 90, 180, 270):
        r, m, _p = _directo(rumbo_real=rumbo, rumbo_creido=rumbo, destino=(150.0, 800.0), tol=3.0)
        assert r == "llego", rumbo
        assert m.recorrido <= 50 * 1.5, f"rumbo {rumbo}: caminó {m.recorrido:.0f} para 50"


def test_mide_la_posicion_pocas_veces_en_un_camino_despejado():
    m = MundoConRecorrido(pos=(100, 800), rumbo=0)
    lecturas = []
    orig = m.leer
    m.leer = lambda: (lecturas.append(m.t), orig())[1]
    c = _listo(m, Mapa("t"))
    c._t_rumbo = c.reloj()                                   # rumbo recién medido: sin paso de prueba
    assert c.ir_a((220, 800), tolerancia=4, tiempo_max=60) == "llego"
    assert len(lecturas) <= 8, f"{len(lecturas)} lecturas de posición para 120 unidades"
    assert m.recorrido <= 120 * 1.2


# ---- Q/E con la W apretada, esquinas y atajos ---------------------------------------------------------

def test_calibra_cuanto_y_para_donde_giran_q_e_con_la_w_apretada():
    for giro in (90.0, -90.0):
        m = Mundo(giro_e=giro)
        c = camino(m)
        assert c.calibrar() and c.calibrar_marcha()
        assert (c.giro_marcha > 0) == (giro > 0) and abs(math.degrees(abs(c.giro_marcha)) - 90) < 30
        assert not m.teclas


def test_guiado_camina_con_la_w_siempre_apretada_y_corrige_con_q_e_sin_frenar():
    m = MundoConRecorrido(pos=(100, 800), rumbo=0)
    pulsos = _contando_w(m)
    c = _listo(m, Mapa("t"))
    assert c.calibrar_marcha()
    c.rumbo, c._t_rumbo = math.radians(40), c.reloj()            # cree que mira 40° corrido
    antes, recorrido0 = len(pulsos), m.recorrido
    assert c.ir_a((200, 770), tolerancia=4, tiempo_max=60) == "llego"
    assert math.hypot(m.pos[0] - 200, m.pos[1] - 770) <= 6
    assert len(pulsos) - antes <= 6, f"{len(pulsos) - antes} arranques de W"      # no frena entre correcciones (solo al llegar, a pulsos)
    assert m.recorrido - recorrido0 <= math.hypot(100, 30) * 1.4
    assert not m.teclas


def test_guiado_con_q_e_invertidos_tambien_llega():
    m = MundoConRecorrido(pos=(100, 800), rumbo=90, giro_e=-90.0)
    c = _listo(m, Mapa("t"))
    assert c.calibrar_marcha()
    c.rumbo, c._t_rumbo = math.radians(90), c.reloj()
    assert c.ir_a((180, 760), tolerancia=4, tiempo_max=60) == "llego"


def test_liberar_sale_de_una_esquina_girando_hasta_poder_avanzar():
    m = Mundo(pos=(129.0, 800.0), rumbo=0, muro_x=129.5)           # de frente a un muro: W no mueve nada
    c = _listo(m, Mapa("t"))
    assert c.liberar() is True
    assert m.pos[0] < 129 or abs(m.pos[1] - 800) > 3
    assert not m.teclas


def test_los_atajos_del_rodeo_no_rozan_la_esquina_de_una_zona():
    mapa = _portal()
    c = camino(Mundo(pos=(100, 780)), mapa)
    pasos = c.planificar((100, 780), (180, 780))
    ancla = (100, 780)
    for p in pasos:
        assert c._despejado(ancla, p, 2.5)
        ancla = p


def test_una_recta_pegada_a_la_zona_replanifica_en_vez_de_rendirse():
    # Semilla 1 de la medición: la recta pasa a ~3 u de la esquina, el rumbo se arrima y «ruta_prohibida» era final.
    mapa = _portal()
    m = Mundo(pos=(100, 800), rumbo=48.37)
    c = camino(m, mapa)
    assert c.calibrar() and c.calibrar_marcha()
    assert c.ir_a((180.0, 780.0), tolerancia=4, tiempo_max=120) == "llego"
    assert math.hypot(m.pos[0] - 180, m.pos[1] - 780) <= 9
    assert not mapa.en_zona_prohibida(*m.pos)


class MundoLento(MundoConRecorrido):
    """Como el juego real: la lectura de la posición tarda y llega vieja, con el personaje ya más adelante."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.minima = float("inf")
        self.meta = (0.0, 0.0)

    def dormir(self, s):
        super().dormir(s)
        self.minima = min(self.minima, math.hypot(self.pos[0] - self.meta[0], self.pos[1] - self.meta[1]))

    def leer(self):
        p = super().leer()
        self.dormir(0.8)
        return p


def test_no_se_pasa_de_largo_ni_choca_con_el_destino_aunque_la_lectura_tarde():
    # Con la W apretada y una lectura de ~1 s a 6 u/s, el personaje llegaba hasta encima de la veta.
    for humano in (False, True):
        m = MundoLento(pos=(100, 800), rumbo=0, vel=6.0)
        m.meta = (160.0, 800.0)
        c = _listo(m, Mapa("t"))
        assert c.calibrar_marcha()
        c.humano = humano
        c._t_rumbo = c.reloj()
        m.minima = float("inf")
        assert c.ir_a(m.meta, tolerancia=4, tiempo_max=90) == "llego", f"humano={humano}"
        assert m.minima >= 1.5, f"humano={humano}: llegó a {m.minima:.1f} u del destino"
        assert not m.teclas


def test_con_alguien_cerca_aprende_el_giro_real_y_llega_en_vez_de_dar_vueltas():
    # Parado, A/D giran el doble de lo calibrado (caminando): sin aprender, el modo de corrección orbitaba el destino.
    for factor in (0.5, 2.0, 3.0):
        m = MundoLento(pos=(130, 796), rumbo=200, vel=7.0, giro_d=43 * factor)
        m.meta = (95.0, 829.0)
        c = camino(m, Mapa("t"), cerca=lambda: True)
        c.rumbo, c.velocidad, c.giro_d = m.rumbo, 7.0, math.radians(43)
        assert c.ir_a(m.meta, tolerancia=3, tiempo_max=60) == "llego", f"giro real x{factor}"
        assert not m.teclas


def test_calibra_el_giro_por_imagen_sin_leer_posiciones():
    m = Mundo(pos=(100, 800), rumbo=0, giro_d=43.0, giro_e=92.0)
    c = camino(m)
    assert c.calibrar() and c.calibrar_marcha()
    c.giro_d = math.radians(23)                      # lo que dio una calibración ruidosa por posición

    def medir(tecla, seg):                           # la «imagen» gira lo que gira el personaje, con 0,05 s de demora de la tecla
        g = {"d": m.giro_d, "e": m.giro_e}[tecla] * max(0.0, seg - 0.05)
        m.rumbo += g
        m.t += seg
        return g

    c.medir_giro = medir
    assert c.calibrar_giro_imagen()
    assert abs(math.degrees(c.giro_d) - 43) < 2
    assert c.teclas_marcha == ("e", "q") and abs(math.degrees(c.giro_marcha) - 92) < 3


def test_sin_medidor_o_sin_giro_medible_deja_la_calibracion_como_estaba():
    m = Mundo(pos=(100, 800), rumbo=0)
    c = camino(m)
    assert c.calibrar()
    antes = c.giro_d
    assert not c.calibrar_giro_imagen()
    c.medir_giro = lambda t, s: None
    assert not c.calibrar_giro_imagen() and c.giro_d == antes


# ---- ruta primero, después el viaje (W + Q/E) ------------------------------------------------------

def _viajero(m, mapa, pos, **kw):
    c = camino(m, mapa, **kw)
    assert c.calibrar() and c.calibrar_marcha()
    m.pos, m.rumbo = list(pos), 0.0                  # la calibración mueve al personaje: se lo vuelve a poner
    c.rumbo, c._t_rumbo = 0.0, c.reloj()
    c.ruta_primero = True
    c.humano = True
    c.azar = __import__("random").Random(7)
    return c


class _SinAD(Mundo):
    """Anota si alguna vez se apretó A o D, y las posiciones donde ya se movió."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.usadas, self.moviendo_desde = set(), None
    def apretar(self, t):
        self.usadas.add(t)
        if t == "w" and self.moviendo_desde is None:
            self.moviendo_desde = self.t
        super().apretar(t)


def test_traza_y_muestra_la_ruta_antes_de_apretar_la_primera_tecla():
    mapa = _portal()
    m = _SinAD(pos=(100, 800), rumbo=0)
    c = _viajero(m, mapa, (100, 780))
    m.usadas.clear(); m.moviendo_desde = None
    vistas = []
    c.espera_ruta = 2.0
    c.al_planear = lambda pos, ruta: vistas.append((m.t, pos, list(ruta), set(m.usadas)))
    assert c.ir_a((180, 780), tolerancia=4, tiempo_max=120) == "llego"
    assert vistas, "no se mostró la ruta"
    t_ruta, pos, ruta, teclas_antes = vistas[0]
    assert ruta and ruta[-1] == (180, 780)
    assert not teclas_antes, f"ya había apretado {teclas_antes} antes de mostrar la ruta"
    assert m.moviendo_desde >= t_ruta + 2.0 - 1e-6, "arrancó sin esperar a que se vea la ruta"
    assert not (m.usadas & {"a", "d"}), f"usó {m.usadas & {'a', 'd'}}: solo W y Q/E"
    assert not mapa.en_zona_prohibida(*m.pos)


def test_rodea_la_zona_con_w_y_q_e_sin_recalcular_en_el_camino():
    mapa = _portal()
    m = _SinAD(pos=(100, 800), rumbo=0)
    c = _viajero(m, mapa, (100, 780))
    n = []
    c.al_planear = lambda pos, ruta: n.append(len(ruta))
    assert c.ir_a((180, 780), tolerancia=4, tiempo_max=120) == "llego"
    assert len(n) == 1, f"recalculó la ruta {len(n)} veces"
    assert len(n) and n[0] >= 2


def test_si_arranca_dentro_de_una_zona_sale_y_vuelve_a_empezar():
    mapa = _portal()
    m = _SinAD(pos=(100, 780), rumbo=0)
    c = _viajero(m, mapa, (140, 780))               # en el medio del portal
    m.usadas.clear()
    assert mapa.en_zona_prohibida(*m.pos)
    assert c.ir_a((200, 780), tolerancia=4, tiempo_max=120) == "llego"
    assert not (m.usadas & {"a", "d"})


def test_sin_calibrar_q_e_no_camina():
    m = Mundo(pos=(100, 800), rumbo=0)
    c = camino(m, Mapa("t"))
    assert c.calibrar()
    c.ruta_primero = True
    inicio = list(m.pos)
    assert c.ir_a((200, 800)) == "sin_calibrar" and m.pos == inicio


def test_giro_por_imagen_que_contradice_a_la_posicion_se_descarta():
    m = Mundo(pos=(100, 800), rumbo=0, giro_d=43.0, giro_e=92.0)
    c = camino(m)
    assert c.calibrar() and c.calibrar_marcha()
    antes_d, antes_e = c.giro_d, c.giro_marcha

    def al_reves(tecla, seg):                        # lo que dio la medición del 07/12: D con el signo contrario
        m.t += seg
        return -math.radians(43) * max(0.0, seg - 0.05)

    c.medir_giro = al_reves
    assert not c.calibrar_giro_imagen()
    assert c.giro_d == antes_d and c.giro_marcha == antes_e


def test_calibracion_solo_w_da_rumbo_y_velocidad_sin_tocar_a_d():
    m = _SinAD(pos=(100, 800), rumbo=30.0, vel=7.0)
    c = camino(m)
    c.solo_marcha = True
    assert c.calibrar_solo_w()
    assert abs(c.velocidad - 7.0) < 1.5 and abs(math.degrees(c.rumbo) - 30) < 12
    assert not (m.usadas & {"a", "d", "q", "e"}) and not m.teclas


def test_con_solo_marcha_el_giro_por_imagen_no_necesita_medir_d():
    m = Mundo(pos=(100, 800), rumbo=0, giro_e=92.0)
    c = camino(m)
    c.solo_marcha = True
    assert c.calibrar_solo_w()
    llamadas = []

    def medir(tecla, seg):
        llamadas.append(tecla)
        g = {"d": 0.0, "e": m.giro_e}[tecla] * max(0.0, seg - 0.05)
        m.rumbo += g
        m.t += seg
        return g

    c.medir_giro = medir
    assert c.calibrar_giro_imagen() and set(llamadas) == {"e"}
    assert c.teclas_marcha == ("e", "q") and abs(math.degrees(c.giro_marcha) - 92) < 3


def test_traba_contra_muro_retrocede_y_no_marca_el_mapa_a_la_primera():
    m = Mundo(pos=(100.0, 800.0), rumbo=0)
    mapa = Mapa("t")
    c = camino(m, mapa)
    assert c.calibrar()
    m.muro_x = m.pos[0] + 1.0
    c.rumbo = 0.0
    c._t_rumbo = m.t
    antes = sum(1 for v in mapa.celdas.values() if v == "b")
    s_usada = []
    apretar = c._apretar
    c._apretar = lambda t: (s_usada.append(t), apretar(t))[1]
    c._destrabar()
    assert "s" in s_usada and c.rumbo is None and not m.teclas
    assert sum(1 for v in mapa.celdas.values() if v == "b") == antes


def test_con_mobs_encima_la_traba_espera_y_no_bloquea():
    m = Mundo(pos=(100.0, 800.0), rumbo=0, muro_x=102.0)
    mapa = Mapa("t")
    c = camino(m, mapa)
    c.hay_mobs = lambda: True
    c.espera_mobs = 2.0
    c.calibrar()
    c.ir_a((180, 800), tiempo_max=30)
    assert not any(v == "b" for v in mapa.celdas.values())


def test_registra_cuanto_cambia_la_imagen_caminando():
    m = Mundo()
    c = _viajero(m, Mapa("t"), (100.0, 800.0))
    c.medir_imagen = lambda: 3.14159
    c.espera_ruta = 0.0
    c.ir_a((260, 800), tiempo_max=60)
    assert c.cambios_imagen and set(c.cambios_imagen) == {3.14}


def test_la_imagen_quieta_con_w_apretada_corta_como_traba_sin_esperar_la_posicion():
    m = Mundo()
    c = _viajero(m, Mapa("t"), (100.0, 800.0))
    c.espera_ruta = 0.0
    lecturas = iter([30.0, 28.0, 31.0] + [0.3] * 50)
    c.medir_imagen = lambda: next(lecturas)
    c.traba_por_imagen = 6.0
    assert c._quieta_la_imagen() is False
    c.cambios_imagen = [30.0, 0.2, 0.1]
    assert c._quieta_la_imagen() is True
    c.cambios_imagen = [0.1, 30.0, 0.2]
    assert c._quieta_la_imagen() is False
    c.traba_por_imagen = 0.0
    c.cambios_imagen = [0.1, 0.1, 0.1]
    assert c._quieta_la_imagen() is False


class _ConPilar(Mundo):
    """Mundo con un pilar rectangular que frena al personaje, y anota si alguna vez lo tocó."""
    def __init__(self, pilar, **k):
        super().__init__(**k)
        self.pilar, self.choco = pilar, False

    def dormir(self, s):
        antes = list(self.pos)
        super().dormir(s)
        x0, y0, x1, y1 = self.pilar
        if x0 <= self.pos[0] <= x1 and y0 <= self.pos[1] <= y1:
            self.pos, self.choco = antes, True


def test_con_la_tasa_de_giro_mal_calibrada_no_sale_desviado_contra_el_pilar():
    """Caso real (08/12): giro calibrado al doble del real → el giro de arranque se quedaba corto, salía 70° desviado
    hacia el sur y chocaba con un pilar. Ahora gira, da un paso corto, mide hacia dónde mira y corrige antes de seguir."""
    for factor in (2.2, 3.0, 0.5):
        m = _ConPilar(pilar=(162, 856, 176, 872), pos=(161, 852), rumbo=79, vel=4.0, giro_e=70)
        c = camino(m, Mapa("t"))
        assert c.calibrar() and c.calibrar_marcha()
        m.pos, m.rumbo, m.choco = [161.0, 852.0], math.radians(79), False
        c.rumbo, c._t_rumbo, c.ruta_primero, c.humano = math.radians(79), c.reloj(), True, True
        c.giro_marcha *= factor                       # la calibración dice otra cosa que el juego
        assert c.ir_a((235, 852), tolerancia=4, tiempo_max=120) == "llego", factor
        assert not m.choco, f"factor {factor}: chocó con el pilar"


def test_una_traba_con_imagen_quieta_y_sin_mobs_marca_el_mapa_a_la_primera():
    """Pared real (imagen quieta con la W apretada, sin mobs): se marca al primer choque, no al segundo."""
    for quieta, marca in ((True, 1), (False, 0)):
        m = _ConPilar(pilar=(120, 790, 130, 810), pos=(100, 800), rumbo=0, vel=4.0)
        mapa = Mapa("t")
        c = _viajero(m, mapa, (100.0, 800.0))
        c.espera_ruta, c.max_reinicios, c.traba_por_imagen = 0.0, 0, 6.0
        estado = {"antes": None}
        dormir = m.dormir
        def dormir_y_medir(s, dormir=dormir):
            antes = tuple(m.pos)
            dormir(s)
            estado["quieta"] = tuple(m.pos) == antes
        c.dormir = dormir_y_medir
        c.medir_imagen = lambda: (0.1 if quieta and estado.get("quieta") else 30.0)
        c.ir_a((200, 800), tiempo_max=60)
        assert sum(1 for v in mapa.celdas.values() if v == "b") >= marca, (quieta, marca)
        if not quieta:
            assert sum(1 for v in mapa.celdas.values() if v == "b") == 0


def test_caminando_deja_el_turno_al_otro_cliente_sin_teclas_apretadas_y_llega():
    m = Mundo(rumbo=0)
    c = camino(m)
    cedidas = []
    c.ceder = lambda: cedidas.append(set(m.teclas))       # qué teclas había apretadas al ceder
    c.ceder_cada = 1.0
    assert c.calibrar()
    assert c.ir_a((180, 760)) == "llego"
    assert cedidas and all(not t for t in cedidas)


def test_recto_camina_derecho_sin_planificar_y_suelta_las_teclas():
    m = Mundo(rumbo=0)
    c = _viajero(m, None, (100, 800))
    c.planificar = lambda a, b, **k: (_ for _ in ()).throw(AssertionError("recto no planifica"))
    assert c.recto((100, 760)) == "llego"
    assert math.hypot(m.pos[0] - 100, m.pos[1] - 760) <= 6 and not m.teclas


def test_si_queda_justo_en_el_borde_de_una_zona_igual_sale():
    """3060, 11/12: en (154, 861), a 1 u del borde del sifón, «salir» daba por llegado el punto de afuera (a 3 u, dentro
    de la tolerancia) sin caminar, y el viaje terminaba en ruta_prohibida con el personaje quieto adentro."""
    mapa = _portal()
    m = _SinAD(pos=(100, 780), rumbo=0)
    c = _viajero(m, mapa, (140, 789))               # a 1 u del borde sur del portal (y 790)
    assert mapa.en_zona_prohibida(*m.pos)
    assert c.ir_a((140, 830), tolerancia=4, tiempo_max=120) == "llego"
    assert not mapa.en_zona_prohibida(*m.pos)


def test_si_la_salida_mas_cercana_esta_trabada_prueba_por_otro_lado():
    """En el borde del sifón la W no lo mueve (choca con la estructura): antes se rendía al primer intento y se quedaba
    quieta adentro con ruta_prohibida (3060, 11/12)."""
    mapa = _portal()                                 # x 130-150, y 770-790
    m = _SinAD(pos=(100, 780), rumbo=0)
    c = _viajero(m, mapa, (148, 786))                # a 2 u del borde este y 4 del sur
    m.muro_x = 149.0                                 # pero al este hay una pared
    assert c.ir_a((140, 830), tolerancia=4, tiempo_max=180) == "llego"
