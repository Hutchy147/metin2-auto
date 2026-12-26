import pytest

from auto_m2 import guardia


@pytest.fixture(autouse=True)
def paradas_log_en_tmp(monkeypatch, tmp_path):
    """Ningún test escribe en el paradas.log real."""
    monkeypatch.setattr(guardia, "PARADAS_LOG", str(tmp_path / "paradas.log"))



@pytest.fixture(autouse=True)
def sin_ventana_fija():
    """La ventana que fija el bot (core/windows.py) es del proceso: cada test arranca sin ninguna."""
    from core import windows
    windows.fijar_ventana(None, "")
    yield
    windows.fijar_ventana(None, "")


@pytest.fixture(autouse=True)
def sin_item_hp(monkeypatch):
    """`item_hp` (el elixir de vida, core/item_hp.py) se prende a mano en config.json por una noche: los tests no lo ven, salvo
    los suyos, que ponen su propia config."""
    from auto_m2 import automatizador as auto
    leer = auto.load_config
    monkeypatch.setattr(auto, "load_config", lambda *a, **k: {c: v for c, v in leer(*a, **k).items() if c != "item_hp"})


@pytest.fixture(autouse=True)
def tabla_de_tres_vetas(request, monkeypatch):
    """Desde el 25/12 el bot solo mina Lágrima (`radar.VALORES`). Los tests de la lógica (prioridades, recorrido, elegir) siguen con
    la tabla de tres (`radar.VALORES_TRES`), que les da vetas de distinto valor. Los marcados `tabla_real` ven la tabla de verdad."""
    if request.node.get_closest_marker("tabla_real") is None:
        from core import radar
        monkeypatch.setattr(radar, "VALORES", radar.VALORES_TRES)


def pytest_configure(config):
    config.addinivalue_line("markers", "tabla_real: el test usa `radar.VALORES` de producción, sin la tabla de tres")
