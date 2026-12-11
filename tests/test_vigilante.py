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


def _vuelta_vacia(v, ahora=100.0):
    """Recorre los 6 canales sin ver ninguna veta y devuelve lo que contesta en el último."""
    for _ in range(5):
        c = v.proximo(ahora, hay_vetas=False)
        assert c is not None
        v.llego(c, ahora)
    return v.proximo(ahora, hay_vetas=False)


def test_vuelta_sin_ninguna_veta_espera_en_el_canal_la_oleada():
    from core.vigilante import ESPERAR
    v = _v()
    v.esperar_oleada = lambda ahora: ahora + 600
    assert _vuelta_vacia(v) is None and v.fase == ESPERAR
    assert v.proximo(300.0, hay_vetas=False) is None             # sigue esperando: no da vueltas cada 40 s
    c = v.proximo(310.0, hay_vetas=True)                         # salió una veta en el minimapa: empezó la oleada
    assert c is not None and v.fase == BUSCAR


def test_si_no_sale_nada_hasta_la_hora_estimada_da_una_vuelta_igual():
    v = _v()
    v.esperar_oleada = lambda ahora: ahora + 600
    _vuelta_vacia(v)
    assert v.proximo(701.0, hay_vetas=False) is not None and v.fase == BUSCAR


def test_con_vetas_que_no_sirven_en_la_vuelta_no_espera():
    """Cristal o amatista a la vista: la oleada está en curso y la lágrima puede salir en cualquier momento."""
    v = _v()
    v.esperar_oleada = lambda ahora: ahora + 600
    for _ in range(5):
        c = v.proximo(100.0, hay_vetas=True)
        v.llego(c, 100.0)
    assert v.proximo(100.0, hay_vetas=False) is not None


def test_inicios_de_oleada_y_fin_de_espera():
    from core.visitas import fin_de_espera, inicios_de_oleada
    hora = 1_800_000_000.0 - (1_800_000_000.0 % 3600)
    filas = [{"salida_ts": hora + 41 * 60 - 60 * (8 - k), "n_vetas": "0"} for k in range(8)]   # 8 visitas vacías
    filas.append({"salida_ts": hora + 41 * 60, "n_vetas": "1"})                                # y vuelven a los :41
    inicios = inicios_de_oleada(filas)
    assert inicios == [hora + 41 * 60]
    ahora = hora + 3600 + 25 * 60                                  # vuelta vacía a los :25 de la hora siguiente
    assert fin_de_espera(ahora, inicios) == hora + 3600 + 51 * 60 # oleada a los :41 + 10 min de margen
    assert fin_de_espera(ahora, []) == ahora + 20 * 60             # sin datos: 20 min
