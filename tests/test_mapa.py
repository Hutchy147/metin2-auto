from core.mapa import Mapa


def test_visitar_marca_pisable_y_avisa_si_es_nueva():
    m = Mapa("t")
    assert m.visitar(10, 10) is True
    assert m.visitar(11, 11) is False  # misma celda
    assert m.estado(10, 10) == "pisable"
    assert m.estado(500, 500) == "desconocida"


def test_zona_prohibida_gana_sobre_lo_pisable():
    m = Mapa("t")
    m.visitar(52, 52)
    for v in [(50, 50), (60, 50), (60, 60), (50, 60)]:
        m.marcar_vertice(*v)
    assert m.cerrar_zona("portal") == "portal"
    assert m.estado(52, 52) == "prohibida"
    assert m.en_zona_prohibida(70, 70) is None


def test_zona_con_menos_de_tres_vertices_no_se_cierra():
    m = Mapa("t")
    m.marcar_vertice(0, 0)
    m.marcar_vertice(5, 5)
    assert m.cerrar_zona() is None and len(m.pendiente) == 2


def test_bloquear_y_guardar_y_cargar(tmp_path):
    m = Mapa("t")
    m.visitar(1, 1)
    m.bloquear(100, 100)
    for v in [(0, 0), (10, 0), (10, 10)]:
        m.marcar_vertice(*v)
    m.cerrar_zona()
    m.guardar(tmp_path / "m.json")
    c = Mapa.cargar(tmp_path / "m.json")
    assert c.estado(100, 100) == "bloqueada"
    assert c.estado(8, 2) == "prohibida"
    assert list(c.zonas) == ["zona_1"]
    assert c.celdas == m.celdas


def test_contorno_e_interior_pendiente(tmp_path):
    m = Mapa("t")
    m.contorno = [(0, 0), (40, 0), (40, 40), (0, 40)]
    assert m.en_contorno(20, 20) and not m.en_contorno(60, 20)
    pend = m.interior_pendiente()
    assert len(pend) == 100                      # 10×10 celdas de 4 unidades
    m.visitar(2, 2)
    assert len(m.interior_pendiente()) == 99
    m.guardar(tmp_path / "m.json")
    assert Mapa.cargar(tmp_path / "m.json").contorno == m.contorno


def test_mapeador_registra_rellena_y_graba_contorno(tmp_path):
    from auto_m2.mapeo import Mapeador
    mp = Mapeador(Mapa("t"), tmp_path / "m.json", avisar=lambda s: None)
    mp.paso((100, 800))
    mp.paso((108, 800))                        # relleno entre las dos lecturas
    assert mp.mapa.estado(104, 800) == "pisable"
    mp.paso((1000, 900))                       # salto grande: no rellena el medio
    assert mp.mapa.estado(500, 850) == "desconocida"
    mp.contorno()                              # empieza
    for i in range(12):
        mp.paso((100 + i * 4, 800))
    mp.contorno()                              # cierra
    assert len(mp.mapa.contorno) >= 10 and not mp.grabando
    mp.vertice(); mp.cancelar_zona()
    mp.guardar()
    assert (tmp_path / "m.json").exists()


def test_respaldar_copia_el_mapa_en_backups(tmp_path):
    m = Mapa("t")
    m.visitar(10, 10)
    m.guardar(tmp_path / "m.json")
    copia = Mapa.respaldar(tmp_path / "m.json", "prueba")
    assert copia.parent.name == "backups" and copia.name.endswith("_prueba.json")
    assert Mapa.cargar(copia).celdas == m.celdas
    assert Mapa.respaldar(tmp_path / "no_existe.json") is None


def test_lo_caminado_manda_sobre_las_zonas_marca_pero_no_sobre_las_exactas():
    m = Mapa("t")
    for nombre in ("marca_1", "portal"):
        m.agregar_zona([(0, 0), (40, 0), (40, 40), (0, 40)], nombre)
    assert m.en_zona_prohibida(20, 20) == "marca_1"          # sin pisar: prohibida
    m.visitar(20, 20)                                         # esa celda ya se caminó
    assert m.en_zona_prohibida(20, 20) == "portal"           # la marca cede, la exacta no
    m.borrar_zona("portal")
    assert m.en_zona_prohibida(20, 20) is None
    assert m.en_zona_prohibida(30, 30) == "marca_1"          # una celda vecina sin pisar sigue prohibida
    assert m.estado(20, 20) == "pisable"
