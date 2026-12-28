"""Desde el 25/12 (Mateo) el bot solo mina Lágrima de Cielo: Ébano, Diamante y el resto se ignoran. Estos tests usan la tabla real
(`radar.VALORES`); los demás de minería prueban la lógica con la tabla de tres (`tests/conftest.py`)."""
import pytest

from core.minero import MINAR
from core.radar import valor_de
from tests.test_minero_camina import CRISTAL, EBANO, LAGRIMA, Templo
from tests.test_prioridad_vetas import _corre

pytestmark = pytest.mark.tabla_real
DIAMANTE, BLANCO = "Veta de Diamante", "Veta de Oro Blanco"


def test_solo_la_lagrima_vale():
    assert valor_de(LAGRIMA) > 0
    assert [valor_de(t) for t in (EBANO, DIAMANTE, BLANCO, CRISTAL, "Veta de Conchas fósiles")] == [0, 0, 0, 0, 0]
    assert valor_de("(nombre nuevo)") == 1          # se va a leer: puede ser una Lágrima


def test_con_ebano_y_diamante_a_la_vista_no_mina(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (190, 849, EBANO), (216, 846, DIAMANTE))
    _corre(j, 60)
    assert j.m.estado != MINAR and j.m.veta is None


def test_entre_una_lagrima_y_un_ebano_va_a_la_lagrima_y_despues_no_al_ebano(monkeypatch):
    j = Templo(monkeypatch, (161, 849), (190, 849, EBANO), (216, 846, LAGRIMA))
    j.hasta(lambda: j.m.estado == MINAR and j.m.veta.lagrima, tope=60)
    j.vetas = [(190, 849, EBANO)]
    j.entra = ["nada"]
    _corre(j, 60)
    assert j.m.estado != MINAR
