"""Esqueleto de la minería (paso 3): transiciones, topes, interrupciones, regla de veta y logs, con un juego falso."""
import csv
from types import SimpleNamespace

import numpy as np
import pytest

from core import minero as m
from core.diario import Diario, DiarioMineria, nueva_sesion
from core.minero import (BUSCAR, CONFIRMAR_INICIO, EVALUAR, IR, MINAR, PICAR, REUBICAR, Config, Minero)

LAGRIMA, COMUN, OTRA, ORO = "Veta de Lágrima de Cielo", "Veta de Ébano", "Veta de Diamante", "Veta de Oro Blanco"


class Juego(Minero):
    """Un Minero con reloj propio donde cada sentido devuelve lo que el test le pone."""

    def __init__(self, *vetas, llega=True, **cfg):
        self.t = 1000.0
        self.clics, self.eventos, self.casos, self.filas, self.entra = [], [], [], [], []
        self.corte = None
        self.pos, self.puntos, self.personajes, self.golpeada = (500, 500), list(vetas), None, False
        self.ch, self.caminatas = 3, 0
        self.llega, self.lugar, self.roca, self.medida, self.otro = llega, None, (400, 300), m.GOLPEA, True
        super().__init__(ver=lambda: "cuadro", clic=lambda x, y: self.clics.append((self.t, x, y)), clic_der=lambda x, y: None,
                         tecla=lambda k: None, parado=lambda: False, config=Config(**cfg), dormir=self._pasar,
                         reloj=lambda: self.t, interrupcion=lambda: self.corte,
                         evento=lambda n, **d: self.eventos.append((n, d)),
                         caso=lambda motivo, frame, **d: self.casos.append((motivo, d)),
                         ciclo_veta=lambda **d: self.filas.append(d), lector=SimpleNamespace(leer=self._lineas))

    def _pasar(self, s):
        self.t += s

    def _lineas(self, _f):
        clases, self.entra = self.entra, []
        return [SimpleNamespace(clase=c) for c in clases]

    def _leer_canal(self, f):
        return self.ch

    def _caminar_al_medio(self, f):
        self.caminatas += 1

    def _leer_posicion(self, f):
        return self.pos

    def _leer_vetas(self, f):
        return None if self.puntos is None else list(self.puntos)

    def _contar_gente(self, f):
        return self.personajes

    def _le_pegan(self, f):
        return self.golpeada

    def _caminar(self, f):
        return self.llega

    def _hay_lugar(self, f):
        return self.lugar

    def _buscar_roca(self, f):
        return self.roca

    def _medir_inicio(self, f):
        return self.medida

    def _ir_a_otro_lugar(self, f):
        return self.otro

    def _hacerse_a_un_lado(self, f):
        return self.otro if isinstance(f, str) else super()._hacerse_a_un_lado(f)

    # -- ayudas de los tests
    def pasos(self, segundos, *chat):
        """Deja correr el juego; las líneas de `chat` entran juntas en el primer cuadro."""
        self.entra = list(chat)
        fin = self.t + segundos
        while self.t < fin - 1e-6:
            self.paso()
            self.dormir(self.cfg.cada)
        return self

    def hasta(self, estado, tope=30.0):
        fin = self.t + tope
        while self.estado != estado:
            assert self.t < fin, f"no llegó a {estado}: quedó en {self.estado}"
            self.pasos(self.cfg.cada)
        return self

    def minando(self):
        return self.hasta(MINAR).pasos(10)

    def estados(self):
        return [d["estado"] for n, d in self.eventos if n == "estado"]

    def motivos(self, nombre):
        return [d["resultado"] for n, d in self.eventos if n == nombre]


def comun(**k):
    return Juego((505, 500, COMUN), **k)


def de_prueba(**k):
    """Una que solo se mina por `tipos_extra`."""
    return Juego((505, 500, "Veta de Cobre"), tipos_extra="cobre", **k)


def lagrima(**k):
    return Juego((505, 500, LAGRIMA), **k)


# -- transiciones ----------------------------------------------------------------------

def test_el_camino_normal_hasta_minar():
    j = comun().hasta(MINAR)
    assert j.estados() == [IR, EVALUAR, PICAR, CONFIRMAR_INICIO, MINAR]
    assert len(j.clics) == 1 and j.veta.piques == 1


def test_lugar_ocupado_se_reubica_y_despues_pica():
    j = comun()
    j.lugar = False
    assert j.hasta(MINAR).estados() == [IR, EVALUAR, REUBICAR, PICAR, CONFIRMAR_INICIO, MINAR]


def test_sin_golpe_hace_un_solo_clic_mas_y_se_reubica():
    j = comun(comun_sin_picar=999)
    j.medida = m.SIN_GOLPE
    j.hasta(REUBICAR)
    assert j.estados()[2:] == [PICAR, CONFIRMAR_INICIO, PICAR, CONFIRMAR_INICIO, REUBICAR] and len(j.clics) == 2


@pytest.mark.parametrize("medida, tarda", [(m.SE_ACERCA, 6.0), (m.LEJOS, 2.5)])
def test_cuanto_espera_antes_de_reubicarse(medida, tarda):
    j = comun()
    j.medida = medida
    j.hasta(CONFIRMAR_INICIO)
    t0 = j.t
    j.hasta(REUBICAR)
    assert j.t - t0 == pytest.approx(tarda, abs=0.25)


def test_sin_poder_medir_el_inicio_mina_igual():
    j = comun()
    j.medida = None
    assert j.hasta(MINAR).motivos("estado")[-1] == "sin_medir"


def test_sin_roca_se_reubica():
    j = comun()
    j.roca = None
    j.hasta(REUBICAR)
    assert j.clics == []


def test_sin_lugar_libre_relee_cada_dos_segundos():
    j = lagrima()
    j.lugar = j.otro = False
    veces = []
    j._ir_a_otro_lugar = lambda f: veces.append(j.t) or False
    j.hasta(REUBICAR).pasos(6)
    assert len(veces) == 3


def test_el_esqueleto_sin_sentidos_se_queda_buscando_y_no_toca_nada():
    tocado = []
    t = [0.0]

    def dormir(s):
        t[0] += s
    x = Minero(ver=lambda: np.zeros((600, 800, 3), np.uint8), clic=lambda *a: tocado.append(a), clic_der=lambda *a: tocado.append(a),
               tecla=tocado.append, parado=lambda: t[0] > 60, dormir=dormir, reloj=lambda: t[0])
    x.correr()
    assert x.estado == BUSCAR and tocado == []


# -- chat --------------------------------------------------------------------------------

@pytest.mark.parametrize("salida, exitos, fallas", [("satisfactoria", 1, 0), ("fallo", 0, 1)])
def test_resultado_y_puntos_en_el_mismo_cuadro(salida, exitos, fallas):
    j = comun().minando()
    j.pasos(0.3, salida, "puntos")
    assert (j.veta.exitos, j.veta.fallas) == (exitos, fallas)
    assert len(j.clics) == 2 and j.veta.piques == 2               # volvió a picar, una sola vez


def test_recibido_en_medio_de_una_mineria_no_la_toca():
    j = comun().minando()
    j.pasos(0.1, "satisfactoria", "puntos")
    j.minando()
    antes = len(j.clics)
    j.pasos(5, "recibido")
    assert j.estado == MINAR and len(j.clics) == antes
    assert j.veta.recolecciones == 1


@pytest.mark.parametrize("clase", ["ajena", "no_es_tuyo", "satisfactoria", "fallo"])
def test_sin_la_linea_de_puntos_no_hay_otro_clic(clase):
    j = comun().minando()
    j.pasos(5, clase)
    assert j.estado == MINAR and len(j.clics) == 1


def test_puntos_recien_hecho_el_clic_son_del_intento_anterior():
    j = comun().hasta(MINAR)
    j.pasos(1, "puntos")
    assert len(j.clics) == 1 and j.eventos[-1][1]["resultado"] == "del_intento_anterior"


def test_puntos_repetidos_dentro_del_antirrebote_no_hacen_otro_clic():
    j = comun(min_minado=0.0).minando()
    j.pasos(1, "puntos").pasos(1, "puntos")
    assert len(j.clics) == 2 and j.motivos("chat") == ["fin_de_intento", "rebote"]


def test_mineria_finalizada_vuelve_a_picar_y_guarda_lo_que_hizo_antes():
    j = comun().minando()
    j.tecla("z")
    j.pasos(1)
    j.clic(10, 20)
    j.pasos(0.5)
    j.pasos(0.3, "finalizada")
    motivo, datos = j.casos[0]
    assert motivo == "mineria_finalizada" and {a.split("s ", 1)[1] for a in datos["antes"]} == {"tecla z", "clic 10,20"}
    assert len(j.clics) == 3


def test_un_mineral_ajeno_solo_se_registra():
    j = comun().minando()
    j.pasos(0.1, "no_es_tuyo")
    assert j.eventos[-1][0] == "z_bloqueada_ajeno" and j.casos == [] and j.estado == MINAR


@pytest.mark.parametrize("tipo", [COMUN, LAGRIMA])
def test_nada_para_extraer_marca_la_veta_agotada_y_sigue_con_la_proxima(tipo):
    j = Juego((505, 500, tipo)).minando()
    j.puntos.append((530, 500, OTRA))                  # vale menos que la agotada, que sigue a la vista
    j.pasos(0.5)
    j.pasos(0.1, "nada")
    assert j.motivos("deja_veta") == ["agotada"] and j.veta.tipo == OTRA
    j.puntos = j.puntos[:1]
    j.pasos(300)
    assert j.estado == BUSCAR and j.veta is None       # no vuelve a la agotada aunque pase el tiempo


def test_otra_veta_en_el_lugar_de_la_agotada_se_elige():
    j = comun().minando()
    punto = j.puntos
    j.pasos(0.1, "nada")
    j.pos, j.puntos = (900, 900), []                   # se aleja: no ve cuándo se fue
    j.pasos(60)
    j.pos, j.puntos = (500, 500), punto
    assert j.pasos(0.1).estado == IR


# -- un minuto sin resultado: buscar la causa ------------------------------------------------

def _sin_resultado(j, medida, **cambios):
    for k, v in cambios.items():
        setattr(j, k, v)
    j.medida = medida
    j.pasos(62)
    evento = [d for n, d in j.eventos if n == "sin_resultado"][0]
    assert j.casos[-1][0] == f"sin_resultado_{evento['resultado']}"      # la foto dice lo mismo que el evento
    return evento["resultado"]


def test_sin_causa_se_descarta_la_de_prueba_y_las_buenas_se_siguen_picando():
    j = de_prueba().hasta(MINAR)
    assert _sin_resultado(j, m.GOLPEA) == "sin_causa"
    assert j.motivos("deja_veta") == ["sin_resultado"] and j.estado == BUSCAR
    for j in (comun().hasta(MINAR), lagrima().hasta(MINAR)):
        assert _sin_resultado(j, m.GOLPEA) == "sin_causa" and j.motivos("deja_veta") == [] and len(j.clics) == 2


@pytest.mark.parametrize("tipo", [COMUN, OTRA])
def test_las_buenas_no_se_abandonan_por_gente_ni_por_tiempo(tipo):
    j = Juego((505, 500, tipo))
    j.personajes, j.lugar, j.otro = 8, False, False
    j.hasta(m.REUBICAR).pasos(300)
    assert j.motivos("deja_veta") == [] and j.veta.tipo == tipo and not j.clics
    j.personajes, j.otro = 2, True                         # se hizo lugar
    j.hasta(MINAR)


def test_si_quedo_lejos_vuelve_a_la_veta_sin_descartarla():
    j = comun().hasta(MINAR)
    j.llega = False
    assert _sin_resultado(j, m.GOLPEA, pos=(480, 500)) == "quedo_lejos"
    assert j.estado == IR and j.motivos("deja_veta") == []


def test_si_nunca_empezo_a_picar_pica_de_nuevo():
    j = comun()
    j.medida = None                                    # entró a MINAR sin poder medir
    j.hasta(MINAR)
    assert _sin_resultado(j, m.SIN_GOLPE) == "nunca_empezo"
    assert j.motivos("deja_veta") == [] and len(j.clics) == 2


def test_si_estaba_picando_y_ya_no_algo_la_corto():
    j = comun().hasta(MINAR)
    assert _sin_resultado(j, m.SIN_GOLPE) == "cortada" and j.motivos("deja_veta") == []


def test_los_cortes_por_chat_no_reinician_el_minuto():
    j = comun().hasta(MINAR)
    for _ in range(3):
        j.pasos(19)
        j.pasos(1, "finalizada")
    j.pasos(5)
    assert j.motivos("sin_resultado") == ["cortada"] and j.casos[-1][1]["cortes"] == 3


def test_una_satisfactoria_sin_puntos_reinicia_el_minuto():
    j = comun().hasta(MINAR).pasos(50)
    j.pasos(50, "satisfactoria")
    assert j.motivos("sin_resultado") == []


def test_si_no_se_puede_medir_espera_un_par_de_segundos_y_no_inventa_la_causa():
    j = comun()
    j.medida = None
    j.hasta(MINAR).pasos(61)
    assert j.motivos("sin_resultado") == []
    assert j.pasos(2).motivos("sin_resultado") == ["sin_causa"]


# -- canal ---------------------------------------------------------------------------------

def test_el_canal_va_en_los_eventos_y_sin_lectura_vale_el_ultimo():
    j = comun().pasos(1)
    j.ch = None
    j.pasos(3)
    j._anotar("x")
    assert j.eventos[0][0] == "canal" and j.eventos[-1][1]["canal"] == 3


def test_al_cambiar_de_canal_las_vetas_son_otras():
    j = comun().minando()
    j.ch, j.puntos, j.llega = 5, [(505, 500, COMUN)], False
    j.pasos(0.9)
    assert j.canal == 3                                # una sola lectura no alcanza
    j.pasos(2)
    assert j.canal == 5 and j.motivos("deja_veta") == ["cambio_de_canal"]
    assert (j.filas[0]["canal"], j.filas[0]["fin"]) == (3, "cambio_de_canal")


# -- punto medio --------------------------------------------------------------------------------

def test_sin_nada_para_hacer_va_al_punto_medio_y_espera_ahi():
    j = Juego().pasos(1)
    assert j.estado == BUSCAR and j.motivos("punto_medio") == ["va"] and j.caminatas == 10
    j.pos = (162, 850)
    j.pasos(5)
    assert j.motivos("punto_medio") == ["va", "llego"] and j.caminatas == 10
    j.puntos = [(180, 850, COMUN)]
    assert j.pasos(0.1).estado == IR


def _entra_a_otro_canal(*vetas):
    j = Juego().pasos(1)
    j.ch, j.puntos, j.llega = 5, list(vetas), False
    return j.pasos(3)


def test_al_entrar_a_un_canal_pasa_primero_por_el_punto_medio_salvo_que_vea_una_lagrima():
    j = _entra_a_otro_canal((505, 500, COMUN))
    assert j.canal == 5 and j.estado == BUSCAR
    j.pos = (161, 849)
    j.puntos = [(170, 849, COMUN)]
    j.pasos(0.2)
    assert j.estado == IR
    assert _entra_a_otro_canal((505, 500, LAGRIMA)).estado == IR


def test_si_no_llega_al_punto_medio_no_deja_de_minar():
    j = _entra_a_otro_canal((505, 500, COMUN)).pasos(25)
    assert "inalcanzable" in j.motivos("punto_medio") and j.estado == IR


# -- regla de veta -------------------------------------------------------------------------

def test_prioridad_por_tipo_aunque_este_mas_lejos_y_entre_iguales_la_mas_cercana():
    vetas = [(530, 500, OTRA), (550, 500, COMUN), (580, 500, LAGRIMA)]
    for tipo in (LAGRIMA, COMUN, OTRA):
        assert Juego(*vetas, llega=False).pasos(0.1).veta.tipo == tipo
        vetas.pop()
    j = Juego((560, 500, COMUN), (530, 500, COMUN), llega=False).pasos(0.1)
    assert j.veta.x == 530


@pytest.mark.parametrize("tipo", [ORO, "Veta de Cobre", "Veta de Cristal", "", "(nombre nuevo)"])
def test_los_otros_tipos_y_los_sin_nombre_no_se_eligen(tipo):
    assert Juego((505, 500, tipo)).pasos(5).estado == BUSCAR


def test_de_prueba_15_segundos_sin_picar_se_descarta_2_minutos():
    j = de_prueba()
    j.lugar = j.otro = False
    j.hasta(EVALUAR)
    t0 = j.t
    j.hasta(BUSCAR)
    assert j.t - t0 == pytest.approx(15, abs=0.3) and j.motivos("deja_veta") == ["sin_picar"]
    t0 = j.t
    j.hasta(IR, tope=130)
    assert j.t - t0 == pytest.approx(120, abs=0.3)


def test_de_prueba_con_gente_se_descarta_antes_de_llegar():
    j = de_prueba(llega=False)
    j.personajes = 2
    assert j.pasos(1).estado == IR
    j.personajes = 3
    assert j.pasos(0.1).motivos("deja_veta") == ["mucha_gente"]


def test_la_lagrima_no_se_abandona_por_gente_ni_por_tiempo_y_avisa_cada_10_minutos():
    j = lagrima()
    j.lugar = j.otro = False
    j.personajes = 8
    j.pasos(1300)
    assert j.estado == REUBICAR and j.motivos("deja_veta") == []
    assert j.motivos("aviso") == ["lagrima_sin_picar"] * 2


def test_inalcanzable_se_mide_contra_la_mejor_distancia():
    j = de_prueba(llega=False)
    j.pos = (440, 500)
    for i in range(30):                                # va y viene: nunca mejora los 80 de la primera lectura
        j.pos = (440 if i % 2 else 435, 500)
        j.pasos(1)
        if j.estado == BUSCAR:
            break
    assert i in (20, 21, 22) and j.motivos("deja_veta") == ["inalcanzable"]
    j = lagrima(llega=False).pasos(45)
    assert j.estado == IR and j.motivos("inalcanzable") == ["reintenta"] * 2
    j = comun(llega=False).pasos(85)                       # las otras tres se intentan desde los cuatro lados
    assert j.motivos("inalcanzable") == ["reintenta"] * 3 and j.motivos("deja_veta") == ["inalcanzable"]


# -- interrupciones --------------------------------------------------------------------------

@pytest.mark.parametrize("corte", ["muerte", "desconexion"])
def test_muerte_o_desconexion_deja_la_veta_y_no_toca_nada_hasta_que_termina(corte):
    j = lagrima().minando()
    j.corte = corte
    antes = len(j.clics)
    j.pasos(10)
    assert j.estado == BUSCAR and len(j.clics) == antes and j.motivos("deja_veta") == [corte]
    j.corte = None
    j.hasta(MINAR)
    assert j.motivos("interrupcion") == [corte, "termino"]


def test_si_le_pegan_deja_la_veta_tambien_la_lagrima():
    j = lagrima().minando()
    j.golpeada = True
    assert j.pasos(0.1).motivos("deja_veta") == ["le_pegan"]


def test_la_veta_que_desaparece_del_minimapa_se_deja_pero_no_por_un_cuadro_sin_leer():
    j = lagrima().minando()
    punto = j.puntos
    j.puntos = None                                    # tapado: no se sabe
    j.pasos(10)
    j.puntos = []
    j.pasos(2)
    j.puntos = punto
    assert j.pasos(1).estado == MINAR
    j.puntos = []
    j.pasos(3.5)
    assert j.estado == BUSCAR and j.motivos("deja_veta") == ["desaparecio"]


def test_un_mensaje_que_entra_justo_con_la_interrupcion_se_cuenta_igual():
    j = comun().minando()
    v = j.veta
    j.corte = "muerte"
    j.pasos(0.1, "satisfactoria", "puntos")
    assert v.exitos == 1 and j.estado == BUSCAR


# -- logs ---------------------------------------------------------------------------------------

def test_vetas_csv_distingue_la_que_se_vio_entera():
    j = Juego().pasos(1)
    j.puntos = [(520, 500, OTRA), (740, 500, OTRA)]    # una nace a la vista; la otra está lejos: ya podía estar
    j.pasos(60)
    j.puntos = []
    j.pasos(5)
    j.cerrar()
    cerca, lejos = j.filas
    assert cerca["fin"] == "desaparecio" and cerca["entera"] and cerca["piques"] >= 1
    assert cerca["aparecio_hace"] - cerca["visto_hace"] == pytest.approx(60, abs=0.5)
    assert lejos["fin"] == "fin_de_corrida" and not lejos["entera"]


def test_una_veta_que_queda_lejos_no_desaparecio():
    j = comun(llega=False).pasos(1)
    j.pos, j.puntos = (900, 900), []
    j.pasos(10)
    assert len(j.vetas) == 1 and j.filas == []
    j.pos = (500, 500)                                 # vuelve y ya no está: no se sabe cuándo se fue
    j.pasos(5)
    assert j.filas[0]["fin"] == "no_estaba_al_volver" and not j.filas[0]["entera"]


def test_el_diario_escribe_los_campos_de_la_seccion_8(tmp_path):
    d = nueva_sesion(str(tmp_path), clase=DiarioMineria)
    j = comun()
    j.evento, j.ciclo_veta = d.evento, d.ciclo_veta
    j.minando().pasos(0.1, "satisfactoria", "puntos")
    j.cerrar()
    base = next(tmp_path.iterdir())
    with open(base / "eventos.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert tuple(filas[0]) == ("hora", "corrida", "canal", "id_veta", "tipo_veta", "estado", "evento", "mensaje", "posicion",
                               "distancia", "personajes", "resultado")
    chat = next(f for f in filas if f["mensaje"] == "puntos")
    assert (chat["corrida"], chat["canal"], chat["id_veta"], chat["tipo_veta"], chat["estado"], chat["posicion"],
            chat["distancia"], chat["resultado"]) == \
        (base.name, "CH3", "templo_hwang_505_500", COMUN, MINAR, "500,500", "5", "fin_de_intento")
    with open(base / "vetas.csv", encoding="utf-8") as f:
        veta = list(csv.DictReader(f))[0]
    assert tuple(veta) == DiarioMineria.VETAS and (veta["canal"], veta["exitos"], veta["fin"]) == ("CH3", "1", "fin_de_corrida")


def test_el_diario_de_pesca_sigue_igual(tmp_path):
    d = nueva_sesion(str(tmp_path))
    assert type(d) is Diario
    d.evento("ronda", numero=1)
    with open(next(tmp_path.iterdir()) / "eventos.csv", encoding="utf-8") as f:
        assert f.readline().strip() == "hora,evento,datos"


def test_las_lineas_desconocidas_van_al_diario_con_el_lector_de_verdad():
    casos = []
    x = Minero(ver=lambda: None, clic=None, clic_der=None, tecla=None, parado=lambda: True,
               caso=lambda motivo, frame, **d: casos.append(motivo))
    x.lector._guardar(SimpleNamespace(recorte=None, y=551))
    assert casos == ["chat_ajena_1"]
