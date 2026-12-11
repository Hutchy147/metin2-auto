from core.vigilante import BUSCAR, COSECHAR, Vigilante


def _v():
    v = Vigilante()
    v.llego(3, 0.0)
    return v


def test_solo_la_lagrima_se_mina_de_inmediato():
    v = _v()
    assert v.es_top("Veta de Lágrima de Cielo") and not v.es_top("Veta de Ébano") and not v.es_top("Veta de Cristal")


def test_sin_nada_rota_al_canal_siguiente_y_hace_toda_la_vuelta():
    v = _v()
    visitados = [3]
    for _ in range(5):
        c = v.proximo(100.0)
        assert c is not None and c not in visitados
        visitados.append(c)
        v.llego(c, 100.0)
    assert sorted(visitados) == [1, 2, 3, 4, 5, 6]
    assert v.proximo(100.0) == 3 and v.fase == BUSCAR     # vuelta completa sin nada: arranca otra, desde donde está (2 → 3)


def test_vuelve_al_canal_de_la_mejor_veta_y_cosecha():
    v = _v()
    v.anotar("Veta de Oro Blanco", 10, 10, 5.0)               # canal 3
    v.vistos = {3}
    v.llego(4, 10.0); v.anotar("Veta de Ébano", 20, 20, 12.0)
    for c in (5, 6, 1, 2):
        v.proximo(20.0); v.llego(c, 20.0)
    assert v.proximo(30.0) == 4 and v.fase == COSECHAR          # ébano gana a oro blanco
    v.llego(4, 40.0)
    assert v.proximo(100.0) is not None and v.fase == BUSCAR    # terminó la cosecha: otra vuelta


def test_si_la_mejor_esta_en_el_canal_actual_se_queda():
    v = _v()
    v.vistos = {1, 2, 4, 5, 6}
    v.anotar("Veta de Diamante", 1, 1, 5.0)
    assert v.proximo(10.0) is None and v.fase == COSECHAR


def test_las_notas_vencen_a_los_15_minutos():
    v = _v()
    v.anotar("Veta de Ébano", 1, 1, 0.0)
    assert v.mejor(14 * 60) is not None and v.mejor(16 * 60) is None


def test_un_canal_que_falla_se_saltea_y_no_se_anotan_las_que_no_sirven():
    v = _v()
    v.fallo(4)
    v.anotar("Veta de Cristal", 1, 1, 0.0)
    assert v.notas[3] == [] and v._siguiente(3) == 5


def test_lectura_lista_pide_tiempo_y_ningun_punto_sin_nombre():
    v = _v()
    assert not v.lectura_lista(5.0, 0) and not v.lectura_lista(20.0, 1) and v.lectura_lista(20.0, 0)


def test_una_veta_que_no_se_lee_no_traba_el_cambio_de_canal():
    v = _v()
    assert not v.lectura_lista(43.0, 1)           # espera a que se lea: 6 intentos cada 8 s (una mascota puede tapar el nombre)
    assert v.lectura_lista(71.0, 1)               # pero hay tope: 5 veces el tiempo de lectura


def test_canal_sin_ningun_punto_no_espera_los_14_s_enteros():
    v = Vigilante((1, 2, 3), 900.0, 14.0)
    v.llego(1, 0.0)
    assert not v.lectura_lista(5.0, 0, 0)
    assert v.lectura_lista(9.0, 0, 0)             # 8 s sin ningún punto alcanzan
    assert not v.lectura_lista(9.0, 0, 2)         # con puntos se espera la lectura completa


def test_descartar_saca_la_nota_y_no_se_vuelve_a_anotar_hasta_que_vence_la_lista_negra():
    v = Vigilante((1, 2), 900.0, 14.0)
    v.llego(1, 0.0)
    v.anotar("Veta de Lágrima de Cielo", 84, 822, 1.0)
    assert v.mejor(2.0) is not None
    v.descartar(1, 84, 822, 3.0, ttl=60.0)
    assert v.mejor(4.0) is None
    v.anotar("Veta de Lágrima de Cielo", 85, 821, 5.0)         # cerca de la negra: se ignora
    assert v.mejor(6.0) is None
    v.anotar("Veta de Lágrima de Cielo", 85, 821, 70.0)        # la negra venció
    assert v.mejor(71.0) is not None
