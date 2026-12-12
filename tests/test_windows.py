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


def test_pide_admin_solo_si_el_juego_es_admin_y_nosotros_no(monkeypatch):
    monkeypatch.setattr(windows, "find_window", lambda wanted: 42)
    monkeypatch.setattr(windows, "window_pid", lambda hwnd: 7)
    monkeypatch.setattr(windows, "is_elevated", lambda pid=None: pid == 7)  # juego admin, nosotros no
    assert windows.needs_admin_for("metin2")
    monkeypatch.setattr(windows, "is_elevated", lambda pid=None: True)       # los dos admin
    assert not windows.needs_admin_for("metin2")
    monkeypatch.setattr(windows, "is_elevated", lambda pid=None: False)      # ninguno
    assert not windows.needs_admin_for("metin2")
    assert not windows.needs_admin_for("")


def test_una_sola_cuenta_prefiere_el_juego_al_explorador_metin2_auto(monkeypatch):
    """Pesca y autocaza corren sin M2_VENTANA_N: el Explorador «metin2-auto» no puede ganarle al juego."""
    from core import windows as w
    titulos = {1: "metin2-auto - Explorador de archivos", 2: "METIN2"}
    monkeypatch.delenv("M2_VENTANA_N", raising=False)
    monkeypatch.setattr(w, "list_windows", lambda: list(titulos.items()))
    monkeypatch.setattr(w, "window_title", lambda h: titulos.get(h, ""))
    assert w.find_window("metin2") == 2
