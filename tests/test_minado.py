import math
import math
from pathlib import Path

import cv2
import numpy as np

from core.minado import Minero, buscar_roca, buscar_veta, confirma_nombre

DIR = Path(__file__).parent / "fixtures" / "minado"
SIN = cv2.imread(str(DIR / "roca_sin_nombre.png"))        # vista aérea, nombres apagados, mouse lejos
CON = cv2.imread(str(DIR / "roca_con_nombre.png"))        # igual, con el mouse encima: sale «Veta de Ébano»
VACIO = np.full(SIN.shape, (225, 225, 225), np.uint8)
CENTRO = (160, 115)


def test_encuentra_la_roca_por_la_forma():
    x, y = buscar_roca(SIN, CENTRO)
    assert abs(x - 148) <= 6 and abs(y - 115) <= 6          # no confunde la roca con el personaje de al lado


def test_sin_roca_no_encuentra_nada():
    assert buscar_roca(VACIO, CENTRO) is None


def test_el_nombre_aparece_solo_con_el_mouse_encima():
    assert not confirma_nombre(SIN, (148, 115))
    assert confirma_nombre(CON, (150, 104))
    assert buscar_veta(CON, (150, 104)) is not None


from core import chat as chatmod

FONDO = np.zeros((600, 800, 3), np.uint8)
COLOR_CHAT = (200, 200, 255)


def _linea(nombre):
    """Una línea del chat como imagen (máscara de la plantilla pintada de rosa); las desconocidas, un bloque de ruido."""
    if nombre in chatmod.plantillas():
        t = chatmod.plantillas()[nombre]
    else:
        t = (np.random.default_rng(abs(hash(nombre)) % 1000).random((8, 140)) > 0.5).astype(np.uint8)
    img = np.zeros(t.shape + (3,), np.uint8)
    img[t > 0] = COLOR_CHAT
    return img


class Juego:
    """Juego simulado: mina en DUR s, el mouse encima muestra el nombre, el chat se desplaza hacia arriba."""
    DUR = 12.0

    def __init__(self, resultados, z_para_recibir=3, deriva=0):
        self.dx, self.deriva = 0, deriva          # la cámara se corre `deriva` px después del primer clic
        self.resultados, self.t, self.lineas = list(resultados), 0.0, []
        self.mouse, self.pend, self.vivo = None, None, True
        self.eventos, self.zs, self.zs_desde_exito, self.z_para_recibir = [], 0, 0, z_para_recibir
        self.proximo = 0

    def mover(self, x, y):
        self.mouse = (x, y)

    def clic(self, x, y):
        self.eventos.append(("clic", self.t))
        self.eventos_pos = getattr(self, "eventos_pos", []) + [(x, y, self.dx)]
        self.mouse = (x, y)
        if len(self.eventos) == 1:
            self.dx = self.deriva
        if self.pend is None and self.proximo < len(self.resultados):
            self.pend = (self.t + self.DUR, self.resultados[self.proximo])
            self.proximo += 1

    def tecla(self, k):
        self.eventos.append(("z", self.t))
        self.zs += 1
        self.zs_desde_exito += 1
        if self.esperando_recibido and self.zs_desde_exito >= self.z_para_recibir:
            self.esperando_recibido = False
            self.lineas.append("recibido")

    esperando_recibido = False

    def dormir(self, s):
        self.t += s
        if self.pend and self.t >= self.pend[0]:
            tipo = self.pend[1]
            self.pend = None
            if tipo == "exito":
                self.lineas += ["satisfactoria", "puntos"]
                self.esperando_recibido, self.zs_desde_exito = True, 0
            else:
                self.lineas.append("fallo")
            if self.proximo >= len(self.resultados):
                self.vivo = False                     # la veta se agotó con ese último resultado

    tapada = (1e9, 1e9)                             # (desde, hasta): un mob parado encima de la roca la tapa
    tapada_hasta_giro = False                       # el mob tapa la roca hasta que se gira la cámara
    cartel_tapado_hasta_giro = False                # con el mouse encima el cartel es el del mob hasta girar la cámara
    giros = ()

    def girar(self, tecla):
        self.giros = (*self.giros, tecla)

    def capturar(self):
        f = FONDO.copy()
        if self.tapada[0] <= self.t < self.tapada[1] or (self.tapada_hasta_giro and self.t >= 13.0 and not self.giros and self.vivo):
            f[250:259, 322:350] = (51, 255, 152)         # «Lv NN» verde y nombre rojo de un mob cerca del personaje
            f[250:259, 352:430] = (9, 22, 235)
        elif self.vivo:
            encima = self.mouse is not None and abs(self.mouse[0] - (148 + self.dx)) <= 40 and abs(self.mouse[1] - 115) <= 40
            base = CON if encima and not (self.cartel_tapado_hasta_giro and not self.giros) else SIN
            f[:base.shape[0], self.dx:self.dx + base.shape[1]] = base
        for k, nombre in enumerate(reversed(self.lineas[-6:])):        # la más nueva abajo, las viejas suben
            img = _linea(nombre)
            y = 540 - 15 * k
            f[y:y + img.shape[0], 30:30 + img.shape[1]] = np.maximum(f[y:y + img.shape[0], 30:30 + img.shape[1]], img)
        return f


def _minero(juego, **kw):
    avisos = []
    kw.setdefault("espera", 60.0)
    m = Minero(juego.capturar, juego.mover, juego.clic, juego.dormir, avisos.append, centro=CENTRO,
               tecla=juego.tecla, **kw)
    return m, avisos


def test_sin_roca_no_hace_nada():
    j = Juego([])
    j.vivo = False
    m, _a = _minero(j)
    assert m.minar() == "sin_veta" and j.eventos == []


def test_si_al_poner_el_mouse_no_sale_nombre_no_es_veta_y_no_hace_clic():
    j = Juego(["exito"])
    j.capturar = lambda: _cuadro_sin_nombre()
    m, _a = _minero(j)
    m.capturar = j.capturar
    assert m.minar() == "no_es_veta" and j.eventos == []


def _cuadro_sin_nombre():
    f = FONDO.copy()
    f[:SIN.shape[0], :SIN.shape[1]] = SIN
    return f


def test_si_la_camara_se_corre_despues_del_primer_clic_sigue_la_roca_y_no_da_la_veta_por_agotada():
    j = Juego(["fallo", "fallo", "exito"], deriva=60)
    m, avisos = _minero(j)
    assert m.minar() == "minada"
    assert sum(1 for e, _t in j.eventos if e == "clic") == 3        # los 3 resultados: no se fue antes de tiempo
    x_clic = [p[0] for p in j.eventos_pos]
    assert abs(x_clic[0] - 148) <= 6 and abs(x_clic[1] - 208) <= 6 and abs(x_clic[2] - 208) <= 6


def test_un_mob_encima_de_la_roca_no_la_hace_dar_por_agotada():
    j = Juego(["fallo", "exito"])
    j.tapada = (13.0, 40.0)                              # tras el 1.er resultado, un mob tapa la roca un buen rato
    m, avisos = _minero(j)
    assert m.minar() == "minada"
    assert sum(1 for e, _t in j.eventos if e == "clic") == 2                 # siguió minando cuando se fue
    assert any("hay un mob" in a for a in avisos)


def test_si_el_mob_no_se_va_no_da_la_veta_por_agotada_y_no_vuelve_a_la_base():
    j = Juego(["fallo", "exito"])
    j.tapada = (13.0, 1e9)
    m, avisos = _minero(j)
    assert m.minar() == "mob"


def test_recien_cuando_no_hay_roca_en_ningun_lado_da_la_veta_por_agotada():
    j = Juego(["fallo"])
    m, avisos = _minero(j)
    assert m.minar() == "minada" and any("se agotó" in a for a in avisos)


def test_el_flujo_clic_espera_mensaje_clic_de_nuevo_y_z_solo_con_exito():
    j = Juego(["exito", "fallo", "exito"])
    m, avisos = _minero(j)
    assert m.minar() == "minada"
    clics = [t for e, t in j.eventos if e == "clic"]
    assert len(clics) == 3
    assert all(b - a >= Juego.DUR for a, b in zip(clics, clics[1:]))        # nunca un clic que corte el minado
    tipos = [e for e, _t in j.eventos]
    # tras el 1.º éxito: clic de nuevo y después Z; tras el fallo: solo clic; el último éxito (veta agotada): Z
    assert tipos == ["clic", "clic", "z", "z", "z", "clic", "z", "z", "z"]


def test_con_exito_el_z_se_corta_al_salir_el_recibido():
    j = Juego(["exito"], z_para_recibir=5)
    m, _a = _minero(j)
    assert m.minar() == "minada" and j.zs == 5


def test_si_nunca_sale_el_recibido_aprieta_z_20_veces_y_sigue():
    j = Juego(["exito"], z_para_recibir=999)
    m, _a = _minero(j)
    assert m.minar() == "minada" and j.zs == 20


def test_el_fallo_no_aprieta_z_y_vuelve_a_minar():
    j = Juego(["fallo", "fallo", "fallo"])
    m, _a = _minero(j)
    assert m.minar() == "minada" and j.zs == 0
    assert sum(1 for e, _t in j.eventos if e == "clic") == 3


def test_con_el_texto_de_falla_conocido_tambien_lo_toma_como_resultado():
    j = Juego(["fallo", "exito"])
    m, _a = _minero(j, nombre_fallo="satisfactoria_inexistente")
    assert m.minar() == "minada"
    assert sum(1 for e, _t in j.eventos if e == "clic") == 2


def test_aborta_cuando_se_lo_piden():
    j = Juego(["exito"])
    m, _a = _minero(j, abortar=lambda: True)
    assert m.minar() == "abortado" and j.eventos == []


def test_llama_a_preparar_una_vez_al_empezar():
    llamadas = []
    j = Juego(["fallo"])
    m, _a = _minero(j, preparar=lambda: llamadas.append(1))
    m.minar()
    assert llamadas == [1]


def test_tope_de_clics():
    j = Juego(["fallo"] * 50)
    m, _a = _minero(j, reintentos=4)
    assert m.minar() == "tope" and sum(1 for e, _t in j.eventos if e == "clic") == 4


def test_una_linea_que_se_apaga_no_cuenta_como_resultado():
    assert not chatmod.crecio(_cuadro(CHAT), _cuadro())
    assert chatmod.crecio(_cuadro(), _cuadro(CHAT))


# ---- chat: mensajes nuevos del juego ------------------------------------------------------------------

CHAT = cv2.imread(str(Path(__file__).parent / "fixtures" / "chat" / "chat_mineria.png"))


def _cuadro(chat_img=None, y=480):
    f = np.zeros((600, 800, 3), np.uint8)
    f[:] = (60, 80, 60)
    if chat_img is not None:
        f[y:y + chat_img.shape[0], 30:30 + chat_img.shape[1]] = chat_img
    return f


def test_lee_los_dos_mensajes_del_chat_y_distingue_los_nuevos():
    f = _cuadro(CHAT)
    assert [p[1] for p in chatmod.buscar(f, "satisfactoria")] == [503]
    assert [p[1] for p in chatmod.buscar(f, "recibido")] == [533]
    assert chatmod.buscar(_cuadro(), "recibido") == []
    marca = chatmod.marcar(_cuadro(), "recibido")
    assert chatmod.nuevo(f, "recibido", marca)
    marca = chatmod.marcar(f, "recibido")
    assert not chatmod.nuevo(f, "recibido", marca)
    assert chatmod.nuevo(_cuadro(CHAT, 495), "recibido", marca)


def test_encuentra_la_roca_grande_de_la_vista_aerea_con_g_sostenida():
    im = cv2.imread(str(DIR / "conchas_aerea.png"))
    x, y = buscar_roca(im, (262, 160))
    assert abs(x - 160) <= 8 and abs(y - 117) <= 8


def test_reconoce_el_mensaje_la_mineria_fallo_del_chat_real():
    im = cv2.imread(str(Path(__file__).parent / "fixtures" / "chat" / "chat_fallo.png"))     # recorte (0,300)-(560,560)
    f = np.zeros((600, 800, 3), np.uint8)
    f[300:560, 0:560] = im
    assert [p[1] for p in chatmod.buscar(f, "fallo")] == [536]
    assert chatmod.buscar(f, "satisfactoria") == []
    assert chatmod.nuevo(f, "fallo", chatmod.marcar(np.zeros((600, 800, 3), np.uint8), "fallo"))


def test_encuentra_la_roca_lejos_del_personaje_y_no_confunde_el_arbol_cortado_por_el_borde():
    im = cv2.imread(str(DIR / "captura_lejos.png"))[:425]      # el árbol oscuro de arriba toca el borde del cuadro
    x, y = buscar_roca(im, (190, 170))                          # el personaje, a ~250 px de la roca
    assert abs(x - 350) <= 12 and abs(y - 367) <= 12


AMATISTA = cv2.imread(str(DIR / "veta_amatista_3d.png"))


def test_lee_el_nombre_de_la_veta_por_la_tipografia():
    from core.minado import leer_nombre
    assert leer_nombre(AMATISTA, (405, 115)) == "Veta de Amatista"               # nombre conocido, igual a la plantilla
    assert leer_nombre(CON, (150, 104)) == "Veta de Ébano"                      # ya está en la biblioteca
    assert leer_nombre(cv2.imread(str(DIR / "veta_aerea.png")), (209, 155)) == "Veta de Ébano"
    assert leer_nombre(AMATISTA, (60, 300)) is None                             # el cursor está lejos del cartel


def test_un_enemigo_o_un_jugador_no_pasa_por_veta():
    from core.minado import leer_nombre
    for n in ("13", "17", "22", "35"):
        v = cv2.imread(str(Path(__file__).parent / "fixtures" / "vista" / f"vista_21-43-{n}.png"))
        for x in range(50, 760, 70):
            for y in (100, 250, 400):
                assert leer_nombre(v, (x, y), radio=500) is None


def test_si_el_radar_sabia_cual_era_y_el_cartel_dice_otra_no_mina():
    avisos = []
    m = Minero(lambda: AMATISTA, lambda x, y: None, lambda x, y: None, lambda s: None, avisos.append,
               nombre_esperado="Veta de Cristal")
    assert m._posar((405, 115)) == (None, "no_es_veta") and any("Cristal" in a for a in avisos)
    m.nombre_esperado = "Veta de Amatista"
    assert m._posar((405, 115))[0] == (405, 115)
    m.nombre_esperado = "Veta de Ébano"
    m.capturar = lambda: CON
    assert m._posar((150, 104))[0] == (150, 104)


def test_si_un_mob_tapa_la_roca_gira_la_camara_y_sigue_minando():
    j = Juego(["fallo", "exito"])
    j.tapada_hasta_giro = True                           # tras el 1.er resultado un mob tapa la roca hasta girar
    m, avisos = _minero(j, girar=j.girar, reposo=(5, 5))
    assert m.minar() == "minada"
    assert j.giros and any("cámara" in a for a in avisos)
    assert sum(1 for e, _t in j.eventos if e == "clic") == 2


def test_sin_giro_de_camara_el_mob_que_tapa_sigue_dando_mob():
    j = Juego(["fallo", "exito"])
    j.tapada_hasta_giro = True
    m, _a = _minero(j)
    assert m.minar() == "mob"


def test_si_al_apuntar_el_cartel_es_el_de_un_mob_gira_y_reintenta_antes_de_rendirse():
    j = Juego(["exito"])
    j.cartel_tapado_hasta_giro = True
    m, avisos = _minero(j, girar=j.girar, reposo=(5, 5))
    assert m.minar() == "minada"
    assert len(j.giros) == 1 and j.eventos[0][0] == "clic"


def test_los_giros_alternan_el_sentido_y_tienen_tope():
    j = Juego(["exito"])
    j.cartel_tapado_hasta_giro = True
    pedidos = []
    m, _a = _minero(j, girar=pedidos.append, max_giros=3, teclas_giro=("e", "q"), reposo=(5, 5))
    assert m.minar() == "no_es_veta" and j.eventos == []     # la cámara nunca se despeja
    assert pedidos == ["e", "q", "e"]


def test_el_cartel_de_otra_veta_no_cuenta_como_cartel_tapado():
    m = Minero(lambda: AMATISTA, lambda x, y: None, lambda x, y: None, lambda s: None, lambda t: None,
               nombre_esperado="Veta de Cristal", girar=lambda t: None)
    assert m._posar((405, 115)) == (None, "no_es_veta")
    assert m._sin_cartel is False                                 # leyó un nombre de veta: es otra, no un mob encima
    m.capturar = lambda: SIN                                       # sin cartel: sí podría haber algo encima
    assert m._posar((148, 115)) == (None, "no_es_veta")
    assert m._sin_cartel is True


def test_el_minero_deja_casos_y_cuenta_lo_que_paso():
    casos = []
    j = Juego(["fallo", "exito"])
    j.tapada_hasta_giro = True
    m, _a = _minero(j, girar=j.girar, reposo=(5, 5), registrar=lambda motivo, frame, ctx: casos.append((motivo, frame.shape)))
    assert m.minar() == "minada"
    motivos = [c[0] for c in casos]
    assert "giro_antes" in motivos and "giro_despues" in motivos and "agotada" in motivos
    assert m.stats["giros"] >= 1 and m.stats["clics"] == 2 and m.stats["fallos"] == 1 and m.stats["con_mineral"] == 1


def test_si_la_z_no_confirma_el_objeto_sigue_minando_y_lo_registra():
    casos = []
    j = Juego(["exito", "exito"], z_para_recibir=10_000)      # el «Recibido» nunca sale
    m, _a = _minero(j, z_max=20, registrar=lambda motivo, frame, ctx: casos.append(motivo))
    assert m.minar() == "minada"                              # no se frena: apretó Z y siguió
    assert j.zs >= 20 and m.stats["z_sin_confirmar"] >= 1 and "z_sin_confirmar" in casos


def test_un_registrar_que_explota_no_corta_el_minado():
    j = Juego(["exito"])

    def explota(*a):
        raise RuntimeError("disco lleno")

    m, _a = _minero(j, registrar=explota)
    assert m.minar() == "minada"


# ---- veta que la forma estricta no ve: se predice por posición y rumbo, y se confirma con el cartel ------------

def _roca_clara_en_su_lugar():
    import os

    import cv2
    import numpy as np
    crop = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "roca_clara_sobre_piedra.png"))
    lienzo = np.full((600, 800, 3), 120, np.uint8)
    lienzo[0:140, 230:480] = crop                 # roca sobre empedrado (caso real del 07/12), pegada a un mob
    return lienzo


def test_prediccion_de_donde_se_ve_la_veta_por_posicion_y_rumbo():
    import math

    from core.minado import esperada_en_pantalla
    # delante: arriba del personaje; a la derecha: a la derecha
    x, y = esperada_en_pantalla((100, 100), (100 + 5, 100), 0.0)
    assert abs(x - 400) <= 1 and y < 305 - 150
    x, y = esperada_en_pantalla((100, 100), (100, 100 + 5), 0.0)
    assert x > 400 + 150 and abs(y - 305) <= 1
    # el caso real: personaje (188,799), veta (193,796), venía mirando ~-24°: la roca se ve a ~(340,52)
    x, y = esperada_en_pantalla((188, 799), (193, 796), math.radians(-24.3))
    assert math.hypot(x - 340, y - 52) < 45


def test_la_forma_estricta_no_ve_la_roca_clara_pero_la_busqueda_cerca_de_lo_previsto_si():
    import math

    from core.minado import buscar_roca, buscar_roca_cerca
    frame = _roca_clara_en_su_lugar()
    assert buscar_roca(frame) is None
    for previsto in ((370, 44), (328, 53), (418, 43)):          # aunque el rumbo esté algo corrido
        r = buscar_roca_cerca(frame, previsto)
        assert r is not None and math.hypot(r[0] - 340, r[1] - 52) < 30, (previsto, r)
    assert buscar_roca_cerca(frame, (600, 450)) is None         # lejos de la roca no inventa nada


def test_busca_con_el_mouse_alrededor_de_lo_previsto_hasta_ver_el_cartel(monkeypatch):
    import math

    import core.minado as mod
    frame = _roca_clara_en_su_lugar()
    mouse = []
    # el juego solo muestra el cartel «Veta de …» cuando el mouse está sobre la roca (radio ~30 px de (340,52))
    monkeypatch.setattr(mod, "leer_nombre", lambda f, p, radio=45: "Veta de Amatista" if math.hypot(p[0] - 340, p[1] - 52) < 30 else None)
    m = mod.Minero(lambda: frame, lambda x, y: mouse.append((x, y)), lambda x, y: None, lambda s: None,
                   donde=lambda: (400, 90))                       # previsto con 60 px de error
    r = m._buscar_con_mouse()
    assert r is not None and math.hypot(r[0] - 340, r[1] - 52) < 30
    assert len(mouse) <= 20

    m2 = mod.Minero(lambda: frame, lambda x, y: None, lambda x, y: None, lambda s: None, donde=lambda: None)
    r2 = m2._buscar_con_mouse()                                   # sin predicción igual prueba los bloques candidatos
    assert r2 is not None and math.hypot(r2[0] - 340, r2[1] - 52) < 30
    vacio = np.full((600, 800, 3), 120, np.uint8)
    m3 = mod.Minero(lambda: vacio, lambda x, y: None, lambda x, y: None, lambda s: None, donde=lambda: None)
    assert m3._buscar_con_mouse() is None                         # sin candidatos ni predicción, no inventa


def test_candidatas_incluyen_la_roca_clara_cerca_de_mobs_y_la_primera_es_la_mas_cercana(monkeypatch):
    import os

    import cv2

    from core.minado import buscar_roca, candidatas_roca
    crop = cv2.imread(os.path.join(os.path.dirname(__file__), "fixtures", "roca_clara_con_mobs.png"))
    lienzo = np.full((600, 800, 3), 120, np.uint8)
    lienzo[0:260, 250:560] = crop                              # caso real de las 11:13: roca a (319,178), mobs arriba
    assert buscar_roca(lienzo) is None                         # la forma estricta la descartaba por 9 px de área
    c = candidatas_roca(lienzo)
    assert c and math.hypot(c[0][0] - 319, c[0][1] - 178) < 15, c   # la más cercana al personaje es la roca
    assert any(math.hypot(x - 419, y - 26) < 25 for x, y in c)       # los mobs también son candidatos (los descarta el cartel)


# ---- nombres encendidos: etiquetas de todos lados ---------------------------------------------------------------

def _con_cartel_de_veta(x=330, y=240, w=100):
    frame = np.full((600, 800, 3), 110, np.uint8)
    frame[y:y + 9, x:x + w] = (93, 231, 122)                      # BGR del texto «Veta de …»
    return frame


def test_con_nombres_encendidos_el_cartel_de_la_veta_dice_que_sigue_ahi_aunque_otros_textos_lo_pisen():
    import core.minado as mod
    frame = _con_cartel_de_veta()
    frame[246:252, 360:380] = 255                                  # otro texto encima (un «Yang»)
    m = mod.Minero(lambda: frame, lambda x, y: None, lambda x, y: None, lambda s: None)
    assert m._veta_a_la_vista(frame, (380, 255))
    assert not m._veta_a_la_vista(frame, (380, 400))               # lejos del cartel no vale
    assert not m._veta_a_la_vista(np.full((600, 800, 3), 110, np.uint8), (380, 255))


def test_un_jugador_que_mina_al_lado_no_cuenta_como_obstaculo_pero_un_mob_si(monkeypatch):
    import core.minado as mod
    from core import vista
    lejos = vista.Etiqueta(350, 160, 90, 10, tipo="desconocido")      # ~145 px del personaje
    pegado = vista.Etiqueta(370, 270, 90, 10, tipo="desconocido")     # casi encima
    mob = vista.Etiqueta(380, 200, 90, 10, tipo="mob")
    for etiquetas, esperado in (([lejos], False), ([pegado], True)):
        monkeypatch.setattr(mod.vista, "detectar", lambda f, e=etiquetas: vista.Vista(desconocidos=list(e)))
        assert mod.Minero._alguien_cerca(np.zeros((600, 800, 3), np.uint8)) is esperado
    monkeypatch.setattr(mod.vista, "detectar", lambda f: vista.Vista(mobs=[mob]))
    assert mod.Minero._alguien_cerca(np.zeros((600, 800, 3), np.uint8)) is True


def test_tras_el_clic_la_roca_se_mueve_en_pantalla_y_el_cartel_cerca_del_personaje_dice_que_sigue():
    import core.minado as mod
    frame = _con_cartel_de_veta(x=395, y=242, w=75)               # el cartel quedó pegado al personaje (caso real de las 11:37)
    m = mod.Minero(lambda: frame, lambda x, y: None, lambda x, y: None, lambda s: None)
    m._mouse = (488, 176)                                         # donde se hizo clic antes de caminar: 90 px del cartel
    p, motivo = m._refrescar()
    assert motivo == "" and p is not None and abs(p[0] - 432) < 15 and abs(p[1] - 260) < 15
    vacio = np.full((600, 800, 3), 110, np.uint8)
    m2 = mod.Minero(lambda: vacio, lambda x, y: None, lambda x, y: None, lambda s: None)
    m2._mouse = (488, 176)
    assert m2._refrescar() == (None, "agotada")                   # sin cartel ni roca ni mob: sí está agotada


def test_si_nunca_sale_un_mensaje_de_mineria_no_confirma_y_da_la_veta_por_bloqueada():
    j = Juego([])                                   # el clic no entra: ningún mensaje en el chat
    m, avisos = _minero(j, max_reubicar=0)
    assert m.minar() == "bloqueada"
    assert sum(1 for e, _t in j.eventos if e == "clic") == 2 and any("No confirmo" in a for a in avisos)


def test_hueco_libre_elige_un_punto_sin_gente_y_cerca_de_mi():
    m, _ = _minero(Juego([]))
    cuerpos = [(300.0, 200.0), (330.0, 200.0)]
    class V:  # vista falsa: dos personajes pegados a la roca (300, 160)
        mobs = [type("E", (), {"cuerpo": c})() for c in cuerpos]
        desconocidos = []
    import core.minado as mod
    original = mod.vista.detectar
    mod.vista.detectar = lambda f: V
    try:
        h = m._hueco_libre(np.zeros((600, 800, 3), np.uint8), (300, 160))
    finally:
        mod.vista.detectar = original
    assert h is not None and all(math.hypot(h[0] - x, h[1] - y) >= m.libre_px for x, y in cuerpos)


def test_hueco_libre_none_si_todo_alrededor_esta_ocupado():
    m, _ = _minero(Juego([]))
    roca = (300, 160)
    cuerpos = [(roca[0] + r * math.cos(k * math.pi / 8), roca[1] + r * math.sin(k * math.pi / 8)) for r in (45, 65) for k in range(16)]
    class V:
        mobs = [type("E", (), {"cuerpo": c})() for c in cuerpos]
        desconocidos = []
    import core.minado as mod
    original = mod.vista.detectar
    mod.vista.detectar = lambda f: V
    try:
        assert m._hueco_libre(np.zeros((600, 800, 3), np.uint8), roca) is None
    finally:
        mod.vista.detectar = original


def test_roca_cerca_de_lo_previsto_usa_la_busqueda_permisiva_alrededor_del_punto_previsto():
    import core.minado as mod
    m, _ = _minero(Juego([]), donde=lambda: (350, 250))
    original = mod.buscar_roca_cerca
    mod.buscar_roca_cerca = lambda frame, previsto, radio=100: (300, 200) if previsto == (350, 250) and radio == 100 else None
    try:
        assert m._roca_cerca_de_lo_previsto() == (300, 200)
        m2, _ = _minero(Juego([]))
        assert m2._roca_cerca_de_lo_previsto() is None      # sin predicción de posición no hay dónde mirar
    finally:
        mod.buscar_roca_cerca = original


def test_si_el_minimapa_todavia_ve_la_veta_sigue_girando_mas_alla_del_maximo():
    j = Juego([])
    j.vivo = False                                   # no hay roca a la vista
    pedidos = []
    m, _a = _minero(j, girar=pedidos.append, max_giros=1, giros_rescate=2, veta_en_minimapa=lambda: True, reposo=(5, 5))
    assert m.minar() == "sin_veta" and len(pedidos) == 3


def test_si_el_minimapa_tampoco_ve_la_veta_no_gasta_giros_ni_busca_con_el_mouse():
    j = Juego([])
    j.vivo = False
    pedidos = []
    m, _a = _minero(j, girar=pedidos.append, max_giros=1, giros_rescate=2, veta_en_minimapa=lambda: False, reposo=(5, 5))
    assert m.minar() == "sin_veta" and pedidos == []     # sin roca a la vista y ausente en el minimapa: se suelta ya


def test_servo_avanza_con_w_hasta_tener_la_roca_cerca_y_no_hace_nada_si_esta_apagado():
    import core.minado as mod
    pulsos = []
    posiciones = iter([(400, 220), (400, 330)])                # la roca se acerca tras cada pulso
    original = mod.buscar_roca_cerca
    mod.buscar_roca_cerca = lambda frame, previsto, radio=100: next(posiciones, None)
    try:
        m, _a = _minero(Juego([]), pulso=lambda t, s: pulsos.append(t), servo_pulsos=5, servo_px_ok=60)
        m.centro = (400, 305)
        assert m._acercar((400, 100)) == (400, 330) and pulsos == ["w", "w"]
        m2, _b = _minero(Juego([]), pulso=lambda t, s: pulsos.append("x"), servo_pulsos=0)
        m2.centro = (400, 305)
        assert m2._acercar((400, 100)) == (400, 100) and "x" not in pulsos
    finally:
        mod.buscar_roca_cerca = original


def test_servo_gira_hacia_el_lado_de_la_roca_y_si_la_aleja_invierte():
    import core.minado as mod
    pulsos = []
    posiciones = iter([(560, 305), (400, 305)])                # el primer giro la aleja; el segundo (invertido) la centra
    original = mod.buscar_roca_cerca
    mod.buscar_roca_cerca = lambda frame, previsto, radio=100: next(posiciones, None)
    try:
        m, _a = _minero(Juego([]), pulso=lambda t, s: pulsos.append(t), servo_pulsos=4, servo_px_ok=60)
        m.centro = (400, 305)
        m._acercar((500, 305))
        assert pulsos[0] == "e" and pulsos[1] == "q"
    finally:
        mod.buscar_roca_cerca = original


def _con_gente_encima(m, roca, n):
    """Vista falsa: `n` jugadores con el cuerpo pegado a la roca (sus nombres tapan el cartel)."""
    class E:
        def __init__(self, c):
            self.cuerpo = c

        def distancia(self, p=None):
            return math.hypot(self.cuerpo[0] - p[0], self.cuerpo[1] - p[1])

    class V:
        mobs = []
        desconocidos = [E((roca[0] + 20 * math.cos(k), roca[1] + 20 * math.sin(k))) for k in range(n)]
    return V


def test_cartel_tapado_por_mucha_gente_y_el_minimapa_la_ve_no_la_descarta():
    import core.minado as mod
    j = Juego([])
    m, avisos = _minero(j, veta_en_minimapa=lambda: j.vivo)     # el minimapa la muestra mientras exista
    m.capturar = lambda: _cuadro_sin_nombre()
    roca = (148, 140)
    original = mod.vista.detectar
    mod.vista.detectar = lambda f: _con_gente_encima(m, roca, 6)
    try:
        assert m._posar(roca) == (roca, "")
    finally:
        mod.vista.detectar = original
    assert any("Busco dónde pararme" in a for a in avisos)


def test_cartel_tapado_por_gente_pero_el_minimapa_no_la_ve_sigue_sin_ser_veta():
    import core.minado as mod
    j = Juego([])
    m, _a = _minero(j, veta_en_minimapa=lambda: False)
    m.capturar = lambda: _cuadro_sin_nombre()
    roca = (148, 140)
    original = mod.vista.detectar
    mod.vista.detectar = lambda f: _con_gente_encima(m, roca, 6)
    try:
        assert m._posar(roca) == (None, "no_es_veta")
    finally:
        mod.vista.detectar = original


def test_poca_gente_no_alcanza_para_aceptar_un_cartel_que_no_se_lee():
    import core.minado as mod
    j = Juego([])
    m, _a = _minero(j, veta_en_minimapa=lambda: True)
    m.capturar = lambda: _cuadro_sin_nombre()
    roca = (148, 140)
    original = mod.vista.detectar
    mod.vista.detectar = lambda f: _con_gente_encima(m, roca, 2)
    try:
        assert m._posar(roca) == (None, "no_es_veta")
    finally:
        mod.vista.detectar = original


def test_con_gente_moviendose_a_un_lado_de_la_roca_el_hueco_queda_del_otro_lado():
    """Sin nombres: la gente que mina se mueve; el hueco libre se elige donde no hay movimiento."""
    roca = (400, 200)
    n = [0]

    def capturar():
        f = np.full((600, 800, 3), 110, np.uint8)
        n[0] += 1
        brillo = 200 if n[0] % 2 else 40                  # alguien picando a la derecha de la roca (parpadea)
        f[150:260, 430:500] = brillo
        return f

    m = Minero(capturar, lambda x, y: None, lambda x, y: None, lambda s: None, huecos_por_camara=True)
    mapa = m._mapa_movimiento()
    assert m._ocupacion(mapa, roca) > 0.2
    h = m._hueco_libre(capturar(), roca, mapa)
    assert h is not None and m._libre_en(mapa, *h) and not (415 <= h[0] <= 515 and 135 <= h[1] <= 275)   # lejos del que pica


def test_sin_huecos_por_camara_no_saca_capturas_de_mas():
    llamadas = [0]

    def capturar():
        llamadas[0] += 1
        return np.zeros((600, 800, 3), np.uint8)

    m = Minero(capturar, lambda x, y: None, lambda x, y: None, lambda s: None)
    assert m._mapa_movimiento() is None and llamadas[0] == 0


def test_si_el_hueco_es_donde_ya_estoy_mina_desde_ahi():
    """Lo que se mueve junto a la roca puede ser el propio personaje: no da vueltas eligiendo el mismo lugar."""
    m = Minero(lambda: np.zeros((600, 800, 3), np.uint8), lambda x, y: None, lambda x, y: None, lambda s: None,
               huecos_por_camara=True, max_huecos=30)
    clics = []
    m.clic = lambda x, y: clics.append((x, y))
    m.dormir = lambda s: None
    m._mapa_movimiento = lambda: None
    m._hueco_libre = lambda f, roca, mapa: (398, 309)
    m._apuntar = lambda: ((398, 264), "")
    m._ocupacion = lambda mapa, roca: 0.9
    roca, motivo = m._entrar_al_hueco((398, 264))
    assert motivo == "ok" and roca == (398, 264) and len(clics) == 1


def _piso_claro():
    rng = np.random.default_rng(0)
    f = np.clip(rng.normal(150, 12, (600, 800, 3)), 0, 255).astype(np.uint8)
    f[::23, :] = 105                                           # grietas finas del piso: no son gente
    return f


def test_mascara_cuerpos_ve_a_alguien_quieto_y_no_las_grietas():
    from core.minado import mascara_cuerpos
    f = _piso_claro()
    f[250:280, 270:290] = 45                                    # un jugador parado (oscuro sobre la piedra clara)
    m = mascara_cuerpos(f)
    assert m[265, 280] == 1
    assert m[23 * 10, 600] == 0                                 # grieta horizontal lejos del jugador


def test_gente_quieta_junto_a_la_roca_ocupa_el_contorno_sin_moverse():
    """Con los nombres apagados y sin movimiento, el que está parado al lado de la roca igual cuenta (11/12)."""
    f = _piso_claro()
    roca = (330, 260)
    f[250:280, 277:295] = 45                                    # quieto a la izquierda de la roca, a ~45 px
    m = Minero(lambda: f, lambda x, y: None, lambda x, y: None, lambda s: None, huecos_por_camara=True)
    m.dormir = lambda s: None
    mapa = m._mapa_movimiento()
    assert m._ocupacion(mapa, roca) > 0.05
    h = m._hueco_libre(f, roca, mapa)
    assert h is not None and h[0] > 300                         # el hueco queda lejos del que está parado


def test_cuerpo_pegado_ve_al_mob_que_me_frena_sin_nombres():
    """Con los nombres apagados, un mob encima del personaje se ve por la forma: no es una pared (traba 02:17, 11/12)."""
    from core.minado import cuerpo_pegado
    f = _piso_claro()
    f[290:320, 390:410] = 45                                    # yo
    f[245:270, 370:392] = 45                                    # mob pegado arriba a la izquierda, a ~40 px
    assert cuerpo_pegado(f)


def test_cuerpo_pegado_no_cuenta_al_propio_ni_a_los_lejanos_ni_a_sombras_chicas():
    from core.minado import cuerpo_pegado
    f = _piso_claro()
    f[290:320, 390:410] = 45                                    # yo
    f[300:330, 600:620] = 45                                    # alguien lejos
    f[320:326, 340:346] = 45                                    # sombra chica de un escalón, cerca
    assert not cuerpo_pegado(f)


def test_si_no_lee_el_cartel_pero_el_minimapa_sigue_mostrando_la_veta_no_la_da_por_agotada():
    """3060, 11/12: dejó una Lágrima tras 2 clics sin mineral porque el cartel no se leyó (otro personaje encima)."""
    j = Juego(["fallo", "fallo", "exito"])
    m, avisos = _minero(j, veta_en_minimapa=lambda: j.vivo)     # el minimapa la muestra mientras exista
    original, tapado = m._refrescar, {"n": 0}

    def refrescar_tapado():
        tapado["n"] += 1
        return (None, "") if tapado["n"] == 1 else original()     # la 1.ª vez el cartel no se lee
    m._refrescar = refrescar_tapado
    assert m.minar() == "minada"
    assert len([t for e, t in j.eventos if e == "clic"]) == 3
    assert any("sigue en el minimapa" in a for a in avisos)


def test_si_tampoco_esta_en_el_minimapa_si_la_da_por_agotada():
    j = Juego(["fallo", "exito"])
    m, avisos = _minero(j, veta_en_minimapa=lambda: False)
    m._refrescar = lambda: (None, "")
    assert m.minar() == "minada" and len([t for e, t in j.eventos if e == "clic"]) == 1


class _CatalogoFalso:
    def __init__(self, dice):
        self.dice, self.guardados = dice, []

    def reconocer(self, frame, punto, solo=None):
        return self.dice

    def guardar(self, etiqueta, frame, punto):
        self.guardados.append(etiqueta)


def test_sin_cartel_pero_la_imagen_de_la_roca_es_una_veta_conocida_mina():
    """El cartel se tapa (mob encima, nombres apagados): la roca se reconoce por la imagen del catálogo."""
    j = Juego(["exito"])
    j.capturar = lambda: _cuadro_sin_nombre()
    m, avisos = _minero(j, catalogo=_CatalogoFalso(("Veta de Lágrima de Cielo", 0.8)))
    m.capturar = j.capturar
    assert m._posar((400, 200)) == ((400, 200), "")
    assert any("por la imagen" in a for a in avisos)


def test_sin_cartel_y_la_imagen_no_coincide_no_mina():
    j = Juego(["exito"])
    j.capturar = lambda: _cuadro_sin_nombre()
    m, _a = _minero(j, catalogo=_CatalogoFalso((None, 0.3)))
    m.capturar = j.capturar
    assert m.minar() == "no_es_veta" and j.eventos == []


def test_cada_veta_confirmada_por_el_cartel_suma_su_imagen_al_catalogo():
    j = Juego(["exito"])
    cat = _CatalogoFalso((None, 0.0))
    m, _a = _minero(j, catalogo=cat)
    m.minar()
    assert cat.guardados and all(g.startswith("Veta") for g in cat.guardados)


def test_un_mob_rosado_del_muestrario_ocupa_el_contorno_aunque_no_sea_oscuro(tmp_path, monkeypatch):
    """Prueba 3 (11/12): un Arahan rosado parado sobre la Lágrima; la máscara de cuerpos (oscuros) no lo veía."""
    import core.minado as minado
    from core.catalogo import Catalogo
    mobs = Catalogo("mobs", carpeta=tmp_path)
    muestra = _piso_claro()
    muestra[240:290, 262:298] = (200, 100, 240)               # mob rosado (más claro que el piso en gris)
    muestra[250:262, 272:288] = (150, 110, 200)                 # su cabeza
    muestra[268:273, 262:298] = (170, 80, 210)                  # su cinturón
    assert mobs.guardar("Arahan", muestra, (280, 265))
    monkeypatch.setattr(minado, "_CATALOGOS_CUERPOS", [mobs])
    f = _piso_claro()
    roca = (330, 260)
    f[235:285, 267:303] = (200, 100, 240)                      # el mismo mob, a la izquierda de la roca
    f[245:257, 277:293] = (150, 110, 200)
    f[263:268, 267:303] = (170, 80, 210)
    assert minado.mascara_cuerpos(f)[260, 285] == 0           # por oscuridad no se ve
    m = Minero(lambda: f, lambda x, y: None, lambda x, y: None, lambda s: None, huecos_por_camara=True)
    m.dormir = lambda s: None
    mapa = m._mapa_movimiento()
    assert m._ocupacion(mapa, roca) > 0.05
    h = m._hueco_libre(f, roca, mapa)
    assert h is not None and h[0] > 310


def test_sin_cartel_ni_imagen_pero_la_ia_ve_una_veta_mina():
    """Ni el cartel ni el muestrario alcanzan: decide el juez de la 3060 (core/juez.py)."""
    j = Juego(["exito"])
    j.capturar = lambda: _cuadro_sin_nombre()
    preguntas = []
    m, avisos = _minero(j, catalogo=_CatalogoFalso((None, 0.3)), juez=lambda f, p: preguntas.append(p) or True)
    m.capturar = j.capturar
    assert m._posar((400, 200)) == ((400, 200), "")
    assert preguntas == [(400, 200)] and any("la IA ve una veta" in a for a in avisos)


def test_si_la_ia_dice_que_no_o_no_esta_no_mina():
    for dice in (False, None):
        j = Juego(["exito"])
        j.capturar = lambda: _cuadro_sin_nombre()
        m, _a = _minero(j, catalogo=_CatalogoFalso((None, 0.3)), juez=lambda f, p: dice)
        m.capturar = j.capturar
        assert m._posar((400, 200)) == (None, "no_es_veta")
