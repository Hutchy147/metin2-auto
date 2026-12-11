import pytest

from auto_m2 import guardia


@pytest.fixture(autouse=True)
def paradas_log_en_tmp(monkeypatch, tmp_path):
    """Ningún test escribe en el paradas.log real."""
    monkeypatch.setattr(guardia, "PARADAS_LOG", str(tmp_path / "paradas.log"))


@pytest.fixture(autouse=True)
def sin_detector_entrenado(monkeypatch):
    """Los tests no dependen de que la máquina tenga un modelo YOLO entrenado (core/detector.py)."""
    import core.minado as minado
    monkeypatch.setattr(minado, "_USAR_DETECTOR", False)
