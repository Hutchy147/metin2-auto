from core import windows

# Dos monitores lado a lado: el 1 a la izquierda, el 2 a la derecha (como mss).
MONITORES = [
    {"left": 0, "top": 0, "width": 3840, "height": 1080},
    {"left": 0, "top": 0, "width": 1920, "height": 1080},
    {"left": 1920, "top": 0, "width": 1920, "height": 1080},
]


def test_la_ventana_esta_en_el_monitor_donde_cae_su_centro():
    juego = {"left": 2200, "top": 100, "width": 1024, "height": 768}
    assert windows.monitor_of(juego, MONITORES) == 2
    assert windows.monitor_of({"left": 100, "top": 100, "width": 800, "height": 600}, MONITORES) == 1


def test_ventana_a_caballo_de_dos_monitores_cuenta_donde_esta_la_mayor_parte():
    juego = {"left": 1500, "top": 0, "width": 1024, "height": 768}  # centro en x=2012
    assert windows.monitor_of(juego, MONITORES) == 2


def test_ventana_fuera_de_todo_monitor():
    assert windows.monitor_of({"left": -5000, "top": 0, "width": 100, "height": 100}, MONITORES) is None


def test_recorta_la_ventana_que_se_sale_del_escritorio():
    assert windows.clip_to({"left": 3500, "top": -20, "width": 800, "height": 600}, MONITORES[0]) == {
        "left": 3500, "top": 0, "width": 340, "height": 580}
    assert windows.clip_to({"left": 5000, "top": 0, "width": 10, "height": 10}, MONITORES[0]) is None


def test_el_hud_propio_nunca_es_el_juego():
    assert windows.title_matches("Metin2", "metin2")
    assert windows.title_matches("Metin2 - Servidor Ruby", "metin2")
    assert not windows.title_matches("Auto M2 · Configuración (Metin2)", "metin2")
    assert not windows.title_matches("Metin2", "")
