import pytest

from auto_m2 import guardia


@pytest.fixture(autouse=True)
def paradas_log_en_tmp(monkeypatch, tmp_path):
    """Ningún test escribe en el paradas.log real."""
    monkeypatch.setattr(guardia, "PARADAS_LOG", str(tmp_path / "paradas.log"))

