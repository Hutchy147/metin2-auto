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
